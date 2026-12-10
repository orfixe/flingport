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
                (A.State, "_probe", staticmethod(lambda d, seen: (self.now[d["ip"]], (8009,) if self.now[d["ip"]] else ()))),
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

    def test_woken_tv_is_online_at_once(self):
        for x in (True, False, False):
            self.check(x)
        self.s.mark_online(A_IP)
        self.assertIs(self.s.online[A_IP], True)
        self.assertIs(self.check(False), True)                    # and one failed check is one again


class Probe(unittest.TestCase):
    def test_silence_is_asked_twice_an_answer_once(self):
        calls = []

        def once(d, seen):
            calls.append(d["ip"])
            return self.answers.pop(0)
        with mock.patch.object(A.State, "_probe_once", staticmethod(once)):
            self.answers = [(False, ()), (True, (8009,))]
            self.assertEqual(A.State._probe(TV_A, {}), (True, (8009,)))
            self.answers = [(True, (6466,))]
            self.assertEqual(A.State._probe(TV_A, {}), (True, (6466,)))
            self.answers = [(None, ())]
            self.assertEqual(A.State._probe(TV_A, {}), (None, ()))
        self.assertEqual(len(calls), 4)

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


if __name__ == "__main__":
    unittest.main()
