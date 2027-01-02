"""Group setup for admins: /setclan, /settopic, /settings, /setrules."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from clanwarden import texts
from clanwarden.bot import views
from clanwarden.bot.audit import confirm_roll, present, send_audit
from clanwarden.bot.handlers.war import clan_name
from clanwarden.bot.helpers import api_error_key, group_clans, is_admin, is_group, reply
from clanwarden.bot.keyboards import (
    AUTODELETE_CYCLE,
    REMIND_HOURS_CYCLE,
    MergeHintCb,
    SettingsCb,
    back_button,
    language_menu,
    next_in_cycle,
    settings_menu,
)
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.coc.tags import normalize_tag
from clanwarden.db import CHAT_TOGGLES, ROLLCALL, ChatSettings, Database
from clanwarden.i18n import CATALOGS, Translator
from clanwarden.services.wars import WarService
from clanwarden.texts import e

router = Router(name="admin")

MAX_RULES_LENGTH = 1000


async def ensure_admin(message: Message, t: Translator, chat_settings: ChatSettings | None) -> bool:
    """Admin commands work only in groups and only for admins. Otherwise explain why."""
    if not is_group(message):
        await message.answer(t("group_only"))
        return False
    if not await is_admin(message.bot, message, message.from_user):
        await reply(message, t("admins_only"), chat_settings)
        return False
    return True


@router.message(Command("setclan"))
async def cmd_setclan(
    message: Message,
    command: CommandObject,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    coc: CocClient,
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    tag = normalize_tag(command.args.split()[0]) if command.args else None
    if not tag:
        await reply(message, t("setclan_usage"), chat_settings)
        return
    try:
        clan = await coc.get_clan(tag)
    except CocApiError as exc:
        await reply(message, t(api_error_key(exc)), chat_settings)
        return

    if not await db.connect_clan(message.chat.id, clan.tag):
        return  # another group was faster
    text = t("setclan_done", name=e(clan.name), tag=e(clan.tag), members=len(clan.members))
    if not clan.war_log_public:
        text += t("setclan_private_log")
    await reply(message, text, chat_settings, brief=clan.war_log_public)


@router.message(Command("settopic"))
async def cmd_settopic(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    if not message.message_thread_id or not message.is_topic_message:
        await reply(message, t("settopic_need_topic"), chat_settings)
        return
    await db.set_chat_thread(message.chat.id, message.message_thread_id)
    await reply(message, t("settopic_done"), chat_settings, brief=True)


@router.message(Command("unsettopic"))
async def cmd_unsettopic(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    await db.set_chat_thread(message.chat.id, None)
    await reply(message, t("unsettopic_done"), chat_settings, brief=True)


@router.message(Command("setrules"))
async def cmd_setrules(
    message: Message, command: CommandObject, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    rules = (command.args or "").strip()
    if not rules:  # most likely they want to know how it works, so nothing may be lost
        current = (await db.ensure_chat(message.chat.id)).rules
        text = f"{texts.rules_page(t, current)}\n\n{t('rules_usage')}"
        await reply(message, text, chat_settings)
        return
    if rules in ("-", "–", "—"):
        await db.set_chat_rules(message.chat.id, None)
        await reply(message, t("rules_cleared"), chat_settings, brief=True)
        return
    if len(rules) > MAX_RULES_LENGTH:
        await reply(message, t("rules_too_long", n=MAX_RULES_LENGTH), chat_settings)
        return
    await db.set_chat_rules(message.chat.id, rules)
    await reply(message, t("rules_saved", rules=e(rules)), chat_settings, brief=True)


@router.message(Command("settings"))
async def cmd_settings(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database, coc: CocClient
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    chat = await db.ensure_chat(message.chat.id)
    text = texts.settings_text(t, chat, await clan_name(coc, chat))
    await reply(message, text, chat_settings, reply_markup=settings_menu(t, chat))


async def health(t: Translator, chat: ChatSettings, db: Database, coc: CocClient, wars: WarService) -> str:
    clans = [tag for tag in await group_clans(chat, db) if tag]
    if not clans:
        return t("err_no_clan")
    return await views.view_health(t, db, coc, wars, clans, datetime.now(UTC))


@router.chat_member()
async def record_member(event: ChatMemberUpdated, db: Database) -> None:
    member = event.new_chat_member
    chat = await db.get_chat(event.chat.id)
    if chat and chat.clan_tag and not member.user.is_bot and await db.serves_chat(chat.chat_id):
        await db.observe_member(chat.chat_id, member.user.id, present(member))


@router.message(Command("rollcall"))
async def rollcall(message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    if not chat_settings.clan_tag:
        await reply(message, t("err_no_clan"), chat_settings)
        return
    try:
        me = await message.bot.get_chat_member(message.chat.id, message.bot.id)
    except TelegramAPIError:
        await reply(message, t("roll_rights"), chat_settings)
        return
    if me.status != "administrator" or not (message.chat.type == "group" or me.can_delete_messages):
        await reply(message, t("roll_rights"), chat_settings)
        return
    label = t("roll_button")
    keyboard = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=label)]], resize_keyboard=True, is_persistent=True
    )
    await message.answer(t("roll_prompt"), reply_markup=keyboard)
    await db.mark_sent(message.chat.id, ROLLCALL, roll_key(message, label))


def roll_key(message: Message, label: str) -> str:
    topic = message.message_thread_id if message.is_topic_message else 0
    return f"{topic}:{label}"


@router.message(F.text.in_({catalog["roll_button"] for catalog in CATALOGS.values()}))
async def roll_response(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if not chat_settings or not chat_settings.clan_tag or message.sender_chat or message.forward_origin:
        return
    if roll_key(message, message.text) not in await db.sent_events(message.chat.id, ROLLCALL):
        return
    await confirm_roll(db, message.chat.id, message.from_user, message.sender_tag)
    # Telegram needs the original reply target to hide only the sender’s keyboard.
    try:
        confirmation = await message.reply(
            t("roll_done"), reply_markup=ReplyKeyboardRemove(selective=True), disable_notification=True
        )
    finally:
        with contextlib.suppress(TelegramAPIError):
            await message.delete()
    with contextlib.suppress(TelegramAPIError):
        await message.bot.delete_message(message.chat.id, confirmation.message_id)


@router.callback_query(F.data == "roll")
async def check_in(
    query: CallbackQuery, t: Translator, chat_settings: ChatSettings | None, db: Database
) -> None:
    if chat_settings and chat_settings.clan_tag:
        await confirm_roll(db, chat_settings.chat_id, query.from_user, None)
    await query.answer(t("roll_done" if chat_settings and chat_settings.clan_tag else "err_no_clan"))


@router.message(F.chat.type == "private", Command("auditadd", "auditdrop"))
async def edit_hints(
    message: Message,
    command: CommandObject,
    db: Database,
    t: Translator,
    private_group: ChatSettings | None = None,
) -> None:
    if not private_group or not await is_admin(message.bot, private_group.chat_id, message.from_user):
        await message.answer(t("admins_only"))
        return
    chat_id = private_group.chat_id
    args = (command.args or "").strip()
    if command.command == "auditdrop":
        if args.isdecimal() and len(args) <= 12 and await db.resolve_hint(chat_id, int(args), None):
            await message.answer(t("hint_removed"))
        else:
            await message.answer(t("hint_usage"))
        return
    entries = []
    for line in args.splitlines():
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 2 or not all(0 < len(part) <= 64 for part in parts):
            await message.answer(t("hint_usage"))
            return
        entries.append((parts[0], parts[1]))
    if not entries:
        await message.answer(t("hint_usage"))
        return
    await message.answer(t("hint_added", n=await db.add_hints(chat_id, entries)))


@router.callback_query(MergeHintCb.filter())
async def merge_hint(
    query: CallbackQuery,
    callback_data: MergeHintCb,
    t: Translator,
    db: Database,
    private_group: ChatSettings | None = None,
) -> None:
    if not private_group or not await is_admin(query.bot, private_group.chat_id, query.from_user):
        await query.answer(t("settings_admins_only"), show_alert=True)
        return
    chat_id = private_group.chat_id
    uid = callback_data.uid
    if uid not in await db.audit_ids(chat_id):
        await query.answer(t("hint_stale"), show_alert=True)
        return
    try:
        member = await query.bot.get_chat_member(chat_id, uid)
    except TelegramAPIError:
        await query.answer(t("hint_stale"), show_alert=True)
        return
    if (
        member.user.is_bot
        or not present(member)
        or not await db.resolve_hint(chat_id, callback_data.entry, uid)
    ):
        await query.answer(t("hint_stale"), show_alert=True)
        return
    await query.answer(t("hint_merged"), show_alert=True)


@router.message(Command("audit"))
async def cmd_audit(
    message: Message, t: Translator, chat_settings: ChatSettings | None, db: Database, coc: CocClient
) -> None:
    if not await ensure_admin(message, t, chat_settings):
        return
    if message.sender_chat or not message.from_user:
        await reply(message, t("audit_dm"), chat_settings)
        return
    result = await send_audit(message.bot, message.from_user.id, chat_settings, db, coc, t)
    await reply(message, result, chat_settings, brief=result == t("audit_sent"))


@router.message(Command("health"))
async def cmd_health(
    message: Message,
    t: Translator,
    chat_settings: ChatSettings | None,
    db: Database,
    coc: CocClient,
    wars: WarService,
) -> None:
    if await ensure_admin(message, t, chat_settings):
        await reply(message, await health(t, chat_settings, db, coc, wars), chat_settings)


@router.callback_query(SettingsCb.filter())
async def on_settings(
    query: CallbackQuery,
    callback_data: SettingsCb,
    t: Translator,
    db: Database,
    coc: CocClient,
    wars: WarService,
) -> None:
    message = query.message
    if not isinstance(message, Message):
        await query.answer()
        return
    chat_id = message.chat.id
    if not await is_admin(message.bot, chat_id, query.from_user):
        await query.answer(t("settings_admins_only"), show_alert=True)
        return

    action = callback_data.action
    if action == "language":
        with contextlib.suppress(TelegramBadRequest):
            await message.edit_text(t("language_choose"), reply_markup=language_menu())
        await query.answer()
        return

    chat = await db.ensure_chat(chat_id)
    if action == "audit":
        await query.answer()
        result = await send_audit(message.bot, query.from_user.id, chat, db, coc, t)
        await reply(message, result, chat, brief=result == t("audit_sent"))
        return
    if action == "health":
        with contextlib.suppress(TelegramBadRequest):
            await message.edit_text(await health(t, chat, db, coc, wars), reply_markup=back_button(t))
        await query.answer()
        return
    if action in CHAT_TOGGLES:
        await db.toggle_chat_flag(chat_id, action)
    elif action == "remind_hours":
        await db.set_chat_number(
            chat_id, "remind_hours", next_in_cycle(REMIND_HOURS_CYCLE, chat.remind_hours)
        )
    elif action == "autodelete":
        await db.set_chat_number(
            chat_id, "autodelete_min", next_in_cycle(AUTODELETE_CYCLE, chat.autodelete_min)
        )

    chat = await db.ensure_chat(chat_id)
    with contextlib.suppress(TelegramBadRequest):
        await message.edit_text(
            texts.settings_text(t, chat, await clan_name(coc, chat)), reply_markup=settings_menu(t, chat)
        )
    await query.answer()
