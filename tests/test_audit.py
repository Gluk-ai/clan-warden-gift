from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import User

from clanwarden.bot.audit import match, report_pages, send_audit
from clanwarden.i18n import Translator
from tests.test_bot_smoke import ADMIN_ID, GROUP_ID, PLAYER_ID, FakeCoc, env, msg_update  # noqa: F401


def person(uid, tag, status="member"):
    return SimpleNamespace(user=User(id=uid, is_bot=False, first_name="User"), tag=tag, status=status)


def test_labels_are_not_links():
    p = person(2, "BigBoss_16")
    names = {"#1": "big_boss16", "#2": "@@@"}
    assert match(p, [], names)[0] == "audit_similar"
    assert match(person(3, "@@@"), [], names)[2].endswith("#2")
    assert match(person(3, "!!!"), [], names)[0] == "audit_unknown"
    assert match(p, [], {**names, "#3": "BigBoss16"})[0] == "audit_unknown"
    links = [SimpleNamespace(player_tag="#0")]
    assert match(p, links, names)[0] == "audit_missing"
    links.append(SimpleNamespace(player_tag="#2"))
    assert match(p, links, names)[0] == "audit_linked"


async def test_report_only_goes_to_admin(env):  # noqa: F811
    feed, db, _ = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_language(GROUP_ID, "en")
    t = Translator("en")
    assert await feed(msg_update("/audit", chat_id=GROUP_ID, user_id=PLAYER_ID)) == [t("admins_only")]
    await db.observe_member(GROUP_ID, 3)
    await db.save_link("#P1", 4, "Alice", False)
    people = {
        999: person(999, None, "administrator"),
        ADMIN_ID: person(ADMIN_ID, None, "creator"),
        PLAYER_ID: person(PLAYER_ID, "Bob"),
        3: person(3, "gone", "left"),
        4: person(4, None),
    }
    bot = AsyncMock()
    bot.id = 999
    bot.get_chat_member.side_effect = lambda chat, uid: people[uid]
    bot.get_chat_member_count.return_value = 7
    bot.get_chat_administrators.return_value = [people[ADMIN_ID]]
    chat = await db.get_chat(GROUP_ID)
    assert await send_audit(bot, ADMIN_ID, chat, db, FakeCoc(), t) == t("audit_sent")
    assert ADMIN_ID in await db.audit_ids(GROUP_ID)  # eligible for manual merge even before posting
    recipient, message = bot.send_rich_message.await_args.args
    report = message.html
    assert (
        recipient == ADMIN_ID and "gone" not in report and "Bob<br>#P2" in report and ">Alice</td>" in report
    )
    assert "People checked: 3" in report
    assert await db.add_hints(GROUP_ID, [("New", "Bob"), ("Other", "Nobody")]) == 2
    assert await send_audit(bot, ADMIN_ID, chat, db, FakeCoc(), t) == t("audit_sent")
    report = bot.send_rich_message.await_args.args[1].html
    assert "People checked: 3" in report and "Name match, no Telegram ID · 1" in report
    assert report.index("Nobody") < report.index("Name match, no Telegram ID")
    markup = bot.send_message.await_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].callback_data == f"ah:1:{PLAYER_ID}"
    assert await db.resolve_hint(GROUP_ID, 1, PLAYER_ID)
    assert await send_audit(bot, ADMIN_ID, chat, db, FakeCoc(), t) == t("audit_sent")
    assert "Ask for a nickname, no Telegram ID · 1" in bot.send_rich_message.await_args.args[1].html
    people[PLAYER_ID].status = "left"
    assert await send_audit(bot, ADMIN_ID, chat, db, FakeCoc(), t) == t("audit_sent")
    assert "Bob" not in bot.send_rich_message.await_args.args[1].html
    bot.send_rich_message.reset_mock()
    await db.add_chat_clan(GROUP_ID, "#2QQ")
    coc = AsyncMock()
    coc.get_clan.side_effect = [await FakeCoc().get_clan("#2PP"), SimpleNamespace(members=[])]
    assert await send_audit(bot, ADMIN_ID, chat, db, coc, t) == t("err_api")
    assert bot.send_rich_message.await_count == 0


def test_audit_tables_keep_exceptions_visible():
    links = [SimpleNamespace(player_tag=tag) for tag in ("#1", "#2")]
    row = match(person(4, "Lord"), links, {"#1": "Ｌｏｒｄ", "#2": "A&B"})
    assert row[2] == "Lord<br>A&amp;B"
    t = Translator("en")
    (report,) = report_pages(
        t, [row, match(person(2, "<test>"), [], {}), match(person(3, None), links, {})], 22, 0
    )
    assert report.count("<table") == 3
    assert (
        report.index("&lt;test&gt;") < report.index("#1") < report.index("<details>") < report.index("Lord")
    )
    assert "Partial list" in report and "errors" not in report
    assert report.count("Matched by tag · 1") == 1
    (report,) = report_pages(t, [row], 2, 1)
    assert "Partial list" not in report and "Telegram errors: 1" in report


async def test_rollcall_and_manual_admin_flow(env):  # noqa: F811
    from tests.test_bot_smoke import callback_update

    feed, db, session = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_language(GROUP_ID, "en")
    await db.set_user_language(ADMIN_ID, "en")
    t = Translator("en")

    async def private(text, uid=ADMIN_ID):
        return await feed(msg_update(text, chat_id=uid, user_id=uid))

    batch = "/auditadd\nTest | Bob\nOther | Alice"
    assert await private(batch, PLAYER_ID) == [t("admins_only")]
    assert await private(batch + "\noops") == [t("hint_usage")]
    assert await private(batch) == [t("hint_added", n=2)]
    assert await private(batch) == [t("hint_added", n=0)]
    assert await feed(msg_update("/rollcall", chat_id=GROUP_ID, user_id=PLAYER_ID)) == [t("admins_only")]
    assert await feed(msg_update("/rollcall", chat_id=GROUP_ID, user_id=ADMIN_ID)) == [t("roll_prompt")]
    from aiogram.methods import DeleteMessage, SendMessage

    prompt, cleanup = session.calls[-2:]
    assert isinstance(cleanup, DeleteMessage)
    assert prompt.reply_markup.is_persistent and prompt.reply_markup.resize_keyboard
    assert prompt.reply_markup.keyboard[0][0].text == t("roll_button")
    update = msg_update(t("roll_button"), chat_id=GROUP_ID, user_id=3)
    assert await feed(update) == [t("roll_done")]
    confirmation, original, receipt = session.calls[-3:]
    assert isinstance(confirmation, SendMessage) and confirmation.disable_notification
    assert confirmation.reply_parameters.message_id == update.message.message_id
    assert confirmation.reply_markup.remove_keyboard and confirmation.reply_markup.selective
    assert isinstance(original, DeleteMessage) and original.message_id == update.message.message_id
    assert isinstance(receipt, DeleteMessage) and receipt.message_id == len(session.calls) - 2
    assert 3 in await db.audit_ids(GROUP_ID)
    assert not await db.user_links(3)
    await feed(callback_update("roll", chat_id=GROUP_ID, user_id=77))
    assert 77 in await db.audit_ids(GROUP_ID)
    for uid in (PLAYER_ID, ADMIN_ID):
        await feed(callback_update("ah:1:77", chat_id=uid, user_id=uid))
        assert (await db.audit_hints(GROUP_ID))[0]["user_id"] == (77 if uid == ADMIN_ID else None)
    assert not await db.resolve_hint(GROUP_ID, 2, 77)
    assert not await db.resolve_hint(GROUP_ID, 1, PLAYER_ID)
    assert not await db.user_links(77)
    assert await private("/auditdrop 1") == [t("hint_removed")]
    assert len(await db.audit_hints(GROUP_ID)) == 1
    assert 77 in await db.audit_ids(GROUP_ID)


async def test_rollcall_requires_delete_permission(env, monkeypatch):  # noqa: F811
    from aiogram import Bot

    feed, db, session = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_language(GROUP_ID, "en")
    t = Translator("en")
    await feed(msg_update(t("roll_button"), chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert not session.calls
    monkeypatch.setattr(
        Bot,
        "get_chat_member",
        AsyncMock(return_value=SimpleNamespace(status="administrator", can_delete_messages=False)),
    )
    assert await feed(msg_update("/rollcall", chat_id=GROUP_ID, user_id=ADMIN_ID)) == [t("roll_rights")]
    assert not session.calls[-2].reply_markup


async def test_roll_merges_only_unique_hints(env):  # noqa: F811
    feed, db, _ = env
    await db.set_chat_clan(GROUP_ID, "#2PP")
    await db.set_chat_language(GROUP_ID, "en")
    await db.add_hints(GROUP_ID, [("Other", "@@@"), ("User", "Bob")])
    await feed(msg_update("/rollcall", chat_id=GROUP_ID, user_id=ADMIN_ID))
    event = msg_update(Translator("en")("roll_button"), chat_id=GROUP_ID, user_id=PLAYER_ID)
    await feed(event.model_copy(update={"message": event.message.model_copy(update={"sender_tag": "@@@"})}))
    assert all(row["user_id"] is None for row in await db.audit_hints(GROUP_ID))
    await feed(event)
    assert (await db.audit_hints(GROUP_ID))[1]["user_id"] == PLAYER_ID
    assert not await db.user_links(PLAYER_ID)
    await feed(msg_update(Translator("en")("roll_button"), chat_id=GROUP_ID, user_id=77))
    assert (await db.audit_hints(GROUP_ID))[1]["user_id"] == PLAYER_ID
