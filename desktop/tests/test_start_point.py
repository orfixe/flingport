# SPDX-License-Identifier: MIT
"""Where a web link starts on the TV (fling_media.start_for): 0 from the browser means "from the
beginning" and beats both ?t= in the link and the place it was left off."""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_app  # noqa: E402,F401  (fling_media takes its helpers from it)
import fling_media as M  # noqa: E402

LINK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=90"
PLAIN = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class StartFor(unittest.TestCase):
    def ask(self, url, start, left_off=None):
        me = mock.Mock()
        me._resume_pos.return_value = left_off
        cls = next(c for c in vars(M).values() if isinstance(c, type) and "start_for" in vars(c))
        with mock.patch.object(M.F, "notify_send"):
            return cls.start_for(me, url, start)

    def test_the_beginning_is_the_beginning(self):
        self.assertIsNone(self.ask(LINK, 0.0, 300))

    def test_the_browsers_position_wins(self):
        self.assertEqual(self.ask(LINK, 200.0, 300), 200.0)

    def test_nothing_said(self):
        self.assertEqual(self.ask(LINK, None, 300), 90)
        self.assertEqual(self.ask(PLAIN, None, 300), 300)


if __name__ == "__main__":
    unittest.main()
