# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel without a mouse, and names for a screen reader.

The panel's keys drive the TV, so its buttons take no focus by themselves. Tab (Shift+Tab) walks
through them: the ring shows where, Enter or Space presses, ← / → move a slider, Esc leaves. Every
other key goes on to the TV. "Only the remote's keys" leaves Tab to the program behind the panel.

An icon has its name in the tooltip only, and a screen reader doesn't read that as a name."""
from __future__ import annotations

from PyQt6 import sip
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QAbstractButton, QAbstractSlider, QApplication, QLineEdit, QScrollBar, QToolButton

F = None                        # the fling_app module, set by it

ROW = 12                        # px: centres this close stand in one row
STEP = 0.05                     # of a slider's length, one press of an arrow
VK = {0x09: Qt.Key.Key_Tab, 0x0D: Qt.Key.Key_Return, 0x20: Qt.Key.Key_Space, 0x1B: Qt.Key.Key_Escape,
      0x25: Qt.Key.Key_Left, 0x27: Qt.Key.Key_Right}


def name_from_tip(w) -> None:
    """The tooltip changed: it is the name too, unless the control has words or a name of its own."""
    if not isinstance(w, QAbstractButton) or w.text():
        return
    if w.accessibleName() and w.accessibleName() != w.property("tipName"):
        return
    name = w.toolTip().split("\n")[0].split("  (")[0].strip()          # "Up  (↑ / W)": without the keys
    w.setProperty("tipName", name)
    w.setAccessibleName(name)


def controls(panel) -> list:
    """What can be pressed on the panel and in its second window now, as the eye reads it."""
    out = []
    for i, root in enumerate((panel, panel.side)):
        if not root.isVisible():
            continue
        found = []
        for w in (*root.findChildren(QAbstractButton), *root.findChildren(QAbstractSlider), *root.findChildren(QLineEdit)):
            if isinstance(w, QScrollBar) or w.window() is not root or not w.isVisible() or not w.isEnabled():
                continue
            c = w.mapTo(root, QPoint(w.width() // 2, w.height() // 2))
            found.append((c.y(), c.x(), w))
        found.sort(key=lambda t: t[:2])
        row, y0 = 0, None
        for y, x, w in found:
            if y0 is None or y - y0 > ROW:
                row, y0 = row + 1, y
            out.append((i, row, x, w))
    out.sort(key=lambda t: t[:3])
    return [t[3] for t in out]


def _ring():
    return getattr(QApplication.instance(), "_focus_ring", None)


def current(panel):
    """The control Tab stands on: the one with the ring."""
    r = _ring()
    w = r.on if r is not None else None
    if w is None or sip.isdeleted(w) or not w.isVisible() or not panel._owns(w):
        return None
    return w


def step(panel, back: bool) -> bool:
    ring, all_ = _ring(), controls(panel)
    if ring is None or not all_:
        return False
    was = current(panel)
    if was in all_:
        w = all_[(all_.index(was) + (-1 if back else 1)) % len(all_)]
    else:
        w = all_[-1 if back else 0]
    if F.P.IS_WIN and not w.window().isActiveWindow():       # after a click on the tray it often isn't:
        F.P.force_foreground(int(w.window().winId()))        # a screen reader follows the active window
    area = panel.scroll if panel.isAncestorOf(w) else panel.side.scroll
    if area.isAncestorOf(w):
        area.ensureWidgetVisible(w, 0, 8)
    w.setFocus(Qt.FocusReason.TabFocusReason)
    if not isinstance(w, QLineEdit):
        if isinstance(w, F.KeyButton):                       # the keys' own shape and size (Appearance)
            w.setProperty("ringRadius", F.key_radius(w.height()))
        ring.show(w)
    return True


def leave(panel) -> None:
    r = _ring()
    if r is not None:
        r.hide()
    panel.setFocus(Qt.FocusReason.OtherFocusReason)


def _slide(w, right: bool) -> None:
    n = max(1, round((w.maximum() - w.minimum()) * STEP))
    w.setValue(w.value() + (n if right else -n))


def key(panel, k, shift=False, repeat=False) -> bool:
    """A key while the panel is open, before the TV gets it. True: it was for the panel itself."""
    if panel._picking() or panel._view is not None or panel._editing():
        return False
    if k in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
        return step(panel, shift or k == Qt.Key.Key_Backtab)
    w = current(panel)
    if w is None:
        return False
    if k == Qt.Key.Key_Escape:
        leave(panel)
        return True
    if isinstance(w, QAbstractSlider):
        if k in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            _slide(w, k == Qt.Key.Key_Right)
            return True
        return False
    if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
        if not repeat or w.autoRepeat():
            if isinstance(w, QToolButton) and w.menu() is not None:
                w.showMenu()
            else:
                w.click()
        return True
    return False


def hook_key(panel, vk: int, shift: bool, repeat: bool) -> bool:
    k = VK.get(vk)
    return k is not None and key(panel, k, shift, repeat)


def event_key(panel, e) -> bool:
    if e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                        | Qt.KeyboardModifier.MetaModifier):
        return False
    return key(panel, e.key(), bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier), e.isAutoRepeat())
