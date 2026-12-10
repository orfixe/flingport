import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_tvagent as AG
import fling_tvkeyboard as KB

REPO = os.path.join(os.path.dirname(__file__), "..", "..")


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def manifest_code(folder):
    return int(re.search(r'android:versionCode="(\d+)"', read("android", folder, "AndroidManifest.xml"))[1])


class VersionCodes(unittest.TestCase):
    """Every platform's copy of a helper's versionCode is the one in its manifest."""

    def test_agent(self):
        code = manifest_code("tvagent")
        self.assertEqual(AG.VERSION_CODE, code)
        java = read("android", "src", "app", "fling", "TvAgent.java")
        self.assertEqual(int(re.search(r"int VERSION_CODE = (\d+);", java)[1]), code)
        swift = read("macos", "Sources", "FlingKit", "TVAgent.swift")
        self.assertEqual(int(re.search(r"static let versionCode = (\d+)", swift)[1]), code)

    def test_keyboard(self):
        self.assertEqual(KB.VERSION_CODE, manifest_code("tvkeyboard"))
        swift = read("macos", "Sources", "FlingKit", "TVKeyboard.swift")
        self.assertEqual(int(re.search(r"public static let versionCode = (\d+)", swift)[1]), manifest_code("tvkeyboard"))


class FakeAdb:
    def __init__(self, installed=None, answers=()):
        self.installed, self.answers, self.calls = installed, list(answers), []

    def __call__(self, args, timeout):
        self.calls.append(args)
        out = ""
        if args[0] == "shell" and "dumpsys package" in args[1]:
            out = f"    versionCode={self.installed} minSdk=26\n" if self.installed else ""
        elif args[0] == "install":
            out = self.answers.pop(0)
        return subprocess.CompletedProcess(args, 0, out, "")

    def did(self, verb):
        return [c for c in self.calls if c[0] == verb]


class KeyboardInstall(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, KB, "apk_path", KB.apk_path)
        KB.apk_path = lambda: "tv-keyboard.apk"

    def test_current_or_newer_is_left_alone(self):
        for code in (KB.VERSION_CODE, KB.VERSION_CODE + 3):
            adb = FakeAdb(installed=code)
            KB.ensure_installed(adb)
            self.assertEqual(adb.did("install"), [])

    def test_missing_and_older_are_installed(self):
        for code in (None, KB.VERSION_CODE - 1):
            adb = FakeAdb(installed=code, answers=["Success\n"])
            KB.ensure_installed(adb)
            self.assertEqual(adb.did("install"), [["install", "-r", "tv-keyboard.apk"]])
            self.assertEqual(adb.did("uninstall"), [])

    def test_another_key_is_replaced(self):
        for why in ("Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package app.fling.keyboard signatures do not match]",
                    "Failure: signatures do not match the previously installed version"):
            adb = FakeAdb(installed=1, answers=[why, "Success\n"])
            KB.ensure_installed(adb)
            self.assertEqual(adb.did("uninstall"), [["uninstall", KB.PKG]])
            self.assertEqual(adb.did("install")[-1], ["install", "tv-keyboard.apk"])

    def test_a_newer_one_the_tv_reports_is_fine(self):
        KB.ensure_installed(FakeAdb(installed=None, answers=["Failure [INSTALL_FAILED_VERSION_DOWNGRADE]"]))

    def test_other_failures_are_told(self):
        adb = FakeAdb(installed=None, answers=["Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]"])
        with self.assertRaises(OSError) as e:
            KB.ensure_installed(adb)
        self.assertIn("INSUFFICIENT_STORAGE", str(e.exception))

    def test_no_apk(self):
        KB.apk_path = lambda: None
        with self.assertRaises(OSError):
            KB.ensure_installed(FakeAdb(installed=None))


if __name__ == "__main__":
    unittest.main()
