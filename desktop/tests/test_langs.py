# SPDX-License-Identifier: MIT
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fling_langs as L
import fling_i18n_packs as P


class Langs(unittest.TestCase):
    def test_known_and_resolve(self):
        self.assertTrue(L.known("de"))
        self.assertFalse(L.known("xx"))
        self.assertEqual(L.from_tag("pt-BR"), "pt")
        self.assertEqual(L.from_tag("zh_CN"), "zh")
        self.assertIn(L.resolve("auto"), L.CODES)
        self.assertEqual(L.resolve("fr"), "fr")
        self.assertEqual(L.resolve("ru"), "ru")
        self.assertEqual(L.resolve("en"), "en")

    def test_packs_translate(self):
        self.assertEqual(P.translate_en("de", "Language"), "Sprache")
        self.assertTrue(P.translate_en("fr", "Skip"))
        self.assertTrue(P.WELCOME.get("de"))
        self.assertIsNone(P.translate_en("de", "___missing___"))


if __name__ == "__main__":
    unittest.main()
