# SPDX-License-Identifier: MIT
"""Reachability policies. Runs on plain Python without Qt or a network."""
import os
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_probes as P


class ProbeBatch(unittest.TestCase):
    def test_one_worker(self):
        with patch.object(P, "ThreadPoolExecutor", side_effect=AssertionError):
            self.assertEqual(P.run_batch([], lambda d: 1), {})
            self.assertEqual(P.run_batch([{"ip": "a"}], lambda d: threading.get_ident()),
                             {"a": threading.get_ident()})

    def test_concurrent_results_keep_their_addresses(self):
        ready = threading.Barrier(2, timeout=5)

        def probe(device):
            ready.wait()
            return device["ip"].upper()
        self.assertEqual(P.run_batch([{"ip": "a"}, {"ip": "b"}], probe), {"a": "A", "b": "B"})

    def test_change_during_probe(self):
        original = {"ip": "a", "port": 123}
        selected = {"ip": "b"}
        devices = P.snapshot([original], selected)
        original.update(ip="c", port=456)
        selected["ip"] = "d"
        self.assertEqual(devices, [{"ip": "a", "port": 123}, {"ip": "b"}])

    def test_chosen_only_once(self):
        self.assertEqual(P.snapshot([{"ip": "a"}], {"ip": "a"}), [{"ip": "a"}])

    def test_port_priority(self):
        self.assertEqual(P.prefer_port(2, (1, 2, 3)), (2, 1, 3))
        self.assertEqual(P.prefer_port(4, (1, 2)), (4, 1, 2))

    def test_error_reaches_background_handler(self):
        def probe(_):
            raise OSError("offline")
        for devices in [[{"ip": "a"}], [{"ip": "a"}, {"ip": "b"}]]:
            with self.assertRaises(OSError):
                P.run_batch(devices, probe)

    def test_wake_grace_suppresses_misses_only(self):
        links = {"a": (True, 0), "b": (False, 2)}
        results = {"a": (False, ()), "b": (True, (8009,))}
        self.assertEqual(P.apply_results(links, results, True),
                         ({"b": True}, {"b": True}, {"b": (8009,)}))
        self.assertEqual(links, {"a": (True, 0), "b": (True, 0)})

    def test_misses_are_independent(self):
        links = {"a": (True, 0), "b": (True, 0)}
        results = {"a": (False, ()), "b": (None, ())}
        self.assertEqual(P.apply_results(links, results, False)[0], {"a": True, "b": None})
        self.assertTrue(P.link_unsure(*links["a"]))
        self.assertEqual(P.apply_results(links, results, False)[1], {"a": False, "b": None})
        self.assertEqual(P.apply_results(links, results, False)[1], {"a": None, "b": None})
        self.assertEqual(links["b"], (True, 0))

    def test_summary_excludes_stale_and_errors(self):
        self.assertEqual(P.summary([(42, "ok"), (500, "error"), (800, "stale")]),
                         dict(checks=3, errors=1, stale=1, p95_ms=42))
