"""Reminders respect the clan's night (Kyiv time). Winter: Kyiv is UTC+2."""

from datetime import UTC, datetime

from clanwarden.services.notifications import (
    find_timezone,
    is_quiet,
    kyiv_difference,
    reminder_due,
    reminder_start,
)


def at(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def test_quiet_hours_are_kyiv_22_to_08():
    assert is_quiet(at(2026, 12, 30, 20, 30))  # 22:30 Kyiv
    assert not is_quiet(at(2026, 12, 30, 18, 0))  # 20:00 Kyiv
    assert is_quiet(at(2026, 12, 30, 5, 59))  # 07:59 Kyiv
    assert not is_quiet(at(2026, 12, 30, 6, 0))  # 08:00 Kyiv


def test_daytime_window_is_unchanged():
    end = at(2026, 12, 30, 12, 0)  # 14:00 Kyiv
    assert reminder_start(end, 3) == at(2026, 12, 30, 9, 0)  # 11:00 Kyiv
    assert reminder_due(at(2026, 12, 30, 10, 0), end, 3)
    assert not reminder_due(at(2026, 12, 30, 8, 59), end, 3)  # window not open yet
    assert not reminder_due(at(2026, 12, 30, 12, 0), end, 3)  # the war is over


def test_window_opening_at_night_moves_to_the_evening_before():
    # The war ends at 01:00 Kyiv on 31 Dec. The 3-hour window would open at 22:00 — quiet.
    end = at(2026, 12, 30, 23, 0)
    assert reminder_start(end, 3) == at(2026, 12, 30, 18, 0)  # 20:00 Kyiv, same evening
    assert reminder_due(at(2026, 12, 30, 18, 30), end, 3)
    assert not reminder_due(at(2026, 12, 30, 20, 30), end, 3)  # 22:30 Kyiv is quiet


def test_window_opening_in_early_morning_moves_to_the_previous_evening():
    # The war ends at 04:00 Kyiv on 31 Dec. The window would open at 01:00 — quiet.
    end = at(2026, 12, 31, 2, 0)
    assert reminder_start(end, 3) == at(2026, 12, 30, 18, 0)  # 20:00 Kyiv on 30 Dec
    assert reminder_due(at(2026, 12, 30, 19, 0), end, 3)
    assert not reminder_due(at(2026, 12, 31, 0, 30), end, 3)  # 02:30 Kyiv is quiet


def test_time_zone_by_city():
    assert find_timezone("Toronto") == "America/Toronto"
    assert find_timezone(" new york ") == "America/New_York"
    assert find_timezone("europe/warsaw") == "Europe/Warsaw"
    assert find_timezone("Торонто") is None
    assert find_timezone("GMT+5") is None  # the IANA sign is inverted
    assert find_timezone("../etc/passwd") is None


def test_difference_from_kyiv():
    winter = datetime(2027, 1, 2, 12, tzinfo=UTC)
    zones = ("Europe/Kyiv", "Europe/Warsaw", "Europe/London", "America/Toronto", "Asia/Kolkata")
    assert [kyiv_difference(zone, winter) for zone in zones] == ["", "−1", "−2", "−7", "+3:30"]
    # Cities that share a button share the time all year round.
    for group in (
        ("Europe/Warsaw", "Europe/Prague", "Europe/Berlin"),
        ("America/Toronto", "America/New_York"),
    ):
        for month in range(1, 13):
            moment = datetime(2027, month, 20, 12, tzinfo=UTC)
            assert len({kyiv_difference(zone, moment) for zone in group}) == 1
    # America changes its clocks two weeks before Europe.
    assert kyiv_difference("America/Toronto", datetime(2027, 3, 20, 12, tzinfo=UTC)) == "−6"
