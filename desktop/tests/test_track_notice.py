# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "another video plays" notice: the video's name, whose it is and where it plays, with a
picture of what plays (the cover, else the app's icon from the TV) in place of Flingport's mark."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["FLING_NO_GUARD"] = "1"
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication

import fling_app as F
import fling_platform as P
import fling_tvicons

app = QApplication.instance() or QApplication([])
YT = "com.google.android.youtube.tv"


class TrackNotice(unittest.TestCase):
    def setUp(self):
        self._cache = dict(F.Artwork.cache)
        F.Artwork.cache.clear()

    def tearDown(self):
        F.Artwork.cache.clear()
        F.Artwork.cache.update(self._cache)

    def test_the_video_on_top_then_whose_the_app_and_the_tv(self):
        st = {"title": "Big Buck Bunny", "subtitle": "Blender", "app": "YouTube"}
        with mock.patch.object(fling_tvicons, "icon_file", return_value=None):
            head, text, pic = F.track_notice(st, YT, "Living room")
        self.assertEqual(head, "Big Buck Bunny")
        self.assertEqual(text, "Blender · YouTube · Living room")
        self.assertNotIn("Flingport", head + text)
        self.assertIsNone(pic)                                     # nothing known: Flingport's own mark

    def test_nothing_said_twice(self):
        st = {"title": "News", "subtitle": "YouTube", "app": "YouTube"}
        with mock.patch.object(fling_tvicons, "icon_file", return_value=None):
            self.assertEqual(F.track_notice(st, YT, "YouTube")[1], "YouTube")

    def test_the_apps_icon_from_the_tv(self):
        with mock.patch.object(fling_tvicons, "icon_file", side_effect=lambda pkg: f"{pkg}.png") as f:
            pic = F.track_notice({"title": "A"}, YT, "Living room")[2]
        f.assert_called_once_with(YT)
        self.assertEqual(pic, YT + ".png")

    def test_the_cover_when_the_panel_has_it_cut_square(self):
        st = {"title": "A", "content_id": "aqz-KE-bpKQ"}
        F.Artwork.cache[F.cover_url(st)] = QPixmap(480, 360)
        with mock.patch.object(fling_tvicons, "icon_file", return_value="icon.png"):
            pic = F.track_notice(st, YT, "Living room")[2]
        self.assertEqual((pic.width(), pic.height()), (360, 360))

    def test_cover_url(self):
        self.assertEqual(F.cover_url({"image": "https://example.com/a.jpg", "content_id": "aqz-KE-bpKQ"}),
                         "https://example.com/a.jpg")
        self.assertEqual(F.cover_url({"content_id": "aqz-KE-bpKQ"}), "https://img.youtube.com/vi/aqz-KE-bpKQ/hqdefault.jpg")
        self.assertIsNone(F.cover_url({"content_id": "not a video id"}))

    def test_the_notifier_gets_title_and_picture(self):
        got, was = [], P._notifier
        P.set_notifier(lambda msg, title=None, icon=None: got.append((msg, title, icon)))
        try:
            P.notify("Blender · YouTube", "Big Buck Bunny", "icon.png")
            P.notify("plain")
        finally:
            P.set_notifier(was)
        self.assertEqual(got, [("Blender · YouTube", "Big Buck Bunny", "icon.png"), ("plain", None, None)])


if __name__ == "__main__":
    unittest.main()
