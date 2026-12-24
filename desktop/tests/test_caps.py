# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""fling_caps.state: what each kind of TV can do, and why not when it can't.  From desktop/:
    python3 -m unittest tests.test_caps"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tests.test_tv_switch as T                                    # noqa: E402

import fling_caps as C                                              # noqa: E402
import fling_widgettv as WT                                         # noqa: E402

A = T.A
IP = "192.0.2.10"


def setUpModule():
    if WT.F is None:
        WT.F = A


def said(s, tv=None):
    return {op: C.state(s, op, tv) for op in C.OPS}


class Caps(T.Base):
    def tv(self, kind=None, model="Demo A", on=True, ports=(), **more):
        d = {"ip": IP, "name": "Living room", "model": model, **({"kind": kind} if kind else {}), **more}
        s = self.state(d)
        s.device = d
        s.online[IP], s.caps[IP] = on, ports
        return s

    def expect(self, s, **want):
        got = said(s)
        self.assertEqual({k: got[k] for k in want}, want)

    # ---- Android TV and Chromecast
    def test_android_paired(self):
        self.pair(IP)
        s = self.tv(ports=(6466, 8009))
        self.expect(s, remote="yes", apps="yes", volstep="yes", mute="yes", inputs="yes", channels="unknown",
                    off="yes", sleep="yes", settings="yes", media="yes", cast="yes", adb="ask")

    def test_android_not_paired_still_casts(self):
        s = self.tv(ports=(6466, 8009))
        self.expect(s, remote="ask", apps="ask", off="ask", settings="ask", cast="yes", volume="yes", media="yes")

    def test_android_out_of_reach(self):
        self.pair(IP)
        s = self.tv(on=False)
        self.expect(s, remote="down", cast="down", off="down", on="down")
        s.conf["macs"] = {IP: "02:00:00:00:00:01"}
        self.expect(s, on="yes")

    def test_a_remote_that_reconnects_does_not_stop_casting(self):
        self.pair(IP)
        s = self.tv(ports=(6466, 8009))
        s.atv.retrying = lambda ip: True
        self.expect(s, remote="down", cast="yes", media="yes", volume="yes")

    def test_a_box_has_no_inputs(self):
        self.pair(IP)
        self.expect(self.tv(model="Mi TV Stick", ports=(6466,)), inputs="no", channels="no", remote="yes", cast="no")

    def test_chromecast_without_a_remote(self):
        s = self.tv(model="Chromecast Ultra", ports=(8008, 8009))
        self.expect(s, remote="no", apps="no", inputs="no", off="no", sleep="no", settings="no", adb="no",
                    cast="yes", media="yes", volume="yes")

    def test_not_probed_yet(self):
        self.expect(self.tv(on=None, model="X1"), remote="unknown", cast="unknown", off="unknown", adb="unknown")

    def test_debugging_alone(self):
        s = self.tv(ports=(5555,))
        A._ADB_HELD.add(IP)
        self.addCleanup(A._ADB_HELD.discard, IP)
        self.addCleanup(A._ADB_HOST.pop, IP, None)
        with mock.patch.object(A.P, "adb_available", lambda *a: True):
            for st, adb, remote in (("device", "yes", "yes"), ("unauthorized", "ask", "ask")):
                A._ADB_HOST[IP] = (st, 1e18)
                self.expect(s, adb=adb, remote=remote)

    # ---- the others
    def net(self, kind, link, **kw):
        s = self.tv(kind, **kw)
        r = s.sv.remote
        r.state = link
        return s

    def test_other_makes_when_linked(self):
        yes = dict(remote="yes", volstep="yes", mute="yes", adb="no")
        for kind, want in {
                "samsung": dict(yes, apps="yes", volume="yes", inputs="yes", settings="yes", off="yes", cast="yes"),
                "webos": dict(yes, apps="yes", volume="yes", inputs="yes", settings="yes", off="yes", cast="yes"),
                "roku": dict(yes, apps="yes", volume="no", inputs="no", settings="no", off="yes", on="yes"),
                "philips": dict(yes, apps="no", volume="yes", inputs="yes", settings="no", off="yes", cast="no"),
                "viera": dict(yes, apps="no", inputs="yes", settings="yes", off="yes", on="no", cast="yes"),
                "dlna": dict(remote="yes", apps="no", inputs="no", channels="no", settings="no", off="no",
                             sleep="no", media="yes", cast="yes", adb="unknown")}.items():
            with self.subTest(kind):
                self.expect(self.net(kind, "ready"), **want)

    def test_a_panasonic_that_wants_a_code_keeps_its_volume(self):
        self.expect(self.net("viera", "ready", locked=True), remote="no", inputs="no", settings="no", off="no",
                    volstep="yes", mute="yes", cast="yes")

    def test_a_roku_whose_setting_takes_no_keys(self):
        self.expect(self.net("roku", "ready", limited=True), remote="ask", off="ask", volstep="ask", apps="yes")

    def test_a_tv_that_cannot_tell_whether_it_is_on_has_no_sleep_timer(self):
        self.expect(self.net("philips", "ready", api=1), off="no", sleep="no", volstep="yes")
        self.expect(self.net("philips", "ready", api=6), off="yes", sleep="yes")
        with mock.patch.dict(A.SV.SAYS_POWER, {IP: False}):
            self.expect(self.net("samsung", "ready"), off="yes", sleep="yes")      # taken for on when it answers

    def test_a_chromecast_is_not_asked_to_pair(self):
        s = self.tv(model="Chromecast Ultra", ports=(8008, 8009))
        s._say_unpaired()
        self.assertEqual(s.last_error, A.SV.NO_KEY)

    def test_not_let_in(self):
        s = self.net("samsung", "denied")
        self.expect(s, remote="ask", off="ask", cast="yes", inputs="ask", adb="no")
        self.expect(self.net("roku", "denied"), remote="ask", inputs="no")

    def test_no_answer(self):
        self.expect(self.net("roku", "error", on=False), remote="down", inputs="no", cast="down")
        self.expect(self.net("webos", "error", on=True), remote="ask")          # never let in

    def test_miracast_only_mirrors(self):
        s = self.tv("miracast")
        self.assertEqual(set(said(s).values()), {"no"})

    # ---- the contract
    def test_another_tv_than_the_chosen(self):
        self.pair(IP)
        s = self.tv(ports=(6466, 8009))
        other = {"ip": "192.0.2.77", "name": "Bedroom", "model": "Chromecast"}
        s.online[other["ip"]], s.caps[other["ip"]] = True, (8009,)
        self.assertEqual((C.state(s, "remote", other), C.state(s, "cast", other)), ("no", "yes"))
        self.assertEqual(C.state(s, "remote"), "yes")

    def test_never_raises_and_knows_only_five_words(self):
        s = self.tv()
        s.device = None
        self.assertEqual(set(said(s).values()), {"no"})
        for st in (None, object(), SimpleNamespace(device={"ip": IP}), SimpleNamespace(device={})):
            self.assertLessEqual(set(said(st).values()), {"unknown", "no"})
        self.assertEqual(C.state(self.tv(), "teleport"), "unknown")


if __name__ == "__main__":
    unittest.main()
