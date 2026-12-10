# SPDX-License-Identifier: MIT
"""What the panel shows follows what is known about the TV, and one lost packet changes nothing.
No TV and no network: probes, ADB and the remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, Base, TV_A, TV_B, spin  # noqa: E402,F401

import fling_app as A  # noqa: E402
import fling_remote as R  # noqa: E402

CHECK_ONLINE = A.State.check_online
A_IP, B_IP = TV_A["ip"], TV_B["ip"]


class Link(Base):
    """State.check_online with scripted probes: [(TV A answers, TV B answers), …]."""
    def setUp(self):
        super().setUp()
        self.s = self.state()
        self.s.bg = lambda fn, done=None: done(fn(), None)
        self.timers = []
        self.now = {}
        for target, name, value in (
                (A.State, "_probe", staticmethod(lambda d, seen: (self.now[d["ip"]], (8009,) if self.now[d["ip"]] else ()))),
                (A.QTimer, "singleShot", staticmethod(lambda ms, f: self.timers.append(ms)))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def check(self, a, b=True):
        self.now = {A_IP: a, B_IP: b}
        CHECK_ONLINE(self.s, force=True)
        return self.s.online.get(A_IP)

    def test_one_failed_check_keeps_the_dot(self):
        self.assertEqual([self.check(x) for x in (True, False, True, False, True)], [True] * 5)
        self.assertEqual(self.told, [])
        self.assertIsNone(self.s.suggest)

    def test_two_failed_checks_show_it_and_tell_once(self):
        self.assertEqual([self.check(x) for x in (True, False, False, False)], [True, True, False, False])
        self.assertEqual(len(self.told), 1)
        self.assertEqual(self.s.suggest["ip"], B_IP)             # offered with the red dot, not later
        self.assertIs(self.check(True), True)
        self.assertEqual(len(self.told), 2)
        self.assertIsNone(self.s.suggest)

    def test_tv_off_at_start_is_unknown_then_off(self):
        self.assertEqual([self.check(x) for x in (False, False)], [None, False])
        self.assertEqual(self.told, [])

    def test_first_failed_check_asks_again_soon(self):
        self.check(True)
        self.assertEqual(self.timers, [])
        self.check(False)
        self.assertEqual(self.timers, [A.RECHECK_MS])
        self.check(False)
        self.assertEqual(self.timers, [A.RECHECK_MS])             # decided: back to the usual pace

    def test_another_tv_failing_is_not_told(self):
        for b in (True, False, False):
            self.check(True, b)
        self.assertIs(self.s.online[B_IP], False)
        self.assertEqual(self.told, [])
        self.assertEqual(self.timers, [])

    def test_woken_tv_is_online_at_once(self):
        for x in (True, False, False):
            self.check(x)
        self.s.mark_online(A_IP)
        self.assertIs(self.s.online[A_IP], True)
        self.assertIs(self.check(False), True)                    # and one failed check is one again


class Probe(unittest.TestCase):
    def test_silence_is_asked_twice_an_answer_once(self):
        calls = []

        def once(d, seen):
            calls.append(d["ip"])
            return self.answers.pop(0)
        with mock.patch.object(A.State, "_probe_once", staticmethod(once)):
            self.answers = [(False, ()), (True, (8009,))]
            self.assertEqual(A.State._probe(TV_A, {}), (True, (8009,)))
            self.answers = [(True, (6466,))]
            self.assertEqual(A.State._probe(TV_A, {}), (True, (6466,)))
            self.answers = [(None, ())]
            self.assertEqual(A.State._probe(TV_A, {}), (None, ()))
        self.assertEqual(len(calls), 4)

    def test_link_unsure(self):
        self.assertTrue(A.link_unsure(True, 1))
        self.assertTrue(A.link_unsure(None, 1))
        self.assertFalse(A.link_unsure(True, 0))
        self.assertFalse(A.link_unsure(False, 1))
        self.assertFalse(A.link_unsure(False, 3))


if __name__ == "__main__":
    unittest.main()
