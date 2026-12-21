# SPDX-License-Identifier: MIT
"""LIVE status must not show \"0 ms\" for a successful sub-millisecond ping."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_live as LV  # noqa: E402


class LiveRttFmt(unittest.TestCase):
    def test_sub_ms_is_lt_one(self):
        self.assertEqual(LV.format_rtt_ms(0, "мс"), "<1 мс")
        self.assertEqual(LV.format_rtt_ms(0.0, "ms"), "<1 ms")
        self.assertEqual(LV.format_rtt_ms(0.49, "мс"), "<1 мс")

    def test_whole_ms(self):
        self.assertEqual(LV.format_rtt_ms(1, "мс"), "1 мс")
        self.assertEqual(LV.format_rtt_ms(12.6, "ms"), "13 ms")


if __name__ == "__main__":
    unittest.main()
