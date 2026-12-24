# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Linux, X11: what is typed in another program stays there while FlingPort's panel is open beside it, and drives
nothing on the TV. Real windows and real key presses: XVFB=1 desktop/tests/run-linux.sh test_linux_typing.
Wayland gives a program no keys but its own; only the desktop portal does (test_portal_keys)."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

F, P = M.F, M.P
OTHER = """
import sys
from PyQt6.QtWidgets import QApplication, QLineEdit
a = QApplication([]); e = QLineEdit(); e.setWindowTitle("another program"); e.resize(400, 40); e.move(40, 40)
def save(t):
    with open(sys.argv[1], "w", encoding="utf-8") as f: f.write(t)
e.textChanged.connect(save); e.show(); a.exec()
"""


@unittest.skipUnless(os.environ.get("QT_QPA_PLATFORM") == "xcb" and shutil.which("xdotool"), "needs an X screen and xdotool")
class TypingElsewhere(M.PanelTest):
    def setUp(self):
        super().setUp()
        self.keys, self.typed = [], []
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(F.State, "remote_ready", property(lambda s: True)),
                  mock.patch.object(F.State, "tv_paired", property(lambda s: True)),
                  mock.patch.object(F.State, "tv_key", lambda s, code: self.keys.append(code)),
                  mock.patch.object(F.State, "toggle_play", lambda s: self.keys.append("play")),
                  mock.patch.object(F.State, "tv_text", lambda s, *a, **k: self.typed.append(a)),
                  mock.patch.object(F.State, "tv_typed", lambda s, *a, **k: self.typed.append(a))):
            p.start()
            self.addCleanup(p.stop)
        self.panel.state.conf["stay_open"] = True             # it stays beside the other program
        self.file = os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "text")
        self.other = subprocess.Popen([sys.executable, "-c", OTHER, self.file])
        self.addCleanup(self.other.wait)
        self.addCleanup(self.other.terminate)
        self.win = self.x("search", "--sync", "--onlyvisible", "--name", "^another program$").split()[0]

    def x(self, *args):
        """xdotool beside a running event loop: the panel must be able to take a key it is given."""
        p = subprocess.Popen(["xdotool", *args], stdout=subprocess.PIPE, text=True)
        end = time.monotonic() + 20
        while p.poll() is None and time.monotonic() < end:
            QTest.qWait(10)
        self.assertEqual(p.poll(), 0, args)
        QTest.qWait(150)
        return p.stdout.read()

    def text(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def elsewhere(self):
        self.x("windowactivate", "--sync", self.win)
        QTest.qWait(300)
        self.assertIsNone(QApplication.activeWindow())
        self.keys.clear()
        self.typed.clear()

    def type_there(self):
        self.x("type", "--delay", "25", "wasd WASD 42")
        self.x("key", "--delay", "25", "Left", "Right", "Up", "Down", "Home", "End", "BackSpace", "space", "x", "Return", "Escape")
        self.assertEqual(self.text(), "wasd WASD 4 x")
        self.assertEqual((self.keys, self.typed), ([], []))

    def test_beside_the_open_panel(self):
        for mode in ("all", "remote", "off"):
            with self.subTest(mode):
                self.panel.state.conf["kb_mode"] = mode
                self._open()
                self.panel.activateWindow()
                QTest.qWait(300)
                self.keys.clear()
                self.x("key", "Left")
                self.assertEqual(bool(self.keys), mode != "off")          # the panel's own keys do work
                self.elsewhere()
                self.assertTrue(self.panel.isVisible())
                self.type_there()
                self.x("key", "ctrl+a", "BackSpace")

    def test_beside_the_open_text_field(self):
        self.panel.state.devices = [{"name": "TV", "ip": "192.0.2.20"}]
        self.panel.state.device = self.panel.state.devices[0]
        self.panel.state.catt_ok = True                      # else there is only the first setup, with no text field
        self._open()
        self.panel.sync()
        self.panel._show_type()
        self.panel.activateWindow()
        QTest.qWait(300)
        self.assertTrue(self.panel.type_edit.isVisible())
        self.elsewhere()
        self.type_there()
        self.assertEqual(self.panel.type_edit.text(), "")

    def test_with_the_panel_closed(self):
        self._open()
        self.panel.hide()
        QTest.qWait(200)
        self.elsewhere()
        self.type_there()

    def test_a_key_held_while_the_other_program_comes_forward(self):
        self._open()
        self.panel.activateWindow()
        QTest.qWait(300)
        self.x("keydown", "Left")
        self.x("windowactivate", "--sync", self.win)
        QTest.qWait(300)
        self.keys.clear()
        QTest.qWait(700)
        self.x("keyup", "Left")
        self.assertEqual(self.keys, [])


for _n in dir(M.PanelTest):
    if _n.startswith("test_"):
        setattr(TypingElsewhere, _n, None)

if __name__ == "__main__":
    unittest.main()
