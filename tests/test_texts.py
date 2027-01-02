import re
from datetime import timedelta
from types import SimpleNamespace

import pytest

from clanwarden import texts
from clanwarden.coc.models import War
from clanwarden.db import Link, PlayerStats, WarAttack, WarRecord
from clanwarden.i18n import CATALOGS, DEFAULT_LANGUAGE, Translator
from tests.factories import NOW, clan, member, war_json

EN, RU, UK = Translator("en"), Translator("ru"), Translator("uk")


def test_names_are_html_escaped():
    ours = clan("#OURS", "<b>Clan</b>", [member("#P1", "a&b<script>", 1, 0)])
    war = War.from_api(war_json(ours=ours))
    text = texts.war_summary(EN, war, NOW) + texts.missed_list(EN, war, {}, use_mentions=False)
    assert "<script>" not in text
    assert "a&amp;b&lt;script&gt;" in text
    assert "&lt;b&gt;Clan&lt;/b&gt;" in text


def test_missed_list_mentions_linked_players():
    war = War.from_api(war_json())
    links = {"#P2": Link(player_tag="#P2", telegram_id=42, player_name="Bob", verified=True)}
    text = texts.missed_list(EN, war, links, use_mentions=True)
    assert '<a href="tg://user?id=42">Bob</a>' in text
    assert "Alice" not in text  # already used both attacks


def test_fmt_duration_is_localized():
    assert texts.fmt_duration(EN, timedelta(hours=3, minutes=5)) == "3h 5m"
    assert texts.fmt_duration(RU, timedelta(hours=3, minutes=5)) == "3ч 5м"
    assert texts.fmt_duration(EN, timedelta(minutes=40)) == "40m"
    assert texts.fmt_duration(EN, timedelta(seconds=-5)) == "0m"


def test_same_war_in_both_languages():
    war = War.from_api(war_json())
    assert "Battle day" in texts.war_summary(EN, war, NOW)
    assert "День атак" in texts.war_summary(RU, war, NOW)


def _rows(text):
    return [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row) for row in text.split("<tr>")[1:]]


def test_war_page_and_missed_report():
    war = War.from_api(war_json())
    page = texts.war_page(EN, war, NOW)
    assert _rows(page) == [
        ["⚔️", "Our Clan", "Rivals"],
        ["⭐ Stars", "<b>0</b>", "<b>0</b>"],
        ["💥 Destruction", "0.0%", "0.0%"],
        ["🗡 Attacks", "2/4", "1/4"],
    ]
    assert "<b>2</b></p>" in page  # attacks left
    assert _rows(texts.missed_report(EN, war, NOW)) == [["№", "Player", "Left"], ["2", "Bob", "2"]]

    preparation = War.from_api(war_json("preparation"))
    assert "<table" not in texts.war_page(EN, preparation, NOW) + texts.missed_report(EN, preparation, NOW)

    ours = clan("#OURS", "Our Clan", [member(f"#P{i}", f"P{i:02}", i) for i in range(1, 31)])
    crowd = texts.missed_report(EN, War.from_api(war_json("warEnded", ours=ours)), NOW)
    assert (
        ">Missed</th>" in crowd
        and "<summary>More players: 20</summary>" in crowd
        and all(f">P{i:02}<" in crowd for i in range(1, 31))
    )


def test_my_accounts_table_marks_every_attack():
    def war(state, **kwargs):
        ours = clan("#OURS", "x", [member("#P1", "x", 1, 1, 3)])
        return War.from_api(war_json(state, ours=ours, **kwargs))

    def row(war):
        return _rows(texts.my_accounts(EN, [Link("#P1", 1, "<Ann>", True)], {"#P1": war}))[1][1:]

    assert row(war("inWar")) == ["<b>3</b>⭐", "75%", "⏳"]
    assert row(war("warEnded")) == ["<b>3</b>⭐", "75%", "❗"]
    assert row(war("inWar", attacks_per_member=1)) == ["<b>3</b>⭐", "75%"]
    assert row(None) == ["–"]
    links = [Link("#P1", 1, "Ann", True), Link("#P1C", 1, "Cwl", True), Link("#P3", 1, "\u200e ", True)]
    cwl_war = War.from_api(war_json(ours=clan("#C", "x", [member("#P1C", "x", 1)]), attacks_per_member=1))
    page = texts.my_accounts(EN, links, {"#P1": war("inWar"), "#P1C": cwl_war})
    assert _rows(page)[2:] == [["✅ Cwl", "⏳", "·"], ["✅ –", "❔", "❔"]]
    assert "one attack in CWL" in page and "not in the current war" not in page
    outsider = texts.my_accounts(EN, [Link("#P9", 1, "Bob", True)], {"#P9": war("inWar")})
    assert _rows(outsider)[1][1:] == ["–", "–"] and "not in the current war" in outsider


def test_catalogs_have_the_same_keys():
    # A missing key would silently fall back to English — catch it here instead.
    assert set(CATALOGS["ru"]) == set(CATALOGS["en"])
    assert set(CATALOGS["uk"]) == set(CATALOGS["en"])


def test_catalog_placeholders_match():
    import string

    def fields(template):
        return {name for _, name, _, _ in string.Formatter().parse(template) if name}

    for key, template in CATALOGS["en"].items():
        assert fields(CATALOGS["ru"][key]) == fields(template), key
        assert fields(CATALOGS["uk"][key]) == fields(template), key


def test_unknown_language_falls_back_to_ukrainian():
    assert Translator().language == Translator("de").language == DEFAULT_LANGUAGE == "uk"


def _stats(*players, attacks=(), attendance=(), places=None, wars=3):
    return texts.clan_stats(
        EN,
        "Our Clan",
        WarRecord(wars=wars, wins=2, losses=1, ties=0),
        list(players),
        list(attacks),
        list(attendance),
        places or {},
    )


def test_clan_stats_shows_totals_when_attacks_are_unknown():
    text = _stats(
        PlayerStats("#1", "Ann", 3, 5, 6, 12, 3, 450),
        PlayerStats("#2", "Bob", 1, 1, 2, 3, 1, 100),
        PlayerStats("#3", "Cid", 1, 0, 2, 0, 0, 0),
        PlayerStats("#4", "Dan", 1, 1, 2, 2, 0, 70),
    )
    rows = [re.findall(r"<td[^>]*>(.*?)</td>", row) for row in text.split("<tr>")[2:]]
    assert [row for row in rows if row] == [
        ["1", "Ann", "<b>12</b>⭐", "90%"],
        ["2", "Bob", "<b>3</b>⭐", "100%"],
        ["3", "Dan", "<b>2</b>⭐", "70%"],
        ["4", "Cid", "–"],
    ]


def test_clan_stats_table_shows_everyone_and_each_attack():
    players = [
        PlayerStats("#1", "Ann", 1, 2, 2, 6, 2, 200),
        PlayerStats("#2", "Bob", 1, 2, 2, 3, 1, 140),
        PlayerStats("#3", "Cid", 1, 1, 2, 2, 0, 80),
        PlayerStats("#4", "Dan", 1, 0, 2, 0, 0, 0),
    ]
    attacks = [
        WarAttack(tag, "x", 5, 5, stars, percent, False, number)
        for tag, number, stars, percent in (
            ("#1", 1, 3, 100),
            ("#1", 2, 3, 100),
            ("#2", 1, 0, 40),
            ("#2", 2, 3, 100),
            ("#3", 1, 2, 80),
        )
    ]
    text = _stats(*players, attacks=attacks, wars=1)
    assert "3⭐: 1</b><br><b>6⭐</b>: Ann</blockquote><table" in text
    shown, folded = text.split("<details><summary>More players: 1</summary>")
    assert shown.count("<tr>") == 4 and ">Dan</td>" in folded  # the header and three players
    rows = [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row) for row in text.split("<tr>")[1:]]
    assert rows.pop(4) == rows[0]  # the folded table repeats the header
    assert rows == [
        ["№", "Player", "Attack 1", "Attack 2"],
        ["1", "Ann", "→5", "<b>3</b>⭐", "100%", "→5", "<b>3</b>⭐", "100%"],
        ["2", "Bob", "→5", "<b>0</b>⭐", "40%", "→5", "<b>3</b>⭐", "100%"],
        ["3", "Cid", "→5", "<b>2</b>⭐", "80%", "–"],
        ["4", "Dan", "–", "–"],
    ]
    assert "Total stars" not in text  # nothing is summed up in a single war
    # The order and the numbers of the war map; Ann was not in the latest war.
    text = _stats(*players, attacks=attacks, places={"#4": 1, "#3": 2, "#2": 7})
    assert re.findall(r"<td[^>]*>([^<]*)</td><td[^>]*>(Ann|Bob|Cid|Dan)</td>", text) == [
        ("1", "Dan"),
        ("2", "Cid"),
        ("7", "Bob"),
        ("–", "Ann"),
    ]
    # Nobody played twice, but these are two wars: targets would be misleading.
    assert "→" not in _stats(*players, attacks=attacks, wars=2).split("</table>")[0]
    # One attack is unknown: totals instead of columns with holes.
    partial = _stats(*players, attacks=attacks[1:])
    assert "Attack 1" not in partial and "<b>6</b>⭐</td>" in partial and "<footer>" in partial


def test_clan_stats_table_keeps_the_column_of_an_attack_nobody_made():
    idle, cwl = PlayerStats("#1", "Ann", 1, 0, 2, 0, 0, 0), PlayerStats("#1", "Ann", 1, 0, 1, 0, 0, 0)
    assert "Attack 2" in _stats(idle) and "All attacks" not in _stats(idle)
    assert "Attack 1" in _stats(cwl) and "Attack 2" not in _stats(cwl)


def test_clan_stats_table_sums_stars_over_several_wars():
    attacks = [WarAttack("#1", "Ann", 5, 5, stars, percent, False) for stars, percent in ((3, 100), (1, 50))]
    text = _stats(PlayerStats("#1", "Ann", 2, 2, 2, 4, 1, 150), attacks=attacks)
    assert (
        ">75%</td></tr>" in text
        and "<b>4</b>⭐</td>" in text
        and "Attack 2" not in text
        and "<footer>" in text
    )


def test_clan_stats_folds_uphill_attacks_one_line_per_player():
    ann = [
        WarAttack("#1", "Ann", 20, target, stars, 90, False)
        for target, stars in ((17, 1), (18, 3), (12, 3), (10, 2), (15, 3), (16, 2))  # 17 and 18 do not count
    ]
    text = _stats(
        attacks=[
            *ann,
            WarAttack("#2", "<Bob>", 9, 6, 2, 80, False),
            WarAttack("#3", "Cid", 9, 1, 1, 50, False),
        ]
    )
    assert "<summary>💪 Attacked 3+ places up, 2⭐ or more: 2</summary>" in text
    assert "<b>Ann</b>: 20 → 12 (3⭐), 20 → 15 (3⭐), 20 → 10 (2⭐) +1<br>" in text
    assert "<b>&lt;Bob&gt;</b>: 9 → 6 (2⭐)</p>" in text
    assert "places up" not in _stats()


def test_clan_stats_sorts_attacks_by_quality():
    def hit(tag, stars, destruction, cleanup=False):
        return WarAttack(tag, f"P{tag}", 5, 5, stars, destruction, cleanup)

    attacks = [hit("1", 3, 100), hit("2", 3, 100), hit("2", 3, 100), hit("3", 3, 100, True)]
    attacks += [hit("4", 2, 69), hit("5", 2, 70), hit("6", 1, 88), hit("7", 0, 40)]
    folds = dict(re.findall(r"<summary>([^<]*)</summary><p>(.*?)</p>", _stats(attacks=attacks)))
    assert folds == {
        "🔥 Great attacks, 3⭐: 3": "P2 ×2, P1",
        "🧹 Cleaned up after others: 1": "P3",
        "📚 Needs practice, 2⭐ below 70%: 1": "P4",
        "💀 Awful attacks, 0–1⭐: 2": "P6, P7",
    }


def test_clan_stats_fits_telegram_limits():
    players = [PlayerStats(f"#{i}", f"Player {i:08}", 50, 50, 51 + i % 50, 150, 49, 5000) for i in range(700)]
    players += [
        PlayerStats(f"#X{i}", f"Perfect {i:07}", 50, n := 1 + i % 100, n, n * 3, n, n * 100)
        for i in range(300)
    ]
    kinds = [(3, 100, False), (3, 100, True), (2, 60, False), (1, 50, False)] * 2
    attacks = [WarAttack(p.tag, p.name, 50, 10, *kind) for p in players for kind in kinds]
    attendance = [("01.01", {p.tag: (p.name, 2, 1) for p in players})] * 5
    text = _stats(*players, attacks=attacks, attendance=attendance)
    _assert_fits(text)
    assert "<p>More players: 900</p>" in text

    players = [PlayerStats(f"#{i}", f"Player {i:08}", 4, 8, 9 + i % 50, 18, 4, 620) for i in range(700)]
    attacks = [
        WarAttack(p.tag, p.name, 50, 10, *kind, 1 + i % 2) for p in players for i, kind in enumerate(kinds)
    ]
    attendance = [("01.01", {p.tag: (p.name, 2, 1) for p in players})] * 5
    text = _stats(*players, attacks=attacks, attendance=attendance)
    _assert_fits(text)
    assert "Attack 2" in text


def _assert_fits(text):
    assert len(re.findall(r"<(?:tr|p|table|details|summary|footer|blockquote)\b", text)) < 500
    assert len(re.sub(r"<[^>]+>", "", text)) < 32768


@pytest.mark.parametrize(
    ("wars", "level"),
    [
        ([(2, 0)], 0),
        ([(2, 1)], 1),
        ([(2, 1), None, (2, 1)], 2),  # a war without the player changes nothing
        ([(2, 1), (2, 1), (2, 0)], 1),  # a clean war takes one step back
        ([(2, 1), (2, 0), (2, 0), (2, 1)], 1),
        ([(2, 2)], 5),  # no attacks at all: straight to the top
        ([(2, 2), (2, 1)], 5),
        ([(2, 2), (2, 0)], 4),
        ([(1, 1)], 1),  # CWL: the only attack is one step
        ([(1, 1)] * 5, 5),
    ],
)
def test_missed_level(wars, level):
    assert texts.missed_level(wars) == level


def test_clan_stats_missed_table():
    attendance = [
        ("01.01", {"#1": ("Old", 2, 1), "#2": ("Bob", 2, 0), "#3": ("Cid", 2, 1)}),
        ("03.01", {"#1": ("A<nn", 2, 1), "#2": ("Bob", 2, 2), "#3": ("Cid", 2, 0)}),
        ("05.01", {"#1": ("A<nn", 1, 1)}),
    ]
    text = _stats(attendance=attendance)
    table = text[text.index("<summary>❗ Missed attacks in recent wars: 2</summary>") :]
    rows = [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row) for row in table.split("<tr>")[1:]]
    assert rows == [
        ["Player", "01.01", "03.01", "05.01"],
        ["🔴 Bob", "✅", "<b>−2</b>", "·"],
        ["🟡 A&lt;nn", "<b>−1</b>", "<b>−1</b>", "<b>−1</b>"],
    ]  # Cid made up for the miss
    assert "Nobody missed" not in text
    redeemed = _stats(attendance=[(date, {"#3": war["#3"]}) for date, war in attendance[:2]])
    assert "❗" not in redeemed and "Nobody missed" not in redeemed
    assert "Nobody missed" in _stats(attendance=[("01.01", {"#2": ("Bob", 2, 0)})])


def test_clan_stats_names_cannot_break_the_table():
    text = _stats(PlayerStats("#1", "a\n\u202eb<i>", 1, 2, 2, 5, 1, 190))
    assert ">a b&lt;i&gt;</td>" in text


def test_the_last_war_is_dated_by_the_clans_clock():
    record = WarRecord(1, 1, 0, 0, "Rivals", "2027-01-01T23:00:00+00:00")
    assert "vs <b>Rivals</b> · 02.01" in texts.clan_stats(EN, "Our Clan", record, [], [], [], {})


def test_cwl_page_names_the_league_and_the_round_once():
    war = War.from_api(war_json(attacks_per_member=1))
    group = SimpleNamespace(season="2027-01-01", rounds=[()] * 7)
    page = texts.cwl_round(UK, SimpleNamespace(group=group, round_number=1, war=war), NOW)
    assert "<b>ЛВК</b> · сезон 2027-01 · раунд 1/7" in page
    assert page.count("ЛВК") == page.count("раунд") == 1 and "· 2×2" in page
