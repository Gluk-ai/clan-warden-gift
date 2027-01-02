"""End-to-end run of the aiogram dispatcher on fake updates.

Telegram is replaced by a session that records method calls and returns
plausible responses; the CoC API by a stub. This checks the whole chain:
middleware → filters → handler → database → reply.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    DeleteMessage,
    EditMessageText,
    GetChatMember,
    GetMe,
    SendChatAction,
    SendMessage,
    SendRichMessage,
)
from aiogram.types import ChatMemberAdministrator, ChatMemberMember, Message, Update, User

from clanwarden.app import bootstrap_chat, build_dispatcher
from clanwarden.bot.keyboards import MenuCb
from clanwarden.coc.models import Clan, ClanMember, Player, PlayerClan, War
from clanwarden.db import Database
from clanwarden.services.wars import WarService
from tests.factories import war_json

BOT_USER = User(id=999, is_bot=True, first_name="Bot", username="cocwarbot")
ADMIN_ID, PLAYER_ID, GROUP_ID = 1, 2, -1001


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list = []

    async def close(self) -> None:
        pass

    async def stream_content(self, *args, **kwargs):  # pragma: no cover
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 — aiogram signature
        self.calls.append(method)
        if isinstance(method, (SendMessage, SendRichMessage)):
            return Message.model_validate(
                {
                    "message_id": len(self.calls),
                    "date": 0,
                    "chat": {"id": method.chat_id, "type": "supergroup" if method.chat_id < 0 else "private"},
                    "from": BOT_USER.model_dump(),
                    "text": self.text_of(method),
                }
            )
        if isinstance(method, GetMe):
            return BOT_USER
        if isinstance(method, GetChatMember):
            if method.user_id == bot.id:
                return ChatMemberAdministrator.model_construct(
                    status="administrator", user=BOT_USER, can_delete_messages=True
                )
            if method.user_id == ADMIN_ID:
                # model_construct: the set of required fields changes between Bot API versions.
                return ChatMemberAdministrator.model_construct(
                    status="administrator", user=User(id=ADMIN_ID, is_bot=False, first_name="Admin")
                )
            return ChatMemberMember(user=User(id=method.user_id, is_bot=False, first_name="U"))
        if isinstance(method, (EditMessageText, AnswerCallbackQuery, SendChatAction, DeleteMessage)):
            return True
        raise AssertionError(f"Unexpected method {type(method).__name__}")

    def texts(self) -> list[str]:
        sent = (SendMessage, SendRichMessage, EditMessageText)
        return [self.text_of(c) for c in self.calls if isinstance(c, sent)]

    @staticmethod
    def text_of(method) -> str:
        rich_message = getattr(method, "rich_message", None)
        return rich_message.html if rich_message else method.text


class FakeCoc:
    async def get_clan(self, tag):
        members = (ClanMember("#P1", "Alice", "leader"), ClanMember("#P2", "Bob", "member"))
        return Clan(tag=tag, name="Our Clan", level=10, war_log_public=True, members=members)

    async def get_player(self, tag):
        return Player(tag=tag, name="Bob", townhall=15, clan=PlayerClan("#OURS", "Our Clan"))

    async def get_current_war(self, tag):
        return War.from_api(war_json(end_in=timedelta(hours=5)))

    async def get_league_group(self, tag):
        return None

    async def get_raid_weekend(self, tag):
        return None

    async def get_warlog(self, tag):
        return []

    async def verify_player_token(self, tag, token):
        return token == "good"


_update_id = 0


def msg_update(
    text: str, *, chat_id: int, user_id: int, thread_id: int | None = None, lang: str | None = "en"
) -> Update:
    global _update_id
    _update_id += 1
    chat_type = "supergroup" if chat_id < 0 else "private"
    data = {
        "message_id": _update_id,
        "date": int(datetime.now(UTC).timestamp()),
        "chat": {"id": chat_id, "type": chat_type, "is_forum": thread_id is not None},
        "from": {"id": user_id, "is_bot": False, "first_name": "User", "language_code": lang},
        "text": text,
    }
    if text.startswith("/"):
        data["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    if thread_id:
        data["message_thread_id"] = thread_id
        data["is_topic_message"] = True
    return Update(update_id=_update_id, message=data)


def callback_update(data: str, *, chat_id: int, user_id: int) -> Update:
    global _update_id
    _update_id += 1
    return Update.model_validate(
        {
            "update_id": _update_id,
            "callback_query": {
                "id": str(_update_id),
                "chat_instance": "x",
                "from": {"id": user_id, "is_bot": False, "first_name": "User", "language_code": "en"},
                "data": data,
                "message": {
                    "message_id": 500,
                    "date": 1,  # 0 means the message is inaccessible
                    "chat": {"id": chat_id, "type": "supergroup" if chat_id < 0 else "private"},
                    "from": BOT_USER.model_dump(),
                    "text": "menu",
                },
            },
        }
    )


_DP = None


def _dispatcher():
    global _DP
    if _DP is None:
        _DP = build_dispatcher(None, None, None)
    return _DP


@pytest.fixture
async def env(tmp_path):
    db = Database(tmp_path / "bot.db")
    await db.connect()
    session = FakeSession()
    bot = Bot("123:ABC", session=session)
    # Cached getMe. Only the attributes the bot reads are needed; a plain object
    # works on every aiogram 3.x (3.34 reads active_usernames, older versions don't).
    bot._me = SimpleNamespace(
        id=999, is_bot=True, first_name="Bot", username="cocwarbot", active_usernames=None
    )
    coc = FakeCoc()
    dp = _dispatcher()
    # aiogram routers can be attached to a dispatcher only once per process,
    # so the dispatcher is shared and dependencies are swapped per test.
    dp["db"], dp["coc"], dp["wars"] = db, coc, WarService(coc)

    async def feed(update: Update) -> list[str]:
        before = len(session.texts())
        await dp.feed_update(bot, update)
        return session.texts()[before:]

    # These tests read English texts; the default is Ukrainian.
    for user_id in (PLAYER_ID, 3, 77):
        await db.set_user_language(user_id, "en")

    yield feed, db, session
    await db.close()


async def test_group_setup_and_war_flow(env):
    await env[1].set_chat_language(GROUP_ID, "en")
    feed, db, _ = env

    # A regular member can't connect a clan.
    out = await feed(msg_update("/setclan #2PP", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Only group admins" in out[0]
    assert (await db.get_chat(GROUP_ID)).clan_tag is None

    out = await feed(msg_update("/setclan #2PP", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert "now connected to" in out[0]
    assert (await db.get_chat(GROUP_ID)).clan_tag == "#2PP"

    out = await feed(msg_update("/war", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Battle day" in out[0] and "Our Clan" in out[0]

    out = await feed(msg_update("/missed@cocwarbot", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Bob" in out[0] and "Alice" not in out[0]


@pytest.mark.parametrize("telegram_language", ["en", "ru", "uk", None])
async def test_new_users_and_groups_get_ukrainian(env, telegram_language):
    feed, db, _ = env
    new_user = 555
    out = await feed(msg_update("/start", chat_id=new_user, user_id=new_user, lang=telegram_language))
    assert "Привіт" in out[0]
    assert await db.dm_recipients([new_user]) == {new_user: None}
    out = await feed(msg_update("/setclan #2PP", chat_id=GROUP_ID, user_id=ADMIN_ID, lang=telegram_language))
    assert "Групу підключено" in out[0]


async def test_language_switch(env):
    feed, db, _ = env
    await feed(msg_update("/language", chat_id=PLAYER_ID, user_id=PLAYER_ID, lang="ru"))
    out = await feed(callback_update("l:en", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert "English" in out[0]
    out = await feed(msg_update("/info", chat_id=PLAYER_ID, user_id=PLAYER_ID, lang="ru"))
    assert "player tag" in out[0] and "/settings" not in out[0]

    # Group: only admins can switch.
    await feed(callback_update("l:ru", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert (await db.get_chat(GROUP_ID)).language is None
    await feed(callback_update("l:ru", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert (await db.get_chat(GROUP_ID)).language == "ru"


async def test_link_flow_and_ownership(env):
    feed, db, _ = env
    out = await feed(msg_update("/link #2PP", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert "linked" in out[0]

    # Someone else can't take the tag without a token...
    out = await feed(msg_update("/link #2PP", chat_id=3, user_id=3))
    assert "already linked by someone else" in out[0]
    # ...but can with a valid one.
    out = await feed(msg_update("/link #2PP good", chat_id=3, user_id=3))
    assert "verified" in out[0]
    assert (await db.get_link("#2PP")).telegram_id == 3


async def test_topic_filter(env):
    await env[1].set_chat_language(GROUP_ID, "en")
    feed, db, _ = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_thread(GROUP_ID, 77)

    assert await feed(msg_update("/war", chat_id=GROUP_ID, user_id=PLAYER_ID, thread_id=5)) == []
    assert await feed(msg_update("/war", chat_id=GROUP_ID, user_id=PLAYER_ID, thread_id=77))
    assert await feed(msg_update("@cocwarbot hi", chat_id=GROUP_ID, user_id=PLAYER_ID, thread_id=5)) == []
    # The topic can be changed from any topic.
    out = await feed(msg_update("/settopic", chat_id=GROUP_ID, user_id=ADMIN_ID, thread_id=5))
    assert "only in this topic" in out[0]
    assert (await db.get_chat(GROUP_ID)).thread_id == 5


async def test_menu_and_settings_callbacks(env):
    await env[1].set_chat_language(GROUP_ID, "en")
    feed, db, _ = env
    await db.set_chat_clan(GROUP_ID, "#2PP")

    out = await feed(callback_update("m:war", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Battle day" in out[0]

    # A non-admin can't change settings.
    await feed(callback_update("s:notify_end", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert (await db.get_chat(GROUP_ID)).notify_end is True

    out = await feed(callback_update("s:notify_end", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert (await db.get_chat(GROUP_ID)).notify_end is False
    assert "Group settings" in out[0]

    await feed(callback_update("s:remind_hours", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert (await db.get_chat(GROUP_ID)).remind_hours == 4


async def test_admin_undoes_a_mistaken_link(env):
    feed, db, _ = env
    await db.set_chat_language(GROUP_ID, "en")

    async def unlink(owner, by, chat_id=GROUP_ID, verified=False):
        await db.save_link("#2PP", owner, "Alice", verified)
        out = (await feed(msg_update("/unlink #2PP", chat_id=chat_id, user_id=by)))[0]
        gone = await db.get_link("#2PP") is None
        assert ("unlinked." in out) is gone
        return gone

    assert not await unlink(PLAYER_ID, by=ADMIN_ID)  # the group has no clan: anyone could make one
    await db.set_chat_clan(GROUP_ID, "#OURS")
    await db.add_chat_clan(GROUP_ID, "#RES")
    assert await unlink(PLAYER_ID, by=ADMIN_ID)
    assert await unlink(PLAYER_ID, by=PLAYER_ID, verified=True)
    assert not await unlink(PLAYER_ID, by=ADMIN_ID, verified=True)
    assert not await unlink(ADMIN_ID, by=PLAYER_ID)
    assert not await unlink(PLAYER_ID, by=ADMIN_ID, chat_id=ADMIN_ID)  # private chat

    await db.save_link("#2PP", PLAYER_ID, "Alice", True)  # proved while we were checking the admin
    assert not await db.delete_link("#2PP", PLAYER_ID, even_verified=False)
    await db.set_chat_clan(-2002, "#OURS")  # connected by an older version: which one is the clan's?
    assert not await unlink(PLAYER_ID, by=ADMIN_ID)


async def test_other_groups_are_ignored_once_a_clan_is_connected(env):
    feed, db, _ = env
    other = -2002
    assert await feed(msg_update("/menu", chat_id=other, user_id=ADMIN_ID))
    # Two groups at the same moment: only one gets connected, and it may change its clan later.
    assert await asyncio.gather(db.connect_clan(GROUP_ID, "#OLD"), db.connect_clan(other, "#OLD")) == [
        True,
        False,
    ]
    assert await db.connect_clan(GROUP_ID, "#OURS")
    assert await feed(msg_update("/setclan #OURS", chat_id=other, user_id=ADMIN_ID)) == []
    assert await feed(callback_update("m:war", chat_id=other, user_id=ADMIN_ID)) == []
    assert [c.chat_id for c in await db.configured_chats()] == [GROUP_ID]
    assert await feed(msg_update("/menu", chat_id=GROUP_ID, user_id=PLAYER_ID))

    # The same group under a new id, as Telegram does when it becomes a supergroup.
    await db.add_chat_clan(GROUP_ID, "#RES")
    await db.add_kicked(GROUP_ID, "#2PP", "Bob", "")

    async def service_message(chat_id, **fields):
        update = msg_update("", chat_id=chat_id, user_id=ADMIN_ID)
        moved = update.message.model_copy(update={"text": None, **fields})
        await feed(update.model_copy(update={"message": moved}))

    async def moved_to(chat_id):
        assert {c.chat_id for c in await db.configured_chats()} == {chat_id}
        return await db.reserve_clan_tag(chat_id) == "#RES" and "#2PP" in await db.kicked(chat_id)

    # Either of Telegram's two messages is enough, and the second one changes nothing.
    await service_message(other, migrate_from_chat_id=GROUP_ID)
    assert await moved_to(other)
    await service_message(GROUP_ID, migrate_to_chat_id=other)
    assert await moved_to(other)
    await service_message(other, migrate_to_chat_id=-3003)
    assert await moved_to(-3003)

    # A restart with the old id in the environment doesn't bring the old group back.
    await bootstrap_chat(db, SimpleNamespace(bootstrap_chat_id=GROUP_ID, bootstrap_clan_tag="#OURS"))
    assert await moved_to(-3003)


async def test_setrules_without_text_keeps_the_rules(env):
    feed, db, _ = env
    await db.set_chat_language(GROUP_ID, "en")

    async def setrules(text):
        return (await feed(msg_update(f"/setrules{text}", chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]

    await setrules(" Mirror first")
    out = await setrules("")
    assert "Mirror first" in out and "/setrules -" in out
    assert (await db.get_chat(GROUP_ID)).rules == "Mirror first"
    assert "cleared" in await setrules(" -")
    assert (await db.get_chat(GROUP_ID)).rules is None


async def test_group_leads_to_the_private_chat_and_start_knows_the_account(env):
    feed, db, session = env
    await db.set_chat_language(GROUP_ID, "en")

    await db.set_chat_clan(GROUP_ID, "#2PP")

    def latest():
        return next(c for c in reversed(session.calls) if isinstance(c, (SendMessage, SendRichMessage)))

    def urls():
        markup = latest().reply_markup
        return [b.url for row in markup.inline_keyboard for b in row if b.url] if markup else []

    out = await feed(msg_update("/link@cocwarbot", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "/checklinks" in out[0] and "Start" in out[0] and "/link #TAG" not in out[0]
    assert "Message the bot" in latest().reply_markup.inline_keyboard[0][0].text
    assert urls() == ["https://t.me/cocwarbot?start=1"]
    await feed(msg_update("/link #2PP", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert urls() == ["https://t.me/cocwarbot?start=1"]
    await feed(msg_update("/notify", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert urls() == ["https://t.me/cocwarbot?start=1"]
    out = await feed(msg_update("/start 1", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert "All set" in out[0] and "Bob" in out[0]
    await feed(msg_update("/link #2PP", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert urls() == []  # private reminders already work


async def test_rules_command_and_button(env):
    feed, db, _ = env
    await db.set_chat_language(GROUP_ID, "en")
    requests = (
        msg_update("/rules", chat_id=GROUP_ID, user_id=PLAYER_ID),
        callback_update("m:rules", chat_id=GROUP_ID, user_id=PLAYER_ID),
    )
    for update in requests:
        assert "No rules yet" in (await feed(update))[0]
    await db.set_chat_rules(GROUP_ID, "Mirror first <3\nNo swearing")
    for update in requests:
        out = await feed(update)
        assert out[0].startswith("📌") and "Mirror first &lt;3\nNo swearing" in out[0]
    out = await feed(msg_update("/rules", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert out and "Mirror" not in out[0]


async def test_private_start_marks_user(env):
    feed, db, _ = env
    out = await feed(msg_update("/start", chat_id=PLAYER_ID, user_id=PLAYER_ID, lang="ru"))
    assert "Clan Warden" in out[0]
    assert "group table" in out[0] and "in-game profile" in out[0]
    assert await db.dm_recipients([PLAYER_ID]) == {PLAYER_ID: "en"}

    out = await feed(msg_update("hello", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert "/link" in out[0]


async def test_stats_command(env):
    await env[1].set_chat_language(GROUP_ID, "en")
    from tests.factories import clan, member

    feed, db, _ = env
    await db.set_chat_clan(GROUP_ID, "#OURS")

    out = await feed(msg_update("/stats", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "No finished wars recorded yet" in out[0]

    ours = clan("#OURS", "Our Clan", [member("#2PP", "Alice", 1, 2, 3), member("#2PQ", "Bob", 2, 0)], stars=6)
    await db.record_war(War.from_api(war_json("warEnded", ours=ours, end_in=-timedelta(hours=1))))

    out = await feed(msg_update("/stats", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "<b>6⭐</b>: Alice</blockquote>" in out[0]
    assert ">Alice</td>" in out[0] and ">Bob</td>" in out[0]
    assert ">🔴 Bob</td>" in out[0]

    # "200" is a valid tag syntactically, but a bare number means "how many wars".
    out = await feed(msg_update("/stats 200", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "vs <b>Rivals</b>" in out[0] and "🏆" in out[0]  # only one war so far
    older = war_json("warEnded", ours=ours, end_in=-timedelta(days=3))
    await db.record_war(War.from_api(older))
    assert "vs <b>Rivals</b>" in (await feed(msg_update("/stats", chat_id=GROUP_ID, user_id=PLAYER_ID)))[0]
    for update in (
        msg_update("/stats 200", chat_id=GROUP_ID, user_id=PLAYER_ID),
        callback_update("m:stats-main-10", chat_id=GROUP_ID, user_id=PLAYER_ID),
    ):
        assert "wars counted: 2" in (await feed(update))[0]

    out = await feed(msg_update("/stats #2PP", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Alice" in out[0] and ">2/2</td>" in out[0]

    out = await feed(msg_update("/stats cwl", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "No CWL wars recorded yet" in out[0]


async def test_menu_stats_page_and_back(env, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest

    feed, db, session = env
    await db.set_chat_language(GROUP_ID, "en")
    await db.set_chat_clan(GROUP_ID, "#OURS")
    await db.record_war(War.from_api(war_json("warEnded", end_in=-timedelta(hours=1))))
    stats, main = (MenuCb(action=a).pack() for a in ("stats-main", "main"))

    out = await feed(callback_update(stats, chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "<table" in out[0]
    out = await feed(callback_update(main, chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "<p>" not in out[0]

    real, error = session.make_request, ""

    async def rejecting(bot, method, timeout=None):  # noqa: ASYNC109 — aiogram signature
        if getattr(method, "rich_message", None):
            raise TelegramBadRequest(method, error)
        return await real(bot, method, timeout)

    monkeypatch.setattr(session, "make_request", rejecting)
    error = "Bad Request: message is not modified: same content"
    assert await feed(callback_update(stats, chat_id=GROUP_ID, user_id=PLAYER_ID)) == []
    error = "Bad Request: too many blocks"
    out = await feed(callback_update(stats, chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Telegram didn't accept" in out[0]


async def test_clan_aliases_osnova_and_rezerv(env):
    feed, db, _ = env
    await db.set_chat_language(GROUP_ID, "en")
    await db.set_chat_clan(GROUP_ID, "#OURS")

    out = await feed(msg_update("/основа", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Battle day" in out[0]

    out = await feed(msg_update("/резерв", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "No reserve clan" in out[0]

    await db.add_chat_clan(GROUP_ID, "#RESERVE")
    out = await feed(msg_update("/war резерв", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "Battle day" in out[0]


async def test_command_cleanup_is_scoped_and_independent(env, monkeypatch):
    from unittest.mock import Mock

    feed, db, session = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_number(GROUP_ID, "autodelete_min", 5)
    schedule = Mock()
    monkeypatch.setattr("clanwarden.bot.helpers.schedule_delete", schedule)

    def deletes():
        return [c.message_id for c in session.calls if isinstance(c, DeleteMessage)]

    for text in ("hello", "/unknown", "/war@otherbot"):
        await feed(msg_update(text, chat_id=GROUP_ID, user_id=PLAYER_ID))
    await feed(msg_update("/menu", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert not deletes() and not schedule.called
    command = msg_update("/menu@cocwarbot", chat_id=GROUP_ID, user_id=PLAYER_ID)
    await feed(command)
    assert deletes() == [command.message.message_id]
    assert schedule.call_args.args[1] == 300
    await feed(msg_update("/unsettopic", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert schedule.call_args.args[1] == 5
    await feed(callback_update("s:delete_commands", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert not (await db.get_chat(GROUP_ID)).delete_commands
    before = deletes()
    await feed(msg_update("/stats", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert deletes() == before and schedule.call_args.args[1] == 300
