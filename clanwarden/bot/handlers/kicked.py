"""The group's memory of kicked players: /kick and /kicked. Nobody is kicked in the game itself."""

from __future__ import annotations

import contextlib
import unicodedata

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from clanwarden import texts
from clanwarden.bot import views
from clanwarden.bot.handlers.admin import ensure_admin
from clanwarden.bot.helpers import api_error_key, group_clans, is_admin, reply, rich
from clanwarden.bot.keyboards import KickCb, LeftCb, kick_menu
from clanwarden.coc.client import CocApiError, CocClient, NotFound
from clanwarden.coc.tags import normalize_tag
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.texts import e

router = Router(name="kicked")

MAX_REASON = 100
MAX_CHOICES = 20
MAX_LIST = 50


def _plain(name: str) -> str:
    """Decorative letters (Ｙｏｎ) are compared as ordinary ones."""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def find_players(query: str, names: dict[str, str]) -> tuple[dict[str, str], str]:
    """(exact matches, reason): the longest beginning of the query that is somebody's name."""
    words = query.split()
    for size in range(len(words), 0, -1):
        wanted = _plain(" ".join(words[:size]))
        if found := {tag: name for tag, name in names.items() if _plain(name) == wanted}:
            return found, " ".join(words[size:])
    return {}, ""


async def _known_players(chat: ChatSettings | None, db: Database, coc: CocClient) -> dict[str, str]:
    """Everyone in the group's clans now and everyone who has played their recorded wars."""
    names: dict[str, str] = {}
    for clan_tag in filter(None, await group_clans(chat, db)):
        names |= await db.war_players(clan_tag)
        with contextlib.suppress(CocApiError):
            names |= {m.tag: m.name for m in (await coc.get_clan(clan_tag)).members}
    return names


@router.message(Command("kick"))
async def cmd_kick(
    message: Message,
    command: CommandObject,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    coc: CocClient,
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    query = (command.args or "").strip()
    chat_id = message.chat.id
    if not query:
        # Names are often impossible to type, so the usual suspects are offered as buttons.
        suspects: dict[str, str] = {}
        for clan_tag in filter(None, await group_clans(chat_settings, db)):
            suspects |= texts.unreliable(await views.recent_attendance(db, clan_tag))
        already = await db.kicked(chat_id)
        choices = [(tag, name) for tag, name in suspects.items() if tag not in already][:MAX_CHOICES]
        markup = kick_menu("add", choices) if choices else None
        await reply(message, t("kick_usage"), chat_settings, reply_markup=markup)
        return

    if query.startswith("#"):
        first, _, reason = query.partition(" ")
        tag = normalize_tag(first)
        if not tag:
            await reply(message, t("link_bad_tag"), chat_settings)
            return
        try:
            name = (await coc.get_player(tag)).name
        except NotFound:
            await reply(message, t("player_not_found", tag=e(tag)), chat_settings)
            return
        except CocApiError as exc:
            await reply(message, t(api_error_key(exc)), chat_settings)
            return
    else:
        names = await _known_players(chat_settings, db, coc)
        found, reason = find_players(query, names)
        if len(found) != 1:
            part = _plain(query)
            similar = found or {tag: name for tag, name in names.items() if part in _plain(name)}
            markup = kick_menu("add", list(similar.items())[:MAX_CHOICES]) if similar else None
            await reply(
                message, t("kick_choose" if similar else "kick_unknown"), chat_settings, reply_markup=markup
            )
            return
        tag, name = found.popitem()
    text = await _remember(t, db, chat_id, tag, name, reason)
    await reply(message, text, chat_settings, reply_markup=kick_menu("del", [(tag, name)]))


async def _remember(t: Translator, db: Database, chat_id: int, tag: str, name: str, reason: str = "") -> str:
    reason = reason.strip()[:MAX_REASON]
    await db.add_kicked(chat_id, tag, name, reason)
    text = t("kick_done", name=e(name))
    # A button can't carry the reason typed before it, so say how to add one.
    return text if reason else f"{text}\n\n{t('kick_no_reason', tag=e(tag))}"


async def _kicked_page(t: Translator, db: Database, chat_id: int, search: str = "") -> tuple[str, dict]:
    everyone = (await db.kicked(chat_id)).values()
    if not everyone:
        return t("kicked_empty"), {}
    part = _plain(search)
    kicked = [k for k in everyone if part in _plain(k.name) or part in k.tag.casefold()][:MAX_LIST]
    if not kicked:
        return t("kicked_not_found"), {}
    return texts.kicked_list(t, kicked, len(everyone)), {
        "reply_markup": kick_menu("del", [(k.tag, k.name) for k in kicked])
    }


@router.message(Command("kicked"))
async def cmd_kicked(
    message: Message, command: CommandObject, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    text, buttons = await _kicked_page(t, db, message.chat.id, command.args or "")
    await reply(message, text, chat_settings, **buttons)


@router.callback_query(KickCb.filter())
async def on_kick(
    query: CallbackQuery,
    callback_data: KickCb,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    coc: CocClient,
) -> None:
    message = query.message
    if not isinstance(message, Message):
        await query.answer(t("menu_outdated"), show_alert=True)
        return
    if not await is_admin(message.bot, message.chat.id, query.from_user):
        await query.answer(t("settings_admins_only"), show_alert=True)
        return
    tag, buttons = callback_data.tag, {}
    if callback_data.action == "add":
        name = (await _known_players(chat_settings, db, coc)).get(tag, tag)
        text = await _remember(t, db, message.chat.id, tag, name)
        buttons = {"reply_markup": kick_menu("del", [(tag, name)])}
    else:
        await db.remove_kicked(message.chat.id, tag)
        text, buttons = await _kicked_page(t, db, message.chat.id)
    await query.answer()
    with contextlib.suppress(TelegramBadRequest):  # two admins may press the same button
        if rich_message := rich(text):
            await message.edit_text(rich_message=rich_message, parse_mode=None, **buttons)
        else:
            await message.edit_text(text, **buttons)


@router.callback_query(LeftCb.filter())
async def on_left(query: CallbackQuery, callback_data: LeftCb, t: Translator, db: Database) -> None:
    """The answer to the question of services/leavers.py."""
    message = query.message
    if not isinstance(message, Message):
        await query.answer(t("menu_outdated"), show_alert=True)
        return
    if not await is_admin(message.bot, message.chat.id, query.from_user):
        await query.answer(t("settings_admins_only"), show_alert=True)
        return
    chat_id, tag = message.chat.id, callback_data.tag
    name = await db.player_name(tag) or tag
    if callback_data.add:
        reason = texts.left_reason(t, callback_data.missed, callback_data.weak)
        await db.add_kicked_once(chat_id, tag, name, reason)
    await query.answer()
    # The list decides what is shown, not the button: another admin may have answered differently.
    if entry := (await db.kicked(chat_id)).get(tag):
        text = t("left_added", name=texts.clean_name(name), reason=texts.clean_name(entry.reason))
    else:
        text = t("left_skipped", name=texts.clean_name(name))
    with contextlib.suppress(TelegramBadRequest):  # two admins may press at once
        await message.edit_text(text)
