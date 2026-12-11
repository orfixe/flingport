# SPDX-License-Identifier: MIT
"""The panel's second column: what is cast and the widgets stand beside the remote, fold into a
strip, and go back under the remote when there is no widget or no room."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402

F = M.F


class Side(M.PanelTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(F, "save_conf", lambda conf: None)
        p.start()
        self.addCleanup(p.stop)
        self.any = False
        self.panel.widgets.any = lambda: self.any

    def home(self, w):
        return "side" if self.panel.side_body.isAncestorOf(w) else "body" if self.panel.body.isAncestorOf(w) else None

    def width(self):
        scr = self.panel.screen().availableGeometry()
        return self.panel._fit(scr).width()

    def test_no_widgets_one_column(self):
        p = self.panel
        p.sync()
        self.assertEqual(p._side, "off")
        self.assertEqual((self.home(p.b_cast), self.home(p.widgets)), ("body", "body"))
        self.assertEqual(self.width(), 342)

    def test_widgets_open_a_column_and_take_the_cast_card(self):
        p = self.panel
        self.any = True
        p.sync()
        self.assertEqual(p._side, "open")
        self.assertEqual((self.home(p.b_cast), self.home(p.widgets)), ("side", "side"))
        self.assertFalse(p.side.isHidden())
        self.assertEqual(self.width(), 342 + p.SIDE_W + 1)
        self.assertFalse(p.sep_remote.isVisibleTo(p))

    def test_fold_and_back(self):
        p = self.panel
        self.any = True
        p.sync()
        order = [p.flow_l.itemAt(i).widget() for i in range(p.flow_l.count())]
        p._fold_side(True)
        self.assertEqual(p._side, "folded")
        self.assertTrue(p.state.conf["widgets_folded"])
        self.assertEqual(self.home(p.b_cast), "side")       # it folds with the column, not back under the remote
        self.assertTrue(p.widgets.isHidden() and p.side.isHidden())
        self.assertFalse(p.side_tab.isHidden())
        self.assertEqual(self.width(), 342 + p.SIDE_TAB + 1)
        self.assertEqual([p.flow_l.itemAt(i).widget() for i in range(p.flow_l.count())], order)
        p._fold_side(False)
        self.assertEqual(p._side, "open")
        self.assertEqual([p.flow_l.itemAt(i).widget() for i in range(p.flow_l.count())], order)

    def test_folded_column_keeps_what_plays(self):
        p = self.panel
        self.any = True
        p.state.conf["widgets_folded"] = True
        p.sync()
        self.assertTrue(p.side_playing.isHidden())
        with mock.patch.object(type(p.state), "panel", property(lambda s: "casting")):
            p.sync()
            self.assertEqual(self.home(p.casting), "side")
            self.assertFalse(p.casting.isVisibleTo(p))
            self.assertFalse(p.side_playing.isHidden())
            p.apply_layout({**p.layout_now, "order": list(reversed(p.layout_now["order"]))})
            self.assertEqual(self.home(p.casting), "side")  # a new order of blocks doesn't bring it back
            p._fold_side(False)
            self.assertTrue(p.casting.isVisibleTo(p))
            self.any = False                                 # the last widget is gone: one column again
            p.sync()
            self.assertEqual(self.home(p.casting), "body")
            self.assertTrue(p.casting.isVisibleTo(p))

    def test_setup_and_views_close_the_column(self):
        p = self.panel
        self.any = True
        p.sync()
        p._widgets_show(False)
        self.assertEqual(p._side, "off")
        self.assertEqual(self.home(p.b_cast), "body")
        self.assertTrue(p.side.isHidden() and p.side_tab.isHidden())

    def test_a_narrow_screen_keeps_one_column(self):
        p = self.panel
        self.any = True
        geo = p.screen().availableGeometry()
        geo.setWidth(600)
        with mock.patch.object(type(p.screen()), "availableGeometry", lambda s: geo):
            p._widgets_show(True)
        self.assertEqual(p._side, "off")
        self.assertEqual(self.home(p.widgets), "body")


if __name__ == "__main__":
    unittest.main()
