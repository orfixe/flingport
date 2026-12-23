# SPDX-License-Identifier: MIT
"""What a release offers to people: the names the installed apps and the package managers look for
stay, an old Windows is refused by the setup itself, and the notes link one file per system.
Run: python -m unittest discover -s desktop/tests"""
import os
import re
import subprocess
import sys
import tempfile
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


class SignedList(unittest.TestCase):
    def written(self, *names) -> dict:
        """The list release.ps1's own lines write for a folder with these files: name → SHA-256."""
        script = read("windows", "release.ps1")
        a = script.index("  $Sums = Join-Path $Rel 'SHA256SUMS.txt'")
        code = script[a:script.index("$env:FLING_SIGN_PASSWORD = $SignPw", a)]
        with tempfile.TemporaryDirectory() as d:
            for name in names:
                with open(os.path.join(d, name), "wb") as f:
                    f.write(name.encode())
            env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}     # PowerShell 7's breaks 5.1
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                f"$ErrorActionPreference='Stop'; $Rel='{d}'; $Ver='9.8.7'\n{code}"],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(d, "SHA256SUMS.txt"), encoding="utf-8") as f:
                got = [line.split("  ") for line in f.read().splitlines()]
        self.assertTrue(all(len(x) == 2 for x in got), got)
        return {n: h for h, n in got}

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
    def test_the_setup_is_listed_under_both_names(self):
        """The guard of 0.13.0 to 0.13.6 looks for the updater's own name, Fling-Setup-<v>.exe, and stops the
        update when the signed list has only the release's name. The lines of release.ps1 are run as they are."""
        sums = self.written("Flingport-Setup-9.8.7.exe", "Flingport-Setup-9.8.7-linux.run", "Flingport.apk")
        self.assertEqual(sorted(sums), ["Fling-Setup-9.8.7.exe", "Flingport-Setup-9.8.7-linux.run",
                                        "Flingport-Setup-9.8.7.exe", "Flingport.apk"])
        self.assertEqual(sums["Fling-Setup-9.8.7.exe"], sums["Flingport-Setup-9.8.7.exe"])

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
    def test_and_when_the_setup_is_the_only_file(self):
        """So in update-check.ps1. One line is no array to PowerShell: -match then says True instead of the line."""
        sums = self.written("Flingport-Setup-9.8.7.exe")
        self.assertEqual(sorted(sums), ["Fling-Setup-9.8.7.exe", "Flingport-Setup-9.8.7.exe"])
        self.assertEqual(sums["Fling-Setup-9.8.7.exe"], sums["Flingport-Setup-9.8.7.exe"])


class GuardsWord(unittest.TestCase):
    """fling-guard.exe is a window program: PowerShell doesn't wait for one called bare, $LASTEXITCODE keeps the
    value of the program before it, and the release's last check of its own signatures could not fail."""

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell")
    def test_a_refusal_stops_the_release(self):
        script = read("windows", "release.ps1")
        a = script.index("  Write-Host '==> check'")
        code = script[a:script.index("  # winget, Homebrew and F-Droid", a)]
        good = ("OK: signed", 0), ("signed list: Flingport 9.8.7 windows-x64 (3 files)", 0)
        for said, stops in ((good, False), ((("NOT VALID", 1), good[1]), True), ((good[0], ("CHANGED  a.txt", 1)), True),
                            ((good[0], ("UNSIGNED list (the signature does not match): Flingport 9.8.7", 0)), True)):
            with self.subTest(said), tempfile.TemporaryDirectory() as d:
                (v, vc), (c, cc) = said
                with open(os.path.join(d, "fling-guard.cmd"), "w", encoding="ascii") as f:
                    f.write(f"@if %1==verify (echo {v.replace('(', '^(').replace(')', '^)')}& exit /b {vc})\n"
                            f"@echo {c}\n@exit /b {cc}\n")
                mac = os.path.join(ROOT, "windows", "mac-files.ps1")
                env = {k: x for k, x in os.environ.items() if k.upper() != "PSMODULEPATH"}
                r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                                    f"$ErrorActionPreference='Stop'; . '{mac}'; $Bin='{d}'; $Repo='{d}'; $Sums='x'\n"
                                    + code.replace("fling-guard.exe", "fling-guard.cmd") + "\n'WENT ON'"],
                                   capture_output=True, text=True, timeout=60, env=env)
                self.assertEqual("WENT ON" not in r.stdout, stops, r.stdout + r.stderr)

    def test_no_script_calls_the_guard_bare(self):
        folder = os.path.join(ROOT, "windows")
        for name in sorted(n for n in os.listdir(folder) if n.endswith(".ps1")):
            for line in read("windows", name).splitlines():
                if re.search(r"(&|\bRun) \(?[^#]*fling-guard\.exe['\"]", line):
                    with self.subTest(name, line=line.strip()):
                        self.assertRegex(line, r"Invoke-Said \{|\| ")

    def test_a_release_needs_the_update_check(self):
        script = read("windows", "release.ps1")
        self.assertIn("--workflow windows-setup.yml --commit $sha", script)
        self.assertLess(script.index("windows-setup.yml"), script.index("Read-Host"))      # before the key is asked for


if __name__ == "__main__":
    unittest.main()
