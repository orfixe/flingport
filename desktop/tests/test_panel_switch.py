# SPDX-License-Identifier: MIT
"""The panel footer's "Select" button opens the TV chooser (issue #22): `clicked` passes
checked=False, which `_picker_toggle` reads as "close", so the button could only close it.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication  # noqa: E402
import fling_platform as P  # noqa: E402

import fling_app as A  # noqa: E402

APP = QApplication.instance() or QApplication([])


class SelectButtonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A test never takes the real keyboard; patched here only, so test_hotkey keeps the real one.
        cls._patches = [unittest.mock.patch.object(P.RemoteKeyHook, "start", lambda self, *a, **k: None),
                        unittest.mock.patch.object(P.GlobalHotkey, "start", lambda self, *a, **k: None),
                        unittest.mock.patch.object(A.State, "refresh", lambda self, *a, **k: None)]
        for p in cls._patches:
            p.start()
        A.T = A.Theme(APP, A.load_conf())
        cls.state = A.State()
        cls.panel = A.Panel(cls.state)

    @classmethod
    def tearDownClass(cls):
        cls.panel.deleteLater()
        for p in reversed(cls._patches):
            p.stop()

    def test_click_asks_to_toggle_not_to_close(self):
        calls = []
        with unittest.mock.patch.object(self.panel, "_picker_toggle",
                                        lambda *a, **k: calls.append((a, k))):
            self.panel.switch.click()
        self.assertEqual(calls, [((), {})])                  # show=None: open when closed, close when open

    def test_toggle_false_never_opens(self):
        # The meaning the old wiring hit by accident: False only closes.
        opened = []
        with unittest.mock.patch.object(A.D, "DevicePicker", lambda *a, **k: opened.append(1)):
            self.panel._picker_toggle(False)
        self.assertEqual(opened, [])


if __name__ == "__main__":
    unittest.main()
