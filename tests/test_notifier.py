"""End-to-end test of the notification loop: real database, stubbed Telegram and API."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from clanwarden.coc.client import AccessDenied
from clanwarden.coc.models import War
from clanwarden.db import Database
from clanwarden.services.notifier import Notifier
from clanwarden.services.wars import WarService
from tests.factories import NOW, clan, member, war_json


class FakeBot:
    def __init__(self):
        self.sent: list[tuple[int, str, int | None]] = []
        self.buttons: dict[int, list[str]] = {}
        self.silent: list[bool] = []

    async def me(self):
        return SimpleNamespace(username="cocwarbot")

    async def send_message(self, chat_id, text, message_thread_id=None, **kwargs):
        self.sent.append((chat_id, text, message_thread_id))
        self.silent.append(kwargs.get("disable_notification"))
        if markup := kwargs.get("reply_markup"):
            self.buttons.setdefault(chat_id, []).append(markup.inline_keyboard[0][0].url)
        return SimpleNamespace(message_id=len(self.sent))

    async def send_rich_message(self, chat_id, rich_message, message_thread_id=None, **kwargs):
        return await self.send_message(chat_id, rich_message.html, message_thread_id, **kwargs)


class FakeWars:
    def __init__(self, wars):
        self.wars = wars
        self.calls = 0

    async def active_wars(self, clan_tag):
        self.calls += 1
        return self.wars


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "test.db")
    await database.connect()
    yield database
    await database.close()


async def test_reminder_is_sent_once_with_mentions_and_dm(db):
    war = War.from_api(war_json(end_in=timedelta(hours=2)))
    await db.set_chat_clan(-100, "#OURS")
    await db.set_chat_thread(-100, 7)
    await db.save_link("#P2", 42, "Bob", verified=True)
    await db.mark_user_started(42)

    bot, wars = FakeBot(), FakeWars([war])
    notifier = Notifier(bot, db, wars, interval=60)

    await notifier.tick(now=NOW)
    group_msgs = [m for m in bot.sent if m[0] == -100]
    dm_msgs = [m for m in bot.sent if m[0] == 42]
    assert [m[2] for m in group_msgs] == [7, 7]  # the reminder and the open targets, into the right topic
    assert "Mallory" in group_msgs[1][1] and bot.silent[:2] == [False, True]  # one sound is enough
    assert "tg://user?id=42" in group_msgs[0][1]
    assert len(dm_msgs) == 1 and "Bob" in dm_msgs[0][1]
    assert bot.buttons[-100][0] == "https://t.me/cocwarbot?start=1" and 42 not in bot.buttons

    # Another poll (or a bot restart) duplicates nothing.
    await notifier.tick(now=NOW + timedelta(minutes=2))
    assert len(bot.sent) == 3


async def test_one_api_call_per_clan_for_many_chats(db):
    war = War.from_api(war_json("warEnded", end_in=-timedelta(minutes=10)))
    await db.set_chat_clan(-100, "#OURS")
    await db.set_chat_clan(-200, "#OURS")

    bot, wars = FakeBot(), FakeWars([war])
    await Notifier(bot, db, wars, interval=60).tick(now=NOW)

    assert wars.calls == 1
    assert sorted(m[0] for m in bot.sent) == [-200, -100]
    # The finished war is saved to history once, not once per chat.
    assert (await db.war_record("#OURS", limit=10)).wars == 1


async def test_personal_reminder_follows_the_players_time_zone(db):
    # Ends 1 Jan 12:09 UTC = 14:09 Kyiv = 07:09 Toronto; with 6 hours: 08:09 Kyiv, but 01:09 in Toronto.
    end = datetime(2027, 1, 1, 12, 9, tzinfo=UTC)
    war = War.from_api(war_json(end_in=end - NOW))
    await db.set_chat_clan(-100, "#OURS")
    await db._update_chat(-100, "remind_hours", 6)
    await db.save_link("#P2", 42, "Bob", verified=True)
    await db.mark_user_started(42)
    await db.set_user_timezone(42, "America/Toronto")
    bot = FakeBot()
    notifier = Notifier(bot, db, FakeWars([war]), interval=60)

    async def reminded(*moment):
        before = len(bot.sent)
        await notifier.tick(now=datetime(*moment, tzinfo=UTC))
        return [m[0] for m in bot.sent[before:] if "attack" in m[1].lower() or "атак" in m[1].lower()]

    assert 42 not in await reminded(2027, 1, 1, 0, 50)  # 19:50 in Toronto
    assert await reminded(2027, 1, 1, 1, 5) == [42]  # 20:05 in Toronto, the group is asleep
    assert await reminded(2027, 1, 1, 6, 15) == [-100]  # 08:15 in Kyiv: the group only


class OpponentsClient:
    """Only the opponent's side still knows the war."""

    def __init__(self, answer):
        self.answer = answer

    async def get_current_war(self, tag):
        assert tag == "#THEM"
        if isinstance(self.answer, Exception):
            raise self.answer
        return War.from_api(self.answer)


def _from_their_side(data):
    return {**data, "clan": data["opponent"], "opponent": data["clan"]}


async def _war_ends_while_the_bot_is_down(db, answer, back_after):
    """Bob (#P2) still had two attacks on the last poll; then our clan is already in the next war."""
    await db.set_chat_clan(-100, "#OURS")
    wars = WarService(OpponentsClient(answer))
    bot, polled = FakeBot(), [War.from_api(war_json(end_in=timedelta(hours=1)))]

    async def active_wars(clan_tag):
        return polled

    wars.active_wars = active_wars
    await Notifier(bot, db, wars, interval=60).tick(now=NOW)
    bot.sent.clear(), bot.silent.clear()
    polled[:] = [War.from_api(war_json("preparation", end_in=timedelta(hours=60)))]
    await db.mark_sent(-100, polled[0].key, "prep")
    for minutes in (0, 2):  # the second poll repeats nothing
        await Notifier(bot, db, wars, interval=60).tick(now=NOW + back_after + timedelta(minutes=minutes))
    return bot


async def test_missed_end_is_taken_from_the_opponents_side(db):
    ours = clan("#OURS", "Our Clan", [member("#P1", "Alice", 1, 2), member("#P2", "Bob", 2, 2)], stars=5)
    final = _from_their_side(war_json("warEnded", ours=ours, end_in=timedelta(hours=1)))
    bot = await _war_ends_while_the_bot_is_down(db, final, timedelta(hours=2))
    assert len(bot.sent) == 1 and "#P2" not in bot.sent[0][1] and bot.silent == [False]
    (war,) = await db.attendance("#OURS", 5)
    assert war.members == {"#P1": ("Alice", 2, 0), "#P2": ("Bob", 2, 0)}  # Bob did attack later
    assert (await db.war_record("#OURS", 5)).wins == 1


@pytest.mark.parametrize("answer", ["next war", "private log"])
async def test_unknown_result_blames_nobody(db, answer):
    known = {
        "next war": _from_their_side(war_json("preparation", end_in=timedelta(hours=50))),
        "private log": AccessDenied(403),
    }[answer]
    bot = await _war_ends_while_the_bot_is_down(db, known, timedelta(hours=11))  # 01:00 in Kyiv
    assert len(bot.sent) == 1 and bot.silent == [True]
    assert "невідомий" in bot.sent[0][1]
    assert await db.attendance("#OURS", 5) == []
    # The result turns up later, as the message promised: it is added without another message.
    wars = WarService(OpponentsClient(_from_their_side(war_json("warEnded", end_in=timedelta(hours=1)))))

    async def no_wars(clan_tag):
        return []

    wars.active_wars = no_wars
    await Notifier(bot, db, wars, interval=60).tick(now=NOW + timedelta(hours=12))
    assert len(bot.sent) == 1 and len(await db.attendance("#OURS", 5)) == 1


async def test_missed_end_of_a_cwl_war_keeps_its_season(db):
    data = war_json("warEnded", attacks_per_member=None)

    class Client:
        async def get_cwl_war(self, tag):
            return War.from_api(_from_their_side(data), is_cwl=True, war_tag=tag)

    await db.save_war_snapshot(War.from_api({**data, "state": "inWar"}, is_cwl=True, war_tag="#W1"))
    (war,) = await db.unfinished_wars("#OURS")
    final = await WarService(Client()).final_result(war)
    assert (final.key, final.clan.tag, final.cwl_season) == ("cwl:#W1", "#OURS", "2026-01")
    await db.save_war_snapshot(final)
    assert await db.unfinished_wars("#OURS") == []
