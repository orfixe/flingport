# SPDX-License-Identifier: MIT
"""How the panel looks on Linux: the blur's shape, light or dark, windows the desktop places itself."""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication

import fling_app as A
import fling_linux as LX

app = QApplication.instance() or QApplication([])


class LinuxLook(unittest.TestCase):
    def test_blur_leaves_the_round_corners_out(self):
        rects = LX.rounded(100, 60, 12)
        covered = {(x, y) for rx, ry, w, h in rects for x in range(rx, rx + w) for y in range(ry, ry + h)}
        self.assertEqual(sum(w * h for _x, _y, w, h in rects), len(covered))      # none twice
        for corner in ((0, 0), (99, 0), (0, 59), (99, 59), (2, 1)):
            self.assertNotIn(corner, covered)
        for inside in ((50, 0), (0, 30), (99, 30), (50, 59), (6, 6)):
            self.assertIn(inside, covered)

    def test_blur_of_a_tiny_window(self):
        self.assertTrue(all(w > 0 and h > 0 for _x, _y, w, h in LX.rounded(6, 4, 14)))

    def test_no_x11_is_no_blur_and_no_black_corners(self):
        self.assertFalse(LX.blurs())
        self.assertTrue(LX.composited())

    def test_the_desktops_dark_is_followed_where_qt_does_not_say(self):
        light = LX.qt_palette(False, QColor("#ff0000"))
        self.assertEqual(light.highlight().color().name(), "#ff0000")             # the system's accent stays
        old = mock.Mock(spec=["palette"])                                         # Qt 6.4: no colorScheme
        old.palette.return_value = light
        with mock.patch.object(A.P, "IS_LINUX", True):
            for said, dark in ((True, True), (False, False), (None, False)):
                with mock.patch.object(LX, "portal_dark", return_value=said):
                    self.assertIs(bool(A.system_dark(old)), dark)

    def test_a_cover_still_loading_is_held(self):
        # its reply and what handles it refer only to each other: collected as garbage, Qt then called freed code
        art = A.Artwork.__new__(A.Artwork)
        reply = mock.Mock()
        with mock.patch.object(A.Artwork, "nam", mock.Mock(get=mock.Mock(return_value=reply))):
            art._fetch("https://192.0.2.1/x.png", 0)
        self.assertIn(reply, A.Artwork.asked)
        A.Artwork.asked.discard(reply)


if __name__ == "__main__":
    unittest.main()
