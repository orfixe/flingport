# SPDX-License-Identifier: MIT
"""The footer's remote icon: the same five states for every kind of TV FlingPort drives.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as F  # noqa: E402


def state(device, sv_state="off", paired=False, pairing="idle", connected=False, forgotten=False,
          connecting=False, kind="androidtv"):
    atv = types.SimpleNamespace(connected=connected, host=(device or {}).get("ip"),
                                forgotten=lambda ip: forgotten, connecting=lambda ip: connecting)
    s = types.SimpleNamespace(device=device, sv=types.SimpleNamespace(remote=types.SimpleNamespace(state=sv_state)),
                              tv_paired=paired, tv_pairing=pairing, atv=atv, ip=(device or {}).get("ip"),
                              device_kind=lambda d: kind)
    return F.State.remote_link(s)


class RemoteLink(unittest.TestCase):
    def test_network_remotes_share_the_states(self):
        for kind in ("samsung", "webos", "roku", "philips", "viera", "kodi"):
            d = {"ip": "192.0.2.5", "name": "TV", "kind": kind}
            got = {st: state(d, sv_state=st) for st in ("off", "connecting", "waiting", "ready", "denied", "error")}
            self.assertEqual(got, {"off": "off", "connecting": "run", "waiting": "need", "ready": "ok",
                                   "denied": "err", "error": "off"}, kind)

    def test_android_tv(self):
        d = {"ip": "192.0.2.6", "name": "Mi"}
        self.assertEqual(state(d), "off")                                   # not paired yet
        self.assertEqual(state(d, pairing="starting"), "run")
        self.assertEqual(state(d, pairing="pin"), "need")                   # the code is on the TV
        self.assertEqual(state(d, forgotten=True), "err")                   # the TV forgot this PC
        self.assertEqual(state(d, paired=True), "off")                      # paired, session down
        self.assertEqual(state(d, paired=True, connecting=True), "run")
        self.assertEqual(state(d, paired=True, connected=True), "ok")

    def test_no_remote_no_icon(self):
        self.assertIsNone(state(None))
        self.assertIsNone(state({"ip": "wfd:Room", "name": "Room", "kind": "miracast"}))
        self.assertIsNone(state({"ip": "192.0.2.7", "name": "Speaker", "kind": "dlna"}))
        self.assertIsNone(state({"ip": "192.0.2.8", "name": "Chromecast"}, kind="chromecast"))
        self.assertEqual(state({"ip": "192.0.2.9", "name": "CCwGTV"}, kind="chromecast", paired=True,
                               connected=True), "ok")


if __name__ == "__main__":
    unittest.main()
