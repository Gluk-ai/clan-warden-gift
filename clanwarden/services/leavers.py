"""Notices that a player with bad attacks has left the group's clans and asks whether to remember them,
and that somebody from the blacklist is back.

The game API doesn't say whether a player was kicked or left, so admins decide. The question is
asked once; it can be asked again only after the player has been back in one of the clans.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup

from clanwarden import texts
from clanwarden.bot.keyboards import kick_menu, left_menu
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.db import AWAY, LEFT, ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import is_quiet
from clanwarden.services.notifier import send_html

log = logging.getLogger(__name__)

INTERVAL_SECONDS = 600
RECENT_WARS = 5  # the same wars as in the missed attacks table
GRACE = timedelta(hours=1)  # players visit friends' clans for a few minutes
BAD_LEVEL = 4  # 🟠 in the missed attacks table
BAD_WEAK = 2  # attacks with 0-1 stars


async def bad_players(db: Database, clans: list[str]) -> dict[str, tuple[str, int, int]]:
    """Tag → (name, attacks missed, 0-1 star attacks) of those who attack badly or not at all."""
    names: dict[str, str] = {}
    missed: Counter[str] = Counter()
    weak: Counter[str] = Counter()
    bad: set[str] = set()
    for clan_tag in clans:
        attendance = await db.attendance(clan_tag, RECENT_WARS)
        players = {tag: m[0] for war in attendance for tag, m in war.members.items()}
        names |= players
        for tag in players:
            wars = [war.members[tag][1:] for war in attendance if tag in war.members]
            missed[tag] += sum(n for _, n in wars)
            if texts.missed_level(wars) >= BAD_LEVEL:
                bad.add(tag)
        weak.update(a.tag for a in await db.war_attacks(clan_tag, RECENT_WARS) if a.stars < 2)
    bad |= {tag for tag, n in weak.items() if n >= BAD_WEAK}
    return {tag: (names[tag], missed[tag], weak[tag]) for tag in names if tag in bad}


class Leavers:
    def __init__(self, bot: Bot, db: Database, coc: CocClient) -> None:
        self.bot = bot
        self.db = db
        self.coc = coc
        # (chat, player) → first poll without them. Lost on restart: the question is just an hour later.
        self._gone: dict[tuple[int, str], datetime] = {}

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Error while looking for players who left")
            await asyncio.sleep(INTERVAL_SECONDS)

    async def tick(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        groups: dict[int, list[ChatSettings]] = defaultdict(list)
        for chat in await self.db.configured_chats():  # one entry per clan
            groups[chat.chat_id].append(chat)
        for chats in groups.values():
            await self._check(chats[0], [chat.clan_tag for chat in chats], now)

    async def _check(self, chat: ChatSettings, clans: list[str], now: datetime) -> None:
        present: set[str] = set()
        complete = True
        for clan_tag in clans:
            try:
                members = (await self.coc.get_clan(clan_tag)).members
            except CocApiError as exc:
                log.warning("Clan %s: %s", clan_tag, exc)
                members = ()
            complete = complete and bool(members)
            present |= {m.tag for m in members}

        for key in [k for k in self._gone if k[0] == chat.chat_id and k[1] in present]:
            del self._gone[key]
        asked = await self.db.sent_events(chat.chat_id, LEFT)
        for tag in asked & present:
            await self.db.unmark_sent(chat.chat_id, LEFT, tag)
        kicked = await self.db.kicked(chat.chat_id)
        away = await self.db.sent_events(chat.chat_id, AWAY)
        for tag in away & present:
            # Somebody listed before being kicked in the game hasn't come back: they were never away.
            if is_quiet(now):
                continue
            if tag in kicked:
                text = texts.kicked_is_back(Translator(chat.language), kicked[tag])
                if not await self._send(chat, text, kick_menu("del", [(tag, kicked[tag].name)])):
                    continue
            await self.db.unmark_sent(chat.chat_id, AWAY, tag)
        if not complete:
            return  # without every list a move between the clans looks like leaving
        for tag in kicked.keys() - present - away:
            if now - self._gone.setdefault((chat.chat_id, tag), now) >= GRACE:
                await self.db.mark_sent(chat.chat_id, AWAY, tag)
        for tag, (name, missed, weak) in (await bad_players(self.db, clans)).items():
            if tag in present:
                continue
            since = self._gone.setdefault((chat.chat_id, tag), now)
            if tag in asked or tag in kicked or now - since < GRACE or is_quiet(now):
                continue
            t = Translator(chat.language)
            text = texts.left_question(t, name, missed, weak)
            markup = left_menu(t, tag, missed, weak)
            if await self._send(chat, text, markup):
                await self.db.mark_sent(chat.chat_id, LEFT, tag)

    async def _send(self, chat: ChatSettings, text: str, markup: InlineKeyboardMarkup) -> bool:
        try:
            return bool(await send_html(self.bot, chat.chat_id, text, chat.thread_id, reply_markup=markup))
        except TelegramForbiddenError:
            log.warning("The bot was removed from chat %s — dropping its settings", chat.chat_id)
            await self.db.delete_chat(chat.chat_id)
            return False
