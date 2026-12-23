# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The "Fling Agent" mini app's side of FlingPort: what the card is told and what it may ask for."""
import json
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_PROFILE", tempfile.mkdtemp(prefix="fling-test-"))
import fling_tvagent as AG
import fling_widgetagent as WA
import fling_widgets as W

IP = "192.0.2.9"


class Tv:
    """The TV as adb shows it."""

    def __init__(self, code=0, alive=False, dim=None):
        self.code, self.alive, self.level = code, alive, dim
        self.up, self.takes, self.did = True, True, []
        self.rows, self.cleaned, self.fresh = "", "", []

    def adb(self, ip, args, timeout=20):
        a = " ".join(args)
        self.did.append(a)
        out = ""
        if not self.up:
            return subprocess.CompletedProcess(args, 1, "", "error: device offline")
        if "dumpsys package" in a:
            out = (f"    versionCode={self.code} minSdk=21\n" if self.code else "") + ("asked\n" if "asked" in a else "")
        elif args[0] == "install":
            if self.takes:
                self.code, out = AG.VERSION_CODE, "Success"
            else:
                out = "Failure [INSTALL_FAILED_USER_RESTRICTED]"
        elif "start-foreground-service" in a:
            self.alive = True
        elif "content query" in a and self.alive:
            out = "Row: 0 key=problem, value=hot\t88 °C\nRow: 1 key=problem, value=wifi_sleeps\t\n" + self.rows
        elif "kill-all" in a:
            out = self.cleaned
        elif "getprop" in a:
            out = "34\n"
        return subprocess.CompletedProcess(args, 0, out, "")

    def link(self, *_):
        if not self.alive or self.level is None:
            return None

        def dim(level=None):
            if level is not None:
                self.level = level
            return self.level
        return types.SimpleNamespace(has=lambda f: f == "dim", dim=dim,
                                     call=lambda op, timeout=4.0, **a: self.fresh.append((op, a)))


class Rx:
    dim_level = 0

    def dim_is(self, ip, level):
        self.dim_level = level


class Agent(unittest.TestCase):
    def setUp(self):
        self.tv, self.later, self.saved, self.setup = Tv(), [], [], []
        self.adb, self.said = True, None
        rx = Rx()
        F = types.SimpleNamespace(AG=AG, _ADB="adb", _adb_serial=lambda ip: ip + ":5555", _adb_cached=lambda ip: self.said,
                                  adb_cmd=self.tv.adb, save_conf=self.saved.append, R=types.SimpleNamespace(controller=lambda s: rx))
        self.s = types.SimpleNamespace(ip=IP, conf={}, tv_health={}, adb_ok=lambda: self.adb,
                                       changed=types.SimpleNamespace(emit=lambda: None),
                                       bg=lambda fn, done, own=False: self.later.append((fn, done)))
        self.kind = True
        for p in (mock.patch.object(WA, "F", F), mock.patch.object(WA.TV, "android", lambda s: self.kind),
                  mock.patch.object(WA.TV, "adb_known", lambda s: self.adb or self.known), mock.patch.object(AG, "link_for", self.tv.link),
                  mock.patch.object(AG, "apk_path", lambda: "x.apk"), mock.patch.object(WA.time, "sleep", lambda n: None),
                  mock.patch.dict(AG._refused, clear=True), *(mock.patch.object(WA, n, type(getattr(WA, n))()) for n in ("_KNOWN", "_NEXT", "_ASKING", "_BUSY"))):
            p.start()
            self.addCleanup(p.stop)
        self.known = False

    def work(self):
        while self.later:
            fn, done = self.later.pop(0)
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            done(r, e)

    def info(self):
        WA.info(self.s)
        self.work()
        return WA.info(self.s)

    def run_(self, action):
        got = []
        WA.run(self.s, action, types.SimpleNamespace(open_setup=lambda: self.setup.append(1)), got.append)
        return got

    def test_the_states(self):
        self.assertEqual(WA.info(self.s)["state"], "checking")          # not "missing" before the TV has said so
        self.work()
        for code, alive, state in ((0, False, "missing"), (AG.VERSION_CODE - 1, True, "old"), (AG.VERSION_CODE, False, "silent"),
                                   (AG.VERSION_CODE, True, "ok"), (AG.VERSION_CODE + 1, True, "ok")):
            WA._NEXT.clear()
            self.tv.code, self.tv.alive = code, alive
            d = self.info()
            self.assertEqual((d["state"], d["code"]), (state, code or None))
        self.assertEqual(d["problems"], [{"code": "hot", "detail": "88 °C"}])      # what FlingPort mends itself isn't told
        self.kind = False
        self.assertIsNone(WA.info(self.s))

    def test_no_answer_is_not_missing_and_the_tv_is_let_be(self):
        self.tv.up = False
        self.assertEqual(self.info()["state"], "checking")
        self.assertEqual(len(self.tv.did), 1)
        self.info()
        self.assertEqual(len(self.tv.did), 1)

    def test_without_adb(self):
        self.adb = False
        self.assertEqual(self.info()["state"], "noadb")
        self.said = "unauthorized"
        self.assertEqual(self.info()["state"], "asking")
        self.assertEqual(self.tv.did, [])                                 # nothing is asked over it
        self.assertEqual((self.run_("connect"), self.setup), ([None], [1]))
        with self.assertRaises(W.ApiError):
            self.run_("install")

    def test_a_tv_asleep_keeps_what_was_known(self):
        self.tv.code, self.tv.alive = AG.VERSION_CODE, True
        self.info()
        self.adb, self.known = False, True
        self.assertEqual((self.info()["state"], WA.info(self.s)["online"], WA.allowed(WA.info(self.s))), ("ok", False, ("connect",)))
        for call in (lambda: self.run_("refresh"), lambda: WA.dim(self.s, 20, print)):
            with self.assertRaises(W.ApiError):
                call()

    def test_put_on(self):
        self.info()
        self.assertEqual(WA.allowed(WA.info(self.s)), ("install", "refresh"))
        got = self.run_("install")
        self.assertEqual((WA.info(self.s)["busy"], WA.allowed(WA.info(self.s))), ("install", ()))
        with self.assertRaises(W.ApiError):
            self.run_("install")                                          # one at a time
        self.work()
        self.assertEqual((got, WA.info(self.s)["state"], WA.info(self.s)["busy"]), ([None], "ok", ""))
        self.assertEqual((self.s.conf["tv_helper"], len(self.saved)), ("yes", 1))

    def test_the_link_waits_for_the_agent_to_wake(self):
        self.tv.code, self.tv.alive, self.tv.level = AG.VERSION_CODE, True, 0
        link = self.tv.link
        with mock.patch.object(AG, "link_for", lambda *a: link() if any("content query" in x for x in self.tv.did) else None):
            self.assertEqual(self.info()["dim"], 0)

    def test_a_refusal_is_told_and_a_press_asks_again(self):
        self.tv.takes = False
        self.info()
        for n in (1, 2):
            got = self.run_("install")
            self.work()
            self.assertEqual(got, ["Failure [INSTALL_FAILED_USER_RESTRICTED]"])
            self.assertEqual(sum(a.startswith("install") for a in self.tv.did), n)
        self.assertEqual(WA.info(self.s)["state"], "missing")
        AG.ensure(self.tv.adb, IP)                                        # FlingPort by itself: not today
        self.assertEqual(sum(a.startswith("install") for a in self.tv.did), 2)

    def test_cleaning_up(self):
        row = "MemAvailable:  {} kB\n/dev/block/dm-9 11000000 9000000 {} 82% /data\n"
        self.tv.code, self.tv.alive, self.tv.level = AG.VERSION_CODE, True, 0
        self.tv.rows = "Row: 2 key=ram_free, value=1000\n"
        self.assertEqual(self.info()["facts"], {"ramFree": 1000})
        for cleaned, want in ((row.format(500, 700) + "---\n" + row.format(800, 900) + "done\n", {"ram": 307200, "disk": 204800}), ("Killed\n", None)):
            self.tv.cleaned, got = cleaned, []
            WA.run(self.s, "clean", None, lambda *a: got.append(a))
            self.assertEqual((WA.info(self.s)["busy"], WA.allowed(WA.info(self.s))), ("clean", ()))
            self.work()
            self.assertEqual((got[0][0] is None, got[0][1]), (want is not None, want))
            self.assertEqual((WA.info(self.s)["busy"], WA.info(self.s)["state"]), ("", "ok"))
            self.assertEqual(WA.info(self.s)["facts"], {"ramFree": 800 * 1024})       # not the agent's older number
        self.tv.code = 0
        WA._NEXT.clear()
        self.assertNotIn("clean", WA.allowed(self.info()))                # nothing is run on a TV without the agent

    def test_a_press_looks_afresh(self):
        self.tv.code, self.tv.alive, self.tv.level = AG.VERSION_CODE, True, 0
        self.info()
        self.assertEqual(self.tv.fresh, [])
        self.run_("refresh")
        self.work()
        self.assertEqual(self.tv.fresh, [("health", {"fresh": True})])

    def test_dimming(self):
        self.tv.code, self.tv.alive = AG.VERSION_CODE, True
        self.assertIsNone(self.info()["dim"])                             # not allowed to draw over apps
        WA._NEXT.clear()
        self.tv.level = 40
        self.assertEqual(self.info()["dim"], 40)
        got = []
        WA.dim(self.s, 60, got.append)
        self.work()
        self.assertEqual((got, self.tv.level, WA.info(self.s)["dim"]), ([None], 60, 60))


class Numbers(unittest.TestCase):
    def test_only_whole_numbers(self):
        self.assertEqual(WA.facts({"ram_free": "524288000", "temp_c": "61", "wifi_rssi": "-58", "disk_free": "", "disk_total": "1e9",
                                   "network": "wifi", "model": "X"}), {"ramFree": 524288000, "temp": 61, "rssi": -58})
        self.assertEqual(WA.facts({"network": "ethernet"}), {"wired": True})

    def test_how_much_was_freed(self):
        row = "MemAvailable:  {} kB\n/dev/block/dm-9 11000000 9000000 {} 82% /data\n"
        self.assertEqual(WA.freed(row.format(500, 700) + "---\n" + row.format(800, 600) + "done\n"),
                         ({"ram": 300 * 1024, "disk": 0}, {"ram": 800 * 1024, "disk": 600 * 1024}))
        self.assertEqual(WA.freed("---\ndone\n"), ({"ram": 0, "disk": 0}, {"ram": None, "disk": None}))
        for cut in ("", None, row.format(1, 1), row.format(1, 1) + "---\n" + row.format(2, 2)):
            self.assertIsNone(WA.freed(cut))


class Bridge(unittest.TestCase):
    """Only FlingPort's own files, a fixed list, and only what fits the state."""

    def ask(self, api, method, args=None):
        got = []
        api.call(method, json.dumps(args or {}), lambda v, c: got.append((v, c)))
        self.assertEqual(len(got), 1)
        return got[0]

    def test_it(self):
        did = []

        class Link:
            now = {"state": "missing", "code": None, "problems": [{"code": "hot", "detail": "at 192.0.2.9"}], "dim": None, "busy": "",
                   "facts": {"ramFree": 5, "wired": True, "temp": "61", "ip": 7},
                   "can": ("install",), "ip": IP}

            def agent(self):
                return self.now

            def agent_run(self, action, done):
                did.append(action)
                done(None, {"ram": 1, "disk": 2} if action == "clean" else None)

            def agent_dim(self, level, done):
                did.append(level)
                done("no")
        rec = W.clean_record({"module": "MMM-FlingPortAgent", "permissions": ["agent"], "enabled": True})
        store = W.Store(os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "s.json"))
        no = W.Api(rec, store, Link(), lambda: 0.0)
        for m, a in (("agent.get", {}), ("agent.run", {"action": "install"}), ("agent.dim", {"level": 0})):
            self.assertEqual(self.ask(no, m, a), (None, "denied"))
        api = W.Api(rec, store, Link(), lambda: 0.0, own=True)
        d = self.ask(api, "agent.get")[0]
        self.assertEqual(set(d), {"state", "code", "problems", "dim", "busy", "online", "facts"})
        self.assertEqual(d["facts"], {"ramFree": 5, "wired": True})
        self.assertNotIn(IP, json.dumps(d))
        for bad in ({"action": "shell"}, {"action": ["install"]}, {}, {"action": "install", "cmd": "id"}):
            self.assertEqual(self.ask(api, "agent.run", bad)[1], "bad")
        for bad in (10, 100, "20", True, False, 20.0, None):
            self.assertEqual(self.ask(api, "agent.dim", {"level": bad})[1], "bad", bad)
        self.assertEqual(self.ask(api, "agent.run", {"action": "start"})[1], "unavailable")
        self.assertEqual(self.ask(api, "agent.dim", {"level": 20})[1], "unavailable")
        self.assertEqual(did, [])
        self.assertEqual(self.ask(api, "agent.run", {"action": "install"}), (True, None))
        Link.now = {**Link.now, "dim": 0, "can": ("clean",)}
        api2 = W.Api(rec, store, Link(), lambda: 9.0, own=True)
        self.assertEqual(self.ask(api2, "agent.run", {"action": "clean"}), ({"ram": 1, "disk": 2}, None))
        did.pop()
        self.assertEqual(self.ask(api, "agent.dim", {"level": 20}), (None, "failed"))
        self.assertEqual(self.ask(api, "agent.dim", {"level": 40})[1], "rate")
        self.assertEqual(did, ["install", 20])


if __name__ == "__main__":
    unittest.main()
