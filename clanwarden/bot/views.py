"""Building replies shared by commands and menu buttons.

The same information is available both as a command (/war) and as a menu
button. Both entry points call the functions below, so the logic isn't duplicated.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime

from clanwarden import texts
from clanwarden.bot.helpers import api_error_key
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.coc.models import War, WarState, parse_time
from clanwarden.db import Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import LOCAL_TZ
from clanwarden.services.raids import raided_elsewhere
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


async def view_targets(t: Translator, wars: WarService, clan_tag: str) -> str:
    war = await wars.war_for_display(clan_tag)
    return texts.targets_page(t, war, _now()) if war else t("not_in_war")


async def view_raid(t: Translator, coc: CocClient, clan_tag: str, other_clans: list[str]) -> str:
    raid = await coc.get_raid_weekend(clan_tag)
    if not raid:
        return t("raid_none")
    clan = await coc.get_clan(clan_tag)
    players = raid.with_clan(clan, await raided_elsewhere(coc, raid, other_clans))
    return texts.raid_page(t, clan.name, raid, players, _now())


async def view_cwl(t: Translator, wars: WarService, clan_tag: str, kicked: Collection[str] = ()) -> str:
    rnd = await wars.current_cwl(clan_tag)
    if not rnd:
        return t("not_in_cwl")
    return texts.cwl_round(t, rnd, _now(), kicked) + await _kicked_next(t, wars, clan_tag, rnd.war, kicked)


async def view_cwl_table(t: Translator, wars: WarService, clan_tag: str) -> str:
    result = await wars.cwl_standings(clan_tag)
    if not result:
        return t("not_in_cwl")
    group, standings, missing = result
    return texts.cwl_table(t, group, standings, clan_tag, missing)


PLAYER_STATS_WARS = 10
CWL_SEASON_WARS = 50  # the season filter already narrows it down to at most 7 wars
MISSED_WARS = 5  # the missed attacks table covers as many last wars, or the whole CWL season


async def recent_attendance(db: Database, clan_tag: str, season: str | None = None) -> texts.Attendance:
    attendance = []
    for war in await db.attendance(clan_tag, CWL_SEASON_WARS if season else MISSED_WARS, season):
        date = (
            datetime.fromisoformat(war.ended_at).astimezone(LOCAL_TZ).strftime("%d.%m")
            if war.ended_at
            else "?"
        )
        attendance.append((date, war.members))
    return attendance


async def view_stats(
    t: Translator, db: Database, coc: CocClient, clan_tag: str, period: str, kicked: Collection[str] = ()
) -> str:
    """Clan stats for a period: a number of the last wars or "cwl" (current CWL season)."""
    season = None
    if period == "cwl":
        season = await db.latest_cwl_season(clan_tag)
        if not season:
            return t("stats_cwl_empty")
        limit = CWL_SEASON_WARS
    else:
        limit = int(period)

    record = await db.war_record(clan_tag, limit, cwl_season=season)
    if not record.wars:
        return t("stats_empty")
    players = await db.clan_player_stats(clan_tag, limit, cwl_season=season)
    attendance = await recent_attendance(db, clan_tag, season)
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
    wars = await db.player_wars(player_tag, PLAYER_STATS_WARS)
    if not wars:
        return t("stats_player_empty", tag=texts.e(player_tag))
    name = await db.player_name(player_tag) or player_tag
    return texts.player_stats(t, player_tag, name, wars)


async def view_health(
    t: Translator, db: Database, coc: CocClient, wars: WarService, clans: list[str], now: datetime
) -> str:
    found = []
    for clan_tag in clans:
        last_ok = wars.last_ok.get(clan_tag)
        try:
            clan = await coc.get_clan(clan_tag)
        except CocApiError as exc:
            found.append(texts.ClanHealth(clan_tag, last_ok, error=api_error_key(exc)))
            continue
        links = await db.links_for_tags([m.tag for m in clan.members])
        recipients = await db.dm_recipients(list({link.telegram_id for link in links.values()}))
        reachable = sum(link.telegram_id in recipients for link in links.values())
        found.append(
            texts.ClanHealth(
                clan.name, last_ok, None, clan.war_log_public, len(clan.members), len(links), reachable
            )
        )
    return texts.health_page(t, found, now)


async def view_links(t: Translator, db: Database, coc: CocClient, clan_tag: str) -> str:
    clan = await coc.get_clan(clan_tag)
    links = await db.links_for_tags([m.tag for m in clan.members])
    return texts.links_page(t, clan.name, [(m.name, m.tag) for m in clan.members], links)
