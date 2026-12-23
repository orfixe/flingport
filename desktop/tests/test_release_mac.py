# SPDX-License-Identifier: MIT
"""windows/release.ps1 signs the Mac files only with a proof of where they came from (windows/mac-files.ps1).
Fake `gh` and guard, a repository of its own; no network, no key, no release."""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PS1 = os.path.join(ROOT, "windows", "mac-files.ps1")
VER = "9.8.7"


def git(repo, *a) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.autocrlf=false",
                           "-c", "commit.gpgsign=false", *a], env=env, capture_output=True, text=True, check=True).stdout.strip()


def git_bash() -> str | None:
    """Git's own bash: plain "bash" on Windows is WSL's."""
    if sys.platform != "win32":
        return shutil.which("bash")
    here = os.path.dirname(shutil.which("git") or "")
    return next((p for up in ("..", os.path.join("..", ".."))
                 if os.path.exists(p := os.path.abspath(os.path.join(here, up, "bin", "bash.exe")))), None)


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.repo = os.path.join(d.name, "repo")
        self.dist = os.path.join(self.repo, "macos", "dist")
        os.makedirs(os.path.join(self.repo, "macos", "tools"))
        os.makedirs(self.dist)
        self.write("repo/.gitignore", b"macos/dist/\n")
        self.write("repo/macos/Info.plist", f"<dict>\n <key>CFBundleShortVersionString</key><string>{VER}</string>\n</dict>".encode())
        git(self.repo, "init", "-q")
        self.sha = self.commit("one")
        self.app = self.write("repo/macos/dist/Fling.app.zip", b"the app")
        self.inst = self.installer(b"the app")

    def write(self, name, data: bytes) -> str:
        p = os.path.join(self.dir, *name.split("/"))
        with open(p, "wb") as f:
            f.write(data)
        return p

    def commit(self, why) -> str:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", why)
        return git(self.repo, "rev-parse", "HEAD")

    def installer(self, app: bytes) -> str:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("FlingPort Installer.app/Contents/Info.plist", "x")
            z.writestr("FlingPort Installer.app/Contents/Resources/Flingport.app.zip", app)
        return self.write(f"repo/macos/dist/Flingport-{VER}-mac.zip", b.getvalue())


@unittest.skipUnless(sys.platform == "win32", "release.ps1 runs on Windows")
class Proofs(Files):
    def ps(self, body: str) -> tuple[bool, str]:
        p = self.write("t.ps1", ("\ufeff$ErrorActionPreference = 'Stop'\n"
                                 "$env:PSModulePath = \"$env:SystemRoot\\System32\\WindowsPowerShell\\v1.0\\Modules\"\n"
                                 f". '{PS1}'\n{body}\n'FINE'\n").encode())
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", p], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL)
        said = " ".join((r.stdout + r.stderr).split())
        return "FINE" in r.stdout, said

    def refused(self, body, why):
        ok, said = self.ps(body)
        self.assertFalse(ok, said)
        self.assertIn("Mac files not signed", said)
        self.assertIn(why, said.replace(" ", "") if " " not in why else said)

    def code(self) -> str:
        return self.ps(f"Get-MacCode '{self.app}' '{self.inst}' '{VER}' '{self.sha}'")[1].split()[0]

    def given(self, code, commit=None):
        return f"Confirm-MacCode '{self.app}' '{self.inst}' '{VER}' '{self.repo}' '{commit or self.sha}' '{code}'"

    def test_the_mac_s_own_code(self):
        code = self.code()
        self.assertTrue(self.ps(self.given("-".join(code[i:i + 4] for i in range(0, 24, 4)).upper()))[0])
        self.refused(f"Confirm-MacCode '{self.app}' '{self.inst}' '{VER}' '{self.repo}' '' ''", "release-code.sh")
        self.refused(self.given("0" * 24), "the code")
        self.write("repo/macos/dist/Fling.app.zip", b"another app")
        self.refused(self.given(code), "the code")

    def test_the_commit_must_be_the_release_s(self):
        code = self.code()
        self.write("repo/README.md", b"docs only")
        self.commit("not the Mac's")
        self.assertTrue(self.ps(self.given(code))[0])
        self.write("repo/LICENSE", b"goes into the app")
        self.commit("the Mac's")
        self.refused(self.given(code), "commit")
        self.refused(self.given(code, "f" * 40), "commit")
        self.refused(self.given(code, "main; x"), "commit")

    def test_mac_and_pc_make_the_same_code(self):
        sh = git_bash()
        if not sh:
            self.skipTest("no bash")

        def run():
            return subprocess.run([sh, os.path.join(ROOT, "macos", "tools", "release-code.sh").replace("\\", "/")],
                                  env={**os.environ, "FLING_ROOT": self.repo.replace("\\", "/"), "PYTHON": sys.executable.replace("\\", "/")}, capture_output=True, text=True,
                                  timeout=60, stdin=subprocess.DEVNULL)
        self.assertNotEqual(run().returncode, 0)                       # build.sh noted no commit
        self.write("repo/macos/dist/commit.txt", self.sha.encode() + b"\n")
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        _, commit, _, code = r.stdout.split()
        self.assertEqual((commit, code.replace("-", "")), (self.sha, self.code()))
        self.write("repo/stray.txt", b"x")
        self.assertNotEqual(run().returncode, 0)

    def test_github_s_word(self):
        fake = ("function gh { Write-Host ($args -join ' '); $global:LASTEXITCODE = %d; if (%d) { Write-Error 'no attestations' } }\n"
                f"Confirm-MacAttested @('{self.app}', '{self.inst}') '{self.sha}'")
        ok, said = self.ps(fake % (0, 0))
        self.assertTrue(ok, said)
        for part in ("attestation verify", "--repo orfixe/flingport ", f"--source-digest {self.sha}", "--deny-self-hosted-runners",
                     "--signer-workflow orfixe/flingport/.github/workflows/macos-fling.yml"):
            self.assertEqual(said.count(part), 2, part)                 # both files
        self.refused(fake % (1, 1), "run macos-fling.yml again")

    def test_an_earlier_release(self):
        with open(self.app, "rb") as f:
            line = f"{hashlib.sha256(f.read()).hexdigest()}  Fling.app.zip\n"
        self.write("repo/macos/dist/SHA256SUMS.txt", line.encode())
        guard = self.write("guard.cmd", f"@echo trusted comment: fling-release version={VER}\r\n@exit /b 0\r\n".encode())
        bad = self.write("bad.cmd", b"@echo NOT VALID 1>&2\r\n@exit /b 1\r\n")
        call = "Confirm-MacSigned '{}' '{}' @('{}') '{}'"
        self.assertTrue(self.ps(call.format(self.dist, "v" + VER, self.app, guard))[0])
        self.refused(call.format(self.dist, "v" + VER, self.app, bad), "release key")
        self.refused(call.format(self.dist, "v1.0.0", self.app, guard), "version")
        self.refused(call.format(self.dist, "v" + VER, self.inst, guard), "signed list")
        self.write("repo/macos/dist/Fling.app.zip", b"swapped")
        self.refused(call.format(self.dist, "v" + VER, self.app, guard), "signed list")

    def test_installer_and_app_are_one_build(self):
        self.assertTrue(self.ps(f"Confirm-MacPair '{self.app}' '{self.inst}'")[0])
        self.installer(b"another app")
        self.refused(f"Confirm-MacPair '{self.app}' '{self.inst}'", "two builds")


class Wiring(unittest.TestCase):
    """Each way a Mac file gets into dist/release goes through its check before the list is signed."""

    def read(self, *p):
        with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
            return f.read()

    def test_release_script(self):
        ps = self.read("windows", "release.ps1")
        sign = ps.index("fling-sign.exe') sign $Sums")
        for call in ("Confirm-MacCode $app", "Confirm-MacAttested @($app, $inst) $r.headSha", "Confirm-MacSigned $from $MacFrom"):
            self.assertEqual(ps.count(call), 1, call)
            self.assertLess(ps.index(call), sign)

    def test_the_workflow_attests_what_is_signed(self):
        y = self.read(".github", "workflows", "macos-fling.yml")
        build, attest = y.split("\n  attest:\n")
        self.assertNotIn("id-token", build)                       # not while upstream's code and tests run
        for part in ("needs: build", "id-token: write", "attestations: write", "files/Fling.app.zip", "files/Flingport-*-mac.zip"):
            self.assertIn(part, attest)


if __name__ == "__main__":
    unittest.main()
