# SPDX-License-Identifier: MIT
"""The words of the mini apps' cards (mm/runtime/words): every language of the app, every line of FlingPort's
own cards, the same placeholders. Run: python -m unittest discover -s desktop/tests"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
DESKTOP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DESKTOP))
import fling_langs  # noqa: E402
import fling_minicards as MC  # noqa: E402

RUNTIME = DESKTOP / "mm" / "runtime"
MODULES = DESKTOP / "mm" / "modules"
CODES = [c for c, _, _ in fling_langs.LANGS]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fields(line):
    return sorted(re.findall(r"\{\w+\}", line))


class CardWords(unittest.TestCase):
    def setUp(self):
        self.lines = {}                                      # English line → the card that says it
        for path in MODULES.glob("MMM-FlingPort*/translations/en.json"):
            for line in read(path).values():
                self.lines[line] = path.parts[-3]
        main = (RUNTIME / "main.js").read_text(encoding="utf-8")
        self.messages = re.findall(r'^\t(?:missing|crash|bridge): "(.+?)",?$', main, re.M)
        self.listed = re.search(r'const LANGUAGES = "(.+?)"', main)[1].split()

    def test_the_page_knows_the_apps_languages(self):
        self.assertEqual(sorted(self.listed), sorted(CODES))
        self.assertEqual({p.stem for p in (RUNTIME / "words").glob("*.json")}, set(CODES) - {"en"})

    def test_every_line_in_every_language(self):
        self.assertEqual(len(self.messages), 3)
        for code in CODES:
            if code == "en":
                continue
            words = read(RUNTIME / "words" / f"{code}.json")
            need = [*self.messages, *(() if code == "ru" else self.lines)]     # Russian is in the modules themselves
            self.assertEqual([x for x in need if not words.get(x, "").strip()], [], code)
            for line, said in words.items():
                self.assertEqual(fields(line), fields(said), (code, line))

    def test_russian_has_every_key(self):
        for path in MODULES.glob("MMM-FlingPort*/translations/en.json"):
            en, ru = read(path), read(path.with_name("ru.json"))
            self.assertEqual(set(en), set(ru), path)
            for key in en:
                self.assertEqual(fields(en[key]), fields(ru[key]), (path, key))

    def test_the_forms_read_the_same_words(self):
        # a card's name now, and one of a card added before 0.13.5
        for name, old in (("MMM-FlingPortVolume",) * 2, ("MMM-FlingPortFavorites", "MMM-FlingportFavorites")):
            en = MC.own_words(name, "en")
            self.assertTrue(en, name)
            for code in ("de", "ar", "kk"):
                known = read(RUNTIME / "words" / f"{code}.json")
                self.assertEqual(MC.own_words(old, code), {k: known[v] for k, v in en.items()})
        self.assertEqual(MC.own_words("MMM-FlingPortVolume", "xx"),
                         MC.own_words("MMM-FlingPortVolume", "en"))              # no such language: English

    def test_magicmirrors_own_words_are_there(self):
        main = (RUNTIME / "main.js").read_text(encoding="utf-8")
        codes = re.search(r'translations = Object\.fromEntries\("(.+?)"', main)[1].split()
        self.assertEqual({p.stem for p in (RUNTIME / "translations").glob("*.json")}, set(codes))
        for code in codes:
            self.assertIn("TODAY", read(RUNTIME / "translations" / f"{code}.json"), code)

    def test_the_copy_for_the_mac_is_the_same(self):
        other = DESKTOP.parent / "widgets" / "mm-runtime" / "runtime"
        if not other.is_dir():
            self.skipTest("only in the repository")
        mine = {p.relative_to(RUNTIME): p.read_bytes().replace(b"\r", b"") for p in RUNTIME.rglob("*") if p.is_file()}
        theirs = {p.relative_to(other): p.read_bytes().replace(b"\r", b"") for p in other.rglob("*") if p.is_file()}
        self.assertEqual([str(p) for p in mine.keys() | theirs.keys() if mine.get(p) != theirs.get(p)], [])


if __name__ == "__main__":
    unittest.main()
