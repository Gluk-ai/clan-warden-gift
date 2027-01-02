"""Read-only group check. Telegram exposes individual members, not a full roster."""

import unicodedata

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from clanwarden.bot.helpers import group_clans, is_admin
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator


def present(member) -> bool:
    return member.status in ("creator", "administrator", "member") or (
        member.status == "restricted" and member.is_member
    )


def key(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if c.isalnum())


def match(member, links, roster: dict[str, str]) -> str:
    user = member.user
    label = getattr(member, "tag", None) or getattr(member, "custom_title", None)
    name = " ".join(user.full_name.split())
    if label:
        name += " / " + " ".join(label.split())
    linked = [link.player_tag for link in links if link.player_tag in roster]
    if linked:
        return f"🔗 {name} → " + ", ".join(f"{roster[tag]} {tag}" for tag in linked)
    if links:
        return f"⚠️ {name} → " + ", ".join(link.player_tag for link in links)
    lookup = label or user.full_name
    normalized = key(lookup)
    hits = [
        (tag, nick)
        for tag, nick in roster.items()
        if nick.casefold() == lookup.casefold() or (normalized and key(nick) == normalized)
    ]
    if len(hits) == 1:
        tag, nick = hits[0]
        return f"🟡 {name} → {nick} {tag}"
    return f"❓ {name}"


async def send_audit(
    bot: Bot, admin_id: int, chat: ChatSettings, db: Database, coc: CocClient, t: Translator
) -> str:
    if not chat.clan_tag:
        return t("err_no_clan")
    roster = {}
    try:
        for tag in await group_clans(chat, db):
            if tag:
                clan = await coc.get_clan(tag)
                if not clan.members or clan.tag != tag or any(not p.tag for p in clan.members):
                    return t("err_api")
                roster.update({p.tag: " ".join(p.name.split()) for p in clan.members})
    except CocApiError:
        return t("err_api")

    try:
        me = await bot.get_chat_member(chat.chat_id, bot.id)
        if me.status != "administrator":
            return t("audit_admin")
        total = await bot.get_chat_member_count(chat.chat_id)
        admins = await bot.get_chat_administrators(chat.chat_id)
    except TelegramAPIError:
        return t("audit_admin")
    ids = await db.audit_ids(chat.chat_id)
    ids.update(a.user.id for a in admins if not a.user.is_bot)
    rows = []
    errors = 0
    for uid in sorted(ids):
        try:
            member = await bot.get_chat_member(chat.chat_id, uid)
        except TelegramAPIError:
            errors += 1
            continue
        if present(member) and not member.user.is_bot:
            rows.append(match(member, await db.user_links(uid), roster))
    if not await is_admin(bot, chat.chat_id, next((a.user for a in admins if a.user.id == admin_id), None)):
        return t("admins_only")
    page = (
        t("btn_audit")
        + "\n"
        + t("audit_count", n=len(rows), total=total, errors=errors)
        + "\n"
        + t("audit_key")
    )
    try:
        for row in sorted(rows, key=lambda r: "⚠❓🟡🔗".index(r[0])):
            if len(page) + len(row) > 3500:
                await bot.send_message(admin_id, page, parse_mode=None, disable_web_page_preview=True)
                page = t("btn_audit")
            page += "\n" + row
        await bot.send_message(admin_id, page, parse_mode=None, disable_web_page_preview=True)
    except TelegramAPIError:
        return t("audit_dm")
    return t("audit_sent")
