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
        self.assertFalse(self.ev(0x52, True))              # R: not a remote key
        self.h.swallow_all = True
        self.assertTrue(self.ev(0x52, True))
        self.assertFalse(self.ev(0xAF, True))              # the laptop's volume key: never
        self.h.active = False
        self.assertFalse(self.ev(UP, True))
        self.assertEqual(self.got, [(0x52, False)])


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

    def hook(self, mode):
        """The keys the hook takes with the panel open, a remote ready and `mode` chosen."""
        from types import SimpleNamespace
        from unittest import mock
        import fling_app as A
        h = P.RemoteKeyHook(lambda *a: None)
        f = SimpleNamespace(_keyhook=h, _visible_field=lambda: None, isVisible=lambda: True, _was_editing=False,
                            state=SimpleNamespace(remote_ready=True, panel="idle"), side=None, _view=None,
                            _kb_mode=lambda: mode, _picking=lambda: False, _kb_help=lambda on: None,
                            _show_kb_strip=lambda on, m: None, _VK_QT=A.Panel._VK_QT, _HELP_VK=A.Panel._HELP_VK)
        with mock.patch.object(A.R, "numbers_mode", lambda p: False), \
                mock.patch.object(A.QApplication, "activeWindow", staticmethod(lambda: None)):
            A.Panel._update_keyhook(f)
        return h

    def test_remote_only_leaves_what_is_typed_in_a_text(self):
        h = self.hook("remote")
        taken = [k for k in (*b"WASDHMPQ", 0xBC, 0xBE) if h._event(k, True, lambda: False, lambda: False)]
        self.assertEqual(taken, [])
        for k in (UP, OK, 0x20, 0x08, 0x24, 0xBB, 0xBD):
            self.assertTrue(h._event(k, True, lambda: False, lambda: False), hex(k))

    def test_whole_keyboard_takes_the_letters(self):
        h = self.hook("all")
        self.assertTrue(all(h._event(k, True, lambda: False, lambda: False) for k in b"WASDHMPQ"))

    def test_not_captured_takes_only_esc(self):
        self.assertEqual(self.hook("off").keys, {0x1B})

    def test_not_captured_no_key_drives_the_tv_with_the_panel_in_focus(self):
        from types import SimpleNamespace
        from PyQt6.QtCore import QEvent, Qt
        from PyQt6.QtGui import QKeyEvent
        import fling_app as A
        sent = []
        for mode in ("off", "all"):
            f = SimpleNamespace(_picking=lambda: False, _view=None, _editing=lambda: False, _kb_mode=lambda: mode,
                                state=SimpleNamespace(remote_ready=True, panel="idle"),
                                _remote_key=lambda name, repeat=False: sent.append((mode, name)) or True, layout_now={})
            ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Up, Qt.KeyboardModifier.NoModifier, "", False)
            from unittest import mock
            with mock.patch.object(A.R, "digit_key", lambda p, k: False):
                A.Panel._handle_key(f, ev)
        self.assertEqual([m for m, _ in sent], ["all"])


if __name__ == "__main__":
    unittest.main()
