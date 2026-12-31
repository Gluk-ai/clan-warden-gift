"""One group following two clans: main clan in chats, the second in chat_clans."""

import pytest

from clanwarden.config import ConfigError, load_settings
from clanwarden.db import Database

MAIN, RESERVE = "#2RJCYJYLC", "#2CGPUCQ28"


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "multi.db")
    await database.connect()
    yield database
    await database.close()


async def test_group_with_two_clans_yields_one_entry_per_clan(db):
    await db.ensure_chat(-100)
    await db.set_chat_clan(-100, MAIN)
    await db.add_chat_clan(-100, RESERVE)

    chats = await db.configured_chats()
    assert sorted(c.clan_tag for c in chats) == sorted([MAIN, RESERVE])
    assert {c.chat_id for c in chats} == {-100}
    assert sorted(await db.tracked_clans()) == sorted([MAIN, RESERVE])


async def test_adding_the_same_clan_twice_is_harmless(db):
    await db.ensure_chat(-100)
    await db.set_chat_clan(-100, MAIN)
    await db.add_chat_clan(-100, RESERVE)
    await db.add_chat_clan(-100, RESERVE)

    assert len(await db.configured_chats()) == 2


async def test_deleting_a_group_removes_its_extra_clans(db):
    await db.ensure_chat(-100)
    await db.set_chat_clan(-100, MAIN)
    await db.add_chat_clan(-100, RESERVE)

    await db.delete_chat(-100)
    assert await db.configured_chats() == []
    assert await db.tracked_clans() == []


def _env(monkeypatch, **values):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("COC_API_TOKEN", "c")
    monkeypatch.delenv("CLAN_TAG", raising=False)
    monkeypatch.delenv("EXTRA_CLAN_TAG", raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_env_sets_main_and_reserve_clan(monkeypatch):
    _env(monkeypatch, CLAN_TAG=MAIN, EXTRA_CLAN_TAG=RESERVE)
    settings = load_settings(env_file=None)
    assert (settings.bootstrap_clan_tag, settings.bootstrap_extra_clan_tag) == (MAIN, RESERVE)


def test_reserve_clan_without_main_clan_is_rejected(monkeypatch):
    _env(monkeypatch, EXTRA_CLAN_TAG=RESERVE)
    with pytest.raises(ConfigError):
        load_settings(env_file=None)
