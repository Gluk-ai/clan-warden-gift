"""What an ordinary player does: link by sending a tag, reminders, two clans on buttons."""

from datetime import timedelta

import pytest

from clanwarden.app import GROUP_COMMANDS, PRIVATE_COMMANDS
from clanwarden.bot import views
from clanwarden.bot.keyboards import clan_buttons, main_menu
from clanwarden.coc.models import Player, PlayerClan, War
from clanwarden.i18n import CATALOGS, Translator
from clanwarden.services.notifier import Notifier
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

    async def fake_send(bot, chat_id, text, thread_id=None):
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
    assert stats(period="10") == [periods, clans, [("m:main", False)]]
    assert stats(period="10", reserve=False) == [periods, [("m:main", False)]]
    for name in {*GROUP_COMMANDS, *PRIVATE_COMMANDS}:
        assert name.isascii() and all(f"cmd_{name}" in c for c in CATALOGS.values())


async def test_checklinks_for_the_reserve(two_clans):
    feed, _ = two_clans
    out = await feed(msg_update("/checklinks резерв", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert "Linked accounts" in out[0]


async def test_me_shows_accounts_in_both_clans(two_clans):
    _, db = two_clans
    await db.save_link("#2PY", PLAYER_ID, "First", False)
    await db.save_link("#2PL", PLAYER_ID, "Second", False)
    home = {"#2PY": MAIN, "#2PL": RESERVE}

    class Coc:
        async def get_player(self, tag):
            return Player(tag=tag, name="x", townhall=15, clan=PlayerClan(home[tag], "x"))

    class Wars:
        async def war_for_display(self, clan_tag):
            tag, stars = ("#2PY", 3) if clan_tag == MAIN else ("#2PL", 2)
            return War.from_api(war_json(ours=clan(clan_tag, "x", [member(tag, "x", 1, 1, stars)])))

    out = await views.view_me(Translator("en"), Wars(), db, Coc(), PLAYER_ID)
    first, second = out.split("Second")
    assert "<b>3</b>⭐" in first and "<b>2</b>⭐" in second and "not in the current war" not in out


async def test_player_sets_their_time_zone(two_clans):
    feed, db = two_clans
    assert "Europe/Kyiv" in (await feed(private("/timezone")))[0]
    assert "America/Toronto" in (await feed(private("/timezone Toronto")))[0]
    assert "Toronto" in (await feed(private("/timezone nowhere")))[0]  # an example, nothing saved
    assert await db.user_timezone(PLAYER_ID) == "America/Toronto"
