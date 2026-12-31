"""Daily database copies: kept next to the database and, optionally, sent to the owner's private chat."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from aiogram import Bot
from aiogram.types import FSInputFile

from clanwarden.i18n import Translator

log = logging.getLogger(__name__)

KEEP = 7
CHECK_INTERVAL = 3600
RESEND_AFTER = timedelta(days=7)


def make_copy(database: Path, target: Path) -> None:
    """Consistent snapshot of a live WAL database; a half-written file never gets the final name."""
    partial = target.with_suffix(".tmp")
    partial.unlink(missing_ok=True)
    with contextlib.closing(sqlite3.connect(database, timeout=30)) as conn:
        conn.execute("VACUUM INTO ?", (str(partial),))
    partial.replace(target)


def links_fingerprint(copy: Path) -> str:
    with contextlib.closing(sqlite3.connect(copy)) as conn:
        rows = conn.execute("SELECT player_tag, telegram_id FROM links ORDER BY player_tag").fetchall()
    return hashlib.sha256(repr(rows).encode()).hexdigest()


class Backup:
    def __init__(self, bot: Bot, database: Path, chat_id: int | None = None) -> None:
        self.bot = bot
        self.database = database
        self.folder = database.parent / "backups"
        self.chat_id = chat_id
        self.sent_marker = self.folder / "last_sent.json"

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Database backup failed, next try in an hour")
            await asyncio.sleep(CHECK_INTERVAL)

    async def tick(self, today: date | None = None) -> None:
        today = today or datetime.now(UTC).date()
        self.folder.mkdir(exist_ok=True)
        copy = self.folder / f"clanwarden-{today}.db"
        if not copy.exists():
            await asyncio.to_thread(make_copy, self.database, copy)
            for old in sorted(self.folder.glob("clanwarden-*.db"))[:-KEEP]:
                old.unlink()
            log.info("Database backup saved: %s", copy.name)
        if self.chat_id:
            await self._send_if_needed(copy, today)

    async def _send_if_needed(self, copy: Path, today: date) -> None:
        """Send when links changed or a week passed. The marker is written last, so failures retry."""
        links = links_fingerprint(copy)
        try:
            last = json.loads(self.sent_marker.read_text())
            if last["links"] == links and today - date.fromisoformat(last["date"]) < RESEND_AFTER:
                return
        except (FileNotFoundError, ValueError, KeyError):
            pass  # never sent, or the marker is damaged: send again
        await self.bot.send_document(
            self.chat_id,
            FSInputFile(copy),
            caption=Translator()("backup_caption", date=today.strftime("%d.%m.%Y")),
            disable_notification=True,
        )
        self.sent_marker.write_text(json.dumps({"date": today.isoformat(), "links": links}))
        log.info("Database backup sent to the owner")
