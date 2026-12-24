# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The panel without a mouse, names for a screen reader, and room to miss (Reach).

The panel's keys drive the TV, so its buttons take no focus by themselves. Tab (Shift+Tab) walks
through them: the ring shows where, Enter or Space presses, ← / → move a slider, Esc leaves. Every
other key goes on to the TV. "Only the remote's keys" leaves Tab to the program behind the panel.

An icon has its name in the tooltip only, and a screen reader doesn't read that as a name."""
from __future__ import annotations

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (QAbstractButton, QAbstractSlider, QAbstractSpinBox, QApplication, QComboBox, QKeySequenceEdit,
                             QLineEdit, QMenu, QPlainTextEdit, QScrollBar, QTextEdit, QToolButton, QWidget)

import fling_cardmenu as CM
import fling_widgetkeys as WK

F = None                        # the fling_app module, set by it

ROW = 12                        # px: centres this close stand in one row
STEP = 0.05                     # of a slider's length, one press of an arrow
TARGET = 32                     # px: a click this near to a smaller control is its click
VK = {0x09: Qt.Key.Key_Tab, 0x0D: Qt.Key.Key_Return, 0x20: Qt.Key.Key_Space, 0x1B: Qt.Key.Key_Escape,
      0x25: Qt.Key.Key_Left, 0x27: Qt.Key.Key_Right,
      0x26: Qt.Key.Key_Up, 0x28: Qt.Key.Key_Down, 0x24: Qt.Key.Key_Home, 0x23: Qt.Key.Key_End, 0x5D: Qt.Key.Key_Menu, 0x79: Qt.Key.Key_F10}


def name_from_tip(w) -> None:
    """The tooltip changed: it is the name too, unless the control has words or a name of its own."""
    if not isinstance(w, QAbstractButton) or w.text():
        return
    if w.accessibleName() and w.accessibleName() != w.property("tipName"):
        return
    name = w.toolTip().split("\n")[0].split("  (")[0].strip()          # "Up  (↑ / W)": without the keys
    w.setProperty("tipName", name)
    w.setAccessibleName(name)


def typing(w) -> bool:
    """The keyboard is `w`'s own: a field of any kind, or a list that opens. No key pressed there is the TV's."""
    return isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox, QKeySequenceEdit))


def elsewhere(panel) -> bool:
    """Another window of FlingPort has the keyboard: its fields, its lists, its own shortcuts."""
    w = QApplication.activeWindow()
    return w is not None and w not in (panel, panel.side) and not isinstance(w, QMenu)


# ordinary windows that Esc closes, as their ✕ does. Not the scene editor: a scene half made would go
ESC_CLOSES = {"SettingsWindow", "SetupWindow", "HelpWindow", "AdbConsole", "GroupWindow", "ClimateWindow",
              "ToolsWindow", "TvTweaksWindow"}


def escape(w) -> bool:
    """Esc nobody in the window `w` wanted (it comes up to the window last): out of the field first,
    then the window goes. In the panel's place it is the panel's."""
    if not isinstance(w, QWidget) or not w.isWindow() or type(w).__name__ not in ESC_CLOSES | {"SceneEditor"}:
        return False
    f = QApplication.focusWidget()
    if typing(f) and f.window() is w:
        w.setFocus(Qt.FocusReason.OtherFocusReason)
        return True
    if type(w).__name__ == "SceneEditor":
        return False
    w.close()
    return True


def zone(w, root) -> QRect:
    """Where on `root` a click may be meant for `w`: itself, grown to TARGET px where it is smaller."""
    r = QRect(w.mapTo(root, QPoint(0, 0)), w.size())
    dx, dy = max(0, (TARGET + 1 - w.width()) // 2), max(0, (TARGET + 1 - w.height()) // 2)
    return r.adjusted(-dx, -dy, dx, dy)


def near(root, at: QPoint):
    """The control whose click this is: `at` fell on the empty place between `root`'s controls. Of two
    that near, the nearer one; so no two have the same place."""
    best = None
    for w in (*root.findChildren(QAbstractButton), *root.findChildren(QAbstractSlider)):
        if isinstance(w, QScrollBar) or not w.isVisible() or w.window() is not root.window() or getattr(w, "on_ring", False):
            continue
        z = zone(w, root)
        if not z.contains(at):
            continue
        r = QRect(w.mapTo(root, QPoint(0, 0)), w.size())
        dx = max(r.left() - at.x(), 0, at.x() - r.right())
        dy = max(r.top() - at.y(), 0, at.y() - r.bottom())
        if best is None or dx * dx + dy * dy < best[0]:
            best = dx * dx + dy * dy, w
    return best[1] if best else None


class Reach(QObject):
    """Small keys take the clicks beside them: the look stays compact, the target is TARGET px. The
    empty places of `root` hand their presses over here; a click on a control never does."""
    PRESS = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)

    def __init__(self, root):
        super().__init__(root)
        self.root, self.w, self.sending = root, None, False
        root.setProperty("reach", True)
        root.installEventFilter(self)

    def eventFilter(self, o, e):
        t = e.type()
        if self.sending:                         # a control that didn't want it: it comes back up here
            return t in self.PRESS or t in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
        if t in self.PRESS and e.button() == Qt.MouseButton.LeftButton:
            self.w = near(self.root, e.position().toPoint())
            if self.w is None:
                return False
            if self.w.isEnabled():
                self._send(e, t)
            e.accept()
            return True
        if self.w is None or t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
            return False
        if not sip.isdeleted(self.w) and self.w.isEnabled():
            self._send(e, t)
        if t == QEvent.Type.MouseButtonRelease:
            self.w = None
        return True

    def _send(self, e, t):
        """The same event for the control, at its nearest point: a release far away is a change of mind."""
        w = self.w
        at = QPointF(w.mapFrom(self.root, e.position().toPoint()))
        if zone(w, self.root).contains(e.position().toPoint()):
            at = QPointF(min(max(at.x(), 1), w.width() - 2), min(max(at.y(), 1), w.height() - 2))
        self.sending = True
        try:
            QApplication.sendEvent(w, QMouseEvent(t, at, e.globalPosition(), e.button(), e.buttons(), e.modifiers()))
        finally:
            self.sending = False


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
        for w in WK.views():                                     # a mini app's page is one stop; Tab goes on inside
            if w.window() is root:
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
    was = current(panel)
    if was is None and isinstance(QApplication.focusWidget(), QLineEdit):    # out of a field: on from its place
        was = QApplication.focusWidget()
    if WK.card_of(was) is not None:
        WK.tab(was, back, False, lambda more: _out(panel, was, back, more))
        return True
    return go(panel, back, was)


def _out(panel, was, back: bool, more: list) -> None:
    """The page has nothing more on this side. By now the person may be elsewhere."""
    if panel.isVisible() and current(panel) is was:
        go(panel, back, was)
        for b in more:
            step(panel, b)


def go(panel, back: bool, was) -> bool:
    """To the control after (before) `was`."""
    ring, all_ = _ring(), controls(panel)
    if ring is None or not all_:
        return False
    if was in all_:
        w = all_[(all_.index(was) + (-1 if back else 1)) % len(all_)]
    else:
        w = all_[-1 if back else 0]
    return put(panel, w, back)


def put(panel, w, back=False) -> bool:
    """The keyboard stands on `w`."""
    ring = _ring()
    if ring is None:
        return False
    if F.P.IS_WIN and not w.window().isActiveWindow():       # after a click on the tray it often isn't:
        F.P.force_foreground(int(w.window().winId()))        # a screen reader follows the active window
    area = panel.scroll if panel.isAncestorOf(w) else panel.side.scroll
    if area.isAncestorOf(w):
        area.ensureWidgetVisible(w, 0, 8)
    if WK.card_of(w) is not None:
        WK.stand(w)
        WK.tab(w, back, True, lambda more: _out(panel, w, back, more))
        return True
    w.setFocus(Qt.FocusReason.TabFocusReason)
    if not isinstance(w, QLineEdit):
        if isinstance(w, F.KeyButton):                       # the keys' own shape and size (Appearance)
            w.setProperty("ringRadius", F.key_radius(w.height()))
        ring.show(w)
    return True


def leave(panel) -> None:
    r = _ring()
    if r is not None:
        WK.off(r.on)
        r.hide()
    panel.setFocus(Qt.FocusReason.OtherFocusReason)


def _slide(w, right: bool) -> None:
    n = max(1, round((w.maximum() - w.minimum()) * STEP))
    w.setValue(w.value() + (n if right else -n))


def key(panel, k, shift=False, repeat=False) -> bool:
    """A key while the panel is open, before the TV gets it. True: it was for the panel itself."""
    if k == Qt.Key.Key_Escape and WK.leave_field():
        return True
    if panel._picking() or panel._view is not None:
        return False
    if panel._editing() and (WK.typing() or k not in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab)):
        return False
    if k in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
        return step(panel, shift or k == Qt.Key.Key_Backtab)
    w = current(panel)
    if w is None:
        return False
    if (k == Qt.Key.Key_Menu or shift and k == Qt.Key.Key_F10) and (card := CM.card_at(w)) is not None:
        if not repeat:
            CM.show(card)
        return True
    if WK.card_of(w) is not None:
        return WK.key(panel, w, k, repeat, leave)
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
