# SPDX-License-Identifier: MIT
"""Keys over ADB keep their order: while presses sent as `input keyevent` (slow) are still on
their way, a press doesn't overtake them through the fast scrcpy session that just came up.
No TV: the session and adb are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as A  # noqa: E402

IP = "192.0.2.10"


class FakeFk:
    def __init__(self, ready):
        self.ready, self.fast, self.started = ready, [], 0

    def press(self, code):
        if self.ready:
            self.fast.append(code)
        return self.ready

    def start(self):
        self.started += 1


class Order(unittest.TestCase):
    def setUp(self):
        self.slow = []
        self.fk = FakeFk(ready=False)
        self.s = types.SimpleNamespace(ip=IP, _fastkeys_for=lambda ip: self.fk,
                                       _adb_key_slow=lambda ip, c: self.slow.append(c) or self._queue(1))
        self.s._adb_queued = 0

    def _queue(self, n):
        self.s._adb_queued += n

    def press(self, code):
        A.State._adb_key(self.s, code)

    def test_a_press_doesnt_overtake_the_slow_ones(self):
        self.press(20)                            # the session isn't up: ↓ goes the slow way
        self.fk.ready = True                      # … and the session is up a moment later
        self.press(23)                            # OK: behind ↓, not before it
        self.assertEqual((self.slow, self.fk.fast), ([20, 23], []))
        self.assertEqual(self.fk.started, 1)
        self.s._adb_queued = 0                    # the slow ones have landed
        self.press(19)
        self.assertEqual((self.slow, self.fk.fast), ([20, 23], [19]))

    def test_fast_when_nothing_waits(self):
        self.fk.ready = True
        self.press(19)
        self.press(20)
        self.assertEqual((self.slow, self.fk.fast), ([], [19, 20]))


if __name__ == "__main__":
    unittest.main()
