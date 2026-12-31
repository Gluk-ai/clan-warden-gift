"""Linking game accounts to Telegram: /link, /unlink, /notify, /timezone.

A link lets the bot mention a player in reminders and message them privately.
So that nobody can "claim" someone else's tag, there are two levels:
- without a token — you can link a tag nobody has linked yet;
- with the API token from the game settings — the link is verified, and such
  a link can take a tag over from another user (it proves the account is yours).
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from clanwarden.bot.helpers import api_error_key, is_group, reply
from clanwarden.bot.keyboards import UnlinkCb, unlink_menu
from clanwarden.coc.client import CocApiError, CocClient, NotFound
from clanwarden.coc.tags import normalize_tag
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import LOCAL_TZ, find_timezone
from clanwarden.texts import e

router = Router(name="accounts")

MAX_LINKS_PER_USER = 10


def _is_tag_message(text: str) -> bool:
    """`#TAG`, `TAG` or `#TAG TOKEN` — but not an ordinary sentence."""
    words = text.split()
    return (
        bool(words)
        and normalize_tag(words[0]) is not None
        and (len(words) == 1 or (len(words) == 2 and words[0].startswith("#")))
    )


@router.message(Command("link"))
@router.message(F.chat.type == ChatType.PRIVATE, F.text.func(_is_tag_message))
async def cmd_link(
    message: Message,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    coc: CocClient,
    command: CommandObject | None = None,
) -> None:
    user = message.from_user
    if not user:
        return
    # In private chat the tag alone is enough, without the command.
    parts = ((command.args if command else message.text) or "").split()
    if not parts:
        await reply(message, t("link_usage"), chat_settings)
        return

    tag = normalize_tag(parts[0])
    if not tag:
        await reply(message, t("link_bad_tag"), chat_settings)
        return
    token = parts[1] if len(parts) > 1 else None

    if token and is_group(message):
        # The token is single-use, but it still shouldn't sit in a group chat.
        with contextlib.suppress(TelegramAPIError):
            await message.delete()

    try:
        player = await coc.get_player(tag)
    except NotFound:
        await reply(message, t("player_not_found", tag=e(tag)), chat_settings)
        return
    except CocApiError as exc:
        await reply(message, t(api_error_key(exc)), chat_settings)
        return

    verified = False
    if token:
        try:
            verified = await coc.verify_player_token(tag, token)
        except CocApiError as exc:
            await reply(message, t(api_error_key(exc)), chat_settings)
            return
        if not verified:
            await reply(message, t("token_invalid"), chat_settings)
            return

    existing = await db.get_link(tag)
    if existing and existing.telegram_id != user.id and not verified:
        await reply(message, t("link_taken", name=e(player.name)), chat_settings)
        return
    if existing and existing.telegram_id == user.id and existing.verified:
        verified = True  # re-linking shouldn't lose the verification

    is_new_for_user = not existing or existing.telegram_id != user.id
    if is_new_for_user and len(await db.user_links(user.id)) >= MAX_LINKS_PER_USER:
        await reply(message, t("link_limit", n=MAX_LINKS_PER_USER), chat_settings)
        return

    await db.save_link(tag, user.id, player.name, verified)
    text = t(
        "link_done",
        name=e(player.name),
        th=player.townhall,
        clan=t("link_from_clan", clan=e(player.clan.name)) if player.clan else "",
        status=t("link_status_verified" if verified else "link_status_linked"),
    )
    # Someone who already gets private messages doesn't need to be sent to /start again.
    text += t("link_ready" if await db.dm_recipients([user.id]) else "link_dm_hint")
    await reply(message, text, chat_settings)


@router.message(Command("unlink"))
async def cmd_unlink(
    message: Message, command: CommandObject, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    user = message.from_user
    if not user:
        return
    if command.args:
        tag = normalize_tag(command.args.split()[0])
        removed = bool(tag) and await db.delete_link(tag, user.id)
        text = t("unlink_done", tag=e(tag)) if removed else t("unlink_not_yours")
        await reply(message, text, chat_settings)
        return

    links = await db.user_links(user.id)
    if not links:
        await reply(message, t("no_links"), chat_settings)
        return
    options = [(link.player_tag, link.player_name or link.player_tag) for link in links]
    await reply(message, t("unlink_choose"), chat_settings, reply_markup=unlink_menu(t, options))


@router.callback_query(UnlinkCb.filter())
async def on_unlink(query: CallbackQuery, callback_data: UnlinkCb, t: Translator, db: Database) -> None:
    # Only your own link can be removed: anyone in the group could press the button.
    if not await db.delete_link(callback_data.tag, query.from_user.id):
        await query.answer(t("not_your_account"), show_alert=True)
        return
    await query.answer(t("unlinked_toast"))
    if isinstance(query.message, Message):
        with contextlib.suppress(TelegramAPIError):
            await query.message.edit_text(t("unlink_done", tag=e(callback_data.tag)))


@router.message(Command("notify"))
async def cmd_notify(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    user = message.from_user
    if not user:
        return
    if not await db.user_started(user.id):
        # Reminders can't reach this player yet, so /notify means "turn on", never "off".
        if is_group(message):
            await reply(message, t("notify_need_start"), chat_settings)
            return
        await db.mark_user_started(user.id)
        text = t("notify_on")
    else:
        text = t("notify_on" if await db.toggle_dm_reminders(user.id) else "notify_off")
    if not await db.user_links(user.id):
        text += t("notify_need_link")
    await reply(message, text, chat_settings)


@router.message(Command("timezone"))
async def cmd_timezone(
    message: Message, command: CommandObject, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    """Personal reminders follow the player's own night; the group's stay on Kyiv time."""
    user = message.from_user
    if not user:
        return
    if command.args:
        zone = find_timezone(command.args)
        if not zone:
            await reply(message, t("timezone_unknown"), chat_settings)
            return
        await db.set_user_timezone(user.id, zone)
        key = "timezone_set"
    else:
        zone = await db.user_timezone(user.id) or LOCAL_TZ.key
        key = "timezone_current"
    now = datetime.now(UTC).astimezone(ZoneInfo(zone))
    await reply(message, t(key, zone=e(zone), time=now.strftime("%H:%M")), chat_settings)
