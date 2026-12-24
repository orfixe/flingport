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
        self.assertEqual(code, 10)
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


class AgentUpdate(unittest.TestCase):
    """The agent on the TV is brought up to date once, and never taken off for it."""

    def run_on(self, installed, *answers, times=1):
        AG._refused.clear()
        tv = FakeAdb(installed, answers)
        said = [AG.ensure(lambda ip, args, t: tv(args, t), "192.0.2.10", sdk=30) for _ in range(times)]
        return tv, said

    def test_an_older_one_is_updated_in_place(self):
        tv, said = self.run_on(AG.VERSION_CODE - 1, "Success\n")
        self.assertEqual(said, ["ok"])
        self.assertEqual([c[1] for c in tv.did("install")], ["-r"])
        self.assertFalse(tv.did("uninstall"))

    def test_the_same_or_a_newer_one_is_left(self):
        for code in (AG.VERSION_CODE, AG.VERSION_CODE + 1):
            tv, said = self.run_on(code)
            self.assertEqual(said, ["ok"])
            self.assertFalse(tv.did("install") + tv.did("uninstall"))

    def test_a_refusal_keeps_the_old_one_and_isnt_asked_again_at_each_wake(self):
        for why in ("INSTALL_FAILED_INSUFFICIENT_STORAGE", "INSTALL_FAILED_VERIFICATION_FAILURE", "INSTALL_FAILED_ABORTED: User rejected",
                    "Exception occurred while executing 'install': java.io.IOException: Requested internal only, but not enough space",
                    "INSTALL_PARSE_FAILED_NO_CERTIFICATES: signatures do not match"):
            tv, said = self.run_on(AG.VERSION_CODE - 1, (f"Failure [{why}]\n" if why.startswith("INSTALL") else why), times=3)
            self.assertEqual(len(tv.did("install")), 1, why)
            self.assertFalse(tv.did("uninstall"), why)
            self.assertEqual(said[1:], ["ok", "ok"])            # the old one is started

    def test_a_lost_connection_is_tried_again(self):
        tv, said = self.run_on(AG.VERSION_CODE - 1, "error: device offline", "Success\n", times=2)
        self.assertEqual(len(tv.did("install")), 2)

    def test_a_question_nobody_answers_isnt_put_again_at_each_wake(self):
        AG._refused.clear()
        sent = []

        def tv(ip, args, t):
            if args[0] == "install":
                sent.append(args)
                raise subprocess.TimeoutExpired(args, t)
            return FakeAdb(AG.VERSION_CODE - 1)(args, t)
        with self.assertRaises(subprocess.TimeoutExpired):
            AG.ensure(tv, "192.0.2.10", sdk=30)
        self.assertEqual(AG.ensure(tv, "192.0.2.10", sdk=30), "ok")
        self.assertEqual(len(sent), 1)

    def test_an_apk_with_an_old_code_isnt_sent_for_ever(self):
        tv, said = self.run_on(AG.VERSION_CODE - 1, "Success\n", times=3)
        self.assertEqual(len(tv.did("install")), 1)

    def test_only_another_key_replaces_it(self):
        tv, said = self.run_on(AG.VERSION_CODE - 1, "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package app.fling.tv signatures do not match newer version; ignoring!]", "Success\n")
        self.assertEqual((said, len(tv.did("uninstall"))), (["ok"], 1))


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
