# SPDX-License-Identifier: MIT
"""The player's row: Pause in the middle of the panel, Stop at the right edge, "cast this tab" at the left."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_app as F  # noqa: E402

APP = QApplication.instance() or QApplication([])


class PlayerBar(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})

    def row(self, width, hidden=()):
        w = F.player_bar(*[(g, g, lambda: None, size, g == "pause") for g, size in (
            ("prev", 28), ("rew", 32), ("pause", 40), ("fwd", 32), ("next", 28), ("stop", 28), ("play_on_tv", 28))])
        self.addCleanup(w.deleteLater)
        k = dict(zip(("prev", "rew", "pause", "fwd", "next", "stop", "cast"), w.keys))
        for n in hidden:
            k[n].hide()
        w.resize(width, w.sizeHint().height())
        w.show()
        APP.processEvents()
        return w, k

    def test_pause_stays_in_the_middle(self):
        for hidden in ((), ("prev", "next"), ("cast",), ("prev", "next", "cast")):
            for width in (300, 317, 420):
                w, k = self.row(width, hidden)
                with self.subTest(hidden=hidden, width=width):
                    self.assertAlmostEqual(k["pause"].geometry().center().x(), width / 2, delta=1.5)
                    self.assertEqual(k["stop"].geometry().right() + 1, width - F.EDGE_KEY)
                    if "cast" not in hidden:
                        self.assertEqual(k["cast"].x(), F.EDGE_KEY)

    def test_keys_do_not_touch(self):
        w, k = self.row(300)
        self.assertLessEqual(w.minimumSizeHint().width(), 300)
        row = [k[n].geometry() for n in ("cast", "prev", "rew", "pause", "fwd", "next", "stop")]
        for a, b in zip(row, row[1:]):
            self.assertGreaterEqual(b.left() - a.right() - 1, 6)


if __name__ == "__main__":
    unittest.main()
