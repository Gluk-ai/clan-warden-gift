"""The question about players with bad attacks who are no longer in the group's clans."""

from datetime import timedelta
from types import SimpleNamespace

from aiogram.exceptions import TelegramForbiddenError

from clanwarden.bot.keyboards import LeftCb
from clanwarden.coc.client import CocApiError
from clanwarden.coc.models import War
from clanwarden.db import AWAY
from clanwarden.services.leavers import Leavers
from tests.factories import NOW, clan, member, war_json
from tests.test_bot_smoke import ADMIN_ID, GROUP_ID, PLAYER_ID, callback_update, env  # noqa: F401
from tests.test_player_flow import MAIN, RESERVE, two_clans  # noqa: F401

HOUR = timedelta(hours=1)
# NOW is 14:00 in Kyiv


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs):
        self.sent.append((text, reply_markup))
        return SimpleNamespace(message_id=1)


class FakeCoc:
    def __init__(self, members):
        self.members = members

    async def get_clan(self, tag):
        if self.members[tag] is None:
            raise CocApiError(500, "down")
        return SimpleNamespace(members=[SimpleNamespace(tag=m) for m in self.members[tag]])


async def _leavers(db):
    """Idle (#2PG) skipped both attacks, Weak (#2PR) took one star twice, Fine (#2PC) did well."""
    ours = clan(
        MAIN,
        "x",
        [
            member("#2PG", "Idle", 1),
            member("#2PR", "Weak <b>", 2, 2, 1, "#E1"),
            member("#2PC", "Fine", 3, 2, 3, "#E1"),
        ],
    )
    war = War.from_api(war_json("warEnded", ours=ours, end_in=-timedelta(hours=3)))
    await db.record_war(war)
    await db.save_war_snapshot(war)
    bot, coc = FakeBot(), FakeCoc({MAIN: ["#2PY"], RESERVE: ["#2PL"]})
    return bot, coc, Leavers(bot, db, coc)


async def test_asks_once_about_each_bad_player(two_clans):  # noqa: F811
    _, db = two_clans
    bot, coc, leavers = await _leavers(db)
    await leavers.tick(NOW)
    assert bot.sent == []  # they may come back in a few minutes
    await leavers.tick(NOW + HOUR)
    idle, weak = sorted(text for text, _ in bot.sent)
    assert "<b>Idle</b>" in idle and "Last wars: missed attacks: 2." in idle
    assert "<b>Weak &lt;b&gt;</b>" in weak and "Last wars: 0–1⭐ attacks: 2." in weak

    await Leavers(bot, db, coc).tick(NOW + 2 * HOUR)
    await leavers.tick(NOW + 3 * HOUR)
    await db.prune_sent_events(days=-1)
    await leavers.tick(NOW + 4 * HOUR)
    assert len(bot.sent) == 2
    # Came back and left again: a new question.
    coc.members[RESERVE] = ["#2PL", "#2PG"]
    await leavers.tick(NOW + 5 * HOUR)
    coc.members[RESERVE] = ["#2PL"]
    await leavers.tick(NOW + 5.5 * HOUR)
    await leavers.tick(NOW + 6.5 * HOUR)
    assert len(bot.sent) == 3 and "Idle" in bot.sent[2][0]


async def test_no_question_without_a_good_reason(two_clans):  # noqa: F811
    _, db = two_clans
    bot, coc, leavers = await _leavers(db)
    await db.add_kicked(GROUP_ID, "#2PR", "Weak", "")  # already on the list
    coc.members[RESERVE] = ["#2PG"]  # only moved to the other clan
    await leavers.tick(NOW)
    await leavers.tick(NOW + HOUR)
    coc.members[RESERVE] = None  # the API is down: unknown is not gone
    await leavers.tick(NOW + 2 * HOUR)
    await leavers.tick(NOW + 4 * HOUR)
    coc.members[RESERVE] = ["#2PL"]
    await leavers.tick(NOW + 7 * HOUR)
    await leavers.tick(NOW + 9 * HOUR)  # 23:00 in Kyiv
    assert bot.sent == []
    await leavers.tick(NOW + 19 * HOUR)
    assert len(bot.sent) == 1


async def test_only_admins_answer(two_clans):  # noqa: F811
    feed, db = two_clans
    await _leavers(db)
    add = LeftCb(add=True, tag="#2PG", missed=2, weak=1).pack()
    skip = LeftCb(add=False, tag="#2PR", missed=0, weak=2).pack()
    assert await feed(callback_update(add, chat_id=GROUP_ID, user_id=PLAYER_ID)) == []
    assert await db.kicked(GROUP_ID) == {}
    out = (await feed(callback_update(add, chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    assert "Blacklisted: <b>Idle</b>" in out
    assert "stays off" in (await feed(callback_update(skip, chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    kicked = await db.kicked(GROUP_ID)
    assert {tag: (k.name, k.reason) for tag, k in kicked.items()} == {
        "#2PG": ("Idle", "missed attacks: 2, 0–1⭐ attacks: 1")
    }
    await db.add_kicked(GROUP_ID, "#2PG", "Idle", "my own reason")
    # Whatever button is pressed later, the message tells what the list says.
    for button in (add, add.replace("kl:1", "kl:0")):
        out = (await feed(callback_update(button, chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
        assert "Blacklisted" in out and "Reason: my own reason" in out
    assert (await db.kicked(GROUP_ID))["#2PG"].reason == "my own reason"


async def test_coming_back_restarts_the_hour(two_clans, monkeypatch):  # noqa: F811
    _, db = two_clans
    bot, coc, leavers = await _leavers(db)
    await leavers.tick(NOW)
    coc.members[RESERVE] = ["#2PG", "#2PR"]

    async def nobody(db, clans):
        return {}

    with monkeypatch.context() as patch:  # while they are back, their record looks fine
        patch.setattr("clanwarden.services.leavers.bad_players", nobody)
        coc.members[MAIN] = None  # one list is enough to see that somebody is back
        await leavers.tick(NOW + HOUR)
    coc.members |= {MAIN: ["#2PY"], RESERVE: ["#2PL"]}
    await leavers.tick(NOW + 2 * HOUR)
    assert bot.sent == []


async def test_a_group_without_the_bot_is_forgotten(two_clans, monkeypatch):  # noqa: F811
    _, db = two_clans
    _, _, leavers = await _leavers(db)

    async def forbidden(*args, **kwargs):
        raise TelegramForbiddenError(method=None, message="bot was kicked")

    monkeypatch.setattr("clanwarden.services.leavers.send_html", forbidden)
    await leavers.tick(NOW)
    await leavers.tick(NOW + HOUR)
    assert await db.get_chat(GROUP_ID) is None


async def test_a_blacklisted_player_is_back(two_clans):  # noqa: F811
    _, db = two_clans
    bot, coc = FakeBot(), FakeCoc({MAIN: ["#2PY", "#2PC"], RESERVE: ["#2PL"]})
    leavers = Leavers(bot, db, coc)
    await db.add_kicked(GROUP_ID, "#2PC", "Ann <b>", "rude")  # listed before the kick in the game
    await leavers.tick(NOW)
    assert bot.sent == []
    coc.members[MAIN] = ["#2PY"]
    await leavers.tick(NOW + HOUR)
    coc.members[RESERVE] = ["#2PL", "#2PC"]  # only moved to the other clan
    await leavers.tick(NOW + 1.5 * HOUR)
    assert bot.sent == []
    coc.members[RESERVE] = ["#2PL"]
    for hours in (2, 3):
        await leavers.tick(NOW + hours * HOUR)
    await db.remove_kicked(GROUP_ID, "#2PC")  # taken off the list and listed again: a clean start
    assert await db.sent_events(GROUP_ID, AWAY) == set()
    await db.add_kicked(GROUP_ID, "#2PC", "Ann <b>", "rude")
    await leavers.tick(NOW + 4 * HOUR)
    await db.prune_sent_events(days=-1)
    coc.members[RESERVE] = ["#2PL", "#2PC"]
    await leavers.tick(NOW + 9 * HOUR)  # 23:00 in Kyiv: waits for the morning
    assert bot.sent == []
    for hours in (19, 20):
        await leavers.tick(NOW + hours * HOUR)
    ((text, markup),) = bot.sent
    assert "<b>Ann &lt;b&gt;</b>" in text and "Reason: rude" in text
    assert markup.inline_keyboard[0][0].callback_data == "k:del:#2PC"
