"""Read-only group check. Telegram exposes individual members, not a full roster."""

import unicodedata

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from clanwarden.bot.helpers import group_clans, is_admin, rich
from clanwarden.coc.client import CocApiError, CocClient
from clanwarden.db import ChatSettings, Database
from clanwarden.i18n import Translator
from clanwarden.texts import clean_name, fold, grid


def present(member) -> bool:
    return member.status in ("creator", "administrator", "member") or (
        member.status == "restricted" and member.is_member
    )


def key(name: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if c.isalnum())


def match(member, links, roster: dict[str, str]) -> tuple[str, str, str]:
    user = member.user
    label = getattr(member, "tag", None) or getattr(member, "custom_title", None)
    name = clean_name(user.full_name)
    linked = [link.player_tag for link in links if link.player_tag in roster]
    if linked:
        players = [clean_name(unicodedata.normalize("NFKC", roster[tag])) for tag in linked]
        return "audit_linked", name, "<br>".join(players)
    if links:
        return "audit_missing", name, "<br>".join(clean_name(link.player_tag) for link in links)
    lookup = label or user.full_name
    normalized = key(lookup)
    hits = [
        (tag, nick)
        for tag, nick in roster.items()
        if nick.casefold() == lookup.casefold() or (normalized and key(nick) == normalized)
    ]
    if len(hits) == 1:
        tag, nick = hits[0]
        return "audit_similar", name, f"{clean_name(nick)}<br>{clean_name(tag)}"
    return "audit_unknown", name, clean_name(label or "–")


def report_pages(t: Translator, rows: list[tuple[str, str, str]], total: int, errors: int):
    page = f"<p><b>{t('btn_audit')}</b><br>{t('audit_count', n=len(rows), total=total)}</p>"
    if errors:
        page += f"<p>{t('audit_errors', errors=errors)}</p>"
    if len(rows) + 1 < total:
        page += f"<p>{t('audit_partial')}</p>"
    for status in ("audit_missing", "audit_unknown", "audit_similar", "audit_linked"):
        people = sorted([[name, player] for kind, name, player in rows if kind == status])
        if not people:
            continue
        title = t(status, n=len(people))
        column = t("audit_label" if status == "audit_unknown" else "stats_col_player")
        for start in range(0, len(people), 25):
            table = grid(["Telegram", column], people[start : start + 25], left=0)
            block = fold(title, table) if status == "audit_linked" else f"<p><b>{title}</b></p>{table}"
            if len(page.encode()) + len(block.encode()) > 30000:
                yield page
                page = f"<p><b>{t('btn_audit')}</b></p>"
            page += block
    yield page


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
    try:
        for page in report_pages(t, rows, total, errors):
            await bot.send_rich_message(admin_id, rich(page))
    except TelegramAPIError:
        return t("audit_dm")
    return t("audit_sent")
