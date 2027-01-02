"""Background polling and notification delivery.

Every POLL_INTERVAL_SECONDS:
1. load all groups that have a clan and group them by clan tag — if one clan
   is connected to two groups, the API is called only once;
2. for each of the clan's wars decide (``plan_events``) what is due;
3. send it and record it in the ``sent_events`` journal.

The journal is written *after* a successful send. If Telegram is unreachable,
the event will be retried on the next poll instead of being lost.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup

from clanwarden import texts
from clanwarden.bot.helpers import private_chat_url, rich
from clanwarden.bot.keyboards import clan_buttons, private_button
from clanwarden.coc.client import AccessDenied, CocApiError, InvalidIp, Maintenance, NotFound
from clanwarden.coc.models import War, WarState
from clanwarden.db import ChatSettings, Database, Kicked, Link
from clanwarden.i18n import Translator
from clanwarden.services.notifications import (
    LOCAL_TZ,
    Event,
    dm_event_key,
    enabled_events,
    is_quiet,
    plan_events,
    reminder_due,
)
from clanwarden.services.wars import WarService

log = logging.getLogger(__name__)

LOST = "lost"  # journal event: the group was told that a war's result is unknown
LOST_AFTER = timedelta(hours=3)  # until then the opponent's side may still show the result
FORGET_AFTER = timedelta(days=2)


async def send_html(
    bot: Bot,
    chat_id: int,
    text: str,
    thread_id: int | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    silent: bool = False,
) -> int | None:
    """Send a message, handling the usual Telegram errors. Returns message_id or None."""
    for _ in range(3):
        try:
            if rich_message := rich(text):
                msg = await bot.send_rich_message(
                    chat_id,
                    rich_message,
                    message_thread_id=thread_id,
                    reply_markup=reply_markup,
                    disable_notification=silent,
                )
                return msg.message_id
            msg = await bot.send_message(
                chat_id,
                text,
                message_thread_id=thread_id,
                disable_web_page_preview=True,
                reply_markup=reply_markup,
                disable_notification=silent,
            )
            return msg.message_id
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 1)
        except TelegramBadRequest as exc:
            # The topic was deleted or closed — fall back to the main chat instead of going silent.
            if thread_id and "thread" in str(exc).lower():
                log.warning(
                    "Topic %s in chat %s is unavailable, posting to the main chat", thread_id, chat_id
                )
                thread_id = None
                continue
            log.error("Failed to send to %s: %s", chat_id, exc)
            return None
    return None


class Notifier:
    def __init__(self, bot: Bot, db: Database, wars: WarService, interval: int) -> None:
        self.bot = bot
        self.db = db
        self.wars = wars
        self.interval = interval
        self._last_prune: datetime | None = None
        # Wars already written to history in this process — saves a DB round-trip per poll.
        self._recorded: set[tuple[str, str]] = set()

    async def run(self) -> None:
        log.info("War polling started, interval %ss", self.interval)
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Error in the notification loop")
            await asyncio.sleep(self.interval)

    async def tick(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        by_clan: dict[str, list[ChatSettings]] = defaultdict(list)
        for chat in await self.db.configured_chats():
            by_clan[chat.clan_tag].append(chat)

        for clan_tag, chats in by_clan.items():
            try:
                wars = await self.wars.active_wars(clan_tag)
            except InvalidIp as exc:
                log.error(
                    "The CoC API key doesn't allow this server's IP. Create a new key at "
                    "developer.clashofclans.com for the current IP. API response: %s",
                    exc.message,
                )
                return
            except Maintenance:
                log.info("Clash of Clans is under maintenance, skipping this poll")
                return
            except CocApiError as exc:
                log.warning("Clan %s: %s", clan_tag, exc)
                continue

            wars = wars + await self._missed_ends(clan_tag, {war.key for war in wars}, chats, now)
            for war in wars:
                # Snapshot first: it must survive even if a notification below fails.
                try:
                    await self.db.save_war_snapshot(war)
                except Exception:
                    log.exception("Could not save the snapshot of war %s", war.key)
                if war.state is WarState.ENDED:
                    await self._record(war)
                links = await self.db.links_for_tags([m.tag for m in war.clan.members])
                for chat in chats:
                    await self._notify_chat(chat, war, now, links)
                await self._notify_players(war, now, links, chats)

        if not self._last_prune or now - self._last_prune > timedelta(days=1):
            await self.db.prune_sent_events()
            self._last_prune = now

    async def _missed_ends(
        self, clan_tag: str, current: set[str], chats: list[ChatSettings], now: datetime
    ) -> list[War]:
        """Wars that ended while we weren't looking: the server was down, or a new war came too fast.

        If nobody shows the result anymore, the war stays out of the stats: the last snapshot
        doesn't know about later attacks, and would blame people for misses they don't have.
        """
        found = []
        for war in await self.db.unfinished_wars(clan_tag):
            if war.key in current or not war.end or not timedelta(0) < now - war.end < FORGET_AFTER:
                continue
            if any([LOST in await self.db.sent_events(chat.chat_id, war.key) for chat in chats]):
                continue  # the group already knows that this war is out of the stats
            try:
                final = await self.wars.final_result(war)
            except (NotFound, AccessDenied):  # the opponent's war log may be private
                final = None
            except CocApiError as exc:
                log.warning("War %s: %s", war.key, exc)
                continue
            if final:
                found.append(final)
            elif now - war.end > LOST_AFTER:
                for chat in chats:
                    await self._say_lost(chat, war, now)
        return found

    async def _say_lost(self, chat: ChatSettings, war: War, now: datetime) -> None:
        sent = await self.db.sent_events(chat.chat_id, war.key)
        if not chat.notify_end or sent & {LOST, Event.WAR_END.value}:
            return
        text = texts.war_lost(Translator(chat.language), war)
        try:
            message_id = await send_html(self.bot, chat.chat_id, text, chat.thread_id, silent=is_quiet(now))
        except TelegramForbiddenError:
            return  # _notify_chat drops such a group
        if message_id:
            await self.db.mark_sent(chat.chat_id, war.key, LOST)

    async def _record(self, war: War) -> None:
        key = (war.key, war.clan.tag)
        if key in self._recorded:
            return
        if await self.db.record_war(war):
            log.info("War %s saved to history for %s", war.key, war.clan.tag)
        self._recorded.add(key)

    async def _notify_chat(self, chat: ChatSettings, war: War, now: datetime, links: dict[str, Link]) -> None:
        sent = await self.db.sent_events(chat.chat_id, war.key)
        events = plan_events(
            war, now, remind_hours=chat.remind_hours, enabled=enabled_events(chat), already_sent=sent
        )
        if not events:
            return
        t = Translator(chat.language)
        reserve = await self.db.reserve_clan_tag(chat.chat_id)
        role = "reserve" if chat.clan_tag == reserve else "main"
        label = t(f"clan_{role}") + "\n" if reserve else ""
        for event in events:
            kicked = await self.db.kicked(chat.chat_id) if event is Event.PREPARATION else {}
            text = label + self._render(t, event, war, now, chat, links, kicked)
            try:
                # Here people see why a personal reminder is worth having.
                markup, silent = None, is_quiet(now)
                if event is Event.REMINDER:
                    markup = private_button(t, await private_chat_url(self.bot))
                elif event is Event.TARGETS:
                    markup = clan_buttons(t, "targets", role, reserve=bool(reserve))
                    silent = silent or Event.REMINDER in events  # one sound is enough
                message_id = await send_html(
                    self.bot, chat.chat_id, text, chat.thread_id, reply_markup=markup, silent=silent
                )
            except TelegramForbiddenError:
                log.warning("The bot was removed from chat %s — dropping its settings", chat.chat_id)
                await self.db.delete_chat(chat.chat_id)
                return
            if message_id:
                await self.db.mark_sent(chat.chat_id, war.key, event.value)
                log.info("Chat %s: sent %s (%s)", chat.chat_id, event.value, war.key)

    async def _notify_players(
        self, war: War, now: datetime, links: dict[str, Link], chats: list[ChatSettings]
    ) -> None:
        """Personal reminders for players who still have attacks left."""
        if war.state is not WarState.IN_WAR or not war.end:
            return
        remind_hours = min(c.remind_hours for c in chats)
        pending = [(m, links[m.tag]) for m in war.members_with_attacks_left() if m.tag in links]
        recipients = await self.db.dm_recipients(list({link.telegram_id for _, link in pending}))
        for member, link in pending:
            if link.telegram_id not in recipients:
                continue
            timezone = await self.db.user_timezone(link.telegram_id)
            if not reminder_due(now, war.end, remind_hours, ZoneInfo(timezone) if timezone else LOCAL_TZ):
                continue
            key = dm_event_key(member.tag)
            if key in await self.db.sent_events(link.telegram_id, war.key):
                continue
            t = Translator(recipients[link.telegram_id])
            try:
                message_id = await send_html(
                    self.bot, link.telegram_id, texts.dm_reminder(t, war, now, member)
                )
            except TelegramForbiddenError:
                # The user blocked the bot — stop trying.
                await self.db.disable_dm_reminders(link.telegram_id)
                continue
            if message_id:
                await self.db.mark_sent(link.telegram_id, war.key, key)

    @staticmethod
    def _render(
        t: Translator,
        event: Event,
        war: War,
        now: datetime,
        chat: ChatSettings,
        links: dict[str, Link],
        kicked: dict[str, Kicked],
    ) -> str:
        if event is Event.PREPARATION:
            return texts.notify_preparation(t, war, now, kicked)
        if event is Event.BATTLE_START:
            return texts.notify_battle_start(t, war, now, chat.rules)
        if event is Event.REMINDER:
            return texts.notify_reminder(t, war, now, links, use_mentions=chat.mention_players)
        if event is Event.TARGETS:
            return texts.targets_page(t, war, now)
        return texts.notify_war_end(t, war, now)
