# SPDX-License-Identifier: MIT
"""Adding a TV: an address typed by hand, a TV the router moved to another address, a TV added
by IP that the search doesn't see, a check of one kind that fails. No TV and no network.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import A, SV, Base, TV_A, TV_B, spin  # noqa: E402

NT = SV.NT


class ParseIp(unittest.TestCase):
    def test_typed_forms(self):
        for typed, want in (("192.168.1.50", "192.168.1.50"), (" 192.168.1.50 ", "192.168.1.50"),
                            ("192,168,1,50", "192.168.1.50"), ("192.168.001.010", "192.168.1.10"),
                            ("10. 0. 0. 7", "10.0.0.7")):
            self.assertEqual(A.parse_ip(typed), (want, None), typed)

    def test_not_an_address(self):
        for typed in ("", "192.168.1", "192.168.1.256", "tv.local", "192.168.1.50:8009", "١٩٢.١.١.١", "1.2.3.0004"):
            ip, why = A.parse_ip(typed)
            self.assertIsNone(ip, typed)
            self.assertIn("IP", why)

    def test_never_a_tvs_address(self):
        for typed in ("0.0.0.0", "127.0.0.1", "239.255.255.250", "192.168.1.255", "192.168.1.0", "255.255.255.255"):
            ip, why = A.parse_ip(typed)
            self.assertIsNone(ip, typed)
            self.assertIn("не бывает", why)


class Moved(unittest.TestCase):
    def test_by_mac_over_name(self):
        old = {"ip": "192.0.2.5", "name": "Samsung TV", "kind": "samsung", "mac": "AA:BB:CC:00:11:22"}
        other = {"ip": "192.0.2.6", "name": "Samsung TV", "kind": "samsung", "mac": "aa:bb:cc:99:99:99"}
        it = {"ip": "192.0.2.7", "name": "Samsung TV", "kind": "samsung", "mac": "aa-bb-cc-00-11-22"}
        self.assertIs(A.moved_device(old, [other, it]), it)

    def test_by_cast_id(self):
        old = dict(TV_A, uuid="u-1")
        renamed = dict(TV_A, ip="192.0.2.99", name="Renamed on the TV", uuid="u-1")
        self.assertIs(A.moved_device(old, [dict(TV_B, uuid="u-2"), renamed]), renamed)

    def test_two_tvs_with_one_name_are_not_guessed(self):
        old = {"ip": "192.0.2.5", "name": "TV"}
        self.assertIsNone(A.moved_device(old, [{"ip": "192.0.2.6", "name": "TV"}, {"ip": "192.0.2.7", "name": "TV"}]))

    def test_another_tv_by_id_is_not_taken_by_name(self):
        old = dict(TV_A, uuid="u-1")
        self.assertIsNone(A.moved_device(old, [dict(TV_A, ip="192.0.2.99", uuid="u-9")]))

    def test_a_samsung_is_not_an_lg_of_the_same_name(self):
        old = {"ip": "192.0.2.5", "name": "TV", "kind": "samsung"}
        self.assertIsNone(A.moved_device(old, [{"ip": "192.0.2.6", "name": "TV", "kind": "webos"}]))


class Identify(unittest.TestCase):
    def test_one_failing_kind_doesnt_end_the_check(self):
        """Port 8060 open for something that isn't a Roku: its error left the Kodi behind it unasked."""
        kodi = {"ip": "192.0.2.30", "name": "Kodi", "model": "Kodi", "kind": "kodi", "port": 8080}

        def http(method, url, *a, **k):
            raise OSError("not a Roku")
        with mock.patch.object(NT, "_open", lambda ip, port, timeout=0.6: port == 8060), \
                mock.patch.object(NT, "http", http), \
                mock.patch.object(NT, "kodi_identify", lambda ip, *a, **k: dict(kodi)):
            self.assertEqual(NT.identify("192.0.2.30"), kodi)


class TalksBack(unittest.TestCase):
    def serve(self, answer: bytes | None):
        """A local port that answers a request with `answer`, or only accepts and says nothing."""
        import socket
        import threading
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)

        def run():
            try:
                c, _ = srv.accept()
            except OSError:
                return
            with c:
                c.recv(64)
                if answer:
                    c.sendall(answer)
                else:
                    threading.Event().wait(1.5)          # a TUN: the connection taken, nothing behind
        threading.Thread(target=run, daemon=True).start()
        return srv.getsockname()[1]

    def test_only_a_reply_counts(self):
        self.assertTrue(NT.talks_back("127.0.0.1", (self.serve(b"HTTP/1.0 404 x\r\n\r\n"),), wait=2))
        self.assertFalse(NT.talks_back("127.0.0.1", (self.serve(None),), wait=0.5))

    def test_adbd_answers_its_own_hello(self):
        """adbd says nothing to a GET; to an ADB CNXN it answers AUTH (no key: no prompt on the TV)."""
        import socket
        import threading
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        got = []

        def adbd():
            c, _ = srv.accept()
            with c:
                c.settimeout(3)
                data = c.recv(64)
                got.append(data)
                if data[:4] == b"CNXN" and len(data) >= 24:
                    c.sendall(b"AUTH" + b"\0" * 20)
                else:
                    threading.Event().wait(1.5)
        threading.Thread(target=adbd, daemon=True).start()
        with mock.patch.object(NT, "ADB_PORT", srv.getsockname()[1]):
            self.assertTrue(NT.talks_back("127.0.0.1", (srv.getsockname()[1],), wait=2))
        self.assertEqual(got[0], NT.adb_hello())

    def test_closed_ports(self):
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()                                         # nothing listens there now
        self.assertFalse(NT.talks_back("127.0.0.1", (port,), timeout=0.5, wait=0.5))


class AddByIp(Base):
    def add(self, s, typed, **found):
        """add_device_ip with the network as `found` says: samsung / identify / ports / tunnel / arp."""
        with mock.patch.object(SV, "device_info", lambda ip, *a, **k: found.get("samsung")), \
                mock.patch.object(NT, "identify", lambda ip, *a, **k: found.get("identify")), \
                mock.patch.object(NT, "_open", lambda ip, port, timeout=0.6: port in found.get("ports", ())), \
                mock.patch.object(NT, "tunnelled", lambda ip, *a, **k: found.get("tunnel", False)), \
                mock.patch.object(NT, "arp_nudge", lambda ip, *a, **k: found.get("arp", False)), \
                mock.patch.object(NT, "talks_back", lambda ip, *a, **k: found.get("talks", False)), \
                mock.patch.object(A.P, "IS_WIN", found.get("win", A.P.IS_WIN)), \
                mock.patch.object(NT, "local_ipv4", self._mine), \
                mock.patch.object(NT, "http", side_effect=OSError("no description")):
            s.last_error = None
            ip = s.add_device_ip(typed)
            if ip:
                spin(lambda: s.last_error or any(d["ip"] == ip and d.get("manual") for d in s.devices), 2)
            return ip

    def test_typed_with_commas_and_zeros(self):
        s = self.state()
        ip = self.add(s, "192,0,2,040", ports=(8009,))
        self.assertEqual(ip, "192.0.2.40")
        self.assertEqual(s.device["ip"], "192.0.2.40")
        self.assertTrue(s.device["manual"])

    def _mine(self):
        self.asked_on.append(threading.current_thread() is threading.main_thread())
        return ["192.0.2.200"]

    def setUp(self):
        super().setUp()
        self.asked_on = []

    def test_this_computers_own_address(self):
        s = self.state()
        self.assertEqual(self.add(s, "192.0.2.200"), "192.0.2.200")    # checked off the UI thread …
        self.assertIn("Это адрес компьютера", s.last_error)                # … and said when known
        self.assertEqual(self.asked_on, [False])                         # gethostbyname_ex can hang on DNS
        self.assertFalse(any(d["ip"] == "192.0.2.200" for d in s.devices))

    def test_a_box_with_only_the_remote(self):
        """An Android TV box without Cast built in: its remote port answers, 8009 doesn't."""
        s = self.state()
        self.add(s, "192.0.2.41", ports=(6466,))
        self.assertIsNone(s.last_error)
        self.assertEqual(s.device["ip"], "192.0.2.41")

    def test_nothing_there_names_every_kind_it_tried(self):
        s = self.state()
        self.add(s, "192.0.2.42")
        self.assertIn("ТВ не ответил. Он должен быть включён", s.last_error)
        self.assertNotIn("8009", s.last_error)
        self.assertNotIn("192.0.2.42", [d["ip"] for d in s.devices])

    def test_a_vpn_tunnel_doesnt_add_a_phantom(self):
        """TUN accepts every port: without the TV's own answer (ARP on Windows, a reply to a
        request elsewhere) nothing is added."""
        for win in (True, False):
            s = self.state()
            self.add(s, "192.0.2.43", ports=(8009, 6466, 5555, 8060), tunnel=True, win=win)
            self.assertIn("VPN", s.last_error or "", win)
            self.assertNotIn("192.0.2.43", [d["ip"] for d in s.devices], win)

    def test_a_tv_behind_a_passing_tun_off_windows(self):
        """Linux / macOS can't ask ARP (arp_nudge is Windows only): a TV that answers through a TUN
        passing the home network on (Clash, sing-box "direct") is added, not refused as "VPN"."""
        s = self.state()
        self.add(s, "192.0.2.44", ports=(8009, 6466, 5555, 8060), tunnel=True, talks=True, win=False)
        self.assertIsNone(s.last_error)
        self.assertEqual(s.device["ip"], "192.0.2.44")
        s = self.state()                                    # Windows still asks the home network first
        self.add(s, "192.0.2.45", ports=(8009,), tunnel=True, talks=True, win=True)
        self.assertIn("VPN", s.last_error or "")

    def test_the_same_address_again_is_one_line(self):
        s = self.state()
        s.devices = [dict(TV_A), dict(TV_B)]
        lg = {"ip": TV_A["ip"], "name": "LG", "model": "LG", "kind": "webos"}
        self.add(s, TV_A["ip"], identify=lg)
        spin(lambda: s.device.get("kind") == "webos", 2)
        self.assertEqual([d["ip"] for d in s.devices].count(TV_A["ip"]), 1)
        self.assertEqual(s.device["kind"], "webos")             # the chosen TV takes the new description


class SearchKeepsManual(Base):
    def test_an_lg_added_by_ip_survives_the_samsung_search(self):
        s = self.state()
        lg = {"ip": "192.0.2.50", "name": "LG", "model": "LG", "kind": "webos", "manual": True}
        s.devices = [dict(TV_A), lg]
        s._found_now = {}
        s._search_ended("net", ([{"ip": "192.0.2.60", "name": "Samsung", "kind": "samsung"}], ""), None)
        self.assertIn("192.0.2.50", [d["ip"] for d in s.devices])
        self.assertIn("192.0.2.50", [d["ip"] for d in s.conf["devices"]])

    def test_a_samsung_with_a_new_address_stays_chosen(self):
        sam = {"ip": "192.0.2.61", "name": "Samsung", "kind": "samsung", "mac": "aa:bb:cc:dd:ee:01"}
        with mock.patch.object(SV.SamsungRemote, "connect_to", lambda *a, **k: None):
            s = self.state(device=sam)
            s.devices = [dict(TV_A), dict(sam)]
            s._found_now = {}
            s._search_ended("net", ([dict(sam, ip="192.0.2.62")], ""), None)
        self.assertEqual(s.device["ip"], "192.0.2.62")
        self.assertEqual(s.conf["device"]["ip"], "192.0.2.62")

    def test_a_cast_tv_followed_by_its_id_after_a_rename(self):
        s = self.state(device=dict(TV_A, uuid="u-a"))
        moved = dict(TV_A, ip="192.0.2.78", name="Гостиная", uuid="u-a")
        with mock.patch.object(A.CAST, "available", True), \
                mock.patch.object(A, "cast_scan", lambda known, **k: [moved, dict(TV_B)]), \
                mock.patch.object(SV, "miracast_sinks", lambda stop=None: []), \
                mock.patch.object(SV, "search", lambda *a: ([], "")):
            s.scan()
            self.assertTrue(spin(lambda: s.ip == "192.0.2.78"))


if __name__ == "__main__":
    unittest.main()
