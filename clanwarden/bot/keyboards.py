from __future__ import annotations

from datetime import datetime

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from clanwarden.db import ChatSettings
from clanwarden.i18n import LANGUAGE_NAMES, Translator
from clanwarden.services.notifications import ZONES, kyiv_difference


class MenuCb(CallbackData, prefix="m"):
    # "missed"; "missed-reserve" / "missed-main" for one of the group's two clans;
    # "stats-main-10" with a period: a number of wars or "cwl"
    action: str


class MergeHintCb(CallbackData, prefix="ah"):
    entry: int
    uid: int


class SettingsCb(CallbackData, prefix="s"):
    action: str


class UnlinkCb(CallbackData, prefix="u"):
    tag: str


class KickCb(CallbackData, prefix="k"):
    action: str  # "add" or "del"
    tag: str


class LeftCb(CallbackData, prefix="kl"):
    """The answer about a player who left; the numbers become the reason."""

    add: bool
    tag: str
    missed: int
    weak: int


class TimezoneCb(CallbackData, prefix="tz"):
    zone: str


class LanguageCb(CallbackData, prefix="l"):
    code: str


REMIND_HOURS_CYCLE = (1, 2, 3, 4, 6, 8, 12)
AUTODELETE_CYCLE = (0, 5, 15, 60)


MENU_LABELS = {
    "war": "btn_war",
    "targets": "btn_targets",
    "missed": "btn_missed",
    "raid": "btn_raid",
    "stats": "btn_stats",
    "lvk": "btn_cwl",
    "lvktab": "btn_cwl_table",
    "warlog": "btn_warlog",
    "checklinks": "btn_links",
    "rules": "btn_rules",
    "timezone": "btn_timezone",
    "help": "btn_help",
}
# Pages without their own button in the menu, and the way back from them.
RELATED = {
    "missed": "raid",
    "raid": "missed",
    "lvk": "lvktab",
    "lvktab": "lvk",
    "stats": "warlog",
    "warlog": "stats",
}


def next_in_cycle(cycle: tuple[int, ...], current: int) -> int:
    for value in cycle:
        if value > current:
            return value
    return cycle[0]


def main_menu(t: Translator, is_group: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    # One button per topic: clan_buttons() under the answer lead to the reserve clan and RELATED.
    topics = ["war", "targets", "missed", "stats", "lvk", "checklinks", "rules"]
    if not is_group:
        topics.append("timezone")
    for action in (*topics, "help"):
        kb.button(text=t(MENU_LABELS[action]), callback_data=MenuCb(action=action))
    kb.adjust(2)
    return kb.as_markup()


def help_menu(t: Translator, is_group: bool) -> InlineKeyboardMarkup:
    """The settings are for admins, so they live next to the admin commands and not in the menu."""
    kb = InlineKeyboardBuilder()
    if is_group:
        kb.button(text=t("btn_settings"), callback_data=MenuCb(action="settings"))
    kb.button(text=t("btn_menu"), callback_data=MenuCb(action="main"))
    return kb.as_markup()


def back_button(t: Translator, refresh_action: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if refresh_action:
        kb.button(text=t("btn_refresh"), callback_data=MenuCb(action=refresh_action))
    kb.button(text=t("btn_menu"), callback_data=MenuCb(action="main"))
    kb.adjust(2)
    return kb.as_markup()


def clan_buttons(
    t: Translator,
    action: str,
    role: str | None,
    *,
    reserve: bool = True,
    period: str | None = None,
    private_url: str | None = None,
    same_clan: bool = True,
) -> InlineKeyboardMarkup:
    """Under any clan answer: switch between the two clans. Pressing the current one refreshes it.

    Stats also have a row with the period, which stays the same when the clan is switched.
    """
    kb = InlineKeyboardBuilder()
    if period:
        for value in ("1", "10"):
            mark = "• " if value == period else ""
            kb.button(
                text=mark + t(f"btn_stats_{value}"), callback_data=MenuCb(action=f"{action}-{role}-{value}")
            )
    suffix = f"-{period}" if period else ""
    for name in ("main", "reserve") if reserve else ():
        mark = "• " if name == role else ""
        kb.button(text=mark + t(f"btn_{name}"), callback_data=MenuCb(action=f"{action}-{name}{suffix}"))
    place = f"-{role}" if role else ""
    if same_clan and (not reserve or action == "targets"):  # clan buttons refresh too, but who knows
        kb.button(text=t("btn_refresh"), callback_data=MenuCb(action=f"{action}{place}{suffix}"))
    if same_clan and (other := RELATED.get(action)):
        kb.button(text=t(MENU_LABELS[other]), callback_data=MenuCb(action=other + place))
    if private_url:
        kb.button(text=t("btn_message_bot"), url=private_url)
    kb.button(text=t("btn_menu"), callback_data=MenuCb(action="main"))
    kb.adjust(2)
    return kb.as_markup()


def settings_menu(t: Translator, chat: ChatSettings) -> InlineKeyboardMarkup:
    def row(label: str, action: str, on: bool | None = None) -> InlineKeyboardButton:
        text = f"{'✅' if on else '❌'} {label}" if on is not None else label
        return InlineKeyboardButton(text=text, callback_data=SettingsCb(action=action).pack())

    autodelete = t("autodelete_after", n=chat.autodelete_min) if chat.autodelete_min else t("autodelete_off")
    rows = [
        [row(t("opt_prep"), "notify_prep", chat.notify_prep)],
        [row(t("opt_start"), "notify_start", chat.notify_start)],
        [
            row(t("btn_opt_remind"), "notify_remind", chat.notify_remind),
            row(t("btn_remind_hours", h=chat.remind_hours), "remind_hours"),
        ],
        [row(t("opt_end"), "notify_end", chat.notify_end)],
        [row(t("opt_raid"), "notify_raid", chat.notify_raid)],
        [row(t("btn_mentions"), "mention_players", chat.mention_players)],
        [row(t("opt_delete_commands"), "delete_commands", chat.delete_commands)],
        [row(t("btn_autodelete", value=autodelete), "autodelete")],
        [row(t("btn_audit"), "audit")],
        [row(t("btn_language"), "language"), row(t("btn_health"), "health")],
        [InlineKeyboardButton(text=t("btn_menu"), callback_data=MenuCb(action="main").pack())],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def private_button(t: Translator, url: str, label: str = "btn_private") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(label), url=url)]])


def language_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code, name in LANGUAGE_NAMES.items():
        kb.button(text=name, callback_data=LanguageCb(code=code))
    kb.adjust(2)
    return kb.as_markup()


def timezone_menu(t: Translator, current: str, now: datetime) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for zone, key in ZONES.items():
        mark = "• " if zone == current else ""
        difference = kyiv_difference(zone, now)
        label = f"{mark}{t(key)}" + (f" · {difference}" if difference else "")
        kb.button(text=label, callback_data=TimezoneCb(zone=zone))
    kb.button(text=t("btn_menu"), callback_data=MenuCb(action="main"))
    kb.adjust(1)
    return kb.as_markup()


def unlink_menu(t: Translator, tags_with_names: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for tag, name in tags_with_names:
        kb.button(text=t("btn_unlink", name=name, tag=tag), callback_data=UnlinkCb(tag=tag))
    kb.adjust(1)
    return kb.as_markup()


def left_menu(t: Translator, tag: str, missed: int, weak: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for add, label in ((True, "btn_left_add"), (False, "btn_left_skip")):
        kb.button(text=t(label), callback_data=LeftCb(add=add, tag=tag, missed=missed, weak=weak))
    return kb.as_markup()


def kick_menu(action: str, players: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    """One button per (tag, name). The name is shown with its tag: there may be namesakes."""
    kb = InlineKeyboardBuilder()
    for tag, name in players:
        mark = "⛔" if action == "add" else "↩️"
        kb.button(text=f"{mark} {name} ({tag})", callback_data=KickCb(action=action, tag=tag))
    kb.adjust(1)
    return kb.as_markup()
