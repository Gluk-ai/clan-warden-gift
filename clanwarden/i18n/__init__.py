"""Minimal i18n: string catalogs per language and a translator callable.

Every user-facing string lives in a catalog (``en.py``, ``ru.py``) under a key.
Code never contains UI text directly — it calls ``t("key", **params)``.
Adding a language means adding one file with the same keys; missing keys
fall back to English, so a partial translation never breaks the bot.
"""

from __future__ import annotations

from clanwarden.i18n import en, ru, uk

# Everyone gets Ukrainian until they pick another language with /language. The Telegram app language is
# ignored on purpose: many Ukrainian players keep it in English or Russian.
DEFAULT_LANGUAGE = "uk"

CATALOGS: dict[str, dict[str, str]] = {
    "en": en.STRINGS,
    "ru": ru.STRINGS,
    "uk": uk.STRINGS,
}

for catalog in CATALOGS.values():
    template = catalog["help_group"]
    catalog["help_member"] = template.replace("{admin_help}", "")
    catalog["help_group"] = template.replace("{admin_help}", catalog["admin_help"])

LANGUAGE_NAMES = {code: catalog["language_name"] for code, catalog in CATALOGS.items()}


class Translator:
    def __init__(self, language: str | None = None) -> None:
        self.language = language if language in CATALOGS else DEFAULT_LANGUAGE
        self._catalog = CATALOGS[self.language]

    def __call__(self, key: str, /, **params: object) -> str:
        template = self._catalog.get(key) or CATALOGS["en"][key]
        return template.format(**params) if params else template

    def __repr__(self) -> str:
        return f"Translator({self.language!r})"
