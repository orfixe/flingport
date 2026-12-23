"""A page in a narrow window: what does not fit side by side stands one under another, and back."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget  # noqa: E402

import fling_app as F  # noqa: E402
import fling_reflow as RF  # noqa: E402

APP = QApplication.instance() or QApplication([])


def _button(width=100):
    b = QPushButton(); b.setFixedSize(width, 20)
    return b


class Reflow(unittest.TestCase):
    def setUp(self):
        RF.F = F
        old = F.T
        F.T = F.Theme(APP, {})          # {}: not the settings of whoever runs the tests
        self.addCleanup(setattr, F, "T", old)
        self.page = QWidget()
        self.v = QVBoxLayout(self.page)
        self.kept = {}

    def fit(self, room):
        RF.fit(self.v, room, self.kept)

    def test_a_row_stacks_and_comes_back(self):
        row = QHBoxLayout(); row.setSpacing(10)
        for _ in range(3):
            row.addWidget(_button())
        self.v.addLayout(row)
        was = row.direction()
        self.fit(320); self.assertEqual(row.direction(), was)          # exactly wide enough
        self.fit(319); self.assertEqual(row.direction(), QHBoxLayout.Direction.TopToBottom)
        self.fit(320); self.assertEqual(row.direction(), was)

    def test_a_grid_loses_columns_and_comes_back(self):
        grid = QGridLayout(); grid.setSpacing(0)
        cells = [_button() for _ in range(5)]
        for i, b in enumerate(cells):
            grid.addWidget(b, i // 4, i % 4)
        self.v.addLayout(grid)

        def at():
            return [grid.getItemPosition(grid.indexOf(b))[:2] for b in cells]
        built = at()
        self.fit(400); self.assertEqual(at(), built)
        self.fit(250); self.assertEqual(at(), [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0)])
        self.fit(90); self.assertEqual(at(), [(i, 0) for i in range(5)])
        self.fit(400); self.assertEqual(at(), built)

    def test_a_segmented_control_stands_up_and_keeps_its_choice(self):
        seg = F.Segmented(["At home only", "Through this computer", "Straight to the TV"], 1, lambda i: None)
        self.v.addWidget(seg)
        low, wide = seg.height(), seg.wide()
        self.fit(wide - 1); self.assertGreater(seg.height(), 2 * low); self.assertEqual(seg.index(), 1)
        self.fit(wide); self.assertEqual(seg.height(), low); self.assertEqual(seg.index(), 1)


if __name__ == "__main__":
    unittest.main()
