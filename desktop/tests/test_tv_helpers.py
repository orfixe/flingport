import os
import re
import subprocess
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_tvagent as AG
import fling_typing as KB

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
        self.assertEqual(code, 8)
        self.assertEqual(AG.VERSION_CODE, code)
        java = read("android", "src", "app", "fling", "TvAgent.java")
        self.assertEqual(int(re.search(r"int VERSION_CODE = (\d+);", java)[1]), code)
        swift = read("macos", "Sources", "FlingKit", "TVAgent.swift")
        self.assertEqual(int(re.search(r"static let versionCode = (\d+)", swift)[1]), code)

    def test_drm_packages_match_capture_java(self):
        java = read("android", "tvagent", "Capture.java")
        pkgs = set(re.findall(r'p\.equals\("([^"]+)"\)', java))
        prefixes = set(re.findall(r'p\.startsWith\("([^"]+)"\)', java))
        self.assertEqual(pkgs, set(AG._SECURE_PKGS))
        self.assertEqual(prefixes, {"com.wbd."})
        self.assertTrue(AG.capture_secure("com.wbd.hbomax"))
        for pkg in pkgs:
            self.assertTrue(AG.capture_secure(pkg), pkg)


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


class OldKeyboard(unittest.TestCase):
    """The keyboard earlier versions put on the TV is taken off."""

    def adb(self, packages, current="", imes=""):
        calls = []

        def run(args, timeout):
            calls.append(args)
            out = ""
            if args[0] == "shell" and args[1].startswith("pm list packages"):
                out = packages
            elif args[0] == "shell" and args[1].startswith("settings get"):
                out = current
            elif args[0] == "shell" and args[1] == "ime list -s":
                out = imes
            return types.SimpleNamespace(stdout=out, stderr="", returncode=0)
        return run, calls

    def test_a_tv_without_it_is_left_alone(self):
        run, calls = self.adb("")
        self.assertFalse(KB.forget_tv_keyboard(run))
        self.assertEqual(len(calls), 1)
        run, calls = self.adb("package:app.fling.keyboard.other\n")
        self.assertFalse(KB.forget_tv_keyboard(run))

    def test_it_is_uninstalled(self):
        run, calls = self.adb("package:app.fling.keyboard\n", "com.google.android.inputmethod.latin/.LatinIME\n")
        self.assertTrue(KB.forget_tv_keyboard(run))
        self.assertEqual(calls[-1], ["uninstall", "app.fling.keyboard"])
        self.assertFalse(any("ime set" in c[1] for c in calls if c[0] == "shell"))

    def test_left_as_the_tvs_keyboard_the_tvs_own_is_chosen_first(self):
        run, calls = self.adb("package:app.fling.keyboard\n", "app.fling.keyboard/.FlingKeyboard\n",
                              "com.google.android.tv.remote.service/.Bridge\napp.fling.keyboard/.FlingKeyboard\n"
                              "com.google.android.inputmethod.latin/.LatinIME\n")
        self.assertTrue(KB.forget_tv_keyboard(run))
        shells = [c[1] for c in calls if c[0] == "shell"]
        self.assertIn("ime set com.google.android.inputmethod.latin/.LatinIME", shells)
        self.assertEqual(calls[-1], ["uninstall", "app.fling.keyboard"])


if __name__ == "__main__":
    unittest.main()
