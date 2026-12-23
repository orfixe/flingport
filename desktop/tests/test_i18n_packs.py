# SPDX-License-Identifier: MIT
"""Desktop language packs: UTF-8 JSON, keys that exist in the UI, matching placeholders,
no empty or junk strings; missing keys fall back to English; 0.13.4 lang prefs still resolve."""
from __future__ import annotations

import ast
import json
import os
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent
ROOT = DESKTOP.parent
I18N = DESKTOP / "i18n"

sys.path.insert(0, str(DESKTOP))

import fling_i18n_packs as P  # noqa: E402
import fling_langs as L  # noqa: E402

PACK_CODES = [c for c, _, _ in L.LANGS if c not in ("en", "ru")]
PH_RE = re.compile(r"\{[^{}]+\}|%\.\d+[sdif]|%[sdif]|%\d+\$[sdif]")
HTML_RE = re.compile(r"</?[a-zA-Z][^>]*>|\*\*|```|\[[^\]]+\]\([^)]+\)")
WELCOME_KEYS = ("title", "body", "lang", "start", "skip")
# UTF-8 read as Latin-1/CP1252 and saved again, and the replacement character
MOJIBAKE_RE = re.compile("[\u00c2\u00c3][\u0080-\u00bf]|\u00e2\u20ac|[\u00d0\u00d1][\u0080-\u00bf]|\ufffd|\u00ef\u00bf\u00bd")
CJK = ("zh", "ja", "ko")


def _unescape(s: str) -> str:
    return s.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")


def ui_keys() -> set[str]:
    keys: set[str] = set()
    for p in DESKTOP.rglob("*.py"):
        if "i18n" in p.parts or "tests" in p.parts:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        listed = {id(e) for n in ast.walk(tree) if isinstance(n, ast.List) for e in n.elts}
        for node in ast.walk(tree):
            if isinstance(node, ast.Tuple) and len(node.elts) == 2:
                a, b = node.elts
                if isinstance(a, ast.Constant) and isinstance(b, ast.Constant):
                    if isinstance(a.value, str) and isinstance(b.value, str):
                        keys.add(a.value)
                        keys.add(b.value)
                # in a list of phrases the Russian side may be a name: (HTTP_NOTE, "This address…")
                elif isinstance(a, (ast.Name, ast.Subscript, ast.Attribute)) and isinstance(b, ast.Constant) \
                        and isinstance(b.value, str) and id(node) in listed:
                    keys.add(b.value)
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                if name in {"tr", "trf"} and node.args:
                    a0 = node.args[0]
                    if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                        keys.add(a0.value)
    keys.update(
        [
            "Welcome to FlingPort",
            "Videos and tabs on the TV, the TV's remote on your computer.",
            "Language",
            "Get started",
            "Skip",
            "Как в системе",
            "Match system",
        ]
    )
    for catalog in (DESKTOP / "mm" / "modules").glob("*.json"):        # the line about each bundled mini app
        for m in json.loads(catalog.read_text(encoding="utf-8")).get("modules", []):
            keys.update(m.get("desc", {}).values())
    for words in (DESKTOP / "mm" / "modules").glob("MMM-FlingPort*/translations/en.json"):     # and what the card itself says
        keys.update(json.loads(words.read_text(encoding="utf-8")).values())
    import fling_help as H                 # the guide: a whole English line is the key
    for windows in (False, True):
        for t in H.topics("en", windows):
            keys.add(t["title"])
            keys.add(t["title"].split(" — ", 1)[0])
            for _n, line in t["lines"]:
                keys.add(line)
    swift_tr = re.compile(r'\btr(?:f)?\(\s*"((?:[^"\\]|\\.)*)"')
    swift_key = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*:', re.M)
    mac = ROOT / "macos" / "Sources"
    if mac.is_dir():
        for p in mac.rglob("*.swift"):
            text = p.read_text(encoding="utf-8")
            for rx in (swift_tr, swift_key):
                for m in rx.finditer(text):
                    keys.add(_unescape(m.group(1)))
    java_e = re.compile(r'\be\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)"', re.S)
    ljava = ROOT / "android" / "src" / "app" / "fling" / "L.java"
    if ljava.is_file():
        text = ljava.read_text(encoding="utf-8")
        for m in java_e.finditer(text):
            keys.add(_unescape(m.group(1)))
            keys.add(_unescape(m.group(2)))
    return {k for k in keys if k and not k.startswith("_")}


class PackFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = ui_keys()
        cls.packs = sorted(p for p in I18N.glob("*.json") if not p.name.startswith("_"))

    def test_a_pack_for_every_language(self):
        self.assertEqual(sorted(p.stem for p in self.packs), sorted(PACK_CODES))
        leftovers = [p.name for p in I18N.iterdir() if p.name.startswith("_")]
        self.assertEqual(leftovers, [], "generator / seed files must not live in desktop/i18n")

    def test_each_pack(self):
        for path in self.packs:
            with self.subTest(pack=path.name):
                raw = path.read_bytes()
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "BOM")
                self.assertFalse(raw.startswith((b"\xff\xfe", b"\xfe\xff")), "UTF-16")
                text = raw.decode("utf-8")
                self.assertNotIn("\x00", text)
                data = json.loads(text)
                self.assertIsInstance(data, dict)
                self.assertEqual(data.get("code"), path.stem)
                by = data.get("by_en")
                self.assertIsInstance(by, dict)
                self.assertGreater(len(by), 50)
                welcome = data.get("welcome")
                self.assertIsInstance(welcome, dict)
                for wk in WELCOME_KEYS:
                    wv = welcome.get(wk)
                    self.assertIsInstance(wv, str, wk)
                    self.assertTrue(wv.strip(), wk)
                for k, v in by.items():
                    self.assertIsInstance(k, str)
                    self.assertIsInstance(v, str)
                    self.assertTrue(v.strip(), f"empty: {k!r}")
                    self.assertIn(k, self.ui, f"key not in UI code: {k!r}")
                    self.assertEqual(
                        Counter(PH_RE.findall(k)),
                        Counter(PH_RE.findall(v)),
                        f"placeholders differ: {k!r} -> {v!r}",
                    )
                    if HTML_RE.search(v) and not HTML_RE.search(k):
                        self.fail(f"HTML/markdown junk: {k!r} -> {v!r}")
                    if (v.rstrip().endswith("...") or v.rstrip().endswith("…")) and not (
                        k.rstrip().endswith("...") or k.rstrip().endswith("…")
                    ):
                        self.fail(f"truncated: {k!r} -> {v!r}")
                    # a label that begins with a tag is drawn as rich text: no "<" the source has not
                    self.assertEqual((k.count("<"), k.count(">")), (v.count("<"), v.count(">")), f"angle brackets: {k!r}")
                    self.assertEqual((k.count("%"), k.count("{"), k.count("}"), k.count("\n")),
                                     (v.count("%"), v.count("{"), v.count("}"), v.count("\n")), f"format marks: {k!r}")
                    self.assertFalse(any(ord(c) < 32 and c != "\n" for c in v), f"control character: {k!r}")
                    self.assertEqual(len(k) - len(k.lstrip()), len(v) - len(v.lstrip()), f"leading space: {k!r}")
                    if path.stem not in CJK or not v.endswith("\uff1a"):     # the wide colon has its own gap
                        self.assertEqual(len(k) - len(k.rstrip()), len(v) - len(v.rstrip()), f"trailing space: {k!r}")
                    for name in re.findall(r"(?i)fling ?port", v):
                        self.assertTrue(name == "FlingPort" or name in k, f"the name is FlingPort: {k!r} -> {v!r}")
                for where, v in list(by.items()) + [("welcome." + wk, welcome[wk]) for wk in WELCOME_KEYS]:
                    self.assertIsNone(MOJIBAKE_RE.search(v), f"broken encoding: {where!r} -> {v!r}")
                    self.assertNotIn("<", welcome["title"] + welcome["body"])
                self.assertIn("FlingPort", welcome["title"])


class FallbackAndPrefs(unittest.TestCase):
    def test_missing_key_is_english(self):
        self.assertIsNone(P.translate_en("de", "___no_such_fling_string___"))
        self.assertEqual(P.translate_en("de", "Language"), "Sprache")
        self.assertIsNone(P.translate_en("en", "Language"))
        self.assertIsNone(P.translate_en("ru", "Language"))

    def test_spaces_and_the_key_in_brackets_stay(self):
        """A button with an icon says " Type text", a tooltip ends in its key: the pack has the phrase."""
        self.assertEqual(P.translate_ui("de", "Language"), "Sprache")
        self.assertEqual(P.translate_ui("de", " Language"), " Sprache")
        self.assertEqual(P.translate_ui("de", "Language  (Ctrl+L)"), "Sprache  (Ctrl+L)")
        self.assertEqual(P.translate_ui("de", " Language  (Ctrl+L) "), " Sprache  (Ctrl+L) ")
        self.assertEqual(P.translate_ui("de", "Language ▾"), "Sprache ▾")
        for missing in ("___no_such_fling_string___", " ___no___  (X)", "Language (Ctrl+L)", "  ", "(X)  (Y)"):
            self.assertIsNone(P.translate_ui("de", missing), missing)
        self.assertIsNone(P.translate_ui("en", " Language"))
        # a whole key of the pack wins over its parts
        whole = "Volume +  (+ / ])"
        self.assertEqual(P.translate_ui("de", whole), P.translate_en("de", whole))

    def test_saved_0134_prefs(self):
        self.assertEqual(L.resolve("ru"), "ru")
        self.assertEqual(L.resolve("en"), "en")
        self.assertIn(L.resolve("auto"), L.CODES)
        self.assertIn(L.resolve(None), L.CODES)
        self.assertIn(L.resolve(""), L.CODES)

    def test_russian_and_english_tr_ignore_packs(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import fling_app as F

        saved = F.LANG
        try:
            F.LANG = "ru"
            F._TR.clear()
            self.assertEqual(F.tr("Язык"), "Язык")
            F.LANG = "en"
            F._TR.clear()
            self.assertEqual(F.tr("Язык"), "Language")
            F.LANG = "de"
            F._TR.clear()
            self.assertEqual(F.tr("Язык"), "Sprache")
            F.LANG = "de"
            F._TR.clear()
            missing = F.tr("Строка которой нет в пакете XYZ")
            self.assertEqual(missing, F._to_en("Строка которой нет в пакете XYZ"))
        finally:
            F.LANG = saved
            F._TR.clear()

    def test_a_translated_phrase_is_not_translated_again(self):
        """A label translates what the window translated already. Ukrainian shares its letters with
        the Russian source: "Вибрати ТВ" became "Вибрати TV", "Вкладка на ТВ" became "Вкладка on the TV"."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import fling_app as F

        saved = F.LANG
        try:
            for code in PACK_CODES:
                F.LANG = code
                F._TR.clear()
                bad = []
                for value in P.get_pack(code).values():
                    for text in (value, " " + value) if value == value.strip() else (value,):
                        again = F.tr(text).replace("\u200b", "")      # Thai: where a line may end
                        if again != text and P.translate_ui(code, F._to_en(text)) is None:
                            bad.append((text, again))
                self.assertEqual(bad[:5], [], code)
            F.LANG = "uk"
            F._TR.clear()
            self.assertEqual(F.tr(F.tr("Выбрать ТВ")), "Вибрати ТВ")
            self.assertEqual(F.tr(" " + F.tr("Вкладку на ТВ")), " Вкладка на ТВ")
            # inside a larger text: a line of the guide in its <div>, two phrases joined
            line = "Клацніть значок, щоб відкрити панель. Авторизація на ТВ не потрібна."
            self.assertEqual(F.tr(f"<div>{line}</div>"), f"<div>{line}</div>")
            # a Russian phrase with someone's Ukrainian name in it is still a Russian phrase
            self.assertEqual(F.tr("Выбрать ТВ «Вітальня»"), F._to_en("Выбрать ТВ «Вітальня»"))
            self.assertNotIn("Выбрать", F.tr("Выбрать ТВ «Вітальня»"))
        finally:
            F.LANG = saved
            F._TR.clear()


class BrokenPackFile(unittest.TestCase):
    """A pack that is missing, cut short or not a pack: English, never an exception."""

    def test_broken_files_are_skipped(self):
        import tempfile
        saved = P._I18N_DIR
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "de.json").write_text('{"code": "de", "by_en": {"Language": "Sprache", "Skip": ""}}', encoding="utf-8")
            (d / "fr.json").write_bytes(b'{"code": "fr", "by_en": {"Language": "Lang')      # cut short
            (d / "es.json").write_bytes("{}".encode("utf-16"))                                # not UTF-8
            (d / "it.json").write_text('["it"]', encoding="utf-8")                            # not an object
            (d / "pl.json").write_text('{"code": 5, "by_en": [1], "welcome": "x"}', encoding="utf-8")
            (d / "_seed.json").write_text('{"code": "nl", "by_en": {"Language": "Taal"}}', encoding="utf-8")
            try:
                P._I18N_DIR = d
                P._load_packs()
                self.assertEqual(P.translate_en("de", "Language"), "Sprache")
                self.assertIsNone(P.translate_en("de", "Skip"))                 # empty: English
                for code in ("fr", "es", "it", "pl", "nl", "sv", "xx", "", None):
                    self.assertIsNone(P.translate_en(code, "Language"), code)
                    self.assertEqual(P.get_pack(code or ""), {})
                self.assertIsNone(P.WELCOME.get("pl"))
            finally:
                P._I18N_DIR = saved
                P._load_packs()
        self.assertEqual(P.translate_en("fr", "Language"), "Langue")

    def test_the_packs_are_the_app_s_own_files(self):
        self.assertEqual(P._I18N_DIR, DESKTOP / "i18n")
        src = (DESKTOP / "fling_i18n_packs.py").read_text(encoding="utf-8")
        for bad in ("getcwd", "environ", "expanduser", "eval(", "exec(", "pickle"):
            self.assertNotIn(bad, src)


class SystemLanguage(unittest.TestCase):
    def test_a_locale_named_in_words(self):
        for tag, code in (("Russian_Russia", "ru"), ("English_United States", "en"), ("German_Germany", "de"),
                          ("Chinese (Simplified)_China", "zh"), ("Portuguese_Brazil", "pt"), ("ru_RU.UTF-8", "ru"),
                          ("zh-Hans-CN", "zh"), ("pt-BR", "pt"), ("deu", "de"),
                          # not one of ours: by the first letters these were Spanish, Arabic, French
                          ("Estonian_Estonia", None), ("Aragonese_Spain", None), ("Frisian_Netherlands", None),
                          ("Armenian_Armenia", "hy"),          # ours since 0.13.6, and still not Arabic
                          ("et-EE", None), ("C", None), ("POSIX", None), ("", None)):
            self.assertEqual(L.from_tag(tag), code, tag)

    def test_an_unknown_saved_language_follows_the_system(self):
        self.assertEqual(L.resolve("xx"), L.system_code())
        self.assertEqual(L.resolve("de"), "de")

    def test_every_language_has_its_pack_and_its_own_name(self):
        self.assertEqual(sorted(P.PACKS), sorted(PACK_CODES))
        self.assertEqual(len({n for _, n, _ in L.LANGS}), len(L.LANGS))

    def test_no_russian_for_the_other_languages(self):
        """What is not in a pack is English: a theme's name, the units."""
        import fling_themes as TH
        pid = next(iter(TH.PRESETS))
        self.assertEqual(TH.name(pid, "ru"), TH.PRESETS[pid][0])
        self.assertEqual(TH.name(pid), TH.PRESETS[pid][0])
        for code in ("en", "de", "ja"):
            self.assertEqual(TH.name(pid, code), TH.PRESETS[pid][1])
        for name in ("fling_settings.py", "fling_tailscale.py", "fling_welcome.py", "fling_themes.py"):
            src = (DESKTOP / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r'LANG(", "ru"\))? == "en"', src), name)


class FlagsDrawnLocally(unittest.TestCase):
    def test_no_network_and_every_code_paints(self):
        src = (DESKTOP / "fling_flags.py").read_text(encoding="utf-8")
        for bad in ("http://", "https://", "urllib", "requests", "QNetwork"):
            self.assertNotIn(bad, src)
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        import fling_flags as FF

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        for code, _, _ in L.LANGS:
            icon = FF.flag_icon(code)
            self.assertFalse(icon.isNull(), code)
        self.assertFalse(FF.flag_icon("auto").isNull())


if __name__ == "__main__":
    unittest.main()
