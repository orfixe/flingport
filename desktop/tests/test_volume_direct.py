# SPDX-License-Identifier: MIT
"""The volume of a TV chosen itself (a Samsung, an LG: no box): its real level and mute, one poll
only while a window shows it, nothing carried over between TVs, and plain keys when it tells none.
No TV, no network. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402  (its own profile, offscreen)
import test_tvaudio as TT  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import fling_actions as ACT  # noqa: E402
import fling_samsung as SV  # noqa: E402
import fling_tvaudio as TA  # noqa: E402

F = M.F
SAMSUNG, LG, ROKU, BOX = TT.SAMSUNG, TT.LG, TT.ROKU, TT.BOX


class Link:
    """A Samsung remote: what it was asked to send."""
    def __init__(self, state="ready"):
        self.state, self.sent, self.closed, self.tv = state, [], 0, None

    def key(self, code, cmd="Click"):
        self.sent.append((code, cmd))
        return True

    def connect_to(self, tv):
        self.state, self.tv = "connecting", tv

    def close(self):
        self.closed += 1
        self.state = "off"


class Hub:
    def __init__(self):
        self.samsung, self.keys, self.busy, self.ups = Link(), [], False, 0

    ready = property(lambda self: self.samsung.state == "ready")

    def keys_busy(self):
        return self.busy

    def key(self, code):
        self.keys.append(code)

    def link_up(self):
        self.ups += 1


class Direct(unittest.TestCase):
    """TvAudio on a state whose chosen TV can change; `answer` is what every Samsung says."""

    def setUp(self):
        F.T = F.Theme(M.APP, {})
        self.answer, self.asked, self.takes = (23, False), [], True
        self.webos = TT.FakeBackend("webos", level=30)
        self.panel = True

        def read(ip):
            self.asked.append(ip)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

        def put(ip, level):
            if self.takes:
                self.answer = (level, self.answer[1])
            return self.takes
        self.F = TT.FakeF()
        for p in (mock.patch.object(SV, "F", self.F), mock.patch.object(TA, "read_volume", read),
                  mock.patch.object(TA, "set_volume_direct", put),
                  mock.patch.object(TA.NT, "volume_backend",
                                    lambda k: {"webos": self.webos, "roku": TT.FakeBackend("roku", False, False)}.get(k)),
                  mock.patch.object(TA.NT, "upnp_renderer", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def make(self, device, token=True):
        conf = {"samsung": {"tokens": {SAMSUNG["mac"]: "tok"} if token else {}, "webos_keys": {LG["ip"]: "key"}}}
        s = TT.FakeState(conf, [SAMSUNG, LG], dict(device))
        s.sv, s.status, s.volume, s.remote_ready = Hub(), {}, 50, True
        s._tv_vol_want = None
        s.panel_visible = lambda: self.panel
        if SV.is_sv(device):
            s.tv_volume, s.tv_paired = None, False
        s.tv_key = s.sv.key
        s.toggle_tv_mute = lambda: s.tv_key(164)
        a = s.tva = TA.TvAudio(s)
        a._poll.stop()
        a.remote = Link("off")
        self.out = None                                      # a list: answers wait in it
        a.bridge.run = lambda work, cb: (cb(SV._safe(work)) if self.out is None
                                         else self.out.append((SV._safe(work), cb)))
        a._serial = lambda work, cb: cb(SV._safe(work))
        a._cec[BOX["ip"]] = 240
        a._cec_at[BOX["ip"]] = a._box_at = time.monotonic()
        self.addCleanup(a._after_key.stop)
        self.addCleanup(a._box_timer.stop)
        self._alive = getattr(self, "_alive", []) + [a]
        return s, a

    def choose(self, s, device):
        s.device = dict(device)
        s.tv_volume, s.tv_paired = ({"level": 15, "max": 15}, True) if device is BOX else (None, False)
        s.tva.switched()

    def shown(self, s):
        r = F.VolumeRow(s)
        self.addCleanup(r.deleteLater)
        r.sync()
        return r.num.text(), r.icon, r.slider.value(), r.slider.isEnabled()

    def test_a_samsung_chosen_itself_shows_its_level(self):
        s, a = self.make(SAMSUNG)
        self.assertTrue(F.volume_asked(s))                   # asked: "…", not 50 and not the keys
        self.assertEqual(self.shown(s), ("…", "spk", 0, False))
        a.opened()
        self.assertEqual(F.tv_volume_known(s)["level"], 23)
        self.assertEqual(self.shown(s), ("23%", "spk_wave", 23, True))
        self.assertEqual(ACT.level(s), (23, False))          # the bridge, actions, the mini apps
        s.remote_ready = False                               # its key link is down, the level is still told
        self.assertEqual(ACT.level(s), (23, False))
        F.set_loudness(s, 40)
        self.assertEqual((a.level, self.answer[0]), (40, 40))

    def test_an_lg_too_and_a_roku_keeps_the_keys(self):
        s, a = self.make(LG)
        a.opened()
        self.assertEqual(self.shown(s)[0], "30%")
        F.set_loudness(s, 12)
        self.assertEqual((self.webos.sets, a.level), ([12], 12))
        self.choose(s, ROKU)
        a.opened()
        self.assertEqual((F.tv_volume_known(s), F.volume_asked(s), ACT.level(s)), (None, False, (None, None)))

    def test_nothing_is_asked_of_a_samsung_that_did_not_allow_flingport(self):
        s, a = self.make(SAMSUNG, token=False)
        s.sv.samsung.state = "waiting"
        a.opened()
        self.assertEqual((self.asked, F.volume_asked(s)), ([], False))
        s.sv.samsung.state = "ready"                         # allowed now (a 2016 set gives no token)
        a._tick()
        self.assertEqual(a.level, 23)

    def test_polled_only_while_a_window_shows_it(self):
        s, a = self.make(SAMSUNG)
        self.panel = False
        for _ in range(5):
            a._tick()
        self.assertEqual(self.asked, [])
        w = QWidget()
        self.addCleanup(w.deleteLater)
        w.show()
        a.watch(w)                                           # the pinned remote
        a._tick()
        self.assertEqual(len(self.asked), 2)
        self.panel = True                                    # and the panel with it: still one read a tick
        a._tick()
        self.assertEqual(len(self.asked), 3)
        self.panel = False
        w.hide()
        a._tick()
        self.assertEqual(len(self.asked), 3)

    def test_chosen_in_an_open_panel_it_is_asked_at_once(self):
        for self.panel, reads in ((True, 1), (False, 0)):
            s, a = self.make(BOX)
            a._reach_at = time.monotonic()
            self.asked.clear()
            self.choose(s, SAMSUNG)
            QTest.qWait(30)
            self.assertEqual(len(self.asked), reads)

    def test_one_read_at_a_time(self):
        s, a = self.make(SAMSUNG)
        self.out = []
        a.opened()
        a.opened()
        a._tick()
        self.assertEqual(len(self.asked), 1)

    def test_no_answer_ends_in_the_keys_and_is_asked_less_often(self):
        s, a = self.make(SAMSUNG)
        self.answer = OSError("off")
        a.opened()
        self.assertEqual((F.volume_asked(s), F.tv_volume_known(s), ACT.level(s)), (False, None, (None, None)))
        for _ in range(5):
            a._tick()
        self.assertEqual(len(self.asked), 2)
        self.answer = (9, False)                             # turned on again
        a._miss_at -= TA._BACK_OFF
        a._tick()
        self.assertEqual(a.level, 9)

    def test_box_then_the_samsung_itself_then_the_box(self):
        """The same TV both ways: asked anew each time, late answers dropped, one key link."""
        s, a = self.make(BOX)
        a._reach = {SAMSUNG["ip"]: True}
        a._reach_at = time.monotonic()
        a.opened()
        self.assertEqual(a.level, 23)
        a.remote.state = "ready"
        self.out, self.answer = [], (60, True)
        a._tick()                                            # a read is out for the box's TV…
        late = self.out[:]
        self.choose(s, SAMSUNG)                              # …when the TV itself is chosen
        self.assertEqual(a.remote.closed, 1)
        self.assertTrue(F.volume_asked(s))
        for res, cb in late:
            cb(res)
        self.assertIsNone(F.tv_volume_known(s))
        self.out, self.answer = None, (24, False)
        a.opened()
        self.assertEqual((a.level, a.muted), (24, False))
        self.assertIsNone(a.box_volume())
        self.choose(s, BOX)
        self.assertIsNone(F.tv_volume_known(s))              # neither the 24 nor the box's own 15 of 15
        self.assertTrue(F.volume_asked(s))
        self.asked.clear()
        a.opened()
        self.assertEqual((a.level, len(self.asked)), (24, 1))

    def test_mute_as_the_tv_says_it(self):
        s, a = self.make(SAMSUNG)
        a.opened()
        self.answer = (23, True)                             # muted with the TV's own remote
        a._tick()
        self.assertEqual(self.shown(s)[:2], ("23%", "spk_slash"))
        self.answer = (23, None)                             # the mute question got lost
        a._tick()
        self.assertTrue(a.muted)
        self.answer = (0, False)                             # silent, but not muted
        a._tick()
        self.assertEqual(self.shown(s)[:2], ("0%", "spk"))
        self.choose(s, LG)
        self.assertFalse(a.muted)

    def test_a_key_is_followed_by_one_read(self):
        s, a = self.make(SAMSUNG)
        self.panel = False
        for _ in range(6):
            a.pressed()
        self.assertEqual(self.asked, [])
        QTest.qWait(TA._KEY_READ_MS + 150)
        self.assertEqual(len(self.asked), 1)

    def test_a_key_while_the_level_is_being_set(self):
        s, a = self.make(SAMSUNG)
        a.opened()
        self.out = []
        a.set_level(40)
        a.pressed()
        res, cb = self.out.pop()
        cb(res)                                              # was set_level(None): an error
        self.assertEqual((a.level, a.want), (40, None))

    def test_a_poll_begun_before_the_set_does_not_put_the_old_level_back(self):
        s, a = self.make(SAMSUNG)
        a.opened()
        self.out = []
        a._tick()
        (old, cb), self.out = self.out[0], None
        time.sleep(0.02)
        a.set_level(41)
        cb(old)
        self.assertEqual(a.level, 41)

    def test_a_held_key_is_let_go_before_the_link_closes(self):
        s, a = self.make(SAMSUNG)
        a.opened()
        self.takes = False                                   # SetVolume refused: the TV's own keys
        a.set_level(60)
        self.assertEqual(s.sv.samsung.sent, [("KEY_VOLUP", "Press")])
        self.assertEqual(a.remote.sent, [])                  # over the panel's link, no second one
        self.choose(s, BOX)
        self.assertEqual(s.sv.samsung.sent[-1], ("KEY_VOLUP", "Release"))
        QTest.qWait(700)
        self.assertEqual(len(s.sv.samsung.sent), 2)
        self.assertEqual(a.remote.sent, [])

    # --- the keys for a TV that tells no level

    def keys(self, s):
        w = F.VK.row(s)
        self.addCleanup(w.deleteLater)
        w.resize(236, 26)
        w.show()
        return w

    def test_no_slider_and_the_mute_key_has_its_word(self):
        s, a = self.make(ROKU)
        w = self.keys(s)
        self.assertEqual(w.findChildren(F.SlimSlider), [])
        self.assertEqual(w.mute.text().strip(), F.tr("Без звука"))
        w.mute.click()
        w.down.click()
        w.up.click()
        self.assertEqual(s.sv.keys, [164, 25, 24])

    def test_held_it_repeats_and_stops_with_the_finger(self):
        s, a = self.make(ROKU)
        w = self.keys(s)
        left = F.Qt.MouseButton.LeftButton
        QTest.mousePress(w.up, left)
        QTest.qWait(900)
        n = len(s.sv.keys)
        self.assertGreaterEqual(n, 3)
        QTest.mouseRelease(w.up, left)
        QTest.qWait(300)
        self.assertEqual(len(s.sv.keys), n)

    def test_a_slow_tv_gets_no_queue_of_repeats(self):
        s, a = self.make(ROKU)
        s.sv.busy = True
        w = self.keys(s)
        left = F.Qt.MouseButton.LeftButton
        for _ in range(2):
            QTest.mousePress(w.up, left)
            QTest.qWait(700)
            QTest.mouseRelease(w.up, left)
        self.assertEqual(s.sv.keys, [24, 24])                # each press, none of the repeats

    def test_another_tv_under_the_finger_gets_nothing(self):
        s, a = self.make(ROKU)
        w = self.keys(s)
        QTest.mousePress(w.up, F.Qt.MouseButton.LeftButton)
        s.device = dict(LG)
        QTest.qWait(700)
        self.assertEqual((s.sv.keys, w.up.isDown()), ([24], False))


class HubBusy(unittest.TestCase):
    def test_a_link_that_is_down_or_behind_is_busy(self):
        import queue
        r = Link()
        hub = mock.Mock(remote=r)
        self.assertFalse(SV.Hub.keys_busy(hub))
        r._q = queue.Queue()
        self.assertFalse(SV.Hub.keys_busy(hub))
        r._q.put(1)
        self.assertTrue(SV.Hub.keys_busy(hub))
        r._q.get()
        r.state = "connecting"
        self.assertTrue(SV.Hub.keys_busy(hub))


if __name__ == "__main__":
    unittest.main()
