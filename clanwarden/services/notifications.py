"""Which notifications are due.

This is a pure function: in — a war, the current time, chat settings and what
has already been sent; out — a list of events. No API or Telegram calls, so
every edge case is covered by plain unit tests.

Why not a "fire in 3 hours" timer: the bot may restart, the server may have
been down, the war may have started before the bot joined the group. The
"look at the current state on every poll and check the journal" approach
survives all of that: each event is sent exactly once, as soon as its window opens.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo, available_timezones

from clanwarden.coc.models import War, WarState
from clanwarden.db import ChatSettings

# Reminders are for people, so they respect the clan's local night. Kyiv time,
# not the server's: the community lives there. A player abroad can set their own
# zone for personal reminders with /timezone.
LOCAL_TZ = ZoneInfo("Europe/Kyiv")
QUIET_FROM_HOUR = 22  # no reminders from 22:00 ...
QUIET_TO_HOUR = 8  # ... until 08:00
EVENING_HOUR = 20  # a window that would open at night opens here instead


class Event(StrEnum):
    PREPARATION = "prep"  # opponent found, preparation day
    BATTLE_START = "start"  # battle day started
    REMINDER = "remind"  # N hours left and some attacks are unused
    TARGETS = "targets"  # the last hours: which bases are still open
    WAR_END = "end"  # war results


# How "stale" an event may be and still be worth sending. If the bot joins a
# group 10 hours into a war, "the war has started" is no longer useful; one
# hour in, it still is.
BATTLE_START_GRACE = timedelta(hours=2)
WAR_END_GRACE = timedelta(hours=6)
TARGETS_WINDOW = timedelta(hours=3)  # by then the clan rules let everyone attack any base


def plan_events(
    war: War,
    now: datetime,
    *,
    remind_hours: int,
    enabled: set[Event],
    already_sent: set[str],
) -> list[Event]:
    events: list[Event] = []

    def want(event: Event, condition: bool) -> None:
        if condition and event in enabled and event.value not in already_sent:
            events.append(event)

    if war.state is WarState.PREPARATION:
        want(Event.PREPARATION, war.start is None or now < war.start)

    elif war.state is WarState.IN_WAR:
        recent_start = war.start is not None and now - war.start <= BATTLE_START_GRACE
        want(Event.BATTLE_START, recent_start)

        if war.end is not None:
            due = reminder_due(now, war.end, remind_hours)
            can_attack = bool(war.members_with_attacks_left())
            want(Event.REMINDER, due and can_attack)
            want(
                Event.TARGETS,
                # Never earlier, even for a war that ends at night: earlier the bases aren't free yet.
                timedelta(0) < war.end - now <= TARGETS_WINDOW and can_attack and bool(war.open_targets()),
            )

    elif war.state is WarState.ENDED:
        want(Event.WAR_END, war.end is None or now - war.end <= WAR_END_GRACE)

    return events


# Offered as buttons by /timezone; the values name the i18n keys. Any other city can be typed.
# Vancouver, Calgary and Winnipeg stopped changing clocks in 2026, so they no longer go together
# with Los Angeles, Denver and Chicago.
ZONES = {
    "Europe/Kyiv": "tz_kyiv",
    "Europe/Warsaw": "tz_europe",
    "Europe/London": "tz_london",
    "America/Toronto": "tz_toronto",
    "America/Chicago": "tz_chicago",
    "America/Edmonton": "tz_edmonton",
    "America/Vancouver": "tz_vancouver",
    "America/Los_Angeles": "tz_los_angeles",
}


def kyiv_difference(zone: str, now: datetime) -> str:
    """`−7`, `+3:30`, or an empty string for Kyiv time. It moves for a few weeks a year: clocks
    change on different dates in Europe and America."""
    local, kyiv = now.astimezone(ZoneInfo(zone)).utcoffset(), now.astimezone(LOCAL_TZ).utcoffset()
    minutes = int((local - kyiv).total_seconds()) // 60
    if not minutes:
        return ""
    hours, rest = divmod(abs(minutes), 60)
    return f"{'−' if minutes < 0 else '+'}{hours}" + (f":{rest:02}" if rest else "")


def find_timezone(text: str) -> str | None:
    """`Toronto`, `new york` or `America/Toronto` → the IANA name."""
    wanted = "_".join(text.split()).lower()
    # Etc/GMT+5 means UTC-5: the inverted sign would silently shift reminders the wrong way.
    names = sorted(name for name in available_timezones() if not name.startswith("Etc/"))
    for name in names:
        if name.lower() == wanted:
            return name
    return next((name for name in names if name.lower().endswith("/" + wanted)), None)


def is_quiet(moment: datetime, tz: ZoneInfo = LOCAL_TZ) -> bool:
    hour = moment.astimezone(tz).hour
    return hour >= QUIET_FROM_HOUR or hour < QUIET_TO_HOUR


def reminder_start(end: datetime, remind_hours: int, tz: ZoneInfo = LOCAL_TZ) -> datetime:
    """When the reminder window opens.

    A window that would open at night moves to 20:00 of the evening before the
    war ends, so the last reminder isn't lost and nobody is woken up.
    """
    start = end - timedelta(hours=remind_hours)
    if not is_quiet(start, tz):
        return start
    local = start.astimezone(tz)
    evening = local.replace(hour=EVENING_HOUR, minute=0, second=0, microsecond=0)
    if local.hour < QUIET_TO_HOUR:  # early morning: the evening was the day before
        evening -= timedelta(days=1)
    return evening.astimezone(UTC)


def reminder_due(now: datetime, end: datetime, remind_hours: int, tz: ZoneInfo = LOCAL_TZ) -> bool:
    return reminder_start(end, remind_hours, tz) <= now < end and not is_quiet(now, tz)


def enabled_events(chat: ChatSettings) -> set[Event]:
    flags = {
        Event.PREPARATION: chat.notify_prep,
        Event.BATTLE_START: chat.notify_start,
        Event.REMINDER: chat.notify_remind,
        Event.TARGETS: chat.notify_remind,
        Event.WAR_END: chat.notify_end,
    }
    return {event for event, on in flags.items() if on}


def dm_event_key(player_tag: str) -> str:
    """Journal key for a personal reminder: one per player account in the war."""
    return f"{Event.REMINDER.value}:{player_tag}"
