# SPDX-License-Identifier: MIT
"""Every way to install FlingPort carries all it needs: a file one of them forgets is missed only by its users."""
import ast
import glob
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP, REPO = os.path.dirname(HERE), os.path.dirname(os.path.dirname(HERE))
TV_FILES = ("tv-agent.apk", "tv-icons.dex", "tv_adb_howto.webp", "tv_adb_howto_en.webp")


def text(*path):
    with open(os.path.join(REPO, *path), encoding="utf-8-sig") as f:
        return f.read()


class Packaging(unittest.TestCase):
    def test_the_tvs_files_are_in_every_installer(self):
        for name in TV_FILES:
            folder = ("assets",) if name.endswith((".apk", ".dex")) else ("res", "raw")
            self.assertTrue(os.path.isfile(os.path.join(REPO, "android", *folder, name)), name)
            for script in (("windows", "build.ps1"), ("windows", "install.ps1"), ("linux", "install.sh"),
                           ("linux", "stage-app.sh"), ("linux", "make-run.sh")):
                body = text(*script).replace("tv_adb_howto{,_en}.webp", "tv_adb_howto.webp tv_adb_howto_en.webp")
                self.assertRegex(body, rf"(?m)^[^#\n]*{re.escape(name)}", (script, name))

    def test_the_guard_has_its_name_before_it_is_listed(self):
        """Task Manager showed a bare "fling-guard.exe". Stamped after the signed list was made, it would
        differ from the list, and FlingPort would refuse to start."""
        body = text("windows", "build.ps1")
        at = [body.index(x) for x in ("'fling-guard.exe') $Out -Force", "'guard_info.py')", "manifest $Out $Ver", "'fling-sign.exe') sign")]
        self.assertEqual(at, sorted(at))

    def test_pyinstaller_finds_every_module(self):
        """It follows import lines from fling_app.py; what is imported by name only has to be listed."""
        mods = {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(DESKTOP, "*.py"))}
        listed = {m.split(".")[0] for m in re.findall(r"--hidden-import (\S+)", text("windows", "build.ps1"))} - {"PyQt6"}
        self.assertEqual(listed - mods, set())
        seen, todo = set(), {"fling_app", *listed}
        while todo:
            m = todo.pop()
            seen.add(m)
            for n in ast.walk(ast.parse(text("desktop", m + ".py"))):
                names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
                todo |= ({x.split(".")[0] for x in names} & mods) - seen
        self.assertEqual(mods - seen, set())


if __name__ == "__main__":
    unittest.main()
