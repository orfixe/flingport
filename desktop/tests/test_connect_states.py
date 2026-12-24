# SPDX-License-Identifier: MIT
"""Connecting to a TV always ends: accepted, refused, a code, no answer, tried again, the computer slept,
the window closed, A -> B -> A. A late answer changes nothing, and with motion off nothing waits for a
frame. No TV and no network: stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import asyncio
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as MO  # noqa: E402
import test_tv_switch as TS  # noqa: E402
from test_tv_switch import TV_A, TV_B, spin  # noqa: E402

A = TS.A
A_IP, B_IP = TV_A["ip"], TV_B["ip"]


class Proto:
    """The library's pairing connection: `on_con_lost` is done when the TV closes it."""
    def __init__(self, loop):
        self.on_con_lost = loop.create_future()


class Base(TS.Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, A.ATV, "CONNECT_S", A.ATV.CONNECT_S)

    def on_loop(self, s, fn):
        s.atv.loop.call_soon_threadsafe(fn)

    def pin(self, s):
        s.start_pairing()
        self.assertTrue(spin(lambda: s.tv_pairing == "pin"), s.tv_pairing)
        return self.made[-1]


class Pairing(Base):
    def test_success(self):
        s = self.state()
        self.pin(s).gate.set()
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.tv_paired and s.tv_pairing == "idle" and s.remote_link() == "ok"))

    def test_a_silent_tv_is_given_up(self):
        A.ATV.CONNECT_S = 0.3
        self.how[A_IP] = "silent"
        s = self.state()
        s.start_pairing()
        self.assertTrue(spin(lambda: s.tv_pairing == "failed", 2), s.tv_pairing)
        self.assertIn("не ответил", s.tv_pairing_msg)
        self.how[A_IP] = "ok"                                   # and it can be tried again
        self.pin(s)

    def test_a_tv_that_never_says_whether_the_code_was_right(self):
        A.ATV.CONNECT_S = 0.3
        s = self.state()
        self.pin(s)
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.tv_pairing == "failed", 2), s.tv_pairing)

    def test_a_wrong_code(self):
        s = self.state()
        r = self.pin(s)

        async def no(pin):
            raise TS.InvalidAuth("hash")
        r.async_finish_pairing = no
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.tv_pairing == "failed"))
        self.assertEqual(s.tv_pairing_msg, A.ATV.WRONG_CODE)

    def test_cancel_while_it_starts(self):
        gate = []
        slow = lambda ip: gate.append(1) or time.sleep(0.4) or ""
        s = self.state()
        with mock.patch.object(A.KA, "neighbour_mac", slow):
            s.start_pairing()
            self.assertTrue(spin(lambda: gate and s.tv_pairing == "starting"))
            s.atv.cancel_pairing()
            self.assertTrue(spin(lambda: s.tv_pairing == "idle", 1), s.tv_pairing)
            spin(lambda: False, 0.6)
        self.assertEqual((s.tv_pairing, self.made), ("idle", []))    # no code comes up on the TV afterwards

    def test_the_code_is_sent_once(self):
        s = self.state()
        r, sent, said = self.pin(s), [], []
        s.atv.pairing.connect(lambda st, _m: said.append(st))

        async def once(pin):
            sent.append(pin)
            await asyncio.sleep(0.1)
            if len(sent) > 1:
                raise type("ConnectionClosed", (Exception,), {})()
        r.async_finish_pairing = once
        s.atv.finish_pairing("A1B2C3")                          # the sixth letter, and Enter
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.tv_paired))
        spin(lambda: False, 0.3)
        self.assertEqual((sent, said), (["A1B2C3"], ["verifying", "idle"]))

    def test_the_code_after_cancel_is_not_an_error(self):
        s = self.state()
        self.pin(s)
        s.atv.cancel_pairing()
        s.atv.finish_pairing("A1B2C3")
        spin(lambda: False, 0.2)
        self.assertEqual((s.tv_pairing, s.tv_pairing_msg), ("idle", ""))

    def test_the_tv_closed_the_code(self):
        s, real = self.state(), TS.FakeRemote.async_start_pairing

        async def start(r):
            r._pairing_message_protocol = Proto(asyncio.get_running_loop())
            await real(r)
        with mock.patch.object(TS.FakeRemote, "async_start_pairing", start):
            r = self.pin(s)
        self.on_loop(s, lambda: r._pairing_message_protocol.on_con_lost.set_result(None))
        self.assertTrue(spin(lambda: s.tv_pairing == "failed", 1), s.tv_pairing)
        self.assertEqual(s.tv_pairing_msg, A.ATV.CODE_GONE)

    def test_a_code_nobody_types_is_given_up(self):
        with mock.patch.object(A.ATV, "PIN_S", 0.2, create=True):
            s = self.state()
            self.pin(s)
            self.assertTrue(spin(lambda: s.tv_pairing == "failed", 1), s.tv_pairing)

    def test_the_computer_slept(self):
        s = self.state()
        self.pin(s)
        s._woke()
        self.assertTrue(spin(lambda: s.tv_pairing == "failed", 1), s.tv_pairing)

    def test_a_quiet_connect_does_not_take_the_code_away(self):
        """Paired anew: every 20 s check_online asks for the dropped session of a paired TV."""
        self.pair(A_IP)
        s = self.state()
        r = self.pin(s)
        s.atv.connect(A_IP)
        s.atv.key(A_IP, 19)
        spin(lambda: False, 0.2)
        self.assertEqual((r.closed, len(self.made)), (False, 1))
        r.gate.set()
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.remote_link() == "ok"))

    def test_cancel_brings_the_old_link_back(self):
        self.pair(A_IP)
        s = self.state()
        self.pin(s)
        s.atv.cancel_pairing()
        self.assertTrue(spin(lambda: s.remote_link() == "ok"))

    def test_a_b_a_shows_no_code_nobody_asked_for(self):
        self.how[A_IP] = "silent"
        s = self.state()
        s.start_pairing()
        self.assertTrue(spin(lambda: s.tv_pairing == "starting" and self.made))
        r, said = self.made[0], []
        s.select_device(dict(TV_B))
        s.select_device(dict(TV_A))
        s.atv.pairing.connect(lambda st, _m: said.append(st))
        self.on_loop(s, r.gate.set)
        spin(lambda: False, 0.3)
        self.assertEqual((s.tv_pairing, said, r.closed), ("idle", [], True))

    def test_a_b_a_before_the_tv_was_even_asked(self):
        gate = []
        s = self.state()
        with mock.patch.object(A.KA, "neighbour_mac", lambda ip: gate.append(1) or time.sleep(0.3) or ""):
            s.start_pairing()
            self.assertTrue(spin(lambda: gate))
            s.select_device(dict(TV_B))
            s.select_device(dict(TV_A))
            spin(lambda: False, 0.6)
        self.assertEqual((s.tv_pairing, self.made), ("idle", []))


class Link(Base):
    def test_a_b_a_an_event_of_the_first_visit(self):
        self.pair(A_IP, B_IP)
        s = self.state()
        s.atv.connect(A_IP)
        r = self.up(s, A_IP)
        self.on_loop(s, lambda: r.cb["volume_info"]({"level": 9, "max": 15, "muted": False}))
        time.sleep(0.1)                                        # emitted, waiting in the Qt queue
        s.select_device(dict(TV_B))
        s.select_device(dict(TV_A))
        seen = []
        s.atv.volume.connect(seen.append)
        self.up(s, A_IP)
        self.assertEqual(seen, [])

    def test_connecting_is_shown_and_ends(self):
        A.ATV.CONNECT_S = 0.4
        self.pair(A_IP)
        self.how[A_IP] = "silent"
        s = self.state()
        links = []
        s.changed.connect(lambda: links.append(s.remote_link()))
        s.atv.connect(A_IP)
        self.assertTrue(spin(lambda: "run" in links, 0.3), links)
        self.assertTrue(spin(lambda: links[-1] == "off", 2), links)     # said by itself, not at the next refresh
        self.assertIsNone(s.last_error)                        # nobody pressed anything

    def test_a_silent_tv_lets_the_next_press_try(self):
        A.ATV.CONNECT_S = 0.3
        self.pair(A_IP)
        self.how[A_IP] = "silent"
        s = self.state()
        s.atv.connect(A_IP)
        self.assertTrue(spin(lambda: self.made))
        self.how[A_IP] = "ok"
        s.atv.key(A_IP, 19)
        self.assertTrue(spin(lambda: len(self.made) > 1 and self.made[-1].keys == [19], 2))


class Typed(Base):
    """A TV added by its address answers up to 4 s later."""
    def add(self, s, then):
        d = {"ip": "192.0.2.77", "name": "Typed", "model": "", "kind": "roku"}

        def look(ip, faked=None):
            time.sleep(0.3)
            return dict(d)
        with mock.patch.object(A.SV, "look", look), mock.patch.object(A.SV.NT, "tunnelled", lambda ip: False), \
                mock.patch.object(A.SV.NT, "local_ipv4", lambda: []), mock.patch.object(A.SV.NT, "_open", lambda *a: False), \
                mock.patch.object(A.SV.NT, "http", side_effect=OSError), mock.patch.object(A.SV.NT, "fakes_connects", lambda ip: False), \
                mock.patch.object(A.SV.NT, "talks_back", lambda *a, **k: False), mock.patch.object(A.SV.Hub, "select", lambda *a: None):
            s.add_device_ip(d["ip"])
            then()
            self.assertTrue(spin(lambda: any(x["ip"] == d["ip"] for x in s.devices)))
            spin(lambda: False, 0.1)
        return d

    def test_it_is_chosen(self):
        s = self.state()
        d = self.add(s, lambda: None)
        self.assertEqual(s.ip, d["ip"])

    def test_not_after_another_tv_was_picked(self):
        s = self.state()
        self.add(s, lambda: s.select_device(dict(TV_B)))
        self.assertEqual(s.ip, B_IP)

    def test_chosen_over_one_flingport_took_by_itself(self):
        s = self.state(None)
        s._no_tv = False
        d = self.add(s, s._choose)
        self.assertEqual(s.ip, d["ip"])


class Setup(Base):
    def setUp(self):
        super().setUp()
        for target, name, value in ((A.P, "adb_available", lambda *a: True), (A, "adb_mdns", lambda *a: {}),
                                    (A.State, "adb_ok", lambda s: False), (A, "adb_why", lambda ip: None),
                                    (A, "T", A.Theme(TS.APP, {}))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.answer, self.delay = "offline", 0.3

        def adb_state(ip, force=False, port=None):
            time.sleep(self.delay)
            return self.answer
        p = mock.patch.object(A, "adb_state", adb_state)
        p.start()
        self.addCleanup(p.stop)

    def window(self):
        s = self.state()
        w = A.SetupWindow(s)
        self.addCleanup(w.close)
        w.show()
        return s, w

    def test_a_b_a_the_first_answer_is_dropped(self):
        s, w = self.window()
        self.answer = "unauthorized"
        w.adb_connect()
        self.assertEqual(w._adb_phase, "run")
        s.select_device(dict(TV_B))
        s.select_device(dict(TV_A))
        spin(lambda: False, 0.5)
        self.assertEqual(w._adb_phase, "idle")

    def test_closed_meanwhile_and_another_tv_tried(self):
        s, w = self.window()
        w.adb_connect()
        w.hide()
        s.select_device(dict(TV_B))
        s.select_device(dict(TV_A))
        spin(lambda: False, 0.5)
        w.show()
        self.assertNotEqual(w._adb_phase, "run")

    def test_opened_again_it_goes_on_waiting_for_the_tv(self):
        s, w = self.window()
        self.answer = "unauthorized"
        w.adb_connect()
        self.assertTrue(spin(lambda: w._adb_phase == "allow"))
        w.hide()
        w._adb_tick()
        self.assertFalse(w._adb_watch.isActive())
        w.show()
        self.assertTrue(w._adb_watch.isActive())

    def test_waiting_for_allow_ends(self):
        s, w = self.window()
        self.answer = "unauthorized"
        w.adb_connect()
        self.assertTrue(spin(lambda: w._adb_phase == "allow"))
        w._adb_until = 0
        w._adb_tick()
        self.assertEqual(w._adb_phase, "fail")


class Panel(MO.PanelTest):
    def test_cancel_is_there_from_the_first_moment(self):
        s, p = self.panel.state, self.panel
        s.device = {"name": "Demo", "ip": "192.0.2.20", "kind": "androidtv"}
        s.catt_ok = True
        for st in ("starting", "pin", "verifying"):
            s.tv_pairing = st
            p.sync()
            x = p.r_starting_x if st == "starting" else p.pin_cancel
            self.assertTrue(x.isVisibleTo(p) and x.isEnabled(), st)

    def test_the_last_tvs_refusal_is_not_the_next_ones(self):
        s, p = self.panel.state, self.panel
        s.catt_ok = True
        s.device = {"name": "One", "ip": "192.0.2.20", "kind": "androidtv"}
        p.sync()
        p.adb_badge.set_state("err", "no")
        p.sync()
        self.assertEqual(p.adb_badge._state, "err")
        s.device = {"name": "Two", "ip": "192.0.2.21", "kind": "androidtv"}
        p.sync()
        self.assertEqual(p.adb_badge._state, "off")


if __name__ == "__main__":
    unittest.main()
