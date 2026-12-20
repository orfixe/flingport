"""How Flingport finds the command that starts it again (restart, login entry) on Linux / macOS
from source: $FLING_LAUNCHER from the launcher script, the ~/.local install, or plain Python."""
import os
import shlex
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_platform as P


def make_exe(path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class Launcher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.legacy = os.path.join(self.home, ".local", "bin", "fling")
        self.patches = [mock.patch.object(P, "HOME", self.home),
                        mock.patch.object(P, "LEGACY_LAUNCHER", self.legacy),
                        mock.patch.object(P, "FROZEN", False),
                        mock.patch.dict(os.environ, {}, clear=False)]
        for p in self.patches:
            p.start()
        os.environ.pop(P.LAUNCHER_ENV, None)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def argv(self, script):
        return mock.patch.object(sys, "argv", [script])

    def test_env_launcher_wins(self):
        exe = make_exe(os.path.join(self.home, "opt", "flingport", "bin", "flingport"))
        make_exe(self.legacy)
        os.environ[P.LAUNCHER_ENV] = exe
        with self.argv(os.path.join(self.home, ".local", "share", "fling", "fling_app.py")):
            self.assertEqual(P.launcher(), [os.path.abspath(exe)])

    def test_env_launcher_missing_is_ignored(self):
        os.environ[P.LAUNCHER_ENV] = os.path.join(self.home, "gone", "Flingport.AppImage")
        script = os.path.join(self.home, "src", "desktop", "fling_app.py")
        with self.argv(script):
            self.assertEqual(P.launcher(), [sys.executable, os.path.abspath(script)])

    def test_old_local_install_uses_its_launcher(self):
        make_exe(self.legacy)
        with self.argv(os.path.join(self.home, ".local", "share", "fling", "fling_app.py")):
            self.assertEqual(P.launcher(), [self.legacy])

    def test_package_without_env_never_jumps_to_local_install(self):
        """/opt/flingport/app started directly: a ~/.local/bin/fling beside it is another copy."""
        make_exe(self.legacy)
        script = os.path.join(self.home, "opt", "flingport", "app", "fling_app.py")
        with self.argv(script):
            self.assertEqual(P.launcher(), [sys.executable, os.path.abspath(script)])

    @unittest.skipIf(P.IS_WIN, "self_command on Windows is the branded Fling.exe / pythonw")
    def test_self_command_and_restart_use_launcher(self):
        exe = make_exe(os.path.join(self.home, "Fling port", "Flingport.AppImage"))
        os.environ[P.LAUNCHER_ENV] = exe
        self.assertEqual(P.self_command("tray", "--login"), [exe, "tray", "--login"])
        cmd = P.restart_command(4242)
        self.assertEqual(cmd[:2], ["bash", "-c"])
        self.assertIn("kill -0 4242", cmd[2])
        self.assertTrue(cmd[2].endswith("exec " + shlex.join([exe, "show"])))
        self.assertEqual(shlex.split(cmd[2].split("exec ", 1)[1]), [exe, "show"])

    @unittest.skipIf(P.IS_WIN, "the login entry is a registry value on Windows")
    def test_login_entry_runs_launcher(self):
        exe = make_exe(os.path.join(self.home, "opt", "flingport", "bin", "flingport"))
        os.environ[P.LAUNCHER_ENV] = exe
        text = P._login_desktop()
        self.assertIn(f"Exec={exe} show {P.LOGIN_ARG}\n", text)
        self.assertEqual(P._entry_program(text), exe)


class DesktopExec(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(P.desktop_exec(["/usr/bin/flingport", "show"]), "/usr/bin/flingport show")

    def test_spaces_and_specials_round_trip(self):
        args = ["/home/a b/Fling$port/run.AppImage", "50%", 'say "hi"']
        line = P.desktop_exec(args)
        self.assertTrue(line.startswith('"/home/a b/Fling\\\\$port/run.AppImage" 50%% '))
        self.assertEqual(P._entry_program("[Desktop Entry]\nExec=" + line + "\n"), args[0])

    def test_no_exec(self):
        self.assertEqual(P._entry_program("[Desktop Entry]\nName=x\n"), "")


@unittest.skipIf(P.IS_WIN, "the login .desktop entry is Linux")
class LoginEntryUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.entry = os.path.join(self.tmp.name, "autostart", "fling.desktop")
        os.makedirs(os.path.dirname(self.entry))
        self.exe = make_exe(os.path.join(self.tmp.name, "bin", "flingport"))
        self.patches = [mock.patch.object(P, "AUTOSTART", self.entry), mock.patch.object(P, "PROFILE", ""),
                        mock.patch.dict(os.environ, {P.LAUNCHER_ENV: self.exe})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def write(self, text):
        with open(self.entry, "w") as f:
            f.write(text)

    def read(self):
        with open(self.entry) as f:
            return f.read()

    def test_gone_program_is_replaced(self):
        self.write(f"[Desktop Entry]\nExec=/nowhere/.local/bin/fling show {P.LOGIN_ARG}\n")
        P.login_entry_upgrade()
        self.assertEqual(P._entry_program(self.read()), self.exe)

    def test_working_entry_is_left_alone(self):
        other = make_exe(os.path.join(self.tmp.name, "other", "fling"))
        old = f"[Desktop Entry]\nExec={other} show {P.LOGIN_ARG}\n"
        self.write(old)
        P.login_entry_upgrade()
        self.assertEqual(self.read(), old)

    def test_entry_without_login_arg_gets_it(self):
        other = make_exe(os.path.join(self.tmp.name, "other", "fling"))
        self.write(f"[Desktop Entry]\nExec={other} show\n")
        P.login_entry_upgrade()
        self.assertIn(P.LOGIN_ARG, self.read())


if __name__ == "__main__":
    unittest.main()
