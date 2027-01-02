"""Application wiring: dependencies, routers, background task."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllChatAdministrators,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
)

from clanwarden.bot.handlers import accounts, admin, common, kicked, war
from clanwarden.bot.middlewares import ChatContextMiddleware, clean_command
from clanwarden.coc.client import CocClient
from clanwarden.config import Settings
from clanwarden.db import Database
from clanwarden.i18n import CATALOGS, Translator
from clanwarden.services.backup import Backup
from clanwarden.services.leavers import Leavers
from clanwarden.services.notifier import Notifier
from clanwarden.services.raids import Raids
from clanwarden.services.wars import WarService

log = logging.getLogger(__name__)

# One-time setup (/setclan, /settopic, ...) is left out: it is described in /info.
CLAN_COMMANDS = ("menu", "war", "targets", "missed", "raid", "stats", "lvk", "lvktab", "warlog", "checklinks")
PRIVATE_COMMANDS = ("menu", "link", "language", "timezone", "info")
GROUP_COMMANDS = (*CLAN_COMMANDS, "rules", "link", "info")
ADMIN_COMMANDS = (*GROUP_COMMANDS, "kick", "kicked", "settings")


def build_dispatcher(db: Database | None, coc: CocClient | None, wars: WarService | None) -> Dispatcher:
    # Dependencies live in the dispatcher; aiogram passes them to handlers by
    # argument name (db, coc, wars). No module-level globals.
    dp = Dispatcher(db=db, coc=coc, wars=wars)
    middleware = ChatContextMiddleware()
    dp.message.outer_middleware(middleware)
    dp.message.middleware(clean_command)
    dp.callback_query.outer_middleware(middleware)
    dp.include_routers(
        common.router, war.router, accounts.router, admin.router, kicked.router, common.fallback_router
    )
    return dp


async def register_commands(bot: Bot) -> None:
    """Publish Telegram's "/" menu in Ukrainian; group admins also see their own commands."""
    t = Translator()
    for names, scope in (
        (PRIVATE_COMMANDS, BotCommandScopeAllPrivateChats()),
        (GROUP_COMMANDS, BotCommandScopeAllGroupChats()),
        (ADMIN_COMMANDS, BotCommandScopeAllChatAdministrators()),
    ):
        commands = [BotCommand(command=name, description=t(f"cmd_{name}")) for name in names]
        await bot.set_my_commands(commands, scope=scope)
        # Telegram keeps per-language lists published by older versions, and they would win.
        for language in CATALOGS:
            await bot.delete_my_commands(scope=scope, language_code=language)


async def bootstrap_chat(db: Database, settings: Settings) -> None:
    """Single-clan quick setup: connect a group to a clan from environment variables."""
    connected = {chat.chat_id for chat in await db.configured_chats()}
    if len(connected) > 1:
        log.warning("Several groups are connected, but the bot is meant for one: %s", connected)
    if settings.bootstrap_chat_id and settings.bootstrap_clan_tag:
        if not await db.serves_chat(settings.bootstrap_chat_id):
            # Also the case after the group became a supergroup: the old id must not come back.
            log.warning("GROUP_CHAT_ID is ignored, already connected: %s", connected)
            return
        chat = await db.get_chat(settings.bootstrap_chat_id)
        if not chat or not chat.clan_tag:
            await db.set_chat_clan(settings.bootstrap_chat_id, settings.bootstrap_clan_tag)
            if settings.bootstrap_thread_id:
                await db.set_chat_thread(settings.bootstrap_chat_id, settings.bootstrap_thread_id)
            log.info(
                "Group %s connected to clan %s from environment variables",
                settings.bootstrap_chat_id,
                settings.bootstrap_clan_tag,
            )
        if settings.bootstrap_extra_clan_tag:
            await db.add_chat_clan(settings.bootstrap_chat_id, settings.bootstrap_extra_clan_tag)
            log.info(
                "Group %s also follows clan %s", settings.bootstrap_chat_id, settings.bootstrap_extra_clan_tag
            )


async def run(settings: Settings) -> None:
    db = Database(settings.database_path)
    await db.connect()
    await bootstrap_chat(db, settings)

    coc = CocClient(settings.coc_token, settings.coc_base_url)
    wars = WarService(coc)
    bot = Bot(settings.telegram_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build_dispatcher(db, coc, wars)

    me = await bot.get_me()
    log.info("Running as @%s", me.username)
    await register_commands(bot)

    notifier = Notifier(bot, db, wars, settings.poll_interval)
    backup = Backup(bot, settings.database_path, settings.backup_chat_id)
    tasks = [
        asyncio.create_task(notifier.run(), name="notifier"),
        asyncio.create_task(backup.run(), name="backup"),
        asyncio.create_task(Leavers(bot, db, coc).run(), name="leavers"),
        asyncio.create_task(Raids(bot, db, coc).run(), name="raids"),
    ]
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await coc.close()
        await bot.session.close()
        await db.close()
