# SPDX-License-Identifier: MIT
"""One version everywhere: the PC app's VERSION is what the Android app, the Mac app, the
extension and the AUR package say too (the AUR one stayed a release behind once), and the
Android build has its "what's new" text. Run: python -m unittest discover -s desktop/tests"""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as f:
        return f.read()


def find(pattern, *parts):
    m = re.search(pattern, read(*parts), re.M)
    return m.group(1) if m else None


class Versions(unittest.TestCase):
    def setUp(self):
        self.version = find(r'^VERSION = "(.+)"', "desktop", "fling_app.py")
        self.assertTrue(self.version)

    def test_every_part_has_the_same_version(self):
        self.assertEqual(find(r'^VERSION = "(.+)"', "extension", "build.py"), self.version)
        self.assertEqual(find(r'versionName = "(.+)"', "android", "build.gradle.kts"), self.version)
        self.assertEqual(find(r"CFBundleShortVersionString</key><string>(.+?)</string>", "macos", "Info.plist"),
                         self.version)
        self.assertEqual(find(r"^pkgver=(.+)$", "linux", "aur", "PKGBUILD"), self.version)

    def test_the_linux_software_centres_list_this_release_first(self):
        # AppStream reads the newest <release> as the installed version
        self.assertEqual(find(r'<release version="([^"]+)"', "linux", "io.github.orfixe.flingport.metainfo.xml"),
                         self.version)

    def test_android_and_mac_builds_have_one_number(self):
        code = find(r"versionCode = (\d+)", "android", "build.gradle.kts")
        self.assertEqual(find(r"CFBundleVersion</key><string>(\d+)</string>", "macos", "Info.plist"), code)

    def test_the_android_build_has_its_whats_new(self):
        code = find(r"versionCode = (\d+)", "android", "build.gradle.kts")
        for lang in ("en-US", "ru-RU"):
            path = os.path.join(REPO, "android", "fastlane", "metadata", "android", lang, "changelogs", code + ".txt")
            self.assertTrue(os.path.isfile(path), path)
            self.assertTrue(read("android", "fastlane", "metadata", "android", lang, "changelogs", code + ".txt")
                            .startswith(self.version))

    def test_qt_still_runs_on_the_windows_the_setup_accepts(self):
        # Qt 6.12 is the last with Windows 10 (doc.qt.io/qt-6.12/windows.html). The build takes the newest
        # Qt it may, so without the cap the first setup after 6.13 would install there and not start.
        # Dropping Windows 10 = MinVersion in fling.iss, the README and this cap together.
        if int(find(r"^MinVersion=10\.0\.(\d+)", "windows", "fling.iss")) < 22000:
            for package in ("PyQt6", "PyQt6-Qt6"):
                self.assertRegex(read("windows", "requirements.txt"), rf"(?m)^{package}(>=[\d.]+,)?<6\.13$")


if __name__ == "__main__":
    unittest.main()
