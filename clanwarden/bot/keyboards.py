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


def next_in_cycle(cycle: tuple[int, ...], current: int) -> int:
    for value in cycle:
        if value > current:
            return value
    return cycle[0]


def main_menu(t: Translator, is_group: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    # One button per topic: clan_buttons() under the answer switch to the reserve clan.
    kb.button(text=t("btn_war"), callback_data=MenuCb(action="war"))
    kb.button(text=t("btn_missed"), callback_data=MenuCb(action="missed"))
    kb.button(text=t("btn_stats"), callback_data=MenuCb(action="stats"))
    kb.button(text=t("btn_warlog"), callback_data=MenuCb(action="warlog"))
    kb.button(text=t("btn_cwl"), callback_data=MenuCb(action="lvk"))
    kb.button(text=t("btn_cwl_table"), callback_data=MenuCb(action="lvktab"))
    kb.button(text=t("btn_links"), callback_data=MenuCb(action="checklinks"))
    if is_group:
        kb.button(text=t("btn_rules"), callback_data=MenuCb(action="rules"))
        kb.button(text=t("btn_settings"), callback_data=MenuCb(action="settings"))
    else:
        kb.button(text=t("btn_timezone"), callback_data=MenuCb(action="timezone"))
    kb.button(text=t("btn_help"), callback_data=MenuCb(action="help"))
    kb.adjust(2)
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
    if private_url:
        kb.button(text=t("btn_private"), url=private_url)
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
        [row(t("btn_mentions"), "mention_players", chat.mention_players)],
        [row(t("btn_autodelete", value=autodelete), "autodelete")],
        [row(t("btn_language"), "language"), row(t("btn_health"), "health")],
        [InlineKeyboardButton(text=t("btn_menu"), callback_data=MenuCb(action="main").pack())],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def private_button(t: Translator, url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t("btn_private"), url=url)]])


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
