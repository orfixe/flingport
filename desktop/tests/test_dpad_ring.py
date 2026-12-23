# SPDX-License-Identifier: MIT
"""The d-pad as one ring: each quarter of the ring is its arrow (90° sectors, OK in the middle),
the quarter under the mouse lights up, the one pressed (mouse or keyboard) takes the accent, and
the ring is drawn in every key look and shape, both themes, at every interface scale and with
animations off. Run: python -m unittest discover -s desktop/tests"""
import math
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QHelpEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_layout as LY  # noqa: E402

F, APP, MO = M.F, M.APP, M.MO


class QuarterMath(unittest.TestCase):
    def test_sectors(self):
        q = F.ring_quarter
        self.assertEqual(q(0, -50, 20), "up")
        self.assertEqual(q(0, 50, 20), "down")
        self.assertEqual(q(-50, 0, 20), "left")
        self.assertEqual(q(50, 0, 20), "right")
        # 10° either side of a diagonal: the quarter whose axis is nearer
        for deg, want in ((-80, "up"), (-100, "up"), (-125, "up"), (-55, "up"), (-35, "right"), (35, "right"),
                          (55, "down"), (125, "down"), (145, "left"), (-145, "left"), (170, "left")):
            t = math.radians(deg)
            self.assertEqual(q(60 * math.cos(t), 60 * math.sin(t), 20), want, deg)

    def test_ok_and_rim(self):
        q = F.ring_quarter
        self.assertIsNone(q(0, -19, 20))                 # inside OK
        self.assertIsNone(q(0, 0, 20))
        self.assertEqual(q(0, -20, 20), "up")            # its edge is the arrow's
        self.assertIsNone(q(0, -71, 20, 70))             # past the rim
        self.assertEqual(q(0, -70, 20, 70), "up")

    def test_every_direction_is_one_quarter(self):
        seen = {}
        for i in range(360):
            t = math.radians(i + 0.5)
            seen.setdefault(F.ring_quarter(50 * math.cos(t), 50 * math.sin(t), 10), []).append(i)
        self.assertEqual(set(seen), {"up", "down", "left", "right"})
        self.assertTrue(all(len(v) == 90 for v in seen.values()), {k: len(v) for k, v in seen.items()})

    def test_rim_follows_the_shape(self):
        r = F.rim_radius
        self.assertAlmostEqual(r("round", 37, 70), 70)
        self.assertAlmostEqual(r("square", 0, 70), 70)
        self.assertAlmostEqual(r("squircle", 90, 70), 70)
        self.assertAlmostEqual(r("squircle", 45, 70), 70 / 0.5 ** 0.25, places=4)
        k, rad = 70 * 0.72, 70 * 0.28                 # the square's rounded corner
        self.assertAlmostEqual(r("square", 45, 70), math.hypot(k, k) + rad, places=4)
        self.assertAlmostEqual(r("square", 20, 70), 70 / math.cos(math.radians(20)), places=4)

    def test_a_sector_runs_along_both_edges(self):
        for shape in ("round", "squircle", "square"):
            for ang in (-90, 0, 90, 180):
                steps = F.ring_sector(shape, ang, 70, 22, 2.5, corner=3)
                lines = [s for s in steps if s[0] == "L"]
                self.assertGreater(len(lines), 60)
                outer = inner = 0
                for _, x, y in lines:
                    a = math.degrees(math.atan2(y, x))
                    d = math.hypot(x, y)
                    off = (a - ang + 180) % 360 - 180
                    self.assertLessEqual(abs(off), 45 - 2.5 + 1e-6, (shape, ang, a))
                    if abs(abs(off) - (45 - 2.5)) < 1e-6:
                        continue                                  # on a side: from one edge to the other
                    if abs(d - (F.rim_radius(shape, a, 70) - 2.5)) < 1e-6:
                        outer += 1
                    elif abs(d - (F.rim_radius(shape, a, 22) + 2.5)) < 1e-6:
                        inner += 1
                    else:
                        self.fail((shape, ang, x, y))
                self.assertGreater(outer, 30)
                self.assertGreater(inner, 30)
                self.assertEqual(sum(1 for s in steps if s[0] == "Q"), 4)     # four rounded corners


class RingTest(M.Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.pad, self.keys = F.build_dpad(lambda n: (lambda: self.sent.append(n)))
        self.ws.append(self.pad)
        self.ring = self.pad.findChild(F.DPadRing)
        self.addCleanup(lambda: setattr(F.T, "key_style", "tonal"))
        self.addCleanup(lambda: setattr(F.T, "key_shape", "round"))

    def at(self, deg, frac=0.7):
        c = self.ring.width() / 2
        t = math.radians(deg)
        return QPoint(round(c + frac * c * math.cos(t)), round(c + frac * c * math.sin(t)))

    def test_a_click_anywhere_in_a_quarter_is_its_arrow(self):
        self.show(self.pad)
        for deg, want in ((-90, "up"), (-60, "up"), (-125, "up"), (0, "right"), (35, "right"),
                          (90, "down"), (130, "down"), (180, "left"), (-150, "left")):
            self.sent.clear()
            QTest.mouseClick(self.ring, Qt.MouseButton.LeftButton, pos=self.at(deg))
            self.assertEqual(self.sent, [want], deg)

    def test_ok_in_the_middle_and_nothing_past_the_rim(self):
        self.show(self.pad)
        c = self.ring.width() // 2
        self.assertIs(self.ring.childAt(c, c), self.keys["ok"])
        self.assertIsNone(self.ring._sector(QPointF(c, c)))      # the ring leaves the middle to OK
        QTest.mouseClick(self.keys["ok"], Qt.MouseButton.LeftButton)
        self.assertEqual(self.sent, ["ok"])
        self.sent.clear()
        QTest.mouseClick(self.ring, Qt.MouseButton.LeftButton, pos=QPoint(3, 3))   # a round ring's corner
        self.assertEqual(self.sent, [])

    def test_a_square_ring_takes_its_corners(self):
        F.T.key_shape = "square"
        self.show(self.pad)
        QTest.mouseClick(self.ring, Qt.MouseButton.LeftButton, pos=QPoint(self.ring.width() - 6, 8))
        self.assertEqual(len(self.sent), 1)
        self.assertIn(self.sent[0], ("up", "right"))

    def test_the_arrows_are_drawn_by_the_ring(self):
        for n in ("up", "down", "left", "right"):
            b = self.keys[n]
            self.assertIs(b.parent(), self.ring)
            self.assertTrue(b.on_ring)
            self.assertTrue(b.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
            self.assertTrue(b.toolTip())
        self.assertFalse(self.keys["ok"].on_ring)

    def point(self, deg, want):
        """The pointer over a quarter. With X11 it is the real one: the window has to be up, the news comes later."""
        for i in range(20):
            QTest.mouseMove(self.ring, self.at(deg + i % 2))
            if self.ring._hover == want:
                break
            QTest.qWait(50)

    def test_hover_lights_a_quarter(self):
        MO.set_mode("off")                                    # no easing: the state at once
        self.show(self.pad)
        rest = self.ring.quarter_colors("right")
        self.point(0, "right")
        self.assertEqual(self.ring._hover, "right")
        fill, ink = self.ring.quarter_colors("right")
        self.assertAlmostEqual(fill.alphaF(), 0.07, places=2)
        self.assertNotEqual(ink.rgba(), rest[1].rgba())
        self.assertEqual(self.ring.quarter_colors("up")[0].alpha(), 0)
        self.point(-90, "up")
        self.assertEqual(self.ring._hover, "up")
        self.assertEqual(self.ring.quarter_colors("right")[0].alpha(), 0)
        self.ring.leaveEvent(QEvent(QEvent.Type.Leave))
        self.assertIsNone(self.ring._hover)

    def test_press_takes_the_accent_and_lets_go(self):
        MO.set_mode("off")
        self.show(self.pad)
        QTest.mousePress(self.ring, Qt.MouseButton.LeftButton, pos=self.at(90))
        fill, ink = self.ring.quarter_colors("down")
        self.assertEqual(fill.rgb(), F.T.accent.rgb())
        self.assertAlmostEqual(fill.alphaF(), 0.28, places=2)
        self.assertEqual(ink.rgb(), F.T.primary.rgb())
        QTest.mouseRelease(self.ring, Qt.MouseButton.LeftButton, pos=self.at(90))
        self.assertEqual(self.ring.quarter_colors("down")[0].alpha(), 0)

    def test_the_keyboard_lights_its_quarter(self):
        MO.set_mode("off")
        self.show(self.pad)
        self.keys["left"].setDown(True)                       # what the panel's _flash does
        self.assertGreater(self.ring.quarter_colors("left")[0].alpha(), 0)
        self.keys["left"].setDown(False)
        self.assertEqual(self.ring.quarter_colors("left")[0].alpha(), 0)

    def test_high_contrast_presses_in_solid(self):
        MO.set_mode("off")
        F.T.key_style = "contrast"
        self.show(self.pad)
        self.keys["up"].setDown(True)
        fill, ink = self.ring.quarter_colors("up")
        self.assertEqual((fill.rgba(), ink.rgba()), (F.T.fg.rgba(), F.T.bg.rgba()))
        self.keys["up"].setDown(False)

    def test_tooltip_per_quarter(self):
        self.show(self.pad)
        shown = []
        with mock.patch("PyQt6.QtWidgets.QToolTip.showText", lambda pos, text, w=None, *a: shown.append(text)):
            for deg, n in ((-90, "up"), (0, "right"), (90, "down"), (180, "left")):
                p = self.at(deg)
                self.ring.event(QHelpEvent(QEvent.Type.ToolTip, p, self.ring.mapToGlobal(p)))
                self.assertEqual(shown[-1], self.keys[n].toolTip())

    def test_quarters_leave_a_gap(self):
        q = self.ring.quarter_path("up")
        c = self.ring.width() / 2
        r = c * 0.7
        on_axis = QPointF(c, c - r)
        t = math.radians(-45)                                 # the diagonal between up and right
        diag = QPointF(c + r * math.cos(t), c + r * math.sin(t))
        t = math.radians(-45 - 2.5 - 1)                        # just inside "up"
        inside = QPointF(c + r * math.cos(t), c + r * math.sin(t))
        self.assertTrue(q.contains(on_axis))
        self.assertTrue(q.contains(inside))
        self.assertFalse(q.contains(diag))
        self.assertFalse(q.contains(QPointF(c, c)))           # OK is not in it
        self.assertTrue(q.contains(QPointF(c, 3.5)))           # its outer edge is the rim, 2.5 px in
        self.assertFalse(q.contains(QPointF(c, 1.5)))
        ok = self.ring._ok_r
        self.assertTrue(q.contains(QPointF(c, c - ok - 4)))   # and it hugs OK
        self.assertFalse(q.contains(QPointF(c, c - ok - 1)))
        t = math.radians(-90 + 40)                            # near its end, still out to the rim
        self.assertTrue(q.contains(QPointF(c + (c - 4) * math.cos(t), c + (c - 4) * math.sin(t))))

    def test_every_look_shape_scale_and_state_draws(self):
        for motion in ("on", "off"):
            MO.set_mode(motion)
            for theme in ("dark", "light"):
                F.T = T = F.Theme(APP, {"theme": theme})
                for st in LY.STYLES:
                    for sh in LY.SHAPES:
                        T.key_style, T.key_shape = st, sh
                        for k in (0.85, 1.0, 1.5, 2.0):
                            self.ring.set_scale(k)
                            self.assertEqual(self.ring.width(), round(140 * k))
                            self.ring._set_hover("right")
                            self.keys["down"].setDown(True)
                            self.assertFalse(self.ring.grab().isNull(), (motion, theme, st, sh, k))
                            self.keys["down"].setDown(False)
                            self.ring._set_hover(None)
                            for n in ("up", "down", "left", "right"):
                                self.assertFalse(self.ring.quarter_path(n).isEmpty(), (st, sh, k, n))

    def test_chevrons_readable_at_rest(self):
        import test_key_styles as KS
        for theme in ("dark", "light"):
            F.T = T = F.Theme(APP, {"theme": theme})
            for st in LY.STYLES:
                T.key_style = st
                _, ink = self.ring.quarter_colors("up")
                bg = T.surface1 if st in ("tonal", "filled") else T.bg
                self.assertGreaterEqual(KS.contrast(KS.over(ink, bg), bg), 3.0, (theme, st))


if __name__ == "__main__":
    unittest.main()
