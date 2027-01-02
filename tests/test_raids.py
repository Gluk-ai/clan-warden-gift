"""Clan Capital raid weekends: the page and the single Sunday reminder."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from clanwarden import texts
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.coc.models import Clan, ClanMember, RaidWeekend
from clanwarden.i18n import Translator
from clanwarden.services.raids import Raids
from tests.factories import api_time
from tests.test_bot_smoke import GROUP_ID, env  # noqa: F401
from tests.test_player_flow import MAIN, two_clans  # noqa: F401

EN = Translator("en")
END = datetime(2027, 1, 4, 7, tzinfo=UTC)  # Monday, 09:00 in Kyiv
SUNDAY_EVENING = END - timedelta(hours=14)  # 19:00 in Kyiv


def raider(tag, name, attacks, bonus=0, looted=1000):
    return {
        "tag": tag,
        "name": name,
        "attacks": attacks,
        "attackLimit": 5,
        "bonusAttackLimit": bonus,
        "capitalResourcesLooted": looted,
    }


def weekend(state="ongoing", raiders=None):
    raiders = raiders or [
        raider("#A", "Done", 6, 1, 90000),
        raider("#B", "Bonus", 5, 1),
        raider("#G", "Gone", 1),
    ]
    return RaidWeekend.from_api(
        {
            "state": state,
            "startTime": api_time(END - timedelta(days=3)),
            "endTime": api_time(END),
            "capitalTotalLoot": 1234567,
            "members": raiders,
        }
    )


MEMBERS = {"#A": "Done", "#B": "Bonus", "#Z": "Zero <b>", "#M": "Moved"}
CLAN = Clan(MAIN, "Our <Clan>", 10, True, tuple(ClanMember(tag, n, "member") for tag, n in MEMBERS.items()))


def test_page_during_and_after_the_weekend():
    raid = weekend()
    page = texts.raid_page(EN, CLAN.name, raid, raid.with_clan(CLAN), SUNDAY_EVENING)
    assert "1 234 567" in page and "Our &lt;Clan&gt;" in page and "14h" in page
    assert page.index("Zero &lt;b&gt;") < page.index("Bonus") and "0/5" in page and "5/6" in page
    assert "Done" not in page and "Gone" not in page  # nothing left; not in the clan anymore

    # The API may still say "ongoing" for a while. Newcomers aren't blamed for a weekend they missed.
    for over in (weekend("ended"), raid):
        page = texts.raid_page(EN, CLAN.name, over, over.with_clan(CLAN), END + timedelta(minutes=5))
        assert "No raids right now" in page and "Zero" not in page
        assert page.index("Done") < page.index("Gone")


async def test_one_reminder_on_sunday_evening(two_clans):  # noqa: F811
    _, db = two_clans
    sent = []

    class Bot:
        async def send_message(self, chat_id, text, **kwargs):
            sent.append((chat_id, text))
            return SimpleNamespace(message_id=1)

    class Coc:
        async def get_raid_weekend(self, tag):
            return weekend(raiders=None if tag == MAIN else [raider("#M", "Moved", 5)])

        async def get_clan(self, tag):
            return CLAN if tag == MAIN else replace(CLAN, members=())

    await db.save_link("#Z", 42, "Zero", False)
    raids = Raids(Bot(), db, Coc())
    await raids.tick(SUNDAY_EVENING - timedelta(hours=1))
    assert sent == []
    await db.toggle_chat_flag(GROUP_ID, "notify_raid")
    await raids.tick(SUNDAY_EVENING)
    assert sent == []
    await db.toggle_chat_flag(GROUP_ID, "notify_raid")
    for hours in (0, 1, 13.5):
        await Raids(Bot(), db, Coc()).tick(SUNDAY_EVENING + timedelta(hours=hours))
    ((chat_id, text),) = sent
    assert chat_id == GROUP_ID and "end in 14h" in text
    assert '<a href="tg://user?id=42">Zero &lt;b&gt;</a> — 0/5' in text and "Done" not in text
    assert "Moved" not in text  # has already raided in the reserve clan


async def test_incomplete_answers(monkeypatch):
    client = CocClient("token")
    answer = {"state": "ongoing", "endTime": api_time(END), "capitalTotalLoot": None}

    async def get(path, ttl=None):
        return {"items": [answer]}

    monkeypatch.setattr(client, "_get", get)
    assert (await client.get_raid_weekend("#OURS")).members == ()  # nobody has started yet
    answer["members"] = [{**raider("#A", "A", 5), "bonusAttackLimit": None, "capitalResourcesLooted": None}]
    assert (await client.get_raid_weekend("#OURS")).members[0].left == 0
    answer |= {"members": None, "capitalTotalLoot": 5000}  # somebody did attack, but who?
    with pytest.raises(CocApiError):
        await client.get_raid_weekend("#OURS")
