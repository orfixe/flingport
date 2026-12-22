# SPDX-License-Identifier: MIT
"""What a release offers to people: the names the installed apps and the package managers look for
stay, an old Windows is refused by the setup itself, and the notes link one file per system.
Run: python -m unittest discover -s desktop/tests"""
import os
import re
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import release_downloads as R  # noqa: E402


def read(*rel):
    with open(os.path.join(ROOT, *rel), encoding="utf-8") as f:
        return f.read()


FILES = {"Flingport-Setup-9.8.7.exe": 54 << 20, "Flingport-Setup-9.8.7-linux.run": 2 << 20,
         "Flingport-9.8.7-mac.zip": 9_567_560, "Flingport.app.zip": 9 << 20, "Flingport.apk": 2_228_131,
         "SHA256SUMS.txt": 636, "SHA256SUMS.txt.minisig": 283}


class Notes(unittest.TestCase):
    def test_one_direct_link_per_system_in_both_languages(self):
        text = R.block(FILES)
        base = "https://github.com/orfixe/flingport/releases/download/v9.8.7/"
        for name in ("Flingport-Setup-9.8.7.exe", "Flingport-9.8.7-mac.zip", "Flingport-Setup-9.8.7-linux.run",
                     "Flingport.apk"):
            self.assertEqual(text.count(f"[`{name}`]({base}{name})"), 2, name)
        self.assertEqual(len(re.findall(r"\]\(https://", text)), 8)      # nothing else is offered as a download
        self.assertIn("| 54 MB |", text)
        self.assertIn("| 2.1 MB |", text)
        self.assertIn("### 📦 Что скачать", text)

    def test_the_installers_own_files_are_explained_not_linked(self):
        text = R.block(FILES)
        self.assertIn("`Flingport.app.zip` — the Mac app for the Terminal install", text)
        self.assertIn("`SHA256SUMS.txt` — the signed checksums", text)
        self.assertNotIn("flingport-chrome", text)                        # not in this release: not mentioned
        self.assertIn("flingport-chrome-9.8.7.zip", R.block({**FILES, "flingport-chrome-9.8.7.zip": 40000}))

    def test_no_setup_no_block(self):
        with self.assertRaises(SystemExit):
            R.block({"Flingport.apk": 1})


class NamesTheInstalledAppsLookFor(unittest.TestCase):
    """Each is asked for by name by a FlingPort already on somebody's computer or phone."""

    def test_they_are_what_the_release_script_makes(self):
        ps = read("windows", "release.ps1")
        for name in ('"Flingport-Setup-$Ver.exe"', "'Flingport.apk'", "'Flingport.app.zip'", "'SHA256SUMS.txt'"):
            self.assertIn(name, ps)
        self.assertIn('Flingport-Setup-$VER-linux.run', read("linux", "make-run.sh"))
        self.assertIn('Flingport-$VER-mac.zip', read("macos", "build-installer.sh"))

    def test_and_what_the_updaters_ask_for(self):
        self.assertIn('f"Flingport-Setup-{v}.exe"', read("desktop", "fling_update.py"))
        self.assertIn('"SHA256SUMS.txt.minisig"', read("desktop", "fling_update.py"))
        self.assertIn('"Flingport.apk".equals(n)', read("android", "flavors", "github", "java", "app", "fling", "Updater.java"))
        self.assertIn('fetch "$BASE/Flingport.app.zip"', read("macos", "install.sh"))
        self.assertIn("Flingport-#{version}-mac.zip", read("macos", "homebrew", "flingport.rb"))
        self.assertIn("Flingport-Setup-${VERSION}.exe", read("windows", "winget", "orfixe.Flingport.installer.yaml"))


class WindowsSetup(unittest.TestCase):
    def test_an_old_or_32_bit_windows_is_refused_by_the_setup(self):
        iss = read("windows", "fling.iss")
        self.assertRegex(iss, r"(?m)^MinVersion=10\.0\.17763\s*$")       # Windows 10 1809: what Qt 6 runs on
        self.assertRegex(iss, r"(?m)^ArchitecturesAllowed=x64compatible\s*$")
        for lang in ("ru", "en"):
            self.assertIn(f"{lang}.WinVersionTooLowError=", iss)
            self.assertIn(f"{lang}.OnlyOnTheseArchitectures=", iss)
        self.assertIn("10 (1809+)", read("README.md"))


if __name__ == "__main__":
    unittest.main()
