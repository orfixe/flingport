# SPDX-License-Identifier: MIT
"""The ADB link of a TV through what really happens to it: the TV or the computer slept, the TV
restarted on another port, a tunnel takes every connection, the person switched ADB off.
No TV, no adb and no network: `Adb` below stands in for the adb program and its server.
Run: python -m unittest discover -s desktop/tests"""
import os
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, Base, TV_A, TV_B  # noqa: E402

import fling_app as A  # noqa: E402
import fling_remote as R  # noqa: E402

IP, B_IP = TV_A["ip"], TV_B["ip"]
CHECK_ONLINE = A.State.check_online
REPORT = "package=org.demo\n active=true\n state=PlaybackState {state=3, position=1000, speed=1.0, updated=0}\n" \
         " metadata: size=1, description=Demo, A, null\n__UP__\n5.0 1.0\n"


class Adb:
    """`tv`: serial → what the TV would do: device | unauthorized | mute (takes TCP, never talks).
    `links`: what the server lists. `dead`: listed links that lead nowhere ("closed" on use);
    `slow`: serials whose shell doesn't answer in time."""
    def __init__(self):
        self.tv, self.links, self.dead, self.slow, self.calls = {}, {}, set(), set(), []
        self.pair = "Successfully paired to 192.0.2.10:41000"

    def run(self, cmd, **kw):
        args = [a for a in cmd[1:]]
        self.calls.append(args)
        serial = None
        if args[0] == "-s":
            serial, args = args[1], args[2:]
        out, rc = "", 0
        if args[0] == "devices":
            out = "List of devices attached\n" + "".join(f"{s}\t{st}\n" for s, st in self.links.items())
        elif args[0] == "connect":
            s = args[1]
            if s not in self.links:                         # a listed one: "already connected", as adb says
                if self.tv.get(s) == "mute":
                    raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
                if s in self.tv:
                    self.links[s] = self.tv[s]
        elif args[0] == "disconnect":
            self.links.pop(args[1], None)
            self.dead.discard(args[1])
        elif args[0] == "pair":
            out = self.pair
        else:                                               # shell, exec-out, reboot …
            if serial in self.slow:
                raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
            if self.links.get(serial) != "device" or serial in self.dead:
                rc, out = 1, ""
            elif "media_session" in " ".join(args):
                out = REPORT
        text = kw.get("text") or kw.get("encoding")
        return subprocess.CompletedProcess(cmd, rc, out if text else out.encode(), "" if text else b"")

    def did(self, what):
        return [a for a in self.calls if a[0] == what]


class WithAdb(Base):
    def setUp(self):
        super().setUp()
        self.adb = Adb()
        self.open, self.mdns = {5555}, {}
        for d in (A._ADB_HOST, A._ADB_FAILS, A._ADB_SAID, A._ADB_WON, A._ADB_WHY):
            p = mock.patch.dict(d, clear=True)
            p.start()
            self.addCleanup(p.stop)
        self.conf = {"adb_ports": {IP: 5555}, "adb_wifi_checked": [IP]}
        for target, name, value in (
                (A, "_ADB_HELD", set()), (A, "_ADB_OFF", set()), (A, "_ADB_UP", []), (A.P, "run", self.adb.run),
                (A.P, "adb_available", lambda *a: True), (A, "adb_mdns", lambda *a: self.mdns),
                (A, "_port_answers", lambda ip, p, tries=1: self.port(p)),
                (A, "live_conf", lambda: self.conf),
                (A.AG, "link_for", lambda *a, **k: None), (A.SV.NT, "tunnelled", lambda ip: False),
                (A.SV.NT, "arp_nudge", lambda ip: False), (A.SV.NT, "kept_away", lambda ip, ports: False)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def state(self, *a, **k):
        s = super().state(*a, **k)
        A._ADB_UP.clear()                                   # what it sets up on the TV is not tested here
        return s

    def port(self, p):
        return True if p in self.open else self.closed

    closed = False                                          # refused; None: silence

    def up(self, port=5555):
        s = f"{IP}:{port}"
        self.adb.tv[s] = self.adb.links[s] = "device"
        A._adb_good(IP)
        return s


class Link(WithAdb):
    # ---- asked for by the person

    def test_a_link_that_died_in_its_sleep_is_made_again(self):
        s = self.up()
        self.adb.dead.add(s)                                # the server still says "device"
        self.assertFalse(A._adb_quick(IP))
        self.assertEqual(A.adb_state(IP, force=True), "device")
        self.assertEqual((self.adb.did("disconnect"), A._adb_quick(IP)), ([["disconnect", s]], True))

    def test_a_link_listed_offline_is_made_again(self):
        s = self.up()
        self.adb.links[s] = "offline"
        self.assertEqual(A.adb_state(IP, force=True), "device")

    def test_wireless_debugging_is_not_switched_on_silently(self):
        for was, code, notices in (("0", 0, 1), ("1", 0, 0), ("0", 1, 0)):      # off; already on; the TV refused
            conf, said = {}, []

            def run(cmd, **kw):
                put = "settings put" in cmd[-1]
                return subprocess.CompletedProcess(cmd, code if put else 0, "" if put else f"34\n{was}\n", "")
            with mock.patch.object(A.P, "run", run), mock.patch.object(A.P, "notify", said.append), \
                    mock.patch.object(A, "save_conf", lambda c: None), mock.patch.object(A, "LANG", "en"):
                A._adb_wifi_once(IP, f"{IP}:5555", conf)
            self.assertEqual(len(said), notices)
            self.assertEqual(conf.get("adb_wifi_checked"), None if code else [IP])
            for text in said:
                self.assertNotRegex(text, "[а-яё]")

    def test_a_busy_tv_keeps_its_link(self):
        s = self.up()
        self.adb.slow.add(s)                                # LIVE may be running over it
        self.assertEqual(A.adb_state(IP, force=True), "device")
        self.assertEqual(self.adb.did("disconnect"), [])

    def test_a_refused_tv_is_asked_once(self):
        self.adb.tv[f"{IP}:5555"] = "unauthorized"
        self.assertEqual(A.adb_state(IP, force=True), "unauthorized")
        self.assertEqual((len(self.adb.did("connect")), self.adb.did("disconnect")), (1, []))

    def test_another_port_that_begins_the_same_is_not_this_link(self):
        self.adb.links[f"{IP}:55551"] = "device"
        self.assertEqual(A.adb_state(IP, force=True), "offline")

    def test_adb_that_hangs_is_said_in_words(self):
        self.adb.tv[f"{IP}:5555"] = "mute"
        err = A._adb_ready_error(IP, "Экран")
        self.assertEqual(err, "Экран: ADB не подключён. «Подключение…» → шаг 3.")
        self.assertEqual(len(self.adb.did("connect")), 1)
        self.up()
        self.adb.slow.add(f"{IP}:5555")
        with self.assertRaises(subprocess.TimeoutExpired) as e:
            A.adb_cmd(IP, ["shell", "input", "text", "secret"])
        self.assertEqual(str(e.exception), "ТВ не ответил")

    def test_a_tunnel_is_named(self):
        self.adb.tv[f"{IP}:5555"] = "mute"
        for says, want in ((False, True), (True, False)):
            with mock.patch.object(A.SV.NT, "tunnelled", lambda ip: True), \
                    mock.patch.object(A.SV.NT, "talks_back", lambda ip, ports: says):
                self.assertIs("VPN" in A._adb_ready_error(IP, "Экран"), want)

    def test_adbd_that_answers_by_the_card_but_not_to_adb_is_the_vpn(self):
        """adb can't be sent by the home card: the TV talks there, adb got nothing through the tunnel."""
        self.adb.tv[f"{IP}:5555"] = "mute"
        for by_card, want in ((True, True), (False, False)):
            asked = []
            with mock.patch.object(A.SV.NT, "tunnelled", lambda ip: True), \
                    mock.patch.object(A.SV.NT, "talks_back", lambda ip, ports: True), \
                    mock.patch.object(A.SV.NT, "kept_away", lambda ip, ports: asked.append((ip, list(ports))) or by_card):
                self.assertIs("VPN" in A._adb_ready_error(IP, "Экран"), want)
            self.assertEqual(asked, [(IP, [5555])])
        with mock.patch.object(A.SV.NT, "kept_away", side_effect=AssertionError("asked without a VPN")):
            self.assertNotIn("VPN", A._adb_ready_error(IP, "Экран"))

    def test_a_silent_tv_that_had_adb_is_off_not_locked(self):
        self.open, self.closed = set(), None
        self.assertEqual(A._adb_ready_error(IP, "Экран"), "Экран: ТВ не отвечает — он выключен или в другой сети.")
        self.conf["adb_ports"] = {}                         # never had it: how to switch it on
        self.assertIn("работает через ADB", A._adb_ready_error(IP, "Экран"))

    def test_the_reasons_in_english(self):
        self.open, self.closed = set(), None
        for tun in (False, True):
            with mock.patch.object(A.SV.NT, "tunnelled", lambda ip: tun), mock.patch.object(A, "LANG", "en"), \
                    mock.patch.object(A.SV.NT, "talks_back", lambda ip, ports: False):
                for what in ("Экран", "Снимок экрана", "Установка APK", "Отправка файла", "ADB"):
                    said = A.tr(A._adb_ready_error(IP, what))
                    self.assertNotRegex(said, "[а-яё]")

    def test_the_tailnet_check_believes_the_tv_not_the_server(self):
        serial = self.up()
        self.adb.dead.add(serial)
        self.assertEqual(A.TS.KeepAlive._keep_adb(IP), "device")
        self.assertEqual(self.adb.did("disconnect"), [["disconnect", serial]])

    # ---- the background read

    def test_a_tv_that_went_silent_does_not_stay_connected(self):
        s = self.state()
        serial = self.up()
        self.adb.slow.add(serial)
        self.open, self.closed = set(), None
        seen = []
        for _ in range(3):
            self.assertIsNone(A.adb_now_playing(IP))
            seen.append(s.adb_ok())
            A._ADB_HOST[IP] = (A._ADB_HOST[IP][0], 0.0)     # the wait is over
        self.assertEqual(seen, [True, True, False])
        self.assertNotIn(serial, self.adb.links)

    def test_one_slow_answer_keeps_the_link(self):
        serial = self.up()
        self.adb.slow.add(serial)
        self.assertIsNone(A.adb_now_playing(IP))
        self.assertEqual(self.adb.did("disconnect"), [])

    def test_a_dead_link_is_mended(self):
        self.adb.dead.add(self.up())
        self.assertEqual(A.adb_now_playing(IP)["title"], "Demo")

    def test_after_a_restart_the_new_port_is_found(self):
        self.conf["adb_ports"][IP] = 37001
        self.adb.dead.add(self.up(37001))
        self.open, self.mdns = {42002}, {IP: {"connect": 42002}}
        self.adb.tv = {f"{IP}:42002": "device"}
        self.assertEqual(A.adb_now_playing(IP)["title"], "Demo")
        self.assertEqual(self.conf["adb_ports"][IP], 42002)

    def test_a_refusal_is_not_asked_again(self):
        self.adb.links[f"{IP}:5555"] = "unauthorized"
        self.assertIsNone(A.adb_now_playing(IP))
        self.assertEqual((self.adb.did("connect"), self.adb.did("disconnect")), ([], []))
        self.assertEqual(A._adb_cached(IP), "unauthorized")

    def test_a_frozen_agent_is_let_go(self):
        self.up()
        lk = mock.Mock()
        lk.now.side_effect = A.AG.AgentError("timeout")
        asked = []
        with mock.patch.object(A.AG, "link_for", lambda *a: lk), \
                mock.patch.object(A.AG, "answering", lambda s, l: asked.append(s)):
            self.assertEqual(A.adb_now_playing(IP)["title"], "Demo")
        self.assertEqual(asked, [f"{IP}:5555"])

    # ---- switched off by hand

    def test_disconnected_stays_disconnected(self):
        s = self.state(adb_ports={IP: 5555})
        serial = self.up()
        s.bg = lambda fn, done=None: done(fn(), None)
        s.adb_action("disconnect")
        A._ADB_HOST[IP] = ("offline", 0.0)                  # its wait is over
        s.poll_tvm()
        self.assertEqual((s.adb_ok(), self.adb.links, self.adb.did("connect")), (False, {}, []))
        A._adb_good(IP)                                     # a read that was still under way
        self.assertFalse(s.adb_ok())
        self.assertEqual(A.adb_state(IP, force=True), "device")     # asked for again
        self.assertTrue(s.adb_ok())
        self.assertIn(serial, self.adb.links)

    def test_a_command_mends_the_link_first(self):
        s = self.state()
        self.adb.dead.add(self.up())
        s.bg = lambda fn, done=None: done(fn(), None)
        s.adb_action("home")
        self.assertIsNone(s.last_error)
        self.open, self.closed = set(), None
        self.adb.dead.add(f"{IP}:5555")
        s.adb_action("home")
        self.assertEqual(s.last_error, "ADB: ТВ не отвечает — он выключен или в другой сети.")

    # ---- ports and addresses

    def test_a_tv_does_not_inherit_the_last_ones_port(self):
        self.assertEqual(A.adb_port_for(B_IP, {"adb_port": 37001, "adb_ports": {IP: 37001}}), 5555)
        self.assertEqual(A.adb_port_for(IP, {"adb_port": 5555, "adb_ports": {IP: 37001}}), 37001)
        self.assertEqual(A.adb_port_for(IP, {"adb_port": 37001}), 37001)            # settings of old

    def test_the_port_follows_the_tv_to_its_new_address(self):
        new = "192.0.2.33"
        for old_id, new_id, want in (("u1", "u1", {new: 37001}), (None, None, {IP: 37001})):
            s = self.state(adb_ports={IP: 37001})
            s.device["uuid"] = old_id
            s._moved_to({**TV_A, "ip": new, "uuid": new_id})
            self.assertEqual(s.conf["adb_ports"], want)

    def test_back_on_the_network_its_adb_is_looked_at_at_once(self):
        s = self.state()
        s.atv.connect = lambda ip: None
        for st in ("offline", "closed", "unauthorized"):
            A._ADB_HOST[IP] = (st, time.monotonic() + 100)
            s._link_up(s.device)
            self.assertEqual(A._adb_cached(IP), "unauthorized" if st == "unauthorized" else None)

    def test_wake_finds_a_box_on_its_new_port(self):
        self.open, self.mdns = {42002}, {IP: {"connect": 42002}}
        self.adb.tv = {f"{IP}:42002": "device"}
        self.assertTrue(A.adb_wake_probe(IP))
        self.open = set()
        self.assertFalse(A.adb_wake_probe(IP))

    def test_wake_of_a_box_without_adb(self):
        self.pair(IP)
        self.open = set()
        s = self.state()
        s.online[IP] = False
        s.bg = lambda fn, done=None: done(fn(), None)
        s.atv.set_power = lambda ip, on: power.append((ip, on))
        power = []

        def wait_for(probe, *a, **k):
            before = probe()
            s.online[IP] = True                             # check_online saw its remote answer
            return not before and probe()
        import fling_keepawake as KA
        with mock.patch.object(KA, "wake", lambda *a: ["box"]), mock.patch.object(KA, "wait_for", wait_for):
            self.assertTrue(R.controller(s).wake_box())
        self.assertEqual((power, s.last_error), ([(IP, True)], None))


class Window(WithAdb):
    """The "Connect TV" window's ADB step."""
    def setUp(self):
        super().setUp()
        self.s = self.state()
        self.s.bg = lambda fn, done=None: done(fn(), None)
        self.s.poll_tvm = lambda: None
        self.w = w = types.SimpleNamespace(
            state=self.s, _adb_ip=IP, _adb_mode=None, _adb_until=time.monotonic() + 60, _adb_busy=False,
            _adb_seen=set(), phase=[], isVisible=lambda: True, _adb_target=lambda: (IP, None),
            _fetch_info=lambda ip: None, sync=lambda: None, adb_manual=types.SimpleNamespace(isVisible=lambda: False),
            wcode=types.SimpleNamespace(text=lambda: "123456"))
        w._adb_go = lambda ph, msg="": w.phase.append((ph, msg) if msg else ph)
        w._adb_ask_code = lambda: w.phase.append("code")
        w._adb_start_watch = lambda mode, sec: setattr(w, "_adb_mode", mode)
        w._adb_stop_watch = lambda: setattr(w, "_adb_mode", None)
        for name in ("adb_connect", "_adb_after", "_adb_tick", "adb_pair", "_adb_ask_again"):
            setattr(w, name, types.MethodType(getattr(A.SetupWindow, name), w))

    def test_an_unpaired_port_is_tried_once(self):
        self.open, self.mdns = {42002}, {IP: {"connect": 42002}}     # wireless debugging on, no code yet
        self.w.adb_connect()
        self.assertEqual(self.w.phase, ["run", "enable"])
        self.w._adb_tick()
        self.w._adb_tick()
        self.assertEqual(self.w.phase, ["run", "enable"])            # the help stays to be read
        self.mdns = {IP: {"connect": 42002, "pairing": 41000}}
        self.w._adb_tick()
        self.assertEqual(self.w.phase[-1], "code")

    def test_debugging_switched_on_is_noticed(self):
        self.open = set()
        self.w.adb_connect()
        self.open, self.mdns = {5555}, {IP: {"adb": 5555}}
        self.adb.tv[f"{IP}:5555"] = "device"
        self.w._adb_tick()
        self.assertEqual(self.w.phase, ["run", "enable", "run", "ok"])

    def test_a_tv_that_is_off_gets_its_reason(self):
        self.open, self.closed = set(), None
        self.w.adb_connect()
        self.assertEqual(self.w.phase[-1], ("fail", "ТВ не отвечает — он выключен или в другой сети."))

    def test_an_old_dead_link_does_not_hide_the_new_one(self):
        self.adb.links = {f"{IP}:37001": "offline", f"{IP}:5555": "device"}
        self.w._adb_mode = "allow"
        self.w._adb_tick()
        self.assertEqual(self.w.phase, ["ok"])

    def test_check_again_lets_the_tv_ask_again(self):
        self.adb.links[f"{IP}:5555"] = self.adb.tv[f"{IP}:5555"] = "unauthorized"
        self.w._adb_ask_again()
        self.assertEqual(len(self.adb.did("disconnect")), 1)
        self.assertEqual(self.w.phase, ["run", "allow"])

    def test_a_wrong_code(self):
        self.mdns = {IP: {"pairing": 41000}}
        self.adb.pair = "Failed: Wrong password or connection was dropped."
        self.w.adb_pair()
        self.assertTrue(self.w.phase[-1][1].startswith("Код не подошёл."))
        with mock.patch.object(A, "LANG", "en"):
            self.assertFalse(any("а" <= c.lower() <= "я" for c in A.tr(self.w.phase[-1][1])))

    def test_no_code_in_a_message_when_adb_hangs(self):
        self.mdns = {IP: {"pairing": 41000}}

        def hang(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 20)
        with mock.patch.object(A.P, "run", hang):
            self.w.adb_pair()
        self.assertEqual(self.w.phase[-1], ("fail", "Не вышло: ТВ не ответил"))


class Slept(Base):
    def test_linux_clock_stopped_during_sleep(self):
        s = self.state()
        s._wall, s._online_at = 1000, 1000
        s.bg = mock.Mock()
        clock = types.SimpleNamespace(monotonic=lambda: 1001, time=lambda: 4600)
        with mock.patch.object(A, "time", clock):
            CHECK_ONLINE(s)
        s.bg.assert_called_once()

    def test_old_probe_cannot_restore_a_session_after_sleep(self):
        for timer_first in (True, False):
            with self.subTest(timer_first=timer_first):
                s = self.state()
                pending = []
                s.bg = lambda work, done: pending.append(done)
                s.check_online = lambda force=False: CHECK_ONLINE(s, force)
                wall = [1000]
                clock = types.SimpleNamespace(monotonic=lambda: 1000, time=lambda: wall[0])
                with mock.patch.object(A, "time", clock):
                    CHECK_ONLINE(s, force=True)
                    wall[0] += 3600
                    if timer_first:
                        CHECK_ONLINE(s)
                    pending.pop()({IP: (True, (6466,))}, None)
                    self.assertNotIn(IP, s.caps)
                    self.assertEqual(len(pending), 1)
                    self.assertTrue(s._online_busy)
                    pending.pop()({}, None)
                    self.assertFalse(s._online_busy)

    def test_a_computer_that_slept_does_not_blame_the_tv(self):
        s = self.state()
        s.bg = lambda fn, done=None: done(fn(), None)
        mono, wall, ans = [1000.0], [5000.0], [True]
        clock = types.SimpleNamespace(monotonic=lambda: mono[0], time=lambda: wall[0])

        def check(dt, answers):
            mono[0] += dt
            wall[0] += dt
            ans[0] = answers
            CHECK_ONLINE(s, force=True)
            return s.online.get(IP)
        with mock.patch.object(A, "time", clock), mock.patch.object(A.QTimer, "singleShot", lambda *a: None), \
                mock.patch.object(A.State, "_probe_once", staticmethod(lambda d, seen: (ans[0], ()))):
            check(0, True)
            self.assertEqual([check(3600, False), check(6, False), check(6, False), check(6, True)], [True] * 4)
            self.assertEqual(self.told, [])
            check(3600, False)
            check(A.WAKE_GRACE_S + 1, False)                 # still nothing once the network is up
            self.assertIs(check(6, False), False)
            self.assertEqual(len(self.told), 1)


class CursorFeedThread(Base):
    def test_live_opens_the_cursor_feed_off_the_ui_thread(self):
        s = self.state()
        sc = A.TvScreen(s)
        where, given, jobs = [], [], []

        class Feed:
            def __init__(self, *a):
                pass

            def open(self):
                where.append(threading.current_thread())
                return True
        s.bg = lambda fn, done=None, own=False: jobs.append((fn, done))
        s.conf["live_enc"] = {IP: {}}
        sc.on_feed = lambda feed, wanted: given.append(wanted)
        sc._start = lambda *a, **k: given.append("start")
        with mock.patch.object(A.AG, "CursorFeed", Feed), mock.patch.object(A, "_adb_quick", lambda ip: True), \
                mock.patch.object(A.P, "find_scrcpy", lambda: "scrcpy"):
            sc.open("live")
            self.assertEqual(where, [])
            got = []
            t = threading.Thread(target=lambda: got.append(jobs[0][0]()))
            t.start()
            t.join()
            jobs[0][1](got[0], None)
        self.assertEqual((where, given), ([t], [True, "start"]))


if __name__ == "__main__":
    unittest.main()
