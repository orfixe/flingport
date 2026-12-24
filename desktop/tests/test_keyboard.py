# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""FlingPort without a mouse: a key pressed in a field of any window stays there (a stand-in TV hears
nothing), Esc closes the nearest thing, Enter presses once, the focus comes back after a dialog.
Every window there is, field by field: tools/buttons_audit.py --keys.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_one_press import Bench, F, QEvent, QKeyEvent, QTest, Qt  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QComboBox, QDialog, QLineEdit, QPlainTextEdit, QPushButton,  # noqa: E402
                             QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

import test_card_keys as CK  # noqa: E402

K, M = Qt.Key, Qt.KeyboardModifier


def type_in(w, text):
    for ch in text:
        k = K.Key_Space if ch == " " else K(ord(ch.upper()))
        QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, k, M.NoModifier, ch))
        QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyRelease, k, M.NoModifier, ch))


class Window(QWidget):
    """An ordinary FlingPort window beside the panel."""

    def __init__(self, *fields):
        super().__init__(None, Qt.WindowType.Window)
        v = QVBoxLayout(self)
        for f in fields:
            v.addWidget(f)


class Bench(Bench):                                               # noqa: F811 - with the ring of the running app
    def setUp(self):
        super().setUp()
        F.install_focus_ring(QApplication.instance())


class Fields(Bench):
    def beside(self, *fields):
        w = Window(*fields)
        self.ws.append(w)
        w.show(); w.raise_(); w.activateWindow()
        fields[0].setFocus()
        QTest.qWait(60)
        return w

    def test_no_key_of_another_window_is_the_tvs(self):
        self.play()
        line, many, num, at, box = QLineEdit(), QPlainTextEdit(), QSpinBox(), QTimeEdit(), QComboBox()
        box.addItems(["wide", "wall"])
        self.beside(line, many, num, at, box)
        for f in (line, many, num, at, box):
            f.setFocus()
            QTest.qWait(10)
            with self.subTest(type(f).__name__):
                self.panel._grab_keys()                       # asked for by anything while the panel is open
                self.assertIsNone(QWidget.keyboardGrabber())
                self.assertFalse(self.panel._keyhook is not None and self.panel._keyhook.active)
                type_in(f, "wasdцфыв 12")
                for k, m in ((K.Key_Left, M.NoModifier), (K.Key_Up, M.NoModifier), (K.Key_Home, M.NoModifier),
                             (K.Key_Left, M.ControlModifier), (K.Key_Period, M.ControlModifier), (K.Key_Backspace, M.NoModifier)):
                    QTest.keyClick(f, k, m)
                self.assertEqual(self.sent, [])
        self.assertIn("цфыв", line.text())
        self.assertIn("цфыв", many.toPlainText())

    def test_the_grab_is_let_go_also_when_it_came_between_two_windows(self):
        self.panel.activateWindow()
        QTest.qWait(30)
        w = Window(QLineEdit())
        self.ws.append(w)
        w.show(); w.activateWindow()
        self.panel.grabKeyboard()                             # what a late _grab_keys did
        QTest.qWait(60)
        self.assertIsNone(QWidget.keyboardGrabber())

    def test_shortcuts_of_the_panel_rest_while_typing(self):
        self.play()
        p = self.panel
        p.type_edit.show(); p.type_edit.setFocus()
        QTest.qWait(20)
        self.sent.clear()
        with mock.patch.object(p.state, "cast_tab", lambda *a, **k: self.sent.append("tab")):
            for k, m in ((K.Key_Period, M.ControlModifier), (K.Key_C, M.ControlModifier | M.ShiftModifier),
                         (K.Key_Left, M.ControlModifier), (K.Key_Left, M.ShiftModifier)):
                QTest.keyClick(p.type_edit, k, m)
        self.assertEqual(self.sent, [])

    def test_every_kind_of_field_is_typing(self):
        for f in (QLineEdit(), QPlainTextEdit(), QSpinBox(), QTimeEdit(), QComboBox()):
            self.assertTrue(F.ACCESS.typing(f), type(f).__name__)
        for f in (None, QPushButton()):
            self.assertFalse(F.ACCESS.typing(f))


class PageWithField(CK.FakeView):
    """A mini app's page with a real text field in it: what is typed must arrive there."""

    def __init__(self, page):
        super().__init__(page)
        self.edit = QPlainTextEdit(self)

    def take_keys(self):
        super().take_keys()
        self.window().activateWindow()
        self.edit.setFocus()

    def give_keys(self):
        super().give_keys()
        self.edit.clearFocus()


class Cards(CK.CardKeys):
    """A text field inside a mini app, in the second window (Apps) and in Studio: real presses, a stand-in TV."""
    for _n in [n for n in dir(CK.CardKeys) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def setUp(self):
        x = mock.patch.object(CK, "FakeView", PageWithField)
        x.start()
        self.addCleanup(x.stop)
        super().setUp()

    def typed(self, win):
        p, card = self.panel, self.two
        p._keyhook = self.hook
        e = card.view.edit
        self.assertIs(e.window(), win)
        win.activateWindow()
        card.view.focus_ = True                                # a click into the field; the page says so
        e.setFocus()
        card.message('[1,"typing","{\\"on\\":true}"]')
        QTest.qWait(40)
        self.assertTrue(card.typing)
        self.assertFalse(self.hook.active)
        p._grab_keys()                                         # asked for by anything meanwhile
        self.assertIsNone(QWidget.keyboardGrabber())
        self.sent.clear()
        type_in(e, "wasdцфыв 12")
        for k in (K.Key_Left, K.Key_Right, K.Key_Up, K.Key_Down, K.Key_Home, K.Key_End, K.Key_Backspace, K.Key_Return):
            QTest.keyClick(e, k)
        self.assertTrue(e.toPlainText().endswith("wasdцфыв 1\n"))
        self.assertEqual(self.sent, [])
        return e

    def test_in_the_second_window(self):
        p = self.panel
        self.typed(self.two.view.window())
        self.press(CK.ESC)
        self.assertFalse(self.two.typing)
        self.assertTrue(p.isVisible())
        self.assertIsNot(QApplication.focusWidget(), self.two.view.edit)
        self.assertTrue(self.hook.active)
        self.press(CK.LEFT)                                    # out of the field: the remote's keys again
        self.assertEqual(self.sent, [("tv_key", F.KEY["left"])])

    def test_in_studio(self):
        p = self.panel
        for x in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(F.State, "refresh", lambda s, *a, **k: None),
                  mock.patch.object(F.State, "warm_keys", lambda s, *a, **k: None)):
            x.start()
            self.addCleanup(x.stop)
        F.ST.choose(p, "studio", show=True)
        w = p._studio
        self.two = self.cards.cards[CK.SLEEP]
        self.addCleanup(lambda: F.ST.choose(p, "standard"))
        QTest.qWait(80)
        e = self.typed(w)
        for x in (e, p.type_edit):
            x.show(); x.setFocus()
            with mock.patch.object(F.State, "_catt", lambda s, args, **k: self.sent.append(tuple(args))), \
                    mock.patch.object(F.State, "cast_tab", lambda s, *a, **k: self.sent.append("tab")):
                QTest.keyClick(x, K.Key_Period, M.ControlModifier)
                QTest.keyClick(x, K.Key_C, M.ControlModifier | M.ShiftModifier)
            self.assertEqual(self.sent, [], type(x).__name__)
        p._hide_type()
        e = self.typed(w)
        QTest.keyClick(e, K.Key_Escape)
        QTest.qWait(20)
        self.assertTrue(w.isVisible())
        self.assertIsNot(QApplication.focusWidget(), e)
        self.assertFalse(self.two.typing)
        QTest.keyClick(w, K.Key_Left)
        self.assertEqual(self.sent, [("tv_key", F.KEY["left"])])


class Escape(Bench):
    def test_the_nearest_thing_first(self):
        p = self.panel
        p._kb_help(True)
        self.assertTrue(p.kb_help.isVisibleTo(p))
        p._escape()
        self.assertFalse(p.kb_help.isVisibleTo(p))
        self.assertTrue(p.isVisible())
        p.grid_box.set_edit(True)
        p._escape()
        self.assertFalse(p.grid_box.edit)
        self.assertTrue(p.isVisible())
        with mock.patch.object(p, "tray_missing", lambda: False):
            p._escape()
        self.assertFalse(p.isVisible())

    def test_a_window_out_of_its_field_then_closed(self):
        w = F.HelpWindow()
        self.ws.append(w)
        e = QLineEdit(w)
        w.show(); w.activateWindow(); e.show(); e.setFocus()
        QTest.qWait(30)
        QTest.keyClick(e, K.Key_Escape)
        self.assertTrue(w.isVisible())
        self.assertIsNot(QApplication.focusWidget(), e)
        QTest.keyClick(w, K.Key_Escape)
        self.assertFalse(w.isVisible())


class Buttons(Bench):
    def bench(self):
        b, other = QPushButton("Do"), QPushButton("Other")
        for x in (b, other):
            x.setStyleSheet("border-radius:4px")
        w = Window(b, other)
        self.ws.append(w)
        w.show(); w.activateWindow()
        QTest.qWait(30)
        other.setFocus()
        b.setFocus(Qt.FocusReason.TabFocusReason)
        return w, b, QApplication.instance()._focus_ring

    def test_enter_presses_once(self):
        w, b, ring = self.bench()
        got = []
        b.clicked.connect(lambda: got.append(1))
        QTest.keyClick(b, K.Key_Return)
        self.assertEqual(got, [1])
        QApplication.sendEvent(b, QKeyEvent(QEvent.Type.KeyPress, K.Key_Return, M.NoModifier, "\r", True))
        self.assertEqual(got, [1])                            # held
        QTest.keyClick(b, K.Key_Space)
        self.assertEqual(got, [1, 1])
        self.assertEqual(self.sent, [])

    def test_the_ring_comes_back_after_a_dialog(self):
        w, b, ring = self.bench()
        self.assertIs(ring.on, b)
        d = QDialog(w)
        self.ws.append(d)
        QLineEdit(d)
        d.setModal(True); d.show(); d.activateWindow()
        QTest.qWait(40)
        self.assertIsNone(ring.on)
        d.reject(); w.activateWindow()
        QTest.qWait(40)
        self.assertIs(QApplication.focusWidget(), b)
        self.assertIs(ring.on, b)

    def test_tab_leaves_a_field_of_the_panel(self):
        p = self.panel
        p._show_type()
        QTest.qWait(30)
        self.assertIs(QApplication.focusWidget(), p.type_edit)
        self.assertTrue(F.ACCESS.key(p, K.Key_Tab))
        self.assertIsNot(QApplication.focusWidget(), p.type_edit)


if __name__ == "__main__":
    unittest.main()
