"""Read-only group check. Telegram exposes individual members, not a full roster."""

import unicodedata

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.keyboard import InlineKeyboardBuilder

from clanwarden.bot.helpers import group_clans, is_admin, rich
from clanwarden.bot.keyboards import MergeHintCb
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


def match(member, links, roster: dict[str, str], hint: str | None = None) -> tuple[str, str, str]:
    user = member.user
    label = getattr(member, "tag", None) or getattr(member, "custom_title", None)
    name = clean_name(user.full_name)
    linked = [link.player_tag for link in links if link.player_tag in roster]
    if linked:
        players = [clean_name(unicodedata.normalize("NFKC", roster[tag])) for tag in linked]
        return "audit_linked", name, "<br>".join(players)
    if links:
        return "audit_missing", name, "<br>".join(clean_name(link.player_tag) for link in links)
    return nickname_row(name, hint or label or user.full_name, roster)


def nickname_row(name: str, lookup: str, roster: dict[str, str]) -> tuple[str, str, str]:
    normalized = key(lookup)
    hits = [
        (tag, nick)
        for tag, nick in roster.items()
        if nick.casefold() == lookup.casefold() or (normalized and key(nick) == normalized)
    ]
    if len(hits) == 1:
        tag, nick = hits[0]
        return "audit_similar", name, f"{clean_name(nick)}<br>{clean_name(tag)}"
    return "audit_unknown", name, clean_name(lookup) if clean_name(lookup) != name else "–"


async def confirm_roll(db: Database, chat_id: int, user, label: str | None) -> None:
    if not user or user.is_bot:
        return
    hints = await db.audit_hints(chat_id)
    if any(uid == user.id for _, _, _, uid in hints):
        return
    by_name = {i for i, name, _, _ in hints if name.casefold() == user.full_name.casefold()}
    by_label = {i for i, _, nick, _ in hints if label and nick.casefold() == label.casefold()}
    matches = by_name | by_label
    if len(matches) == 1 and (not label or by_label):
        # resolve_hint only updates an unassigned audit row, never a game link.
        await db.resolve_hint(chat_id, matches.pop(), user.id)


def report_pages(t: Translator, rows: list[tuple[str, str, str]], total: int, errors: int, manual=()):
    page = f"<p><b>{t('btn_audit')}</b><br>{t('audit_count', n=len(rows), total=total)}</p>"
    if errors:
        page += f"<p>{t('audit_errors', errors=errors)}</p>"
    if len(rows) + 1 < total:
        page += f"<p>{t('audit_partial')}</p>"
    for status in (
        "audit_unknown",
        "manual_unknown",
        "audit_missing",
        "manual_similar",
        "audit_similar",
        "audit_linked",
    ):
        if status.startswith("manual_"):
            people = [[name, player] for kind, name, player in manual if kind == status]
        else:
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
    for admin in admins:
        if not admin.user.is_bot and admin.user.id not in ids:
            await db.observe_member(chat.chat_id, admin.user.id)
            ids.add(admin.user.id)
    hints = await db.audit_hints(chat.chat_id)
    assigned = {uid: (entry, nick) for entry, _, nick, uid in hints if uid is not None}
    candidates = {}
    rows = []
    errors = 0
    for uid in sorted(ids):
        try:
            member = await bot.get_chat_member(chat.chat_id, uid)
        except TelegramAPIError:
            errors += 1
            continue
        if present(member) and not member.user.is_bot:
            links = await db.user_links(uid)
            if uid in assigned:
                entry, nick = assigned[uid]
                kind, name, player = match(member, links, roster, nick)
                rows.append((kind, f"{entry} · {name}", player))
            else:
                rows.append(match(member, links, roster))
                label = getattr(member, "tag", None) or getattr(member, "custom_title", None)
                candidates[uid] = (
                    member.user.full_name,
                    label or "",
                    [roster[link.player_tag] for link in links if link.player_tag in roster],
                )
    if not await is_admin(bot, chat.chat_id, next((a.user for a in admins if a.user.id == admin_id), None)):
        return t("admins_only")
    try:
        manual = []
        buttons = InlineKeyboardBuilder()
        for entry, name, nick, uid in hints:
            if uid is not None:
                continue
            kind, _, player = nickname_row("", nick, roster)
            manual.append((kind.replace("audit_", "manual_"), f"{entry} · {clean_name(name)}", player))
            matches = [
                user_id
                for user_id, (full, label, games) in candidates.items()
                if name.casefold() == full.casefold()
                or any(
                    nick.casefold() == value.casefold() or (key(nick) and key(nick) == key(value))
                    for value in [label, *games]
                )
            ]
            if len(matches) == 1:
                user_id = matches[0]
                full, label, _ = candidates[user_id]
                buttons.button(
                    text=f"{entry} · {nick[:16]} ↔ {full[:20]} {label[:14]}",
                    callback_data=MergeHintCb(entry=entry, uid=user_id),
                )
        for page in report_pages(t, rows, total, errors, manual):
            await bot.send_rich_message(admin_id, rich(page))
        if list(buttons.buttons):
            await bot.send_message(admin_id, t("hint_confirm"), reply_markup=buttons.adjust(1).as_markup())
    except TelegramAPIError:
        return t("audit_dm")
    return t("audit_sent")
