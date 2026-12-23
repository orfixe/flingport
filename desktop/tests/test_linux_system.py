# SPDX-License-Identifier: MIT
"""FlingPort and the Linux system around it: the user's folders, start at login, who may read FlingPort's
files, signals, opening links, the browser at the bridge. What needs no Linux runs on Windows too."""
import contextlib
import io
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
DESKTOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, DESKTOP)
import fling_peer as PEER  # noqa: E402
import fling_platform as P  # noqa: E402

LINUX = sys.platform.startswith("linux")


class UserFolders(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name

    def told(self, text, kind="PICTURES"):
        with open(os.path.join(self.dir, "user-dirs.dirs"), "w", encoding="utf-8") as f:
            f.write(text)
        with mock.patch.object(P, "HOME", "/home/a"):
            return P._user_dir(kind, {"XDG_CONFIG_HOME": self.dir})

    def test_names_in_the_users_language(self):
        text = '# a comment\nXDG_DOWNLOAD_DIR="$HOME/Загрузки"\nXDG_PICTURES_DIR="/data/Фото и видео"\n'
        self.assertEqual(self.told(text), "/data/Фото и видео")
        self.assertEqual(self.told(text, "DOWNLOAD"), "/home/a/Загрузки")

    def test_the_home_folder_itself_means_none(self):
        self.assertEqual(self.told('XDG_PICTURES_DIR="$HOME/"\n'), "")
        self.assertEqual(self.told('XDG_PICTURES_DIR="$HOME"\n'), "")

    def test_not_told(self):
        self.assertEqual(self.told("XDG_MUSIC_DIR=\"$HOME/M\"\n"), "")
        self.assertEqual(P._user_dir("PICTURES", {"XDG_CONFIG_HOME": os.path.join(self.dir, "none")}), "")

    @unittest.skipUnless(LINUX, "Linux folders")
    def test_no_such_file_is_not_the_home_folder(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.dir}):
            self.assertEqual(P.pictures_dir(), os.path.join(P.HOME, "Pictures"))


class LoginEntry(unittest.TestCase):
    def test_switched_off_in_the_desktops_own_list(self):
        self.assertTrue(P._entry_off("[Desktop Entry]\nExec=fling\nX-GNOME-Autostart-enabled=false\n"))
        self.assertTrue(P._entry_off("[Desktop Entry]\nHidden = true\n"))
        self.assertFalse(P._entry_off("[Desktop Entry]\nExec=fling\nX-GNOME-Autostart-enabled=true\n"))
        self.assertFalse(P._entry_off(""))

    @unittest.skipIf(P.IS_WIN, "the login .desktop entry is Linux")
    def test_it_counts_as_off_stays_off_and_can_be_switched_on(self):
        with tempfile.TemporaryDirectory() as d:
            entry = os.path.join(d, "autostart", "fling.desktop")
            os.makedirs(os.path.dirname(entry))
            with open(entry, "w") as f:
                f.write("[Desktop Entry]\nExec=/gone/fling show\nHidden=true\n")
            with mock.patch.object(P, "AUTOSTART", entry), mock.patch.object(P, "PROFILE", ""):
                self.assertFalse(P.login_enabled())
                P.login_entry_upgrade()                  # an entry it would otherwise repair
                self.assertFalse(P.login_enabled())
                P.toggle_login()
                self.assertTrue(P.login_enabled())
                P.toggle_login()
                self.assertFalse(os.path.exists(entry))


class Opening(unittest.TestCase):
    def open(self, **popen):
        said = []
        with mock.patch.multiple(P, IS_WIN=False, IS_MAC=False, IS_LINUX=True, TELL=said.append,
                                 popen=mock.Mock(**popen)), contextlib.redirect_stdout(io.StringIO()):
            P.open_path("https://example.org/a")
            end = time.monotonic() + 3
            while not said and time.monotonic() < end and popen.get("return_value") is not None \
                    and popen["return_value"].wait.return_value:
                time.sleep(0.01)
        return said

    def test_no_xdg_open_is_said_with_the_address(self):
        self.assertEqual(self.open(side_effect=FileNotFoundError("xdg-open")), [P.CANT_OPEN + "https://example.org/a"])

    def test_nothing_that_opens_it(self):
        self.assertEqual(len(self.open(return_value=mock.Mock(**{"wait.return_value": 3}))), 1)

    def test_opened(self):
        self.assertEqual(self.open(return_value=mock.Mock(**{"wait.return_value": 0})), [])


class BrowserAtTheBridge(unittest.TestCase):
    def test_a_browser_updated_while_it_runs_is_still_that_browser(self):
        entry = mock.Mock(path="/proc/7/fd/3")
        links = {"/proc/7/fd/3": "socket:[99]", "/proc/7/exe": "/usr/lib/firefox/firefox (deleted)"}
        with mock.patch.object(PEER.os, "listdir", return_value=["7", "self"]), \
                mock.patch.object(PEER.os, "scandir", return_value=[entry]), \
                mock.patch.object(PEER.os, "readlink", side_effect=links.get):
            self.assertEqual(PEER._linux_program("99"), "/usr/lib/firefox/firefox")


class Clipboard(unittest.TestCase):
    def test_wayland_is_asked_only_there(self):
        out = subprocess.CompletedProcess([], 0, "https://example.org/фильм".encode(), b"")
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "run", return_value=out) as run, \
                mock.patch.object(P.shutil, "which", return_value="/usr/bin/wl-paste"):
            with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}):
                self.assertEqual(P.wayland_clipboard(), "https://example.org/фильм")
            with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": ""}):
                self.assertEqual(P.wayland_clipboard(), "")
        self.assertEqual(run.call_count, 1)


@unittest.skipUnless(LINUX, "Linux")
class OnLinux(unittest.TestCase):
    def test_folders_are_the_owners_only(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.path.join(d, "fling")
            os.mkdir(old, 0o755)
            os.chmod(old, 0o755)
            for path in (old, os.path.join(d, "new")):
                P.private_dir(path)
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_the_end_of_the_session_quits_properly(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                "from PyQt6.QtCore import QCoreApplication, QTimer\nimport fling_platform as P\n"
                "a = QCoreApplication([]); P.quit_on_signals(a)\n"
                "a.aboutToQuit.connect(lambda: print('let go', flush=True))\n"
                "QTimer.singleShot(0, lambda: print('up', flush=True))\nsys.exit(a.exec())\n")
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            with self.subTest(sig=sig), subprocess.Popen([sys.executable, "-c", code, DESKTOP], text=True,
                                                         stdout=subprocess.PIPE) as p:
                self.assertEqual(p.stdout.readline(), "up\n")
                p.send_signal(sig)
                self.assertEqual(p.communicate(timeout=10)[0], "let go\n")
                self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
