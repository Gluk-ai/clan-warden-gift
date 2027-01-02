"""War commands (/osnova, /rezerv, /missed, /stats, /warlog, /lvk, ...) and the menu buttons."""

from __future__ import annotations

import contextlib
import logging
from datetime import UTC, datetime

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from clanwarden import texts
from clanwarden.bot import views
from clanwarden.bot.helpers import (
    UserFacingError,
    api_error_key,
    group_clans,
    is_admin,
    is_group,
    private_chat_url,
    reply,
    resolve_clan,
    rich,
)
from clanwarden.bot.keyboards import (
    MenuCb,
    back_button,
    clan_buttons,
    help_menu,
    main_menu,
    settings_menu,
    timezone_menu,
)
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.coc.tags import normalize_tag
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.services.notifications import LOCAL_TZ
from clanwarden.services.wars import WarService

log = logging.getLogger(__name__)
router = Router(name="war")

# The group's two clans. Latin spellings exist because Telegram only makes Latin commands tappable.
CLAN_ALIASES = {"основа": "main", "osnova": "main", "резерв": "reserve", "rezerv": "reserve"}
CLAN_ACTIONS = ("war", "targets", "missed", "raid", "lvk", "lvktab", "stats", "warlog", "checklinks")
CWL_WORDS = ("cwl", "lvk", "лвк")
MAX_WARLOG = 20
DEFAULT_WARLOG = 5
MAX_STATS = 50


async def clan_from_arg(
    arg: str | None, *, chat: ChatSettings | None, user_id: int | None, db: Database, coc: CocClient
) -> str:
    main, reserve = await group_clans(chat, db)
    role = CLAN_ALIASES.get(arg.split()[0].lower()) if arg else None
    if role:
        tag = main if role == "main" else reserve
        if not tag:
            raise UserFacingError("err_no_reserve" if main else "err_no_clan")
        return tag
    try:
        return await resolve_clan(arg=arg, chat=chat, user_id=user_id, db=db, client=coc)
    except UserFacingError:
        # Private chat without a linked account: show the group's main clan instead of an error.
        if arg or not main:
            raise
        return main


async def render(
    action: str,
    t: Translator,
    *,
    arg: str | None,
    chat: ChatSettings | None,
    user_id: int | None,
    db: Database,
    wars: WarService,
    coc: CocClient,
    private_url: str | None = None,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """The answer and the buttons under it (None when switching clans makes no sense)."""
    words = (arg or "").split()
    options: list[str] = []  # everything that isn't the clan: "20", "cwl"
    try:
        if action in ("stats", "warlog"):
            # Numbers are checked first: "200" is also a syntactically valid tag.
            options = [w.lower() for w in words if w.isdecimal() or w.lower() in CWL_WORDS]
            words = [w for w in words if w.lower() not in options]
        if action == "stats" and words and words[0].lower() not in CLAN_ALIASES:
            tag = normalize_tag(words[0])
            if not tag:
                raise UserFacingError("err_bad_player_tag")
            return await views.view_player_stats(t, db, tag), None

        clan_tag = await clan_from_arg(" ".join(words) or None, chat=chat, user_id=user_id, db=db, coc=coc)
        # Marks are for the group that made the list and only in its own clans: playing for others is fine.
        ours = chat and clan_tag in await group_clans(chat, db)
        kicked = await db.kicked(chat.chat_id) if ours else {}
        if action == "war":
            text = await views.view_war(t, wars, clan_tag, kicked)
        elif action == "targets":
            text = await views.view_targets(t, wars, clan_tag)
        elif action == "missed":
            text = await views.view_missed(t, wars, clan_tag, kicked)
        elif action == "raid":
            others = [tag for tag in await group_clans(chat, db) if tag and tag != clan_tag]
            text = await views.view_raid(t, coc, clan_tag, others)
        elif action == "lvk":
            text = await views.view_cwl(t, wars, clan_tag, kicked)
        elif action == "lvktab":
            text = await views.view_cwl_table(t, wars, clan_tag)
        elif action == "stats":
            wars_count = next((max(1, min(int(o), MAX_STATS)) for o in options if o.isdecimal()), 1)
            period = "cwl" if any(o in CWL_WORDS for o in options) else str(wars_count)
            text = await views.view_stats(t, db, coc, clan_tag, period, kicked)
        elif action == "checklinks":
            text = await views.view_links(t, db, coc, clan_tag)
        elif action == "warlog":
            limit = next((max(1, min(int(o), MAX_WARLOG)) for o in options if o.isdecimal()), DEFAULT_WARLOG)
            text = await views.view_warlog(t, coc, clan_tag, limit)
        else:
            raise ValueError(f"Unknown action {action}")
    except UserFacingError as exc:
        return t(exc.key), None
    except CocApiError as exc:
        return t(api_error_key(exc)), None

    main, reserve = await group_clans(chat, db)
    role = {reserve: "reserve", main: "main"}.get(clan_tag)
    if role and reserve:
        text = f"{t(f'clan_{role}')}\n{text}"
    if role and action == "stats":
        return text, clan_buttons(t, action, role, reserve=bool(reserve), period=period)
    other_clan = bool(words) and not role  # /war #TAG: the other buttons would lead to our own clan
    if options or (other_clan and not reserve):
        return text, None
    if action == "checklinks":
        hint = t("checklinks_group") if private_url else t("checklinks_hint")
        text += f"<p>{hint}</p>"
    return text, clan_buttons(
        t, action, role, reserve=bool(reserve), private_url=private_url, same_clan=not other_clan
    )


async def _private_url(action: str, message: Message) -> str | None:
    """The list of linked accounts tells people in the group to write to the bot privately."""
    return await private_chat_url(message.bot) if action == "checklinks" and is_group(message) else None


async def clan_name(coc: CocClient, chat: ChatSettings) -> str | None:
    if not chat.clan_tag:
        return None
    with contextlib.suppress(CocApiError):
        return (await coc.get_clan(chat.clan_tag)).name
    return None


@router.message(Command(*CLAN_ACTIONS, *CLAN_ALIASES, ignore_case=True))
async def cmd_war(
    message: Message,
    command: CommandObject,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    wars: WarService,
    coc: CocClient,
) -> None:
    action, arg = command.command.lower(), command.args
    if action in CLAN_ALIASES:  # /osnova is /war osnova
        action, arg = "war", action
    await message.bot.send_chat_action(message.chat.id, "typing", message_thread_id=message.message_thread_id)
    text, markup = await render(
        action,
        t,
        arg=arg,
        chat=chat_settings,
        user_id=message.from_user.id if message.from_user else None,
        db=db,
        wars=wars,
        coc=coc,
        private_url=await _private_url(action, message),
    )
    await reply(message, text, chat_settings, reply_markup=markup)


@router.message(Command("menu"))
async def cmd_menu(message: Message, t: Translator, chat_settings: ChatSettings | None) -> None:
    await reply(message, t("menu_prompt"), chat_settings, reply_markup=main_menu(t, is_group(message)))


@router.message(Command("rules"))
async def cmd_rules(
    message: Message,
    t: Translator,
    chat_settings: ChatSettings | None,
    private_group: ChatSettings | None = None,
) -> None:
    chat = chat_settings or private_group
    text = texts.rules_page(t, chat.rules) if chat else t("group_only")
    await reply(message, text, chat_settings)


@router.callback_query(MenuCb.filter())
async def on_menu(
    query: CallbackQuery,
    callback_data: MenuCb,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    wars: WarService,
    coc: CocClient,
    private_group: ChatSettings | None = None,
) -> None:
    message = query.message
    if not isinstance(message, Message):
        await query.answer(t("menu_outdated"), show_alert=True)
        return
    action, _, rest = callback_data.action.partition("-")
    role, _, period = rest.partition("-")
    group = is_group(message)

    if action == "main":
        text, markup = t("menu_prompt"), main_menu(t, group)
    elif action == "help":
        text, markup = t("help_group" if group else "help_member"), help_menu(t, group)
    elif action == "rules" and (chat := chat_settings or private_group):
        text, markup = texts.rules_page(t, chat.rules), back_button(t)
    elif action == "timezone":
        zone, now = await db.user_timezone(query.from_user.id) or LOCAL_TZ.key, datetime.now(UTC)
        text, markup = texts.timezone_page(t, zone, now), timezone_menu(t, zone, now)
    elif action == "settings":
        if not group or not chat_settings:
            await query.answer()
            return
        if not await is_admin(message.bot, message.chat.id, query.from_user):
            await query.answer(t("settings_admins_only"), show_alert=True)
            return
        text = texts.settings_text(t, chat_settings, await clan_name(coc, chat_settings))
        markup = settings_menu(t, chat_settings)
    elif action in CLAN_ACTIONS:
        await query.answer(t("loading"))
        arg = " ".join(filter(None, [{"main": "основа", "reserve": "резерв"}.get(role), period])) or None
        text, markup = await render(
            action,
            t,
            arg=arg,
            chat=chat_settings,
            user_id=query.from_user.id,
            db=db,
            wars=wars,
            coc=coc,
            private_url=await _private_url(action, message),
        )
        markup = markup or back_button(t, refresh_action=callback_data.action)
    else:  # a button from an older version of the bot
        await query.answer(t("menu_outdated"), show_alert=True)
        return

    try:
        if rich_message := rich(text):
            await message.edit_text(rich_message=rich_message, parse_mode=None, reply_markup=markup)
        else:
            await message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except TelegramBadRequest as exc:
        # Refresh that changes nothing is fine; anything else must not look like a dead button.
        if "message is not modified" not in exc.message:
            log.error("Telegram rejected the %s menu page: %s", callback_data.action, exc.message)
            with contextlib.suppress(TelegramBadRequest):
                await message.edit_text(t("err_telegram"), reply_markup=markup)
    with contextlib.suppress(TelegramBadRequest):
        await query.answer()
