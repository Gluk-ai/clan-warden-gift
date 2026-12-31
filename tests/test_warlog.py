import asyncio
from types import SimpleNamespace

from clanwarden.bot import views
from clanwarden.i18n import Translator


class FakeCoc:
    def __init__(self, items):
        self.items = items

    async def get_warlog(self, tag):
        return self.items

    async def get_clan(self, tag):
        return SimpleNamespace(name="Our Clan")


WIN = {
    "result": "win",
    "endTime": "20261230T125206.000Z",
    "teamSize": 30,
    "clan": {"stars": 70, "destructionPercentage": 88.5},
    "opponent": {"name": "HAN.TAG...CLAN", "stars": 65, "destructionPercentage": 80.0},
}


def test_warlog_shows_totals_per_war():
    coc = FakeCoc([WIN])
    out = asyncio.run(views.view_warlog(Translator("en"), coc, "#OURS", 5))
    assert "30.12.2026" in out
    assert "HAN.TAG...CLAN" in out
    assert "Victory" in out
    assert "⭐ 70 : 65" in out
    assert "88.5%" in out
    assert "30×30" in out


def test_warlog_cwl_season_has_no_opponent():
    season = {
        "result": None,
        "endTime": "20261210T080000.000Z",
        "clan": {"stars": 200},
        "opponent": {"stars": 180},
    }
    out = asyncio.run(views.view_warlog(Translator("en"), FakeCoc([season]), "#OURS", 5))
    assert "CWL · ⭐ 200" in out and "?" not in out


def test_warlog_empty_and_limit():
    empty = asyncio.run(views.view_warlog(Translator("en"), FakeCoc([]), "#OURS", 5))
    assert "No past wars" in empty
    many = asyncio.run(views.view_warlog(Translator("en"), FakeCoc([WIN, WIN, WIN]), "#OURS", 2))
    assert many.count("HAN.TAG...CLAN") == 2
