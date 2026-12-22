# SPDX-License-Identifier: MIT
"""The panel stays when "Stay open when I click elsewhere" is on; LIVE moves the TV's cursor only
while its picture is under the pointer.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as F  # noqa: E402
import fling_platform as P  # noqa: E402


class _Watch:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


def _panel(conf):
    p = types.SimpleNamespace(state=types.SimpleNamespace(conf=conf), _watch=_Watch(), _fg0=1, hidden=False)
    p.isVisible = lambda: True
    p.tray_missing = lambda: False
    p.hide = lambda: setattr(p, "hidden", True)
    return p


class StayOpen(unittest.TestCase):
    def test_a_click_elsewhere_hides_the_panel(self):
        p = _panel({})
        with mock.patch.object(F.WD, "active", return_value=False), \
                mock.patch.object(P, "outside_click", return_value=True), \
                mock.patch.object(P, "foreground_foreign", return_value=False):
            F.Panel._watch_tick(p)
        self.assertTrue(p.hidden)

    def test_with_the_setting_it_stays(self):
        p = _panel({"stay_open": True})
        with mock.patch.object(F.WD, "active", return_value=False), \
                mock.patch.object(P, "outside_click", return_value=True), \
                mock.patch.object(P, "foreground_foreign", return_value=True):
            F.Panel._watch_tick(p)
        self.assertFalse(p.hidden)
        self.assertFalse(p._watch.stopped)        # the setting can be turned off while it is open

    def test_linux_another_program_active(self):
        p = _panel({"stay_open": True})
        with mock.patch.object(F.QApplication, "activeWindow", return_value=None):
            F.Panel._hide_if_away(p)
        self.assertFalse(p.hidden)


class _Feed:
    sock = object()

    def __init__(self):
        self.calls = []

    def move(self, x, y):
        self.calls.append(("move", round(x, 2), round(y, 2)))

    def hide(self):
        self.calls.append(("hide",))


def _live(minimized=False):
    host = types.SimpleNamespace(width=lambda: 100, height=lambda: 50,
                                 mapFromGlobal=lambda pt: types.SimpleNamespace(x=lambda: 50, y=lambda: 25))
    w = types.SimpleNamespace(_feed=_Feed(), host=host, container=77)
    w.isVisible = lambda: True
    w.isMinimized = lambda: minimized
    w.winId = lambda: 55
    w._cursor_off = lambda: None
    return w


class LiveCursor(unittest.TestCase):
    def test_follows_the_pointer_over_the_picture(self):
        w = _live()
        with mock.patch.object(P, "cursor_over", return_value=True) as over:
            F.LiveWindow._feed_tick(w)
        self.assertEqual(w._feed.calls, [("move", 0.5, 0.5)])
        self.assertEqual(tuple(over.call_args[0][0]), (55, 77))   # LIVE's window and scrcpy's

    def test_another_window_lies_over_it(self):
        w = _live()
        with mock.patch.object(P, "cursor_over", return_value=False):
            F.LiveWindow._feed_tick(w)
        self.assertEqual(w._feed.calls, [("hide",)])

    def test_minimised(self):
        w = _live(minimized=True)
        with mock.patch.object(P, "cursor_over", return_value=True):
            F.LiveWindow._feed_tick(w)
        self.assertEqual(w._feed.calls, [("hide",)])

    @unittest.skipUnless(P.IS_WIN, "Windows")
    def test_cursor_over_knows_a_foreign_window(self):
        self.assertFalse(P.cursor_over(()))       # nothing of ours: never "over"
        self.assertFalse(P.cursor_over((0, None)))


if __name__ == "__main__":
    unittest.main()
