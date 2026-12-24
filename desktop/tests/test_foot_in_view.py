# SPDX-License-Identifier: MIT
"""The panel's last row (the TV's name, Connection, Theme, Settings) stays in view on a screen the
full view is taller than: it stands under what scrolls there, and goes back when it all fits."""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_mini as T  # noqa: E402
from PyQt6.QtCore import QPoint, QRect  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_studio as ST  # noqa: E402
import fling_widgets as W  # noqa: E402

F = T.F


class Foot(T.Mini):
    for _n in [n for n in dir(T.Mini) if n.startswith("test_")]:     # Mini's own run in test_mini
        locals()[_n] = None
    del _n

    def setUp(self):
        shutil.rmtree(W.ROOT, ignore_errors=True)
        W.start_set()                                    # FlingPort's first set: the tiles, "Browser", the row under them
        super().setUp()
        self.st.conf.update(compact=False, side_window=True)
        self.status = {}

    def at(self, w, h, **kw):
        p = self.panel
        self.geo = QRect(0, 0, w, h)
        for k, v in kw.items():
            setattr(self, k, v)
        self.status = dict(T.Mini.status) if self.playing else {}
        self.st.changed.emit()
        p.sync()
        p.hide()
        self._open()
        QTest.qWait(250)
        return p

    def last_row(self):
        p = self.panel
        return {name: not w.visibleRegion().isEmpty()
                and 0 <= w.mapTo(p, QPoint(0, 0)).y() and w.mapTo(p, QPoint(0, 0)).y() + w.height() <= p.height()
                for name, w in (("name", p.dev_name), ("link", p.foot_link), ("theme", p.foot_theme), ("gear", p.foot_gear))}

    def test_low_screen_one_column_keeps_the_last_row_in_view(self):
        for h in (600, 728):
            for playing in (False, True):
                with self.subTest(h=h, playing=playing):
                    p = self.at(600, h, playing=playing)
                    self.assertEqual(p._side, "off")
                    self.assertLessEqual(p.height(), h - 16)
                    self.assertGreater(p.scroll.verticalScrollBar().maximum(), 0, "the body is taller than this screen")
                    self.assertEqual(self.last_row(), dict(name=True, link=True, theme=True, gear=True))
                    self.assertTrue(p.foot_link.px, "the words under the icons, as in a panel that fits")
                    # nothing of 1.1.0 is taken away for it: the tiles, "Browser" and the row under the cards
                    for w in (p.deck.acts, p.deck.low, p.widgets):
                        self.assertFalse(w.isHidden())
                    # and the row is not said twice
                    self.assertIs(p.foot.parentWidget(), p.foot_dock)
                    self.assertEqual(p.scroll.height() + p.foot_dock.height() + 2, p.height())

    def test_row_goes_back_when_it_all_fits(self):
        p = self.at(600, 2000)
        at = p._body_l.indexOf(p.foot)
        whole = p.height()
        self.assertIs(p.foot.parentWidget(), p.body)
        self.assertTrue(p.foot_dock.isHidden())
        self.at(600, 600)
        self.assertIs(p.foot.parentWidget(), p.foot_dock)
        self.at(600, 2000)
        self.assertIs(p.foot.parentWidget(), p.body)
        self.assertTrue(p.foot_dock.isHidden())
        self.assertEqual((p._body_l.indexOf(p.foot_sep), p._body_l.indexOf(p.foot)), (at - 1, at))
        self.assertEqual(p.height(), whole)
        self.assertEqual(self.last_row(), dict(name=True, link=True, theme=True, gear=True))

    def test_two_columns_on_a_low_screen(self):
        p = self.at(1366, 500)
        self.assertEqual(p._side, "open")
        self.assertLessEqual(p.height(), 500 - 16)
        self.assertEqual(self.last_row(), dict(name=True, link=True, theme=True, gear=True))

    def test_compact_and_studio_take_the_row_back(self):
        p = self.at(600, 600)
        self.assertIs(p.foot.parentWidget(), p.foot_dock)
        self.st.conf["compact"] = True
        p.sync()
        QTest.qWait(250)
        self.assertIs(p.foot.parentWidget(), p.body)
        self.assertTrue(p.foot_dock.isHidden())
        self.assertFalse(p.mini.tools.visibleRegion().isEmpty())
        self.st.conf["compact"] = False
        p.sync()
        QTest.qWait(250)
        self.assertIs(p.foot.parentWidget(), p.foot_dock)
        ST.choose(p, "studio", show=True)
        self.addCleanup(lambda: ST.holds(p) and ST.choose(p, "standard"))
        QTest.qWait(100)
        self.assertIs(p.foot.parentWidget(), p.body)
        self.assertFalse(p.foot.isHidden())


if __name__ == "__main__":
    unittest.main()
