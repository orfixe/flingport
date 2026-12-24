# SPDX-License-Identifier: MIT
"""One output, one scale, one slider: what is read, shown and sent is the same output's, whichever way it goes; a
TV that is away is not replaced by the box; nothing but a finger or a key makes anything louder. No real TV: the
answers are given here by hand. Run: desktop/tests/run-windows.sh test_volume_outputs"""
import os
import sys
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import test_first_use as FU  # noqa: E402   the panel on demo data
import test_tvaudio as TT  # noqa: E402     the fake state, backends and box
import fling_actions as ACT  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_tvaudio as TA  # noqa: E402

F, P = FU.F, FU.P
setUpModule = FU.setUpModule
BOX, LG, ROKU = TT.BOX, TT.LG, TT.ROKU


class Given(unittest.TestCase):
    """The controller by itself, as the owner's script calls it."""

    def test_a_level_goes_out_on_the_scale_it_was_read_on(self):
        for top, value in ((15, 9), (25, 21), (60, 60), (100, 60), (100, 0), (100, 100)):
            with self.subTest(top=top, value=value):
                t = types.SimpleNamespace(_box=lambda: dict(ip="192.0.2.1"), cec_on=lambda: False, box_level=None, box_max=None,
                                          _box_timer=mock.Mock(), _box_sending=False,
                                          s=types.SimpleNamespace(tv_paired=True, tv_volume=dict(level=5, max=top),
                                                                  set_tv_volume=mock.Mock(), adb_ok=lambda: False))
                t.box_volume = lambda: TA.TvAudio.box_volume(t)
                self.assertEqual(t.box_volume()["max"], top)
                TA.TvAudio.set_box(t, value)
                TA.TvAudio._send_box(t)
                t.s.set_tv_volume.assert_called_once_with(value)


class Audio(unittest.TestCase):
    """The real TvAudio with a box, answered at once and in this thread."""

    def setUp(self):
        self.F = TT.FakeF()
        self.sv_f = TA.SV.F
        TA.SV.F = self.F
        self.addCleanup(lambda: setattr(TA.SV, "F", self.sv_f))
        self.fake = TT.FakeBackend("webos", level=30)
        self.fakes = {"webos": self.fake}
        for p in (mock.patch.object(NT, "volume_backend", lambda k: self.fakes.get(k), create=True),
                  mock.patch.object(NT, "upnp_renderer", lambda ip, timeout=2.5: None, create=True),
                  mock.patch.object(TA.time, "sleep", lambda _s: None)):
            p.start(); self.addCleanup(p.stop)

    def make(self, tvs=(LG,), vendor=0x00E091):
        conf = {"samsung": {"tokens": {}, "webos_keys": {LG["ip"]: "key"}, "tvs": []}}
        s = TT.FakeState(conf, [dict(t) for t in tvs], dict(BOX))
        s.sent, s._tv_vol_want = [], None
        s.set_tv_volume = s.sent.append
        a = TA.TvAudio(s)
        a._poll.stop()
        self.addCleanup(a._box_timer.stop)
        run = lambda work, cb: cb(TA.SV._safe(work))
        a.bridge.run, a._serial = run, run
        a._cec[BOX["ip"]], a._cec_at[BOX["ip"]] = vendor, time.monotonic()
        return a, s

    def adb(self, *levels, top=15):
        """What the box answers over ADB, read after read; the last one stays."""
        said = list(levels)

        def cmd(ip, args, timeout=20):
            self.F.cmds.append((ip, list(args)))
            v = (said.pop(0) if len(said) > 1 else said[0]) if "media_session" in args else ""
            out = f"volume is {v} in range [0..{top}]" if isinstance(v, int) else ""
            return types.SimpleNamespace(stdout=out, stderr="", returncode=0)
        self.F.adb_cmd = cmd

    def keys(self):
        return [k for _ip, a in self.F.cmds if "keyevent" in a for k in a[a.index("keyevent") + 1:]]

    # ---- the box's own
    def test_no_level_known_nothing_sent(self):
        a, s = self.make()
        s.tv_volume = None
        self.assertFalse(a.set_box(15))
        self.assertIsNone(a.box_want)
        self.assertFalse(a._box_timer.isActive())

    def test_the_way_to_the_box_changed_before_it_went(self):
        a, s = self.make()
        s.adb_ok = lambda: False
        s.tv_volume = {"level": 20, "max": 100}
        self.assertTrue(a.set_box(60))
        s.adb_ok = lambda: True
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()    # ADB came: 0…15 now
        a._send_box()
        self.assertEqual((s.sent, self.keys(), a.box_want), ([], [], None))

    def test_the_box_s_steps_changed_on_the_way(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        self.adb(3, top=30)
        a.set_box(12)
        a._send_box()
        self.assertEqual(self.keys(), [])

    def test_adb_gone_its_scale_is_gone_too(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        s.tv_volume = {"level": 40, "max": 100}
        s.adb_ok = lambda: False
        self.assertEqual(a.box_volume(), {"level": 40, "max": 100})
        a.set_box(41)
        a._send_box()
        self.assertEqual(s.sent, [41])

    def test_a_level_that_cannot_be_read_is_not_claimed(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        self.adb(None)
        a.set_box(12)
        a._send_box()
        self.assertEqual(self.keys(), [])                              # unknown: no louder
        self.assertIsNone(a.box_want)
        self.assertNotEqual((a.box_volume() or {}).get("level"), 12)

    def test_zero_top_and_a_late_read(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        waiting = []
        a.bridge.run = lambda work, cb: waiting.append((work, cb))
        self.adb(3)
        a._read_box(BOX["ip"])                                         # asked while it was 3 …
        late = TA.SV._safe(waiting[0][0])
        a.bridge.run = lambda work, cb: cb(TA.SV._safe(work))
        self.adb(3, 0)
        a.set_box(-5)
        a._send_box()
        self.assertEqual((self.keys(), a.box_volume()["level"]), (["25"] * 3, 0))
        waiting[0][1](late)                                            # … and answered after the move
        self.assertEqual(a.box_volume()["level"], 0)
        self.F.cmds.clear()
        self.adb(0, 15)
        a.set_box(99)
        a._send_box()
        self.assertEqual((self.keys(), a.box_volume()["level"]), (["24"] * 15, 15))

    def test_the_box_s_own_remote_is_seen_at_once(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        a.box_told({"level": 7, "max": 15})
        self.assertEqual(a.box_volume()["level"], 7)
        a.box_told({"level": 70, "max": 100})                          # another scale: not these steps
        self.assertEqual(a.box_volume(), {"level": 7, "max": 15})

    def test_sent_over_the_remote_session_the_slider_does_not_jump_back(self):
        a, s = self.make()
        s.adb_ok = lambda: False
        a.set_box(12)
        self.assertEqual(a.box_aim(), 12)
        a._send_box()
        s._tv_vol_want = 12                                            # as State.set_tv_volume leaves it
        self.assertEqual(a.box_aim(), 12)
        s._tv_vol_want = None
        self.assertIsNone(a.box_aim())

    # ---- the TV behind it
    def test_a_tv_that_goes_away_is_not_replaced_by_the_box(self):
        a, s = self.make()
        a._tick()
        self.assertTrue(a.active() and a.takes() and not a.silent())
        s.online[LG["ip"]] = False                                     # off
        a._tick()
        self.assertIsNone(a.tv())
        self.assertEqual(a.lost()["ip"], LG["ip"])
        self.assertTrue(a.silent() and a.takes())
        self.assertFalse(a.key(24))
        self.assertFalse(a.set_level(40))
        self.assertFalse(a.change(5))
        self.assertEqual((self.fake.keys, self.fake.sets, self.keys(), s.sent), ([], [], [], []))
        s.online[LG["ip"]] = True
        a._tick()
        self.assertTrue(a.active() and not a.silent())

    def test_a_box_alone_keeps_its_keys(self):
        a, s = self.make(tvs=())
        a._tick()
        self.assertFalse(a.takes() or a.silent())
        self.assertFalse(a.key(24))                                    # the caller sends it to the box

    def test_cec_is_not_an_output_of_its_own(self):
        a, s = self.make(tvs=())
        a._fwd[BOX["ip"]] = True
        self.assertIsNone(a.box_volume())
        self.assertFalse(a.set_box(10))
        self.assertFalse(a.takes())                                    # the box passes the keys on

    def test_the_word_that_comes_back(self):
        a, s = self.make()
        a._tick()
        said = []
        self.assertTrue(a.set_level(44, said.append))
        self.assertTrue(a.key(24, said.append))
        self.assertEqual(said, [True, True])
        self.fake.level = 60                                           # somebody took the TV's own remote
        self.assertTrue(a.change(5, said.append))
        self.assertEqual((self.fake.sets[-1], said[-1]), (65, True))   # not 44 + 5
        self.fake.read = lambda *_a: None
        n = len(self.fake.sets)
        self.assertTrue(a.change(5, said.append))
        self.assertEqual((len(self.fake.sets), said[-1]), (n, False))  # no answer: nothing louder

    # ---- turned down with its own remote since the level was read
    def stale(self, a, was, now):
        a._tick()
        self.fake.level = now
        a.level, a._read_at, a._set_at = was, time.monotonic() - 5, 0.0
        self.fake.sets.clear()

    def test_quieter_never_ends_louder(self):
        a, s = self.make()
        said = []
        self.stale(a, 50, 10)
        self.assertTrue(a.set_level(45, said.append, seen=50))
        self.assertEqual((self.fake.sets, said, a.level, a.corrected), ([], [False], 10, 1))
        self.stale(a, 50, 10)
        a.set_level(5, said.append, seen=50)                           # quieter than that too: as asked
        self.assertEqual((self.fake.sets, said[-1]), ([5], True))
        self.stale(a, 50, 49)
        a.set_level(45, seen=50)
        self.assertEqual(self.fake.sets, [45])

    def test_louder_does_not_leap(self):
        a, s = self.make()
        self.stale(a, 50, 10)
        a.set_level(54, seen=50)
        self.assertEqual((self.fake.sets, a.level), ([], 10))

    def test_no_answer_nothing_sent(self):
        a, s = self.make()
        said = []
        self.stale(a, 50, 10)
        self.fake.read = lambda *_a: None
        a.set_level(45, said.append, seen=50)
        self.assertEqual((self.fake.sets, said), ([], [False]))

    def test_one_question_while_the_hand_moves_on(self):
        a, s = self.make()
        self.stale(a, 50, 50)
        jobs = []
        a.bridge.run = lambda work, cb: jobs.append((work, cb))
        for v in (45, 40, 35):
            a.set_level(v, seen=v + 5)
        self.assertEqual((len(jobs), self.fake.sets), (1, []))
        work, cb = jobs.pop()
        cb(TA.SV._safe(work))
        self.assertEqual(self.fake.sets, [35])
        self.stale(a, 50, 50)
        a.set_level(45, seen=50)
        a.key(25)                                                      # a key meanwhile: the slider's move is over
        n = len(self.fake.sets)
        for work, cb in jobs:
            cb(TA.SV._safe(work))
        self.assertEqual(len(self.fake.sets), n)

    def test_a_level_by_itself_is_that_level(self):
        a, s = self.make()
        self.stale(a, 50, 10)
        a.set_level(45)                                                # a scene, a group: not a slider's move
        self.assertEqual(self.fake.sets, [45])

    def test_the_box_turned_down_with_its_own_remote(self):
        a, s = self.make()
        a.box_level, a.box_max, a._box_at = 12, 15, time.monotonic()
        self.adb(3)
        a.set_box(11)
        a._send_box()
        self.assertEqual((self.keys(), a.box_volume()["level"], a.box_want, a.corrected), ([], 3, None, 1))
        self.assertIn(BOX["ip"], a._cec)                               # no sign of keys passed on to the TV

    def test_a_level_not_taken_is_not_shown_as_set(self):
        a, s = self.make()
        said = []
        a._tick()
        self.fake.set = lambda *_a: True                               # "yes", and it stays at 30
        a.set_level(60, said.append)
        self.assertEqual((a.level, a.want, said), (30, None, [False]))
        self.fake.read = lambda *_a: None                              # "yes", and then no word of the level
        a.set_level(60, said.append)
        self.assertEqual((a.level, a.want, said[-1]), (30, None, False))
        a.box_level, a.box_max, a._box_at = 3, 15, time.monotonic()
        self.adb(3)
        a.set_box(9)
        a._send_box()                                                  # the box's keys do nothing
        self.assertEqual((a.box_level, a.box_want), (3, None))

    def test_only_the_last_of_quick_moves_and_a_switch_say_none(self):
        a, s = self.make()
        a._tick()
        jobs, said = [], []
        a._serial = lambda work, cb: jobs.append((work, cb))
        a.set_level(40, lambda ok: said.append(("40", ok)))
        a.set_level(50, lambda ok: said.append(("50", ok)))
        self.assertEqual((said, len(jobs)), ([("40", None)], 1))
        work, cb = jobs.pop()
        cb(TA.SV._safe(work))
        self.assertEqual((said[1:], self.fake.sets), ([("50", True)], [50]))
        a.set_level(70, lambda ok: said.append(("70", ok)))
        a.switched()                                                   # A → B → A: 70 was for the first time
        self.assertEqual(said[-1], ("70", None))
        work, cb = jobs.pop()
        cb(TA.SV._safe(work))
        self.assertEqual(self.fake.sets, [50])

    def test_a_key_left_for_the_last_tv_is_not_sent(self):
        a, s = self.make()
        jobs, said = [], []
        a._serial = lambda work, cb: jobs.append((work, cb))
        a.key(24, said.append)
        a.switched()
        work, cb = jobs.pop()
        cb(TA.SV._safe(work))
        self.assertEqual((self.fake.keys, said), ([], [None]))

    def test_after_sleep_nothing_old_goes_out(self):
        a, s = self.make()
        a._tick()
        said = []
        a._serial = lambda work, cb: None
        a.set_level(90, said.append)
        a.set_box(15)
        a.slept()
        self.assertEqual((a.want, a.box_want, said), (None, None, [None]))
        self.assertFalse(a._box_timer.isActive())

    def test_start_and_choosing_send_nothing(self):
        a, s = self.make()
        self.adb(4)
        for _ in range(3):
            a._tick()
        a.switched(); a._tick(); a.set_pref("off"); a.set_pref(None); a._tick()
        self.assertEqual((self.fake.sets, self.fake.keys, self.keys(), s.sent), ([], [], [], []))


class Shown(FU.App):
    """The panel's volume block, and what a finger on it sends."""

    def setUp(self):
        super().setUp()
        s = self.s
        s.devices, s.device = [dict(BOX, kind="androidtv")], dict(BOX, kind="androidtv")
        s.conf["tv_prefs"] = {}
        s.conf.pop("box_volume", None)
        s.atv.paired = lambda host: True
        s.tv_volume, s._tv_vol_want, s.online[BOX["ip"]] = {"level": 9, "max": 15, "muted": False}, None, True
        self.a = s.tva
        self.a._new_at = self.a._ask_at = time.monotonic() - 60
        for name in ("_tick", "opened", "set_level"):
            p = mock.patch.object(self.a, name, mock.Mock(return_value=True)); p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(s, "set_tv_volume"); self.sent = p.start(); self.addCleanup(p.stop)
        p = mock.patch.object(s, "set_volume"); self.cast = p.start(); self.addCleanup(p.stop)
        self.behind = None
        p = mock.patch.object(self.a, "tv", lambda: self.behind); p.start(); self.addCleanup(p.stop)
        self.fakes = {"webos": TT.FakeBackend("webos"), "roku": TT.FakeBackend("roku", can_read=False, can_set=False)}
        p = mock.patch.object(NT, "volume_backend", lambda k: self.fakes.get(k), create=True); p.start(); self.addCleanup(p.stop)

    def on_tv(self, level=30):
        self.behind = dict(LG)
        self.a._tv, self.a.level, self.a._read_at = self.behind, level, time.monotonic()

    def see(self):
        p = self.panel
        p.sync()
        return {n for n in ("r_vol", "r_vol_box", "vol_keys", "vol_fold", "vol_tv", "vol_note_text")
                if getattr(p, n).isVisibleTo(p.b_vol) and (n != "vol_note_text" or p.vol_note.isVisibleTo(p.b_vol))}

    def shot(self, name):
        out = os.environ.get("VOLUME_SHOTS")
        if out:
            self.panel.show(); F.QApplication.processEvents(); self.panel.sync(); F.QApplication.processEvents()
            self.panel.grab().save(os.path.join(out, name + ".png"))

    def test_one_output_one_slider_nothing_else(self):
        self.assertEqual(self.see(), {"r_vol"})
        self.assertEqual((self.panel.r_vol.slider.maximum(), self.panel.r_vol.slider.value()), (15, 9))
        self.shot("one-output")

    def test_two_outputs_the_other_one_folded(self):
        self.on_tv()
        self.assertEqual(self.see(), {"r_vol", "vol_tv", "vol_fold"})
        self.shot("two-outputs-folded")
        self.assertIn(BOX["name"], self.panel.vol_fold.words)
        self.panel._fold_box_volume()
        self.assertEqual(self.see(), {"r_vol", "vol_tv", "vol_fold", "r_vol_box"})
        self.shot("two-outputs-open")
        self.panel._fold_box_volume()
        self.assertEqual(self.see(), {"r_vol", "vol_tv", "vol_fold"})
        self.sent.assert_not_called(); self.a.set_level.assert_not_called(); self.cast.assert_not_called()

    def test_each_box_keeps_its_own_fold(self):
        self.on_tv()
        self.see(); self.panel._fold_box_volume()
        self.s.device = dict(self.s.device, name="Another box", ip="192.0.2.11")
        self.assertNotIn("r_vol_box", self.see())
        self.s.device = dict(BOX, kind="androidtv")
        self.assertIn("r_vol_box", self.see())

    def test_a_tv_with_steps_only(self):
        self.behind = dict(ROKU)
        self.a.set_level.side_effect = lambda *x, **k: TA.TvAudio.set_level(self.a, *x, **k)
        self.assertEqual(self.see(), {"vol_keys", "vol_tv", "vol_fold"})
        self.assertEqual(self.panel.vol_tv.text(), ROKU["name"])
        self.shot("steps-only")
        self.assertFalse(F.set_loudness(self.s, 80))                   # no level for it, and not the box's instead
        self.sent.assert_not_called(); self.cast.assert_not_called()

    def test_cec_draws_no_second_one(self):
        with mock.patch.object(self.a, "cec_on", lambda: True):
            self.assertEqual(self.see(), {"vol_keys"})
            self.shot("cec")

    def test_sound_through_a_receiver_is_said(self):
        """Its own volume is out of reach over the network: the slider must not look like it."""
        self.a._avr[BOX["ip"]] = {"name": "Receiver", "vendor": None, "active": True}
        self.assertEqual(self.see(), {"r_vol", "vol_tv"})
        self.assertEqual(self.panel.vol_tv.text(), "Mi TV Stick · звук идёт через «Receiver»")
        self.shot("receiver")
        self.a._avr[BOX["ip"]]["active"] = False
        self.assertEqual(self.see(), {"r_vol"})

    def test_a_tv_that_is_away(self):
        self.behind = dict(LG)                                         # known, and it told nothing
        self.a._miss_at = time.monotonic()
        self.assertEqual(self.see(), {"r_vol_box", "vol_tv", "vol_note_text"})
        self.assertEqual(self.panel.vol_tv.text(), BOX["name"])        # whose slider it is
        self.shot("tv-away")
        self.assertEqual(ACT.level(self.s), (None, None))              # the hotkeys' number: not the box's
        self.behind = None
        self.a.set_level.side_effect = lambda *x, **k: TA.TvAudio.set_level(self.a, *x, **k)
        with mock.patch.object(self.a, "lost", lambda: dict(LG)), mock.patch.object(self.s.atv, "key") as key:
            self.s.tv_key(24)
            key.assert_not_called()                                    # louder on the box, unasked
            self.assertIn("не ответил", self.s.last_error)
            self.assertFalse(F.set_loudness(self.s, 80))
        self.sent.assert_not_called(); self.cast.assert_not_called()

    def test_every_way_uses_the_scale_of_now(self):
        for top, pct, want in ((15, 60, 9), (25, 84, 21), (100, 60, 60), (100, 0, 0), (60, 100, 60)):
            with self.subTest(top=top, pct=pct):
                self.sent.reset_mock()
                self.s.tv_volume = {"level": top, "max": top, "muted": False}
                self.see()
                row = self.panel.r_vol
                self.assertEqual((row.slider.maximum(), row.num.text()), (top, "100%"))
                self.assertTrue(F.set_loudness(self.s, pct))           # hotkey, extension, widget, desktop
                self.sent.assert_called_once_with(want)
                self.sent.reset_mock()
                if want < top:
                    row.slider.setValue(want)                          # the finger, quieter: at once
                    self.sent.assert_called_once_with(want)

    def test_the_picture_never_sends(self):
        self.see()
        for v, top in ((3, 15), (80, 100), (0, 25), (25, 25)):
            self.s.tv_volume = {"level": v, "max": top, "muted": v == 0}
            self.see()
            self.assertEqual(self.panel.r_vol.icon == "spk_slash", v == 0)
        self.sent.assert_not_called(); self.cast.assert_not_called()

    def test_under_the_finger(self):
        self.on_tv(30)
        self.see()
        row = self.panel.r_vol
        row.slider._drag = True
        row.slider.setValue(20)
        self.a.set_level.assert_called_once_with(20, seen=30)
        self.a.level = 30                                              # a late answer: the old level
        self.see()
        self.assertEqual(row.slider.value(), 20)
        # the TV goes away with the finger still down; the box counts to 100 as the TV did
        self.behind, self.s.tv_volume = None, {"level": 100, "max": 100, "muted": False}
        row.slider.setValue(15)
        self.sent.assert_not_called()
        self.assertEqual(self.a.set_level.call_count, 1)
        row.slider._drag = False
        row.slider.let_go()
        self.assertEqual(row.slider.value(), 100)                      # what there is now, and nothing was sent
        self.sent.assert_not_called(); self.cast.assert_not_called()

    def test_back_on_the_first_tv_an_old_drag_is_over(self):
        self.see()
        row = self.panel.r_vol
        row.slider._drag = True
        self.a._gen += 2                                               # A → B → A
        row.slider.setValue(2)
        self.sent.assert_not_called()

    def test_the_hand_on_an_old_level_gets_the_real_one(self):
        self.on_tv(50)
        self.see()
        row = self.panel.r_vol
        row.slider._drag = True
        row.slider.setValue(45)
        self.a.level, self.a.corrected = 10, self.a.corrected + 1      # what TvAudio finds out
        self.a.set_level.reset_mock()
        self.see()
        row.slider.setValue(40)                                        # the same drag goes on: 40 is not quieter
        self.a.set_level.assert_not_called()
        row.slider._drag = False
        row.slider.let_go()
        self.assertEqual(row.slider.value(), 10)

    def cast_only(self, shown, now):
        """A Chromecast: no remote session, no ADB."""
        s = self.s
        self.cast.side_effect = lambda *a, **k: F.State.set_volume(s, *a, **k)
        s.tv_volume, s.volume, s._vol_at, sent = None, shown, -1e9, []
        for p in (mock.patch.object(s, "adb_ok", lambda: False), mock.patch.object(s, "_catt", sent.append),
                  mock.patch.object(s, "bg", lambda work, cb: cb(work(), None)),
                  mock.patch.object(F.CAST, "available", True), mock.patch.object(F.CAST, "info", lambda ip: {"volume": now})):
            p.start(); self.addCleanup(p.stop)
        return s, sent

    def test_a_chromecast_turned_down_meanwhile(self):
        for now, target, want, shown in ((10, 45, [], 10), (50, 45, [["volume", "45"]], 45), (None, 45, [], 50),
                                         (10, 5, [["volume", "5"]], 5), (10, 54, [], 10)):
            with self.subTest(now=now, target=target):
                s, sent = self.cast_only(50, now)
                s.set_volume(target, seen=50)
                s._vol_timer.stop()
                s._send_volume()
                self.assertEqual((sent, s.volume), (want, shown))

    def test_a_level_from_beside_the_panel_is_a_move_from_the_level_told(self):
        """The extension's slider, a mini app's and the desktop's stand where FlingPort told them: at 50, and the
        TV was turned down to 10 with its own remote since. "A little quieter" from there is not 45."""
        import fling_widgettv as TV
        do = F.bridge_handler(self.s, self.panel)
        ways = {"the extension": lambda s, v: self.assertTrue(do("/v1/action", {"action": "volume", "level": v})["ok"]),
                "a mini app": lambda s, v: TV.set_sound(s, v, lambda why: None)}
        try:                                                           # MPRIS: the code runs wherever Qt has D-Bus
            import fling_mpris as MP
            ways["the desktop"] = lambda s, v: MP.Controls.set_volume(types.SimpleNamespace(now={"volume": 0.5}, F=F, state=s), v / 100)
        except ImportError:
            pass
        for name, ask in ways.items():
            for now, target, want, shown in ((10, 45, [], 10), (50, 45, [["volume", "45"]], 45), (10, 5, [["volume", "5"]], 5),
                                             (10, 54, [], 10)):
                with self.subTest(way=name, now=now, target=target):
                    s, sent = self.cast_only(50, now)
                    s.status, s._vol_at = {"volume": 50}, time.monotonic() - 60        # told a minute ago
                    with mock.patch.object(type(s), "tv_paired", False), mock.patch.object(type(s), "remote_ready", False):
                        self.assertEqual(do("/v1/status", {})["volume"], 50)
                        ask(s, target)
                        s._vol_timer.stop()
                        s._send_volume()
                    self.assertEqual((sent, s.volume), (want, shown))
        s, sent = self.cast_only(50, 10)                                   # told nothing: the number is all there is
        s.status = {}
        with mock.patch.object(type(s), "tv_paired", False), mock.patch.object(type(s), "remote_ready", False):
            self.assertIsNone(do("/v1/status", {})["volume"])
            ways["the extension"](s, 45)
            s._vol_timer.stop()
            s._send_volume()
        self.assertEqual(sent, [["volume", "45"]])
        self.on_tv(50)                                                 # the TV behind the box: TvAudio asks it first,
        with mock.patch.object(type(s), "remote_ready", True):         # given where the slider stood (Audio above)
            for name, ask in ways.items():
                self.a.set_level.reset_mock()
                ask(s, 45)
                self.assertEqual((self.a.set_level.call_args.args[0], self.a.set_level.call_args.kwargs.get("seen")), (45, 50), name)
            self.a.set_level.reset_mock()                              # `fling volume 45`: no slider, that level
            self.assertTrue(do("/v1/action", {"action": "volume", "level": 45}, seen=False)["ok"])
            self.a.set_level.assert_called_once_with(45, seen=None)

    def test_a_rise_does_not_go_on_after_sleep(self):
        self.see()
        row = self.panel.r_vol
        row.slider.setValue(15)
        n = self.sent.call_count
        self.assertTrue(row._ramp.isActive())
        row._ramp_at -= 60
        row._ramp_step()
        self.assertFalse(row._ramp.isActive())
        self.assertEqual(self.sent.call_count, n)

    def test_another_scale_drops_the_level_on_its_way(self):
        s = self.s
        s._tv_vol_want = 12
        s._tv_vol_timer.start()
        s._on_tv_volume({"level": 40, "max": 100, "muted": False})
        self.assertIsNone(s._tv_vol_want)
        self.assertFalse(s._tv_vol_timer.isActive())


if __name__ == "__main__":
    unittest.main()
