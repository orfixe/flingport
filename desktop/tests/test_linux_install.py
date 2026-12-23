# SPDX-License-Identifier: MIT
"""linux/install.sh and the launcher: what a person meets while installing, updating and removing."""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_platform as P  # noqa: E402

LINUX = Path(__file__).resolve().parents[2] / "linux"
ICONS = LINUX.parent / "extension" / "src" / "icons"


def script(name):
    return (LINUX / name).read_text(encoding="utf-8").replace("\r\n", "\n")


class Files(unittest.TestCase):
    def test_every_icon_is_as_large_as_its_folder_says(self):
        for n in (16, 32, 48, 64, 96, 128, 512):
            f = ICONS / f"fling-{n}.png" if n != 512 else LINUX.parent / "docs" / "screenshots" / "logo.png"
            self.assertEqual(struct.unpack(">II", f.read_bytes()[16:24]), (n, n), f.name)
        for name in ("install.sh", "stage-app.sh"):
            self.assertRegex(script(name), r"for n in 16 32 48 64 96 128", name)

    def test_the_window_belongs_to_its_menu_entry(self):
        """WM_CLASS is the application's name: without it a dock shows the running window as a second, nameless one."""
        app = (LINUX.parent / "desktop" / "fling_app.py").read_text(encoding="utf-8")
        name = re.search(r'app\.setApplicationName\("(\w+)"\)', app)[1]
        for f in ("install.sh", "flingport.desktop"):
            self.assertIn(f"StartupWMClass={name}\n", script(f), f)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash") and os.geteuid() != 0,
                     "runs the scripts themselves: on Linux, as an ordinary user")
class Scripts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "Мой дом (1) a+b"
        self.data = self.home / ".local/share/fling"
        self.bin = self.home / ".local/bin"
        for d in (self.data / "venv/bin", self.bin, self.home / ".config/autostart", self.home / ".cache/fling"):
            d.mkdir(parents=True)
        self.env = {"HOME": str(self.home), "PATH": f"{self.home}/stub:/usr/bin:/bin", "LANG": "C.UTF-8"}
        (self.home / "stub").mkdir()

    def stub(self, name, body):
        f = self.home / "stub" / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)

    def run_sh(self, *cmd):
        return subprocess.run(["bash", *map(str, cmd)], env=self.env, capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)

    def test_exec_line_is_quoted_like_the_programs_own(self):
        body = script("install.sh")
        fn = body[body.index("dexec() {"):]
        fn = fn[:fn.index("\n}\n") + 3]
        for path in ("/home/a/.local/bin/fling", "/home/Мой дом/fling", "/h/a%b c/x", "/h/a$b`c\"d/x", "/h/back\\slash/x"):
            out = subprocess.run(["bash", "-c", fn + 'dexec "$1"', "x", path], capture_output=True, text=True).stdout
            self.assertEqual(P._entry_program("Exec=" + out), path)
            if " " in path:
                self.assertEqual(out, P.desktop_exec([path]))

    def test_no_room_is_said_before_anything_changes(self):
        self.stub("df", "echo head; echo 'x 1 1 51200 1 /'\n")
        shutil.rmtree(self.data)
        r = self.run_sh(LINUX / "install.sh", "--no-system")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("there are 50 MB", r.stderr)
        self.assertFalse(self.data.exists())

    def test_removal_ends_a_deaf_panel_and_leaves_only_the_settings(self):
        app = self.data / "fling_app.py"
        app.write_text("import time; time.sleep(60)\n")
        (self.data / "keys").mkdir()
        icon = self.home / ".local/share/icons/hicolor/64x64/apps/fling.png"
        entry = self.home / ".local/share/applications/fling.desktop"
        for f in (icon, entry, self.home / ".config/autostart/fling.desktop", self.home / ".cache/fling/app.log",
                  self.home / ".config/fling.json", self.data / "uninstall.sh"):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("{}")
        shutil.copy(LINUX / "install.sh", self.data / "uninstall.sh")
        (self.bin / "fling").write_text("#!/bin/sh\nexit 0\n")          # "quit" reaches nobody
        (self.bin / "fling").chmod(0o755)
        self.stub("sleep", "exec /bin/sleep 0.02\n")
        deaf = subprocess.Popen([sys.executable, str(app)])
        self.addCleanup(deaf.kill)
        time.sleep(0.3)
        r = self.run_sh(self.data / "uninstall.sh", "--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIsNotNone(deaf.wait(5))
        left = sorted(str(f.relative_to(self.home)) for f in self.home.rglob("*") if f.is_file() and "stub" not in f.parts
                      and f.name != "mimeinfo.cache")          # the desktop's own index
        self.assertEqual(left, [".config/fling.json"])
        self.assertIn("Your settings stay", r.stdout)

    def test_removal_finds_what_lies_in_another_config_folder(self):
        """XDG_CONFIG_HOME (GitHub's Ubuntu sets it too): FlingPort's login entry and uv's receipt are there."""
        conf = self.home / "conf"
        self.env["XDG_CONFIG_HOME"] = str(conf)
        entry, receipt = conf / "autostart/fling.desktop", conf / "uv/uv-receipt.json"
        for f, text in ((entry, "{}"), (receipt, '{"modify_path": false}'), (self.home / ".cache/uv/x", "")):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        for name in ("uv", "uvx", "fling"):
            (self.bin / name).write_text("#!/bin/sh\nexit 0\n")
            (self.bin / name).chmod(0o755)
        r = self.run_sh(LINUX / "install.sh", "--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for f in (entry, receipt, self.bin / "uv", self.home / ".cache/uv"):
            self.assertFalse(f.exists(), f)

    def test_after_a_new_system_python_the_launcher_says_what_to_do(self):
        real = os.path.realpath(sys.executable)
        name = os.path.basename(real)
        if not name.startswith("python3."):
            self.skipTest("this Python has no version in its name")
        (self.data / "venv/bin/python").symlink_to(real)
        (self.data / "venv/lib/python3.1").mkdir(parents=True)
        r = self.run_sh(LINUX / "fling", "tray")
        self.assertEqual(r.returncode, 1)
        self.assertIn("installer once more", r.stderr)


if __name__ == "__main__":
    unittest.main()
