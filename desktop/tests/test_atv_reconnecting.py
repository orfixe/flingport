# SPDX-License-Identifier: MIT
"""Android TV remote: a press while the session waits to retry its connect (the TV restarted,
up to 12 s) is not sent late — and not dropped without a word either.
No TV and no network: the remote session is a stand-in.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import Base, TV_A, spin  # noqa: E402

import fling_app as A  # noqa: E402

IP = TV_A["ip"]


class Reconnecting(Base):
    def test_a_press_while_retrying_says_so_and_the_line_goes_once_back(self):
        self.pair(IP)
        s = self.state()
        s.atv._retrying = IP                       # the connect sleeps between two tries
        s.tv_key(19)
        self.assertTrue(spin(lambda: s.last_error == A.ATV.RECONNECTING))
        spin(lambda: False, 0.1)
        self.assertEqual(self.made, [])            # nothing queued to land 12 s late
        s.atv._retrying = None
        s.atv.connect(IP)
        r = self.up(s, IP)
        self.assertTrue(spin(lambda: s.last_error is None))
        self.assertEqual(r.keys, [])               # the dropped press is not sent after all

    def test_typing_while_retrying_says_so(self):
        self.pair(IP)
        s = self.state()
        s.atv._retrying = IP
        s.tv_typed("abc")
        self.assertTrue(spin(lambda: s.last_error == A.ATV.RECONNECTING))


if __name__ == "__main__":
    unittest.main()
