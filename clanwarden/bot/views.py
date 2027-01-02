"""Building replies shared by commands and menu buttons.

The same information is available both as a command (/war) and as a menu
button. Both entry points call the functions below, so the logic isn't duplicated.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime

from clanwarden import texts
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.coc.models import War, WarState, parse_time
from clanwarden.db import Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import LOCAL_TZ
from clanwarden.services.wars import WarService


def _now() -> datetime:
    return datetime.now(UTC)


async def _kicked_next(
    t: Translator, wars: WarService, clan_tag: str, shown: War, kicked: Collection[str]
) -> str:
    """During a CWL battle the next round is already being prepared, and its line-up is different."""
    if not kicked or not shown.cwl_season or shown.state is not WarState.IN_WAR:
        return ""
    _, rounds = await wars.cwl_rounds(clan_tag) or (None, [])
    return "".join(
        texts.kicked_block(t, r.war, kicked, "kicked_next_round")
        for r in rounds
        if r.war.state is WarState.PREPARATION
    )


async def view_war(t: Translator, wars: WarService, clan_tag: str, kicked: Collection[str] = ()) -> str:
    cwl = await wars.current_cwl(clan_tag)
    if cwl and cwl.war.state.is_active:
        return texts.cwl_round(t, cwl, _now(), kicked) + await _kicked_next(
            t, wars, clan_tag, cwl.war, kicked
        )
    if war := await wars.regular_war(clan_tag):
        return texts.war_page(t, war, _now(), kicked=kicked)
    if cwl:
        return texts.cwl_round(t, cwl, _now(), kicked)
    return t("not_in_war_long")


async def view_missed(t: Translator, wars: WarService, clan_tag: str, kicked: Collection[str] = ()) -> str:
    war = await wars.war_for_display(clan_tag)
    if not war:
        return t("not_in_war")
    # No pings for an on-demand command — mentions belong in the scheduled reminder.
    return texts.missed_report(t, war, _now(), kicked) + await _kicked_next(t, wars, clan_tag, war, kicked)


async def view_cwl(t: Translator, wars: WarService, clan_tag: str, kicked: Collection[str] = ()) -> str:
    rnd = await wars.current_cwl(clan_tag)
    if not rnd:
        return t("not_in_cwl")
    return texts.cwl_round(t, rnd, _now(), kicked) + await _kicked_next(t, wars, clan_tag, rnd.war, kicked)


async def view_cwl_table(t: Translator, wars: WarService, clan_tag: str) -> str:
    result = await wars.cwl_standings(clan_tag)
    if not result:
        return t("not_in_cwl")
    group, standings = result
    return texts.cwl_table(t, group, standings, clan_tag)


DEFAULT_STATS_WARS = 10
MAX_STATS_WARS = 50
MISSED_WARS = 5  # the missed attacks table always covers the same number of last wars


async def recent_attendance(db: Database, clan_tag: str) -> texts.Attendance:
    attendance = []
    for war in await db.attendance(clan_tag, MISSED_WARS):
        date = (
            datetime.fromisoformat(war.ended_at).astimezone(LOCAL_TZ).strftime("%d.%m")
            if war.ended_at
            else "?"
        )
        attendance.append((date, war.members))
    return attendance


async def view_stats(
    t: Translator, db: Database, coc: CocClient, clan_tag: str, args: list[str], kicked: Collection[str] = ()
) -> str:
    """Clan stats: `/stats`, `/stats 20` (number of wars), `/stats cwl` (current CWL season)."""
    limit = DEFAULT_STATS_WARS
    for arg in args:
        if arg.isdigit():
            limit = max(1, min(int(arg), MAX_STATS_WARS))

    season = None
    if "cwl" in (a.lower() for a in args):
        season = await db.latest_cwl_season(clan_tag)
        if not season:
            return t("stats_cwl_empty")
        limit = MAX_STATS_WARS  # the season filter already narrows it down to at most 7 wars

    record = await db.war_record(clan_tag, limit, cwl_season=season)
    if not record.wars:
        return t("stats_empty")
    players = await db.clan_player_stats(clan_tag, limit, cwl_season=season)
    attendance = await recent_attendance(db, clan_tag)
    attacks = await db.war_attacks(clan_tag, limit, cwl_season=season)
    places = await db.war_places(clan_tag, season)
    try:
        clan_name = (await coc.get_clan(clan_tag)).name
    except CocApiError:
        clan_name = clan_tag
    return texts.clan_stats(
        t, clan_name, record, players, attacks, attendance, places, season=season, kicked=kicked
    )


async def view_warlog(t: Translator, coc: CocClient, clan_tag: str, limit: int) -> str:
    """Last `limit` wars from the public war log. Totals only, no per-player data."""
    items = (await coc.get_warlog(clan_tag))[:limit]
    if not items:
        return t("warlog_empty")
    try:
        clan_name = (await coc.get_clan(clan_tag)).name
    except CocApiError:
        clan_name = clan_tag
    marks = {"win": "🏆", "lose": "💀", "tie": "🤝"}
    rows = []
    for item in items:
        mine, theirs = item.get("clan", {}), item.get("opponent", {})
        when = parse_time(item.get("endTime"))
        date = when.astimezone(LOCAL_TZ).strftime("%d.%m") if when else "?"
        if not theirs.get("name"):  # a CWL season is one entry without an opponent or a result
            rows.append([date, t("kind_cwl"), str(mine.get("stars", 0)), "–"])
            continue
        mark = marks.get(item.get("result"), "▫️")
        rows.append(
            [
                date,
                f"{mark} {texts.clean_name(theirs.get('name', '?'))}",
                f"{mine.get('stars', 0)}:{theirs.get('stars', 0)}",
                f"{mine.get('destructionPercentage', 0):.1f}:{theirs.get('destructionPercentage', 0):.1f}%",
            ]
        )
    title = t("warlog_title", clan=texts.e(clan_name), n=len(items))
    table = texts.grid([t("col_date"), t("col_opponent"), "⭐", "💥"], rows)
    return f"<p>{title}</p>{table}<footer>{t('warlog_note')}</footer>"


async def view_player_stats(t: Translator, db: Database, player_tag: str) -> str:
    wars = await db.player_wars(player_tag, DEFAULT_STATS_WARS)
    if not wars:
        return t("stats_player_empty", tag=texts.e(player_tag))
    name = await db.player_name(player_tag) or player_tag
    return texts.player_stats(t, player_tag, name, wars)


async def view_me(t: Translator, wars: WarService, db: Database, client: CocClient, user_id: int) -> str:
    links = await db.user_links(user_id)
    # Accounts of one player may be in different clans, so each account gets its own clan's war.
    by_account: dict[str, War | None] = {}
    for link in links:
        try:
            player = await client.get_player(link.player_tag)
            by_account[link.player_tag] = await wars.war_for_display(player.clan.tag) if player.clan else None
        except CocApiError:
            continue
    return texts.my_accounts(t, links, by_account)
