# SPDX-License-Identifier: MIT
"""The link to a TV with its own network remote after something broke: the TV or this computer
slept, the TV refused, a VPN stands in the way. No TV and no network: remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import ipaddress
import json
import os
import sys
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, Base, TV_A, spin  # noqa: E402,F401

import fling_app as A  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_samsung as SV  # noqa: E402
import fling_tvaudio as TA  # noqa: E402

CHECK_ONLINE = A.State.check_online                       # Base replaces it
LG = {"kind": "webos", "ip": "192.0.2.31", "name": "LG", "model": "LG"}
SAMSUNG = {"kind": "samsung", "ip": "192.0.2.30", "name": "TV", "mac": "aa:bb:cc:dd:ee:01"}
ROKU = {"kind": "roku", "ip": "192.0.2.32", "name": "Roku", "model": "Roku"}


class FakeRemote:
    """A remote whose link the test takes up and down (up: the state it gets)."""
    def __init__(self, kind, hub, state="off"):
        self.kind, self.hub, self.state, self.apps, self.sent, self.connects = kind, hub, state, [], [], 0

    def to(self, st):
        self.state = st
        (self.hub._on_remote(st) if self.kind == "samsung" else self.hub._on_net(self, st))

    def connect_to(self, tv):
        self.connects += 1
        self.to("connecting")

    def close(self):
        if self.state != "off":
            self.to("off")

    def _go(self, *what):
        if self.state != "ready":
            return False
        self.sent.append(what)
        return True

    def key(self, code):
        return self._go("key", code)

    def text(self, s):
        return self._go("text", s)

    def launch(self, link, *_a):
        return self._go("launch", link)


class HubCase(Base):
    def hub(self, device, state="ready", key=True):
        s = self.state(device)
        h = s.sv
        if key:
            store = SV.KV.store(h.conf, "tokens" if device["kind"] == "samsung" else "webos_keys")
            SV.KV.put(store, device, "KEY")
        r = FakeRemote(device["kind"], h, state)
        if device["kind"] == "samsung":
            h.samsung.close()
            r.tokens = h.samsung.tokens
            h.samsung = r
        else:
            h.net[device["kind"]] = r
        return s, h, r


class LgOff(HubCase):
    def test_a_dropped_link_comes_back_and_the_tv_goes_off(self):
        s, h, r = self.hub(LG, "off")
        self.assertTrue(h.power_off())
        self.assertEqual((r.connects, r.sent), (1, []))
        r.to("ready")
        self.assertEqual(r.sent, [("key", 223)])
        r.to("ready")
        self.assertEqual(r.sent, [("key", 223)])                 # once

    def test_a_tv_that_is_off_already_says_nothing(self):
        s, h, r = self.hub(LG, "off")
        h.power_off()
        r.to("error")
        self.assertIsNone(s.last_error)
        r.to("ready")                                            # turned on by hand later
        self.assertEqual(r.sent, [])

    def test_too_late_is_never(self):
        s, h, r = self.hub(LG, "off")
        h.power_off()
        h._off_when_ready = (LG["ip"], 0)
        r.to("ready")
        self.assertEqual(r.sent, [])

    def test_without_a_key_nothing_is_asked_on_the_tv(self):
        s, h, r = self.hub(LG, "off", key=False)
        h.power_off()
        self.assertEqual(r.connects, 0)
        self.assertTrue(s.last_error)


class SleepSays(HubCase):
    """The card says "sent" (and "off", once the TV is silent) only of an "off" that went out: Remote.sleep_done."""
    def fire(self, s):
        rx = A.R.controller(s)
        rx.set_sleep(1, quiet=True)
        rx.sleep_at = time.monotonic() - 1
        rx._sleep_tick()
        return rx

    def test_an_off_that_waits_for_the_link_is_not_sent_yet(self):
        s, h, r = self.hub(LG, "off")
        rx = self.fire(s)
        self.assertEqual((r.connects, r.sent, rx.sleep_done), (1, [], None))
        r.to("error")                                            # it never came: nothing was turned off
        self.assertIsNone(rx.sleep_done)

    def test_it_is_said_when_it_went(self):
        s, h, r = self.hub(LG, "off")
        rx = self.fire(s)
        r.to("ready")
        self.assertEqual((r.sent, rx.sleep_done), ([("key", 223)], None))    # the TV is asked whether it is on
        h.off_went()
        self.assertEqual(rx.sleep_done, LG["ip"])

    def test_not_let_in_is_not_sent(self):
        s, h, r = self.hub(LG, "off", key=False)
        rx = self.fire(s)
        self.assertIsNone(rx.sleep_done)
        self.assertTrue(s.last_error)

    def test_a_samsung_is_asked_first(self):
        d = {"kind": "samsung", "ip": "192.0.2.41", "name": "TV"}
        for info, done in ((None, None), ({"power": "standby"}, None), ({"power": "on"}, d["ip"])):
            s, h, r = self.hub(d)
            h.bridge = mock.Mock(run=lambda work, cb: cb(work()))
            with mock.patch.object(SV, "device_info", lambda ip, t=2.5: info), \
                    mock.patch.dict(SV.SAYS_POWER, {d["ip"]: True}):
                self.assertEqual(self.fire(s).sleep_done, done, info)

    def test_an_off_nobody_waits_for_says_nothing(self):
        s, h, r = self.hub(LG)
        rx = A.R.controller(s)
        h.off_went()                                             # "Turn off" in the menu
        self.assertIsNone(rx.sleep_done)
        self.fire(s)
        rx.set_sleep(30, quiet=True)                             # a new timer meanwhile
        h.off_went()
        self.assertIsNone(rx.sleep_done)
        rx.set_sleep(None, quiet=True)

    def test_each_make_tells_what_went_out(self):
        """The real remotes: a request the TV took is "went", one it didn't answer or an off that wasn't needed isn't."""
        def http(method, url, *a, **k):
            if self.silent:
                raise OSError("no answer")
            return b'{"powerstate": "%s"}' % self.power
        rs = NT.make_remotes({}, lambda: None)
        with mock.patch.object(NT, "http", http), mock.patch.object(NT, "viera_on", lambda ip: self.power == b"On"), \
                mock.patch.object(NT, "viera_going_off", lambda ip: False):
            for kind in ("roku", "philips", "viera", "vizio", "bravia", "vidaa"):
                r, went = rs[kind], []
                r.off_sent.connect(lambda: went.append(1))
                for self.silent, self.power, n in ((False, b"On", 1), (True, b"On", 1), (False, b"Standby", 1 if kind in ("philips", "viera") else 2)):
                    r.close()
                    r.tv = {"ip": "192.0.2.42", "kind": kind, "api": 6}
                    r._mqtt = mock.Mock(publish=lambda *a: http("", ""))     # VIDAA
                    r.key(26)                                    # the power key is no "off"
                    r.key(223)
                    spin(lambda: r._q.empty(), 2)
                    spin(lambda: False, 0.15)
                    self.assertEqual(len(went), n, (kind, self.silent, self.power))
                r.close()

    def test_an_lg_that_says_it_is_on(self):
        r = NT.make_remotes({}, lambda: None)["webos"]
        went, asked = [], []
        r.off_sent.connect(lambda: went.append(1))
        for took, state, n in ((True, "Active", 1), (False, "Active", 1), (True, "Active Standby", 1)):
            with mock.patch.object(r, "_request", lambda uri, payload=None, id_=None: asked.append(uri) or took):
                r._on_message(json.dumps({"type": "response", "id": "power", "payload": {"returnValue": True, "state": state}}))
            self.assertEqual(len(went), n, (took, state))
        self.assertEqual(asked, [NT.URI_OFF] * 2)


class NoOff(HubCase):
    def test_a_tv_without_an_off_says_so(self):
        for kind, can in (("kodi", False), ("dlna", False), ("webos", True), ("roku", True), ("philips", True),
                          ("viera", True)):
            s, h, r = self.hub({"kind": kind, "ip": "192.0.2.40", "name": "TV"})
            self.assertIs(h.power_off(), can, kind)
            self.assertEqual(r.sent, [("key", 223)] if can else [], kind)


class Refused(HubCase):
    def test_a_press_to_a_tv_that_refused_says_so_again(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "denied")
            h.key(19)
            self.assertIn("не разрешил", s.last_error or "", d["kind"])
            self.assertEqual((r.connects, h._held), (0, []))


class Held(HubCase):
    """A tile or a link pressed while the link was down: opened once it is back, not lost."""
    def test_a_tile(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "off")
            h.launch("netflix://")
            self.assertEqual((r.connects, r.sent), (1, []), d["kind"])
            r.to("ready")
            self.assertEqual([x[0] for x in r.sent], ["launch"], d["kind"])

    def test_a_page(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "off")
            h.cast_url("https://example.com/")
            self.assertIsNone(s.last_error)                      # it may well answer: said only if it doesn't
            r.to("ready")
            self.assertEqual([x[0] for x in r.sent], ["launch"], d["kind"])
            r.to("off")
            h.cast_url("https://example.com/")
            r.to("error")
            self.assertIn("не отвечает", s.last_error)


class TurnOn(HubCase):
    def test_a_tv_that_didnt_wake_is_said(self):
        s, h, r = self.hub(dict(LG, mac="aa:bb:cc:dd:ee:02"), "error")
        later = []
        with mock.patch.object(NT, "wake", lambda mac, ip: True), \
                mock.patch.object(SV, "QTimer", types.SimpleNamespace(singleShot=lambda ms, f: later.append(f))):
            h.power_on()
            while later:
                later.pop(0)()
                r.to("error")
        self.assertIn("не включился", s.last_error)

    def test_kodi_isnt_told_to_be_turned_on_once(self):
        s, h, r = self.hub({"kind": "kodi", "ip": "192.0.2.40", "name": "Kodi"}, "error", key=False)
        h.power_on()
        self.assertIn("не включается по сети", s.last_error)


class BehindAVpn(unittest.TestCase):
    CARD = {"ip": "192.0.2.5", "name": "Ethernet", "vpn": False, "net": ipaddress.ip_network("192.0.2.0/25"), "index": 7}

    def test_a_magic_packet_leaves_by_the_home_card_too(self):
        sent = []

        class Sock:
            def __init__(self, *_a):
                self.src = None

            def setsockopt(self, *_a):
                pass

            def bind(self, at):
                self.src = at[0]

            def sendto(self, data, to):
                sent.append((self.src, to))

            def close(self):
                pass
        with mock.patch.object(NT.socket, "socket", Sock), mock.patch.object(NT, "home_cards", lambda: [self.CARD]):
            self.assertTrue(NT.wake("aa:bb:cc:dd:ee:02", "192.0.2.31"))
        self.assertIn((None, ("255.255.255.255", 9)), sent)
        self.assertIn(("192.0.2.5", ("255.255.255.255", 9)), sent)
        self.assertIn(("192.0.2.5", ("192.0.2.127", 9)), sent)   # the network's own broadcast address
        self.assertIs(SV.wake, NT.wake)

    def test_a_file_is_offered_at_the_home_address(self):
        with mock.patch.object(NT, "detour", lambda ip: self.CARD):
            self.assertEqual(SV.local_ip_for("192.0.2.31"), "192.0.2.5")     # not the tunnel's

    def test_no_sweep_where_every_address_answers(self):
        with mock.patch.object(NT, "fakes_connects", lambda ip: True), \
                mock.patch.object(NT, "connect", lambda *a, **k: self.fail("asked")):
            self.assertEqual(TA._subnet_8001("192.0.2.50"), [])


class NoCast(HubCase):
    """Pause, stop and seek asked by a browser or a script: a TV with its own remote gets its own
    keys, not Cast commands it can't take."""
    def test_its_own_keys(self):
        s, h, r = self.hub(LG)
        s.toggle_play()
        s.stop()
        s.seek(30)
        s.seek(-30)
        self.assertEqual(r.sent, [("key", 85), ("key", 86), ("key", 90), ("key", 89)])
        self.assertEqual(self.catt, [])
        self.assertNotEqual(s.panel, "casting")                  # nothing says that something plays


class Unpaired(Base):
    def test_text_that_cant_go_says_what_to_do(self):
        s = self.state()
        s.tv_text("abc")
        self.assertIn("не связан", s.last_error or "")


class YouTubeLink(Base):
    def test_the_linked_tv_is_known_by_its_id(self):
        s = self.state()
        s.conf["yt_lounge_tv"] = {"ip": TV_A["ip"], "name": "TV", "uuid": "u-1"}
        for d, here in (({"ip": "192.0.2.99", "name": "Renamed", "uuid": "u-1"}, True),      # moved and renamed
                        ({"ip": TV_A["ip"], "name": "TV", "uuid": "u-2"}, False),            # another at its address
                        ({"ip": TV_A["ip"], "name": "TV"}, True)):                           # nothing to compare
            s.device = d
            self.assertIs(s.yt_here, here, d)
        s.device = {"ip": TV_A["ip"], "name": "TV", "uuid": "u-1"}
        self.assertEqual(s._yt_tv(), s.conf["yt_lounge_tv"])


class CastAsksDirect(unittest.TestCase):
    def test_not_through_the_systems_proxy(self):
        try:
            from pychromecast import dial
        except ImportError:
            self.skipTest("no pychromecast")
        hosts = []

        class Tv(BaseHTTPRequestHandler):
            def do_GET(self):
                hosts.append(self.headers.get("Host"))
                body = b'{"name": "TV", "device_info": {"ssdp_udn": "00000000-0000-0000-0000-000000000001"}}'
                self.send_response(403 if self.headers.get("Host") else 200)       # refuses a name, as some do
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), Tv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        dead = "http://127.0.0.1:9"                                      # the system's proxy: nobody there
        base = "http://{}:%d" % srv.server_port
        with mock.patch.object(dial, "_urlopen", dial._urlopen), \
                mock.patch.object(dial, "_fling_direct", False, create=True), \
                mock.patch.object(dial, "FORMAT_BASE_URL_HTTP", base), \
                mock.patch.object(dial, "FORMAT_BASE_URL_HTTPS", base), \
                mock.patch.dict(os.environ, {"http_proxy": dead, "https_proxy": dead, "no_proxy": ""}):
            self.assertIsNone(dial.get_device_info("127.0.0.1", timeout=2))          # the library's own way
            self.assertEqual(hosts, [])
            A.cast_asks_direct()
            got = dial.get_device_info("127.0.0.1", timeout=2)
        self.assertEqual(got.friendly_name, "TV")
        self.assertEqual((bool(hosts[0]), hosts[1]), (True, ""))


class Relink(HubCase):
    """The TV answers, its remote doesn't: link_up(again=True), from every online check."""
    def test_every_kind_that_asks_nothing_comes_back(self):
        for d in (LG, ROKU, SAMSUNG):
            s, h, r = self.hub(d, "error")
            h.link_up(again=True)
            self.assertEqual(r.connects, 1, d["kind"])
            r.to("error")
            h.link_up(again=True)
            self.assertEqual(r.connects, 1, d["kind"])           # not at every check
            self.assertIsNone(s.last_error)                      # nobody pressed anything

    def test_never_a_question_on_the_screen(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "off", key=False)
            h.link_up(again=True)
            self.assertEqual(r.connects, 0, d["kind"])

    def test_a_tv_that_forgot_us_is_not_asked_again_and_again(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "connecting")
            r.to("waiting")
            r.to("error")                                        # nobody answered on the TV
            h.link_up(again=True)
            self.assertEqual(r.connects, 0, d["kind"])
            r.to("ready")                                        # allowed after all
            r.to("off")
            h.link_up(again=True)
            self.assertEqual(r.connects, 1, d["kind"])


class Slept(HubCase):
    def setUp(self):
        super().setUp()
        self.clock, self.answers = [1000.0, 5000.0], True
        real = A.time
        clock = types.SimpleNamespace(**{n: getattr(real, n) for n in ("sleep", "strftime")},
                                      time=lambda: self.clock[0], monotonic=lambda: self.clock[1])
        for target, name, value in ((A, "time", clock), (A.QTimer, "singleShot", staticmethod(lambda ms, f: None)),
                                    (A.State, "_probe_once", staticmethod(
                                        lambda d, seen: (self.answers, (3001,) if self.answers else ())))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def check(self, s, after, answers):
        self.clock = [t + after for t in self.clock]
        self.answers = answers
        s.bg = lambda fn, done=None: done(fn(), None)
        CHECK_ONLINE(s, force=True)
        return s.online.get(s.ip)

    def test_after_sleep_the_first_failures_say_nothing_and_the_link_starts_over(self):
        s, h, r = self.hub(LG)
        self.check(s, 6, True)
        self.assertEqual(r.state, "ready")
        self.told.clear()
        self.assertIs(self.check(s, 8 * 3600, False), True)
        self.assertEqual(r.state, "off")                         # dead, though its socket said nothing
        self.assertIs(self.check(s, 2, False), True)
        self.assertEqual((self.told, s.last_error), ([], None))
        self.check(s, 6, True)
        self.assertEqual(r.connects, 1)
        self.check(s, 6, False)
        self.check(s, 30, False)
        self.assertIs(self.check(s, 6, False), False)            # really off: said as before
        self.assertEqual(len(self.told), 1)

    def test_a_tv_gone_without_a_word_drops_its_link(self):
        s, h, r = self.hub(LG)
        self.check(s, 6, True)
        self.check(s, 6, False)
        self.assertEqual(r.state, "ready")                       # one lost check
        self.check(s, 6, False)
        self.assertEqual(r.state, "off")
        self.check(s, 6, True)
        self.assertEqual(r.connects, 1)                          # back: connected before the first press


if __name__ == "__main__":
    unittest.main()
