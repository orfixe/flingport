# SPDX-License-Identifier: MIT
"""YouTube LIVE companion helpers (no WebView2 / Qt required)."""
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

    def test_video_id_from_status(self):
        s = FakeState(status={"content_id": "abcdefghijk"})
        self.assertEqual(YT.video_id_of(s), "abcdefghijk")

    def test_embed_url_with_sound(self):
        u = YT.embed_url("dQw4w9WgXcQ", 65.2, True, mute=False)
        self.assertIn("youtube-nocookie.com/embed/dQw4w9WgXcQ", u)
        self.assertIn("mute=0", u)
        self.assertIn("autoplay=1", u)
        self.assertIn("start=65", u)

    def test_embed_url_muted(self):
        u = YT.embed_url("dQw4w9WgXcQ", 0, True, mute=True)
        self.assertIn("mute=1", u)

    def test_allow_nav(self):
        self.assertTrue(YT.allow_nav("https://www.youtube-nocookie.com/embed/x"))
        self.assertFalse(YT.allow_nav("https://evil.example/"))

    def test_browser_args_allow_unmuted_autoplay(self):
        self.assertIn("autoplay-policy=no-user-gesture-required", YT._BROWSER_ARGS)
        self.assertNotIn("msSmartScreenProtection", YT._BROWSER_ARGS)
        self.assertNotIn("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", YT._BROWSER_ARGS)

    def test_even_playback_is_not_a_seek(self):
        load_at = 100.0
        for t in range(0, 61):
            self.assertFalse(YT.needs_reload(
                "dQw4w9WgXcQ", float(t), True, True,
                prev_vid="dQw4w9WgXcQ", prev_playing=True, prev_mute=True,
                load_start=0.0, load_at=load_at, shown=True, failed=False,
                now=load_at + t))

    def test_a_real_seek_reloads(self):
        self.assertTrue(YT.needs_reload(
            "dQw4w9WgXcQ", 40.0, True, True,
            prev_vid="dQw4w9WgXcQ", prev_playing=True, prev_mute=True,
            load_start=0.0, load_at=100.0, shown=True, failed=False,
            now=110.0))


class FakeView:
    def __init__(self, env, hwnd, profile, script, host):
        self.host = host
        self.urls = []
        self.shown = []
        self.closed = False

    def navigate(self, url):
        self.urls.append(url)

    def show(self, on):
        self.shown.append(on)

    def place(self, w, h, scale):
        pass

    def moved(self):
        pass

    def close(self):
        self.closed = True


def _qt_app():
    from PyQt6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(640, 360)
    return app, host


class LiveYtPaneLoad(unittest.TestCase):
    def setUp(self):
        self.app, self.host = _qt_app()
        self.views = []

        def make_view(*a, **k):
            v = FakeView(*a, **k)
            self.views.append(v)
            return v

        self.env_patch = mock.patch.object(YT, "with_env", lambda done: done(object(), None))
        self.view_patch = mock.patch("fling_webview2.View", make_view)
        self.env_patch.start()
        self.view_patch.start()
        self.states = []
        self.pane = YT.LiveYtPane(self.host, self.states.append)

    def tearDown(self):
        self.pane.close()
        self.host.deleteLater()
        self.view_patch.stop()
        self.env_patch.stop()

    def _open(self, start=0.0, playing=True, mute=True, vid="dQw4w9WgXcQ"):
        self.pane.set_video(vid, start, playing, mute=mute)
        self.pane.view_ready(None)
        self.pane.view_loaded(True)

    def test_sixty_seconds_of_even_playback_is_one_load(self):
        clock = [1000.0]
        with mock.patch.object(YT.time, "monotonic", lambda: clock[0]):
            self._open(0.0)
            self.assertTrue(self.pane.active)
            self.assertEqual(self.pane.loads, 1)
            for t in range(1, 61):
                clock[0] = 1000.0 + t
                self.pane.set_video("dQw4w9WgXcQ", float(t), True, mute=True)
            self.assertEqual(self.pane.loads, 1)
            self.assertEqual(self.views[0].urls.count(
                YT.embed_url("dQw4w9WgXcQ", 0.0, True, mute=True)), 1)

    def test_seek_reloads(self):
        clock = [50.0]
        with mock.patch.object(YT.time, "monotonic", lambda: clock[0]):
            self._open(0.0)
            clock[0] = 55.0
            self.pane.set_video("dQw4w9WgXcQ", 40.0, True, mute=True)
            self.pane.view_loaded(True)
            self.assertEqual(self.pane.loads, 2)

    def test_not_active_until_the_page_is_shown(self):
        self.pane.set_video("dQw4w9WgXcQ", 0.0, True, mute=True)
        self.assertFalse(self.pane.active)
        self.pane.view_ready(None)
        self.assertFalse(self.pane.active)
        self.pane.view_loaded(True)
        self.assertTrue(self.pane.active)
        self.assertIn("shown", self.states)

    def test_missing_webview_is_not_active(self):
        self.env_patch.stop()
        with mock.patch.object(YT, "with_env", lambda done: done(None, RuntimeError("WebView2 runtime missing"))):
            pane = YT.LiveYtPane(self.host, self.states.append)
            pane.set_video("dQw4w9WgXcQ", 0.0, True, mute=True)
            self.assertFalse(pane.active)
            self.assertTrue(pane.failed)
            self.assertIn("failed", self.states)
            pane.close()
        self.env_patch.start()

    def test_view_ready_error_is_not_active(self):
        self.pane.set_video("dQw4w9WgXcQ", 0.0, True, mute=True)
        self.pane.view_ready(RuntimeError("view"))
        self.assertFalse(self.pane.active)
        self.assertTrue(self.pane.failed)

    def test_close_stops_the_embed_sound(self):
        self._open(0.0, mute=False)
        view = self.views[0]
        self.pane.close()
        self.assertIn("about:blank", view.urls)
        self.assertTrue(view.closed)
        self.assertFalse(self.pane.active)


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
        st.conf["live_tour_done"] = True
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
                w._yt_pane.view_ready(None)
                self.assertFalse(w._yt_pane.active)
                self.assertTrue(hidden[-1])
                w._yt_pane.view_loaded(True)
                self.assertTrue(w._yt_pane.active)
                self.assertFalse(hidden[-1])
                self.assertEqual(w.status_text, w._yt_ok_note())
                self.assertFalse(st.conf.get("live_audio"))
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


if __name__ == "__main__":
    unittest.main()
