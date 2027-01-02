import re
from datetime import timedelta

from clanwarden import texts
from clanwarden.coc.models import War
from clanwarden.db import Link, PlayerStats, WarRecord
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


def _stats(*players):
    return texts.clan_stats(EN, "Our Clan", WarRecord(wars=3, wins=2, losses=1, ties=0), list(players))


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


def test_clan_stats_names_cannot_break_the_table():
    text = _stats(PlayerStats("#1", "a\n\u202eb<i>", 1, 2, 2, 6, 2, 200))
    assert ">a b&lt;i&gt;</td>" in text
