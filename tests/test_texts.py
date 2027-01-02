import re
from datetime import timedelta

from clanwarden import texts
from clanwarden.coc.models import War
from clanwarden.db import Link, PlayerStats, WarAttack, WarRecord
from clanwarden.i18n import CATALOGS, DEFAULT_LANGUAGE, Translator
from tests.factories import NOW, clan, member, war_json

EN, RU = Translator("en"), Translator("ru")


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


def _stats(*players, attacks=()):
    return texts.clan_stats(
        EN, "Our Clan", WarRecord(wars=3, wins=2, losses=1, ties=0), list(players), list(attacks)
    )


def test_clan_stats_groups_missed_attacks_by_how_many_were_allowed():
    text = _stats(
        PlayerStats("#1", "Ann", 3, 5, 6, 12, 3, 450),
        PlayerStats("#2", "Bob", 1, 1, 2, 3, 1, 100),
        PlayerStats("#3", "Cid", 1, 0, 2, 0, 0, 0),
        PlayerStats("#4", "Dan", 1, 1, 2, 2, 0, 70),
    )
    rows = [re.findall(r"<td[^>]*>(.*?)</td>", row) for row in text.split("<tr>")[2:]]
    assert rows == [
        ["1", "Ann", "<b>12</b>", "2.4", "90%"],
        ["2", "Bob", "<b>3</b>", "3.0", "100%"],
        ["3", "Dan", "<b>2</b>", "2.0", "70%"],
    ]
    assert text.endswith("<b>2/2</b>: Cid<br><b>1/2</b>: Bob, Dan<br><b>1/6</b>: Ann</p></details>")


def test_clan_stats_folds_everyone_after_the_tenth_and_loses_nobody():
    text = _stats(*(PlayerStats(f"#{i}", f"P{i:02}", 1, 1, 2, 3, 1, 100) for i in range(53)))
    shown, folded = text.split("<details>", 1)
    assert shown.count("<tr>") == 11  # the header and ten players
    assert "<summary>More players: 43</summary>" in folded
    assert "<summary>❗ Players with missed attacks: 53</summary>" in folded
    assert all(text.count(f"P{i:02}") == 2 for i in range(53))  # in the table and in the missed list


def test_clan_stats_without_attacks_has_no_table():
    text = _stats(PlayerStats("#1", "Ann", 1, 0, 2, 0, 0, 0))
    assert "<table" not in text and "<b>2/2</b>: Ann" in text


def test_clan_stats_praises_perfect_players_and_keeps_their_place():
    text = _stats(
        PlayerStats("#1", "Ann", 1, 2, 2, 6, 2, 200),
        PlayerStats("#2", "Bob", 1, 1, 2, 3, 1, 100),  # skipped an attack: not perfect
        PlayerStats("#3", "Cid", 2, 4, 4, 12, 4, 400),
    )
    assert "3⭐: 2</b><br><b>12⭐</b>: Cid<br><b>6⭐</b>: Ann</blockquote>" in text
    assert text.count("<tr>") == 2 and '<td align="right">3</td><td align="left">Bob</td>' in text
    only_perfect = _stats(PlayerStats("#1", "Ann", 1, 2, 2, 6, 2, 200))
    assert "<table" not in only_perfect and "<footer" not in only_perfect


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
    folds = dict(re.findall(r"<summary>(.*?)</summary><p>(.*?)</p>", _stats(attacks=attacks)))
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
    text = _stats(*players, attacks=attacks)
    assert len(re.findall(r"<(?:tr|p|table|details|summary|footer|blockquote)\b", text)) < 500
    assert len(re.sub(r"<[^>]+>", "", text)) < 32768
    assert "<p>More players: 590</p>" in text


def test_clan_stats_names_cannot_break_the_table():
    text = _stats(PlayerStats("#1", "a\n\u202eb<i>", 1, 2, 2, 5, 1, 190))
    assert ">a b&lt;i&gt;</td>" in text
