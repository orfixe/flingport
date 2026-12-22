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
    ("az", "Azərbaycanca", "Azerbaijani"),
    ("id", "Bahasa Indonesia", "Indonesian"),
    ("cs", "Čeština", "Czech"),
    ("de", "Deutsch", "German"),
    ("en", "English", "English"),
    ("es", "Español", "Spanish"),
    ("fr", "Français", "French"),
    ("it", "Italiano", "Italian"),
    ("hu", "Magyar", "Hungarian"),
    ("nl", "Nederlands", "Dutch"),
    ("uz", "Oʻzbekcha", "Uzbek"),
    ("pl", "Polski", "Polish"),
    ("pt", "Português", "Portuguese"),
    ("ro", "Română", "Romanian"),
    ("sv", "Svenska", "Swedish"),
    ("vi", "Tiếng Việt", "Vietnamese"),
    ("tr", "Türkçe", "Turkish"),
    ("el", "Ελληνικά", "Greek"),
    ("be", "Беларуская", "Belarusian"),
    ("ky", "Кыргызча", "Kyrgyz"),
    ("kk", "Қазақша", "Kazakh"),
    ("ru", "Русский", "Russian"),
    ("uk", "Українська", "Ukrainian"),
    ("hy", "Հայերեն", "Armenian"),
    ("ka", "ქართული", "Georgian"),
    ("ar", "العربية", "Arabic"),
    ("hi", "हिन्दी", "Hindi"),
    ("th", "ไทย", "Thai"),
    ("zh", "中文", "Chinese"),
    ("ja", "日本語", "Japanese"),
    ("ko", "한국어", "Korean"),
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
    "kk": "kk", "kaz": "kk",
    "be": "be", "bel": "be",
    "uz": "uz", "uzb": "uz",
    "az": "az", "aze": "az",
    "ka": "ka", "kat": "ka", "geo": "ka",
    "hy": "hy", "hye": "hy", "arm": "hy",
    "ky": "ky", "kir": "ky",
}

# the English name of each language, lower case → code
_WORDS = {e.lower(): c for c, _, e in LANGS}
_WORDS.update({"azeri": "az", "kirghiz": "ky", "byelorussian": "be"})        # Windows' older names


def known(code: str | None) -> bool:
    return isinstance(code, str) and code in CODES


def native(code: str) -> str:
    return NATIVE.get(code, code)


def from_tag(tag: str | None) -> str | None:
    """Map a locale / BCP-47 tag (e.g. 'de_DE', 'pt-BR', 'zh-Hans') to a LANGS code."""
    if not tag or not isinstance(tag, str):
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


def _windows_ui_languages() -> list[str]:
    """Windows: the languages the person chose for the interface (Settings → Language → "Windows
    display language"), the preferred one first. Not the regional format: someone with English
    Windows and Russian dates and numbers reads English."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        n, size = ctypes.c_ulong(0), ctypes.c_ulong(0)
        MUI_LANGUAGE_NAME = 0x8
        if not k.GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, ctypes.byref(n), None, ctypes.byref(size)):
            return []
        buf = ctypes.create_unicode_buffer(size.value)
        if not k.GetUserPreferredUILanguages(MUI_LANGUAGE_NAME, ctypes.byref(n), buf, ctypes.byref(size)):
            return []
        return [x for x in ctypes.wstring_at(buf, size.value).split("\0") if x]
    except Exception:
        return []


def _windows_format_locale() -> str:
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
            return buf.value
    except Exception:
        pass
    return ""


def system_candidates() -> list[str]:
    """Locale tags to try, the most telling first: Windows' display languages; on Linux LANGUAGE (a
    list of preferences), LC_ALL, LC_MESSAGES, LANG, as gettext reads them; then Python's own
    locale and, last, Windows' regional format."""
    out: list[str] = list(_windows_ui_languages())
    for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(key) or ""
        for part in v.replace(";", ":").split(":"):
            part = part.strip()
            if part and part not in ("C", "POSIX"):
                out.append(part.split(".")[0])
    try:
        loc = _locale.getlocale()[0]
        if loc:
            out.append(loc)
    except Exception:
        pass
    fmt = _windows_format_locale()
    if fmt:
        out.append(fmt)
    return out


def system_code() -> str:
    """Best matching UI language from the OS; English when nothing matches."""
    for c in system_candidates():
        hit = from_tag(c)
        if hit:
            return hit
    return "en"


def resolve(pref: str | None) -> str:
    """Saved pref ("auto" / code / missing) → concrete language code used for tr()."""
    if not pref or pref == "auto" or not isinstance(pref, str):      # a damaged fling.json: as the system
        return system_code()
    if known(pref):
        return pref
    hit = from_tag(pref)
    return hit if hit else system_code()


# Russian is the source and English stands beside every source string; a pack is whole when it
# covers this share of the English texts, otherwise the pickers put MARK beside its name.
WHOLE = ("ru", "en")
PARTIAL_BELOW = 0.95
MARK = "частично"      # Russian source; the caller passes it through tr()


def coverage(code: str, pack, full) -> float:
    """Share (0..1) of the interface's English texts `full` that the pack of `code` translates."""
    if code in WHOLE:
        return 1.0
    full = set(full or ())
    if not full:
        return 0.0
    return sum(1 for k, v in dict(pack or {}).items() if v and k in full) / len(full)


def partial(code: str, pack, full) -> bool:
    return coverage(code, pack, full) < PARTIAL_BELOW


def choices(*, include_auto: bool = False) -> list[tuple[str, str]]:
    """(code, native label) for pickers. Auto uses a Russian label; caller may tr() it."""
    out: list[tuple[str, str]] = []
    if include_auto:
        out.append(("auto", "Как в системе"))
    out.extend((c, n) for c, n, _ in ordered())
    return out


def ordered(system: str | None = None) -> list[tuple[str, str, str]]:
    """LANGS as every chooser shows it: this computer's language, English and Russian on top,
    the rest below in the list's own order (by the language's own name, Latin script first)."""
    top = []
    for c in (system or system_code(), "en", "ru"):
        if c in CODES and c not in top:
            top.append(c)
    by = {c: (c, n, e) for c, n, e in LANGS}
    return [by[c] for c in top] + [row for row in LANGS if row[0] not in top]
