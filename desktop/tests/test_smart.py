# SPDX-License-Identifier: MIT
"""What the panel shows follows what is known about the TV, and one lost packet changes nothing.
No TV and no network: probes, ADB and the remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, Base, TV_A, TV_B, spin  # noqa: E402,F401

import fling_app as A  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_samsung as SV  # noqa: E402

CHECK_ONLINE = A.State.check_online
REFRESH = A.State.refresh
A_IP, B_IP = TV_A["ip"], TV_B["ip"]


class Link(Base):
    """State.check_online with scripted probes: [(TV A answers, TV B answers), …]."""
    def setUp(self):
        super().setUp()
        self.s = self.state()
        self.s.bg = lambda fn, done=None: done(fn(), None)
        self.timers = []
        self.now = {}
        for target, name, value in (
                (A.State, "_probe_once", staticmethod(lambda d, seen: (self.now[d["ip"]], (8009,) if self.now[d["ip"]] else ()))),
                (A.QTimer, "singleShot", staticmethod(lambda ms, f: self.timers.append(ms)))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def check(self, a, b=True):
        self.now = {A_IP: a, B_IP: b}
        CHECK_ONLINE(self.s, force=True)
        return self.s.online.get(A_IP)

    def test_one_failed_check_keeps_the_dot(self):
        self.assertEqual([self.check(x) for x in (True, False, True, False, True)], [True] * 5)
        self.assertEqual(self.told, [])
        self.assertIsNone(self.s.suggest)

    def test_two_failed_checks_show_it_and_tell_once(self):
        self.assertEqual([self.check(x) for x in (True, False, False, False)], [True, True, False, False])
        self.assertEqual(len(self.told), 1)
        self.assertEqual(self.s.suggest["ip"], B_IP)             # offered with the red dot, not later
        self.assertIs(self.check(True), True)
        self.assertEqual(len(self.told), 2)
        self.assertIsNone(self.s.suggest)

    def test_tv_off_at_start_is_unknown_then_off(self):
        self.assertEqual([self.check(x) for x in (False, False)], [None, False])
        self.assertEqual(self.told, [])

    def test_first_failed_check_asks_again_soon(self):
        self.check(True)
        self.assertEqual(self.timers, [])
        self.check(False)
        self.assertEqual(self.timers, [A.RECHECK_MS])
        self.check(False)
        self.assertEqual(self.timers, [A.RECHECK_MS])             # decided: back to the usual pace

    def test_another_tv_failing_is_not_told(self):
        for b in (True, False, False):
            self.check(True, b)
        self.assertIs(self.s.online[B_IP], False)
        self.assertEqual(self.told, [])
        self.assertEqual(self.timers, [])

    def test_a_tv_chosen_during_a_check_is_checked_right_after(self):
        """Its own check was skipped, one was running; the running one didn't know it."""
        jobs, later = [], []
        self.now = {A_IP: True, B_IP: True, "192.0.2.30": True}
        self.s.bg = lambda fn, done=None: jobs.append((fn, done))
        with mock.patch.object(A.QTimer, "singleShot", staticmethod(lambda ms, f: later.append(f))), \
                mock.patch.object(A.State, "check_online", CHECK_ONLINE):
            self.s.check_online(force=True)
            self.s.device = {"ip": "192.0.2.30", "name": "Kitchen", "model": "Demo C"}
            self.s.check_online(force=True)
            self.assertEqual(len(jobs), 1)
            for _ in range(2):
                fn, done = jobs.pop(0)
                done(fn(), None)
                for f in later:
                    f()
                later.clear()
        self.assertIs(self.s.online.get("192.0.2.30"), True)
        self.assertEqual(jobs, [])                               # and no check after check

    def test_woken_tv_is_online_at_once(self):
        for x in (True, False, False):
            self.check(x)
        self.s.mark_online(A_IP)
        self.assertIs(self.s.online[A_IP], True)
        self.assertIs(self.check(False), True)                    # and one failed check is one again


class Probe(unittest.TestCase):
    def test_link_unsure(self):
        self.assertTrue(A.link_unsure(True, 1))
        self.assertTrue(A.link_unsure(None, 1))
        self.assertFalse(A.link_unsure(True, 0))
        self.assertFalse(A.link_unsure(False, 1))
        self.assertFalse(A.link_unsure(False, 3))


def fake(kind=None, adb=False, paired=False, own=(), **prefs):
    """A State as the tile rules read it."""
    d = {"ip": A_IP, "name": "Living room", **({"kind": kind} if kind else {})}
    return types.SimpleNamespace(device=d, ip=A_IP, conf={"tv_prefs": {"Living room": dict(prefs)}},
                                 adb_ok=lambda: adb, tv_paired=paired,
                                 sv=types.SimpleNamespace(tv_apps=lambda: list(own)))


class Tiles(unittest.TestCase):
    def names(self, s):
        return [a["name"] for a in R.fav_apps(s)]

    def test_nothing_known_no_tiles(self):
        for s in (fake(), fake(adb=True), fake(paired=True), fake("samsung"), fake("roku"), fake("webos"),
                  fake("philips"), fake("viera"), fake("kodi"), fake("dlna"), fake("miracast")):
            self.assertEqual(R.fav_apps(s), [], s.device)

    def test_remote_only_shows_what_the_tv_named_and_the_remote_opens(self):
        s = fake(paired=True, seen=["com.netflix.ninja", "com.google.android.youtube.tv", "com.disney.disneyplus"])
        self.assertEqual(self.names(s), ["YouTube", "Netflix"])          # Disney+ has only a web link
        self.assertEqual(R.fav_apps(fake(seen=["com.netflix.ninja"])), [])   # not paired: nothing opens it

    def test_own_list_gives_the_usual_apps_it_has(self):
        own = [("Netflix", "12"), ("Prime Video", "13"), ("Spotify - Music and Podcasts", "22297"),
               ("YouTube TV", "195316"), ("YouTube Kids", "8"), ("Weather", "5")]
        self.assertEqual(R.fav_apps(fake("roku", own=own)),
                         [{"name": "Netflix", "link": "12"}, {"name": "Prime Video", "link": "13"},
                          {"name": "Spotify - Music and Podcasts", "link": "22297"}])

    def test_chosen_tiles_are_kept_as_they_are(self):
        mine = [{"name": "Tubi", "pkg": "com.tubitv"}]
        for s in (fake(apps=mine), fake("philips", apps=mine), fake(paired=True, apps=mine)):
            self.assertEqual(R.fav_apps(s), mine)
            self.assertTrue(R.apps_shown(s))
        self.assertEqual(R.fav_apps(fake(adb=True, apps=[])), [])            # all removed by hand: stays empty

    def test_tiles_are_shown_only_where_apps_open(self):
        for s, shown in ((fake(adb=True), True), (fake(paired=True), True), (fake("samsung"), True),
                         (fake("webos"), True), (fake("roku"), True), (fake(), False), (fake("philips"), False),
                         (fake("viera"), False), (fake("kodi"), False), (fake("dlna"), False),
                         (fake("miracast"), False)):
            self.assertEqual(R.apps_shown(s), shown, s.device)

    def test_seen_apps_are_kept_once_and_only_the_usual_ones(self):
        s = fake(paired=True)
        with mock.patch.object(A, "save_conf") as save:
            for pkg in ("com.netflix.ninja", "com.netflix.ninja", "org.example.app", None, ""):
                R.note_seen(s, pkg)
        self.assertEqual(R.seen_apps(s), ["com.netflix.ninja"])
        self.assertEqual(save.call_count, 1)

    def test_launch_verdict(self):
        gone = "** No activities found to run, monkey aborted."
        self.assertIsNone(R.launch_verdict([(0, "Events injected: 1")]))
        self.assertIsNone(R.launch_verdict([(0, gone), (0, "Events injected: 1")]))
        self.assertEqual(R.launch_verdict([(0, gone), (252, gone)]), "missing")
        self.assertEqual(R.launch_verdict([(0, "Error: Activity not started, unable to resolve Intent { }")]), "missing")
        self.assertEqual(R.launch_verdict([(1, "error: closed"), (1, "error: device offline")]), "error: device offline")
        self.assertEqual(R.launch_verdict([(0, gone), (1, "error: closed")]), "error: closed")
        self.assertEqual(R.launch_verdict([]), "adb")


def answer(code=0, out=""):
    return subprocess.CompletedProcess([], code, out, "")


class Launch(Base):
    APP = {"name": "Tubi", "pkg": "com.tubitv", "link": "https://tubitv.com/"}
    KEEP = {"name": "VLC", "pkg": "org.videolan.vlc"}

    def setUp(self):
        super().setUp()
        self.s = s = self.state()
        s.bg = lambda fn, done=None: done(*self.call(fn))
        s.adb_ok = lambda: True
        self.script, self.sent, self.connects = [], [], []
        R.set_fav_apps(s, [self.APP, self.KEEP])

        def adb_cmd(ip, args, timeout=20):
            self.sent.append(args)
            r = self.script.pop(0) if self.script else answer(0, "Events injected: 1")
            if isinstance(r, Exception):
                raise r
            return r
        for target, name, value in ((A, "adb_cmd", adb_cmd), (R, "agent_launch", lambda ip, a: "no-agent"),
                                    (A.P, "run", lambda cmd, **k: self.connects.append(cmd[1]))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def call(fn):
        try:
            return fn(), None
        except Exception as e:
            return None, e

    def tiles(self):
        return [a["name"] for a in R.saved_apps(self.s)]

    def test_opened(self):
        R.controller(self.s).launch(self.APP)
        self.assertEqual((len(self.sent), self.s.last_error, self.tiles()), (1, None, ["Tubi", "VLC"]))

    def test_the_tv_has_no_such_app_the_tile_goes(self):
        self.script = [answer(0, "** No activities found to run, monkey aborted.")] * 2
        R.controller(self.s).launch(self.APP)
        self.assertEqual(self.tiles(), ["VLC"])
        self.assertIn("Tubi", self.s.last_error)
        self.assertEqual(self.connects, [])

    def test_no_answer_keeps_the_tile_and_tries_once_more(self):
        self.script = [answer(1, "error: closed")] * 4
        R.controller(self.s).launch(self.APP)
        self.assertEqual(self.tiles(), ["Tubi", "VLC"])
        self.assertEqual((len(self.sent), self.connects), (4, ["connect"]))
        self.assertIn("error: closed", self.s.last_error)
        self.assertNotIn("Tubi", self.s.last_error)

    def test_no_answer_then_opened(self):
        self.script = [answer(1, "error: closed")] * 2
        R.controller(self.s).launch(self.APP)
        self.assertEqual((len(self.sent), self.s.last_error, self.tiles()), (3, None, ["Tubi", "VLC"]))

    def test_a_timeout_is_tried_once_more(self):
        self.script = [subprocess.TimeoutExpired("adb", 12)]
        R.controller(self.s).launch(self.APP)
        self.assertEqual((len(self.sent), self.s.last_error), (2, None))
        self.script = [subprocess.TimeoutExpired("adb", 12)] * 2
        R.controller(self.s).launch(self.APP)
        self.assertEqual(self.tiles(), ["Tubi", "VLC"])
        self.assertTrue(self.s.last_error)

    def test_answer_for_the_last_tv_changes_nothing_here(self):
        self.script = [answer(0, "** No activities found to run, monkey aborted.")] * 2
        held = []
        self.s.bg = lambda fn, done=None: held.append((fn, done))
        R.controller(self.s).launch(self.APP)
        self.s.device = dict(TV_B)
        R.set_fav_apps(self.s, [self.APP])
        fn, done = held[0]
        done(*self.call(fn))
        self.assertEqual((self.tiles(), self.s.last_error), (["Tubi"], None))


class OwnList(Base):
    """A Samsung, LG or Roku says what it has: a tile for an app missing from that list goes."""
    def tv(self, kind):
        s = self.state()
        s.device = {"ip": A_IP, "name": "Living room", "kind": kind}
        return s

    def test_roku_without_the_app(self):
        s = self.tv("roku")
        s.sv.net["roku"].apps = [("Netflix", "12"), ("YouTube", "837")]
        R.set_fav_apps(s, [{"name": "Tubi", "link": "https://tubitv.com/"}, {"name": "Netflix", "link": "12"}])
        R.controller(s).launch({"name": "Tubi", "link": "https://tubitv.com/"})
        self.assertEqual(R.saved_apps(s), [{"name": "Netflix", "link": "12"}])
        self.assertTrue(s.last_error)
        self.assertEqual(s.sv.tv_apps(), [("Netflix", "12"), ("YouTube", "837")])

    def test_list_not_read_says_nothing_about_the_app(self):
        s = self.tv("roku")
        self.assertFalse(s.sv.lacks("https://tubitv.com/"))
        s = self.tv("samsung")
        self.assertFalse(s.sv.lacks(SV.tizen_link("3201512006963")))

    def test_samsung_own_tile(self):
        s = self.tv("samsung")
        s.sv.apps = [("YouTube", "111299001912", 2)]
        self.assertFalse(s.sv.lacks(SV.tizen_link("111299001912")))
        self.assertFalse(s.sv.lacks("netflix://"))                 # a usual link: the TV may know it by another id
        gone = {"name": "Plex", "link": SV.tizen_link("3201512006963")}
        R.set_fav_apps(s, [gone])
        R.controller(s).launch(gone)
        self.assertEqual(R.saved_apps(s), [])
        self.assertTrue(s.last_error)

    def test_samsung_list_arriving_redraws(self):
        s = self.tv("samsung")
        seen = []
        s.changed.connect(lambda: seen.append(1))
        s.sv._on_apps([("YouTube", "111299001912", 2)])
        self.assertTrue(seen)
        self.assertEqual(R.fav_apps(s), [{"name": "YouTube", "link": SV.tizen_link("111299001912")}])


class AppList(Base):
    def test_a_failed_read_waits_before_the_next(self):
        from PyQt6.QtWidgets import QWidget
        s = self.state()
        if A.T is None:
            A.T = A.Theme(APP, {})
        jobs = []
        s.bg = lambda fn, done=None: jobs.append(done)
        panel = QWidget()
        panel.place = lambda: None
        grid = R.AppGrid(s, panel)
        clock = [1000.0]
        with mock.patch.object(R.time, "monotonic", lambda: clock[0]):
            grid._read_tv()
            self.assertEqual(len(jobs), 1)
            jobs[0](None, OSError("no package list"))
            grid._read_tv()
            self.assertEqual(len(jobs), 1)
            clock[0] += R.LIST_RETRY_S + 1
            grid._read_tv()
            self.assertEqual(len(jobs), 2)


class Adb(Base):
    def setUp(self):
        super().setUp()
        for d in (A._ADB_HOST, A._ADB_FAILS, A._ADB_SAID):
            p = mock.patch.dict(d, clear=True)
            p.start()
            self.addCleanup(p.stop)
        def no_adb(*a, **k):
            raise AssertionError("a test never runs adb")
        for target, name, value in ((A, "_ADB_HELD", set()), (A, "_ADB_UP", []), (A, "_adb_say", lambda *a: None),
                                    (A, "adb_cmd", no_adb), (A.P, "run", no_adb),
                                    (A.P, "adb_available", lambda *a: True), (A, "adb_mdns", lambda *a: {})):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_adb_usable(self):
        self.assertTrue(A.adb_usable("device", False, 0))
        self.assertTrue(A.adb_usable("offline", True, 1))
        self.assertTrue(A.adb_usable("offline", True, 2))
        self.assertFalse(A.adb_usable("offline", True, 3))
        self.assertFalse(A.adb_usable("offline", False, 1))          # it never worked in this run
        for st in ("closed", "unauthorized", "missing"):
            self.assertFalse(A.adb_usable(st, True, 0), st)

    def test_two_missed_checks_keep_adb_the_third_drops_it(self):
        s = self.state()
        self.assertFalse(s.adb_ok())
        A._adb_good(A_IP)
        seen = []
        for _ in range(3):
            A._adb_remember(A_IP, "offline")
            seen.append(s.adb_ok())
        self.assertEqual(seen, [True, True, False])
        A._adb_good(A_IP)
        self.assertTrue(s.adb_ok())

    def test_a_refusal_or_a_closed_port_drops_it_at_once(self):
        s = self.state()
        for st in ("unauthorized", "closed"):
            A._adb_good(A_IP)
            A._adb_remember(A_IP, st)
            self.assertFalse(s.adb_ok(), st)
            A._adb_remember(A_IP, "offline")                         # and a missed check later is not a link
            self.assertFalse(s.adb_ok(), st)

    def test_never_connected_is_not_held(self):
        s = self.state()
        A._adb_remember(A_IP, "offline")
        self.assertFalse(s.adb_ok())

    def state_of(self, answers):
        asked = []

        def port(ip, p, tries=1):
            asked.append(tries)
            return answers
        with mock.patch.object(A, "_port_answers", port), mock.patch.object(A, "live_conf", lambda: {}):
            return A.adb_state(A_IP, force=True), asked

    def test_silence_after_a_working_link_is_not_adb_switched_off(self):
        A._adb_good(A_IP)
        self.assertEqual(self.state_of(None), ("offline", [2]))      # asked twice, and no 60 s of "closed"
        self.assertIn(A_IP, A._ADB_HELD)

    def test_a_refused_port_is_closed(self):
        A._adb_good(A_IP)
        self.assertEqual(self.state_of(False), ("closed", [2]))
        self.assertNotIn(A_IP, A._ADB_HELD)

    def test_silence_without_a_link_before_stays_closed(self):
        self.assertEqual(self.state_of(None), ("closed", [1]))


class CannotConnect(Exception):
    """By name, as fling_app tells androidtvremote2's apart."""


class Session(Base):
    def setUp(self):
        super().setUp()
        self.fails, self.links = 0, []
        test = self

        async def connect(remote):
            if test.fails:
                test.fails -= 1
                raise CannotConnect("no answer")
        make = A.ATV._make

        def made(atv, host, key):
            r = make(atv, host, key)
            r.async_connect = lambda: connect(r)
            r.send_launch_app_command = test.links.append
            return r
        p = mock.patch.object(A.ATV, "_make", made)
        p.start()
        self.addCleanup(p.stop)
        self.pair(A_IP)
        self.s = self.state()
        self.s.atv.switch(A_IP)

    def test_unreachable(self):
        self.assertTrue(A.ATV.unreachable(CannotConnect()))
        self.assertTrue(A.ATV.unreachable(TimeoutError()))
        self.assertTrue(A.ATV.unreachable(OSError()))
        self.assertFalse(A.ATV.unreachable(ValueError("InvalidAuth")))

    def test_a_connect_nobody_asked_for_fails_quietly_a_key_says_so(self):
        self.fails = 99
        self.s.atv.connect(A_IP)
        spin(lambda: False, 0.3)
        self.assertIsNone(self.s.last_error)
        self.s.tv_key(19)
        self.assertTrue(spin(lambda: self.s.last_error))

    def test_opening_an_app_connects_once_more(self):
        self.fails = 1
        self.s.atv.launch(A_IP, "netflix://")
        self.assertTrue(spin(lambda: self.links == ["netflix://"], 5))
        self.assertIsNone(self.s.last_error)

    def test_a_key_is_not_sent_again(self):
        self.fails = 1
        self.s.tv_key(19)
        self.assertTrue(spin(lambda: self.s.last_error))
        spin(lambda: False, 1.3)
        self.assertEqual(self.made[-1].keys, [])


class Back(Link):
    """The chosen TV answers again: its remote session is started for it."""
    def test_android_tv(self):
        asked = []
        self.s.atv.connect = asked.append
        for x in (True, False, False, False):
            self.check(x)
        self.assertEqual(asked, [A_IP])                               # the first answer after the start
        self.check(True)
        self.check(True)
        self.assertEqual(asked, [A_IP, A_IP])

    def test_one_failed_check_between_is_not_back(self):
        asked = []
        self.s.atv.connect = asked.append
        for x in (True, False, True):
            self.check(x)
        self.assertEqual(asked, [A_IP])

    def test_a_dropped_session_comes_back_while_the_tv_answers(self):
        asked = []
        self.s.atv.connect = asked.append
        self.check(True)
        self.s._relink_at -= 30                                       # half a minute on, still not connected
        self.check(True)
        self.check(True)
        self.assertEqual(asked, [A_IP, A_IP])

    def test_samsung_reconnects_quietly(self):
        s = self.s
        s.device = {"ip": A_IP, "name": "Living room", "kind": "samsung"}
        asked = []
        s.sv.samsung.connect_to = lambda d: asked.append(d["ip"])
        s.sv.samsung.state = "error"
        self.check(True)
        self.assertEqual(asked, [A_IP])
        s.sv._on_remote("error")
        self.assertIsNone(s.last_error)                               # FlingPort's own try: no error line
        s.sv._reconnect()                                             # a key press found the link down
        s.sv._on_remote("error")
        self.assertTrue(s.last_error)

    def test_a_key_press_says_when_the_tv_is_gone(self):
        s = self.s
        s.device = {"ip": A_IP, "name": "Living room", "kind": "roku"}
        r = s.sv.net["roku"]
        r.key = lambda code: True
        s.sv._quiet = True
        s.sv._on_net(r, "error")
        self.assertIsNone(s.last_error)
        s.sv.key(19)
        s.sv._on_net(r, "error")
        self.assertTrue(s.last_error)

    def test_samsung_waiting_for_allow_is_left_alone(self):
        s = self.s
        s.device = {"ip": A_IP, "name": "Living room", "kind": "samsung"}
        asked = []
        s.sv.samsung.connect_to = lambda d: asked.append(d["ip"])
        for st in ("denied", "waiting", "connecting", "ready"):
            s.sv.samsung.state = st
            s.sv.link_up()
        self.assertEqual(asked, [])


class LastTv(Base):
    def test_error_line_of_a_job_for_the_last_tv(self):
        s = self.state()
        s._say_for(B_IP, "late")
        self.assertIsNone(s.last_error)
        self.assertEqual(self.told, [])
        s._say_for(B_IP, "late", toast=True)
        self.assertEqual(self.told, ["late"])
        s._say_for(A_IP, "now")
        self.assertEqual(s.last_error, "now")

    def test_adb_switched_off_on_the_last_tv_leaves_this_ones_state(self):
        s = self.state()
        jobs = []
        s.bg = lambda fn, done=None: jobs.append(done)
        s.adb_action("disconnect")
        s.device = dict(TV_B)
        s.tvm = {"state": "PLAYING", "title": "x"}
        shown = []
        s._set_adb_ui = lambda *a: shown.append(a)
        jobs[0]({"ok": True, "msg": "ADB отключён", "state": "off"}, None)
        self.assertEqual((s.tvm.get("title"), shown, s.last_error), ("x", [], None))

    def test_tv_screen_asked_for_the_last_tv_is_not_started(self):
        s = self.state()
        jobs, started = [], []
        s.bg = lambda fn, done=None, own=False: jobs.append(done)
        s.screen._start = lambda exe, ip, *a, **k: started.append(ip)
        s.screen.open("screen")
        s.device = dict(TV_B)
        jobs[0]({"exe": "scrcpy"}, None)
        self.assertEqual((started, len(jobs), s.last_error), ([], 1, None))

    def test_tv_screen_asked_again_for_this_tv_opens_it(self):
        s = self.state()
        jobs, started = [], []
        s.bg = lambda fn, done=None, own=False: jobs.append(done)
        s.screen._start = lambda exe, ip, *a, **k: started.append(ip)
        s.conf["live_enc"] = {A_IP: {}, B_IP: {}}
        s.screen.open("live")
        s.device = dict(TV_B)
        s.screen.open("live")                                         # the live window follows the TV
        self.assertEqual(len(jobs), 1)
        jobs[0]({"exe": "scrcpy"}, None)
        self.assertEqual((started, len(jobs)), ([], 2))
        jobs[1]({"exe": "scrcpy"}, None)
        self.assertEqual(started, [B_IP])


class HttpRemote(unittest.TestCase):
    """A Roku, Philips or Panasonic: one request without an answer is not "the TV is off"."""
    def setUp(self):
        import fling_nettv as NT
        self.r = r = NT.make_remotes({}, lambda: None)["roku"]
        self.addCleanup(r.close)
        r.tv = {"ip": A_IP, "kind": "roku"}
        r.state = "ready"
        self.hello = []
        r._hello = lambda tv: self.hello.append(1) if self.alive else (_ for _ in ()).throw(OSError("gone"))
        self.alive = True
        self.calls = []

    def lost(self, times):
        def fn():
            self.calls.append(1)
            if len(self.calls) <= times:
                raise OSError("timed out")
        return fn

    def test_a_lost_key_press_keeps_the_remote_and_is_not_sent_again(self):
        self.r._do(self.lost(1))
        self.assertTrue(spin(lambda: self.hello == [1]))
        spin(lambda: False, 0.1)
        self.assertEqual((self.r.state, len(self.calls)), ("ready", 1))

    def test_a_tv_that_is_gone_is_an_error(self):
        self.alive = False
        self.r._do(self.lost(1))
        self.assertTrue(spin(lambda: self.r.state == "error"))
        self.assertEqual(len(self.calls), 1)

    def test_opening_an_app_is_sent_once_more(self):
        self.r._do(self.lost(1), again=True)
        self.assertTrue(spin(lambda: len(self.calls) == 2))
        spin(lambda: False, 0.1)
        self.assertEqual((self.r.state, self.hello), ("ready", []))


class PanelRows(Base):
    def setUp(self):
        super().setUp()
        import fling_platform as P
        for target, name, value in ((P.RemoteKeyHook, "start", lambda self, *a, **k: None),
                                    (P.GlobalHotkey, "start", lambda self, *a, **k: None)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        if A.T is None:
            A.T = A.Theme(APP, {})
        self.s = self.state()
        self.panel = A.Panel(self.s)
        self.addCleanup(self.panel.deleteLater)

    def offered(self):
        self.panel.sync()
        return self.panel.r_setup_pair.isVisibleTo(self.panel.r_setup)

    def test_no_pairing_offer_for_a_device_without_the_tv_remote(self):
        self.assertTrue(self.offered())                               # not probed yet: may be a TV
        self.s.caps[A_IP] = (8008, 8009)
        self.assertFalse(self.offered())
        self.assertTrue(self.panel.r_setup_wake.isVisibleTo(self.panel.r_setup))
        self.s.caps[A_IP] = (6466, 8009)
        self.assertTrue(self.offered())

    def test_tiles_hidden_on_a_tv_that_opens_no_apps(self):
        box = self.panel.grid_box
        self.s.device = {"ip": A_IP, "name": "Living room", "kind": "philips"}
        self.panel.sync()
        self.assertFalse(box.isVisibleTo(self.panel.b_apps))
        self.s.device = {"ip": A_IP, "name": "Living room", "kind": "roku"}
        self.panel.sync()
        self.assertTrue(box.isVisibleTo(self.panel.b_apps))


class Playing(Base):
    """The "playing" card over a Cast status read that got no answer."""
    NOW = {"state": "PLAYING", "title": "Film", "elapsed": 10.0, "volume": 30}

    def setUp(self):
        super().setUp()
        for name in ("youtube_lookup", "youtube_meta"):                # never the network
            p = mock.patch.object(A, name, lambda *a, **k: {})
            p.start()
            self.addCleanup(p.stop)

    def test_step(self):
        self.assertEqual(A.cast_status_step(self.NOW, {}, 1), self.NOW)
        self.assertEqual(A.cast_status_step(self.NOW, {"volume": 40}, 1), {**self.NOW, "volume": 40})
        self.assertEqual(A.cast_status_step(self.NOW, {}, 2), {})
        self.assertEqual(A.cast_status_step({}, {"volume": 40}, 1), {"volume": 40})
        new = {"state": "PAUSED", "title": "Film"}
        self.assertEqual(A.cast_status_step(self.NOW, new, 0), new)

    def test_one_missed_read_keeps_the_card_the_second_clears_it(self):
        s = self.state()
        s.bg = lambda fn, done=None: done(fn(), None)
        s._scanned = True
        s.catt_ok = True              # else the panel is the first setup, whatever the TV says
        s.media.observe = lambda st: None
        reads = [dict(self.NOW), OSError("no answer"), dict(self.NOW), OSError(), OSError(), dict(self.NOW)]

        def info(ip):
            r = reads.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        seen = []
        with mock.patch.object(A.CAST, "available", True), mock.patch.object(A.CAST, "info", info):
            while reads:
                REFRESH(s, with_tab=False)
                seen.append(s.panel == "casting")
        self.assertEqual(seen, [True, True, True, True, False, True])

    def test_a_missed_read_for_the_last_tv_is_not_counted(self):
        s = self.state()
        s._cast_missed = 0
        jobs = []
        s.bg = lambda fn, done=None: jobs.append((fn, done))
        s._scanned = True
        with mock.patch.object(A.CAST, "available", True), \
                mock.patch.object(A.CAST, "info", mock.Mock(side_effect=OSError())):
            REFRESH(s, with_tab=False)
            fn, done = jobs[0]
            r = fn()
        s.device = dict(TV_B)
        done(r, None)
        self.assertEqual((s._cast_missed, s.status), (0, {}))


if __name__ == "__main__":
    unittest.main()


class UsualSet(unittest.TestCase):
    """The usual apps the user adds in one go: all with ADB, those the remote opens without it,
    none on a TV that lists its own apps or opens none."""
    def test_by_way(self):
        import fling_remote as R
        from unittest import mock
        s = object()
        with mock.patch.object(R, "launch_way", lambda _s: "adb"):
            self.assertEqual([c["name"] for c in R.usual_set(s)], [n for n, _, _ in R.F.TV_APPS])
        with mock.patch.object(R, "launch_way", lambda _s: "remote"):
            got = R.usual_set(s)
            self.assertTrue(got and all(R.own_link(c["link"]) for c in got))
            self.assertLess(len(got), len(R.F.TV_APPS))
        for way in ("own", "none"):
            with mock.patch.object(R, "launch_way", lambda _s, w=way: w):
                self.assertEqual(R.usual_set(s), [])
