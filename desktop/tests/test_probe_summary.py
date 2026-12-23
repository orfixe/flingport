# SPDX-License-Identifier: MIT
"""Statistics of complete discovery batches, independent of the number of TVs."""
import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_app as app


class ProbeSummary(unittest.TestCase):
    def setUp(self):
        self.state = types.SimpleNamespace()
        self.state.probe_summary = lambda: app.State.probe_summary(self.state)

    def sample(self, ms, status="ok"):
        with patch.object(app, "time", types.SimpleNamespace(monotonic=lambda: ms / 1000)):
            app.State._record_probe(self.state, 0, status)

    def test_empty(self):
        self.assertEqual(self.state.probe_summary(), dict(checks=0, errors=0, stale=0, p95_ms=None))

    def test_rolling_limit_and_nearest_rank(self):
        for i in range(1, 101):
            self.sample(i)
        self.assertEqual(self.state.probe_summary(), dict(checks=60, errors=0, stale=0, p95_ms=97))

    def test_excludes_interrupted_checks(self):
        with patch("builtins.print") as log:
            self.sample(40)
            self.sample(9000, "stale")
            self.sample(6000, "error")
            self.assertEqual(log.call_count, 2)
        self.assertEqual(self.state.probe_summary(), dict(checks=3, errors=1, stale=1, p95_ms=40))

    def test_slow_check_logs_once(self):
        with patch("builtins.print") as log:
            self.sample(4999)
            self.sample(5000)
            log.assert_called_once()
            self.assertIn("5000 ms", log.call_args.args[0])
