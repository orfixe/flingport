# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Dimming from the press on the card to the agent's socket and back: the real page bridge, permissions, worker
threads and AgentLink, against an agent on 127.0.0.1 that answers as android/tvagent does (Link.java, Dim.java).
The layer on the picture itself is the TV's and is not checked here.  From desktop/:
    python3 -m unittest tests.test_miniapp_dim"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_PROFILE", tempfile.mkdtemp(prefix="fling-test-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PyQt6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv[:1])
import fling_app as A                                               # noqa: E402
import fling_widgetagent as WA                                      # noqa: E402
import fling_widgets as W                                           # noqa: E402
import fling_widgetui as U                                          # noqa: E402
from tests.test_miniapp_sleep import FakeEngine, as_pages, spin               # noqa: E402

CARD = getattr(W, "DIM_CARD", "MMM-FlingPortAgent")                  # 1.0.0 dimmed from the Fling Agent card
IP = "192.0.2.10"


class Agent:
    """The agent's process on the TV. The level is its own (Dim.level) and outlives every connection."""
    hello = {"code": 9, "features": ["ping", "dim", "health"]}

    def more(self, c, m) -> dict:
        """What a newer one answers besides."""
        return {}

    def __init__(self):
        self.level, self.overlay, self.holds, self.frozen = 0, True, True, 0
        self.asked, self.socks = [], []                              # every "dim" it was sent; None: only asked for the level
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.ear = threading.Thread(target=self.serve, daemon=True)
        self.ear.start()

    def close(self):
        """Its thread ends first: on Linux one still in accept() takes the next test's connection, whose socket gets the same number."""
        try:
            self.srv.shutdown(socket.SHUT_RDWR)
        except OSError:                                              # Windows: a listening socket has nothing to shut
            pass
        self.srv.close()
        self.ear.join(3)

    def serve(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.socks.append(c)
            threading.Thread(target=self.talk, args=(c,), daemon=True).start()

    def talk(self, c):
        silent, self.frozen = self.frozen, 0                         # this connection stays without an answer
        try:
            c.sendall((json.dumps({"ev": "hello", "proto": 1, **self.hello, "perm": {}}) + "\n").encode())
            for line in c.makefile("rb"):
                m = json.loads(line)
                if silent:
                    continue
                r = {"id": m["id"], "ok": True}
                if m["op"] == "dim":
                    want = m.get("level")
                    self.asked.append(want)
                    if want and not self.overlay:
                        r = {"id": m["id"], "ok": False, "err": "overlay"}
                    else:
                        if want is not None:
                            self.level = want
                        r["dim"], r["max"] = self.level, 80
                        if want and not self.holds:                  # Dim.apply fails after the answer
                            self.level = 0
                r.update(self.more(c, m))
                c.sendall((json.dumps(r) + "\n").encode())
        except (OSError, ValueError):
            pass

    def drop(self):
        for c in self.socks:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.socks.clear()


class Path(unittest.TestCase):
    def setUp(self):
        self.tv, self.grants = Agent(), True
        self.addCleanup(self.tv.close)
        self.addCleanup(self.tv.drop)

        def adb(ip, args, timeout=20, **k):
            a, out = " ".join(args), ""
            if "dumpsys package" in a:
                out = f"    versionCode={A.AG.VERSION_CODE} minSdk=21\nasked\n"
            elif "content query" in a:
                out = "Row: 0 key=uptime, value=5\n"
            elif "SYSTEM_ALERT_WINDOW allow" in a and self.grants:
                self.tv.overlay = True
            return subprocess.CompletedProcess(args, 0, out, "")
        self.shell = adb                                             # what the box's own shell answers
        fwd = lambda lk, *a: subprocess.CompletedProcess(a, 0, f"{self.tv.port}\n" if a[1] == "tcp:0" and self.there(lk.serial) else "", "")
        S = A.State
        for p in (*(mock.patch.object(S, n, lambda *a, **k: None) for n in ("refresh", "scan")),
                  mock.patch.object(S, "tv_paired", True), *self.link(),
                  mock.patch.object(S, "tv_status", lambda s, d: True),
                  mock.patch.object(A.AG.AgentLink, "_adb", fwd), mock.patch.object(A.AG.AgentLink, "call", self.quick(A.AG.AgentLink.call)),
                  *(mock.patch.object(WA, n, type(getattr(WA, n))()) for n in ("_KNOWN", "_NEXT", "_ASKING", "_BUSY")),
                  mock.patch.dict(A.AG._links, clear=True), mock.patch.dict(A.AG._link_miss, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        self.state = A.State()
        self.state.device = {"ip": IP, "name": "Living room", "model": "Demo TV"}
        self.lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        pkg = W.Package(W.read_package(next(p for p in W.bundled() if os.path.basename(p) == CARD)))
        self.lib.install(pkg, pkg.permissions, [])
        self.pages()
        self.cards = U.Cards(self.state, None, self.lib, FakeEngine(self.lib))
        self.addCleanup(self.close)
        self.cards.show()
        self.n = 0

    def pages(self):
        as_pages(self)

    def there(self, serial):
        return True

    def link(self):
        """ADB is always up here; Dropped has one that comes and goes."""
        return (mock.patch.object(A.State, "adb_ok", lambda s: True), mock.patch.object(A, "adb_cmd", lambda *a, **k: self.shell(*a, **k)),
                mock.patch.object(WA, "reach", lambda ip: True, create=True))

    @staticmethod
    def quick(real):
        return lambda lk, op, timeout=4.0, **a: real(lk, op, min(timeout, 0.5), **a)

    def close(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.deleteLater()

    @property
    def card(self):
        return self.cards.cards[CARD]

    def ask(self, method, args=None):
        self.n += 1
        c, mark = self.card, f"__flingportReply({self.n},"
        c.api.tool_calls = W.Rate(99, lambda: 0.0)
        c.message(json.dumps([self.n, method, json.dumps(args or {})]))
        got = lambda: [j for j in c.view.js if mark in j]
        self.assertTrue(spin(got, 8), method)
        value, code = json.loads("[" + got()[0].split(mark, 1)[1].rsplit(")", 1)[0] + "]")
        return json.loads(value) if value else value, code

    def told(self):
        return self.ask("agent.get")[0]

    def ready(self):
        self.assertTrue(spin(lambda: self.told()["state"] == "ok", 5))

    def press(self, level):
        return self.ask("agent.dim", {"level": level})[1]

    def test_a_press_sends_that_level_and_the_card_shows_what_the_tv_says(self):
        self.ready()
        self.assertEqual(self.told()["dim"], 0)                      # nothing is dimmed by itself
        self.assertEqual([x for x in self.tv.asked if x is not None], [])
        for level in (20, 80, 40, 0):
            self.assertIsNone(self.press(level))
            self.assertEqual((self.tv.level, self.told()["dim"]), (level, level))
        self.assertEqual([x for x in self.tv.asked if x is not None], [20, 80, 40, 0])

    def test_nothing_but_a_press_changes_the_level(self):
        self.ready()
        self.press(60)
        self.tv.asked.clear()
        self.tv.drop()                                               # the connection is gone, and comes back
        self.assertTrue(spin(lambda: not A.AG._links[A._adb_serial(IP)].alive, 3))
        self.ask("agent.run", {"action": "refresh"})
        self.cards.hide()                                            # the panel, the page and another TV
        self.cards.unload()
        self.cards.show()
        self.cards.push()
        self.state.device = {"ip": "192.0.2.11", "name": "Other", "model": "Demo TV"}
        self.cards.push()
        self.state.device = {"ip": IP, "name": "Living room", "model": "Demo TV"}
        WA._NEXT.clear()                                             # and the look every five minutes
        self.cards.push()
        self.assertTrue(spin(lambda: not WA._ASKING, 5))
        self.assertEqual([x for x in self.tv.asked if x is not None], [])
        self.assertEqual((self.tv.level, self.told()["dim"]), (60, 60))

    def test_a_press_gets_through_a_connection_that_went_stale(self):
        self.ready()
        self.tv.drop()
        self.assertIsNone(self.press(40))
        self.assertEqual(self.tv.level, 40)

    def test_a_press_gets_through_after_one_missed_connection(self):
        """The agent was starting when the card first looked: no connection. The next minute counts."""
        self.ready()
        for lk in A.AG._links.values():
            lk.close()
        A.AG._links.clear()
        A.AG._link_miss[A._adb_serial(IP)] = time.monotonic()
        self.assertIsNone(self.press(40))
        self.assertEqual(self.tv.level, 40)

    def test_the_levels_are_there_though_the_look_missed_the_connection(self):
        """The helper works, only the look at the level found no connection: 1.0.0 took the levels off the card."""
        self.ready()
        self.assertTrue(spin(lambda: not WA._ASKING, 5))
        for lk in A.AG._links.values():
            lk.close()
        A.AG._links.clear()
        A.AG._link_miss[A._adb_serial(IP)] = time.monotonic()
        WA._NEXT.clear()
        self.cards.push()
        self.assertTrue(spin(lambda: WA._NEXT and not WA._ASKING, 5))
        self.assertIsNone(self.told()["dim"])                        # not known, and not said to be 0
        self.assertIsNone(self.press(80))
        self.assertEqual((self.tv.level, self.told()["dim"]), (80, 80))

    def test_an_agent_frozen_by_the_tv_is_reached_anew(self):
        self.ready()
        self.tv.drop()
        self.assertTrue(spin(lambda: not any(lk.alive for lk in A.AG._links.values()), 3))
        A.AG._links.clear()
        self.tv.frozen = 1
        self.assertIsNone(self.press(40))
        self.assertEqual(self.tv.level, 40)

    def test_a_right_taken_back_is_given_again_and_a_refusal_has_its_own_word(self):
        self.ready()
        self.tv.overlay = False
        self.assertIsNone(self.press(40))
        self.assertEqual(self.tv.level, 40)
        self.press(0)
        self.tv.overlay = self.grants = False
        self.assertEqual(self.press(40), "overlay")
        self.assertEqual(self.told()["dim"], 0)

    def test_a_layer_that_fell_after_the_answer_is_not_shown_as_on(self):
        self.ready()
        self.tv.holds = False
        self.assertEqual(self.press(60), "overlay")
        self.assertEqual(self.told()["dim"], 0)


class Dropped(Path):
    """The box or the computer slept: ADB's connection is gone. `box`: port → what the box would answer there."""

    def link(self):
        self.box, self.links, self.ran = {5555: "device"}, {}, []
        self.mdns, self.conf = {}, {"adb_ports": {IP: 5555}, "adb_wifi_checked": [IP]}

        def run(cmd, **kw):
            a, serial = list(cmd[1:]), None
            self.ran.append(a)
            if a[0] == "-s":
                serial, a = a[1], a[2:]
            out, rc = "", 0
            if a[0] == "devices":
                out = "List of devices attached\n" + "".join(f"{s}\t{st}\n" for s, st in self.links.items())
            elif a[0] == "connect":
                st = self.box.get(int(a[1].rpartition(":")[2]))
                out = f"already connected to {a[1]}" if a[1] in self.links else f"connected to {a[1]}" if st else f"failed to connect to {a[1]}"
                if st:
                    self.links.setdefault(a[1], st)
            elif a[0] == "disconnect":
                self.links.pop(a[1], None)
            elif not self.there(serial):
                rc = 1
            else:
                out = self.shell(IP, a).stdout
            text = kw.get("text") or kw.get("encoding")
            return subprocess.CompletedProcess(cmd, rc, out if text else out.encode(), "" if text else b"")
        self.links[f"{IP}:5555"] = "device"
        return (*(mock.patch.dict(getattr(A, n), v, clear=True) for n, v in (("_ADB_HOST", {IP: ("device", 0.0)}), ("_ADB_FAILS", {}),
                                                                            ("_ADB_SAID", {IP: "device"}), ("_ADB_WON", {}), ("_ADB_WHY", {}))),
                mock.patch.object(A, "_ADB_HELD", {IP}), mock.patch.object(A, "_ADB_OFF", set()), mock.patch.object(A, "_ADB_UP", []),
                mock.patch.object(A.P, "run", run), mock.patch.object(A.P, "adb_available", lambda *a: True),
                mock.patch.object(A, "adb_mdns", lambda *a: self.mdns), mock.patch.object(A, "live_conf", lambda: self.conf),
                mock.patch.object(A, "_port_answers", lambda ip, p, tries=1: p in self.box or None), mock.patch.object(A, "save_conf", lambda c: None),
                mock.patch.object(A.SV.NT, "tunnelled", lambda ip: False))

    def there(self, serial):
        return self.links.get(serial) == "device"

    def lose(self):
        self.ready()
        self.assertTrue(spin(lambda: not WA._ASKING, 5))
        self.links.clear()
        self.tv.drop()
        self.assertTrue(spin(lambda: not any(lk.alive for lk in A.AG._links.values()), 3))
        self.ran.clear()

    def connects(self):
        return [a[1] for a in self.ran if a[0] == "connect"]

    def test_the_first_press_connects_again(self):
        self.lose()
        self.assertIsNone(self.press(40))
        self.assertEqual((self.tv.level, self.told()["dim"], self.connects()), (40, 40, [f"{IP}:5555"]))

    def test_the_box_is_back_on_another_port(self):
        self.lose()
        self.box, self.mdns = {41234: "device"}, {IP: {"connect": 41234}}
        self.assertIsNone(self.press(40))
        self.assertEqual((self.tv.level, self.conf["adb_ports"][IP]), (40, 41234))

    def test_long_gone_the_levels_stay_and_a_press_connects(self):
        self.lose()
        A._ADB_HOST[IP], A._ADB_FAILS[IP] = ("offline", time.monotonic() + 120), 9        # checked in vain: "ADB is off"
        self.assertFalse(self.state.adb_ok())
        d = self.told()
        self.assertEqual((d["dims"], d["dim"]), (True, None))
        self.assertIsNone(self.press(60))
        self.assertTrue(self.state.adb_ok())
        self.assertEqual((self.tv.level, self.told()["dim"]), (60, 60))

    def test_the_menu_of_the_panel_connects_again_too(self):
        self.lose()
        rx = A.R.controller(self.state)
        rx.set_dim(40)
        self.assertTrue(spin(lambda: rx.dim_level == 40, 8))
        self.assertEqual(self.tv.level, 40)

    def test_a_tv_that_is_off_is_told_so_and_the_way_to_connect_is_open(self):
        self.lose()
        self.box = {}
        self.assertEqual(self.press(40), "noway")
        self.assertIn("connect", WA.allowed(WA.info(self.state)))
        self.box = {5555: "device"}                                 # switched on: the very next press, no minute of waiting
        self.assertIsNone(self.press(40))
        self.assertEqual(self.tv.level, 40)

    def test_what_the_person_switched_off_stays_off(self):
        self.lose()
        A._ADB_OFF.add(IP)
        A._adb_remember(IP, "offline")
        A._ADB_HELD.discard(IP)
        self.assertFalse(self.told()["dims"])
        self.assertEqual(self.press(40), "unavailable")
        with self.assertRaises(WA.NoWay):                            # switched off while the press was on its way
            WA.put_dim(IP, 40)
        self.assertEqual((self.connects(), A._ADB_OFF, self.tv.level), ([], {IP}, 0))

    def test_the_tv_is_not_asked_for_debugging_again(self):
        self.lose()
        A._ADB_HOST[IP] = ("unauthorized", 0.0)                      # its question was not answered, and the wait is over
        self.assertEqual(self.press(40), "unavailable")
        self.assertFalse(WA.reach(IP))
        A._ADB_HOST[IP] = ("offline", 0.0)
        self.links[f"{IP}:5555"] = "unauthorized"                    # the question stands on the TV right now
        self.assertFalse(WA.reach(IP))
        self.links.clear()
        A._ADB_HELD.discard(IP)
        self.conf["adb_ports"] = {}                                  # a TV that never let this computer in
        A._ADB_HOST[IP] = ("offline", 0.0)
        self.assertFalse(WA.reach(IP))
        self.assertEqual(self.connects(), [])

    def test_another_tv_chosen_while_connecting_nothing_is_sent(self):
        self.lose()
        self.tv.asked.clear()
        with self.assertRaises(A.AG.AgentError):
            WA.put_dim(IP, 40, lambda: False)
        self.assertEqual(self.tv.asked, [])

    def test_a_new_connection_forgets_the_miss_for_everything_the_agent_does(self):
        self.lose()
        serial = f"{IP}:5555"
        self.assertIsNone(A.AG.link_for(A._ADB, serial))             # volume, opening an app, what plays: all ask here
        self.assertIsNone(A.AG.link_for(A._ADB, serial))
        self.assertEqual(A.adb_state(IP), "device")
        self.assertIsNotNone(A.AG.link_for(A._ADB, serial))

    def test_connected_by_another_program_the_miss_is_short(self):
        self.lose()
        serial = f"{IP}:5555"
        self.assertIsNone(A.AG.link_for(A._ADB, serial))
        self.links[serial] = "device"
        A.AG._link_miss[serial] -= 5.1
        self.assertIsNotNone(A.AG.link_for(A._ADB, serial))

    def test_a_look_by_hand_connects_first(self):
        self.lose()
        got = []
        WA.run(self.state, "refresh", None, got.append)
        self.assertTrue(spin(lambda: got, 8))
        self.assertEqual(got, [None])
        self.assertEqual(self.connects(), [f"{IP}:5555"])


if __name__ == "__main__":
    unittest.main()
