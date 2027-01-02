from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import User

from clanwarden.bot.audit import match, send_audit
from clanwarden.i18n import Translator
from tests.test_bot_smoke import ADMIN_ID, GROUP_ID, PLAYER_ID, FakeCoc, env, msg_update  # noqa: F401


def person(uid, tag, status="member"):
    return SimpleNamespace(user=User(id=uid, is_bot=False, first_name="User"), tag=tag, status=status)


def test_labels_are_not_links():
    p = person(2, "BigBoss_16")
    names = {"#1": "big_boss16", "#2": "@@@"}
    assert match(p, [], names).startswith("🟡")
    assert match(person(3, "@@@"), [], names).endswith("#2")
    assert match(person(3, "!!!"), [], names).startswith("❓")
    assert match(p, [], {**names, "#3": "BigBoss16"}).startswith("❓")
    links = [SimpleNamespace(player_tag="#0")]
    assert match(p, links, names).startswith("⚠")
    links.append(SimpleNamespace(player_tag="#2"))
    assert match(p, links, names).startswith("🔗")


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
    recipient, report = bot.send_message.await_args.args
    assert recipient == ADMIN_ID and "gone" not in report and "Bob #P2" in report and "Alice #P1" in report
    assert "People checked: 3" in report
    await db.add_chat_clan(GROUP_ID, "#2QQ")
    coc = AsyncMock()
    coc.get_clan.side_effect = [await FakeCoc().get_clan("#2PP"), SimpleNamespace(members=[])]
    assert await send_audit(bot, ADMIN_ID, chat, db, coc, t) == t("err_api")
    assert bot.send_message.await_count == 1
