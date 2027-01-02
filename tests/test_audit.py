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
    recipient, message = bot.send_rich_message.await_args.args
    report = message.html
    assert (
        recipient == ADMIN_ID and "gone" not in report and "Bob<br>#P2" in report and ">Alice</td>" in report
    )
    assert "People checked: 3" in report
    await db.add_chat_clan(GROUP_ID, "#2QQ")
    coc = AsyncMock()
    coc.get_clan.side_effect = [await FakeCoc().get_clan("#2PP"), SimpleNamespace(members=[])]
    assert await send_audit(bot, ADMIN_ID, chat, db, coc, t) == t("err_api")
    assert bot.send_rich_message.await_count == 1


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
        report.index("#1") < report.index("&lt;test&gt;") < report.index("<details>") < report.index("Lord")
    )
    assert "Partial list" in report and "errors" not in report
    assert report.count("Matched by tag · 1") == 1
    (report,) = report_pages(t, [row], 2, 1)
    assert "Partial list" not in report and "Telegram errors: 1" in report
