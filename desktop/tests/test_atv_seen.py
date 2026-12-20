# SPDX-License-Identifier: MIT
"""A Cast device whose Android TV remote answered once stays an Android TV while it is off.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import Base  # noqa: E402

import fling_app as A  # noqa: E402

GTV = {"ip": "192.0.2.30", "name": "Chromecast", "model": "Chromecast"}


class AtvSeen(Base):
    def test_remembered_after_the_remote_answered(self):
        s = self.state()
        s.devices.append(dict(GTV))
        s.caps[GTV["ip"]] = (8009,)
        self.assertEqual(s.device_kind(GTV), "chromecast")
        s._remember_atv({GTV["ip"]: (8009, 6466)})
        s.caps.clear()                                   # off now, a new run: nothing probed
        self.assertEqual(s.device_kind(GTV), "androidtv")
        self.assertIn(GTV["ip"], A.load_conf().get("atv_seen", []))

    def test_a_plain_chromecast_stays_one(self):
        s = self.state()
        s._remember_atv({GTV["ip"]: (8009, 8008)})
        s.caps[GTV["ip"]] = (8009,)
        self.assertEqual(s.device_kind(GTV), "chromecast")

    def test_a_damaged_list_is_not_read_into(self):
        """fling.json edited by hand or cut short: a string matched by substring and was then
        saved back one character at a time; a number broke the TV list."""
        s = self.state()
        other = {"ip": "192.0.2.3", "name": "Chromecast", "model": "Chromecast"}
        s.caps[other["ip"]] = (8009,)
        for bad in ("192.0.2.30", 7, {"192.0.2.3": 1}, None):
            s.conf["atv_seen"] = bad
            self.assertEqual(s.device_kind(other), "chromecast", bad)
        s.conf["atv_seen"] = "192.0.2.30"
        s._remember_atv({GTV["ip"]: (8009, 6466)})
        self.assertEqual(s.conf["atv_seen"], [GTV["ip"]])
        s.conf["atv_seen"] = ["192.0.2.31", 5, None, ""]
        s._remember_atv({GTV["ip"]: (6466,)})
        self.assertEqual(s.conf["atv_seen"], ["192.0.2.31", GTV["ip"]])


if __name__ == "__main__":
    unittest.main()
