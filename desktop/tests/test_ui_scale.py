# SPDX-License-Identifier: MIT
"""The interface scale (conf "ui_scale") → QT_SCALE_FACTOR before Qt loads, and its row in
Settings → Appearance. Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_platform as P  # noqa: E402


class UiScaleTest(unittest.TestCase):
    def test_default_and_bounds(self):
        self.assertEqual(P.ui_scale({}), 1.0)
        self.assertEqual(P.ui_scale({"ui_scale": 1.25}), 1.25)
        self.assertEqual(P.ui_scale({"ui_scale": "1.5"}), 1.5)
        self.assertEqual(P.ui_scale({"ui_scale": 9}), 2.5)
        self.assertEqual(P.ui_scale({"ui_scale": 0.1}), 0.75)
        for bad in ("big", None, [], True, float("nan")):
            self.assertEqual(P.ui_scale({"ui_scale": bad}), 1.0, bad)
        self.assertEqual(P.ui_scale([]), 1.0)

    def test_offered_scales(self):
        self.assertIn(1.0, P.UI_SCALES)
        self.assertEqual(list(P.UI_SCALES), sorted(P.UI_SCALES))
        self.assertTrue(all(P.ui_scale({"ui_scale": k}) == k for k in P.UI_SCALES))

    def test_reads_the_conf_file(self):
        with tempfile.TemporaryDirectory() as d:
            conf = os.path.join(d, "fling.json")
            with mock.patch.object(P, "CONF", conf):
                self.assertEqual(P.ui_scale(), 1.0)          # no file yet
                with open(conf, "w", encoding="utf-8-sig") as f:
                    json.dump({"ui_scale": 1.5}, f)
                self.assertEqual(P.ui_scale(), 1.5)
                with open(conf, "w", encoding="utf-8") as f:
                    f.write("{broken")
                self.assertEqual(P.ui_scale(), 1.0)


class SystemTextSizeTest(unittest.TestCase):
    """Windows' "Text size" (Accessibility) until a scale is chosen in FlingPort."""

    def pct(self, value):
        import types
        reg = types.SimpleNamespace(HKEY_CURRENT_USER=0, OpenKey=mock.MagicMock(),
                                    QueryValueEx=mock.Mock(side_effect=value) if isinstance(value, Exception)
                                    else mock.Mock(return_value=(value, 4)))
        return mock.patch.dict(sys.modules, {"winreg": reg}), mock.patch.object(P, "IS_WIN", True)

    def test_followed_until_a_scale_is_chosen(self):
        for value, want in ((100, 1.0), (120, 1.25), (150, 1.5), (225, 2.0), ("x", 1.0), (OSError(), 1.0)):
            a, b = self.pct(value)
            with self.subTest(value=value), a, b:
                self.assertEqual(P.ui_scale({}), want)
                self.assertEqual(P.ui_scale({"ui_scale": 1.0}), 1.0)
                self.assertEqual(P.ui_scale({"ui_scale": 1.25}), 1.25)


class PrepareEnvTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.conf = os.path.join(self.dir.name, "fling.json")
        for p in (mock.patch.object(P, "CONF", self.conf), mock.patch.object(P, "IS_LINUX", False),
                  mock.patch.object(P, "IS_WIN", False)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.dir.cleanup)

    def _run(self, scale=None, env=None):
        if scale is not None:
            with open(self.conf, "w", encoding="utf-8") as f:
                json.dump({"ui_scale": scale}, f)
        with mock.patch.dict(os.environ, env or {}, clear=True):
            P.prepare_qt_env()
            return dict(os.environ)

    def test_unset_leaves_qt_alone(self):
        self.assertNotIn("QT_SCALE_FACTOR", self._run())
        self.assertNotIn("QT_SCALE_FACTOR", self._run(1.0))

    def test_user_scale(self):
        self.assertEqual(self._run(1.5)["QT_SCALE_FACTOR"], "1.5")

    def test_multiplies_the_system_value(self):
        self.assertEqual(self._run(1.5, {"QT_SCALE_FACTOR": "2"})["QT_SCALE_FACTOR"], "3")
        self.assertEqual(self._run(1.0, {"QT_SCALE_FACTOR": "2"})["QT_SCALE_FACTOR"], "2")

    def test_restart_does_not_compound(self):
        first = self._run(1.5)
        again = self._run(1.5, first)               # the restarted FlingPort inherits the environment
        self.assertEqual(again["QT_SCALE_FACTOR"], "1.5")
        back = self._run(1.0, again)                # and going back to 100 % undoes it
        self.assertNotIn("QT_SCALE_FACTOR", back)
        with_system = self._run(1.25, self._run(1.5, {"QT_SCALE_FACTOR": "2"}))
        self.assertEqual(with_system["QT_SCALE_FACTOR"], "2.5")

    def test_a_new_value_after_ours_wins(self):
        # a process that ran prepare_qt_env (the test runner) starts a child with its own factor
        env = self._run(1.0)
        env["QT_SCALE_FACTOR"] = "1.5"
        self.assertEqual(self._run(1.0, env)["QT_SCALE_FACTOR"], "1.5")
        env = self._run(1.25)
        env["QT_SCALE_FACTOR"] = "2"
        self.assertEqual(self._run(1.25, env)["QT_SCALE_FACTOR"], "2.5")

    def test_restart_chain_through_windows_environment(self):
        # Windows drops a variable whose value is "" from the environment a child gets: the chain
        # 100 % → 200 % → 85 % lost FLING_SCALE_BASE and the third FlingPort ran at 2 × 0.85.
        def windows(env):
            return {k: v for k, v in env.items() if v != ""}
        env = windows(self._run(None))                           # first start: nothing chosen
        env = windows(self._run(2.0, env))
        self.assertEqual(env["QT_SCALE_FACTOR"], "2")
        env = windows(self._run(0.85, env))
        self.assertEqual(env["QT_SCALE_FACTOR"], "0.85")
        env = windows(self._run(1.0, env))
        self.assertNotIn("QT_SCALE_FACTOR", env)
        env = windows(self._run(1.5, {**env, "QT_SCALE_FACTOR": "2"}))   # a new system value still wins
        self.assertEqual(env["QT_SCALE_FACTOR"], "3")

    def test_restart_chain_through_real_children(self):
        # the same through real processes: each FlingPort sets its environment like at start,
        # writes the next scale (Settings) and starts the next one, which inherits that environment
        import subprocess
        code = """if 1:
            import json, os, subprocess, sys
            code, here, conf, scales = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
            sys.path.insert(0, here)
            import fling_platform as P
            P.IS_LINUX = False
            P.CONF = conf
            P.prepare_qt_env()
            print(os.environ.get("QT_SCALE_FACTOR", "-"), flush=True)
            if scales:
                with open(conf, "w", encoding="utf-8") as f:
                    json.dump({"ui_scale": float(scales[0])}, f)
                subprocess.run([sys.executable, "-c", code, code, here, conf, *scales[1:]], timeout=60)
            """
        with open(self.conf, "w", encoding="utf-8") as f:
            json.dump({}, f)
        env = {k: v for k, v in os.environ.items()
               if k not in ("QT_SCALE_FACTOR", "FLING_UI_SCALE_BASE", "FLING_UI_SCALE_SET")}
        out = subprocess.run([sys.executable, "-c", code, code, os.path.join(os.path.dirname(__file__), ".."),
                              self.conf, "2.0", "0.85", "1.0"],
                             env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(out.stdout.split(), ["-", "2", "0.85", "-"], out.stderr)

    def test_heals_the_environment_of_0_13_2(self):
        # what 0.13.2 left in a FlingPort restarted 100 % → 200 % → 85 % on Windows (and passed on
        # to its restarts and to an update's setup): its own 2 taken for the system's
        stuck = {"QT_SCALE_FACTOR": "1.7", "FLING_SCALE_SET": "1.7", "FLING_SCALE_BASE": "2"}
        with mock.patch.object(P, "IS_WIN", True):
            env = self._run(0.85, stuck)
        self.assertEqual(env["QT_SCALE_FACTOR"], "0.85")
        self.assertNotIn("FLING_SCALE_BASE", env)
        self.assertNotIn("FLING_SCALE_SET", env)
        # elsewhere its base was kept right: a real system 2 stays
        self.assertEqual(self._run(0.85, stuck)["QT_SCALE_FACTOR"], "1.7")
        # and a value set after it is a new base, as always
        with mock.patch.object(P, "IS_WIN", True):
            self.assertEqual(self._run(1.0, {**stuck, "QT_SCALE_FACTOR": "1.5"})["QT_SCALE_FACTOR"], "1.5")

    def test_per_screen_list_is_left(self):
        env = self._run(1.5, {"QT_SCALE_FACTOR": "1;2"})
        self.assertEqual(env["QT_SCALE_FACTOR"], "1;2")

    def test_linux_xwayland(self):
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "_xwayland_scale", lambda: 2.0):
            env = self._run(1.25)
            self.assertEqual(env["QT_SCALE_FACTOR"], "2.5")
            self.assertEqual(env["QT_FONT_DPI"], "96")
            self.assertEqual(env["QT_QPA_PLATFORM"], "xcb")
            self.assertEqual(self._run(1.25, env)["QT_SCALE_FACTOR"], "2.5")   # restarted: still once

    def test_linux_wayland_without_xwayland(self):
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "IS_WIN", False):
            env = self._run(env={"WAYLAND_DISPLAY": "wayland-0"})
            self.assertEqual(env["QT_QPA_PLATFORM"], "wayland")

    def test_linux_kde_wayland_keeps_xcb(self):
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "IS_WIN", False):
            env = self._run(env={"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"})
            self.assertEqual(env["QT_QPA_PLATFORM"], "xcb")

    def test_linux_platform_already_set_is_kept(self):
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "IS_WIN", False):
            env = self._run(env={"QT_QPA_PLATFORM": "wayland", "DISPLAY": ":0"})
            self.assertEqual(env["QT_QPA_PLATFORM"], "wayland")


class SettingsRowTest(unittest.TestCase):
    """Settings → Appearance → Scale: picked, applied (with a restart) and cancelled like the theme."""

    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        import fling_app as F
        import fling_settings as S
        cls.app = QApplication.instance() or QApplication([])
        cls.F, cls.S = F, S

    def setUp(self):
        from PyQt6.QtWidgets import QWidget
        self.F.T = self.F.Theme(self.app, {"theme": "dark"})
        self.S.F = self.F
        w = self.S.SettingsWindow.__new__(self.S.SettingsWindow)
        QWidget.__init__(w)
        w.state = mock.Mock(conf={"theme": "dark", "ui_scale": 1.25}, devices=[])
        self.saved, self.restarts = {}, []
        w._save = lambda **k: self.saved.update(k)
        w._restart_into = self.restarts.append
        self.page = w._page_appearance()
        self.w = w
        self.addCleanup(lambda: (self.page.deleteLater(), w.look_bar.deleteLater(), w.deleteLater()))

    def test_offers_the_saved_scale(self):
        w = self.w
        self.assertEqual(w.saved["ui_scale"], 1.25)
        self.assertIn(1.0, w.scales)
        self.assertIn(1.25, w.scales)
        self.assertEqual(w.scale_seg._idx, w.scales.index(1.25))
        self.assertEqual([b.text() for b in w.scale_seg._b], [f"{round(k * 100)}%" for k in w.scales])

    def test_pick_apply_and_cancel(self):
        w = self.w
        w.scale_seg._b[w.scales.index(1.0)].click()
        self.assertEqual(w.pend["ui_scale"], 1.0)
        self.assertNotEqual(w.pend, w.saved)
        w._cancel()
        self.assertEqual(w.pend["ui_scale"], 1.25)
        self.assertEqual(w.scale_seg._idx, w.scales.index(1.25))
        w._apply()
        self.assertEqual((self.saved, self.restarts), ({}, []))   # nothing changed: no restart
        w.scale_seg._b[w.scales.index(1.0)].click()
        w._apply()
        self.assertIsNone(self.saved["ui_scale"])                 # 100 %: the key goes away
        self.assertEqual(self.restarts, ["appearance"])
        self.saved.clear()
        w.scale_seg._b[0].click()
        w._apply()
        self.assertEqual(self.saved["ui_scale"], w.scales[0])

    def test_big_scales_only_when_settings_still_fit(self):
        from PyQt6.QtCore import QRect

        class Screen:
            def __init__(self, wd, ht):
                self.r = QRect(0, 0, wd, ht)

            def availableGeometry(self):
                return self.r
        w = self.w
        with mock.patch.object(self.S.QGuiApplication, "primaryScreen", lambda: Screen(1600, 900)):
            w.saved["ui_scale"] = 1.0
            self.assertEqual(w._scales(), [0.85, 1.0, 1.1, 1.25, 1.5, 1.75])     # 900 / 2 < 460
            w.saved["ui_scale"] = 1.3                                             # set by hand: kept
            self.assertIn(1.3, w._scales())
        with mock.patch.object(self.S.QGuiApplication, "primaryScreen", lambda: None):
            w.saved["ui_scale"] = 1.0
            self.assertEqual(w._scales(), list(P.UI_SCALES))


if __name__ == "__main__":
    unittest.main()
