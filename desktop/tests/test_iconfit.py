# SPDX-License-Identifier: MIT
"""Line icons drawn optically bigger in the same box (fling_iconfit), never cut off.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QRectF  # noqa: E402
from PyQt6.QtGui import QColor, QPen  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_iconfit as FIT  # noqa: E402

APP = QApplication.instance() or QApplication([])


def box(frac, width=0.0):
    """A square outline `frac` of the box wide, about its middle."""
    def paint(p, n):
        p.setPen(QPen(QColor("black"), width * n) if width else QPen(QColor("black"), 1))
        m = n * (1 - frac) / 2
        p.drawRect(QRectF(m, m, n - 2 * m, n - 2 * m))
    return paint


class IconFit(unittest.TestCase):
    def test_reach(self):
        self.assertAlmostEqual(FIT.reach(box(0.5)), 0.5, delta=0.04)
        self.assertAlmostEqual(FIT.reach(box(1.0)), 1.0, delta=0.04)
        self.assertEqual(FIT.reach(lambda p, n: None), 0.0)

    def test_small_icons_grow_big_ones_stay(self):
        self.assertEqual(FIT.grow(("t", "small"), box(0.5)), FIT.GROW)
        self.assertEqual(FIT.grow(("t", "full"), box(1.0)), 1.0)
        k = FIT.grow(("t", "near"), box(0.9))
        self.assertTrue(1.0 < k < FIT.GROW)
        self.assertLessEqual(k * FIT.reach(box(0.9)), 1.0 + 1e-6)     # grown to the edge, not past it

    def test_worked_out_once(self):
        calls = []
        FIT.grow(("t", "once"), lambda p, n: calls.append(n))
        FIT.grow(("t", "once"), lambda p, n: calls.append(n))
        self.assertEqual(len(calls), 1)

    def test_glyphs_stay_in_their_box(self):
        import fling_app as F
        F.T = F.Theme(APP, {})
        for name in ("home", "back", "help", "clip", "power", "spk_minus", "keyboard", "up", "android", "close"):
            k = FIT._K.get(("glyph", name, 1.7)) or (F.glyph(name, 16), FIT._K[("glyph", name, 1.7)])[1]
            self.assertGreaterEqual(k, 1.0, name)
            self.assertLessEqual(k, FIT.GROW, name)
            ic = F.glyph(name, 16)
            self.assertFalse(ic.isNull())
        import fling_settings as S
        S.F = F
        self.assertGreater(FIT.grow(("settings", "gear", 1.6),
                                    lambda p, n: S._paint_icon(p, "gear", QRectF(0, 0, n, n), QColor("black"))), 1.0)


if __name__ == "__main__":
    unittest.main()
