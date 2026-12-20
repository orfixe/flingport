# SPDX-License-Identifier: MIT
"""The d-pad ring's hold-to-repeat: a held arrow repeats after 350 ms; a short tap — also a
second tap right after the first — sends its key once.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import time
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_app as A  # noqa: E402

APP = QApplication.instance() or QApplication([])


def wait(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.002)


class Ring(unittest.TestCase):
    def setUp(self):
        if A.T is None:
            A.T = A.Theme(APP, {})
        self.sent = []
        w, keys = A.build_dpad(lambda name: (lambda: self.sent.append(name)))
        self.addCleanup(w.deleteLater)
        self.ring = keys["up"].parent()
        self.assertIsInstance(self.ring, A.DPadRing)
        c = self.ring.width() / 2
        self.at = types.SimpleNamespace(position=lambda: QPointF(c, c * 0.35))   # the "up" quarter, off the dot

    def down(self):
        self.ring.mousePressEvent(self.at)

    def up(self):
        self.ring._let_go()

    def test_a_second_quick_tap_is_one_press(self):
        self.down(); wait(50); self.up()
        wait(250)
        self.down(); wait(220); self.up()          # 520 ms after the first tap began
        wait(200)
        self.assertEqual(self.sent, ["up", "up"])

    def test_held_repeats(self):
        self.down(); wait(600); self.up()
        n = len(self.sent)
        self.assertGreaterEqual(n, 2)
        wait(250)
        self.assertEqual(len(self.sent), n)        # nothing after the release


if __name__ == "__main__":
    unittest.main()
