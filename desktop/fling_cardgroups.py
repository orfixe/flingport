# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Mini apps that belong together stand in one card. The file (widgets.json) keeps one record per module, as
FlingPort 1.0.0 reads it; which of them share a card, and which are not shown at all, is said here and only
here. No Qt in this module: the second window, its menu, Add and Settings all ask it.

A group's place, folding and order are those of its `lead`: the first of its modules that is on, in the
list's order. Moving, taking away and bringing back are done to the group's records together."""
from __future__ import annotations

from typing import NamedTuple

OWN = "MMM-FlingPort"


class Group(NamedTuple):
    id: str
    title: tuple                    # (Russian, English)
    modules: tuple                  # as they stand in the card, from the top
    base: tuple                     # what "Add" brings; the others come only by the person's own wish
    native: bool = False            # drawn by the app itself (fling_cardnative), no web page


def _own(*names) -> tuple:
    return tuple(OWN + n for n in names)


GROUPS = {g.id: g for g in (
    Group("now", ("Сейчас на ТВ", "Now on TV"), _own("Now", "About"), _own("Now")),
    Group("night", ("Сон и экран", "Sleep and screen"), _own("Sleep", "Dim", "Break"), _own("Sleep", "Dim"), True),
    Group("tv", ("ТВ", "TV"), _own("Agent", "Tools"), _own("Agent", "Tools"), True),
    Group("quick", ("Быстрые кнопки", "Quick keys"), _own("Keys", "Favorites"), _own("Keys")))}
_OF = {m: g.id for g in GROUPS.values() for m in g.modules}
# One key each, and the remote has them all: not shown and not offered. Whoever has one keeps its record.
# 1.1.1: where the person took that part of the remote off the panel (Settings → Panel view: the volume row, the
# pages, or a layout with one page), such a card is the only place its key has, and it is shown and offered again.
SINGLE = dict(zip(_own("Back", "Home", "Play", "Mute", "VolStep", "Source", "Info", "Channels"),
                  (("BACK",), ("HOME",), ("PLAY_PAUSE",), ("MUTE",), ("VOL_UP", "VOL_DOWN"), ("INPUT",), ("INFO",),
                   ("CH_UP", "CH_DOWN"))))
GONE = frozenset(SINGLE)
LACKS: set = set()              # of GONE: those whose key the remote doesn't have now; the cards keep it (follow)


def follow(there: set | None) -> bool:
    """`there`: what the panel's remote has on all its pages (on_remote); None: no panel to ask. True: LACKS changed."""
    global LACKS
    now = set() if there is None else {m for m, keys in SINGLE.items() if not set(keys) <= there}
    changed, LACKS = now != LACKS, now
    return changed


def of(name: str) -> str | None:
    """The group of a module; None: it has a card of its own (or none: GONE)."""
    return _OF.get(name)


def shown(record: dict) -> bool:
    """Does this record have a place on the screen: on, and not one of the singles?"""
    return bool(record.get("enabled")) and (record.get("module") not in GONE or record.get("module") in LACKS)


def members(records: list, name: str, on=True) -> list[dict]:
    """The records that share a card with `name` (a module or a group's id), in the list's order; `on`: only those on."""
    gid = name if name in GROUPS else of(name)
    if gid is None:
        return [r for r in records if r["module"] == name and (shown(r) or not on)]
    return [r for r in records if of(r["module"]) == gid and (shown(r) or not on)]


def lead(records: list, name: str) -> str | None:
    """Whose place, order and folding the card of `name` has; None: it isn't on."""
    got = members(records, name)
    return got[0]["module"] if got else None


def units(records: list) -> list[tuple[str, list[dict]]]:
    """[(lead, its records)]: the cards there are, in their order."""
    out: dict = {}
    for r in records:
        if shown(r):
            out.setdefault(of(r["module"]) or r["module"], []).append(r)
    return [(rs[0]["module"], rs) for rs in out.values()]


def moved(records: list, name: str, before: str | None) -> list:
    """The list with the whole card of `name` right before the card of `before` (None: last). A `before` that is off
    has no card on the screen: right before its record, wherever the rest of its group stands."""
    mine = members(records, name, on=False)
    if not mine or before is not None and before in {r["module"] for r in mine}:
        return list(records)
    rest = [r for r in records if r not in mine]
    theirs = [r for r in rest if r["module"] == before and not shown(r)] or members(rest, before, on=True) if before else []
    at = rest.index(theirs[0]) if theirs else len(rest)
    return rest[:at] + mine + rest[at:]


def switched(records: list, name: str, on: bool) -> list:
    """The list with the whole card of `name` off, or on again as it was: with those of its modules that were on
    when it was taken away ("back"), else with those the group comes with. Modules without a record: `missing`."""
    mine = members(records, name, on=False)
    gid = name if name in GROUPS else of(name)
    if on:
        want = [r for r in mine if r.get("back")] or [r for r in mine if gid is None or r["module"] in GROUPS[gid].base] or mine
    out = []
    for r in records:
        if r in mine:
            r = {k: v for k, v in r.items() if k not in ("back", "auto")} | \
                ({"enabled": r in want} if on else {"enabled": False, **({"back": True} if r["enabled"] or r.get("back") and not members(records, name) else {})})
        out.append(r)
    return out


def missing(records: list, gid: str) -> list[str]:
    """Modules the group comes with that have no record at all: Add installs them. None for a card that was hidden
    ("back"): it comes back as it was. To be asked before `switched`, which takes that mark off."""
    if any(r.get("back") for r in members(records, gid, on=False)):
        return []
    have = {r["module"] for r in records}
    return [m for m in GROUPS[gid].base if m not in have]


def offers(records: list, bundled: list) -> list[str]:
    """What Add shows, once each: ids of groups that aren't on, and the other modules that aren't: the person's own that
    are off, then those of `bundled` (names, in the catalogue's order). The volume row is not known here (fling_deck)."""
    on, out = {of(r["module"]) or r["module"] for r in records if shown(r)}, []
    for name in [r["module"] for r in records if not r["enabled"]] + list(bundled):
        unit = of(name) or name
        if (name not in GONE or name in LACKS) and unit not in on and unit not in out:
            out.append(unit)
    return out


# ---------------------------------------------------------------- one key once

SOUND = frozenset({"VOLUME", "VOL_UP", "VOL_DOWN", "MUTE"})
# what each page of the remote has, of the keys a quick key can press (fling_remote.ModeStack)
PAGES = {"dpad": ("UP", "DOWN", "LEFT", "RIGHT", "OK", "HOME", "BACK"),
         "num": (*"0123456789", "OK", "BACK", "CH_UP", "CH_DOWN", "INPUT", "INFO", "GUIDE", "SETTINGS"),
         "media": ("PLAY_PAUSE", "NEXT", "PREV", "REWIND", "FFWD", "STOP", "CAPTIONS", "AUDIO",
                   "RED", "GREEN", "YELLOW", "BLUE")}


def on_remote(panel) -> set:
    """What the panel's own keys do, on ALL pages of the remote and not only the open one (else cards would come and
    go with its tabs): key names of the mini apps' API, "VOLUME" (a level), "app:" + package (a tile that opens it).
    A row the person took off the panel (Settings → Panel) is not there."""
    import fling_remote as R
    s, hidden = panel.state, panel.layout_now["hidden"]
    out = set()
    if "volume" not in hidden:
        out |= SOUND
    if "modes" not in hidden:
        only = getattr(panel.modes, "pinned", None)          # the layout's one page, without tabs
        for page, keys in PAGES.items():
            if only in (None, page):
                out.update(keys)
    if "apps" not in hidden and s.device and R.apps_shown(s):
        out.update("app:" + c.pkg for c in panel.grid_box.chips if getattr(c, "pkg", None))
    return out


def means(step) -> str | None:
    """What one step of a quick key does, as `on_remote` says it."""
    import fling_widgets as W
    import fling_widgettv as TV
    if not isinstance(step, dict):
        return None
    if isinstance(step.get("key"), str):
        k = step["key"].upper().removeprefix("KEYCODE_")
        return (W.KEYS.get(k) or k).upper()
    if isinstance(step.get("launch"), str):
        try:
            app = TV.app_of(step["launch"])
        except ValueError:                                   # an address typed by hand
            return None
        return "app:" + app["pkg"] if app and app.get("pkg") else None
    return "VOLUME" if "volume" in step or "quiet" in step else None


def twice(keys, there: set) -> list[int]:
    """Places in a list of quick keys that do one thing the remote has, or the volume or the sound: not shown, whoever
    put them there. They stay in the settings. A key of several steps is never one of them."""
    out = []
    for i, k in enumerate(keys if isinstance(keys, list) else ()):
        steps = k.get("steps") if isinstance(k, dict) else None
        if isinstance(steps, list) and len(steps) == 1 and (m := means(steps[0])) and (m in there or m in SOUND):
            out.append(i)
    return out
