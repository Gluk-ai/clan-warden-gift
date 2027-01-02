"""What an ordinary player does: link by sending a tag, reminders, two clans on buttons."""

from datetime import UTC, datetime, timedelta

import pytest

from clanwarden.app import ADMIN_COMMANDS, PRIVATE_COMMANDS, register_commands
from clanwarden.bot.handlers.war import CLAN_ACTIONS
from clanwarden.bot.keyboards import RELATED, clan_buttons, help_menu, main_menu
from clanwarden.coc.client import Maintenance
from clanwarden.coc.models import War
from clanwarden.i18n import CATALOGS, Translator
from clanwarden.services.notifier import Notifier
from tests import test_bot_smoke
from tests.factories import NOW, clan, member, war_json
from tests.test_bot_smoke import ADMIN_ID, GROUP_ID, PLAYER_ID, callback_update, env, msg_update  # noqa: F401

MAIN, RESERVE = "#2PP", "#2QQ"


@pytest.fixture
async def two_clans(env):  # noqa: F811
    feed, db, session = env
    await db.set_chat_language(GROUP_ID, "en")
    await db.set_chat_clan(GROUP_ID, MAIN)
    await db.add_chat_clan(GROUP_ID, RESERVE)
    for tag, player_tag, player in ((MAIN, "#2PY", "Mainer"), (RESERVE, "#2PL", "Reserver")):
        ours = clan(tag, f"Clan {player}", [member(player_tag, player, 1, 2, 3)], stars=6)
        await db.record_war(War.from_api(war_json("warEnded", ours=ours, end_in=-timedelta(hours=1))))
    return feed, db


def private(text, user=PLAYER_ID):
    return msg_update(text, chat_id=user, user_id=user)


async def test_stats_of_the_reserve_are_not_the_main_clans(two_clans):
    feed, _ = two_clans
    for text in ("/stats резерв", "/stats rezerv", "/stats 1 резерв"):
        out = (await feed(msg_update(text, chat_id=GROUP_ID, user_id=PLAYER_ID)))[0]
        assert "Reserver" in out and "Mainer" not in out and "RESERVE CLAN" in out
    out = (await feed(callback_update("m:stats-reserve", chat_id=GROUP_ID, user_id=PLAYER_ID)))[0]
    assert "Reserver" in out
    out = (await feed(msg_update("/stats", chat_id=GROUP_ID, user_id=PLAYER_ID)))[0]
    assert "Mainer" in out and "MAIN CLAN" in out


async def test_every_spelling_of_the_clan_commands(two_clans):
    feed, _ = two_clans
    for text, label in (
        ("/osnova", "MAIN"), ("/основа", "MAIN"), ("/rezerv", "RESERVE"), ("/Резерв", "RESERVE"),
        ("/missed резерв", "RESERVE"), ("/missed", "MAIN"),
    ):  # fmt: skip
        assert label in (await feed(msg_update(text, chat_id=GROUP_ID, user_id=PLAYER_ID)))[0], text
    # The same works in private chat, with no linked account.
    assert "RESERVE" in (await feed(private("/rezerv")))[0]
    assert "MAIN" in (await feed(private("/war")))[0]


async def test_old_buttons_do_not_crash(two_clans):
    feed, _ = two_clans
    await feed(callback_update("m:cwltable", chat_id=GROUP_ID, user_id=PLAYER_ID))


async def test_sending_just_a_tag_in_private_links_it(two_clans):
    feed, db = two_clans
    await feed(private("/start"))
    assert "I'll remind you" in (await feed(private("#2pp")))[0]
    assert (await db.get_link("#2PP")).telegram_id == PLAYER_ID
    # Ordinary words are not tags, and nothing is linked from group chatter.
    assert "/menu" in (await feed(private("hello there")))[0]
    assert await feed(msg_update("#2QQ", chat_id=GROUP_ID, user_id=PLAYER_ID)) == []
    assert await db.get_link("#2QQ") is None


async def test_notify_never_turns_reminders_off_for_a_new_player(two_clans):
    feed, db = two_clans
    out = (await feed(msg_update("/notify", chat_id=GROUP_ID, user_id=PLAYER_ID)))[0]
    assert "press Start" in out
    await feed(private("/start"))
    assert PLAYER_ID in await db.dm_recipients([PLAYER_ID])

    assert "are off" in (await feed(private("/notify")))[0]
    assert "are on" in (await feed(private("/notify")))[0]
    # Straight to /notify in private, without /start.
    assert "are on" in (await feed(private("/notify", user=77)))[0]
    assert 77 in await db.dm_recipients([77])


async def test_group_notification_says_which_clan(two_clans, monkeypatch):
    _, db = two_clans
    sent = []

    async def fake_send(bot, chat_id, text, thread_id=None, **kwargs):
        sent.append(text)
        return 1

    monkeypatch.setattr("clanwarden.services.notifier.send_html", fake_send)

    class Wars:
        async def active_wars(self, tag):
            ours = clan(tag, "Same name", [member("#2PY", "A", 1, 0)])
            return [War.from_api(war_json("preparation", ours=ours))]

    await Notifier(None, db, Wars(), 60).tick(NOW - timedelta(days=1))
    assert sorted(text.split("\n")[0] for text in sent) == ["🏰 <b>MAIN CLAN</b>", "🛡 <b>RESERVE CLAN</b>"]


def test_buttons_and_menu_commands_are_valid():
    t = Translator("uk")
    menu = [b for row in main_menu(t, True).inline_keyboard for b in row]
    actions = {b.callback_data for b in menu}
    assert "m:war" in actions and not any(a.endswith(("-main", "-reserve")) for a in actions)
    row = clan_buttons(t, "missed", "reserve").inline_keyboard[0]
    assert [b.text.startswith("•") for b in row] == [False, True]

    def stats(**kwargs):
        rows = clan_buttons(t, "stats", "reserve", **kwargs).inline_keyboard
        return [[(b.callback_data, b.text.startswith("•")) for b in row] for row in rows]

    periods = [("m:stats-reserve-1", False), ("m:stats-reserve-10", True)]
    clans = [("m:stats-main-10", False), ("m:stats-reserve-10", True)]  # the period stays
    assert stats(period="10") == [periods, clans, [("m:warlog-reserve", False), ("m:main", False)]]
    only_clan = [("m:stats-reserve-10", False), ("m:warlog-reserve", False)]
    assert stats(period="10", reserve=False) == [periods, only_clan, [("m:main", False)]]
    # Nothing is lost by making the menu shorter.
    reachable = actions | {f"m:{other}" for action, other in RELATED.items() if f"m:{action}" in actions}
    assert len(menu) == 8 and {f"m:{action}" for action in CLAN_ACTIONS} <= reachable
    assert help_menu(t, True).inline_keyboard[0][0].callback_data == "m:settings"
    for name in {*ADMIN_COMMANDS, *PRIVATE_COMMANDS}:
        assert name.isascii() and all(f"cmd_{name}" in c for c in CATALOGS.values())


async def test_command_lists_and_every_listed_command_works(two_clans):
    feed, _ = two_clans
    lists = {}

    class Bot:
        async def set_my_commands(self, commands, scope):
            lists[scope.type] = [c.command for c in commands]

        async def delete_my_commands(self, scope, language_code):
            pass

    await register_commands(Bot())
    players, admins = lists["all_group_chats"], lists["all_chat_administrators"]
    assert "lvk" in players and "me" not in players and "kick" not in players
    assert set(players) < set(admins) and "kick" in admins
    for name in admins:
        assert await feed(msg_update(f"/{name}", chat_id=GROUP_ID, user_id=ADMIN_ID)), name
    for name in lists["all_private_chats"]:
        assert "I didn't get that" not in (await feed(private(f"/{name}")))[0], name


async def test_checklinks_switches_clans_by_button(two_clans):
    feed, db = two_clans
    await db.save_link("#P1", PLAYER_ID, "Alice", False)
    for update in (
        msg_update("/checklinks", chat_id=GROUP_ID, user_id=ADMIN_ID),
        callback_update("m:checklinks", chat_id=GROUP_ID, user_id=ADMIN_ID),  # the menu
        callback_update("m:checklinks-main", chat_id=GROUP_ID, user_id=ADMIN_ID),
    ):
        out = (await feed(update))[0]
        assert "Message the bot" in out and "Tap Start" in out
        assert "MAIN CLAN" in out and "✅ linked: 1 · ❌ not linked: 1" in out
        assert 0 < out.index(">❌ Bob</td>") < out.index(">✅ Alice</td>")  # those to chase come first
        assert '<tg-button type="copy_text" text="#P2">#P2</tg-button></td>' in out
    button = "m:checklinks-reserve"
    assert "RESERVE CLAN" in (await feed(callback_update(button, chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    assert (
        "RESERVE CLAN"
        in (await feed(msg_update("/checklinks резерв", chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    )
    # For everybody, also in private: that is where the copied tag is sent.
    for chat_id in (GROUP_ID, PLAYER_ID):
        assert "RESERVE CLAN" in (await feed(callback_update(button, chat_id=chat_id, user_id=PLAYER_ID)))[0]
        assert (
            ">✅ Alice</td>" in (await feed(msg_update("/checklinks", chat_id=chat_id, user_id=PLAYER_ID)))[0]
        )

    await db.save_link("#P2", PLAYER_ID, "Bob", False)
    out = (await feed(msg_update("/checklinks", chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    assert "❌ not linked: 0" in out and ">✅ Bob</td>" in out and ">❌" not in out


async def test_player_sets_their_time_zone(two_clans):
    feed, db = two_clans
    assert "Kyiv</b>" in (await feed(private("/timezone")))[0]
    assert "Kyiv</b>" in (await feed(callback_update("m:timezone", chat_id=PLAYER_ID, user_id=PLAYER_ID)))[0]
    assert "Toronto, New York</b>" in (await feed(private("/timezone Toronto")))[0]
    assert "don't know that city" in (await feed(private("/timezone nowhere")))[0]
    assert await db.user_timezone(PLAYER_ID) == "America/Toronto"
    assert "Tokyo</b>" in (await feed(private("/timezone tokyo")))[0]

    out = await feed(callback_update("tz:Europe/Warsaw", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert "Warsaw" in out[0] and await db.user_timezone(PLAYER_ID) == "Europe/Warsaw"
    # In a group everybody sets their own zone; the message of the one who asked stays as it is.
    assert await feed(callback_update("tz:Europe/London", chat_id=GROUP_ID, user_id=ADMIN_ID)) == []
    assert await db.user_timezone(ADMIN_ID) == "Europe/London"
    assert await db.user_timezone(PLAYER_ID) == "Europe/Warsaw"
    await feed(callback_update("tz:Mars/Base", chat_id=PLAYER_ID, user_id=PLAYER_ID))
    assert await db.user_timezone(PLAYER_ID) == "Europe/Warsaw"


def test_help_describes_every_listed_command():
    for language, catalog in CATALOGS.items():
        for name in {*ADMIN_COMMANDS, *PRIVATE_COMMANDS} - {"info"}:
            assert f"/{name}" in catalog["help_group"], (language, name)


async def test_health_tells_why_the_bot_is_silent(two_clans, monkeypatch):
    feed, db = two_clans
    services = test_bot_smoke._dispatcher().workflow_data
    get_clan = services["coc"].get_clan

    async def one_clan_down(tag):
        if tag == RESERVE:
            raise Maintenance(503)
        return await get_clan(tag)

    monkeypatch.setattr(services["coc"], "get_clan", one_clan_down)
    services["wars"].last_ok[MAIN] = datetime.now(UTC) - timedelta(minutes=40)
    await db.save_link("#P1", PLAYER_ID, "Alice", False)
    await db.mark_user_started(PLAYER_ID)

    command = msg_update("/health", chat_id=GROUP_ID, user_id=PLAYER_ID)
    assert "Linked" not in (await feed(command))[0]  # admins only
    for update in (
        msg_update("/health", chat_id=GROUP_ID, user_id=ADMIN_ID),
        callback_update("s:health", chat_id=GROUP_ID, user_id=ADMIN_ID),
    ):
        out = (await feed(update))[0]
        assert "war log is public" in out and "Linked: 1 of 2, personal reminders reach: 1" in out
        assert "⚠️ 🔄 Last successful update: 40m ago" in out
        assert "maintenance" in out.lower() and "No successful update since" in out


async def test_group_member_reaches_every_page_in_private(env):  # noqa: F811
    feed, db, session = env
    await db.set_chat_clan(GROUP_ID, MAIN)
    for page, button in (("m:lvk", "m:lvktab"), ("m:stats", "m:warlog")):
        await feed(callback_update(page, chat_id=PLAYER_ID, user_id=PLAYER_ID))
        rows = [c for c in session.calls if getattr(c, "reply_markup", None)][-1].reply_markup.inline_keyboard
        assert f"{button}-main" in [b.callback_data for row in rows for b in row]
    await feed(private("/war #2QQ"))
    assert not session.calls[-1].reply_markup  # somebody else's clan: nothing to switch to


async def test_private_access_tracks_group_and_reserve(two_clans, monkeypatch):
    from types import SimpleNamespace

    from aiogram.methods import GetChatMember

    feed, db = two_clans
    await db.set_chat_rules(GROUP_ID, "Mirror first")
    assert "Mirror first" in (await feed(private("/rules")))[0]
    assert "/settings" not in (await feed(private("/help")))[0]
    original = test_bot_smoke.FakeSession.make_request

    async def left(self, bot, method, **kwargs):
        if isinstance(method, GetChatMember):
            return SimpleNamespace(status="left")
        return await original(self, bot, method, **kwargs)

    monkeypatch.setattr(test_bot_smoke.FakeSession, "make_request", left)
    guest = Translator("en")("guest_help")
    for command in ("/start", "/war@cocwarbot", "/checklinks", "/rules", "/menu", "/stats", "/raid"):
        assert await feed(private(command)) == [guest]
    assert await feed(callback_update("m:rules", chat_id=PLAYER_ID, user_id=PLAYER_ID)) == []

    async def player(self, tag):
        return test_bot_smoke.Player(tag, "Bob", 15, test_bot_smoke.PlayerClan(RESERVE, "Reserve"))

    roster = [SimpleNamespace(tag="#2PL")]

    async def get_clan(self, tag):
        return SimpleNamespace(members=roster if tag == RESERVE else [])

    monkeypatch.setattr(test_bot_smoke.FakeCoc, "get_player", player)
    monkeypatch.setattr(test_bot_smoke.FakeCoc, "get_clan", get_clan)
    await feed(private("#2PL"))
    assert "Mirror first" in (await feed(private("/rules")))[0]
    roster.clear()
    assert await feed(private("/rules")) == [guest]
    assert await feed(callback_update("m:rules", chat_id=PLAYER_ID, user_id=PLAYER_ID)) == []
