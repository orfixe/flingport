# SPDX-License-Identifier: MIT
"""The TV mouse: Alt gives the PC's mouse back even when another window has the keyboard.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QGuiApplication  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_remote as R  # noqa: E402

APP = QApplication.instance() or QApplication([])


class AltGivesBack(unittest.TestCase):
    def pad(self):
        released = []
        p = SimpleNamespace(captured=True, release=lambda: released.append(True))
        return p, released

    def test_alt_held_releases(self):
        p, released = self.pad()
        with mock.patch.object(QGuiApplication, "queryKeyboardModifiers",
                               return_value=Qt.KeyboardModifier.AltModifier):
            R.MousePad._alt_check(p)
        self.assertEqual(released, [True])

    def test_no_alt_keeps_it(self):
        p, released = self.pad()
        with mock.patch.object(QGuiApplication, "queryKeyboardModifiers",
                               return_value=Qt.KeyboardModifier.NoModifier):
            R.MousePad._alt_check(p)
        self.assertEqual(released, [])


if __name__ == "__main__":
    unittest.main()
