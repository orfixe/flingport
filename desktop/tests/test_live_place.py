# SPDX-License-Identifier: MIT
"""LIVE window: size and place use one screen's logical geometry (multi-monitor + scale).
Run: python -m unittest desktop.tests.test_live_place"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as F  # noqa: E402


class LiveVideoSize(unittest.TestCase):
    SIDE = F.LiveWindow.SIDE_W
    PRESET_L = F.LiveWindow.SIZES["L"]

    def test_small_secondary_is_not_sized_for_a_large_primary(self):
        """Cursor on a 1280x720 secondary: Large must fit that screen, not 1920x1080."""
        w_pri, h_pri = F.live_video_size(1920, 1040, side_w=self.SIDE, tips_h=0,
                                         preset=self.PRESET_L, full=False)
        w_sec, h_sec = F.live_video_size(1280, 680, side_w=self.SIDE, tips_h=0,
                                         preset=self.PRESET_L, full=False)
        self.assertEqual((w_pri, h_pri), self.PRESET_L)
        self.assertLess(w_sec, w_pri)
        self.assertLessEqual(w_sec + 2 + 8 + self.SIDE, 1280)
        self.assertLessEqual(h_sec + 2 + 44 + 34, 680)

    def test_tips_strip_shrinks_the_picture_on_the_same_screen(self):
        bare = F.live_video_size(1536, 816, side_w=self.SIDE, tips_h=0,
                                 preset=self.PRESET_L, full=False)
        with_tips = F.live_video_size(1536, 816, side_w=self.SIDE, tips_h=56,
                                      preset=self.PRESET_L, full=False)
        self.assertLessEqual(with_tips[1], bare[1])
        self.assertTrue(with_tips[0] % 2 == 0)

    def test_full_uses_the_whole_available_width_budget(self):
        full = F.live_video_size(1280, 720, side_w=self.SIDE, tips_h=0,
                                 preset=self.PRESET_L, full=True)
        limited = F.live_video_size(1280, 720, side_w=self.SIDE, tips_h=0,
                                    preset=self.PRESET_L, full=False)
        self.assertGreaterEqual(full[0], limited[0])

    def test_zoomed_1080p_large_with_tips_still_fits(self):
        """150% on 1080p: logical available ~1280x672 — same contract as test_live_start."""
        w, h = F.live_video_size(1280, 672, side_w=self.SIDE, tips_h=48,
                                 preset=self.PRESET_L, full=False)
        self.assertLessEqual(w + 2 + 8 + self.SIDE, 1280)
        self.assertLessEqual(h + 2 + 44 + 34 + 48, 672)

    def test_live_window_sizes_through_the_shared_helper(self):
        """LiveWindow resolves one screen in place() and passes it into size."""
        src = open(os.path.join(os.path.dirname(__file__), "..", "fling_app.py"),
                   encoding="utf-8").read()
        self.assertIn("def live_video_size(", src)
        self.assertIn("return live_video_size(", src)
        self.assertIn("def _target_screen(self):", src)
        place = src.split("def place(self, screen=None):", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("screen or self._target_screen()", place)
        self.assertIn("self._apply_size(scr)", place)
        apply_ = src.split("def _apply_size(self, screen=None):", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("self._video_size(screen)", apply_)
        set_size = src.split("def set_size(self, key):", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("lambda s=scr: self.place(s)", set_size)


if __name__ == "__main__":
    unittest.main()