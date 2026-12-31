"""Database copies: usable, rotated, and sent to the owner only when there is something new."""

import sqlite3
from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest

from clanwarden.config import ConfigError, load_settings
from clanwarden.db import Database
from clanwarden.i18n import CATALOGS
from clanwarden.services.backup import KEEP, Backup

DAY = date(2027, 1, 1)
OWNER = 42


@pytest.fixture
async def db(tmp_path):
    database = Database(tmp_path / "clanwarden.db")
    await database.connect()
    await database.save_link("#2PP", 7, "Player", False)
    yield database
    await database.close()


async def test_copy_of_an_open_database_contains_links(db):
    backup = Backup(AsyncMock(), db.path)
    await backup.tick(DAY)

    conn = sqlite3.connect(backup.folder / "clanwarden-2027-01-01.db")
    assert conn.execute("SELECT player_tag, telegram_id FROM links").fetchall() == [("#2PP", 7)]
    conn.close()
    backup.bot.send_document.assert_not_called()  # no BACKUP_CHAT_ID: nothing leaves the server


async def test_only_the_last_copies_are_kept(db):
    backup = Backup(AsyncMock(), db.path)
    for n in range(KEEP + 3):
        await backup.tick(DAY + timedelta(days=n))

    names = sorted(p.name for p in backup.folder.iterdir())
    assert len(names) == KEEP
    assert names[0] == "clanwarden-2027-01-04.db"


async def test_sent_on_change_or_weekly_but_not_daily(db):
    backup = Backup(AsyncMock(), db.path, OWNER)
    send = backup.bot.send_document
    await backup.tick(DAY)
    await backup.tick(DAY)
    await backup.tick(DAY + timedelta(days=1))
    assert send.await_count == 1
    assert send.await_args.args[0] == OWNER

    await db.save_link("#2QQ", 8, "Other", False)
    await backup.tick(DAY + timedelta(days=2))
    assert send.await_count == 2

    await backup.tick(DAY + timedelta(days=8))
    assert send.await_count == 2
    await backup.tick(DAY + timedelta(days=9))
    assert send.await_count == 3


async def test_failed_send_is_retried(db):
    backup = Backup(AsyncMock(), db.path, OWNER)
    backup.bot.send_document.side_effect = [RuntimeError("network"), None]
    with pytest.raises(RuntimeError):
        await backup.tick(DAY)
    await backup.tick(DAY)
    assert backup.bot.send_document.await_count == 2


def test_backup_cannot_go_to_a_group(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("COC_API_TOKEN", "c")
    monkeypatch.setenv("BACKUP_CHAT_ID", "-100123")
    with pytest.raises(ConfigError, match="BACKUP_CHAT_ID"):
        load_settings(env_file=None)


@pytest.mark.parametrize("language", CATALOGS)
def test_info_says_the_bot_is_unofficial(language):
    assert "supercell.com/fan-content-policy" in CATALOGS[language]["help_group"]
