# SPDX-License-Identifier: MIT
"""Where the language is chosen on the PC: the first-run window and Settings → General. Both are built
from fling_langs.LANGS, in its order; the first run shows the language the system speaks and saves
"auto" unless another one was picked; Settings keeps "As the system" first.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PyQt6.QtWidgets import QApplication, QScrollArea  # noqa: E402

import fling_app as F  # noqa: E402
import fling_i18n_packs as PK  # noqa: E402
import fling_langs as L  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_welcome as W  # noqa: E402

APP = QApplication.instance() or QApplication([])

NAMES = ["Azərbaycanca", "Bahasa Indonesia", "Čeština", "Deutsch", "English", "Español", "Français", "Italiano",
         "Magyar", "Nederlands", "Oʻzbekcha", "Polski", "Português", "Română", "Svenska", "Tiếng Việt", "Türkçe",
         "Ελληνικά", "Беларуская", "Кыргызча", "Қазақша", "Русский", "Українська", "Հայերեն", "ქართული", "العربية",
         "हिन्दी", "ไทย", "中文", "日本語", "한국어"]
# what Windows and Linux call the locale → our code
TAGS = {"kk-KZ": "kk", "kk_KZ.UTF-8": "kk", "be-BY": "be", "be_BY.UTF-8": "be", "uz-Latn-UZ": "uz", "uz_UZ.UTF-8": "uz",
        "uz-Cyrl-UZ": "uz", "az-Latn-AZ": "az", "az_AZ.UTF-8": "az", "ka-GE": "ka", "ka_GE.UTF-8": "ka", "hy-AM": "hy",
        "hy_AM.UTF-8": "hy", "ky-KG": "ky", "ky_KG.UTF-8": "ky", "Kazakh_Kazakhstan": "kk", "Belarusian_Belarus": "be",
        "Uzbek_Uzbekistan": "uz", "Azerbaijani_Azerbaijan": "az", "Georgian_Georgia": "ka", "Armenian_Armenia": "hy",
        "Kyrgyz_Kyrgyzstan": "ky", "pt-BR": "pt", "zh-Hans-CN": "zh", "en-GB": "en", "ru-RU": "ru", "uk-UA": "uk"}


def system(code):
    return mock.patch.object(L, "system_code", lambda: code)


class TheList(unittest.TestCase):
    def test_own_language_english_russian_on_top(self):
        rest = [c for c, _, _ in L.LANGS]
        for system, top in (("kk", ["kk", "en", "ru"]), ("en", ["en", "ru"]), ("ru", ["ru", "en"]), ("xx", ["en", "ru"])):
            got = [c for c, _, _ in L.ordered(system)]
            self.assertEqual(got[:len(top)], top)
            self.assertEqual(got[len(top):], [c for c in rest if c not in top])
            self.assertEqual(sorted(got), sorted(rest))

    def test_thirty_one_in_the_agreed_order(self):
        self.assertEqual([n for _, n, _ in L.LANGS], NAMES)
        self.assertEqual(len(L.CODES), 31)
        self.assertEqual(L.choices(include_auto=True)[0][0], "auto")
        self.assertEqual([c for c, _ in L.choices(include_auto=True)][1:], [c for c, _, _ in L.ordered()])

    def test_every_one_has_a_pack_and_a_flag(self):
        import fling_flags as FF
        grey = FF.flag_icon("xx").pixmap(22, 15).toImage()
        for code in L.CODES:
            if code not in L.WHOLE:
                self.assertGreater(len(PK.get_pack(code)), 1500, code)
                self.assertTrue(PK.WELCOME.get(code), code)
            self.assertNotEqual(FF.flag_icon(code).pixmap(22, 15).toImage(), grey, code)

    def test_the_system_names_every_one(self):
        for code in L.CODES:
            for tag in (code, f"{code}-XX", f"{code}_XX.UTF-8", L.ENGLISH_NAME[code] + "_Somewhere"):
                self.assertEqual(L.from_tag(tag), code, tag)
        for tag, code in TAGS.items():
            self.assertEqual(L.from_tag(tag.split(".")[0]), code, tag)

    def _system(self, ui=(), env=None):
        with mock.patch.object(L, "_windows_ui_languages", return_value=list(ui)), \
                mock.patch.object(L, "_windows_format_locale", return_value=""), \
                mock.patch.object(L._locale, "getlocale", return_value=(None, None)), \
                mock.patch.dict(L.os.environ, env or {}, clear=True):
            return L.system_code()

    def test_as_the_system(self):
        for tag, code in TAGS.items():
            if "." in tag:
                self.assertEqual(self._system(env={"LANG": tag}), code, tag)
            elif "_" not in tag:
                self.assertEqual(self._system([tag]), code, tag)
        self.assertEqual(self._system(["tg-TJ"]), "en")                 # not ours: English, not Russian
        self.assertEqual(self._system(env={"LANG": "mn_MN.UTF-8"}), "en")
        self.assertEqual(self._system(["et-EE", "kk-KZ"]), "kk")        # the next preferred one

    def test_a_saved_code_that_is_gone(self):
        with system("ka"):
            for junk in ("xx", "tlh", "", None, 5, ["de"], {"a": 1}, "auto"):
                self.assertEqual(L.resolve(junk), "ka", repr(junk))
                self.assertFalse(L.known(junk) and junk != "auto")
            self.assertEqual(L.resolve("de-DE"), "de")


class FirstRun(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})
        W.F = F
        p = mock.patch.object(F, "fade_in", lambda *a, **k: None)
        p.start()
        self.addCleanup(p.stop)

    def _open(self, saved, sys_code):
        with system(sys_code):
            w = W.Welcome(saved)
        self.addCleanup(w.deleteLater)
        return w

    def test_the_list_is_the_languages_and_nothing_else(self):
        w = self._open(None, "kk")
        c = w.langs
        # "As the system" first, then this computer's language, English, Russian, the rest: as in Settings
        self.assertEqual([c.itemData(i) for i in range(c.count())], ["auto"] + [code for code, _, _ in L.ordered("kk")])
        self.assertEqual([c.itemText(i) for i in range(c.count())][1:], [n for _, n, _ in L.ordered("kk")])
        self.assertEqual([c.itemData(i) for i in range(4)], ["auto", "kk", "en", "ru"])
        self.assertEqual(len({c.itemData(i) for i in range(c.count())}), c.count())      # no language twice
        self.assertEqual(c.itemText(0), PK.translate_en("kk", "Match system"))           # in the window's language
        self.assertLess(c.maxVisibleItems(), c.count())                          # it scrolls, not a screen-high list

    def test_the_detected_language_is_selected_and_shown(self):
        for code in ("kk", "ru", "de", "hy"):
            w = self._open(None, code)
            self.assertEqual(w.langs.currentData(), "auto")                       # nothing chosen: "as the system" is on
            self.assertEqual(w.lang, code)                                        # …and the window speaks the system's
            self.assertEqual(w.title.text(), w._s("title"))
        self.assertEqual(self._open("auto", "ka").langs.currentData(), "auto")
        self.assertEqual(self._open("gone", "ka").langs.currentData(), "auto")    # a code we no longer have
        w = self._open(None, "en")                                                # the system's is not ours
        self.assertEqual(w.langs.currentText(), "Match system")
        self.assertEqual(w.title.text(), W.UI["title"][1])
        self.assertEqual(self._open(None, "ru").langs.currentText(), "Как в системе")

    def test_as_the_system_applies_at_once(self):
        w = self._open("de", "kk")
        by = {w.langs.itemData(i): i for i in range(w.langs.count())}
        self.assertEqual(w.langs.currentData(), "de")
        with system("kk"):
            w.langs.setCurrentIndex(by["auto"])                                   # as a click in the list does
        self.assertEqual((w.lang, w.pref), ("kk", "auto"))
        self.assertEqual(w.langs.currentData(), "auto")                           # the row stays where it was put
        self.assertEqual(w.title.text(), PK.WELCOME["kk"]["title"])
        self.assertEqual(w.langs.itemText(0), PK.translate_en("kk", "Match system"))
        w._finish(skipped=False)
        self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "auto")
        w = self._open(None, "kk")                                                # the system's own, picked by hand
        w.langs.setCurrentIndex(by["kk"])
        self.assertEqual((w.lang, w.pref, w.langs.currentData()), ("kk", "kk", "kk"))

    def test_nothing_changed_stays_as_the_system(self):
        for saved in (None, "auto", "gone", 7):
            w = self._open(saved, "kk")
            w._finish(skipped=False)
            self.assertEqual(w.result, {"lang": "kk", "pref": "auto", "skipped": False}, repr(saved))
            self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "auto")
        w = self._open(None, "kk")
        w._finish(skipped=True)
        self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "auto")

    def test_a_picked_language_is_saved_by_its_code(self):
        w = self._open(None, "kk")
        by = {w.langs.itemData(i): i for i in range(w.langs.count())}
        w.langs.setCurrentIndex(by["ka"])                                         # as a click in the list does
        self.assertEqual(w.lang, "ka")
        w._finish(skipped=False)
        self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "ka")
        w = self._open(None, "kk")                                                # away and back: chosen by hand now
        w.langs.setCurrentIndex(by["de"])
        w.langs.setCurrentIndex(by["kk"])
        w._finish(skipped=True)
        self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "kk")

    def test_a_saved_choice_is_kept(self):
        w = self._open("de", "kk")
        self.assertEqual(w.langs.currentData(), "de")
        w._finish(skipped=False)
        self.assertEqual(W.after_welcome({}, w.result, "0.13.6")["lang"], "de")

    def test_an_older_result_without_pref(self):
        self.assertEqual(W.after_welcome({}, {"lang": "en", "skipped": True}, "0.13.3")["lang"], "en")


class Settings(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})
        S.F = F

    def _page(self, saved):
        self.saved = []
        w = SimpleNamespace(state=SimpleNamespace(conf={"lang": saved} if saved is not None else {}), holder=None)
        w._page = S.SettingsWindow._page
        w._hr = lambda: S.SettingsWindow._hr(w)
        w._save = lambda **kw: self.saved.append(kw)
        w._restart_into = lambda page: None
        w._set_lang = lambda code: S.SettingsWindow._set_lang(w, code)
        for n in ("_set_notify_tv", "_set_stay_open", "_set_compact", "_set_tabs", "_open_climate"):
            setattr(w, n, lambda *a: None)
        with mock.patch.object(F, "login_enabled", lambda: False), system("kk"):
            page = S.SettingsWindow._page_general(w)
        self.addCleanup(page.deleteLater)
        return w, page

    def test_as_the_system_first_then_the_list(self):
        w, page = self._page("de")
        self.assertEqual(list(w.lang_keys), ["auto"] + [c for c, _, _ in L.ordered("kk")])
        self.assertEqual([k.lang_name for k in w.lang_keys.values()][1:], [n for _, n, _ in L.ordered("kk")])
        self.assertEqual([c for c, k in w.lang_keys.items() if k.lang_on], ["de"])
        area = next(a for a in page.findChildren(QScrollArea) if w.lang_keys["de"] in a.widget().findChildren(type(w.lang_keys["de"])))
        self.assertLessEqual(area.height(), 260)                                  # a list that scrolls, not 16 rows tall
        self.assertGreater(area.widget().sizeHint().height(), area.height())

    def test_the_current_one_is_marked(self):
        for saved, on in ((None, "auto"), ("auto", "auto"), ("ka", "ka"), ("gone", "auto"), (5, "auto"), ("de-DE", "de")):
            w, _ = self._page(saved)
            self.assertEqual([c for c, k in w.lang_keys.items() if k.lang_on], [on], repr(saved))

    def test_a_key_saves_its_code(self):
        w, _ = self._page("de")
        w.lang_keys["hy"].click()
        w.lang_keys["auto"].click()
        self.assertEqual(self.saved, [{"lang": "hy"}, {"lang": "auto"}])
        S.SettingsWindow._set_lang(w, "gone")
        self.assertEqual(self.saved[-1], {"lang": "auto"})


if __name__ == "__main__":
    unittest.main()
