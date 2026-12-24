# SPDX-License-Identifier: MIT
"""Mute works whatever is known of the volume level: each kind of TV gets its own mute, a second press takes it off,
and a TV without one says so. No TV and no network: the sessions are stand-ins.
Run: desktop/tests/run-windows.sh test_mute"""
import os
import sys
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tests.test_link_nettv as L  # noqa: E402
from tests.test_tv_switch import TV_A, spin  # noqa: E402

A, SV = L.A, L.SV
VK, ACT = A.VK, A.ACT
CC = {"ip": "192.0.2.50", "name": "Speaker", "model": "Chromecast"}
LG = {"ip": "192.0.2.40", "name": "LG", "model": "OLED", "kind": "webos"}
SAMSUNG = {"ip": "192.0.2.41", "name": "Samsung", "model": "QE55", "kind": "samsung"}
MIRACAST = {"ip": "", "name": "Display", "kind": "miracast"}


class Cast:
    """CastLink as State uses it: a TV with a level of 30, its mute, and how long an answer takes."""
    available = True

    def __init__(self, tells=True):
        self.muted, self.level, self.said, self.tells, self.fail = False, 30, [], tells, False
        self.gate = threading.Event(); self.gate.set()

    def info(self, ip):
        self.gate.wait(5)
        if self.fail:
            raise A.CattError("no answer")
        return {"state": "IDLE", "volume": self.level, **({"muted": self.muted} if self.tells else {})}

    def mute(self, ip, on):
        self.said.append((ip, on)); self.muted = on

    def close(self):
        pass


class Mute(L.HubCase):
    def setUp(self):
        super().setUp()
        self.cast = Cast()
        if A.T is None:
            A.T = A.Theme(A.QApplication.instance(), {})
        p = mock.patch.object(A, "CAST", self.cast); p.start(); self.addCleanup(p.stop)

    def row(self, s):
        r = A.VolumeRow(s)
        r.sync()
        return r

    def press(self, s, r, n):
        r.ic.click()
        self.assertTrue(spin(lambda: len(self.cast.said) == n and s._mute_busy is None), self.cast.said)

    def test_paired_without_a_level(self):
        self.pair(TV_A["ip"])
        s = self.state(TV_A)
        keys = []
        s.atv.key = lambda host, code: keys.append((host, code))
        self.assertIsNone(s.tv_volume)
        r = self.row(s)
        self.assertTrue(r.ic.isEnabled())
        r.ic.click(); r.ic.click()
        self.assertEqual(keys, [(TV_A["ip"], 164)] * 2)             # the TV's key toggles
        self.assertEqual(self.cast.said, [])
        s.tv_volume = {"level": 7, "max": 15, "muted": True}        # the picture is what the TV says, then
        r.sync()
        self.assertEqual((r.icon, r.slider.value()), ("spk_slash", 7))

    def test_adb_alone(self):
        s = self.state(TV_A)
        with mock.patch.object(A.State, "adb_ok", lambda s: True), mock.patch.object(A.State, "_adb_key") as key:
            self.row(s).ic.click()
        self.assertEqual(key.call_args.args, (164,))

    def test_without_a_remote_the_cast_mute(self):
        for tv in (CC, TV_A):
            with self.subTest(tv["name"]):
                self.cast.said.clear(); self.cast.muted = False
                s = self.state(tv)
                s.device = dict(tv)
                r = self.row(s)
                self.press(s, r, 1)
                s.status = self.cast.info(s.ip); r.sync()
                self.assertEqual(r.icon, "spk_slash")
                self.press(s, r, 2)
                self.assertEqual(self.cast.said, [(tv["ip"], True), (tv["ip"], False)])
                self.assertEqual((self.cast.level, self.catt), (30, []))       # no level was sent

    def test_a_quick_second_press_takes_it_off_again(self):
        s = self.state(CC); s.device = dict(CC)
        self.cast.gate.clear()
        s.toggle_tv_mute(); s.toggle_tv_mute()
        self.cast.gate.set()
        self.assertTrue(spin(lambda: len(self.cast.said) == 2 and s._mute_busy is None))
        self.assertFalse(self.cast.muted)

    def test_a_tv_that_does_not_tell_its_mute(self):
        self.cast.tells = False
        s = self.state(CC); s.device = dict(CC)
        r = self.row(s)
        self.press(s, r, 1); self.press(s, r, 2)
        self.assertEqual([on for _ip, on in self.cast.said], [True, False])

    def test_no_answer_is_said_and_not_shown_as_mute(self):
        self.cast.fail = True
        s = self.state(CC); s.device = dict(CC)
        s.toggle_tv_mute()
        self.assertTrue(spin(lambda: s.last_error))
        r = self.row(s)
        self.assertNotEqual(r.icon, "spk_slash")

    def test_another_tv_chosen_meanwhile(self):
        s = self.state(CC); s.device = dict(CC)
        self.cast.gate.clear()
        s.toggle_tv_mute(); s.toggle_tv_mute()
        s.device = dict(TV_A)
        self.cast.gate.set()
        self.assertTrue(spin(lambda: s._mute_busy is None))
        self.assertEqual({ip for ip, _on in self.cast.said}, {CC["ip"]})

    def test_samsung_and_lg(self):
        for tv in (SAMSUNG, LG):
            with self.subTest(tv["kind"]):
                s, h, link = self.hub(tv)
                r = self.row(s)
                r.ic.click(); r.ic.click()
                sent = [x for x in link.sent if x[0] == "key"]
                self.assertEqual(len(sent), 2, link.sent)
                self.assertIn("MUTE" if tv is SAMSUNG else 164, (sent[0][1], str(sent[0][1]).replace("KEY_", "")))
        self.assertEqual(self.cast.said, [])

    def test_the_tv_behind_a_box(self):
        self.pair(TV_A["ip"])
        s, keys, own = self.state(TV_A), [], []
        s.atv.key = lambda host, code: own.append(code)
        with mock.patch.object(s.tva, "takes", lambda: True), mock.patch.object(s.tva, "key", lambda c, *a: keys.append(c) or True):
            r = self.row(s)
            r.ic.click(); r.ic.click()
        self.assertEqual((keys, own), ([164, 164], []))
        with mock.patch.object(s.tva, "takes", lambda: True), mock.patch.object(s.tva, "key", lambda c, *a: False):
            s.toggle_tv_mute()                                      # away: said, and the box isn't muted instead
        self.assertTrue(s.last_error)
        self.assertEqual(own, [])

    def test_a_box_muted_before_its_tv_was_known_is_unmuted_again(self):
        self.pair(TV_A["ip"])
        s, keys, own = self.state(TV_A), [], []
        s.atv.key = lambda host, code: own.append(code)
        s.toggle_tv_mute()
        s.tv_volume = {"level": 15, "max": 15, "muted": True}
        with mock.patch.object(s.tva, "takes", lambda: True), mock.patch.object(s.tva, "key", lambda c, *a: keys.append(c) or True):
            s.toggle_tv_mute()
            self.assertEqual((own, keys), ([164, 164], []))
            s.tv_volume = {"level": 15, "max": 15, "muted": False}
            s.toggle_tv_mute()
        self.assertEqual((own, keys), ([164, 164], [164]))

    def test_none_is_off_with_the_reason(self):
        s = self.state(TV_A)
        s.caps[TV_A["ip"]] = (5555,)                                # no Cast, not paired, no debugging
        s.online[TV_A["ip"]] = True
        r, keys = self.row(s), VK.row(s)
        keys.sync()
        for b in (r.ic, keys.mute):
            self.assertFalse(b.isEnabled())
            self.assertEqual(b.toolTip(), VK.UNPAIRED)
            self.assertEqual(b.accessibleDescription(), VK.UNPAIRED)
        self.pair(TV_A["ip"])
        r.sync(); keys.sync()
        self.assertTrue(r.ic.isEnabled() and keys.mute.isEnabled() and not keys.mute.toolTip())
        s.device = dict(MIRACAST)
        self.assertEqual((VK.mute_way(s), VK.mute_why(s)), ("", SV.NO_KEY))

    def test_every_other_way_in(self):
        """The computer's volume keys, the bridge, the cards and the panel's M do as the icon."""
        s = self.state(CC); s.device = dict(CC); s.online[CC["ip"]] = True
        s.conf["tv_volume_keys"] = True
        rx, n = A.R.controller(s), 0
        self.addCleanup(rx.stop_hotkeys)
        self.assertEqual(rx.volume_keys_live(), "all")
        import fling_widgettv as WT, fling_widgetui as U
        for m in (WT, U):
            if m.F is None:
                m.F = A
        self.assertIn(164, WT.codes(s))
        self.assertEqual(A.CAPS.state(s, "mute"), "unknown")        # its ports aren't known yet; the Cast mute may be there
        s.caps[CC["ip"]] = (8009,)
        self.assertEqual(A.CAPS.state(s, "mute"), "yes")
        link = types.SimpleNamespace(s=s)
        ways = {"hotkey": lambda: rx.hotkey("mute"), "bridge": lambda: ACT.run(A, s, None, {"action": "mute"}),
                "card": lambda: U.AppLink.key(link, "mute"),
                "M": lambda: A.Panel._remote_key(types.SimpleNamespace(state=s, _held_keys={}), "mute")}
        for name, press in ways.items():
            with self.subTest(name):
                n += 1
                press()
                self.assertTrue(spin(lambda: len(self.cast.said) == n and s._mute_busy is None))
        s.device = None
        with self.assertRaises(ACT.Bad):
            ACT.run(A, s, None, {"action": "mute"})


class Link(unittest.TestCase):
    def test_the_tv_has_said_so_before_it_returns(self):
        link, said = A.CastLink(), []
        st = types.SimpleNamespace(volume_muted=False, volume_level=0.3)
        cc = types.SimpleNamespace(status=st)

        def set_(on):
            said.append(on)
            threading.Timer(0.1, lambda: setattr(st, "volume_muted", on)).start()
        cc.set_volume_muted = set_
        link.cc, link.ip = cc, CC["ip"]
        link.info = lambda ip: {}
        link.mute(CC["ip"], True)
        self.assertEqual((said, st.volume_muted, st.volume_level), ([True], True, 0.3))
        with self.assertRaises(A.CattError):
            link.mute("192.0.2.51", True)                           # another TV's link by now


if __name__ == "__main__":
    unittest.main()
