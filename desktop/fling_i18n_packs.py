# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""English→locale UI packs from desktop/i18n/*.json.

Each file: {"code":"de","by_en":{"Language":"Sprache",...},"welcome":{...}?}.
`by_en` maps English source strings to the locale. Optional `welcome` holds the
first-run window strings (title, body, lang, start, skip). Missing or empty
i18n/ is fine — PACKS stays {}.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_WELCOME_KEYS = ("title", "body", "lang", "start", "skip")


def _i18n_dir() -> Path:
    """desktop/i18n next to this module; a frozen Windows build keeps the JSON under _MEIPASS."""
    here = Path(__file__).resolve().parent / "i18n"
    if here.is_dir():
        return here
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        packed = Path(meipass) / "i18n"
        if packed.is_dir():
            return packed
    return here


_I18N_DIR = _i18n_dir()

PACKS: dict[str, dict[str, str]] = {}
# code → welcome strings, or None when the pack has no usable "welcome" object
WELCOME: dict[str, dict[str, str] | None] = {}
# code → every translation the pack holds: text that is one of these is translated already
_VALUES: dict[str, frozenset[str]] = {}


def _as_str_map(obj) -> dict[str, str]:
    if not isinstance(obj, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in obj.items():
        if isinstance(k, str) and isinstance(v, str) and v.strip():
            out[k] = v
    return out


def _welcome_from(obj) -> dict[str, str] | None:
    if not isinstance(obj, dict):
        return None
    got = {k: obj[k] for k in _WELCOME_KEYS if isinstance(obj.get(k), str) and obj[k].strip()}
    return got or None


def _load_packs() -> None:
    PACKS.clear()
    WELCOME.clear()
    _VALUES.clear()
    if not _I18N_DIR.is_dir():
        return
    for path in sorted(_I18N_DIR.glob("*.json")):
        if path.name.startswith("_"):
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        code = raw.get("code")
        if not isinstance(code, str) or not code:
            # filename stem as fallback (de.json → de)
            code = path.stem
        code = code.strip().lower()
        if not code:
            continue
        by_en = _as_str_map(raw.get("by_en"))
        PACKS[code] = by_en
        _VALUES[code] = frozenset(by_en.values())
        WELCOME[code] = _welcome_from(raw.get("welcome"))


_load_packs()


def get_pack(code: str) -> dict[str, str]:
    """English→locale map for `code`, or {} if unknown / empty."""
    if not code:
        return {}
    return PACKS.get(code.strip().lower(), {})


def translate_en(code: str, english_text: str) -> str | None:
    """Locale string for an English key, or None when missing."""
    if not code or english_text is None:
        return None
    pack = PACKS.get(code.strip().lower())
    if not pack:
        return None
    hit = pack.get(english_text)
    return hit if hit else None


_KEY_TAIL = re.compile(r"^(.*\S)(  \([^()\n]+\)| ▾)$")


def translate_ui(code: str, english_text: str) -> str | None:
    """translate_en for what the interface draws: the pack has "Type text", a button says
    " Type text" beside its icon and a tooltip "Cast this tab  (Win+Shift+C)". The spaces around
    the phrase, the key in brackets after two spaces and a menu's " ▾" stay as they are."""
    hit = translate_en(code, english_text)
    if hit is not None or not isinstance(english_text, str):
        return hit
    core = english_text.strip()
    if not core:
        return None
    lead = english_text[:len(english_text) - len(english_text.lstrip())]
    trail = english_text[len(english_text.rstrip()):]
    tail = ""
    hit = translate_en(code, core) if core != english_text else None
    if hit is None:
        m = _KEY_TAIL.match(core)
        if not m:
            return None
        core, tail = m.groups()
        hit = translate_en(code, core)
        if hit is None:
            return None
    return lead + hit + tail + trail


def is_packed(code: str, text: str) -> bool:
    """True when `text` is one of the pack's own translations, with or without spaces around it.
    A window translates a phrase and the label it lands on translates it again; a Ukrainian
    phrase shares its letters with the Russian source ("Автори" has "Авто" in it), so it must
    not go through the Russian phrases a second time."""
    values = _VALUES.get((code or "").strip().lower())
    if not values or not isinstance(text, str):
        return False
    return text in values or text.strip() in values
