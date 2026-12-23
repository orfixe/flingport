# SPDX-License-Identifier: MIT
"""Android TV remote: a press while the session waits to retry its connect (the TV restarted,
up to 12 s) is not sent late — and not dropped without a word either.
No TV and no network: the remote session is a stand-in.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
import unittest.mock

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


class StalePress(Base):
    def test_a_press_that_waited_too_long_for_the_session_is_dropped(self):
        self.pair(IP)
        s = self.state()
        with unittest.mock.patch.object(A.ATV, "STALE_PRESS", -1.0):
            s.tv_key(19)
            r = self.up(s, IP)
            spin(lambda: False, 0.1)
        self.assertEqual(r.keys, [])

    def test_a_press_on_a_silent_tv_is_answered(self):
        """The TV takes the connection and says nothing: the handshake may wait a minute."""
        self.pair(IP)
        self.how[IP] = "silent"
        s = self.state()
        with unittest.mock.patch.object(A.ATV, "STALE_PRESS", 0.2):
            s.tv_key(19)
            self.assertTrue(spin(lambda: s.last_error == A.ATV.UNANSWERED))

    def test_a_fresh_press_goes(self):
        self.pair(IP)
        s = self.state()
        s.tv_key(19)
        r = self.up(s, IP)
        self.assertTrue(spin(lambda: r.keys == [19]))


if __name__ == "__main__":
    unittest.main()
