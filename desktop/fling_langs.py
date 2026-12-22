# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""UI languages FlingPort can run in.

Source strings are Russian; English is complete via EN_PHRASES. Other codes use
translation packs (fling_i18n_packs) with English as the fallback for anything
not yet translated. `auto` follows the OS locale when no explicit choice is saved.
"""
from __future__ import annotations

import os
import locale as _locale

# code, native name (shown in pickers, never translated), English name
LANGS: list[tuple[str, str, str]] = [
    ("en", "English", "English"),
    ("ru", "Русский", "Russian"),
    ("uk", "Українська", "Ukrainian"),
    ("pl", "Polski", "Polish"),
    ("de", "Deutsch", "German"),
    ("fr", "Français", "French"),
    ("es", "Español", "Spanish"),
    ("pt", "Português", "Portuguese"),
    ("it", "Italiano", "Italian"),
    ("nl", "Nederlands", "Dutch"),
    ("cs", "Čeština", "Czech"),
    ("tr", "Türkçe", "Turkish"),
    ("sv", "Svenska", "Swedish"),
    ("ro", "Română", "Romanian"),
    ("hu", "Magyar", "Hungarian"),
    ("el", "Ελληνικά", "Greek"),
    ("ar", "العربية", "Arabic"),
    ("hi", "हिन्दी", "Hindi"),
    ("zh", "中文", "Chinese"),
    ("ja", "日本語", "Japanese"),
    ("ko", "한국어", "Korean"),
    ("vi", "Tiếng Việt", "Vietnamese"),
    ("id", "Bahasa Indonesia", "Indonesian"),
    ("th", "ไทย", "Thai"),
]

CODES = {c for c, _, _ in LANGS}
NATIVE = {c: n for c, n, _ in LANGS}
ENGLISH_NAME = {c: e for c, _, e in LANGS}

# OS / BCP-47 prefix → our code (longest / most specific first where needed)
_ALIASES = {
    "en": "en", "eng": "en",
    "ru": "ru", "rus": "ru",
    "uk": "uk", "ukr": "uk",
    "pl": "pl", "pol": "pl",
    "de": "de", "deu": "de", "ger": "de",
    "fr": "fr", "fra": "fr", "fre": "fr",
    "es": "es", "spa": "es",
    "pt": "pt", "por": "pt",
    "it": "it", "ita": "it",
    "nl": "nl", "nld": "nl", "dut": "nl",
    "cs": "cs", "ces": "cs", "cze": "cs",
    "tr": "tr", "tur": "tr",
    "sv": "sv", "swe": "sv",
    "ro": "ro", "ron": "ro", "rum": "ro",
    "hu": "hu", "hun": "hu",
    "el": "el", "ell": "el", "gre": "el",
    "ar": "ar", "ara": "ar",
    "hi": "hi", "hin": "hi",
    "zh": "zh", "zho": "zh", "chi": "zh", "cmn": "zh",
    "ja": "ja", "jpn": "ja",
    "ko": "ko", "kor": "ko",
    "vi": "vi", "vie": "vi",
    "id": "id", "ind": "id",
    "th": "th", "tha": "th",
}

# the English name of each language, lower case → code
_WORDS = {e.lower(): c for c, _, e in LANGS}


def known(code: str | None) -> bool:
    return bool(code) and code in CODES


def native(code: str) -> str:
    return NATIVE.get(code, code)


def from_tag(tag: str | None) -> str | None:
    """Map a locale / BCP-47 tag (e.g. 'de_DE', 'pt-BR', 'zh-Hans') to a LANGS code."""
    if not tag:
        return None
    s = tag.strip().replace("-", "_").lower()
    if not s:
        return None
    # zh_hans / zh_cn → zh; pt_br → pt
    primary = s.split("_", 1)[0]
    if primary in _ALIASES:
        return _ALIASES[primary]
    # Windows names a locale in words ("German_Germany", "Chinese (Simplified)_China"). Only the
    # whole word counts: by its first letters Estonian would be Spanish and Armenian Arabic.
    word = primary.split(" ", 1)[0].split("(", 1)[0]
    return _WORDS.get(word)


def system_code() -> str:
    """Best matching UI language from the OS; English when nothing matches."""
    candidates: list[str] = []
    try:
        loc = _locale.getlocale()[0]
        if loc:
            candidates.append(loc)
    except Exception:
        pass
    for key in ("LANG", "LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        v = os.environ.get(key) or ""
        # LANGUAGE may be a colon-separated preference list
        for part in v.replace(";", ":").split(":"):
            part = part.strip()
            if part:
                candidates.append(part.split(".")[0])
    try:
        # Windows often exposes the UI language here
        import ctypes
        buf = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
            candidates.insert(0, buf.value)
    except Exception:
        pass
    for c in candidates:
        hit = from_tag(c)
        if hit:
            return hit
    return "en"


def resolve(pref: str | None) -> str:
    """Saved pref ("auto" / code / missing) → concrete language code used for tr()."""
    if not pref or pref == "auto":
        return system_code()
    if known(pref):
        return pref
    hit = from_tag(pref)
    return hit if hit else system_code()


def choices(*, include_auto: bool = False) -> list[tuple[str, str]]:
    """(code, native label) for pickers. Auto uses a Russian label; caller may tr() it."""
    out: list[tuple[str, str]] = []
    if include_auto:
        out.append(("auto", "Как в системе"))
    out.extend((c, n) for c, n, _ in LANGS)
    return out
