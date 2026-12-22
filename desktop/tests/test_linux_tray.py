# SPDX-License-Identifier: MIT
"""Linux: with no system tray the panel stays a window, and install.sh names what to put in by hand."""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

F, P = M.F, M.P
ROOT = Path(__file__).resolve().parents[2]


class FakePanel:
    def __init__(self):
        self.no_tray = False
        self.shown = 0

    def show_panel(self):
        self.shown += 1


class FakeState:
    def __init__(self):
        self.conf = {}


class TrayFallback(unittest.TestCase):
    def test_isSystemTrayAvailable_false_shows_the_panel_and_hints_once(self):
        panel, state, saved, said = FakePanel(), FakeState(), [], []
        with mock.patch.object(P, "IS_LINUX", True), \
                mock.patch.object(F.QSystemTrayIcon, "isSystemTrayAvailable", return_value=False), \
                mock.patch.object(F, "save_conf", saved.append), \
                mock.patch.object(F, "notify_send", said.append):
            self.assertFalse(F.tray_available())
            self.assertTrue(F.offer_window_without_tray(panel, state))
            self.assertTrue(panel.no_tray)
            self.assertEqual(panel.shown, 1)
            self.assertEqual(said, [F.NO_TRAY_HINT])
            self.assertTrue(state.conf.get("tray_hint_seen"))
            self.assertTrue(F.offer_window_without_tray(panel, state))
            self.assertEqual(said, [F.NO_TRAY_HINT])          # once
            self.assertEqual(panel.shown, 2)

    def test_tray_available_leaves_the_panel_alone(self):
        panel, state = FakePanel(), FakeState()
        with mock.patch.object(P, "IS_LINUX", True), \
                mock.patch.object(F.QSystemTrayIcon, "isSystemTrayAvailable", return_value=True), \
                mock.patch.object(F, "save_conf", lambda conf: None), \
                mock.patch.object(F, "notify_send", lambda msg: None):
            self.assertTrue(F.tray_available())
            self.assertFalse(F.offer_window_without_tray(panel, state))
            self.assertFalse(panel.no_tray)
            self.assertEqual(panel.shown, 0)

    def test_at_login_the_tray_gets_time_to_come_up(self):
        """KDE's tray may register after FlingPort starts with the session: no window for that."""
        panel, state, later = FakePanel(), FakeState(), []
        tray = [False]
        with mock.patch.object(P, "IS_LINUX", True), \
                mock.patch.object(F, "tray_available", lambda: tray[0]), \
                mock.patch.object(F, "save_conf", lambda conf: None), \
                mock.patch.object(F, "notify_send", lambda msg: None), \
                mock.patch.object(F.QTimer, "singleShot", lambda ms, fn: later.append(fn)):
            self.assertFalse(F.offer_window_without_tray(panel, state, wait=2))
            self.assertEqual((panel.no_tray, panel.shown, len(later)), (False, 0, 1))
            tray[0] = True                                   # the tray is up by the next look
            later.pop()()
            self.assertEqual((panel.no_tray, panel.shown, len(later)), (False, 0, 0))
            tray[0] = False                                  # a desktop that never gets one
            self.assertFalse(F.offer_window_without_tray(panel, state, wait=2))
            later.pop()()
            self.assertEqual((panel.no_tray, panel.shown), (False, 0))
            later.pop()()
            self.assertEqual((panel.no_tray, panel.shown, len(later)), (True, 1, 0))

    def test_not_on_windows(self):
        panel, state = FakePanel(), FakeState()
        with mock.patch.object(P, "IS_LINUX", False), \
                mock.patch.object(F, "tray_available", lambda: False), \
                mock.patch.object(F, "notify_send", self.fail):
            self.assertFalse(F.offer_window_without_tray(panel, state))
            self.assertEqual((panel.no_tray, panel.shown, state.conf), (False, 0, {}))

    def test_hint_has_english(self):
        en = dict(F.EN_PHRASES)
        self.assertIn(F.NO_TRAY_HINT, en)
        self.assertIn("AppIndicator", F.NO_TRAY_HINT)
        self.assertIn("AppIndicator", en[F.NO_TRAY_HINT])


class LinuxPanel(M.PanelTest):
    """The panel for a test, without the tests of M.PanelTest itself."""


for _n in dir(M.PanelTest):
    if _n.startswith("test_"):
        setattr(LinuxPanel, _n, None)


class CloseWithoutTray(LinuxPanel):
    def setUp(self):
        super().setUp()
        self.panel.no_tray = True
        self.tray = False
        p = mock.patch.object(F, "tray_available", lambda: self.tray)
        p.start()
        self.addCleanup(p.stop)

    def test_tray_turned_up_later_the_panel_hides_again(self):
        self.panel.show()
        self.tray = True                                     # the extension was switched on
        with mock.patch.object(QApplication, "quit") as quit_:
            self.panel._escape()
            quit_.assert_not_called()
        self.assertFalse(self.panel.isVisible())
        self.assertFalse(self.panel.no_tray)

    def test_with_a_tray_escape_hides(self):
        self.panel.no_tray = False
        self.panel.show()
        with mock.patch.object(QApplication, "quit") as quit_:
            self.panel._escape()
            quit_.assert_not_called()
        self.assertFalse(self.panel.isVisible())

    def test_escape_quits_instead_of_hiding(self):
        self.panel.show()
        with mock.patch.object(QApplication, "quit") as quit_:
            self.panel._escape()
            quit_.assert_called_once()
        self.assertTrue(self.panel.isVisible())

    def test_toggle_does_not_hide_the_only_window(self):
        self.panel.show()
        with mock.patch.object(self.panel, "show_panel") as show:
            self.panel.toggle()
            show.assert_called()
        self.assertTrue(self.panel.isVisible())

    def test_click_away_does_not_hide(self):
        self.panel.show()
        with mock.patch.object(QApplication, "activeWindow", return_value=None):
            self.panel._hide_if_away()
        self.assertTrue(self.panel.isVisible())


class InstallSh(unittest.TestCase):
    def text(self):
        return (ROOT / "linux" / "install.sh").read_text(encoding="utf-8")

    def test_every_package_manager_has_all_ten_names_and_an_install_command(self):
        t = self.text()
        rows = re.findall(r"pm=(\w+);\s+n=\(([^)]*)\)", t)
        self.assertEqual([pm for pm, _ in rows], ["apt", "pacman", "dnf", "zypper", "apk"])
        for pm, names in rows:
            self.assertEqual(len(names.split()), 10, pm)      # n[0]..n[9] are read below it
            self.assertRegex(t, rf"\n\s+{pm}\)\s+cmd=\(", pm)
            self.assertRegex(t, rf"\n\s+{pm}\)\s+fix=", pm)

    def test_alpine_names_are_real_packages(self):
        """Checked against Alpine's package index: there is no pipewire-utils, and one unknown
        name makes `apk add` install nothing at all."""
        names = dict(re.findall(r"pm=(\w+);\s+n=\(([^)]*)\)", self.text()))["apk"].split()
        self.assertEqual(names, ["py3-qt6", "py3-dbus", "py3-gobject3", "py3-lz4", "android-tools", "scrcpy",
                                 "pulseaudio-utils", "xprop", "qt6-qtimageformats", "libnotify"])

    def test_unknown_manager_is_told_what_only_the_system_can_give(self):
        t = self.text()
        said = t[t.index('if [[ -z $pm ]]; then'):t.index('elif [[ ${#pkgs[@]} -eq 0 ]]')]
        for word in ("libxcb", "xcb-cursor", "libxkbcommon", "libEGL", "fontconfig"):
            self.assertIn(word, said)
        self.assertNotIn("already installed", said)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash"), "Linux with bash only")
    def test_syntax(self):
        r = subprocess.run(["bash", "-n", "linux/install.sh"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
