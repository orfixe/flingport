# SPDX-License-Identifier: MIT
"""When a new video on the TV is worth a notice, and the card that tells it."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QColor, QPixmap  # noqa: E402

import fling_nowcard as NC  # noqa: E402

F, APP = M.F, M.APP


class When(unittest.TestCase):
    def setUp(self):
        self.w, self.t = NC.TrackWatch(), 1000.0

    def play(self, title, secs, cid=None, playing=True, tv="tv"):
        """The TV is asked every 2 s; how many notices came."""
        n = 0
        for _ in range(int(secs // 2) + 1):
            n += self.w.see(tv, title, cid, playing, self.t)
            self.t += 2
        return n

    def test_told_once_after_it_has_played_for_a_while(self):
        self.assertEqual(self.play("One", 100), 0)              # it played before Flingport looked
        self.assertEqual(self.play("Two", 6), 0)
        self.assertEqual(self.play("Two", 100), 1)

    def test_previews_and_skipped_videos_are_silent(self):
        self.play("One", 20)
        self.assertEqual(sum(self.play(f"Preview {i}", 5) for i in range(20)), 0)
        self.assertEqual(self.play("One", 60), 0)

    def test_one_video_named_in_two_ways(self):
        self.play("Song", 20, "aqz-KE-bpKQ")
        self.assertEqual(self.play("Song (Official Video)", 60, "aqz-KE-bpKQ"), 0)
        self.assertEqual(self.play("Artist - Song", 20), 1)     # no id: told once, then never in turns
        self.assertEqual(sum(self.play(x, 70) for x in ("Song", "Artist - Song") * 5), 0)

    def test_not_more_than_one_a_minute(self):
        self.play("One", 20)
        self.assertEqual([self.play(f"Short {i}", 18) for i in range(8)], [1, 0, 0, 1, 0, 0, 1, 0])

    def test_paused_another_tv_and_a_gap(self):
        self.play("One", 20)
        self.assertEqual(self.play("Two", 60, playing=False), 0)
        self.assertEqual(self.play("", 20), 0)
        self.assertEqual(self.play("Two", 60), 1)
        self.assertEqual(self.play("Three", 60, tv="other"), 0)


class Card(M.Base):
    def tearDown(self):
        if NC.NowCard.current:
            NC.NowCard.current.close()
        F.Artwork.cache.pop("https://example.com/a.jpg", None)
        super().tearDown()

    def test_the_whole_cover_without_the_black_bars(self):
        self.assertEqual((NC.cut(QPixmap(480, 360)).width(), NC.cut(QPixmap(480, 360)).height()), (480, 270))
        self.assertEqual(NC.cut(QPixmap(1280, 720)).height(), 720)
        self.assertEqual(NC.cut(QPixmap(1000, 300)).width(), 533)

    def test_one_card_at_a_time_and_a_click_opens_the_panel(self):
        pic = QPixmap(480, 360); pic.fill(QColor("red"))
        F.Artwork.cache["https://example.com/a.jpg"] = pic
        hits = []
        with mock.patch.object(NC, "wanted_now", lambda: True):
            NC.show("First", "Blender · YouTube", "https://example.com/a.jpg", None, lambda: hits.append(1))
            first = NC.NowCard.current
            NC.show("A name so long that it needs a second line and then still some more room than there is",
                    "Blender · YouTube", "https://example.com/a.jpg", None, lambda: hits.append(2))
        card = NC.NowCard.current
        self.assertFalse(first.isVisible())
        self.assertTrue(card.isVisible())
        self.assertEqual(card.title.text().count("\n"), 1)
        self.assertTrue(card.title.text().endswith("…"))
        self.assertTrue(card.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        from PyQt6.QtTest import QTest
        QTest.mouseClick(card, Qt.MouseButton.LeftButton)
        self.assertEqual(hits, [2])
        self.assertIsNone(NC.NowCard.current)

    def test_nothing_over_a_full_screen(self):
        with mock.patch.object(NC, "wanted_now", lambda: False):
            NC.show("First", "x", None, None, lambda: None)
        self.assertIsNone(NC.NowCard.current)


if __name__ == "__main__":
    unittest.main()
