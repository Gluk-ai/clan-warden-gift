"""/kick and /kicked: the group's memory of players it has thrown out."""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

from clanwarden.bot.handlers.kicked import find_players
from clanwarden.coc.models import War
from clanwarden.services.notifier import Notifier
from clanwarden.services.wars import WarService
from tests.factories import NOW, clan, member, war_json
from tests.test_bot_smoke import ADMIN_ID, GROUP_ID, PLAYER_ID, callback_update, env, msg_update  # noqa: F401
from tests.test_player_flow import MAIN, two_clans  # noqa: F401


def group(text, user=ADMIN_ID):
    return msg_update(text, chat_id=GROUP_ID, user_id=user)


def test_find_players():
    names = {"#1": "Ｙｏｎ Ko", "#2": "Yon", "#3": "Bob", "#4": "bob"}
    assert find_players("yon ko afk for a month", names) == ({"#1": "Ｙｏｎ Ko"}, "afk for a month")
    assert find_players("YON afk", names) == ({"#2": "Yon"}, "afk")
    assert set(find_players("bob", names)[0]) == {"#3", "#4"}
    assert find_players("nobody", names) == ({}, "")


async def test_kick_and_kicked(two_clans):  # noqa: F811
    feed, db = two_clans
    assert "Only group admins" in (await feed(group("/kick Mainer", PLAYER_ID)))[0]
    assert await db.kicked(GROUP_ID) == {}

    assert "Remembered: <b>Reserver</b>" in (await feed(group("/kick reserver <afk> again")))[0]
    await feed(group("/kick Reserver"))  # without a reason: the old one stays
    assert (await db.kicked(GROUP_ID))["#2PL"].reason == "<afk> again"
    assert "Who exactly" in (await feed(group("/kick main")))[0]  # a part of the name: ask first
    assert "couldn't find" in (await feed(group("/kick nobody")))[0]
    assert "#2PY" not in await db.kicked(GROUP_ID)
    assert "Remembered: <b>Bob</b>" in (await feed(group("/kick #2PC")))[0]

    page = (await feed(group("/kicked")))[0]
    assert "Kicked players: 2" in page and "&lt;afk&gt; again</td>" in page

    await feed(callback_update("k:del:#2PC", chat_id=GROUP_ID, user_id=PLAYER_ID))
    assert "#2PC" in await db.kicked(GROUP_ID)
    await feed(callback_update("k:del:#2PC", chat_id=GROUP_ID, user_id=ADMIN_ID))
    await feed(callback_update("k:add:#2PY", chat_id=GROUP_ID, user_id=ADMIN_ID))
    assert {tag: k.name for tag, k in (await db.kicked(GROUP_ID)).items()} == {
        "#2PL": "Reserver",
        "#2PY": "Mainer",
    }


async def test_kicked_player_is_marked_on_preparation_day(two_clans, monkeypatch):  # noqa: F811
    feed, db = two_clans
    await db.add_kicked(GROUP_ID, "#2PY", "Old name", "")
    sent = []

    async def fake_send(bot, chat_id, text, thread_id=None, reply_markup=None):
        sent.append(text)
        return 1

    monkeypatch.setattr("clanwarden.services.notifier.send_html", fake_send)
    ours = clan(MAIN, "x", [member("#2PY", "New <name>", 1), member("#2PU", "Good", 2)])
    war = War.from_api(war_json("preparation", ours=ours))

    class Wars:
        async def active_wars(self, tag):
            return [war] if tag == MAIN else []

        async def current_cwl(self, tag):
            return None

        async def regular_war(self, tag):
            return war

        war_for_display = regular_war

    await Notifier(None, db, Wars(), 60).tick(NOW - timedelta(days=1))
    assert len(sent) == 1 and sent[0].endswith("now in this war:</b> New &lt;name&gt;")

    from tests import test_bot_smoke

    monkeypatch.setitem(test_bot_smoke._dispatcher().workflow_data, "wars", Wars())
    for command in ("/war", "/missed"):
        assert "New &lt;name&gt;</blockquote>" in (await feed(group(command, PLAYER_ID)))[0]
    # Somebody else's clan: the kicked player may play there.
    assert "⛔" not in (await feed(group("/war #8YYGG", PLAYER_ID)))[0]
    # Strangers in private chat don't see the group's marks.
    private = (await feed(msg_update("/war", chat_id=PLAYER_ID, user_id=PLAYER_ID)))[0]
    assert "⛔" not in private


async def test_a_choice_by_button_says_how_to_add_the_reason(two_clans):  # noqa: F811
    feed, db = two_clans
    out = (await feed(callback_update("k:add:#2PY", chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    assert "<code>/kick #2PY reason</code>" in out
    await db.add_kicked(GROUP_ID, "#2PY", "Mainer", "afk")
    # The old reason stays, and the admin is told how to replace it.
    out = (await feed(callback_update("k:add:#2PY", chat_id=GROUP_ID, user_id=ADMIN_ID)))[0]
    assert "change the reason" in out and (await db.kicked(GROUP_ID))["#2PY"].reason == "afk"
    assert "change the reason" not in (await feed(group("/kick Mainer again")))[0]


async def test_a_long_list_can_be_searched(two_clans):  # noqa: F811
    feed, db = two_clans
    for i in range(51):
        await db.add_kicked(GROUP_ID, f"#{i}", f"Ｐlayer{i}", "")
    page = (await feed(group("/kicked")))[0]
    assert "50/51" in page and "layer50<" in page and "layer0<" not in page
    assert "layer0<" in (await feed(group("/kicked player0")))[0]
    assert "Nobody like that" in (await feed(group("/kicked stranger")))[0]


async def test_kicked_player_in_the_next_cwl_round(two_clans, monkeypatch):  # noqa: F811
    feed, db = two_clans
    await db.add_kicked(GROUP_ID, "#2PY", "Back", "")

    def war(state, player):
        ours = clan(MAIN, "x", [member(player, "Back", 1)])
        return replace(War.from_api(war_json(state, ours=ours, attacks_per_member=1)), cwl_season="2026-01")

    wars = WarService(None)
    rounds = [
        SimpleNamespace(
            round_number=n, war=war(state, player), group=SimpleNamespace(season="2026-01", rounds=[])
        )
        for n, (state, player) in enumerate((("inWar", "#2PU"), ("preparation", "#2PY")), 1)
    ]

    async def cwl_rounds(tag):
        return None, rounds

    monkeypatch.setattr(wars, "cwl_rounds", cwl_rounds)

    from tests import test_bot_smoke

    monkeypatch.setitem(test_bot_smoke._dispatcher().workflow_data, "wars", wars)
    for command in ("/war", "/missed", "/lvk"):
        out = (await feed(group(command, PLAYER_ID)))[0]
        assert "next CWL round:</b> Back</blockquote>" in out and "now in this war" not in out
