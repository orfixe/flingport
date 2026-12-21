# SPDX-License-Identifier: MIT
"""Linux: LIVE opens in scrcpy's own window and says why when it can't; the key that casts the tab is
named only where KDE holds it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtWidgets import QLabel, QWidget  # noqa: E402

import fling_settings as S  # noqa: E402

F, P = M.F, M.P


class LinuxPanel(M.PanelTest):
    """The panel for a test, without the tests of M.PanelTest itself."""


for _n in dir(M.PanelTest):
    if _n.startswith("test_"):
        setattr(LinuxPanel, _n, None)


class Live(LinuxPanel):
    def setUp(self):
        super().setUp()
        self.said = []
        for p in (mock.patch.object(P, "IS_WIN", False), mock.patch.object(P, "IS_LINUX", True),
                  mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(F, "notify_send", self.said.append)):
            p.start()
            self.addCleanup(p.stop)
        self.s = self.panel.state
        self.s.panel_visible = self.panel.isVisible
        self.s.bg = lambda work, done, own=False: self.job.append((work, done))
        self.job = []

    def run_job(self, **patches):
        work, done = self.job.pop()
        with mock.patch.multiple(F, **patches):
            done(work(), None)

    def test_no_tv_is_said_in_the_open_panel(self):
        self._open()
        with mock.patch.object(type(self.s), "ip", None):
            self.panel.go_live()
        self.assertTrue(self.panel.isVisible())
        self.assertIn("Телевизор не выбран", self.s.last_error)
        self.assertEqual(self.said, [])

    def test_the_panel_waits_for_scrcpy_and_shows_the_error(self):
        self._open()
        with mock.patch.object(type(self.s), "ip", "192.0.2.5"):
            self.panel.go_live()
            self.assertTrue(self.panel.isVisible())
            self.assertEqual(self.s.last_error, F.TvScreen.CONNECTING)
            self.run_job(_adb_quick=lambda ip: False, _adb_ready_error=lambda ip, what: "нет ADB")
        self.assertTrue(self.panel.isVisible())
        self.assertEqual((self.s.last_error, self.said), ("нет ADB", []))

    def test_the_panel_hides_when_scrcpy_starts(self):
        self._open()
        with mock.patch.object(type(self.s), "ip", "192.0.2.5"), mock.patch.object(P, "find_scrcpy", lambda: "scrcpy"), \
                mock.patch.object(F.TvScreen, "_start", lambda sc, *a: sc._on_started(None, "")):
            self.panel.go_live()
            self.run_job(_adb_quick=lambda ip: True, _probe_encoders=lambda ip: {})
        self.assertFalse(self.panel.isVisible())
        self.assertIsNone(self.s.last_error)

    def test_a_closed_panel_says_it_in_a_notice(self):
        with mock.patch.object(type(self.s), "ip", None):
            self.s.screen.toggle("screen")
        self.assertEqual(self.said, [self.s.last_error])

    def test_a_running_window_is_brought_forward(self):
        done = mock.Mock(returncode=0)
        with mock.patch.object(self.s.screen, "running", lambda m=None: True), \
                mock.patch.object(F.shutil, "which", lambda t: t if t == "xdotool" else None), \
                mock.patch.object(P, "run", return_value=done) as run:
            self.panel.go_live()
            self.assertEqual(run.call_args.args[0][0], "xdotool")
            self.assertEqual(self.said, [])
            done.returncode = 1                              # no such window for the tool (Wayland)
            self.panel.go_live()
        self.assertEqual(self.said, ["Экран ТВ уже открыт в своём окне."])


class CastKey(unittest.TestCase):
    def key(self, text, desktop="KDE", service="fling-cast-tab.desktop"):
        d = tempfile.mkdtemp(prefix="fling-test-")
        os.makedirs(os.path.join(d, "applications"))
        if service:
            open(os.path.join(d, "applications", service), "w").close()
        if text is not None:
            with open(os.path.join(d, "kglobalshortcutsrc"), "w", encoding="utf-8") as f:
                f.write(text)
        return P.kde_cast_key({"XDG_CURRENT_DESKTOP": desktop, "XDG_CONFIG_HOME": d, "XDG_DATA_HOME": d,
                               "XDG_DATA_DIRS": d})

    def test_named_only_where_kde_holds_it(self):
        ours = "[services][other.desktop]\n_launch=Meta+X\n\n[services][fling-cast-tab.desktop]\n_launch=Meta+Shift+C\n"
        self.assertEqual(self.key(ours), "Meta+Shift+C")
        self.assertEqual(self.key(ours, desktop="ubuntu:GNOME"), "")
        self.assertEqual(self.key(ours, service=None), "")            # left by a removed Flingport
        self.assertEqual(self.key(None), "")
        self.assertEqual(self.key("[services][other.desktop]\n_launch=Meta+X\n"), "")

    def test_the_users_own_key_and_none(self):
        head = "[services][flingport-cast-tab.desktop]\n_launch="
        pkg = "flingport-cast-tab.desktop"
        self.assertEqual(self.key(head + "Ctrl+F9\\tMeta+F9\n", service=pkg), "Ctrl+F9")
        self.assertEqual(self.key(head + "none\n", service=pkg), "")


class NoKey(LinuxPanel):
    def texts(self, label):
        with mock.patch.object(P, "IS_WIN", False), mock.patch.object(P, "IS_LINUX", True), \
                mock.patch.object(F, "SHORTCUT_LABEL", label), \
                mock.patch.object(P, "self_command", lambda *a: ["/usr/bin/flingport", *a]):
            w = S.SettingsWindow.__new__(S.SettingsWindow)
            QWidget.__init__(w)
            w.state = self.panel.state
            self.ws.append(w)
            page = w._page_cast()
            self.ws.append(page)
            return " | ".join(w.text() for w in page.findChildren(QLabel))

    def test_settings_name_the_command_when_there_is_no_key(self):
        self.assertIn("/usr/bin/flingport cast-tab", self.texts(""))
        t = self.texts("Meta+Shift+C")
        self.assertIn("Meta+Shift+C", t)
        self.assertNotIn("flingport cast-tab", t)


if __name__ == "__main__":
    unittest.main()
