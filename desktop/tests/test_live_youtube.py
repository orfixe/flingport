# SPDX-License-Identifier: MIT
"""YouTube LIVE companion helpers (no WebView2 / Qt required)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")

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

    def test_a_link_that_is_another_tvs_gives_no_video(self):
        # State.yt_live is False when the YouTube link belongs to a TV other than the chosen one
        s = FakeState(yt={"video_id": "dQw4w9WgXcQ", "state": "PLAYING"}, yt_live=False)
        self.assertIsNone(YT.video_id_of(s))

    def test_video_id_from_status(self):
        s = FakeState(status={"content_id": "abcdefghijk"})
        self.assertEqual(YT.video_id_of(s), "abcdefghijk")
        s = FakeState(status={"content_id": "https://www.youtube.com/watch?v=abcdefghijk&t=3"})
        self.assertEqual(YT.video_id_of(s), "abcdefghijk")

    def test_only_a_real_id_is_taken(self):
        for bad in ("abcdefghijk\n", "abcdefghij", "abcdefghijkl", "abc/efghijk", "\"><script>x", 12345678901,
                    "abcdefghi&k", None, ""):
            self.assertIsNone(YT.video_id_of(FakeState(yt={"video_id": bad}, yt_live=True)), repr(bad))
            self.assertIsNone(YT.video_id_of(FakeState(status={"content_id": bad})), repr(bad))
            with self.assertRaises(ValueError):
                YT.page_url(bad, 0, True)
        self.assertIsNone(YT.video_id_of(FakeState(status={"content_id": "v=abcdefghijkl"})))

    def test_position_unknown_is_none_not_zero(self):
        self.assertIsNone(YT.elapsed_of(FakeState(status={})))
        self.assertIsNone(YT.elapsed_of(FakeState(status={"elapsed": None})))
        self.assertIsNone(YT.elapsed_of(FakeState(yt={"video_id": "dQw4w9WgXcQ", "state": "PAUSED"}, yt_live=True)))
        self.assertEqual(YT.elapsed_of(FakeState(status={"elapsed": 12})), 12.0)
        self.assertEqual(YT.elapsed_of(FakeState(yt={"elapsed": 7, "state": "PAUSED"}, yt_live=True)), 7.0)

    def test_page_url_holds_only_the_id_and_numbers(self):
        u = YT.page_url("dQw4w9WgXcQ", 65.9, True, mute=False, n=3)
        self.assertEqual(u, "https://flingport.invalid/live-youtube?v=dQw4w9WgXcQ&t=65&p=1&m=0&n=3")
        self.assertEqual(YT.page_url("dQw4w9WgXcQ", None, False),
                         "https://flingport.invalid/live-youtube?v=dQw4w9WgXcQ&t=0&p=0&m=1&n=0")
        self.assertIn("&t=0&", YT.page_url("dQw4w9WgXcQ", float("nan"), True))

    def test_the_page_is_constant_and_muted_unless_told(self):
        page = YT.PAGE_HTML.decode("utf-8")
        self.assertNotIn("{", YT._PAGE_HEADERS)
        self.assertIn("q.get('m') === '0' ? 0 : 1", page)           # sound only on an explicit m=0
        self.assertIn("/^[A-Za-z0-9_-]{11}$/.test(id)", page)       # the id is checked again in the page
        self.assertIn("e.origin !== YT || e.source !== f.contentWindow", page)
        for word in ("alert(", "confirm(", "prompt(", "window.open", "eval(", "innerHTML", "document.write"):
            self.assertNotIn(word, page)
        self.assertIn("frame-src https://www.youtube-nocookie.com", YT._PAGE_HEADERS)
        self.assertIn("default-src 'none'", YT._PAGE_HEADERS)

    def test_the_pane_goes_nowhere_but_its_page(self):
        ok = YT.page_url("dQw4w9WgXcQ", 0, True)
        self.assertTrue(YT.allow_nav(ok))
        self.assertTrue(YT.allow_nav("about:blank"))
        for bad in ("https://evil.example/", "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x=1", "https://accounts.google.com/",
                    "https://flingport.invalid.evil.example/live-youtube?v=1", "https://flingport.invalid/other",
                    "data:text/html,<script>1</script>", "about:srcdoc", "javascript:1", "file:///C:/x", "", None):
            self.assertFalse(YT.allow_nav(bad), bad)

    def test_a_frame_is_the_nocookie_player_only(self):
        self.assertTrue(YT.allow_frame(
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?enablejsapi=1&origin=https%3A%2F%2Fflingport.invalid"))
        for bad in ("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ", "https://www.youtube-nocookie.com/watch?v=x",
                    "https://www.youtube-nocookie.com.evil.example/embed/dQw4w9WgXcQ?x",
                    "https://evil.example/embed/dQw4w9WgXcQ?x", "https://www.youtube.com/embed/dQw4w9WgXcQ?x",
                    "http://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x", "https://accounts.google.com/x",
                    "about:blank", "", None):
            self.assertFalse(YT.allow_frame(bad), bad)

    def test_serve_gives_the_page_and_nothing_else(self):
        got = YT.serve(YT.page_url("dQw4w9WgXcQ", 0, True), "GET")
        self.assertEqual(got[0], 200)
        self.assertIs(got[3], YT.PAGE_HTML)
        self.assertEqual(YT.serve("https://flingport.invalid/favicon.ico", "GET")[0], 404)
        self.assertEqual(YT.serve(YT.page_url("dQw4w9WgXcQ", 0, True), "POST")[0], 404)
        self.assertIsNone(YT.serve("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x", "GET"))
        self.assertIsNone(YT.serve("https://flingport.invalid.evil.example/live-youtube?v=1", "GET"))

    def test_nothing_process_wide(self):
        self.assertEqual(YT._BROWSER_ARGS, "--autoplay-policy=no-user-gesture-required")
        with open(YT.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("os.environ[", src)
        self.assertNotIn("environ.setdefault", src)
        self.assertNotIn("putenv", src)
        self.assertNotIn("SmartScreen", src)
        self.assertNotIn("WEBVIEW2_ADDITIONAL", src)

    def test_its_data_folder_is_not_the_widgets(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("fling_platform.PROFILE", d):
            folder = YT._data_folder()
            self.assertEqual(os.path.normpath(folder), os.path.normpath(os.path.join(d, "live-youtube-web")))
            self.assertNotEqual(os.path.basename(folder), "web")


class FollowTv(unittest.TestCase):
    def test_even_playback_with_jitter_is_no_seek(self):
        f = YT.Follow()
        for i in range(0, 600):
            now = 100.0 + i
            f.page(float(i), YT.ST_PLAYING, now)
            if i % 2 == 0:
                self.assertIsNone(f.tv(i + (2.0 if i % 4 else -2.0), True, now))

    def test_a_jump_is_a_seek_once_the_tv_says_it_twice(self):
        f = YT.Follow()
        f.page(10.0, YT.ST_PLAYING, 100.0)
        self.assertIsNone(f.tv(40.0, True, 100.0))
        f.page(12.0, YT.ST_PLAYING, 102.0)
        self.assertEqual(f.tv(42.0, True, 102.0), 42.0)
        f.page(44.0, YT.ST_PLAYING, 104.0)                 # the page took it
        self.assertIsNone(f.tv(44.0, True, 104.0))
        self.assertFalse(f.off)

    def test_a_stray_zero_or_none_is_ignored(self):
        f = YT.Follow()
        f.page(300.0, YT.ST_PLAYING, 100.0)
        self.assertIsNone(f.tv(0.0, True, 100.0))
        f.page(302.0, YT.ST_PLAYING, 102.0)
        self.assertIsNone(f.tv(302.0, True, 102.0))
        self.assertIsNone(f.tv(None, True, 103.0))
        f.page(304.0, YT.ST_PLAYING, 104.0)
        self.assertIsNone(f.tv(304.5, True, 104.0))

    def test_a_tv_stuck_at_zero_never_seeks(self):
        f = YT.Follow()
        for i in range(0, 120, 2):
            f.page(300.0 + i, YT.ST_PLAYING, 100.0 + i)
            self.assertIsNone(f.tv(0.0, True, 100.0 + i), i)

    def test_a_stale_page_report_decides_nothing(self):
        f = YT.Follow()
        f.page(10.0, YT.ST_PLAYING, 100.0)
        self.assertIsNone(f.tv(500.0, True, 170.0))        # the PC slept: wait for the page's new word
        self.assertIsNone(f.tv(502.0, True, 172.0))
        f.page(11.0, YT.ST_PLAYING, 173.0)
        self.assertIsNone(f.tv(503.0, True, 173.0))
        f.page(13.0, YT.ST_PLAYING, 175.0)
        self.assertEqual(f.tv(505.0, True, 175.0), 505.0)

    def test_seeks_that_do_not_take_stop(self):
        f = YT.Follow()                                    # a live stream: the page stays where it is
        now, seeks = 100.0, 0
        for i in range(0, 200):
            now += 1.0
            f.page(50.0 + i, YT.ST_PLAYING, now)
            if f.tv(5000.0 + i, True, now) is not None:
                seeks += 1
        self.assertEqual(seeks, 2)
        self.assertTrue(f.off)

    def test_a_seek_while_paused(self):
        f = YT.Follow()
        f.page(10.0, YT.ST_PAUSED, 100.0)
        self.assertIsNone(f.tv(90.0, False, 100.0))
        f.page(10.0, YT.ST_PAUSED, 102.0)
        self.assertEqual(f.tv(90.0, False, 102.0), 90.0)


class FakeView:
    def __init__(self, env, hwnd, profile, script, host):
        self.host = host
        self.profile = profile
        self.urls = []
        self.posts = []
        self.shown = []
        self.closed = False

    def navigate(self, url):
        self.urls.append(url)

    def post(self, text):
        self.posts.append(json.loads(text))

    def show(self, on):
        self.shown.append(on)

    def place(self, w, h, scale):
        pass

    def moved(self):
        pass

    def close(self):
        self.closed = True

    def says(self, **d):
        """The page reports, as PAGE_HTML does."""
        q = dict(x.split("=") for x in self.urls[-1].split("?")[1].split("&"))
        msg = {"fp": "live-yt", "n": q["n"], "v": q["v"], "error": 0, "state": 1, "t": 0.0, "muted": q["m"] == "1"}
        msg.update(d)
        self.host.view_message(json.dumps(msg), self.urls[-1])


def _qt_app():
    from PyQt6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(640, 360)
    return app, host


VID = "dQw4w9WgXcQ"


class PaneCase(unittest.TestCase):
    def setUp(self):
        self.app, self.host = _qt_app()
        self.views = []
        self.clock = [1000.0]

        def make_view(*a, **k):
            v = FakeView(*a, **k)
            self.views.append(v)
            return v

        self.patches = [mock.patch.object(YT, "with_env", lambda done: done(object(), None)),
                        mock.patch("fling_webview2.View", make_view),
                        mock.patch.object(YT.time, "monotonic", lambda: self.clock[0])]
        for p in self.patches:
            p.start()
        self.states = []
        self.pane = YT.LiveYtPane(self.host, self.states.append)

    def tearDown(self):
        self.pane.close()
        self.host.deleteLater()
        for p in reversed(self.patches):
            p.stop()

    def _open(self, start=0.0, playing=True, mute=True, vid=VID, **says):
        self.pane.set_video(vid, start, playing, mute=mute)
        v = self.views[-1]
        v.host.view_ready(None)
        v.host.view_loaded(True)
        v.says(t=float(start or 0), **says)
        return v


class LiveYtPaneLoad(PaneCase):
    def test_not_active_until_the_player_has_the_video(self):
        self.pane.set_video(VID, 0.0, True, mute=True)
        v = self.views[0]
        self.assertFalse(self.pane.active)
        self.assertTrue(self.pane.loading)
        v.host.view_ready(None)
        self.assertEqual(v.urls, [YT.page_url(VID, 0, True, mute=True, n=1)])
        self.assertEqual(v.profile, "live-yt")
        v.host.view_loaded(True)                           # our page is there; the player is not yet
        self.assertFalse(self.pane.active)
        self.assertNotIn("shown", self.states)
        v.says(state=YT.ST_UNSTARTED)
        self.assertFalse(self.pane.active)
        v.says(state=YT.ST_BUFFERING)
        self.assertTrue(self.pane.active)
        self.assertEqual(self.states, ["shown"])
        self.assertFalse(self.pane.wrap.isHidden())

    def test_a_paused_video_shows_after_a_moment_without_an_error(self):
        self.pane.set_video(VID, 30.0, False, mute=True)
        v = self.views[0]
        v.host.view_ready(None)
        self.assertIn("&p=0&", v.urls[0])
        v.says(state=YT.ST_UNSTARTED)
        self.clock[0] += 1.0
        v.says(state=YT.ST_UNSTARTED)
        self.assertFalse(self.pane.active)
        self.clock[0] += 1.5
        self.pane.set_video(VID, 30.0, False, mute=True)   # LIVE's tick is enough, no report needed
        self.assertTrue(self.pane.active)

    def test_embed_errors_fail_and_close_the_page(self):
        for code in (100, 101, 150, 153, 2, 5, -1):
            with self.subTest(code=code):
                pane = YT.LiveYtPane(self.host, self.states.append)
                del self.states[:]
                pane.set_video(VID, 0.0, True, mute=False)
                v = self.views[-1]
                v.host.view_ready(None)
                v.host.view_loaded(True)
                v.says(state=YT.ST_UNSTARTED)
                v.says(state=YT.ST_UNSTARTED, error=code)
                self.assertFalse(pane.active)
                self.assertTrue(pane.failed)
                self.assertEqual(self.states, ["failed"])      # never "shown": scrcpy was not hidden
                self.assertTrue(v.closed)
                self.assertTrue(pane.wrap.isHidden())
                for _ in range(100):                            # and it is not opened again and again
                    self.clock[0] += 2.0
                    pane.set_video(VID, 0.0, True, mute=False)
                self.assertEqual(pane.loads, 1)
                self.assertTrue(pane.failed)
                pane.close()

    def test_an_error_after_the_video_showed(self):
        v = self._open(0.0)
        self.assertTrue(self.pane.active)
        v.says(error=150)
        self.assertFalse(self.pane.active)
        self.assertEqual(self.states, ["shown", "failed"])
        self.assertTrue(v.closed)

    def test_another_video_is_tried_after_an_error(self):
        v = self._open(0.0)
        v.says(error=101)
        self.pane.set_video("abcdefghijk", 0.0, True, mute=True)
        self.assertEqual(self.pane.loads, 2)
        self.assertFalse(self.pane.failed)
        self.pane.set_video(VID, 0.0, True, mute=True)     # back to the one that cannot be embedded
        self.assertTrue(self.pane.failed)
        self.assertEqual(self.pane.loads, 2)
        self.assertEqual(self.states[-1], "failed")

    def test_missing_webview_is_not_active(self):
        with mock.patch.object(YT, "with_env", lambda done: done(None, RuntimeError("WebView2 runtime missing"))):
            self.pane.set_video(VID, 0.0, True, mute=True)
            self.assertFalse(self.pane.active)
            self.assertTrue(self.pane.failed)
            self.assertEqual(self.states, ["failed"])
            self.assertEqual(self.views, [])

    def test_view_that_cannot_be_made(self):
        def boom(*a, **k):
            raise OSError("no controller")
        with mock.patch("fling_webview2.View", boom):
            self.pane.set_video(VID, 0.0, True, mute=True)
        self.assertTrue(self.pane.failed)
        self.assertFalse(self.pane.active)
        self.assertEqual(self.states, ["failed"])

    def test_view_ready_error_is_not_active(self):
        self.pane.set_video(VID, 0.0, True, mute=True)
        self.views[0].host.view_ready(RuntimeError("view"))
        self.assertFalse(self.pane.active)
        self.assertTrue(self.pane.failed)
        self.assertTrue(self.views[0].closed)

    def test_page_that_does_not_load(self):
        self.pane.set_video(VID, 0.0, True, mute=True)
        v = self.views[0]
        v.host.view_ready(None)
        v.host.view_loaded(False)
        self.assertTrue(self.pane.failed)
        self.assertFalse(self.pane.active)
        self.assertTrue(v.closed)

    def test_player_that_never_answers_times_out(self):
        self.pane.set_video(VID, 0.0, True, mute=True)
        v = self.views[0]
        v.host.view_ready(None)
        v.host.view_loaded(True)
        self.clock[0] += YT.LOAD_TIMEOUT - 1
        self.pane.set_video(VID, 0.0, True, mute=True)
        self.assertTrue(self.pane.loading)
        self.clock[0] += 2
        self.pane.set_video(VID, 0.0, True, mute=True)
        self.assertTrue(self.pane.failed)
        self.assertTrue(v.closed)

    def test_a_passing_failure_is_retried_later_and_then_given_up(self):
        for i in range(1, YT.GIVE_UP + 1):
            self.pane.set_video(VID, 0.0, True, mute=True)
            self.assertEqual(self.pane.loads, i)
            self.views[-1].host.view_failed(1)             # the renderer died
            self.assertTrue(self.pane.failed)
            self.clock[0] += YT.RETRY_AFTER - 1
            self.pane.set_video(VID, 0.0, True, mute=True)
            self.assertEqual(self.pane.loads, i)
            self.clock[0] += 2
        for _ in range(50):
            self.clock[0] += YT.RETRY_AFTER
            self.pane.set_video(VID, 0.0, True, mute=True)
        self.assertEqual(self.pane.loads, YT.GIVE_UP)

    def test_reports_of_an_old_or_foreign_page_are_not_heard(self):
        self.pane.set_video(VID, 0.0, True, mute=True)
        v = self.views[0]
        v.host.view_ready(None)
        good = {"fp": "live-yt", "n": "1", "v": VID, "error": 0, "state": 1, "t": 1.0, "muted": True}
        for msg, src in (({**good, "n": "7"}, v.urls[0]), ({**good, "v": "abcdefghijk"}, v.urls[0]),
                         ({**good, "fp": "x"}, v.urls[0]), ({**good, "error": 150}, "https://evil.example/"),
                         (good, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x"), ("nonsense", v.urls[0]),
                         ([1], v.urls[0])):
            v.host.view_message(msg if isinstance(msg, str) else json.dumps(msg), src)
            self.assertFalse(self.pane.active)
            self.assertFalse(self.pane.failed)
        v.host.view_message("{not json", v.urls[0])
        v.host.view_message(json.dumps(good), v.urls[0])
        self.assertTrue(self.pane.active)

    def test_a_replaced_view_no_longer_reaches_the_pane(self):
        v1 = self._open(0.0)
        self.pane.set_video("abcdefghijk", 0.0, True, mute=True)
        self.assertTrue(v1.closed)
        v1.host.view_message(json.dumps({"fp": "live-yt", "n": "2", "v": "abcdefghijk", "error": 150}),
                             YT.page_url("abcdefghijk", 0, True, n=2))
        v1.host.view_failed(1)
        v1.host.view_loaded(False)
        v1.host.view_ready(RuntimeError("late"))
        self.assertFalse(self.pane.failed)
        self.assertTrue(self.pane.loading)

    def test_close_closes_the_view_and_nothing_calls_back(self):
        v = self._open(0.0, mute=False)
        self.pane.close()
        self.assertTrue(v.closed)
        self.assertFalse(self.pane.active)
        self.assertEqual(self.states, ["shown", "cleared"])
        v.says(t=5.0)
        v.host.view_failed(1)
        v.host.view_loaded(True)
        self.pane.set_video(VID, 0.0, True, mute=False)
        self.assertEqual(self.states, ["shown", "cleared"])
        self.assertEqual(len(self.views), 1)

    def test_closed_while_the_environment_was_coming(self):
        waiting = []
        with mock.patch.object(YT, "with_env", waiting.append):
            self.pane.set_video(VID, 0.0, True, mute=True)
            self.pane.close()
            waiting[0](object(), None)
        self.assertEqual(self.views, [])

    def test_cleared_while_the_environment_was_coming(self):
        waiting = []
        with mock.patch.object(YT, "with_env", waiting.append):
            self.pane.set_video(VID, 0.0, True, mute=True)
            self.pane.clear()
            self.pane.set_video("abcdefghijk", 0.0, True, mute=True)
            waiting[0](object(), None)                     # the first video's: too late
            self.assertEqual(self.views, [])
            waiting[1](object(), None)
        self.assertEqual(len(self.views), 1)
        self.views[0].host.view_ready(None)
        self.assertIn("v=abcdefghijk", self.views[0].urls[0])

    def test_clear_closes_the_page(self):
        v = self._open(0.0, mute=False)
        self.pane.clear()
        self.assertTrue(v.closed)
        self.assertTrue(self.pane.wrap.isHidden())
        self.assertFalse(self.pane.active)
        self.assertFalse(self.pane.loading)

    def test_a_bad_id_is_never_opened(self):
        self._open(0.0)
        self.pane.set_video("\"><script>x", 0.0, True, mute=False)
        self.assertFalse(self.pane.active)
        self.assertEqual(self.pane.loads, 1)
        self.assertTrue(self.views[0].closed)


class LiveYtPaneFollow(PaneCase):
    def test_mute_and_pause_go_to_the_page_without_a_reload(self):
        v = self._open(10.0)
        self.clock[0] += 2
        self.pane.set_video(VID, 12.0, True, mute=False)
        self.assertEqual(v.posts, [{"fp": "live-yt", "mute": False}])
        self.pane.set_video(VID, 12.0, False, mute=False)
        self.assertEqual(v.posts[-1], {"fp": "live-yt", "play": False})
        self.pane.set_video(VID, 12.0, True, mute=True)
        self.assertEqual(v.posts[-2:], [{"fp": "live-yt", "mute": True}, {"fp": "live-yt", "play": True}])
        self.assertEqual(self.pane.loads, 1)
        self.assertEqual(len(v.urls), 1)

    def test_a_page_that_unmuted_itself_is_muted_again(self):
        v = self._open(0.0, mute=True)
        v.says(t=1.0, muted=False)
        self.assertEqual(v.posts, [{"fp": "live-yt", "mute": True}])

    def test_a_page_that_did_not_start_is_told_to_play(self):
        v = self._open(0.0, state=YT.ST_PAUSED)
        self.assertEqual(v.posts, [{"fp": "live-yt", "play": True}])
        v.says(state=YT.ST_PAUSED)                         # not again at once
        self.assertEqual(len(v.posts), 1)

    def test_ten_minutes_of_a_real_evening(self):
        """Jitter, pause and resume, +30 s, a stray 0 and None, the PC asleep for a minute, another
        video: the page is opened twice (two videos) and sought twice (the seek, the sleep)."""
        import random
        rnd = random.Random(20261222)
        pane, views, clock = self.pane, self.views, self.clock
        tv = {"vid": VID, "pos": 100.0, "playing": True}
        page = {"t": 0.0, "state": 1, "muted": True, "seen": 0, "view": None, "awake": True}

        def page_step(dt):
            v = views[-1] if views else None
            if v is None or v.closed:
                return
            if v is not page["view"]:                      # a new page: it starts where its address says
                if not v.urls:
                    v.host.view_ready(None)
                    v.host.view_loaded(True)
                q = dict(x.split("=") for x in v.urls[-1].split("?")[1].split("&"))
                page.update(view=v, t=float(q["t"]), state=1 if q["p"] == "1" else YT.ST_UNSTARTED,
                            muted=q["m"] == "1", seen=0)
            for m in v.posts[page["seen"]:]:
                if "seek" in m:
                    page["t"] = m["seek"]
                if "play" in m:
                    page["state"] = 1 if m["play"] else 2
                if "mute" in m:
                    page["muted"] = m["mute"]
            page["seen"] = len(v.posts)
            if page["state"] == 1:
                page["t"] += dt
            if page["awake"]:
                v.says(t=page["t"], state=page["state"], muted=page["muted"])

        def tick(report="pos"):
            pos = {"pos": tv["pos"] + rnd.uniform(-2, 2), "zero": 0.0, "none": None}[report]
            pane.set_video(tv["vid"], pos, tv["playing"], mute=True)

        tick()
        worst = 0.0
        for sec in range(1, 601):
            clock[0] += 1.0
            if tv["playing"]:
                tv["pos"] += 1.0
            if sec == 120:
                tv["playing"] = False
            if sec == 150:
                tv["playing"] = True
            if sec == 200:
                tv["pos"] += 30.0                          # the person seeks on the TV
            if sec == 300:                                 # the PC sleeps a minute; the TV plays on
                clock[0] += 60.0
                tv["pos"] += 60.0
            if sec == 400:
                tv.update(vid="abcdefghijk", pos=0.0)
            page_step(1.0)
            if sec % 2 == 0:
                tick("zero" if sec in (60, 250, 252, 500) else "none" if sec in (80, 82, 520) else "pos")
            if sec in (119, 199, 299, 399, 600):           # before each event: the page is where the TV is
                worst = max(worst, abs(page["t"] - tv["pos"]))
                self.assertLess(abs(page["t"] - tv["pos"]), 3.0, sec)
            if sec in (140, 215, 310, 410):                # and soon after it
                self.assertLess(abs(page["t"] - tv["pos"]), 3.0, sec)
                self.assertEqual(page["state"], 1 if tv["playing"] else 2, sec)
        self.assertEqual(pane.loads, 2)
        self.assertEqual(len(views), 2)
        self.assertEqual([len(v.urls) for v in views], [1, 1])
        self.assertEqual(pane.seeks, 2)
        self.assertTrue(pane.active)
        self.assertTrue(page["muted"])

    def test_a_tv_that_always_says_zero_does_not_restart_the_video(self):
        v = self._open(0.0)
        t = 0.0
        for _ in range(300):
            self.clock[0] += 2.0
            t += 2.0
            v.says(t=t)
            self.pane.set_video(VID, 0.0, True, mute=True)
        self.assertEqual(self.pane.seeks, 0)
        self.assertEqual(self.pane.loads, 1)


@unittest.skipUnless(sys.platform == "win32", "FlingPort's own LIVE window is on Windows: Linux opens scrcpy's")
class LiveWindowCompanion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._home = tempfile.mkdtemp(prefix="fling-yt-")
        for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            os.environ[k] = cls._home
        from PyQt6.QtGui import QFont
        from PyQt6.QtWidgets import QApplication
        import fling_app as F
        cls.F = F
        cls.app = QApplication.instance() or QApplication([])
        if sys.platform == "win32":
            cls.app.setFont(QFont("Segoe UI", 9))
        cls.app.setQuitOnLastWindowClosed(False)
        conf = F.load_conf()
        F.T = F.Theme(cls.app, conf)
        cls.app.setStyleSheet(F.app_css())
        F.install_translation()
        F.LiveWindow.start = lambda self: None

    def _window(self):
        F = self.F
        st = F.State()
        st.conf["live_audio"] = False
        st.tvm = {"package": "com.google.android.youtube.tv", "state": "PLAYING"}
        st.yt = {"video_id": "dQw4w9WgXcQ", "elapsed": 0, "state": "PLAYING", "at": 0}
        st.lounge = type("L", (), {"is_linked": True})()
        F.open_live(st)
        w = st._live
        w._protected = True
        hidden = []
        w._scrcpy_visible = lambda on: hidden.append(on)
        w.container = 1
        return st, w, hidden

    def test_default_sound_stays_on_the_tv(self):
        st, w, hidden = self._window()
        try:
            with mock.patch.object(YT, "with_env", lambda done: done(None, RuntimeError("no webview"))):
                w._yt_companion(force=True)
            self.assertFalse(st.conf.get("live_audio"))
            self.assertFalse(w._yt_pane.active)
            self.assertTrue(hidden[-1])                     # scrcpy stays visible
            self.assertEqual(w.status_text, w._drm_note())
        finally:
            w.close()

    def test_hides_scrcpy_only_after_the_page_is_shown(self):
        st, w, hidden = self._window()
        views = []

        def make_view(*a, **k):
            v = FakeView(*a, **k)
            views.append(v)
            return v

        try:
            with mock.patch.object(YT, "with_env", lambda done: done(object(), None)), \
                    mock.patch("fling_webview2.View", make_view), \
                    mock.patch.object(self.F.P, "IS_WIN", True):
                w._yt_companion(force=True)
                self.assertFalse(w._yt_pane.active)
                self.assertTrue(hidden[-1])
                self.assertNotEqual(w.status_text, w._yt_ok_note())
                views[0].host.view_ready(None)
                self.assertFalse(w._yt_pane.active)
                self.assertTrue(hidden[-1])
                views[0].host.view_loaded(True)
                self.assertFalse(w._yt_pane.active)        # our page alone is not the video
                self.assertTrue(hidden[-1])
                self.assertIn("&m=1&", views[0].urls[0])   # muted: the sound is the TV's
                views[0].says(state=1)
                self.assertTrue(w._yt_pane.active)
                self.assertFalse(hidden[-1])
                self.assertEqual(w.status_text, w._yt_ok_note())
                self.assertFalse(st.conf.get("live_audio"))
        finally:
            w.close()

    def _shown(self, w, views):
        w._yt_companion(force=True)
        views[0].host.view_ready(None)
        views[0].host.view_loaded(True)
        views[0].says(state=1)

    def _fakes(self, views):
        def make_view(*a, **k):
            v = FakeView(*a, **k)
            views.append(v)
            return v
        return (mock.patch.object(YT, "with_env", lambda done: done(object(), None)),
                mock.patch("fling_webview2.View", make_view), mock.patch.object(self.F.P, "IS_WIN", True))

    def test_embed_error_brings_scrcpy_back_and_says_so(self):
        st, w, hidden = self._window()
        views = []
        a, b, c = self._fakes(views)
        try:
            with a, b, c:
                self._shown(w, views)
                self.assertFalse(hidden[-1])
                self.assertEqual(w.status_text, w._yt_ok_note())
                views[0].says(error=150)                   # "Video unavailable": embedding is off
                self.assertFalse(w._yt_pane.active)
                self.assertTrue(hidden[-1])                # scrcpy is back
                self.assertEqual(w.status_text, w._drm_note())
                self.assertTrue(views[0].closed)
                for _ in range(5):                         # LIVE's ticks do not open it again
                    w._yt_companion()
                self.assertEqual(len(views), 1)
                self.assertTrue(hidden[-1])
                self.assertEqual(w.status_text, w._drm_note())
        finally:
            w.close()

    def test_closing_live_and_quitting_close_the_page(self):
        st, w, hidden = self._window()
        views = []
        a, b, c = self._fakes(views)
        try:
            with a, b, c:
                st.conf["live_audio"] = True
                self._shown(w, views)
                self.assertIn("&m=0&", views[0].urls[0])   # the user chose the sound here
                self.assertTrue(st.conf["live_audio"])
                w.close()
                self.assertTrue(views[0].closed)
                self.assertIsNone(w._yt_pane)
                w.yt_stop()                                # what aboutToQuit calls: fine when there is none
        finally:
            w.close()

    def test_the_sound_switch_mutes_the_page_without_touching_scrcpy(self):
        st, w, hidden = self._window()
        views = []
        a, b, c = self._fakes(views)
        restarts = []
        w.restart = lambda: restarts.append(1)
        try:
            with a, b, c:
                self._shown(w, views)
                w._toggle_audio(True)
                self.assertEqual(views[0].posts[-1], {"fp": "live-yt", "mute": False})
                w._toggle_audio(False)
                self.assertEqual(views[0].posts[-1], {"fp": "live-yt", "mute": True})
                self.assertEqual(len(views[0].urls), 1)
                self.assertEqual(restarts, [])
        finally:
            w.close()

    def test_another_tvs_youtube_link_is_not_shown_here(self):
        st, w, hidden = self._window()
        views = []
        a, b, c = self._fakes(views)
        try:
            with a, b, c:
                # the link (st.yt) is TV A's; the chosen TV B runs YouTube too and says nothing of its video
                st.conf["yt_lounge_tv"] = {"ip": "192.0.2.10", "name": "A"}
                st.device = {"ip": "192.0.2.20", "name": "B"}
                st.devices = [{"ip": "192.0.2.10", "name": "A"}, st.device]
                self.assertFalse(st.yt_live)
                w._yt_companion(force=True)
                self.assertEqual(views, [])
                self.assertTrue(hidden[-1])
                self.assertEqual(w.status_text, w._yt_link_note())
        finally:
            w.close()

    def test_tv_switch_closes_the_last_tvs_page(self):
        st, w, hidden = self._window()
        views = []
        a, b, c = self._fakes(views)
        try:
            with a, b, c:
                self._shown(w, views)
                w._dark = 4
                w.drop_tv_picture()
                self.assertTrue(views[0].closed)
                self.assertFalse(w._yt_pane.active)
                self.assertFalse(w._protected)
                self.assertEqual(w._dark, 0)
                self.assertTrue(hidden[-1])
                views[0].says(state=1)                     # the old page's late word shows nothing
                self.assertFalse(w._yt_pane.active)
                self.assertTrue(hidden[-1])
        finally:
            w.close()

    def test_tv_switch_drops_the_last_video_at_once(self):
        st, w, hidden = self._window()
        try:
            w._dark = 4
            w._protected = True
            pane = mock.Mock()
            w._yt_pane = pane
            w.drop_tv_picture()
            self.assertEqual(w._dark, 0)
            self.assertFalse(w._protected)
            pane.clear.assert_called_once()
            self.assertTrue(hidden[-1])
        finally:
            w._yt_pane = None
            w.close()


class EnvLang(unittest.TestCase):
    def test_webview_lang_comes_from_fling_lang(self):
        seen = []

        class FakeWV2:
            @staticmethod
            def loader_path():
                return "x"

            @staticmethod
            def version():
                return "1"

            class Environment:
                def __init__(self, folder, args, lang, ready):
                    seen.append((args, lang))
                    ready(self, None)

        YT._ENV = YT._ENV_ERR = None
        YT._ENV_WAIT[:] = []
        fake_app = mock.Mock(LANG="en")
        with mock.patch.dict(sys.modules, {"fling_app": fake_app, "fling_webview2": FakeWV2}), \
                mock.patch.object(YT, "_data_folder", lambda: tempfile.mkdtemp()), \
                mock.patch("fling_platform.IS_WIN", True):
            YT.with_env(lambda env, err: None)
        self.assertEqual(seen[0][1], "en")
        self.assertEqual(seen[0][0], YT._BROWSER_ARGS)
        YT._ENV = YT._ENV_ERR = None


@unittest.skipUnless(sys.platform == "win32", "WebView2 is Windows'")
class WrapperFrames(unittest.TestCase):
    """fling_webview2.View: frames stay forbidden unless the host has view_frame_navigates (widgets have not)."""

    def _ask(self, host, url):
        import fling_webview2 as WV2
        seen = self.seen = []

        class FakePtr:
            def __init__(self, raw, kind, own=True):
                pass

            def text(self, name):
                return url

            def flag(self, name, on):
                seen.append((name, on))

        view = object.__new__(WV2.View)
        view.host = host
        with mock.patch.object(WV2, "Ptr", FakePtr):
            view._frame_nav(None, None)
        return seen

    def test_no_hook_no_frames(self):
        self.assertEqual(self._ask(object(), "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x"),
                         [("put_Cancel", True)])

    def test_widget_host_has_no_frame_hook(self):
        import fling_widgetui
        self.assertFalse(any(hasattr(c, "view_frame_navigates") for c in vars(fling_widgetui).values()
                             if isinstance(c, type)))

    def test_the_pane_lets_only_the_player_in(self):
        h = YT._ViewHost(None)
        self.assertEqual(self._ask(h, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?enablejsapi=1"), [])
        self.assertEqual(self._ask(h, "about:blank"), [("put_Cancel", True)])
        self.assertEqual(self._ask(h, "https://accounts.google.com/ServiceLogin"), [("put_Cancel", True)])

    def test_a_hook_that_raises_cancels(self):
        class Bad:
            def view_frame_navigates(self, url):
                raise RuntimeError("x")
        with self.assertRaises(RuntimeError):
            self._ask(Bad(), "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?x")
        self.assertEqual(self.seen, [("put_Cancel", True)])


if __name__ == "__main__":
    unittest.main()
