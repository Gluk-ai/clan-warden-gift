from __future__ import annotations

import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, TelegramObject, User

from clanwarden.bot.audit import present
from clanwarden.bot.handlers.accounts import _is_tag_message
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator

# Setup commands work in any topic — otherwise the bot could never be moved to another topic.
SETUP_COMMANDS = ("/settopic", "/unsettopic", "/setclan", "/settings", "/language", "/health", "/audit")


async def _private_group(bot, db: Database, coc: CocClient, user_id: int) -> ChatSettings | None:
    chats = await db.configured_chats()
    if len({chat.chat_id for chat in chats}) != 1:
        return None
    try:
        member = await bot.get_chat_member(chats[0].chat_id, user_id)
        if present(member):
            return chats[0]
    except TelegramAPIError:
        pass

    tags = {link.player_tag for link in await db.user_links(user_id)}
    if tags:
        for chat in chats:
            try:
                clan = await coc.get_clan(chat.clan_tag)
            except CocApiError:
                continue
            if any(player.tag in tags for player in clan.members):
                return chat
    return None


async def clean_command(handler, event: Message, data):
    # Inner middleware runs only after the command and bot mention have matched.
    result = await handler(event, data)
    chat = data.get("chat_settings")
    command = data.get("command")
    if chat and chat.delete_commands and command and event.text:
        with contextlib.suppress(TelegramAPIError):
            await event.delete()
    return result


class ChatContextMiddleware(BaseMiddleware):
    """Injects ``chat_settings`` and a translator ``t`` into handlers, and filters topics.

    Language resolution:
    - group: the language chosen with /language, otherwise English;
    - private chat: the user's chosen language, otherwise their Telegram language.

    If an admin bound the bot to a topic (/settopic), messages from other topics
    are ignored so the bot doesn't get in the way of normal conversation.

    Once a group has connected its clan, every other group is ignored: otherwise anyone could
    add the bot to their own group and get our players' mentions and change their reminders.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        db: Database = data["db"]
        message = event.message if isinstance(event, CallbackQuery) else event
        user: User | None = getattr(event, "from_user", None)
        chat_settings: ChatSettings | None = None

        if isinstance(message, Message) and message.chat.type in ("group", "supergroup"):
            # Telegram announces a new supergroup in both chats; either message is enough.
            if isinstance(event, Message) and message.migrate_to_chat_id:
                await db.move_chat(message.chat.id, message.migrate_to_chat_id)
                return None
            if isinstance(event, Message) and message.migrate_from_chat_id:
                await db.move_chat(message.migrate_from_chat_id, message.chat.id)
                return None
            if not await db.serves_chat(message.chat.id):
                return None
            chat_settings = await db.ensure_chat(message.chat.id)
            if chat_settings.clan_tag and user and not user.is_bot:
                await db.observe_member(message.chat.id, user.id)
            if (
                isinstance(event, Message)
                and chat_settings.thread_id
                and event.message_thread_id != chat_settings.thread_id
                and not _is_setup_command(event)
            ):
                return None
            language = chat_settings.language
        else:
            language = await db.user_language(user.id) if user else None

        data["chat_settings"] = chat_settings
        data["t"] = Translator(language)
        if isinstance(message, Message) and message.chat.type == "private":
            if not user:
                return None
            group = await _private_group(event.bot, db, data["coc"], user.id)
            data["private_group"] = group
            if group is None:
                t = data["t"]
                if isinstance(event, CallbackQuery):
                    if not (event.data or "").startswith(("l:", "tz:", "u:")):
                        await event.answer(t("guest_denied"), show_alert=True)
                        return None
                else:
                    text = message.text or ""
                    command = (text.split() or [""])[0].split("@")[0]
                    if command == "/start":
                        await db.mark_user_started(user.id)
                    if command not in ("/link", "/unlink", "/language", "/timezone") and not _is_tag_message(
                        text
                    ):
                        await message.answer(t("guest_help"))
                        return None
        return await handler(event, data)


def _is_setup_command(message: Message) -> bool:
    words = (message.text or "").split()
    return bool(words) and words[0].split("@")[0].lower() in SETUP_COMMANDS
