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
        for node in ast.walk(tree):
            if isinstance(node, ast.Tuple) and len(node.elts) == 2:
                a, b = node.elts
                if isinstance(a, ast.Constant) and isinstance(b, ast.Constant):
                    if isinstance(a.value, str) and isinstance(b.value, str):
                        keys.add(a.value)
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

    def test_twenty_two_packs(self):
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


class FallbackAndPrefs(unittest.TestCase):
    def test_missing_key_is_english(self):
        self.assertIsNone(P.translate_en("de", "___no_such_fling_string___"))
        self.assertEqual(P.translate_en("de", "Language"), "Sprache")
        self.assertIsNone(P.translate_en("en", "Language"))
        self.assertIsNone(P.translate_en("ru", "Language"))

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
