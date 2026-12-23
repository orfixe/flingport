# SPDX-License-Identifier: MIT
"""The panel without a mouse: Tab reaches every control, Enter presses it, and each has a name for a
screen reader. The TV's keys stay the TV's."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_mini as MINI  # noqa: E402
import test_motion as M  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QAbstractButton, QAbstractSlider, QScrollBar  # noqa: E402

import fling_access as A  # noqa: E402

F, APP = M.F, M.APP
Key = Qt.Key


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = mock.patch.object(F, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


def names(root):
    return [w for w in (*root.findChildren(QAbstractButton), *root.findChildren(QAbstractSlider))
            if not isinstance(w, QScrollBar) and w.isVisibleTo(root)
            and not (w.accessibleName() or isinstance(w, QAbstractButton) and w.text())]


class Reach(MINI.Mini):
    def setUp(self):
        F.install_focus_ring(APP)                            # before the panel, as main() does
        super().setUp()
        self.st.conf["compact"] = False
        self.keys = []
        for p in (mock.patch.object(F.State, "remote_ready", property(lambda s: True)),
                  mock.patch.object(F.State, "tv_key", lambda s, k: self.keys.append(k)),
                  mock.patch.object(F.P, "force_foreground", lambda h: True)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: F.install_focus_ring(APP).hide())
        self.st.changed.emit()
        self.panel.show()
        QTest.qWait(50)

    # the compact view's own tests are test_mini's
    for _n in [n for n in dir(MINI.Mini) if n.startswith("test_")]:
        locals()[_n] = None
    del _n

    def test_tab_goes_round(self):
        p = self.panel
        all_ = A.controls(p)
        self.assertGreater(len(all_), 10)
        seen = []
        for _ in all_:
            self.assertTrue(A.key(p, Key.Key_Tab))
            seen.append(A.current(p))
        self.assertEqual(seen, all_)
        A.key(p, Key.Key_Tab)
        self.assertIs(A.current(p), all_[0])
        A.key(p, Key.Key_Tab, shift=True)
        self.assertIs(A.current(p), all_[-1])
        A.key(p, Key.Key_Backtab)
        self.assertIs(A.current(p), all_[-2])

    def test_enter_presses_and_the_rest_is_the_tvs(self):
        p = self.panel
        up = p._dpad["up"]
        for _ in A.controls(p):
            A.key(p, Key.Key_Tab)
            if A.current(p) is up:
                break
        self.assertIs(A.current(p), up)
        self.assertTrue(A.key(p, Key.Key_Return))
        self.assertEqual(self.keys, [F.KEY["up"]])
        self.assertFalse(A.key(p, Key.Key_Left))             # on a button the arrows are the TV's
        self.assertTrue(A.key(p, Key.Key_Escape))            # leaves the buttons, the panel stays
        self.assertIsNone(A.current(p))
        self.assertFalse(A.key(p, Key.Key_Escape))
        self.assertFalse(A.key(p, Key.Key_Return))           # OK on the TV

    def test_the_keyboard_hook(self):
        p = self.panel
        p._hook_key(0x09, False, False)
        self.assertIs(A.current(p), A.controls(p)[0])
        p._hook_key(0x09, True, False)
        self.assertIs(A.current(p), A.controls(p)[-1])
        p._hook_key(0x1B, False, False)
        self.assertTrue(p.isVisible())
        p._hook_key(0x26, False, False)
        self.assertEqual(self.keys, [F.KEY["up"]])

    def test_slider(self):
        p = self.panel
        s = next((w for w in A.controls(p) if isinstance(w, QAbstractSlider)), None)
        self.assertIsNotNone(s)
        s.setValue(50)
        s.setFocus()
        APP._focus_ring.show(s)
        A.key(p, Key.Key_Right)
        self.assertEqual(s.value(), 55)
        A.key(p, Key.Key_Left); A.key(p, Key.Key_Left)
        self.assertEqual(s.value(), 45)

    def test_volume_keys_of_a_tv_that_tells_no_level(self):
        row = self.panel.vol_keys
        for b in (row.down, row.mute, row.up):
            with mock.patch.object(A, "current", lambda panel, b=b: b):
                self.assertTrue(A.key(self.panel, Key.Key_Return))
                self.assertFalse(A.key(self.panel, Key.Key_Right))      # the arrows stay the TV's
        self.assertEqual(self.keys, [F.KEY["vol_down"], F.KEY["mute"], F.KEY["vol_up"]])

    def test_names(self):
        for self.playing in (False, True):
            for compact in (False, True):
                self.st.conf["compact"] = compact
                self.st.changed.emit()
                QTest.qWait(20)
                for root in (self.panel, self.panel.side):
                    self.assertEqual([(type(w).__name__, w.toolTip()) for w in names(root)], [], (self.playing, compact))
        self.assertEqual(self.panel._dpad["up"].accessibleName(), F.tr("Вверх"))


class Names(M.Base):
    def setUp(self):
        super().setUp()
        F.install_focus_ring(APP)

    def test_from_the_tooltip(self):
        b = self.show(F.IconBtn("close", ""))
        b.setToolTip("Вверх  (↑ / W)")
        self.assertEqual(b.accessibleName(), "Вверх")
        b.setToolTip("Закрыть")
        self.assertEqual(b.accessibleName(), "Закрыть")
        b.setAccessibleName("own")
        b.setToolTip("Другое")
        self.assertEqual(b.accessibleName(), "own")
        t = self.show(F.small_button("Связать", lambda: None))
        t.setToolTip("Зачем")
        self.assertEqual(t.accessibleName(), "")             # its words are its name

    def test_settings_switch(self):
        r = self.show(M.S.toggle_row("Компактный вид", "Маленькая панель", False, lambda on: None))
        self.assertEqual((r.toggle.accessibleName(), r.toggle.accessibleDescription()),
                         (F.tr("Компактный вид"), F.tr("Маленькая панель")))


if __name__ == "__main__":
    unittest.main()
