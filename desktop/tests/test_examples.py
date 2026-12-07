# SPDX-License-Identifier: MIT
"""examples/ai: every example is run as it is written there, against a simulated TV; the models' choices are
those of the table, played by fake_claude.  Run: python -m unittest discover -s desktop/tests"""
import ast
import json
import os
import re
import subprocess
import sys
import unittest

import test_ai as TAI
import test_ai_ui as TU
import test_mcp as TM
from fake_claude import call, text

A, M = TM.A, TM.M
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.join(ROOT, "examples", "ai")
PAGES = (("ru", "README.ru.md"), ("en", "README.md"))


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def rows(page, columns):
    """The rows of the tables with this many columns whose first cell is a command."""
    out = []
    for line in read(HERE, page).splitlines():
        cells = [c.strip() for c in line.strip("|").split(" | ")]
        if line.startswith("| `") and len(cells) == columns:
            out.append([cells[0].strip("`"), *cells[1:]])
    return out


class Commands(TU.Base):
    def speak(self, lang):
        was = A.LANG
        self.addCleanup(setattr, A, "LANG", was)
        A.LANG = lang

    def test_without_an_ai(self):
        for lang, page in PAGES:
            got = rows(page, 2)
            self.assertEqual(len(got), 12, page)
            self.speak(lang)
            for say, answer in got:
                with self.subTest(say):
                    f = self.fake()
                    self.make()
                    self.say(say)
                    self.assertEqual(self.com.text.replace("\xa0", " "), answer)
                    self.assertEqual(f.paths, [])
                    self.panel.hide()

    @unittest.skipUnless(TAI.HAS_SDK, "the anthropic package is not installed")
    def test_with_an_ai(self):
        for lang, page in PAGES:
            got = rows(page, 3)
            self.assertEqual(len(got), 2, page)
            self.speak(lang)
            for say, chosen, answer in got:
                with self.subTest(say):
                    calls = []
                    for n, src in enumerate(re.findall(r"`([^`]+)`", chosen)):
                        c = ast.parse(src, mode="eval").body
                        calls.append(call(c.func.id, n, **{k.arg: ast.literal_eval(k.value) for k in c.keywords}))
                    f, s, tv = self.with_ai(calls, [text("OK")])
                    self.say(say)
                    self.assertEqual((self.com.text.replace("\xa0", " "), f.wrong), (answer, []))
                    self.panel.hide()


class Programs(TM.Base):
    def test_the_configs_are_what_the_buttons_copy(self):
        exe = r"C:\Users\YOUR-NAME\AppData\Local\Programs\Fling\Fling.exe"
        want = {n: t for n, t, _ in M.setups([exe, "mcp"])}
        for name, file in (("Claude Desktop", "claude-desktop.json"), ("LM Studio", "lm-studio.json")):
            self.assertEqual(json.loads(read(HERE, "mcp", file)), json.loads(want[name]))
        self.assertEqual(read(HERE, "mcp", "claude-code.txt").strip(), want["Claude Code"])

    @unittest.skipUnless(TM.HAS_MCP, "the mcp package is not installed")
    def test_the_script(self):
        s, tv = self.host()
        app = os.path.join(os.path.dirname(A.__file__), "fling_app.py")
        env = dict(os.environ, FLING_PROFILE=self.profile, PYTHONIOENCODING="utf-8")
        p = self.away(lambda: subprocess.run([sys.executable, os.path.join(HERE, "good_night.py"), sys.executable, app, "mcp"],
                                             env=env, capture_output=True, timeout=55))
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace")[-2000:])
        self.assertEqual(len(p.stdout.decode("utf-8").splitlines()), 2)
        self.assertEqual(tv.volume_info["level"], 15)
        self.assertAlmostEqual(s.rx.sleep_left, 45 * 60, delta=60)


class Links(unittest.TestCase):
    def test_every_file_linked_is_there(self):
        for page in ("docs/ai.md", "docs/ai.ru.md", "examples/ai/README.md", "examples/ai/README.ru.md"):
            for to in re.findall(r"\]\(([^)#]+)\)", read(ROOT, page)):
                self.assertTrue(to.startswith("http") or os.path.exists(os.path.join(ROOT, os.path.dirname(page), to)), (page, to))


if __name__ == "__main__":
    unittest.main()
