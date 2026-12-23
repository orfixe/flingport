# SPDX-License-Identifier: MIT
"""The first run (fling_welcome): shown once, skipping is remembered, the guide over the panel walks
its steps; and the corner's button for the second window (SidePill): open, hidden, the dot."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QRect  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_welcome as W  # noqa: E402

F = M.F
TV = {"name": "Demo", "ip": "192.0.2.20", "kind": "androidtv"}


class Once(unittest.TestCase):
    def test_only_a_fresh_profile(self):
        self.assertTrue(W.needed({}))
        self.assertFalse(W.needed({"devices": [TV]}))               # updated from an older version
        self.assertFalse(W.needed({"device": TV}))
        self.assertFalse(W.needed({"first_run_done": True}))
        self.assertFalse(W.needed({"welcome_done": "0.13.2"}))      # saw the old welcome

    def test_skip_at_the_welcome_is_remembered(self):
        c = W.after_welcome({}, {"lang": "en", "skipped": True}, "0.13.3")
        self.assertEqual((c["lang"], c["first_run_done"], W.tour_pending(c), W.needed(c)), ("en", True, False, False))

    def test_start_leaves_the_guide_pending(self):
        c = W.after_welcome({}, {"lang": "ru", "skipped": False}, "0.13.3")
        self.assertTrue(W.tour_pending(c))
        self.assertFalse(W.needed(c))
        c["first_run_done"] = True
        self.assertFalse(W.tour_pending(c))


class Guide(M.PanelTest):
    def setUp(self):
        super().setUp()
        self.saved = []
        for p in (mock.patch.object(F, "save_conf", lambda conf: self.saved.append(dict(conf))),
                  mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(0, 0, 1707, 1019))):
            p.start()
            self.addCleanup(p.stop)
        W.F = F
        s = self.panel.state
        s.catt_ok = True
        s.conf.pop("compact", None)
        s.conf.pop("first_run_done", None)
        s.check_online = lambda *a, **k: None
        s.atv.connect = lambda *a, **k: None
        self.ws.append(self.panel.side)

    def coach(self):
        c = W.start_tour(F, self.panel)
        self.ws.append(c)
        QTest.qWait(200)
        return c

    def test_skip_ends_it_for_good(self):
        s = self.panel.state
        s.device = None
        c = self.coach()
        self.assertEqual(c.step, "tv")
        self.assertTrue(W.tour_pending(s.conf))                     # quit now: it goes on next time
        c.skip_all()
        self.assertEqual(c.ended, "skipped")
        self.assertTrue(s.conf["first_run_done"])
        self.assertFalse(W.tour_pending(s.conf))
        self.assertTrue(self.saved[-1]["first_run_done"])

    def test_a_chosen_tv_and_pairing_move_on_by_themselves(self):
        s = self.panel.state
        s.device = None
        c = self.coach()
        self.assertEqual(c.plan[:2], ["tv", "pair"])
        s.devices = [dict(TV)]
        s.select_device(dict(TV))
        s.changed.emit()
        QTest.qWait(F.WINDOW_MS + 250)
        self.assertEqual(c.step, "pair")
        with mock.patch.object(F.State, "tv_paired", property(lambda self: True)):
            s.changed.emit()
            self.assertEqual(c.step, "remote")
        c.skip_all()

    def test_the_tour_rings_and_dims_each_part(self):
        s = self.panel.state
        s.devices = [dict(TV)]
        s.select_device(dict(TV))
        with mock.patch.object(F.State, "tv_paired", property(lambda self: True)):
            self.panel.sync()
            c = self.coach()
            self.assertEqual(c.plan, list(W.TOUR))                  # nothing to choose or pair
            seen = []
            for key in W.TOUR:
                self.assertEqual(c.step, key)
                c.follow()
                seen.append((c.count.text(), c.spot.dim, c.spot.isVisible()))
                if key == "side":
                    self.assertEqual(c.spot.targets, [self.panel.corner.side])
                c.act()
            self.assertEqual(seen, [(f"{i} / 3", True, True) for i in (1, 2, 3)])
            self.assertEqual(c.ended, "done")
            self.assertTrue(s.conf["first_run_done"])

    def test_hides_with_the_panel(self):
        self.panel.state.device = None
        c = self.coach()
        self.assertTrue(c.isVisible())
        self.panel.hide()
        c.follow()
        self.assertFalse(c.isVisible())
        c.skip_all()

    def test_help_runs_it_again(self):
        s = self.panel.state
        s.conf["first_run_done"] = True
        s.device = None
        F.PANEL[:] = [self.panel]
        self.addCleanup(F.PANEL.clear)
        h = F.HelpWindow()
        self.ws.append(h)
        h.show()
        h.tour.click()
        QTest.qWait(200)                                            # the panel's reveal (80 ms) has run
        self.assertFalse(h.isVisible())                             # put away: the guide is over the panel
        c = self.panel._coach
        self.ws.append(c)
        self.assertIsNone(c.ended)
        self.assertTrue(self.panel.isVisible())
        c.skip_all()


class Pill(M.PanelTest):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(0, 0, 1707, 1019))):
            p.start()
            self.addCleanup(p.stop)
        self.panel.state.catt_ok = True
        self.panel.state.conf.pop("compact", None)
        self.ws.append(self.panel.side)
        self.panel.sync()

    def test_on_off_and_the_dot(self):
        p, b = self.panel, self.panel.corner.side
        self.os = False                                             # animations off
        self._open()
        self.assertEqual((b.on, b.badge), (True, False))
        open_bg = b.colors()[0]
        p.show_side(False)
        self.assertEqual((b.on, b.badge), (False, False))
        self.assertNotEqual(b.colors()[0], open_bg)
        self.assertAlmostEqual(b.colors()[0].alphaF(), 0.13, places=2)
        with mock.patch.object(type(p.state), "panel", property(lambda s: "casting")):
            p.sync()
            self.assertEqual((b.on, b.badge), (False, True))
            self.assertAlmostEqual(b.colors()[0].alphaF(), 0.26, places=2)
            self.assertEqual(b._pulse.v, 1.0)                       # motion off: the pulse is over at once
            p.show_side(True)
            self.assertEqual((b.on, b.badge), (True, False))        # open: what plays is in sight

    def test_pulses_once_when_it_lights(self):
        b = self.panel.corner.side
        self.os = True
        b.set_state(False, True)
        self.assertLess(b._pulse.v, 1.0)
        QTest.qWait(2 * F.WINDOW_MS + 150)
        self.assertEqual(b._pulse.v, 1.0)
        b.set_state(False, True)                                    # the same again: no second pulse
        self.assertEqual(b._pulse.v, 1.0)

    def test_the_top_row_fits_every_panel_width(self):
        p = self.panel
        self._open()
        c = p.corner
        for size in "sml":
            p.apply_layout({**LY.preset("classic"), "keys": size})
            p.place()
            QTest.qWait(50)
            own = c.side.look == c.side.ROW                         # its word needs a row of its own
            row = [c.tabs, c.menu] if own else [c.tabs, c.side, c.menu]
            self.assertEqual({(w.y(), w.height()) for w in row}, {(c.tabs.y(), F.SEG_H)}, size)      # one line, one height
            self.assertEqual(c.width() - c.menu.geometry().right() - 1, c.tabs.x(), size)            # the same edge on both sides
            for a, b in zip(row, row[1:]):
                self.assertLessEqual(a.geometry().right(), b.geometry().left(), (size, a, b))
            self.assertLessEqual(c.menu.geometry().right(), c.width(), size)
            # the word is always there, and whole (whole texts with the real fonts: test_text_fits)
            self.assertGreaterEqual(c.side.width(), c.side.width_as(c.side.look), size)
            if own:
                self.assertGreater(c.side.y(), c.tabs.geometry().bottom())
                self.assertLessEqual(c.side.geometry().bottom(), c.height())

    def test_the_second_window_s_word_in_long_languages(self):
        p = self.panel
        self._open()
        c, looks = p.corner, set()
        for word in ("Cast", "Casting", "Übertragung"):
            with mock.patch.object(type(c.side), "text_now", lambda b, w=word: w):
                for size in "sml":
                    p.apply_layout({**LY.preset("classic"), "keys": size})
                    p.place()
                    QTest.qWait(30)
                    looks.add(c.side.look)
                    self.assertGreaterEqual(c.side.width(), c.side.width_as(c.side.look), (word, size))
                    if c.side.look != c.side.ROW:
                        self.assertGreater(c.side.x(), c.tabs.geometry().right(), (word, size))
                        self.assertLessEqual(c.side.geometry().right(), c.menu.x(), (word, size))
        self.assertIn(c.side.FULL, looks)
        # a word too wide for the corner gets a row of its own; how long that is depends on the system's font
        word = "Übertragung"
        while c.side.look != c.side.ROW and len(word) < 60:
            word += "sch"
            with mock.patch.object(type(c.side), "text_now", lambda b: word):
                p.apply_layout({**LY.preset("classic"), "keys": "s"})
                p.place()
                QTest.qWait(30)
        self.assertEqual(c.side.look, c.side.ROW)
        self.assertGreaterEqual(c.side.y(), c.tabs.geometry().bottom(), word)


if __name__ == "__main__":
    unittest.main()
