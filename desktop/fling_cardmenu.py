# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""One menu for every card: from its "…", by the right button anywhere on it, by the Menu key or
Shift+F10. And what "Add" offers, there and at the bottom of the second window."""
from __future__ import annotations

import os
import time

from PyQt6 import sip
from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QMenu

import fling_browsercard as BC
import fling_cardgroups as G
import fling_widgets as W

F = U = None                     # fling_app and fling_widgetui (bind)

AGAIN_S = 0.4                    # a page and its frame may both tell of one press

EN = [
    ("Свернуть мини-приложение", "Collapse the mini app"), ("Развернуть мини-приложение", "Expand the mini app"),
    ("Настройки мини-приложения", "Mini app settings"), ("Скрыть карточку", "Hide this card"),
    ("Скрыть второе окно", "Hide the second window"), ("Все мини-приложения…", "All mini apps…"),
]


def bind(app, ui) -> None:
    global F, U
    if F is not None:
        return
    F, U = app, ui
    have = {ru for ru, _ in app.EN_PHRASES}
    app.EN_PHRASES.extend(p for p in EN if p[0] not in have)
    app.EN_PHRASES.sort(key=lambda kv: -len(kv[0]))


# ---------------------------------------------------------------- the menu

def fill(card, m: QMenu) -> None:
    c, name, lib = card.cards, card.record["module"], card.cards.library
    p = c.panel
    for h in card.blocked:
        m.addAction(F.tr("Хочет подключиться к {h}: разрешить").replace("{h}", h),
                    lambda h=h: lib.update(name, hosts=[*card.record["hosts"], h]))
    if card.blocked:
        m.addSeparator()
    for text, d in (("Выше", -1), ("Ниже", 1)):
        m.addAction(text, lambda d=d: c.step(name, d)).setEnabled(c.can_step(name, d))
    if c.in_panel(name):
        m.addAction("Вернуть во второе окно", lambda: c.to_side(name))
    elif p is not None and c._hosts():
        m.addAction("Перенести в панель", lambda: c.to_panel(name, "bottom"))
    m.addSeparator()
    m.addAction("Развернуть мини-приложение" if card.folded() else "Свернуть мини-приложение", card.fold)
    if not card.native and not card.folded():
        m.addAction("Обновить", card.restart)
    m.addAction("Настройки мини-приложения", lambda: c.open_setup(name))
    m.addAction("Скрыть карточку", lambda: hide(c, name))
    m.addSeparator()
    fill_add(c, m.addMenu(F.tr("Добавить")))
    if p is not None and getattr(p, "_side", "") == "open":
        m.addAction("Скрыть второе окно", lambda: p.show_side(False))


_open, _closed_at = False, -1e9


def show(card, at: QPoint | None = None) -> bool:
    """At `at`, else under the mouse if it is on the card, else under "…". Once for one press."""
    global _open, _closed_at
    if _open or time.monotonic() - _closed_at < AGAIN_S or sip.isdeleted(card) or not card.isVisible():
        return False
    if at is None:
        at = card.more.mapToGlobal(card.more.rect().bottomLeft())
    m = card.menu()
    _open = True
    try:
        m.exec(at)
    finally:
        _open, _closed_at = False, time.monotonic()
        if not sip.isdeleted(m):
            m.deleteLater()
    return True


def from_page(card) -> None:
    """The right button on the card's page, or the Menu key while the page has the keyboard."""
    card = card_at(card)
    if card is None:
        return
    at = QCursor.pos()
    here = QRect(card.mapToGlobal(QPoint(0, 0)), card.size())
    show(card, at if here.contains(at) else None)


def card_at(w):
    """The card `w` stands in: its group's, if it is a part of one."""
    while w is not None and not (isinstance(w, (U.Card, U.GroupCard)) and not getattr(w, "inside", False)):
        w = w.parentWidget()
    return w


def hide(cards, name: str) -> None:
    """The whole card off the screen; its settings stay, and "Add" brings it back as it was."""
    cards.library.switch(name, False)


# ---------------------------------------------------------------- Add

def offers(cards) -> list[str]:
    """Groups and modules that aren't on the screen, FlingPort's own and the person's; not what only
    repeats the remote. "Quick keys" that are on but have nothing left to show stay here: they can be given
    other keys."""
    lib, deck = cards.library, cards.deck
    names = [os.path.basename(p) for p in W.bundled()]
    ours = [n for n in names if n.startswith(G.OWN)]
    out = []
    for unit in G.offers(lib.records, ours):
        mods = G.GROUPS[unit].base if unit in G.GROUPS else (unit,)
        if deck is None or any(deck.offered(m, lib.get(m)) for m in mods):
            out.append(unit)
    if deck is not None and deck.nothing_left() and "quick" not in out:
        out.append("quick")
    return out


def add(cards, unit: str) -> None:
    lib, deck = cards.library, cards.deck
    paths = {os.path.basename(p): p for p in W.bundled()}
    if unit in G.GROUPS:
        if G.lead(lib.records, unit) is None:
            known, lack = G.members(lib.records, unit, on=False), G.missing(lib.records, unit)
            if known:
                lib.switch(unit, True)
            for m in lack if not known or unit == "tv" else ():
                if m != W.DIM_CARD:                                # it comes with the timer (Cards.sync)
                    install(lib, paths[m])
        if unit == "quick" and deck is not None and deck.nothing_left():
            cards.open_setup(G.lead(lib.records, unit))            # all of its keys are on the remote: give it others
    elif lib.get(unit) is not None:
        lib.switch(unit, True)
    elif install(lib, paths[unit]) is None:                        # it needs a site: the person is asked first
        page = cards.settings_page()
        if page is not None:
            page.add_included(paths[unit])


def install(lib, path: str) -> dict | None:
    """FlingPort's own card that needs no site: nothing to ask about, it is FlingPort itself that would
    press the keys. None: one with sites, or another author's, asks first (WidgetsPage.add)."""
    name = os.path.basename(path)
    start = W.bundled_start(path, "en" if F.LANG != "ru" else "ru")
    if not name.startswith(G.OWN) or not start or start.get("hosts") or lib.get(name) is not None:
        return None
    pkg = W.Package(W.read_package(path))
    return lib.install(pkg, list(pkg.permissions), [], start)


def fill_add(cards, m: QMenu) -> None:
    for u in offers(cards):
        m.addAction(U.unit_title(u), lambda u=u: add(cards, u))
    if not m.isEmpty():
        m.addSeparator()
    m.addAction("Все мини-приложения…", cards.settings_page)
