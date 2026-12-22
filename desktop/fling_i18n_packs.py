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
from pathlib import Path

_I18N_DIR = Path(__file__).resolve().parent / "i18n"
_WELCOME_KEYS = ("title", "body", "lang", "start", "skip")

PACKS: dict[str, dict[str, str]] = {}
# code → welcome strings, or None when the pack has no usable "welcome" object
WELCOME: dict[str, dict[str, str] | None] = {}


def _as_str_map(obj) -> dict[str, str]:
    if not isinstance(obj, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in obj.items():
        if isinstance(k, str) and isinstance(v, str):
            out[k] = v
    return out


def _welcome_from(obj) -> dict[str, str] | None:
    if not isinstance(obj, dict):
        return None
    got = {k: obj[k] for k in _WELCOME_KEYS if isinstance(obj.get(k), str)}
    return got or None


def _load_packs() -> None:
    PACKS.clear()
    WELCOME.clear()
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
    return pack.get(english_text)