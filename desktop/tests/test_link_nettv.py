# SPDX-License-Identifier: MIT
"""The link to a TV with its own network remote after something broke: the TV or this computer
slept, the TV refused, a VPN stands in the way. No TV and no network: remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, Base, TV_A  # noqa: E402,F401

import fling_app as A  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_samsung as SV  # noqa: E402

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


class Refused(HubCase):
    def test_a_press_to_a_tv_that_refused_says_so_again(self):
        for d in (LG, SAMSUNG):
            s, h, r = self.hub(d, "denied")
            h.key(19)
            self.assertIn("не разрешил", s.last_error or "", d["kind"])
            self.assertEqual((r.connects, h._held), (0, []))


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
