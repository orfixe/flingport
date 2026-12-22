# SPDX-License-Identifier: MIT
"""The pinned remote's saved geometry (fling_pin): read back, kept on the visible screens.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_pin as PIN  # noqa: E402

ONE = [(0, 0, 1920, 1040)]
TWO = [(0, 0, 1920, 1040), (1920, 0, 1280, 984)]


class PinTest(unittest.TestCase):
    def test_conf_round_trip(self):
        p = PIN.pin_conf({"pinned": {"x": 100, "y": 200, "w": 260, "h": 340, "top": True, "on": True}})
        self.assertEqual(p, {"x": 100, "y": 200, "w": 260, "h": 340, "top": True, "on": True})
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (100, 200, 260, 340))

    def test_bad_conf(self):
        for bad in (None, 5, "x", [], {"x": "1", "y": None, "w": True, "h": float("nan"), "top": 1, "on": "yes"}):
            p = PIN.pin_conf({"pinned": bad})
            self.assertEqual(p, {"x": None, "y": None, "w": None, "h": None, "top": False, "on": False})
            self.assertIsNone(PIN.clamp_geometry(p, ONE, (260, 340)))
        self.assertFalse(PIN.pin_conf({})["on"])

    def test_no_size_saved(self):
        p = PIN.pin_conf({"pinned": {"x": 10, "y": 20}})
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (10, 20, 260, 340))

    def test_clamped_into_screen(self):
        p = {"x": 1800, "y": 1000, "w": 260, "h": 340}
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (1660, 700, 260, 340))
        p = {"x": -500, "y": -90, "w": 260, "h": 340}
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (0, 0, 260, 340))

    def test_second_screen(self):
        p = {"x": 2100, "y": 100, "w": 300, "h": 400}
        self.assertEqual(PIN.clamp_geometry(p, TWO, (260, 340)), (2100, 100, 300, 400))
        p = {"x": 3100, "y": 900, "w": 300, "h": 400}          # hangs off the second screen
        self.assertEqual(PIN.clamp_geometry(p, TWO, (260, 340)), (2900, 584, 300, 400))

    def test_screen_gone(self):
        p = {"x": 2100, "y": 100, "w": 300, "h": 400}
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (1620, 100, 300, 400))

    def test_size_limits(self):
        p = {"x": 0, "y": 0, "w": 50, "h": 9000}
        self.assertEqual(PIN.clamp_geometry(p, ONE, (260, 340)), (0, 0, PIN.MIN_W, 1040))

    def test_no_screens(self):
        self.assertIsNone(PIN.clamp_geometry({"x": 0, "y": 0, "w": 260, "h": 340}, [], (260, 340)))


class KeysFitTest(unittest.TestCase):
    """The keys scale with the window: at any size the ring, Back / Home and the tiles stay whole."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("FLING_NO_GUARD", "1")
        home = tempfile.mkdtemp(prefix="fling-test-")
        cls._env = {k: os.environ.get(k) for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                                                   "XDG_CACHE_HOME", "FLING_PROFILE")}
        for k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            os.environ[k] = home                            # never the user's fling.json / TVs
        os.environ["FLING_PROFILE"] = home
        from PyQt6.QtWidgets import QApplication
        import fling_app as F
        cls.F = F
        cls.app = QApplication.instance() or QApplication([])
        F.T = F.Theme(cls.app, {})
        PIN.bind(F)
        cls._state = {n: getattr(F.State, n) for n in ("refresh", "scan", "check_online")}
        for n in cls._state:
            setattr(F.State, n, lambda *a, **k: None)

    @classmethod
    def tearDownClass(cls):
        # as it was for the test files that run after this one: they use the real State and their own profile
        for n, fn in cls._state.items():
            setattr(cls.F.State, n, fn)
        for k, v in cls._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def window(self, apps):
        F = self.F
        st = F.State()
        tv = {"name": "Demo", "ip": "192.0.2.20"}
        st.devices, st.device, st.online = [tv], tv, {tv["ip"]: True}
        st.atv.paired = lambda host: True
        st.adb_ok = lambda *a, **k: False
        st.catt_ok = True
        st.tv_volume = {"level": 20, "max": 100, "muted": False}
        st.conf["tv_prefs"] = {F.R.tv_id(st): {"apps": [{"name": n, "pkg": "app." + str(i)}
                                                         for i, n in enumerate(apps)]}}
        w = PIN.PinnedRemote(st)
        w._save = lambda: None                              # nothing is written from a test
        self.addCleanup(w.deleteLater)
        return w

    def test_the_measure_sees_back_and_home_grow(self):
        w = self.window(["YouTube"])
        (aw, bw), (ah, bh) = w._fit[w.pad]
        back = w._dpad["back"]
        w._set_scale(2.0)
        self.assertGreaterEqual(2 * aw + bw, 2 * back.width() + 8)      # both wide keys and their gap
        self.assertGreaterEqual(2 * ah + bh, back.height() + w.pad.findChild(self.F.DPadRing).height())

    def test_keys_stay_whole_at_every_size(self):
        w = self.window(["YouTube", "YouTube Music", "Prime Video", "Gallery", "Plex"])
        ring, back, home = w.pad.findChild(self.F.DPadRing), w._dpad["back"], w._dpad["home"]
        w.show()
        self.addCleanup(w.hide)
        for size in ((PIN.MIN_W, PIN.MIN_H), w.default_size(), (300, 420), (420, 560), (640, 420), (700, 900)):
            w.resize(*size)
            for _ in range(5):                              # the resize, the tiles built again, the layout
                self.app.processEvents()
            at = f"{size} k={w._k}"
            self.assertGreaterEqual(w.height(), w.minimumHeight(), at)     # too low for its tiles: it grows
            self.assertLessEqual(w.pad.sizeHint().width(), w.body.width() + 1, at)
            self.assertLessEqual(home.geometry().right(), w.pad.width(), at)
            self.assertGreaterEqual(back.x(), 0, at)
            self.assertLess(ring.geometry().bottom(), back.y(), at)         # Back never lies on the ring
            self.assertLess(back.geometry().right(), home.x(), at)
            self.assertLessEqual(w.grid.tile_h, round(24 * PIN.TILE_K), at)

    def test_a_long_name_gets_a_wider_tile(self):
        w = self.window(["YouTube", "YouTube Music Premium"])
        self.assertEqual(w._per_row(420), 2)
        w2 = self.window(["A", "B"])
        self.assertEqual(w2._per_row(420), 5)


if __name__ == "__main__":
    unittest.main()
