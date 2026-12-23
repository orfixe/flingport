# SPDX-License-Identifier: MIT
"""The pale "partial" beside a language whose pack is not whole: counted from the pack, shown in the
panel's menu, Settings → General and the first-run window, and never a part of what is saved.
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

from PyQt6 import sip  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel  # noqa: E402

import fling_app as F  # noqa: E402
import fling_i18n_packs as PK  # noqa: E402
import fling_langs as L  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_welcome as W  # noqa: E402

APP = QApplication.instance() or QApplication([])


def half_packs(case, *codes):
    """Cut the packs of `codes` to half for one test: the real ones are whole or not as they come."""
    cut = {c: dict(list(PK.PACKS.get(c, {}).items())[::2]) for c in codes}
    p = mock.patch.dict(PK.PACKS, cut)
    p.start()
    F._COVER.clear()
    case.addCleanup(F._COVER.clear)
    case.addCleanup(p.stop)


class Coverage(unittest.TestCase):
    def test_counted_from_the_pack(self):
        full = {"a", "b", "c", "d"}
        self.assertEqual(L.coverage("de", {"a": "x", "b": "y", "zz": "not a text of ours"}, full), 0.5)
        self.assertEqual(L.coverage("de", {"a": "x", "b": ""}, full), 0.25)      # an empty one is not a translation
        self.assertEqual(L.coverage("de", {}, full), 0.0)
        self.assertEqual(L.coverage("de", None, set()), 0.0)
        self.assertEqual(L.coverage("ru", {}, full), 1.0)                         # the source
        self.assertEqual(L.coverage("en", {}, full), 1.0)

    def test_threshold(self):
        full = {str(i) for i in range(100)}
        pack = {str(i): "x" for i in range(95)}
        self.assertFalse(L.partial("de", pack, full))                             # 95 % is whole
        pack.pop("0")
        self.assertTrue(L.partial("de", pack, full))

    def test_real_packs(self):
        self.assertFalse(F.lang_partial("ru"))
        self.assertFalse(F.lang_partial("en"))
        F._COVER.clear()
        full = {en for _, en in F.EN_PHRASES} | F._guide_lines()
        for code in L.CODES - set(L.WHOLE):                                       # as the pack is, not as a list says
            self.assertEqual(F.lang_partial(code), L.coverage(code, PK.get_pack(code), full) < L.PARTIAL_BELOW, code)

    def test_the_guide_counts(self):
        guide = F._guide_lines()
        self.assertGreater(len(guide), 40)       # 50 on Linux: the Windows rows are not there
        with mock.patch.dict(PK.PACKS, {"de": {k: v for k, v in PK.PACKS["de"].items() if k not in guide}}), \
                mock.patch.dict(F._COVER, clear=True):
            self.assertLess(L.coverage("de", PK.PACKS["de"], F._COVER.get("full") or
                                       ({en for _, en in F.EN_PHRASES} | guide)), 1.0)
        F._COVER.clear()

    def test_a_language_without_a_pack_is_partial(self):
        with mock.patch.dict(PK.PACKS, {"de": {}}), mock.patch.dict(F._COVER, clear=True):
            self.assertTrue(F.lang_partial("de"))
            self.assertEqual(F.lang_mark("de") != "", True)
        F._COVER.clear()

    def test_a_whole_pack_loses_the_mark(self):
        full = {en for _, en in F.EN_PHRASES} | F._guide_lines()
        with mock.patch.dict(PK.PACKS, {"de": {en: "x" for en in full}}), mock.patch.dict(F._COVER, clear=True):
            self.assertFalse(F.lang_partial("de"))
            self.assertEqual(F.lang_mark("de"), "")
        F._COVER.clear()

    def test_as_the_system(self):
        half_packs(self, "de")
        with mock.patch.object(L, "system_code", lambda: "de"):
            self.assertTrue(F.lang_partial("auto"))
        with mock.patch.object(L, "system_code", lambda: "ru"):
            self.assertFalse(F.lang_partial("auto"))

    def test_the_word_follows_the_interface(self):
        half_packs(self, "de")
        with mock.patch.object(F, "LANG", "ru"):
            self.assertEqual(F.lang_mark("de"), "частично")
        with mock.patch.object(F, "LANG", "en"):
            self.assertEqual(F.lang_mark("de"), "partial")
            self.assertEqual(F.lang_mark("en"), "")
        W.F = F
        self.assertEqual(W._mark_word("ru"), "частично")
        self.assertEqual(W._mark_word("en"), "partial")

    def test_names_and_order_untouched(self):
        self.assertEqual([n for _, n in L.choices()], [n for _, n, _ in L.ordered()])
        for _, n in L.choices(include_auto=True):
            self.assertNotIn("част", n)
            self.assertNotIn("partial", n)


class Pickers(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})
        S.F = W.F = F
        half_packs(self, "de", "fr")
        self.lang = mock.patch.object(F, "LANG", "ru")
        self.lang.start()
        self.addCleanup(self.lang.stop)

    def test_menu(self):
        m = F.LangMenu()
        acts = {}
        for code, name in L.choices():
            acts[code] = m.addAction(name)
            m.mark(acts[code], F.lang_mark(code))
        bare = m.sizeHint().width()
        m.fit()
        self.assertEqual(acts["de"].text(), "Deutsch")                            # the name alone
        self.assertEqual(m.marks().get("Deutsch"), "частично")
        self.assertNotIn("English", m.marks())
        self.assertNotIn("Русский", m.marks())
        self.assertGreater(m.minimumWidth(), bare + m.GAP)                        # room for the word
        m.grab()                                                                  # paints without an error

    def test_settings(self):
        saved = []
        w = SimpleNamespace(state=SimpleNamespace(conf={"lang": "de"}), holder=None)
        w._page = S.SettingsWindow._page
        w._hr = lambda: S.SettingsWindow._hr(w)
        w._set_lang = saved.append
        for n in ("_set_notify_tv", "_set_stay_open", "_set_tabs", "_open_climate"):
            setattr(w, n, lambda *a: None)
        with mock.patch.object(F, "login_enabled", lambda: False):
            page = S.SettingsWindow._page_general(w)
        keys = w.lang_keys
        self.assertEqual(list(keys), ["auto"] + [c for c, _, _ in L.ordered()])
        self.assertEqual(keys["de"].lang_mark, "частично")
        self.assertEqual(keys["en"].lang_mark, "")
        self.assertEqual(keys["ru"].lang_mark, "")
        self.assertIn("частично", [x.text() for x in keys["fr"].findChildren(QLabel)])
        self.assertNotIn("частично", [x.text() for x in keys["en"].findChildren(QLabel)])
        for code in ("id", "de"):                                                 # the name and the word fit the key
            words = sum(x.sizeHint().width() for x in keys[code].findChildren(QLabel))
            self.assertGreaterEqual(keys[code].minimumWidth(), words + 20)
        keys["fr"].click()
        self.assertEqual(saved, ["fr"])                                           # the code, nothing else
        said = []
        with mock.patch.object(sys, "excepthook", lambda *a: said.append(a[1])):   # closed at once: the list's
            sip.delete(page)                                                       # delayed scrolling finds nothing to do
            APP.processEvents()
        self.assertEqual(said, [])

    def test_welcome(self):
        with mock.patch.object(F, "fade_in", lambda *a, **k: None):
            w = W.Welcome("en")
            c = w.langs
            by = {c.itemData(i): i for i in range(c.count())}
            self.assertEqual(list(by), ["auto"] + [code for code, _, _ in L.ordered()])
            self.assertEqual(c.itemText(by["de"]), "Deutsch")
            self.assertEqual(c.itemData(by["de"], W.MARK_ROLE), "partial")
            self.assertFalse(c.itemData(by["en"], W.MARK_ROLE))
            self.assertFalse(c.itemData(by["ru"], W.MARK_ROLE))
            w._pick_lang("ru")
            self.assertEqual(c.itemData(by["de"], W.MARK_ROLE), "частично")
            self.assertEqual(w.lang, "ru")
            c.view().grab()
            w.deleteLater()


if __name__ == "__main__":
    unittest.main()
