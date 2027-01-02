"""Message rendering.

Every function takes a ``Translator`` (``t``) and returns ready-to-send HTML.

We use parse_mode=HTML rather than Markdown on purpose: player names often
contain ``*``, ``_`` or backticks, which break Markdown entities. With HTML
we only need to escape ``<``, ``>`` and ``&`` — that's what ``e()`` does.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from html import escape

from clanwarden.coc.models import CwlGroup, CwlStanding, War, WarMember, WarResult, WarState
from clanwarden.db import ChatSettings, Link, PlayerStats, PlayerWar, WarAttack, WarRecord
from clanwarden.i18n import LANGUAGE_NAMES, Translator
from clanwarden.services.wars import CwlRound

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


def mention(telegram_id: int, label: str) -> str:
    """A clickable name that notifies the user, even if they have no @username."""
    return f'<a href="tg://user?id={telegram_id}">{e(label)}</a>'


def war_title(t: Translator, war: War, round_number: int | None = None) -> str:
    if war.is_cwl:
        kind = t("kind_cwl_round", n=round_number) if round_number else t("kind_cwl")
    else:
        kind = t("kind_war")
    size = f"{war.team_size}×{war.team_size}"
    versus = t("stats_vs", name=f"<b>{e(war.opponent.name)}</b>")
    return f"<b>{e(war.clan.name)}</b> {versus} · {kind}, {size}"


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


def _member_line(
    t: Translator, war: War, member: WarMember, links: dict[str, Link], use_mentions: bool
) -> str:
    link = links.get(member.tag)
    name = mention(link.telegram_id, member.name) if use_mentions and link else e(member.name)
    suffix = t("member_left", n=war.attacks_left(member)) if war.attacks_per_member > 1 else ""
    return f"{member.map_position}. {name}{suffix}"


def missed_list(
    t: Translator, war: War, links: dict[str, Link], *, use_mentions: bool, ended: bool = False
) -> str:
    members = war.members_with_attacks_left()
    if not members:
        return t("all_attacked")
    lines = [t("missed_title_ended" if ended else "missed_title")]
    lines += [_member_line(t, war, m, links, use_mentions) for m in members]
    unlinked = sum(1 for m in members if m.tag not in links)
    if use_mentions and unlinked:
        lines.append("\n" + t("missed_unlinked", n=unlinked))
    return "\n".join(lines)


def missed_report(
    t: Translator, war: War, now: datetime, links: dict[str, Link], *, use_mentions: bool
) -> str:
    if war.state is WarState.PREPARATION:
        return f"{war_title(t, war)}\n{t('prep_no_attacks')}\n{timing(t, war, now)}"
    parts = [war_title(t, war)]
    if when := timing(t, war, now):
        parts.append(when)
    ended = war.state is WarState.ENDED
    parts += ["", missed_list(t, war, links, use_mentions=use_mentions, ended=ended)]
    return "\n".join(parts)


# --- notifications ---


def notify_preparation(t: Translator, war: War, now: datetime) -> str:
    return t("notify_prep", title=war_title(t, war), timing=timing(t, war, now))


def notify_battle_start(t: Translator, war: War, now: datetime, rules: str | None) -> str:
    text = t("notify_start", title=war_title(t, war), timing=timing(t, war, now))
    if rules:
        text += t("notify_rules", rules=e(rules))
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
        text += t("notify_end_missed", names=", ".join(e(m.name) for m in missed))
    return text


def dm_reminder(t: Translator, war: War, now: datetime, member: WarMember) -> str:
    left = war.attacks_left(member)
    head = t("dm_remind_one" if left == 1 else "dm_remind_many", name=e(member.name), n=left)
    body = t(
        "dm_remind_body",
        title=war_title(t, war),
        time=fmt_duration(t, war.end - now) if war.end else "?",
    )
    return f"{head}\n{body}"


# --- Clan War League ---


def cwl_round(t: Translator, rnd: CwlRound, now: datetime) -> str:
    header = t("cwl_header", season=e(rnd.group.season), n=rnd.round_number, total=len(rnd.group.rounds))
    return f"{header}\n\n{war_summary(t, rnd.war, now, round_number=rnd.round_number)}"


def cwl_table(t: Translator, group: CwlGroup, standings: list[CwlStanding], our_tag: str) -> str:
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = [t("cwl_table_title", season=e(group.season)), ""]
    for place, row in enumerate(standings, start=1):
        name = e(row.name)
        if row.tag == our_tag:
            name = f"<b>{name}</b> ⬅️"
        prefix = medals.get(place, f"{place}.")
        lines.append(f"{prefix} {name} — ⭐ {row.stars} · 💥 {row.destruction:.0f}% · 🏆 {row.wins}")
    lines.append("\n" + t("cwl_table_note"))
    return "\n".join(lines)


# --- accounts ---


def my_accounts(t: Translator, links: list[Link], wars: dict[str, War | None]) -> str:
    if not links:
        return t("accounts_none")
    lines = [t("accounts_title"), ""]
    for link in links:
        mark = "✅" if link.verified else "▫️"
        lines.append(f"{mark} {e(link.player_name or link.player_tag)} <code>{e(link.player_tag)}</code>")
        war = wars.get(link.player_tag)
        if war is None or war.state not in (WarState.IN_WAR, WarState.ENDED):
            continue
        member = war.find_member(link.player_tag)
        if member is None:
            lines.append(t("acc_not_in_war"))
        elif not member.attacks:
            lines.append(t("acc_no_attacks", n=war.attacks_left(member)))
        else:
            lines += [f"    ⭐{atk.stars} · {atk.destruction:.0f}%" for atk in member.attacks]
            if left := war.attacks_left(member):
                lines.append(t("acc_left", n=left))
    if any(not link.verified for link in links):
        lines.append("\n" + t("acc_unverified_hint"))
    return "\n".join(lines)


# --- stats ---

STATS_TOP = 3  # the rest is folded so that the table doesn't flood the chat
STATS_MAX = 100  # per list: Telegram rejects messages over 500 blocks (table rows count) or 32768 characters
UPHILL_GAP = 3  # an attack this many places up the map is worth praise if it took two stars
WEAK_DESTRUCTION = 70  # two stars below this percentage is a weak attack
MISSED_MARKS = "🟢⚪🟡🟠🔴"  # Telegram can't color text
Attendance = list[tuple[str, dict[str, tuple[str, int, int]]]]  # (date, WarAttendance.members), oldest first
# Invisible direction marks: left in a name, they could reorder the whole table row.
BIDI_MARKS = dict.fromkeys([0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)])


def _stats_name(name: str) -> str:
    return e(" ".join(name.translate(BIDI_MARKS).split()))


def _fold(summary: str, body: str) -> str:
    return f"<details><summary>{summary}</summary>{body}</details>"


def _stats_table(t: Translator, ranked: list[PlayerStats], attacks: list[WarAttack]) -> str:
    """Every player with the result of each attack; over several wars, stars are summed up."""

    def result(stars: int, destruction: float, count: int) -> str:
        if not count:
            return '<td colspan="2" align="right">–</td>'
        # Separate cells, so that stars and percentages line up between rows.
        return f'<td align="right"><b>{stars}</b>⭐</td><td align="right">{destruction / count:.0f}%</td>'

    own: dict[tuple[str, int], list[WarAttack]] = {}
    for a in attacks:
        own.setdefault((a.tag, a.number), []).append(a)
    # Without a snapshot of every war the attacks are not all known: show one column of totals.
    complete = len(attacks) == sum(p.attacks_used for p in ranked)
    # Two attacks per war, one in CWL; an attack nobody made still gets its column.
    per_war = 2 if any(p.attacks_allowed > p.wars for p in ranked) else 1
    numbers = range(1, per_war + 1) if complete else []
    heads = [t("stats_col_attack", n=n) for n in numbers] or [t("stats_col_total")]
    head = "".join(f'<th colspan="2" align="right">{h}</th>' for h in heads)
    head = f'<tr><th align="right">№</th><th align="left">{t("stats_col_player")}</th>{head}</tr>'
    rows = []
    for place, p in enumerate(ranked[:STATS_MAX], start=1):
        made = [own.get((p.tag, n), []) for n in numbers]
        cells = [result(sum(a.stars for a in m), sum(a.destruction for a in m), len(m)) for m in made]
        cells = cells or [result(p.stars, p.destruction, p.attacks_used)]
        rows.append(
            f'<tr><td align="right">{place}</td><td align="left">{_stats_name(p.name)}</td>'
            f"{''.join(cells)}</tr>"
        )
    text = f"<table striped compact>{head}{''.join(rows[:STATS_TOP])}</table>"
    if rest := rows[STATS_TOP:]:
        body = f"<table striped compact>{head}{''.join(rest)}</table>"
        if len(ranked) > STATS_MAX:
            body += f"<p>{t('stats_more', n=len(ranked) - STATS_MAX)}</p>"
        text += _fold(t("stats_more", n=len(ranked) - STATS_TOP), body)
    if not numbers or any(p.wars > 1 for p in ranked):
        text += f"<footer>{t('stats_legend')}</footer>"
    return text


def _cap(t: Translator, items: list[str]) -> list[str]:
    rest = len(items) - STATS_MAX
    return items if rest <= 0 else [*items[:STATS_MAX], t("stats_more", n=rest)]


def _attackers(t: Translator, attacks: list[WarAttack]) -> str:
    """`Ann ×2, Bob`: who made these attacks, the most frequent first."""
    names = {a.tag: _stats_name(a.name) for a in attacks}
    counts = Counter(a.tag for a in attacks).most_common()
    return ", ".join(_cap(t, [names[tag] + (f" ×{n}" if n > 1 else "") for tag, n in counts]))


def _uphill_lines(attacks: list[WarAttack]) -> list[str]:
    """One line per player with the three best attacks, the strongest players first."""
    players: dict[str, list[WarAttack]] = {}
    for a in sorted(
        (a for a in attacks if a.stars >= 2 and a.position - a.target >= UPHILL_GAP),
        key=lambda a: (a.stars, a.position - a.target),
        reverse=True,
    ):
        players.setdefault(a.tag, []).append(a)
    lines = []
    for own in players.values():
        best = ", ".join(f"{a.position} → {a.target} ({a.stars}⭐)" for a in own[:3])
        more = f" +{len(own) - 3}" if len(own) > 3 else ""
        lines.append(f"<b>{_stats_name(own[0].name)}</b>: {best}{more}")
    return lines


def _missed_level(wars: list[tuple[int, int] | None]) -> int:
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


def _missed_table(t: Translator, attendance: Attendance) -> str:
    """Players who keep skipping attacks, the worst first. Empty when there is nobody to show."""
    names = {tag: name for _, members in attendance for tag, (name, _, _) in members.items()}
    found = []
    for tag, name in names.items():
        wars = [members[tag][1:] if tag in members else None for _, members in attendance]
        if level := _missed_level(wars):
            found.append((level, sum(war[1] for war in wars if war), name, wars))
    if not found:
        return ""
    found.sort(key=lambda item: item[:2], reverse=True)
    dates = "".join(f'<th align="right">{date}</th>' for date, _ in attendance)
    rows = [f'<tr><th align="left">{t("stats_col_player")}</th>{dates}</tr>']
    for level, _, name, wars in found[:STATS_MAX]:
        cells = ["·" if war is None else f"<b>−{war[1]}</b>" if war[1] else "✅" for war in wars]
        rows.append(
            f'<tr><td align="left">{MISSED_MARKS[level - 1]} {_stats_name(name)}</td>'
            + "".join(f'<td align="right">{cell}</td>' for cell in cells)
            + "</tr>"
        )
    body = f"<table striped compact>{''.join(rows)}</table>"
    if len(found) > STATS_MAX:
        body += f"<p>{t('stats_more', n=len(found) - STATS_MAX)}</p>"
    return _fold(t("stats_missed_title", n=len(found)), f"{body}<footer>{t('stats_missed_legend')}</footer>")


def clan_stats(
    t: Translator,
    clan_name: str,
    record: WarRecord,
    players: list[PlayerStats],
    attacks: list[WarAttack],
    attendance: Attendance,
    *,
    season: str | None = None,
) -> str:
    title = (
        t("stats_title_cwl", clan=e(clan_name), season=e(season))
        if season
        else t("stats_title", clan=e(clan_name), n=record.wars)
    )
    record_line = t("stats_record", wins=record.wins, losses=record.losses, ties=record.ties)
    # <p> and <table> exist only in Telegram's rich messages: see helpers.rich()
    blocks = [f"<p>{title}<br>{record_line}</p>"]

    ranked = sorted(players, key=lambda p: (p.stars, p.avg_destruction), reverse=True)
    flawless = [p for p in ranked if p.perfect]
    perfect: dict[int, list[str]] = {}
    for p in flawless[:STATS_MAX]:
        perfect.setdefault(p.stars, []).append(_stats_name(p.name))
    if perfect:
        lines = [t("stats_perfect", n=len(flawless))]
        lines += [f"<b>{stars}⭐</b>: {', '.join(names)}" for stars, names in perfect.items()]
        if len(flawless) > STATS_MAX:
            lines.append(t("stats_more", n=len(flawless) - STATS_MAX))
        blocks.append(f"<blockquote>{'<br>'.join(lines)}</blockquote>")

    blocks.append(_stats_table(t, ranked, attacks))

    if lines := _uphill_lines(attacks):
        blocks.append(_fold(t("stats_uphill", n=len(lines)), f"<p>{'<br>'.join(_cap(t, lines))}</p>"))
    for key, group in (
        ("stats_great", [a for a in attacks if a.stars == 3 and not a.cleanup]),
        ("stats_cleanup", [a for a in attacks if a.cleanup]),
        ("stats_weak", [a for a in attacks if a.stars == 2 and a.destruction < WEAK_DESTRUCTION]),
        ("stats_awful", [a for a in attacks if a.stars < 2]),
    ):
        if group:
            blocks.append(_fold(t(key, n=len(group)), f"<p>{_attackers(t, group)}</p>"))

    if table := _missed_table(t, attendance):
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
        avg=f"{stars / used:.2f}" if used else "0",
        destruction=f"{sum(w.destruction for w in wars) / used:.0f}" if used else "0",
        triples=sum(w.triples for w in wars),
        missed=sum(w.attacks_allowed - w.attacks_used for w in wars),
    )
    lines = [t("stats_player_title", name=e(name), tag=e(tag), n=len(wars)), totals, ""]
    for w in wars:
        kind = t("kind_cwl") if w.is_cwl else t("kind_war")
        mark = "❗" if w.attacks_used < w.attacks_allowed else "•"
        lines.append(
            f"{mark} {w.ended_at[:10]} {t('stats_vs', name=e(w.opponent_name))} ({kind}) — "
            f"⭐{w.stars} · {t('stats_attacks', used=w.attacks_used, allowed=w.attacks_allowed)}"
        )
    return "\n".join(lines)


# --- settings ---


def _flag(value: bool) -> str:
    return "✅" if value else "❌"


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
            f"{_flag(chat.mention_players)} {t('opt_mentions')}",
            t("settings_autodelete", value=autodelete),
            t("settings_rules", value=t("rules_set") if chat.rules else t("rules_none")),
        ]
    )
