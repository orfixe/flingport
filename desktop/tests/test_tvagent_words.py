# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Fling Agent's words on the TV in other languages (android/tvagent/words.py)."""
import importlib.util
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2] / "android" / "tvagent"
_spec = importlib.util.spec_from_file_location("agent_words", AGENT / "words.py")
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)


class Words(unittest.TestCase):
    def test_russian_has_every_phrase(self):
        ru = ET.parse(AGENT / "res/values-ru/strings.xml").getroot()
        self.assertEqual({e.get("name") for e in ru}, set(W.english()))
        for e in ru:
            self.assertEqual(W.marks(e.text), W.marks(W.english()[e.get("name")]), e.get("name"))

    def test_table(self):
        en = W.english()
        x = ET.fromstring(W.table({en["undim"]: "L'image <pleine> & \"claire\"", en["hot"]: "Chaud (%1$s)", "not ours": "x"}).split("?>")[1])
        self.assertEqual({e.get("name"): e.text for e in x}, {"undim": "L\\'image <pleine> & \\\"claire\\\"", "hot": "Chaud (%1$s)"})
        self.assertEqual(W.table({}), "")
        with self.assertRaises(SystemExit):
            W.table({en["hot"]: "Chaud"})

    def test_the_packs(self):
        for f in (AGENT / "i18n").glob("*.json"):
            pack = json.loads(f.read_text(encoding="utf-8"))
            self.assertLessEqual(set(pack), set(W.english().values()), f.name)
            W.table(pack, f.stem)


if __name__ == "__main__":
    unittest.main()
