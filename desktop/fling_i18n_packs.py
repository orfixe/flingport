# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""English→locale UI packs from desktop/i18n/*.json.

Each file: {"code":"de","by_en":{"Language":"Sprache",...},"welcome":{...}?}.
`by_en` maps English source strings to the locale. Optional `welcome` holds the
first-run window strings (title, body, lang, start, skip). Missing or empty
i18n/ is fine — PACKS stays {}.

A pack is read when its language is first asked for: all 29 at once were 20 MB of memory and
a sixth of the start, for one language in use or none (Russian, English).
"""
from __future__ import annotations

import json
import re
import sys
import threading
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

_FILES: dict[str, Path] = {}      # code → its pack, not read yet


class _ByCode(dict):
    """A dict of the packs that reads a pack's file when its code is asked for, and every one that
    is left when the whole is (a list of the codes, a copy)."""

    def __missing__(self, code):
        if not _read(code) or code not in self:
            raise KeyError(code)
        return self[code]

    def get(self, code, default=None):
        _read(code)
        return super().get(code, default)

    def __contains__(self, code):
        _read(code)
        return super().__contains__(code)

    def __iter__(self):
        _read_all()
        return super().__iter__()

    def __len__(self):
        _read_all()
        return super().__len__()

    def keys(self):
        _read_all()
        return super().keys()

    def values(self):
        _read_all()
        return super().values()

    def items(self):
        _read_all()
        return super().items()

    def copy(self):
        _read_all()
        return super().copy()


PACKS: dict[str, dict[str, str]] = _ByCode()
# code → welcome strings, or None when the pack has no usable "welcome" object
WELCOME: dict[str, dict[str, str] | None] = _ByCode()
# code → every translation the pack holds: text that is one of these is translated already
_VALUES: dict[str, frozenset[str]] = {}
_reading = threading.RLock()      # tr() is asked from worker threads too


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
    """Which packs there are, by file name (de.json → de). None is read yet."""
    with _reading:
        PACKS.clear()
        WELCOME.clear()
        _VALUES.clear()
        _FILES.clear()
        if _I18N_DIR.is_dir():
            _FILES.update((path.stem.strip().lower(), path) for path in sorted(_I18N_DIR.glob("*.json"))
                          if not path.name.startswith("_"))


def _parse(path: Path) -> tuple[dict, dict | None] | None:
    """(phrases, welcome strings) of a pack's file; None: not a pack."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return (_as_str_map(raw.get("by_en")), _welcome_from(raw.get("welcome"))) if isinstance(raw, dict) else None


def _read(code) -> bool:
    """Read the pack of `code` if that is still to be done. False: there is no such pack to read."""
    if code not in _FILES:                 # read already, or never there: no lock for every phrase
        return False
    with _reading:
        path = _FILES.get(code)
        if path is None:                   # another thread has just read it
            return True
        got = _parse(path)
        if got:
            PACKS[code], WELCOME[code] = got
            _VALUES[code] = frozenset(got[0].values())
        del _FILES[code]                   # last: until then others wait for it above
        return True


def _read_all() -> None:
    for code in list(_FILES):
        _read(code)


_load_packs()


def get_pack(code: str) -> dict[str, str]:
    """English→locale map for `code`, or {} if unknown / empty."""
    if not code:
        return {}
    return PACKS.get(code.strip().lower(), {})


def look(code: str) -> dict[str, str]:
    """get_pack for one look (how much of it is translated): a pack nobody uses is not kept."""
    path = _FILES.get((code or "").strip().lower())
    if path is None:
        return get_pack(code)
    got = _parse(path)
    return got[0] if got else {}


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
    code = (code or "").strip().lower()
    _read(code)
    values = _VALUES.get(code)
    if not values or not isinstance(text, str):
        return False
    return text in values or text.strip() in values
