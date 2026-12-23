# SPDX-License-Identifier: MIT
"""The TV in Windows' media controls: what is shown, what a button does, and Windows' own part."""
import os
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QObject, pyqtSignal  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_smtc as SM  # noqa: E402

F = M.F


class TV(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.conf = {SM.SETTING: True}
        self.panel, self.yt_live, self.remote_ready, self.is_playing = "casting", False, False, True
        self.status = {"state": "PLAYING", "title": "Big Buck Bunny", "subtitle": "Blender", "content_id": "aqz-KE-bpKQ"}
        self.tv_app, self.device = None, {"name": "Living room", "ip": "192.0.2.20"}
        self.did = []
        note = lambda n: (lambda *a: self.did.append((n, *a)))
        self.media = types.SimpleNamespace(count=0, phase="idle", slideshow=False, slide_paused=False,
                                           next=note("file+"), prev=note("file-"))
        self.toggle_play, self.stop, self.tv_key = note("toggle"), note("stop"), note("key")
        self.yt_next, self.yt_prev = note("yt+"), note("yt-")
        self.bridge = types.SimpleNamespace(call=types.SimpleNamespace(emit=lambda f: f()))


class Fake:
    made = []

    def __init__(self, pressed):
        self.dead, self.shown, self.pressed = False, [], pressed
        Fake.made.append(self)

    def show(self, what):
        self.shown.append(what)

    def close(self):
        self.shown.append("closed")


class Logic(M.Base):
    def setUp(self):
        super().setUp()
        Fake.made, self.tv = [], TV()

    def test_off_starts_nothing(self):
        self.tv.conf = {}
        o = SM.Overlay(F, self.tv, Fake)
        self.tv.changed.emit()
        o.close()
        self.assertEqual(Fake.made, [])

    def test_follows_the_tv(self):
        SM.Overlay(F, self.tv, Fake)
        s = Fake.made[0]
        self.assertEqual((s.shown[0]["title"], s.shown[0]["playing"], s.shown[0]["skip"]), ("Big Buck Bunny", True, False))
        self.assertIn("Living room", s.shown[0]["text"])
        self.assertIn("aqz-KE-bpKQ", s.shown[0]["image"])
        for _ in range(5):
            self.tv.changed.emit()                          # the clock ticks: nothing new to tell Windows
        self.assertEqual(len(s.shown), 1)
        self.tv.is_playing = False
        self.tv.changed.emit()
        self.assertFalse(s.shown[-1]["playing"])
        self.tv.panel = "idle"
        self.tv.changed.emit()
        self.assertIsNone(s.shown[-1])                      # out: the media keys are the computer's again
        self.tv.panel, self.tv.conf = "casting", {}
        self.tv.changed.emit()
        self.assertEqual(len(s.shown), 3)                   # switched off: still out

    def test_not_available_here(self):
        o = SM.Overlay(F, self.tv, Fake)
        Fake.made[0].dead = True
        self.tv.is_playing = False
        self.tv.changed.emit()
        self.assertTrue(o.failed)
        self.assertEqual(len(Fake.made), 1)

    def test_buttons(self):
        tv = self.tv
        def do(b):
            tv.did.clear()
            SM.press(F, tv, b)
            return tv.did[:]
        self.assertEqual((do("pause"), do("play"), do("stop")), ([("toggle",)], [], [("stop",)]))
        tv.is_playing = False
        self.assertEqual((do("pause"), do("play")), ([], [("toggle",)]))
        self.assertEqual(do("next"), [])                    # no remote, no queue: nothing to skip with
        tv.remote_ready = True
        self.assertEqual((do("next"), do("prev")), ([("key", 87)], [("key", 88)]))
        tv.yt_live = True
        self.assertEqual((do("next"), do("prev")), ([("yt+",)], [("yt-",)]))
        tv.media.count, tv.media.phase = 3, "playing"
        self.assertEqual((do("next"), do("prev")), ([("file+",)], [("file-",)]))
        tv.panel = "idle"
        self.assertEqual(do("play"), [])

    def test_one_press_told_twice(self):
        """"Media keys control the TV" is on too: the key's own way has done it already, or does it now."""
        tv = self.tv
        tv.conf["tv_media_keys"] = True
        tv.rx = types.SimpleNamespace(hotkey_at=("play_pause", time.monotonic()))
        o = SM.Overlay(F, tv, Fake)
        o.press("pause")
        QTest.qWait(200)
        self.assertEqual(tv.did, [])
        o.press("pause")                                    # the other one comes second
        tv.rx.hotkey_at = ("play_pause", time.monotonic())
        QTest.qWait(200)
        self.assertEqual(tv.did, [])
        tv.rx.hotkey_at = ("play_pause", time.monotonic() - 5)
        o.press("pause")                                    # a click on the controls: no key at all
        QTest.qWait(200)
        self.assertEqual(tv.did, [("toggle",)])

    def test_the_remote_notes_its_keys(self):
        r = types.SimpleNamespace(s=types.SimpleNamespace(panel="idle", remote_ready=False, yt_live=False))
        F.R.Remote.hotkey(r, "play_pause")
        self.assertEqual(r.hotkey_at[0], "play_pause")


@unittest.skipUnless(sys.platform == "win32" and os.environ.get("FLING_TEST_DESKTOP"),
                     "shows up in this desktop's media controls: set FLING_TEST_DESKTOP=1")
class Windows(unittest.TestCase):
    """The real thing, for a moment."""
    def test_comes_and_goes(self):
        s = SM.Session(lambda b: None)
        self.assertTrue(s._ready.wait(5))
        self.assertFalse(s.dead)
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(a)):
            for what in ({"title": "Film \U0001F3AC \ud800 \0", "text": "TV", "image": "https://192.0.2.1/a.jpg",
                          "playing": True, "skip": True},
                         {"title": "", "text": "", "image": "", "playing": False, "skip": False}, None):
                s.show(what)
            s.close()
        self.assertFalse(s._thread.is_alive())
        self.assertEqual(out, [])


@unittest.skipUnless(sys.platform == "win32", "Windows")
class Handler(unittest.TestCase):
    """The object Windows calls: what it answers to, and that a bad call doesn't get out of it."""
    def test_interfaces(self):
        import ctypes
        h = SM._Handler(lambda b: None)
        for iid, ok in ((SM.HANDLER, True), ("00000000-0000-0000-c000-000000000046", True), (SM.URI, False)):
            out = SM.PTR(1)
            g = SM._guid(iid)
            hr = h._keep[0](h.ptr, ctypes.addressof(g), ctypes.byref(out))
            self.assertEqual((hr == 0, bool(out.value)), (ok, ok), iid)


if __name__ == "__main__":
    unittest.main()
