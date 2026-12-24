# SPDX-License-Identifier: MIT
"""Samsung / LG: a key pressed while the remote's link is down starts the reconnect and goes
once the link is back — once, only soon enough, only to that TV, never a power key.
No TV and no network: the remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import Base, TV_A  # noqa: E402

import fling_samsung as SV  # noqa: E402

SAMSUNG = {"ip": TV_A["ip"], "name": "Living room", "kind": "samsung"}
LG = {"ip": TV_A["ip"], "name": "Living room", "kind": "webos"}


class Held(Base):
    def setUp(self):
        super().setUp()
        self.s = self.state()
        self.hub = self.s.sv
        self.sent, self.asked = [], []
        sam = self.hub.samsung
        sam._send = lambda obj: sam.state == "ready" and (self.sent.append(obj["params"]) or True)
        sam.connect_to = lambda d: self.asked.append(d["ip"])

    def samsung(self, state="off"):
        self.s.device = dict(SAMSUNG)
        self.hub.samsung.state = state

    def up(self):
        self.hub.samsung.state = "ready"
        self.hub._on_remote("ready")

    def keys(self):
        return [p.get("DataOfCmd") for p in self.sent]

    def test_the_first_key_after_a_drop_goes_once_the_link_is_back(self):
        self.samsung("off")                       # the TV dropped the link (standby, Wi-Fi)
        self.hub.key(19)
        self.assertEqual((self.keys(), self.asked), ([], [TV_A["ip"]]))
        self.up()
        self.assertEqual(self.keys(), ["KEY_UP"])
        self.hub._on_remote("ready")              # the next "ready" sends nothing again
        self.assertEqual(self.keys(), ["KEY_UP"])

    def test_order_and_no_typing_later(self):
        """Text isn't kept for a field that may be another one by then, nor is the Enter after it."""
        self.samsung("error")
        self.hub.key(19)
        self.assertFalse(self.hub.text("abc"))    # the caller still has it and says so
        self.hub.key(66)
        self.hub.key(67)
        self.hub.key(20)
        self.up()
        self.assertEqual([p.get("DataOfCmd") or p["TypeOfRemote"] for p in self.sent], ["KEY_UP", "KEY_DOWN"])

    def test_too_late_is_dropped(self):
        self.samsung("off")
        self.hub.key(19)
        with mock.patch.object(SV.time, "monotonic", lambda: 1e12):
            self.up()
        self.assertEqual(self.keys(), [])

    def test_a_failed_reconnect_forgets_the_press(self):
        self.samsung("off")
        self.hub.key(19)
        self.hub._on_remote("error")
        self.up()
        self.assertEqual(self.keys(), [])

    def test_another_tv_doesnt_get_it(self):
        self.samsung("off")
        self.hub.key(19)
        self.s.device = dict(SAMSUNG, ip="192.0.2.99")
        self.up()
        self.assertEqual(self.keys(), [])

    def test_power_never_waits(self):
        self.samsung("connecting")
        self.hub.key(26)                          # POWER toggles: late, it would turn the TV back on
        self.up()
        self.assertEqual(self.keys(), [])

    def test_play_pause_flips_only_once_sent(self):
        self.samsung("off")
        self.hub.key(85)
        self.up()
        self.hub.key(85)
        self.assertEqual(self.keys(), ["KEY_PAUSE", "KEY_PLAY"])

    def test_lg(self):
        self.s.device = dict(LG)
        r = self.hub.net["webos"]
        got = []
        r.key = lambda code: r.state == "ready" and (got.append(code) or True)
        r.connect_to = lambda d: None
        r.state = "off"
        self.hub.key(20)
        self.assertEqual(got, [])
        r.state = "ready"
        self.hub._on_net(r, "ready")
        self.assertEqual(got, [20])

    def test_lg_play_pause_held_is_still_pause(self):
        self.s.device = dict(LG)
        r = self.hub.net["webos"]
        got = []
        r._button = lambda name: r.state == "ready" and (got.append(name) or True)
        r.connect_to = lambda d: None
        r.state = "off"
        self.hub.key(85)                          # its two keys: the first press pauses
        r.state = "ready"
        self.hub._on_net(r, "ready")
        self.hub.key(85)
        self.assertEqual(got, ["PAUSE", "PLAY"])


if __name__ == "__main__":
    unittest.main()
