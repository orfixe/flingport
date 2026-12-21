# SPDX-License-Identifier: MIT
"""RemoteKeyHook's decision for one key event (Windows: the laptop keyboard drives the TV).
The hook itself is Windows-only; its decision is plain Python and runs everywhere.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_platform as P  # noqa: E402

UP, OK = 0x26, 0x0D


class Event(unittest.TestCase):
    def setUp(self):
        self.got = []
        self.h = P.RemoteKeyHook(lambda vk, shift, rep: self.got.append((vk, rep)))
        self.h.active = True

    def ev(self, vk, down, chord=False):
        return self.h._event(vk, down, lambda: chord, lambda: False)

    def test_press_hold_release(self):
        self.assertTrue(self.ev(UP, True))
        self.assertTrue(self.ev(UP, True))          # Windows' own auto-repeat
        self.assertTrue(self.ev(UP, False))
        self.assertTrue(self.ev(UP, True))
        self.assertEqual(self.got, [(UP, False), (UP, True), (UP, False)])

    def test_a_key_let_go_while_the_hook_was_off_is_a_new_press_next_time(self):
        # OK held, then a text field appears (the hook goes off) and OK comes up: the next OK
        # used to read as a repeat of the old one — and a repeated OK is dropped
        self.assertTrue(self.ev(OK, True))
        self.h.active = False
        self.assertTrue(self.ev(OK, False))         # its down was ours: so is its up
        self.h.active = True
        self.assertTrue(self.ev(OK, True))
        self.assertEqual(self.got, [(OK, False), (OK, False)])

    def test_a_key_let_go_after_the_remote_went_away(self):
        self.assertTrue(self.ev(OK, True))
        self.h.keys = {0x1B}                        # no remote now: only Esc is taken
        self.assertTrue(self.ev(OK, False))
        self.h.keys = set(P.RemoteKeyHook.KEYS)
        self.ev(OK, True)
        self.assertEqual(self.got, [(OK, False), (OK, False)])

    def test_not_taken(self):
        self.assertFalse(self.ev(UP, True, chord=True))    # Ctrl+↑ stays the app's
        self.assertFalse(self.ev(UP, False))
        self.assertFalse(self.ev(0x51, True))              # Q: not a remote key
        self.h.swallow_all = True
        self.assertTrue(self.ev(0x51, True))
        self.assertFalse(self.ev(0xAF, True))              # the laptop's volume key: never
        self.h.active = False
        self.assertFalse(self.ev(UP, True))
        self.assertEqual(self.got, [(0x51, False)])


class RemoteOnlyMode(unittest.TestCase):
    """"Only the remote's keys": the panel leaves the keyboard with the program behind it
    (it used to grab the whole keyboard, so every key was taken anyway)."""
    def panel(self, mode, hook=True):
        from types import SimpleNamespace
        from unittest import mock
        import fling_app as A
        grabbed = []
        f = SimpleNamespace(_kb_mode=lambda: mode, _keyhook=object() if hook else None,
                            isVisible=lambda: True, _view=None, _picking=lambda: False, _editing=lambda: False,
                            _kb_capture=lambda: mode != "off",
                            grabKeyboard=lambda: grabbed.append(True), releaseKeyboard=lambda: None)
        f._keys_stay_behind = lambda: A.Panel._keys_stay_behind(f)
        f._ungrab_keys = lambda: A.Panel._ungrab_keys(f)
        with mock.patch.object(A.P, "IS_WIN", True), mock.patch.object(A.P, "IS_LINUX", False):
            stays = A.Panel._keys_stay_behind(f)
            A.Panel._grab_keys(f)
        return stays, grabbed

    def test_remote_only_does_not_grab(self):
        self.assertEqual(self.panel("remote"), (True, []))

    def test_whole_keyboard_still_grabs(self):
        self.assertEqual(self.panel("all"), (False, [True]))

    def test_without_the_hook_the_panel_keeps_the_keys(self):
        self.assertEqual(self.panel("remote", hook=False), (False, [True]))


if __name__ == "__main__":
    unittest.main()
