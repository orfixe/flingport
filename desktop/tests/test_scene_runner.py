# SPDX-License-Identifier: MIT
"""Scenes step by step, their hour of the day, the sleep timer across the PC's own sleep, and
several TVs at once. The TVs are stand-ins that answer the way real ones do: from the remote's own
thread, through FlingPort's real session class and its Qt signals. No network.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import threading
import time
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import TV_A, TV_B, Base, FakeRemote, spin  # noqa: E402

import fling_app as A  # noqa: E402
import fling_groups as G  # noqa: E402
import fling_i18n_packs as PK  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_scenes as SC  # noqa: E402

YT = {"do": "app", "name": "YouTube", "pkg": "com.google.android.youtube.tv", "link": "vnd.youtube.launch://"}


class CannotConnect(Exception):
    """By name, as fling_app tells androidtvremote2's apart."""


class TV:
    """An Android TV: what it is doing, whatever is or isn't connected to it."""
    def __init__(self, on=True, net=True):
        self.on, self.net, self.app, self.level = on, net, "launcher", 10
        self.opens = True                      # it opens the app it is asked for
        self.deaf = 0                          # power keys it will miss
        self.boot = 0.0                        # seconds from the key to "on"
        self.keys, self.links = [], []


class Session(FakeRemote):
    def __init__(self, host, tv):
        super().__init__(host, "ok")
        self.tv = tv
        self.is_on, self.current_app = tv.on, tv.app
        self.volume_info = {"level": tv.level, "max": 50, "muted": False}

    async def async_connect(self):
        if not self.tv.net:
            raise CannotConnect("no answer")
        self.is_on = self.tv.on

    def say(self, what, value):
        setattr(self, {"is_on": "is_on", "current_app": "current_app", "volume_info": "volume_info"}[what], value)
        if what in self.cb:
            self.cb[what](value)

    def send_key_command(self, code, *a):
        tv = self.tv
        if not tv.net:
            return
        tv.keys.append(code)
        if code in (26, 224, 223):
            if tv.deaf:
                tv.deaf -= 1
                return
            tv.on = {26: not tv.on, 224: True, 223: False}[code]
            loop = __import__("asyncio").get_running_loop()
            loop.call_later(tv.boot, self.say, "is_on", tv.on)
        elif code in (24, 25):
            tv.level = max(0, min(50, tv.level + (1 if code == 24 else -1)))
            self.say("volume_info", dict(self.volume_info, level=tv.level))
        elif code == 164:
            self.say("volume_info", dict(self.volume_info, muted=not self.volume_info["muted"]))

    def send_launch_app_command(self, link):
        self.tv.links.append(link)
        if self.tv.opens:
            self.tv.app = YT["pkg"]
            self.say("current_app", self.tv.app)


class Scenes(Base):
    def setUp(self):
        super().setUp()
        self.tvs = {TV_A["ip"]: TV(), TV_B["ip"]: TV()}

        def make(atv, host, key):
            r = Session(host, self.tvs[host])
            self.made.append(r)
            return r
        for target, name, value in ((A.ATV, "_make", make), (SC, "AGAIN_S", 1.0), (SC, "LOST_S", 1.0),
                                    (A.State, "check_online", lambda s, *a, **k: self._check(s))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: (rx := getattr(getattr(self, "s", None), "rx", None)) and rx.stop_scene())
        self.pair(TV_A["ip"], TV_B["ip"])
        self.a = self.tvs[TV_A["ip"]]

    def _check(self, s):
        s.online[s.ip] = self.tvs[s.ip].net

    def limits(self, **kw):
        p = mock.patch.dict(SC.LIMITS, kw)
        p.start()
        self.addCleanup(p.stop)

    def start(self, *steps, name="Night", up=True, **extra):
        s = self.s = self.state()
        self.rx = R.controller(s)
        if up:
            s.atv.connect(s.ip)
            self.up(s, s.ip)
        self.rx.run_scene({"name": name, "steps": list(steps), **extra})
        return self.rx

    def ended(self, timeout=8.0):
        self.assertTrue(spin(lambda: self.rx._run is None, timeout), "the scene hangs")
        return self.rx.runner.status()

    def test_the_whole_evening(self):
        self.a.on = False
        self.a.boot = 0.4
        self.start({"do": "wake"}, YT, {"do": "volume", "pct": 40}, {"do": "key", "key": "ok"})
        seen = []
        self.s.changed.connect(lambda: seen.append((self.rx.runner.status() or {}).get("step")))
        end = self.ended(20)
        self.assertEqual(end["state"], "done", end)
        self.assertEqual((self.a.on, self.a.app, self.a.level), (True, YT["pkg"], 20))
        self.assertEqual(self.a.keys[0], 26)
        self.assertEqual(self.a.keys[-1], 23)
        self.assertEqual(sorted({x for x in seen if x}), [1, 2, 3, 4])
        self.assertIsNone(self.s.last_error)

    def test_the_volume_of_a_tv_that_is_away_is_not_the_boxs(self):
        for takes_level in (True, False):
            got = []
            tva = A.TA.TvAudio
            with mock.patch.object(tva, "takes", lambda t: True), mock.patch.object(tva, "active", lambda t: False), \
                    mock.patch.object(tva, "set_level", lambda t, v, done=None: got.append(v) or takes_level):
                was = self.a.level
                self.start({"do": "volume", "pct": 40})
                self.assertEqual(self.ended()["state"], "done")
            self.assertEqual((got, self.a.level), ([40], was))

    def test_a_tv_that_is_on_gets_no_power_key(self):
        self.start({"do": "wake"})
        self.assertEqual(self.ended()["state"], "done")
        self.assertEqual(self.a.keys, [])

    def test_a_lost_power_key_is_sent_once_more(self):
        self.a.on, self.a.deaf = False, 1
        self.start({"do": "wake"})
        self.assertEqual(self.ended()["state"], "done")
        self.assertEqual(self.a.keys, [26, 26])

    def test_a_tv_that_never_wakes(self):
        self.a.on, self.a.deaf = False, 99
        self.limits(wake=2.5)
        self.start({"do": "wake"}, YT)
        end = self.ended()
        self.assertEqual((end["state"], end["step"]), ("stopped", 1))
        self.assertIn("ТВ не включился.", self.s.last_error)
        self.assertEqual(self.a.links, [])

    def test_no_other_step_turns_the_tv_on(self):
        for step in (YT, {"do": "key", "key": "home"}, {"do": "volume", "pct": 5}, {"do": "text", "text": "x"},
                     {"do": "cast", "url": "https://example.com/a.mp4"}, {"do": "cast_tab"}, {"do": "shot"}, {"do": "live"}):
            with self.subTest(step["do"]):
                self.a.on, self.a.keys, self.a.links = False, [], []
                self.start(step)
                self.assertEqual(self.ended()["state"], "stopped")
                self.assertIn("добавьте шаг «Включить»", self.s.last_error)
                self.assertEqual((self.a.on, self.a.keys, self.a.links, self.catt), (False, [], [], []))

    def test_off_never_turns_a_tv_on(self):
        self.a.on = False
        self.start({"do": "off"})
        self.assertEqual(self.ended()["state"], "done")
        self.assertEqual((self.a.on, self.a.keys), (False, []))

    def test_a_power_key_in_a_hand_made_scene_is_left_out(self):
        self.start({"do": "key", "key": "power"}, {"do": "key", "key": "sleep"})
        self.ended()
        self.assertEqual(self.a.keys, [])

    def test_lost_in_the_middle(self):
        self.start({"do": "wait", "s": 1}, {"do": "key", "key": "home"})
        spin(lambda: False, 0.2)
        self.a.net = False
        self.s.online[self.s.ip] = False
        r = self.made[-1]
        self.s.atv.loop.call_soon_threadsafe(r.cb["is_available"], False)
        end = self.ended()
        self.assertEqual((end["state"], end["step"]), ("stopped", 2))
        self.assertIn("ТВ не отвечает", self.s.last_error)
        self.assertEqual(self.a.keys, [])

    def test_an_app_that_doesnt_open(self):
        self.a.opens = False
        self.limits(app=3.5)
        self.start(YT, {"do": "key", "key": "ok"})
        end = self.ended()
        self.assertEqual((end["state"], end["step"]), ("stopped", 1))
        self.assertIn("приложение не открылось", self.s.last_error)
        self.assertEqual(self.a.keys, [])

    def test_cancel(self):
        self.start({"do": "wait", "s": 1}, {"do": "off"})
        spin(lambda: False, 0.2)
        self.rx.stop_scene()
        self.assertEqual(self.rx.runner.status()["state"], "stopped")
        spin(lambda: False, 1.2)
        self.assertTrue(self.a.on)
        self.assertEqual(self.a.keys, [])

    def test_two_scenes(self):
        self.start({"do": "wait", "s": 1}, {"do": "off"})
        self.rx.run_scene({"name": "Second", "steps": [{"do": "key", "key": "home"}]})
        self.assertEqual(self.ended()["name"], "Second")
        spin(lambda: False, 1.2)
        self.assertEqual(self.a.keys, [3])                    # nothing of the first one
        self.assertTrue(any("Night" in t and "другая сцена" in t for t in self.told))

    def test_pressed_twice_runs_once(self):
        sc = {"name": "Night", "steps": [{"do": "wait", "s": 1}, {"do": "key", "key": "home"}]}
        self.start(*sc["steps"])
        run = self.rx._run
        self.rx.run_scene(dict(sc))
        self.assertIs(self.rx._run, run)
        self.ended()
        self.assertEqual(self.a.keys, [3])

    def test_the_pc_slept_in_the_middle(self):
        self.start({"do": "wait", "s": 1}, {"do": "off"})
        self.rx.runner.wall = lambda: time.time() + 7200
        self.assertEqual(self.ended()["state"], "stopped")
        self.assertIn("компьютер спал", self.s.last_error)
        self.assertTrue(self.a.on)

    def test_two_tvs_of_one_name(self):
        twins = [dict(TV_A, mac="00:00:5E:00:53:01"), dict(TV_B, name=TV_A["name"], mac="00:00:5E:00:53:02")]
        self.assertIsNone(G.find_tv(twins, {"name": TV_A["name"]}))
        self.assertEqual(G.find_tv(twins, {"name": TV_A["name"]}, twins[1])["ip"], TV_B["ip"])
        self.assertEqual(G.find_tv(twins, {"name": "Old name", "mac": "00:00:5e:00:53:02"})["ip"], TV_B["ip"])
        # its address belongs to another TV now
        self.assertIsNone(G.find_tv(twins[:1], {"name": "Kitchen", "ip": TV_A["ip"]}))


class Clock:
    def __init__(self, h, m):
        self.t = datetime(2026, 12, 23, h, m).timestamp()

    def __call__(self):
        return self.t


class AtAnHour(Scenes):
    """The schedule: the same TVs, a clock of its own."""
    def setUp(self):
        super().setUp()
        self.s = self.state()
        self.s.atv.connect(self.s.ip)
        self.up(self.s, self.s.ip)
        self.rx = R.controller(self.s)
        self.sch = self.rx.schedule
        self.clock = self.sch.now = Clock(20, 58)
        self.sch.since = self.clock.t
        self.ran = []
        start = self.rx.runner.start
        self.rx.runner.start = lambda sc: (self.ran.append(sc["name"]), start(sc))[1]

    def save(self, *scenes):
        self.rx.save_scenes([{"name": n, "at": at, "steps": st} for n, at, st in scenes])

    def pass_(self, minutes):
        self.clock.t += minutes * 60
        self.sch.tick()

    def over(self):
        self.assertTrue(spin(lambda: self.rx._run is None))

    HOME = [{"do": "key", "key": "home"}]

    def test_at_its_time_once_a_day(self):
        self.save(("Night", "21:00", self.HOME))
        self.assertTrue(self.sch.t.isActive())
        for minutes, times in ((1, 0), (1, 1), (1, 1), (24 * 60 - 3, 1), (2, 2)):
            self.pass_(minutes)
            self.assertEqual(len(self.ran), times)
            self.over()

    def test_asleep_across_it(self):
        self.save(("Night", "21:00", self.HOME))
        self.pass_(9 * 60)
        self.assertEqual(self.ran, [])
        self.assertIn("не запущена в 21:00: компьютер спал", self.s.last_error)
        self.pass_(15 * 60 + 1)                               # 20:59, and at 21:00 as usual
        self.assertEqual(self.ran, [])
        self.pass_(1)
        self.assertEqual(self.ran, ["Night"])

    def test_woken_a_moment_later(self):
        self.save(("Night", "21:00", self.HOME))
        self.pass_(5)
        self.assertEqual(self.ran, ["Night"])

    def test_two_at_one_time_run_one_after_the_other(self):
        self.save(("One", "21:00", self.HOME), ("Two", "21:00", [{"do": "key", "key": "back"}]))
        self.pass_(2)
        self.assertEqual(self.ran, ["One"])
        self.assertTrue(spin(lambda: self.a.keys == [3, 4]))

    def test_a_long_scene_doesnt_start_the_next_one_late(self):
        self.save(("One", "21:00", [{"do": "wait", "s": 1}]), ("Two", "21:00", self.HOME))
        self.pass_(2)
        self.clock.t += 600
        self.assertTrue(spin(lambda: "выполнялась другая сцена" in (self.s.last_error or "")))
        self.assertEqual(self.ran, ["One"])

    def test_no_scene_with_a_time_no_timer(self):
        self.save(("Night", "25:00", self.HOME), ("Day", "", self.HOME))
        self.assertFalse(self.sch.t.isActive())

    def test_a_time_just_passed_is_tomorrows(self):
        self.clock.t += 120
        self.save(("Night", "20:59", self.HOME))
        self.pass_(1)
        self.assertEqual(self.ran, [])

    def test_moved_to_a_later_hour_of_the_same_day(self):
        self.save(("Night", "21:00", self.HOME))
        self.pass_(3)
        self.over()
        self.save(("Night", "21:10", self.HOME))
        self.pass_(10)
        self.assertEqual(self.ran, ["Night", "Night"])

    def test_the_clock_set_back(self):
        self.save(("Night", "21:00", self.HOME))
        self.pass_(3)
        self.pass_(-30)
        self.pass_(30)
        self.assertEqual(self.ran, ["Night"])


# the inherited scene tests belong to Scenes alone
for _n in [n for n in dir(Scenes) if n.startswith("test_")]:
    setattr(AtAnHour, _n, None) if _n not in vars(AtAnHour) else None


class SleepTimer(Base):
    def late(self, minutes, hours_asleep):
        s = self.state()
        rx = R.controller(s)
        off = []
        rx.tv_off = lambda: off.append(1) or True
        rx.set_sleep(minutes)
        real = time.time
        with mock.patch.object(R.time, "time", lambda: real() + hours_asleep * 3600):
            rx.sleep_at = max(time.monotonic(), rx.sleep_at - hours_asleep * 3600)      # Windows counts the time asleep
            rx._sleep_tick()
            return rx, off

    def test_the_morning_after(self):
        rx, off = self.late(30, 8)
        self.assertEqual(off, [])
        self.assertIsNone(rx.sleep_left)
        self.assertIn("Таймер сна отменён: компьютер спал.", self.told)

    def test_a_short_nap_keeps_the_promised_hour(self):
        rx, off = self.late(120, 1)
        self.assertEqual(off, [])
        self.assertAlmostEqual(rx.sleep_left, 3600, delta=5)


class Groups(Scenes):
    def group(self, *tvs, **conf):
        s = self.s = self.state(**conf)
        self.g = G.group(s)
        for d in tvs:
            self.g.tick(d, True)
        return self.g

    def go(self, cmd, level=0):
        t0 = time.monotonic()
        self.assertTrue(self.g.run(cmd, level))
        self.assertLess(time.monotonic() - t0, 0.2)           # the panel isn't held up
        self.assertTrue(spin(lambda: not self.g._busy, 8), self.g.results)
        return [self.g.results.get(d["ip"]) for d in (TV_A, TV_B)]

    def test_all_commands(self):
        self.group(TV_A, TV_B)
        b = self.tvs[TV_B["ip"]]
        self.assertEqual(self.go("set", 40), ["ok", "ok"])
        self.assertEqual((self.a.level, b.level), (20, 20))
        self.go("down")
        self.assertEqual((self.a.level, b.level), (18, 18))
        self.go("up")
        self.assertEqual((self.a.level, b.level), (20, 20))
        self.go("pause")
        self.assertEqual((self.a.keys[-1], b.keys[-1]), (127, 127))
        self.assertEqual(self.go("off"), ["ok", "ok"])
        self.assertEqual((self.a.on, b.on), (False, False))
        self.assertEqual(self.go("off"), ["off", "off"])      # and a second "off" wakes nobody
        self.assertEqual((self.a.on, b.on), (False, False))

    def test_one_is_away(self):
        self.group(TV_A, TV_B)
        self.tvs[TV_B["ip"]].net = False
        first = []
        self.g.changed.connect(lambda: first.append(dict(self.g.results)))
        self.assertEqual(self.go("off"), ["ok", "silent"])
        self.assertFalse(self.a.on)

    def test_a_tv_that_never_answers_is_given_up(self):
        self.group(TV_A, TV_B)
        gate = threading.Event()
        self.addCleanup(gate.set)
        real = G.drive
        with mock.patch.object(G, "ONE_TV_S", 2.5), mock.patch.object(
                G, "drive", lambda s, tv, *a: gate.wait(20) and "ok" if tv["ip"] == TV_B["ip"] else real(s, tv, *a)):
            self.g.run("pause")
            self.assertTrue(spin(lambda: self.g.results[TV_A["ip"]] == "ok", 3))
            self.assertEqual(self.g.results[TV_B["ip"]], "busy")
            self.assertTrue(spin(lambda: self.g.results[TV_B["ip"]] == "silent", 5))

    def test_clicks_in_a_row_are_kept_in_order(self):
        self.group(TV_A)
        for _ in range(3):
            self.g.run("up")
        self.assertTrue(spin(lambda: not self.g._busy, 8))
        self.assertEqual(self.a.level, 16)

    def test_mute_isnt_a_toggle(self):
        self.group(TV_A)
        s = self.s
        s.atv.connect(s.ip)
        self.up(s, s.ip)
        self.go("mute")
        self.go("mute")
        self.assertEqual(self.a.keys.count(164), 1)
        self.go("unmute")
        self.assertEqual(self.a.keys.count(164), 2)

    def test_nobody_is_asked_for_permission(self):
        lg = {"ip": "192.0.2.30", "name": "LG", "kind": "webos"}
        sam = {"ip": "192.0.2.31", "name": "Samsung", "kind": "samsung"}
        s = self.state()
        with mock.patch.object(NT._Ws, "open", side_effect=AssertionError("a connection without a key")):
            self.assertEqual(G.drive(s, lg, "off"), "unpaired")
            with mock.patch.object(G.SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
                self.assertEqual(G.drive(s, sam, "off"), "unpaired")
            with mock.patch.object(G.SV, "device_info", lambda ip, t=2.5: {"power": "standby"}):
                self.assertEqual(G.drive(s, sam, "off"), "off")
            with mock.patch.object(G.SV, "device_info", lambda ip, t=2.5: None):
                self.assertEqual(G.drive(s, sam, "off"), "silent")

    def test_a_toggling_key_isnt_sent_on_a_guess(self):
        s, sent = self.state(), []
        with mock.patch.object(G, "_http_key", lambda tv, code: sent.append(code)), \
                mock.patch.object(G, "awake", lambda *a: G.UNKNOWN), mock.patch.object(G, "_read", lambda *a: None):
            for kind in ("philips", "viera"):
                self.assertEqual(G.drive(s, {"ip": "192.0.2.40", "name": "x", "kind": kind}, "off"), "cant")
            self.assertEqual(G.drive(s, {"ip": "192.0.2.40", "name": "x", "kind": "roku"}, "pause"), "cant")
        self.assertEqual(sent, [])

    def test_off_never_goes_to_a_tv_that_may_be_off(self):
        s, sent = self.state(), []
        sam = {"ip": "192.0.2.31", "name": "Samsung", "kind": "samsung"}
        lg = {"ip": "192.0.2.30", "name": "LG", "kind": "webos"}
        with mock.patch.object(G, "_samsung_key", lambda *a: sent.append(a[2])), \
                mock.patch.object(G, "_webos", lambda tv, conf, work: work(lambda uri, p=None: sent.append(uri))), \
                mock.patch.object(G.SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            now = time.monotonic()
            for says, at, res in ((False, now - 200, "ok"), (False, now - 100, "cant"), (True, now, "ok")):
                with mock.patch.dict(G.SV.SAYS_POWER, {sam["ip"]: says}), mock.patch.dict(G.SV._power_at, {sam["ip"]: at}):
                    self.assertEqual(G.drive(s, sam, "off"), res)
            self.assertEqual(sent, ["KEY_POWER"] * 2)
            self.assertEqual(G.drive(s, lg, "off"), "cant")
            self.assertNotIn(NT.URI_OFF, sent)

    def test_an_older_lg_is_on_when_it_shows_an_app(self):
        for front, on in (({"appId": "netflix"}, True), ({"appId": ""}, False), (None, G.UNKNOWN)):
            with mock.patch.object(G, "_webos", lambda tv, conf, work: work({NT.URI_FRONT: front}.get)):
                self.assertEqual(G.awake({"ip": "192.0.2.30", "kind": "webos"}, {}), on)

    def test_a_scene_and_the_timer_leave_a_tv_that_doesnt_say(self):
        sam = {"ip": "192.0.2.31", "name": "Samsung", "kind": "samsung"}
        s = self.state(device=dict(sam))
        rx, sent = A.R.Remote(s), []
        s.rx = rx
        s.sv.samsung.state = "ready"
        with mock.patch.dict(G.SV.SAYS_POWER, {sam["ip"]: False}), \
                mock.patch.dict(G.SV._power_at, {sam["ip"]: time.monotonic()}), \
                mock.patch.object(s.sv.samsung, "key", lambda *a: sent.append(a)), \
                mock.patch.object(G.SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            rx.set_sleep(30)
            self.assertIsNotNone(rx.sleep_at)            # it works on this TV
            rx.set_sleep(None, quiet=True)
            for sends in (0, 1):
                rx.run_scene({"name": "Night", "steps": [{"do": "off"}]})
                self.assertTrue(spin(lambda: rx._run is None, 10))
                self.assertEqual((rx.runner.status()["state"], len(sent)), ("done" if sends else "stopped", sends))
                G.SV._power_at.clear()                   # three minutes later
            s.device = {"ip": "192.0.2.32", "name": "Philips", "kind": "philips", "api": 1}
            rx.set_sleep(30)                             # never says it: said at once, not at night
            self.assertEqual((rx.sleep_at, s.last_error), (None, NT.DOESNT_SAY))

    def test_actions_for_other_programs(self):
        import fling_actions as ACT
        s = self.state()
        with self.assertRaises(ACT.Bad) as e:
            ACT.run(A, s, None, {"action": "group_off"})
        self.assertEqual(e.exception.code, "no_group")
        g = G.group(s)
        g.tick(TV_A, True)
        self.assertTrue(ACT.run(A, s, None, {"action": "group_volume", "level": 20}))
        self.assertTrue(spin(lambda: not g._busy, 5))
        self.assertEqual(self.a.level, 10)
        self.assertEqual(g.status()["tvs"][0]["result"], "ok")
        json.dumps(g.status())


for _n in [n for n in dir(Scenes) if n.startswith("test_")]:
    setattr(Groups, _n, None) if _n not in vars(Groups) else None


class SmallSizes(Scenes):
    """1024×600 at 200 % with text at 150 %: some 293 points for a window."""
    def test_nothing_runs_out_sideways(self):
        from PyQt6.QtWidgets import QAbstractButton, QWidget
        import fling_settings as S
        import fling_transfer as TF
        S.F = A
        A.T = A.Theme(A.QApplication.instance(), {})
        for lang in ("ru", "de", "kk", "ar", "th"):
            with mock.patch.object(A, "LANG", lang):
                A._TR.clear()
                s = self.s = self.state(scenes=[{"name": "Night", "at": "21:00", "tv": "A TV with quite a long name", "steps": [YT]}])
                host = QWidget()
                host.state = s
                ask = TF.Card(host, S).question("Изменится на этом компьютере:", ["Kitchen " * 40], "Импортировать")
                for w in (R.SceneEditor(s, 0), G.GroupWindow(s), ask):
                    with self.subTest(lang, window=type(w).__name__):
                        w.setMinimumSize(0, 0)
                        # Qt off screen may draw with a much wider stand-in font: then as wide as one button needs
                        one = max(b.sizeHint().width() for b in w.findChildren(QAbstractButton) if b.text())
                        w.resize(max(293, one + 36 + 20), 172)
                        w.show()
                        spin(lambda: False, 0.05)
                        area = w.page_area
                        self.assertLessEqual(area.widget().width(), area.viewport().width())
                        for b in w.findChildren(QAbstractButton):
                            if b.isVisibleTo(w) and b.text():
                                need = b.fontMetrics().horizontalAdvance(b.text().replace("&", ""))
                                self.assertLess(need, b.width(), b.text())
                        w.hide()
                host.deleteLater()
        A._TR.clear()

    def test_the_time_is_not_turned_round_in_arabic(self):
        app = A.QApplication.instance()
        A.T = A.Theme(app, {})
        s = self.s = self.state(scenes=[{"name": "Night", "at": "21:30", "steps": [YT]}])
        app.setLayoutDirection(R.Qt.LayoutDirection.RightToLeft)
        self.addCleanup(app.setLayoutDirection, R.Qt.LayoutDirection.LeftToRight)
        w = R.SceneEditor(s, 0)
        self.assertEqual(w.at.text(), "21:30")
        self.assertEqual(w.at.sectionAt(0), w.at.Section.HourSection)


for _n in [n for n in dir(Scenes) if n.startswith("test_")]:
    setattr(SmallSizes, _n, None) if _n not in vars(SmallSizes) else None


class Templates(unittest.TestCase):
    def test_names_and_numbers_stay_as_they_are(self):
        """Every language: the line is translated whole, the name in it isn't, and a label's setter
        that translates once more changes nothing."""
        name = "Сцена {n} «Пауза»"
        for lang in ("en", "kk", "uk", "ja", "ar"):
            with self.subTest(lang), mock.patch.object(A, "LANG", lang):
                A._TR.clear()
                line = A.trf("Сцена «{name}»: шаг {n} из {total}", name=name, n=2, total=4)
                self.assertIn(name, line)
                self.assertNotIn("{total}", line)
                self.assertEqual(A.tr(line), line)
        A._TR.clear()

    def test_steps_with_numbers_use_the_pack(self):
        pack = {"Wait {n} s": "WARTE {n} S", "Sleep timer: {n} min": "SCHLAF {n} MIN"}
        with mock.patch.object(A, "LANG", "de"), mock.patch.object(PK, "get_pack", lambda c: pack), \
                mock.patch.object(PK, "translate_ui", lambda c, t: pack.get(t)):
            A._TR.clear()
            self.assertEqual(R.Remote.step_text(None, {"do": "wait", "s": 7}), "WARTE 7 S")
            self.assertEqual(R.Remote.step_text(None, {"do": "sleep", "min": 45}), "SCHLAF 45 MIN")
        A._TR.clear()


if __name__ == "__main__":
    unittest.main()
