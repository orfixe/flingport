# SPDX-License-Identifier: MIT
"""The search for TVs: who is on the list, in what order, when it is over, what a VPN does to it.
No TV and no network: the sources, SSDP answers and connections are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import errno
import ipaddress
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import A, APP, SV, Base, TV_A, TV_B, spin  # noqa: E402

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import fling_finder as FF  # noqa: E402

NT, GW = SV.NT, SV.NT.GW
WEBOS = "HTTP/1.1 200 OK\r\nSERVER: WebOS/4.1 UPnP/1.0\r\nST: urn:lge-com:service:webos-second-screen:1\r\n\r\n"
RENDERER = "HTTP/1.1 200 OK\r\nLOCATION: http://{ip}:9/d.xml\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n"
CARD = {"name": "Ethernet", "ip": "192.0.2.5", "net": ipaddress.ip_network("192.0.2.0/24"), "vpn": False,
        "index": 7, "dev": "eth0"}
TUN = {"name": "Meta", "ip": "198.18.0.1", "net": ipaddress.ip_network("198.18.0.0/30"), "vpn": False,
       "index": 9, "dev": "tun0"}


def tv(n, kind=None, **more):
    return {"ip": f"192.0.2.{n}", "name": f"TV {n}", **({"kind": kind} if kind else {}), **more}


class Merge(unittest.TestCase):
    own = staticmethod(lambda d: bool(d.get("kind")))

    def test_order_and_no_duplicates(self):
        got = FF.merge([tv(1), tv(2)], [tv(3), tv(2, model="B"), tv(3)], self.own)
        self.assertEqual([d["ip"][-1] for d in got], ["1", "2", "3"])
        self.assertEqual(got[1]["model"], "B")

    def test_an_lg_with_cast_is_one_line(self):
        lg = tv(4, "webos")
        self.assertEqual(FF.merge([lg], [tv(4)], self.own), [lg])
        self.assertEqual(FF.merge([tv(4)], [lg], self.own), [lg])

    def test_what_was_learnt_stays(self):
        self.assertEqual(FF.merge([tv(4, "webos", mac="m")], [tv(4, "webos", name="Hall")], self.own),
                         [tv(4, "webos", mac="m", name="Hall")])


class Sources(unittest.TestCase):
    def setUp(self):
        self.posts, self.log = [], []
        self.f = FF.Finder(self.posts.append, lambda n, tvs: self.log.append((n, [t["ip"] for t in tvs])),
                           lambda n, got, err: self.log.append((n, got, err)))

    def ui(self, until, sec=3.0):
        """The UI thread: runs what was posted until `until()`."""
        end = time.monotonic() + sec
        while time.monotonic() < end:
            while self.posts:
                self.posts.pop(0)()
            if until():
                return True
            time.sleep(0.005)
        return False

    def test_a_slow_source_holds_up_nobody(self):
        slow = threading.Event()
        self.assertTrue(self.f.start({"net": lambda emit, stop: emit([tv(1)]) or "done",
                                      "miracast": lambda emit, stop: slow.wait(5)}))
        self.assertTrue(self.ui(lambda: ("net", "done", None) in self.log))
        self.assertEqual(self.log[0], ("net", ["192.0.2.1"]))
        self.assertTrue(self.f.running)                       # Miracast still looks
        self.assertFalse(self.f.busy("net", "cast"))
        self.assertFalse(self.f.start({"net": lambda emit, stop: None}))     # no second one on top
        slow.set()
        self.assertTrue(self.ui(lambda: not self.f.running))

    def test_an_error_is_told_and_ends_the_source(self):
        self.f.start({"cast": lambda emit, stop: 1 / 0})
        self.assertTrue(self.ui(lambda: not self.f.running))
        self.assertIsInstance(self.log[0][2], ZeroDivisionError)

    def test_a_late_answer_after_cancel_is_not_heard(self):
        go, ended = threading.Event(), threading.Event()

        def late(emit, stop):
            go.wait(5)
            emit([tv(1)])
            ended.set()
        self.f.start({"net": late})
        self.assertTrue(self.f.cancel())
        self.assertFalse(self.f.running)
        go.set()
        self.assertTrue(ended.wait(3))
        self.ui(lambda: False, 0.1)
        self.assertEqual(self.log, [])

    def test_the_same_source_never_runs_twice_at_once(self):
        now, most, begun = [0], [0], threading.Event()

        def ps(emit, stop):
            now[0] += 1
            most[0] = max(most[0], now[0])
            begun.set()
            time.sleep(0.1)
            now[0] -= 1
        self.f.start({"miracast": ps})
        self.assertTrue(begun.wait(3))
        self.f.cancel()
        self.assertTrue(self.f.start({"miracast": ps}))
        self.assertTrue(self.ui(lambda: not self.f.running))
        self.assertEqual(most[0], 1)


class NetSearch(unittest.TestCase):
    def run_it(self, answers, look, fakes=lambda ip: False, stop=None):
        out = []
        got = FF.net_search(out.extend, stop or threading.Event(), answers, look, fakes, NT.says_webos, settle=0.02)
        return got, out

    def test_each_tv_comes_as_soon_as_it_is_known(self):
        first = threading.Event()

        def answers():
            yield RENDERER.format(ip="192.0.2.1"), "192.0.2.1"
            yield RENDERER.format(ip="192.0.2.2"), "192.0.2.2"
            self.assertTrue(first.wait(3))                    # handed over while the search still listens
        (ips, _got), out = self.run_it(answers(), lambda ip, *a: first.set() or tv(int(ip[-1]), "roku"))
        self.assertEqual(sorted(d["ip"] for d in out), ips)
        self.assertEqual(len(out), 2)

    def test_connections_are_judged_once(self):
        asked = []
        self.run_it([(WEBOS, f"192.0.2.{n}") for n in range(1, 6)], lambda ip, said, loc, faked: faked() and None,
                    lambda ip: asked.append(ip) or True)
        self.assertEqual(len(asked), 1)

    def test_a_later_answer_gets_a_second_look(self):
        def answers():
            yield RENDERER.format(ip="192.0.2.1"), "192.0.2.1"
            time.sleep(0.2)
            yield WEBOS, "192.0.2.1"
        (_ips, got), out = self.run_it(answers(), lambda ip, said, *a: tv(1, "webos" if "webos" in said else "dlna"))
        self.assertEqual([d["kind"] for d in out], ["dlna", "webos"])
        self.assertEqual(got, [tv(1, "webos")])

    def test_cancel(self):
        stop = threading.Event()

        def look(ip, *a):
            stop.set()
            return tv(1, "roku")
        (_ips, got), out = self.run_it([(WEBOS, "192.0.2.1")], look, stop=stop)
        self.assertEqual((got, out), ([], []))


class BehindATun(unittest.TestCase):
    """A TUN takes every connection; an LG answers the search but only its own ports talk."""

    def look(self, hints, talks=(), hello=False):
        with mock.patch.object(NT, "_open", lambda ip, port, timeout=0.6: True), \
                mock.patch.object(NT, "talks_back", lambda ip, ports, **k: bool(set(ports) & set(talks))), \
                mock.patch.object(NT, "http", side_effect=OSError("closed by the tunnel")), \
                mock.patch.object(NT, "_ws_hello", lambda ip, timeout=2.5: hello), \
                mock.patch.object(NT, "dlna_identify", lambda *a: None), \
                mock.patch.object(NT, "lan_open", side_effect=OSError("closed by the tunnel")):
            return NT.identify("192.0.2.9", hints.lower())

    def test_an_lg_is_found(self):
        self.assertEqual(self.look(WEBOS)["kind"], "webos")
        self.assertEqual(self.look("", hello=True)["kind"], "webos")

    def test_a_real_android_tv_is_not_an_lg(self):
        self.assertIsNone(self.look(WEBOS, talks=(6466,)))

    def test_nothing_is_nothing(self):
        self.assertIsNone(self.look(""))


class Route(unittest.TestCase):
    def cards(self, *cs, route="198.18.0.1"):
        for p in (mock.patch.object(NT, "cards", lambda max_age=5.0: list(cs)),
                  mock.patch.object(NT, "route_source", lambda ip: route)):
            p.start()
            self.addCleanup(p.stop)

    def test_the_card_is_used_only_past_a_vpn(self):
        self.cards(CARD, TUN)
        self.assertEqual(NT.detour("192.0.2.9"), CARD)
        self.assertIsNone(NT.detour("198.51.100.9"))          # not this home network
        self.assertIsNone(NT.detour("100.64.0.9"))            # Tailscale keeps its route
        self.assertIsNone(NT.detour("tv.example"))
        with mock.patch.object(NT, "route_source", lambda ip: CARD["ip"]):
            self.assertIsNone(NT.detour("192.0.2.9"))

    def test_a_refused_card_falls_back_to_the_route(self):
        """No right to choose the card (EPERM on Linux): the ordinary connection, as before."""
        self.cards(CARD, TUN)
        with mock.patch.object(NT, "bind_card", side_effect=PermissionError(errno.EPERM, "no")), \
                mock.patch.object(socket, "create_connection", return_value=mock.Mock()) as plain:
            self.assertIs(NT.connect(("192.0.2.9", 8009), 1.0), plain.return_value)

    def test_the_index_goes_in_network_order(self):
        s = mock.Mock()
        with mock.patch.object(NT.sys, "platform", "win32"):
            NT.bind_card(s, CARD)
        self.assertEqual(s.setsockopt.call_args[0][1:], (31, b"\0\0\0\x07"))

    def test_no_addresses_at_all(self):
        """Linux: the host name is 127.0.1.1 and no interface is up."""
        self.cards()
        with mock.patch.object(socket, "gethostbyname_ex", lambda n: (n, [], ["127.0.1.1"])):
            self.assertEqual(NT.local_ipv4(), [])
            with mock.patch.object(NT, "ssdp_search", lambda *a, **k: iter(())):
                self.assertEqual(SV.search(None, threading.Event(), {}), ([], "offline"))

    def test_real_interfaces_come_before_the_host_name(self):
        self.cards(CARD)
        with mock.patch.object(socket, "gethostbyname_ex", side_effect=AssertionError):
            self.assertEqual(NT.local_ipv4(), ["192.0.2.5"])

    def test_virtual_adapters_are_no_home(self):
        self.cards({**CARD, "name": "vEthernet (Default Switch)"}, {**CARD, "name": "docker0"}, TUN)
        self.assertEqual(NT.home_cards(), [])
        self.cards({**CARD, "name": "vEthernet (LAN)"})
        self.assertEqual(len(NT.home_cards()), 1)

    def test_blocked_only_on_a_sign(self):
        self.cards(CARD, TUN)
        with mock.patch.object(NT, "_reached", lambda ip, wait: False):
            self.assertTrue(NT.shut_out(["192.0.2.9"]))                       # it is there, the VPN isn't passing
            self.assertTrue(NT.shut_out([], there=lambda ip: True))
            self.assertFalse(NT.shut_out([], there=lambda ip: False))         # nobody there to ask
        with mock.patch.object(NT, "_reached", lambda ip, wait: True):
            self.assertFalse(NT.shut_out(["192.0.2.9"]))                      # a VPN, but the TVs are reachable
        with mock.patch.object(NT, "route_source", lambda ip: CARD["ip"]):
            self.assertFalse(NT.shut_out([], there=lambda ip: True))          # no VPN on the way

    def test_the_system_proxy_is_not_asked(self):
        with mock.patch.dict(os.environ, {"http_proxy": "http://192.0.2.250:1"}), \
                mock.patch.object(NT, "connect", side_effect=OSError) as c:
            self.assertRaises(OSError, NT.http, "GET", "http://192.0.2.9:8001/api/v2/")
        self.assertEqual(c.call_args[0][0], ("192.0.2.9", 8001))


class StateSearch(Base):
    def scan(self, s, cast=(), net=(), why="", mira=None):
        """s.scan() with what each source finds; `mira`: an Event the Miracast list waits for."""
        def search(emit, stop, dlna):
            for d in net:
                emit([d])
            return list(net), why
        for p in (mock.patch.object(A.CAST, "available", True), mock.patch.object(A.P, "IS_WIN", True),
                  mock.patch.object(A, "cast_scan", lambda known, **k: [dict(d) for d in cast]),
                  mock.patch.object(A, "catt_scan", mock.Mock(side_effect=A.CattError("no catt"))),
                  mock.patch.object(SV, "miracast_sinks", lambda stop=None: (mira.wait(5) if mira else 0) and [] or []),
                  mock.patch.object(SV, "search", search)):
            p.start()
            self.addCleanup(p.stop)
        s.scan()

    def ips(self, s):
        return [d["ip"] for d in s.devices]

    def test_known_ones_keep_their_place(self):
        s = self.state()
        self.scan(s, cast=[tv(90), TV_B, TV_A], net=[tv(91, "roku")])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(self.ips(s)[:2], [TV_A["ip"], TV_B["ip"]])
        self.assertEqual(sorted(self.ips(s)[2:]), ["192.0.2.90", "192.0.2.91"])

    def test_the_network_is_done_before_miracast(self):
        s, mira = self.state(), threading.Event()
        self.scan(s, cast=[TV_A], mira=mira)
        self.assertTrue(spin(lambda: not s.net_scanning))
        self.assertTrue(s.scanning)
        self.assertEqual(s.search_note, "")                   # not "none found" while someone still looks
        mira.set()
        self.assertTrue(spin(lambda: not s.scanning))

    def test_nothing_found_says_why(self):
        for why, note in (("", "none"), ("vpn", "vpn"), ("offline", "offline")):
            s = self.state()
            s.devices += [tv(80, "roku"), tv(81, "dlna")]
            self.scan(s, why=why)
            self.assertTrue(spin(lambda: not s.scanning))
            self.assertEqual(s.search_note, note)
            self.assertIn("192.0.2.80", self.ips(s))                      # off, not gone
            self.assertEqual("192.0.2.81" in self.ips(s), bool(why))      # a player that was closed

    def test_a_tv_that_is_off_stays_and_one_that_moved_is_listed_once(self):
        s = self.state()
        attic, porch = {"name": "Attic", "uuid": "a"}, {"name": "Porch", "mac": "02:00:00:00:00:01"}
        s.devices += [tv(80, **attic), tv(81, "roku", name="Hall"), tv(82, "roku", **porch)]
        self.scan(s, cast=[TV_A, tv(90, **attic)], net=[tv(91, "roku", **porch)])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(sorted(self.ips(s)), sorted([TV_A["ip"], TV_B["ip"], "192.0.2.81", "192.0.2.90", "192.0.2.91"]))

    def test_the_same_name_alone_is_not_the_same_tv(self):
        s = self.state(device=tv(82, "roku", name="Porch"))
        s.devices = [tv(82, "roku", name="Porch")]
        self.scan(s, net=[tv(91, "roku", name="Porch")])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual((s.ip, self.ips(s)), ("192.0.2.82", ["192.0.2.82", "192.0.2.91"]))

    def test_a_tv_that_tells_no_id_is_known_by_name_and_card(self):
        old = tv(82, "viera", name="Den", hw="02:00:00:00:00:07")
        for hw, ip in (("02-00-00-00-00-07", "192.0.2.91"), ("02:00:00:00:00:08", "192.0.2.82")):
            s = self.state(device=dict(old))
            s.devices = [dict(old)]
            self.scan(s, net=[tv(91, "viera", name="Den", hw=hw)])
            self.assertTrue(spin(lambda: not s.scanning))
            self.assertEqual(s.ip, ip)

    def test_a_tv_on_the_cable_and_on_wifi_is_one_line(self):
        s = self.state(device=tv(82, name="Den", uuid="d"))
        s.devices = [tv(82, name="Den", uuid="d")]
        self.scan(s, cast=[tv(60, name="Den", uuid="d"), tv(82, name="Den", uuid="d"), tv(83, name="Den", uuid="e")])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual((s.ip, sorted(self.ips(s))), ("192.0.2.82", ["192.0.2.82", "192.0.2.83"]))

    def test_another_tv_at_an_address_takes_nothing_over(self):
        old = tv(82, "roku", name="Den", mac="02:00:00:00:00:01", limited=True)
        got = A.FF.merge([old], [tv(82, "roku", name="Kid", mac="02:00:00:00:00:02")], SV.is_sv, A.same_device)
        self.assertEqual(got, [tv(82, "roku", name="Kid", mac="02:00:00:00:00:02")])

    def test_the_chosen_tv_learns_its_id(self):
        s = self.state()
        s.device = tv(82, name="Den")
        s.devices = [tv(82, name="Den", uuid="d")]
        s._learn_ids()
        self.assertEqual(s.device["uuid"], "d")
        s.device = tv(82, name="Another")
        s._learn_ids()
        self.assertNotIn("uuid", s.device)

    def test_ids(self):
        same = A.same_device
        a, b = "02:00:00:00:00:01", "02:00:00:00:00:02"
        self.assertTrue(same({"mac": a, "udn": "x"}, {"mac": b, "udn": "x"}))      # cable and Wi-Fi
        self.assertIs(same({"mac": a}, {"mac": b}), False)
        self.assertIsNone(same({"udn": "x"}, {"udn": "y"}))
        self.assertIsNone(same({"mac": a}, {"uuid": "u"}))
        self.assertIsNone(same({"name": "TV"}, {"name": "TV"}))

    def test_the_first_tv_is_chosen_once_all_answered(self):
        s = self.state(device=None)
        s.devices = []
        self.scan(s, cast=[tv(90, name="Zed")], net=[tv(91, "roku", name="Attic")])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(s.ip, "192.0.2.91")

    def test_a_failed_cast_search_keeps_the_list(self):
        s = self.state()
        self.scan(s, cast=[None])                             # dict(None): the search breaks, then catt too
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(self.ips(s), [TV_A["ip"], TV_B["ip"]])


    def test_a_chosen_lg_listed_as_cast_first_gets_its_own_remote(self):
        s = self.state()
        self.scan(s, cast=[TV_A], net=[{**TV_A, "kind": "webos"}])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual((s.ip, s.device.get("kind")), (TV_A["ip"], "webos"))
        self.assertEqual(s.conf["device"].get("kind"), "webos")

    def test_a_player_on_an_android_tv_does_not_take_its_remote(self):
        for kind in ("kodi", "dlna", "philips"):
            s = self.state()
            self.scan(s, cast=[TV_A], net=[{**TV_A, "kind": kind}])
            self.assertTrue(spin(lambda: not s.scanning))
            self.assertIsNone(s.device.get("kind"), kind)

    def test_what_a_cancelled_search_found_is_saved(self):
        s, mira = self.state(), threading.Event()
        self.addCleanup(mira.set)
        self.scan(s, cast=[TV_A], mira=mira)
        s._search_found("net", [tv(91, "roku")])
        s.stop_scan()
        self.assertIn("192.0.2.91", [d["ip"] for d in s.conf["devices"]])


    def test_a_twin_in_the_next_room_is_not_the_chosen_tv(self):
        mine, twin = tv(80, "webos", name="LG C2"), tv(81, "webos", name="LG C2")
        s = self.state(device=dict(mine))
        s.devices = [dict(mine), dict(twin)]
        self.scan(s, net=[twin])                              # mine is off
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(s.ip, mine["ip"])
        self.assertEqual(self.ips(s), [mine["ip"], twin["ip"]])

    def test_another_tv_at_the_chosen_address(self):
        hall, kids = tv(50, name="Hall", uuid="a"), tv(50, name="Kids", uuid="b")
        for found, ip, name in (([kids, {**hall, "ip": "192.0.2.70"}], "192.0.2.70", "Hall"), ([kids], "192.0.2.50", "Kids"),
                                ([{**hall, "name": "Den"}], "192.0.2.50", "Den")):
            s = self.state(device=dict(hall))
            s.devices = [dict(hall)]
            self.scan(s, cast=found)
            self.assertTrue(spin(lambda: not s.scanning))
            self.assertEqual((s.ip, s.device["name"]), (ip, name))

    def test_a_neighbours_display_does_not_hide_the_vpn(self):
        s = self.state(device=None)
        s.devices = []
        self.scan(s, why="vpn")
        with mock.patch.object(SV, "miracast_sinks", lambda stop=None: [{"name": "Neighbour"}]):
            self.assertTrue(spin(lambda: not s.scanning))
        self.assertEqual(s.search_note, "vpn")
        self.assertIsNone(s.device)

    def test_a_tv_that_answers_again_is_online_at_once(self):
        s = self.state()
        s.online[TV_A["ip"]] = False
        self.scan(s, cast=[TV_A])
        self.assertTrue(spin(lambda: not s.scanning))
        self.assertTrue(s.online[TV_A["ip"]])


class Window(Base):
    """The chooser: rows by address, changed in place, all changes of a moment at once."""

    def window(self, s):
        ru = mock.patch.object(A, "LANG", "ru")               # another test file may have left English
        ru.start()
        self.addCleanup(ru.stop)
        A.T = A.T or A.Theme(APP, {})
        A.D.F = A
        w = A.D.DevicePicker(s)
        s.bg = lambda fn, done=None: None                     # the real Tailscale isn't asked
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.hide)
        self.by = QWidget()
        self.addCleanup(self.by.deleteLater)
        w.open_by(self.by)
        spin(lambda: False, 0.05)
        return w

    def test_a_click_survives_an_update(self):
        s = self.state()
        w = self.window(s)
        row = w._rows[TV_B["ip"]]
        QTest.mousePress(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
        s.devices = [tv(3, "samsung"), *s.devices]            # sorted before it, and another kind
        s.online[TV_B["ip"]] = True
        s.changed.emit()
        self.assertTrue(spin(lambda: "192.0.2.3" in w._rows))
        self.assertIs(w._rows[TV_B["ip"]], row)
        self.assertEqual(list(w._rows)[-1], "192.0.2.3")      # the new one is last: nothing moved
        QTest.mouseRelease(row, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
        self.assertEqual(s.ip, TV_B["ip"])
        self.assertFalse(w.isVisible())

    def test_two_of_one_name_show_their_address(self):
        s = self.state()
        s.devices = [tv(3, "webos", name="LG"), tv(4, "webos", name="LG"), tv(5, "webos", name="Den")]
        w = self.window(s)
        said = {ip: r.kind.text() for ip, r in w._rows.items()}
        self.assertIn("192.0.2.3", said["192.0.2.3"])
        self.assertIn("192.0.2.4", said["192.0.2.4"])
        self.assertNotIn("192.0.2.5", said["192.0.2.5"])

    def test_what_the_line_says(self):
        s = self.state()
        w = self.window(s)
        line = lambda: "" if w.status.isHidden() else w.status.text().replace("\u00a0", " ")
        self.assertEqual(line(), "")
        self.assertGreater(w.height(), 2 * A.D.ROW_H)         # both rows in sight
        for note in ("vpn", "offline"):                       # said even with TVs on the list
            s.search_note = note
            w.sync()
            self.assertEqual(line(), A.D.SAID[note])
            self.assertTrue(w.again.isVisible())
        s.search_note = "none"
        s.online.update({d["ip"]: False for d in s.devices})
        w.sync()
        self.assertEqual(line(), "Не найдено")
        s.devices = []
        w.sync()
        self.assertEqual(line(), "")                          # the heading says it, once
        self.assertEqual(w.nothing.text().replace("\u00a0", " "), A.D.SAID["none"])
        self.assertFalse(w.again.isVisible())                 # the button below says it in words
        self.assertTrue(w.empty.isVisible())
        self.assertIsNotNone(w.howto.movie)
        w.show_add(True)
        self.assertFalse(w.empty.isVisible())
        self.assertIsNone(w.howto.movie)                      # not on screen: let go
        w.ip.setText("192.168.1")
        w.add_ip()
        self.assertIn("IP", line())
        with mock.patch.object(s, "add_device_ip", lambda ip: "192.0.2.7"):
            w.ip.setText("192.0.2.07")
            w.add_ip()
        self.assertIn("192.0.2.7", line())
        s.devices = [tv(7, manual=True)]
        w.sync()
        self.assertTrue(w.add_box.isHidden())                 # added: back to the list

    def test_a_tv_added_by_hand_can_go(self):
        s = self.state(manual=[tv(7, manual=True)])
        s.devices.append(tv(7, manual=True))
        w = self.window(s)
        QTest.keyClick(w._rows["192.0.2.7"], Qt.Key.Key_Delete)
        QTest.keyClick(w._rows[TV_B["ip"]], Qt.Key.Key_Delete)       # found by the search: stays
        self.assertEqual([d["ip"] for d in s.devices], [TV_A["ip"], TV_B["ip"]])

    def test_updates_come_together_and_not_to_a_hidden_window(self):
        s = self.state()
        w = self.window(s)
        with mock.patch.object(w, "sync", wraps=w.sync) as sync:
            for _ in range(20):
                s.changed.emit()
            spin(lambda: False, 0.4)
            self.assertEqual(sync.call_count, 1)
            w.hide()
            s.changed.emit()
            spin(lambda: False, 0.4)
            self.assertEqual(sync.call_count, 1)

    def test_closing_ends_the_search(self):
        s, stopped = self.state(), threading.Event()
        w = self.window(s)
        s._found_now = {}
        s.finder.start({"net": lambda emit, stop: stop.wait(5) and stopped.set()})
        w.hide()
        self.assertFalse(s.scanning)
        self.assertTrue(stopped.wait(3))


if __name__ == "__main__":
    unittest.main()
