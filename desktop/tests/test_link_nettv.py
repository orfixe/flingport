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


if __name__ == "__main__":
    unittest.main()
