# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Widgets the person dragged from the second window into the panel, and where each one stands
there (the macOS port's PanelWidgetPlaces, the same key and slot names).

A slot is a place between the panel's blocks: "top" (under the header), "after:<block>" (after
the casting card or one of the remote's blocks) or "bottom". In a slot, widgets keep the order
they were put in. A widget not listed stays in the second window.

fling.json:
    "panelWidgetPlaces": {"entries": [{"id": "<module>", "slot": "after:modes"}, ...]}
"""
from __future__ import annotations

KEY = "panelWidgetPlaces"
SLOTS = ("top", "after:cast", "after:tv", "after:apps", "after:modes", "after:volume", "after:keyboard",
         "bottom")
DRAG_PREFIX = "flingport-widget:"


def is_slot(s) -> bool:
    return isinstance(s, str) and s in SLOTS


def dragged(text) -> str | None:
    """The widget's id in what a drag carries; None for anything else."""
    if not isinstance(text, str) or not text.startswith(DRAG_PREFIX):
        return None
    return text[len(DRAG_PREFIX):] or None


def drag_text(wid: str) -> str:
    return DRAG_PREFIX + wid


class Places:
    def __init__(self, entries=()):
        self.entries: list[dict] = []
        seen = set()
        for e in entries if isinstance(entries, (list, tuple)) else ():
            if isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"] and is_slot(e.get("slot")) \
                    and e["id"] not in seen:
                seen.add(e["id"])
                self.entries.append({"id": e["id"], "slot": e["slot"]})

    @classmethod
    def load(cls, conf) -> "Places":
        raw = conf.get(KEY) if isinstance(conf, dict) else None
        return cls(raw.get("entries") if isinstance(raw, dict) else ())

    def save(self, conf: dict) -> None:
        """Into the settings dict (the caller saves fling.json)."""
        if self.entries:
            conf[KEY] = {"entries": [dict(e) for e in self.entries]}
        else:
            conf.pop(KEY, None)

    def ids(self, slot: str) -> list[str]:
        return [e["id"] for e in self.entries if e["slot"] == slot]

    def slot_of(self, wid: str) -> str | None:
        return next((e["slot"] for e in self.entries if e["id"] == wid), None)

    def __contains__(self, wid) -> bool:
        return self.slot_of(wid) is not None

    def place(self, wid: str, slot: str, before: str | None = None) -> None:
        """Into `slot` (taken from wherever it was), before `before` when that one is in the slot,
        else last in it. An unknown slot puts it at the bottom."""
        slot = slot if is_slot(slot) else "bottom"
        self.entries = [e for e in self.entries if e["id"] != wid]
        entry = {"id": wid, "slot": slot}
        at = next((i for i, e in enumerate(self.entries) if e["id"] == before and e["slot"] == slot), None) \
            if before and before != wid else None
        if at is None:
            last = [i for i, e in enumerate(self.entries) if e["slot"] == slot]
            at = last[-1] + 1 if last else len(self.entries)
        self.entries.insert(at, entry)

    def remove(self, wid: str) -> None:
        """Back to the second window."""
        self.entries = [e for e in self.entries if e["id"] != wid]

    def keep_only(self, ids) -> bool:
        """Widgets removed or turned off leave the panel too. True if any did."""
        ids = set(ids)
        n = len(self.entries)
        self.entries = [e for e in self.entries if e["id"] in ids]
        return len(self.entries) != n

    def shown(self, on_screen) -> dict[str, list[str]]:
        """slot → the widgets shown there now. A slot not on screen now (its block hidden, the
        casting card in the second window) shows its widgets at the bottom; their place is kept."""
        out = {s: [] for s in SLOTS}
        on = set(on_screen) | {"top", "bottom"}
        for e in self.entries:
            out[e["slot"] if e["slot"] in on else "bottom"].append(e["id"])
        return out

    def step(self, wid: str, d: int, on_screen, shown_ids=None) -> bool:
        """⋯ → Up / Down: past its neighbour in the slot, else into the next slot on screen
        (last in it going up, first going down). False when there is nowhere to go."""
        view = self.shown(on_screen)
        if shown_ids is not None:
            view = {s: [i for i in ids if i in shown_ids] for s, ids in view.items()}
        here = next((s for s, ids in view.items() if wid in ids), None)
        if here is None:
            return False
        i = view[here].index(wid)
        if 0 <= i + d < len(view[here]):
            rest = [x for x in view[here] if x != wid]
            self.place(wid, here, rest[i + d] if i + d < len(rest) else None)
            return True
        order = [s for s in SLOTS if s in set(on_screen) | {"top", "bottom"}]
        k = order.index(here) + d
        if not 0 <= k < len(order):
            return False
        to = order[k]
        first = view[to][0] if view[to] else None
        self.place(wid, to, first if d > 0 else None)
        return True
