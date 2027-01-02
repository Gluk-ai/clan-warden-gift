"""Message rendering.

Every function takes a ``Translator`` (``t``) and returns ready-to-send HTML.

We use parse_mode=HTML rather than Markdown on purpose: player names often
contain ``*``, ``_`` or backticks, which break Markdown entities. With HTML
we only need to escape ``<``, ``>`` and ``&`` — that's what ``e()`` does.
"""

from __future__ import annotations

import math
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

from clanwarden.coc.models import (
    CwlGroup,
    CwlStanding,
    RaidMember,
    RaidWeekend,
    War,
    WarMember,
    WarResult,
    WarState,
)
from clanwarden.db import ChatSettings, Kicked, Link, PlayerStats, PlayerWar, WarAttack, WarRecord
from clanwarden.i18n import LANGUAGE_NAMES, Translator
from clanwarden.services.notifications import LOCAL_TZ, ZONES, kyiv_difference
from clanwarden.services.wars import CwlRound

MISSED_TOP = 10  # who hasn't attacked is a list to act on, so more of it stays visible
TARGETS_TOP = 15
NAMES_TOP = 10  # in notifications

STATE_KEYS = {
    WarState.PREPARATION: "state_preparation",
    WarState.IN_WAR: "state_in_war",
    WarState.ENDED: "state_ended",
    WarState.NOT_IN_WAR: "state_not_in_war",
}

RESULT_KEYS = {
    WarResult.WIN: "result_win",
    WarResult.LOSE: "result_lose",
    WarResult.TIE: "result_tie",
}


def e(value: object) -> str:
    """Escape text for Telegram HTML."""
    return escape(str(value), quote=False)


# Invisible direction marks: left in a name, they could reorder the whole table row.
BIDI_MARKS = dict.fromkeys([0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)])


def clean_name(name: str) -> str:
    return e(" ".join(name.translate(BIDI_MARKS).split())) or "–"  # an empty cell would be invisible


def fold(summary: str, body: str) -> str:
    return f"<details><summary>{summary}</summary>{body}</details>"


# A table cell: text, or (text, how many columns it takes). Telegram hides empty cells: put a dash instead.
Cell = str | tuple[str, int]


def grid(
    heads: list[Cell], rows: list[list[Cell]], left: int = 1, top: int | None = None, more: str = ""
) -> str:
    """A Telegram table; the column `left` holds names. Rows after `top` are folded under `more`."""

    def line(tag: str, cells: list[Cell]) -> str:
        parts = []
        for i, cell in enumerate(cells):
            text, span = cell if isinstance(cell, tuple) else (cell, 1)
            colspan = f' colspan="{span}"' if span > 1 else ""
            parts.append(f'<{tag}{colspan} align="{"left" if i == left else "right"}">{text}</{tag}>')
        return f"<tr>{''.join(parts)}</tr>"

    def table(part: list[list[Cell]]) -> str:
        return f"<table striped compact>{line('th', heads)}{''.join(line('td', r) for r in part)}</table>"

    if top is None or len(rows) <= top:
        return table(rows)
    return table(rows[:top]) + fold(more, table(rows[top:]))


def copy_button(tag: str) -> str:
    """A tag inside a table: one tap copies it."""
    return f'<tg-button type="copy_text" text="{e(tag)}">{e(tag)}</tg-button>'


def fmt_duration(t: Translator, delta: timedelta) -> str:
    total = int(delta.total_seconds())
    if total <= 0:
        return t("dur_m", m=0)
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if hours and minutes:
        return t("dur_hm", h=hours, m=minutes)
    if hours:
        return t("dur_h", h=hours)
    return t("dur_m", m=minutes)


def _local_date(moment: str) -> str:
    """01.02 by the clan's clock from a stored UTC time; not every war has one."""
    return datetime.fromisoformat(moment).astimezone(LOCAL_TZ).strftime("%d.%m") if moment else "?"


def mention(telegram_id: int, label: str) -> str:
    """A clickable name that notifies the user, even if they have no @username."""
    return f'<a href="tg://user?id={telegram_id}">{e(label)}</a>'


def war_title(t: Translator, war: War, round_number: int | None = None) -> str:
    size = f"{war.team_size}×{war.team_size}"
    if not round_number:  # a CWL round page has both in its header
        size = f"{t('kind_cwl' if war.is_cwl else 'kind_war')}, {size}"
    versus = t("stats_vs", name=f"<b>{e(war.opponent.name)}</b>")
    return f"<b>{e(war.clan.name)}</b> {versus} · {size}"


def _score(t: Translator, war: War) -> str:
    return (
        f"⭐ {war.clan.stars} : {war.opponent.stars}   "
        f"💥 {war.clan.destruction:.1f}% : {war.opponent.destruction:.1f}%\n"
        f"{t('score_attacks')}: {war.clan.attacks_used}/{war.total_attacks} : "
        f"{war.opponent.attacks_used}/{war.total_attacks}"
    )


def timing(t: Translator, war: War, now: datetime) -> str:
    if war.state is WarState.PREPARATION and war.start:
        return t("until_start", time=fmt_duration(t, war.start - now))
    if war.state is WarState.IN_WAR and war.end:
        return t("until_end", time=fmt_duration(t, war.end - now))
    return ""


def war_summary(t: Translator, war: War, now: datetime, round_number: int | None = None) -> str:
    lines = [t(STATE_KEYS[war.state]), war_title(t, war, round_number)]
    if when := timing(t, war, now):
        lines.append(when)
    if war.state in (WarState.IN_WAR, WarState.ENDED):
        lines += ["", _score(t, war)]
    if war.state is WarState.IN_WAR:
        left = sum(war.attacks_left(m) for m in war.clan.members)
        lines.append("\n" + t("clan_attacks_left", n=left))
    if war.state is WarState.ENDED:
        lines.append("\n" + t(RESULT_KEYS[war.result]))
    return "\n".join(lines)


def _kicked_names(war: War, kicked: Collection[str]) -> str:
    return ", ".join(clean_name(m.name) for m in war.clan.members if m.tag in kicked)


def kicked_block(t: Translator, war: War, kicked: Collection[str], key: str = "kicked_in_war") -> str:
    names = _kicked_names(war, kicked)
    return f"<blockquote>{t(key, names=names)}</blockquote>" if names else ""


def war_page(
    t: Translator, war: War, now: datetime, round_number: int | None = None, kicked: Collection[str] = ()
) -> str:
    """The same as war_summary, as a table. Notifications use the plain text: it always gets through."""
    head = [t(STATE_KEYS[war.state]), war_title(t, war, round_number), timing(t, war, now)]
    page = f"<p>{'<br>'.join(line for line in head if line)}</p>"
    page += kicked_block(t, war, kicked)
    if war.state not in (WarState.IN_WAR, WarState.ENDED):
        return page
    sides = (war.clan, war.opponent)
    page += grid(
        ["⚔️", *(clean_name(side.name) for side in sides)],
        [
            [t("war_stars"), *(f"<b>{side.stars}</b>" for side in sides)],
            [t("war_destruction"), *(f"{side.destruction:.1f}%" for side in sides)],
            [t("score_attacks"), *(f"{side.attacks_used}/{war.total_attacks}" for side in sides)],
        ],
        left=0,
    )
    if war.state is WarState.ENDED:
        return page + f"<p>{t(RESULT_KEYS[war.result])}</p>"
    left = sum(war.attacks_left(m) for m in war.clan.members)
    return page + f"<p>{t('clan_attacks_left', n=left)}</p>"


def targets_page(t: Translator, war: War, now: datetime) -> str:
    """Which enemy bases are still worth attacking, and how much of them is left to take."""
    page = f"<p>{'<br>'.join(line for line in (war_title(t, war), timing(t, war, now)) if line)}</p>"
    if war.state is not WarState.IN_WAR:
        return page + f"<p>{t('prep_no_attacks' if war.state is WarState.PREPARATION else 'state_ended')}</p>"
    targets = war.open_targets()
    if not targets:
        return page + f"<p>{t('targets_none')}</p>"
    rows = [
        [
            str(target.place),
            clean_name(target.member.name),
            str(target.member.townhall),
            "–" if target.stars is None else f"{target.stars}⭐ {target.destruction:.0f}%",
        ]
        for target in targets
    ]
    left = sum(war.attacks_left(m) for m in war.clan.members)
    table = grid(
        ["№", t("col_opponent"), t("col_townhall"), t("col_taken")],
        rows,
        top=TARGETS_TOP,
        more=t("stats_more", n=len(rows) - TARGETS_TOP),
    )
    return (
        f"{page}<p>{t('targets_title', n=len(rows))}<br>{t('clan_attacks_left', n=left)}</p>{table}"
        f"<footer>{t('targets_hint')}</footer>"
    )


def _fold_lines(lines: list[str]) -> str:
    """A long list of names must not push everything else off the screen. Mentions inside still work."""
    if len(lines) <= NAMES_TOP:
        return "\n".join(lines)
    shown, rest = "\n".join(lines[:NAMES_TOP]), "\n".join(lines[NAMES_TOP:])
    return f"{shown}\n<blockquote expandable>{rest}</blockquote>"


def _member_line(
    t: Translator, war: War, member: WarMember, links: dict[str, Link], use_mentions: bool
) -> str:
    link = links.get(member.tag)
    name = mention(link.telegram_id, member.name) if use_mentions and link else e(member.name)
    suffix = t("member_left", n=war.attacks_left(member)) if war.attacks_per_member > 1 else ""
    return f"{member.map_position}. {name}{suffix}"


def missed_list(t: Translator, war: War, links: dict[str, Link], *, use_mentions: bool) -> str:
    members = war.members_with_attacks_left()
    if not members:
        return t("all_attacked")
    lines = [t("missed_title"), _fold_lines([_member_line(t, war, m, links, use_mentions) for m in members])]
    unlinked = sum(1 for m in members if m.tag not in links)
    if use_mentions and unlinked:
        lines.append("\n" + t("missed_unlinked", n=unlinked))
    return "\n".join(lines)


def missed_report(t: Translator, war: War, now: datetime, kicked: Collection[str] = ()) -> str:
    head = [war_title(t, war), timing(t, war, now)]
    if war.state is WarState.PREPARATION:
        head.insert(1, t("prep_no_attacks"))
    page = f"<p>{'<br>'.join(line for line in head if line)}</p>"
    page += kicked_block(t, war, kicked)
    if war.state is WarState.PREPARATION:
        return page
    members = war.members_with_attacks_left()
    if not members:
        return page + f"<p>{t('all_attacked')}</p>"
    ended = war.state is WarState.ENDED
    title = t("missed_title_ended" if ended else "missed_title")
    rows = [[str(m.map_position), clean_name(m.name), str(war.attacks_left(m))] for m in members]
    table = grid(
        ["№", t("stats_col_player"), t("col_missed" if ended else "col_left")],
        rows,
        top=MISSED_TOP,
        more=t("stats_more", n=len(rows) - MISSED_TOP),
    )
    return f"{page}<p>{title} <b>{len(rows)}</b></p>{table}"


# --- notifications ---


def notify_preparation(t: Translator, war: War, now: datetime, kicked: Collection[str] = ()) -> str:
    text = t("notify_prep", title=war_title(t, war), timing=timing(t, war, now))
    if names := _kicked_names(war, kicked):
        text += "\n\n" + t("kicked_in_war", names=names)
    return text


def rules_page(t: Translator, rules: str | None) -> str:
    return t("notify_rules", rules=e(rules)).strip() if rules else t("rules_empty")


def notify_battle_start(t: Translator, war: War, now: datetime, rules: str | None) -> str:
    text = t("notify_start", title=war_title(t, war), timing=timing(t, war, now))
    if rules:
        # Folded: everybody has seen them, and they would push the war itself off the screen.
        text += f"\n\n<blockquote expandable>{rules_page(t, rules)}</blockquote>"
    return text


def notify_reminder(
    t: Translator, war: War, now: datetime, links: dict[str, Link], *, use_mentions: bool
) -> str:
    return t(
        "notify_remind",
        time=fmt_duration(t, war.end - now) if war.end else "?",
        title=war_title(t, war),
        missed=missed_list(t, war, links, use_mentions=use_mentions),
    )


def notify_war_end(t: Translator, war: War, now: datetime) -> str:
    text = war_summary(t, war, now)
    if missed := war.members_with_attacks_left():
        names = ", ".join(e(m.name) for m in missed)
        if len(missed) > NAMES_TOP:
            names = f"<b>{len(missed)}</b>\n<blockquote expandable>{names}</blockquote>"
        text += t("notify_end_missed", names=names)
    return text


def war_lost(t: Translator, war: War) -> str:
    return t("war_lost", title=war_title(t, war))


def dm_reminder(t: Translator, war: War, now: datetime, member: WarMember) -> str:
    left = war.attacks_left(member)
    head = t("dm_remind_one" if left == 1 else "dm_remind_many", name=e(member.name), n=left)
    body = t(
        "dm_remind_body",
        title=war_title(t, war),
        time=fmt_duration(t, war.end - now) if war.end else "?",
    )
    return f"{head}\n{body}"


# --- Clan Capital raids ---


def _raid_left(players: list[RaidMember]) -> list[RaidMember]:
    """Who still has attacks; those who haven't started come first."""
    return sorted((p for p in players if p.left), key=lambda p: -p.left)


def raid_page(
    t: Translator, clan_name: str, raid: RaidWeekend, players: list[RaidMember], now: datetime
) -> str:
    """During the weekend: who has attacks left. After it: who brought how much."""
    ongoing = raid.ongoing and raid.end and raid.end > now
    head = [
        t("raid_title", clan=e(clan_name)),
        t("raid_until", time=fmt_duration(t, raid.end - now)) if ongoing else t("raid_over"),
        t("raid_looted", n=f"{raid.looted:,}".replace(",", " ")),
    ]
    page = f"<p>{'<br>'.join(head)}</p>"
    shown = _raid_left(players) if ongoing else sorted(raid.members, key=lambda p: -p.looted)
    if ongoing and not shown:
        return page + f"<p>{t('all_attacked')}</p>"
    rows = [[clean_name(p.name), f"{p.attacks}/{p.limit}", f"{p.looted:,}".replace(",", " ")] for p in shown]
    table = grid(
        [t("stats_col_player"), t("col_attacks"), t("col_looted")],
        rows,
        left=0,
        top=MISSED_TOP,
        more=t("stats_more", n=len(rows) - MISSED_TOP),
    )
    if not ongoing:
        return page + table
    title = f"<p>{t('raid_left_title')} <b>{len(rows)}</b></p>"
    return f"{page}{title}{table}<footer>{t('raid_hint')}</footer>"


def raid_reminder(
    t: Translator,
    clan_name: str,
    time: timedelta,
    players: list[RaidMember],
    links: dict[str, Link],
    *,
    use_mentions: bool,
) -> str | None:
    lines = []
    for p in _raid_left(players):
        link = links.get(p.tag)
        name = mention(link.telegram_id, p.name) if use_mentions and link else e(p.name)
        lines.append(f"• {name} — {p.attacks}/{p.limit}")
    if not lines:
        return None
    return t("raid_remind", time=fmt_duration(t, time), clan=e(clan_name), names=_fold_lines(lines))


# --- Clan War League ---


def _month(season: str) -> str:
    """The API names a season 2027-01 or 2027-01-01; a day says nothing."""
    return e(season[:7])


def cwl_round(t: Translator, rnd: CwlRound, now: datetime, kicked: Collection[str] = ()) -> str:
    header = t("cwl_header", season=_month(rnd.group.season), n=rnd.round_number, total=len(rnd.group.rounds))
    return f"<p>{header}</p>{war_page(t, rnd.war, now, rnd.round_number, kicked)}"


def cwl_table(
    t: Translator, group: CwlGroup, standings: list[CwlStanding], our_tag: str, missing: int = 0
) -> str:
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    rows = []
    for place, row in enumerate(standings, start=1):
        name = clean_name(row.name)
        if row.tag == our_tag:
            name = f"<b>{name}</b> ⬅️"
        wins = str(row.wins)
        rows.append(
            [medals.get(place, str(place)), name, f"<b>{row.stars}</b>", f"{row.destruction:.0f}%", wins]
        )
    table = grid(["№", t("col_clan"), "⭐", "💥", "🏆"], rows)
    title = t("cwl_table_title", season=_month(group.season))
    warning = f"<br>{t('cwl_table_incomplete', n=missing)}" if missing else ""
    return f"<p>{title}{warning}</p>{table}<footer>{t('cwl_table_note')}</footer>"


# --- links ---


def links_page(t: Translator, clan_name: str, members: list[tuple[str, str]], linked: Collection[str]) -> str:
    """The whole clan as (name, tag); those who haven't linked an account come first."""
    members = sorted(members, key=lambda member: member[1] in linked)
    done = sum(tag in linked for _, tag in members)
    table = grid(
        [t("stats_col_player"), t("col_tag")],
        [
            [f"{'✅' if tag in linked else '❌'} {clean_name(name)}", copy_button(tag)]
            for name, tag in members
        ],
        left=0,
        top=MISSED_TOP,
        more=t("stats_more", n=len(members) - MISSED_TOP),
    )
    title = t("checklinks_title", clan=e(clan_name))
    count = t("checklinks_count", linked=done, missing=len(members) - done)
    return f"<p>{title}<br>{count}</p>{table}"


# --- time zone ---


def timezone_page(t: Translator, zone: str, now: datetime, key: str = "timezone_current") -> str:
    name = t(ZONES[zone]) if zone in ZONES else e(zone.split("/")[-1].replace("_", " "))
    difference = kyiv_difference(zone, now)
    return t(
        key,
        zone=name,
        time=now.astimezone(ZoneInfo(zone)).strftime("%H:%M"),
        kyiv=t("tz_difference", n=difference) if difference else t("tz_same"),
    )


# --- stats ---

STATS_TOP = 3  # the rest is folded so that the table doesn't flood the chat
STATS_MAX = 100  # per list: Telegram rejects messages over 500 blocks (table rows count) or 32768 characters
UPHILL_GAP = 3  # an attack this many places up the map is worth praise if it took two stars
WEAK_DESTRUCTION = 70  # two stars below this percentage is a weak attack
MISSED_MARKS = "🟢⚪🟡🟠🔴"  # Telegram can't color text
Attendance = list[tuple[str, dict[str, tuple[str, int, int]]]]  # (date, WarAttendance.members), oldest first


def _attack_cells(stars: int, destruction: float) -> list[Cell]:
    # Separate cells, so that stars and percentages line up between rows.
    return [f"<b>{stars}</b>⭐", f"{destruction:.0f}%"]


def _stats_table(
    t: Translator,
    ranked: list[PlayerStats],
    attacks: list[WarAttack],
    places: Mapping[str, int],
    one_war: bool,  # only then an attack has one target
) -> str:
    """Every player with the result of each attack; over several wars, stars are summed up.

    The order is that of the latest war's map, then those who weren't in it, the best first.
    """
    ranked = sorted(ranked, key=lambda p: places.get(p.tag, math.inf))

    def result(stars: int, destruction: float, count: int) -> list[Cell]:
        return _attack_cells(stars, destruction / count) if count else [("–", width)]

    own: dict[tuple[str, int], list[WarAttack]] = {}
    for a in attacks:
        own.setdefault((a.tag, a.number), []).append(a)
    # Without a snapshot of every war the attacks are not all known: show one column of totals.
    complete = len(attacks) == sum(p.attacks_used for p in ranked)
    # Two attacks per war, one in CWL; an attack nobody made still gets its column.
    per_war = 2 if any(p.attacks_allowed > p.wars for p in ranked) else 1
    numbers = range(1, per_war + 1) if complete else []
    compact = len(numbers) == 2
    width = 1 if compact else 3 if one_war and numbers else 2
    heads = [t("stats_col_attack", n=n) for n in numbers] or [t("stats_col_total")]
    rows = []
    for place, p in enumerate(ranked[:STATS_MAX], start=1):
        # Fold full-width letters for display only. Telegram wraps them one by one on phones.
        name = unicodedata.normalize("NFKC", p.name) if compact else p.name
        row: list[Cell] = [str(places.get(p.tag, "–") if places else place), clean_name(name)]
        for n in numbers:
            made = own.get((p.tag, n), [])
            stars = sum(a.stars for a in made)
            damage = sum(a.destruction for a in made)
            if compact and made:
                target = f"→{made[0].target} " if one_war else ""
                row.append(f"{target}<b>{stars}</b>⭐<br>{damage / len(made):.0f}%")
            else:
                if one_war and made:
                    row.append(f"→{made[0].target}")
                row += result(stars, damage, len(made))
        if not numbers:
            row += result(p.stars, p.destruction, p.attacks_used)
        rows.append(row)
    text = grid(
        ["№", t("stats_col_player"), *((head, width) for head in heads)],
        rows,
        top=STATS_TOP,
        more=t("stats_more", n=len(ranked) - STATS_TOP),
    )
    if len(ranked) > STATS_MAX:
        text += f"<p>{t('stats_more', n=len(ranked) - STATS_MAX)}</p>"
    if one_war and numbers:
        text += f"<footer>{t('stats_legend_target')}</footer>"
    elif not numbers or not one_war:
        text += f"<footer>{t('stats_legend')}</footer>"
    return text


def _cap(t: Translator, items: list[str]) -> list[str]:
    rest = len(items) - STATS_MAX
    return items if rest <= 0 else [*items[:STATS_MAX], t("stats_more", n=rest)]


def _attackers(t: Translator, attacks: list[WarAttack]) -> str:
    """`Ann ×2, Bob`: who made these attacks, the most frequent first."""
    names = {a.tag: clean_name(a.name) for a in attacks}
    counts = Counter(a.tag for a in attacks).most_common()
    return ", ".join(_cap(t, [names[tag] + (f" ×{n}" if n > 1 else "") for tag, n in counts]))


def _is_uphill(a: WarAttack) -> bool:
    return a.stars >= 2 and a.position - a.target >= UPHILL_GAP


def _uphill_lines(attacks: list[WarAttack]) -> list[str]:
    """One line per player with the three best attacks, the strongest players first."""
    players: dict[str, list[WarAttack]] = {}
    for a in sorted(
        (a for a in attacks if _is_uphill(a)),
        key=lambda a: (a.stars, a.position - a.target),
        reverse=True,
    ):
        players.setdefault(a.tag, []).append(a)
    lines = []
    for own in players.values():
        best = ", ".join(f"{a.position} → {a.target} ({a.stars}⭐)" for a in own[:3])
        more = f" +{len(own) - 3}" if len(own) > 3 else ""
        lines.append(f"<b>{clean_name(own[0].name)}</b>: {best}{more}")
    return lines


def missed_level(wars: list[tuple[int, int] | None]) -> int:
    """How bad it is, 0..5, after these (allowed, missed) wars; None means the player wasn't there."""
    level, worst = 0, len(MISSED_MARKS)
    for war in wars:
        if war is None:
            continue
        allowed, missed = war
        if not missed:
            level = max(level - 1, 0)
        elif missed == allowed > 1:
            level = worst  # not a single attack in a regular war
        else:
            level = min(level + 1, worst)
    return level


def _missed_table(t: Translator, attendance: Attendance, kicked: Collection[str] = ()) -> str:
    """Players who keep skipping attacks, the worst first. Empty when there is nobody to show."""
    names = {tag: name for _, members in attendance for tag, (name, _, _) in members.items()}
    found = []
    for tag, name in names.items():
        wars = [members[tag][1:] if tag in members else None for _, members in attendance]
        if level := missed_level(wars):
            shown = clean_name(name) + (" ⛔" if tag in kicked else "")
            found.append((level, sum(war[1] for war in wars if war), shown, wars))
    if not found:
        return ""
    found.sort(key=lambda item: item[:2], reverse=True)
    rows = [
        [
            f"{MISSED_MARKS[level - 1]} {name}",
            *("·" if war is None else f"<b>−{war[1]}</b>" if war[1] else "✅" for war in wars),
        ]
        for level, _, name, wars in found[:STATS_MAX]
    ]
    body = grid([t("stats_col_player"), *(date for date, _ in attendance)], rows, left=0)
    if len(found) > STATS_MAX:
        body += f"<p>{t('stats_more', n=len(found) - STATS_MAX)}</p>"
    return fold(t("stats_missed_title", n=len(found)), f"{body}<footer>{t('stats_missed_legend')}</footer>")


def clan_stats(
    t: Translator,
    clan_name: str,
    record: WarRecord,
    players: list[PlayerStats],
    attacks: list[WarAttack],
    attendance: Attendance,
    places: Mapping[str, int],  # where each player stood on the map of the latest war
    *,
    kicked: Collection[str] = (),
    season: str | None = None,
) -> str:
    title = (
        t("stats_title_cwl", clan=e(clan_name), season=_month(season))
        if season
        else t("stats_title", clan=e(clan_name), n=record.wars)
    )
    record_line = t("stats_record", wins=record.wins, losses=record.losses, ties=record.ties)
    if record.wars == 1 and not season:
        date = _local_date(record.ended_at)
        title = t("stats_title_last", clan=e(clan_name), opponent=clean_name(record.opponent), date=date)
        record_line = t("result_win" if record.wins else "result_lose" if record.losses else "result_tie")
    # <p> and <table> exist only in Telegram's rich messages: see helpers.rich()
    blocks = [f"<p>{title}<br>{record_line}</p>"]

    ranked = sorted(players, key=lambda p: (p.stars, p.avg_destruction), reverse=True)
    flawless = [p for p in ranked if p.perfect]
    perfect: dict[int, list[str]] = {}
    for p in flawless[:STATS_MAX]:
        perfect.setdefault(p.stars, []).append(clean_name(p.name))
    if perfect:
        lines = [t("stats_perfect", n=len(flawless))]
        lines += [f"<b>{stars}⭐</b>: {', '.join(names)}" for stars, names in perfect.items()]
        if len(flawless) > STATS_MAX:
            lines.append(t("stats_more", n=len(flawless) - STATS_MAX))
        blocks.append(f"<blockquote>{'<br>'.join(lines)}</blockquote>")

    blocks.append(_stats_table(t, ranked, attacks, places, record.wars == 1))

    if lines := _uphill_lines(attacks):
        blocks.append(fold(t("stats_uphill", n=len(lines)), f"<p>{'<br>'.join(_cap(t, lines))}</p>"))
    for key, group in (
        ("stats_great", [a for a in attacks if a.stars == 3 and not a.cleanup]),
        ("stats_cleanup", [a for a in attacks if a.cleanup]),
        # Praised above for a hard target, so not scolded here for the percentage.
        (
            "stats_weak",
            [a for a in attacks if a.stars == 2 and a.destruction < WEAK_DESTRUCTION and not _is_uphill(a)],
        ),
        ("stats_awful", [a for a in attacks if a.stars < 2]),
    ):
        if group:
            blocks.append(fold(t(key, n=len(group)), f"<p>{_attackers(t, group)}</p>"))

    if table := _missed_table(t, attendance, kicked):
        blocks.append(table)
    elif not any(missed for _, members in attendance for _, _, missed in members.values()):
        blocks.append(f"<p>{t('stats_all_attacked')}</p>")
    return "".join(blocks)


def player_stats(t: Translator, tag: str, name: str, wars: list[PlayerWar]) -> str:
    used = sum(w.attacks_used for w in wars)
    stars = sum(w.stars for w in wars)
    totals = t(
        "stats_player_totals",
        stars=stars,
        destruction=f"{sum(w.destruction for w in wars) / used:.0f}" if used else "0",
        triples=sum(w.triples for w in wars),
        missed=sum(w.attacks_allowed - w.attacks_used for w in wars),
    )
    rows = []
    for w in wars:
        opponent = clean_name(w.opponent_name) + (f" · {t('kind_cwl')}" if w.is_cwl else "")
        mark = "❗ " if w.attacks_used < w.attacks_allowed else ""
        date = _local_date(w.ended_at)
        rows.append([date, opponent, f"<b>{w.stars}</b>", f"{mark}{w.attacks_used}/{w.attacks_allowed}"])
    title = t("stats_player_title", name=e(name), tag=e(tag), n=len(wars))
    table = grid([t("col_date"), t("col_opponent"), "⭐", t("score_attacks")], rows)
    return f"<p>{title}<br>{totals}</p>{table}"


def unreliable(attendance: Attendance) -> dict[str, str]:
    """Tag → name of players with any level of missed attacks."""
    names = {tag: name for _, members in attendance for tag, (name, _, _) in members.items()}
    return {
        tag: name
        for tag, name in names.items()
        if missed_level([members[tag][1:] if tag in members else None for _, members in attendance])
    }


def left_reason(t: Translator, missed: int, weak: int) -> str:
    parts = [("left_missed", missed), ("left_weak", weak)]
    return ", ".join(t(key, n=n) for key, n in parts if n)


def left_question(t: Translator, name: str, missed: int, weak: int) -> str:
    return t("left_question", name=clean_name(name), reason=left_reason(t, missed, weak))


def kicked_is_back(t: Translator, k: Kicked) -> str:
    reason = t("kicked_reason", reason=clean_name(k.reason)) if k.reason else ""
    return t("kicked_is_back", name=clean_name(k.name), date=_local_date(k.added_at), reason=reason)


def kicked_list(t: Translator, kicked: list[Kicked], total: int) -> str:
    rows = [[clean_name(k.name), _local_date(k.added_at), clean_name(k.reason)] for k in kicked]
    table = grid([t("stats_col_player"), t("col_date"), t("col_reason")], rows, left=0)
    n = str(total) if total == len(kicked) else f"{len(kicked)}/{total}"
    return f"<p>{t('kicked_title', n=n)}</p>{table}<footer>{t('kicked_hint')}</footer>"


# --- settings ---


def _flag(value: bool) -> str:
    return "✅" if value else "❌"


@dataclass(frozen=True)
class ClanHealth:
    name: str
    last_ok: datetime | None
    error: str | None = None  # i18n key
    war_log_public: bool = True
    members: int = 0
    linked: int = 0
    reachable: int = 0


POLL_IS_LATE = timedelta(minutes=15)


def health_page(t: Translator, clans: list[ClanHealth], now: datetime) -> str:
    """What an admin needs to see why the bot is silent."""
    parts = [t("health_title")]
    for clan in clans:
        lines = [f"🏰 <b>{e(clan.name)}</b>"]
        if clan.error:
            lines.append(f"❌ {t(clan.error)}")
        else:
            lines.append(t("health_log_open") if clan.war_log_public else f"❌ {t('err_private_log')}")
            lines.append(t("health_links", linked=clan.linked, total=clan.members, dm=clan.reachable))
        if clan.last_ok:
            late = "⚠️ " if now - clan.last_ok > POLL_IS_LATE else ""
            lines.append(late + t("health_polled", time=fmt_duration(t, now - clan.last_ok)))
        else:
            lines.append(t("health_not_polled"))
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def settings_text(t: Translator, chat: ChatSettings, clan_name: str | None) -> str:
    clan = (
        f"{e(clan_name or '')} <code>{e(chat.clan_tag)}</code>" if chat.clan_tag else t("settings_clan_none")
    )
    where = t("settings_topic", id=chat.thread_id) if chat.thread_id else t("settings_whole_chat")
    autodelete = t("autodelete_after", n=chat.autodelete_min) if chat.autodelete_min else t("autodelete_off")
    return "\n".join(
        [
            t("settings_title"),
            "",
            t("settings_clan", clan=clan),
            t("settings_where", where=where),
            t("settings_language", value=LANGUAGE_NAMES[t.language]),
            "",
            f"{_flag(chat.notify_prep)} {t('opt_prep')}",
            f"{_flag(chat.notify_start)} {t('opt_start')}",
            f"{_flag(chat.notify_remind)} {t('opt_remind', h=chat.remind_hours)}",
            f"{_flag(chat.notify_end)} {t('opt_end')}",
            f"{_flag(chat.notify_raid)} {t('opt_raid')}",
            f"{_flag(chat.mention_players)} {t('opt_mentions')}",
            f"{_flag(chat.delete_commands)} {t('opt_delete_commands')}",
            t("settings_autodelete", value=autodelete),
            t("settings_rules", value=t("rules_set") if chat.rules else t("rules_none")),
        ]
    )
