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



class SystemLanguage(unittest.TestCase):
    """"As the system": the display language, not the regional format; the next preferred language
    when the first has no translation; English when none has."""

    def _code(self, ui, fmt="", env=None):
        from unittest import mock
        import fling_langs as L
        with mock.patch.object(L, "_windows_ui_languages", return_value=list(ui)), \
                mock.patch.object(L, "_windows_format_locale", return_value=fmt), \
                mock.patch.object(L._locale, "getlocale", return_value=(None, None)), \
                mock.patch.dict(L.os.environ, env or {}, clear=True):
            return L.system_code()

    def test_display_language_wins_over_the_regional_format(self):
        self.assertEqual(self._code(["en-US"], fmt="ru-RU"), "en")
        self.assertEqual(self._code(["de-DE", "en-US"], fmt="ru-RU"), "de")

    def test_the_next_preferred_language_when_the_first_is_unknown(self):
        self.assertEqual(self._code(["xx-XX", "ru-RU"]), "ru")

    def test_english_when_nothing_matches(self):
        self.assertEqual(self._code(["xx-XX"], fmt="yy-YY"), "en")
        self.assertEqual(self._code([]), "en")

    def test_linux_reads_language_first(self):
        self.assertEqual(self._code([], env={"LANG": "ru_RU.UTF-8", "LANGUAGE": "de:en"}), "de")
        self.assertEqual(self._code([], env={"LANG": "pl_PL.UTF-8", "LC_ALL": "C"}), "pl")

if __name__ == "__main__":
    unittest.main()
