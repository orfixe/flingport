# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""A mini app without a mouse. Tab from the panel's buttons (fling_access) goes into the card's page, walks its
controls and comes out at the other end; Shift+Tab goes back, Enter or Space presses once, Esc leaves.

The page keeps its own place (runtime/flingport.js, "the keyboard"): it is asked over the script bridge, so this
works the same with the Windows key hook, which never lets a key through to a web view, and without it. Only a
text field needs the real keyboard: the page says when it has one (Card.typing), and then no key is the TV's."""
from __future__ import annotations

import json

from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

F = U = None                     # fling_app and fling_widgetui, set by the latter (bind)

WAIT = 400                       # ms: a page that doesn't answer is stepped over
PRESS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
ARROWS = {Qt.Key.Key_Left: "ArrowLeft", Qt.Key.Key_Right: "ArrowRight", Qt.Key.Key_Up: "ArrowUp",
          Qt.Key.Key_Down: "ArrowDown", Qt.Key.Key_Home: "Home", Qt.Key.Key_End: "End"}


def cards() -> list:
    """Every card with a page that can be asked now."""
    return [c for group in (U.ALL if U is not None else ()) for c in group.cards.values()
            if c.view is not None and not sip.isdeleted(c.view) and c.view.isVisible() and c.there]


def views() -> list:
    return [c.view for c in cards()]


def card_of(w):
    return next((c for c in cards() if c.view is w), None) if w is not None else None


def typing() -> bool:
    """A text field in a card has the keyboard."""
    return any(c.typing for c in cards())


def _ask(card, js: str, done) -> None:
    """done(answer) once: what the page said, None if it said nothing in time."""
    view, told = card.view, []

    def once(got=None):
        if told:
            return
        told.append(1)
        if view is not card.view:
            got = None
        elif isinstance(got, str):                    # WebView2 gives the answer as JSON, Qt as it is
            try:
                got = json.loads(got)
            except ValueError:
                pass
        done(got)
    F.soon(card, WAIT, once)
    view.run(js, once)


def stand(w) -> None:
    """Tab stands in this card. The page draws the mark on its own control, so the ring has nothing to draw."""
    ring = getattr(QApplication.instance(), "_focus_ring", None)
    if ring is not None and ring.on is not w:
        ring.hide()
        w.window().setFocus(Qt.FocusReason.OtherFocusReason)
        ring.on = w


def tab(w, back: bool, enter: bool, out) -> None:
    """A step inside the card's page; out(steps not made yet) when there is nothing (more) on this side."""
    card = card_of(w)
    if card is None:
        out([])
        return
    if card.walking is not None:                      # Tab held or pressed fast: one after another
        card.walking.append(back)
        return
    card.walking = []

    def done(got):
        queue, card.walking = (card.walking or [])[:8], None
        card.stop_kind = got if got in ("text", "range", "button") else ""
        if not card.stop_kind:
            out(queue)
            return
        if got == "text" and not queue:               # to type, the page needs the keyboard itself
            card.set_typing(True)                     # from now on, not from when the page has noticed
            card.view.take_keys()
            F.soon(card, WAIT, lambda: card.typing and _ask(
                card, "document.hasFocus()", lambda has: has is True or card.set_typing(False)))
        for b in queue:
            tab(w, b, False, out)
    _ask(card, f"globalThis.__flingportTab?__flingportTab({json.dumps(back)},{json.dumps(enter)}):''", done)


def key(panel, w, k, repeat: bool, leave) -> bool:
    """A key while Tab stands in the card. False: it is the TV's, as on any button of the panel."""
    card = card_of(w)
    if card is None:
        return False
    if k == Qt.Key.Key_Escape:
        if not repeat:
            escape(card, lambda: leave(panel))
        return True
    if k in PRESS:
        if not repeat:                                # held: still one press
            card.view.run("globalThis.__flingportPress&&__flingportPress('Enter')")
        return True
    if k in ARROWS and card.stop_kind == "range":
        card.view.run(f"globalThis.__flingportPress&&__flingportPress({json.dumps(ARROWS[k])})")
        return True
    return False


def escape(card, leave) -> None:
    """First what is open on the page (a question, a length of one's own), then the card itself."""
    _ask(card, "globalThis.__flingportEscape?__flingportEscape():false", lambda got: got is True or leave())


def leave_field() -> bool:
    """Esc in a card's text field: out of the field, and the panel stays. What is open in a card the app draws itself
    (a question, a length of one's own) closes the same way."""
    for group in U.ALL if U is not None else ():
        if any(c.native and not sip.isdeleted(c) and c.isVisible() and getattr(c, "close_open", bool)() for c in group.cards.values()):
            return True
    card = next((c for c in cards() if c.typing), None)
    if card is not None:
        card.escape()
    return card is not None


def off(w) -> None:
    """The mark in the page goes with the ring."""
    card = card_of(w)
    if card is not None:
        card.stop_kind = ""
        card.view.run("globalThis.__flingportTab&&__flingportTab(false,false,true)")
