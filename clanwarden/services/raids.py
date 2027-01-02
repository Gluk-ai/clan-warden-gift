"""One reminder per raid weekend: who still has attacks in the Clan Capital."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError

from clanwarden import texts
from clanwarden.bot.keyboards import clan_buttons
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import reminder_due
from clanwarden.services.notifier import send_html

log = logging.getLogger(__name__)

INTERVAL_SECONDS = 600
# The weekend ends on Monday at 07:00 UTC, when most people sleep or go to work: remind on Sunday evening.
REMIND_HOURS = 14


class Raids:
    def __init__(self, bot: Bot, db: Database, coc: CocClient) -> None:
        self.bot = bot
        self.db = db
        self.coc = coc

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Error while checking the raid weekend")
            await asyncio.sleep(INTERVAL_SECONDS)

    async def tick(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        for chat in await self.db.configured_chats():  # one entry per clan
            if not chat.notify_raid:
                continue
            try:
                await self._check(chat, now)
            except CocApiError as exc:
                log.warning("Raid weekend of %s: %s", chat.clan_tag, exc)
            except TelegramForbiddenError:
                pass  # the war notifier drops such a group

    async def _check(self, chat: ChatSettings, now: datetime) -> None:
        raid = await self.coc.get_raid_weekend(chat.clan_tag)
        if not raid or not raid.ongoing or not raid.end or not reminder_due(now, raid.end, REMIND_HOURS):
            return
        key = f"raid:{chat.clan_tag}:{raid.end:%Y%m%d}"
        if await self.db.sent_events(chat.chat_id, key):
            return
        clan = await self.coc.get_clan(chat.clan_tag)
        links = await self.db.links_for_tags([m.tag for m in clan.members])
        t = Translator(chat.language)
        text = texts.raid_reminder(
            t, clan.name, raid.end - now, raid.with_clan(clan), links, use_mentions=chat.mention_players
        )
        if not text:
            return
        reserve = await self.db.reserve_clan_tag(chat.chat_id)
        role = "reserve" if chat.clan_tag == reserve else "main"
        markup = clan_buttons(t, "raid", role, reserve=bool(reserve))
        if await send_html(self.bot, chat.chat_id, text, chat.thread_id, reply_markup=markup):
            await self.db.mark_sent(chat.chat_id, key, "remind")
