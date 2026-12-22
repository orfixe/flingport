# SPDX-License-Identifier: MIT
"""YouTube LIVE companion helpers (no WebView2 / Qt required)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_live_youtube as YT  # noqa: E402


class FakeState:
    def __init__(self, yt=None, status=None, yt_live=False):
        self.yt = yt or {}
        self._status = status or {}
        self.yt_live = yt_live

    @property
    def status(self):
        return self._status


class LiveYoutubeHelpers(unittest.TestCase):
    def test_official_youtube_pkg(self):
        self.assertTrue(YT.is_youtube_pkg("com.google.android.youtube.tv"))
        self.assertFalse(YT.is_youtube_pkg("com.teamsmart.videomanager.tv"))
        self.assertFalse(YT.is_youtube_pkg("com.netflix.ninja"))

    def test_video_id_from_lounge(self):
        s = FakeState(yt={"video_id": "dQw4w9WgXcQ"}, yt_live=True)
        self.assertEqual(YT.video_id_of(s), "dQw4w9WgXcQ")

    def test_video_id_from_status(self):
        s = FakeState(status={"content_id": "abcdefghijk"})
        self.assertEqual(YT.video_id_of(s), "abcdefghijk")

    def test_embed_url_muted_autoplay(self):
        u = YT.embed_url("dQw4w9WgXcQ", 65.2, True)
        self.assertIn("youtube-nocookie.com/embed/dQw4w9WgXcQ", u)
        self.assertIn("mute=1", u)
        self.assertIn("autoplay=1", u)
        self.assertIn("start=65", u)

    def test_allow_nav(self):
        self.assertTrue(YT.allow_nav("https://www.youtube-nocookie.com/embed/x"))
        self.assertFalse(YT.allow_nav("https://evil.example/"))


if __name__ == "__main__":
    unittest.main()
