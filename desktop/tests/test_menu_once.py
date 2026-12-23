# SPDX-License-Identifier: MIT
"""The panel's "⋯" menu says each line once translated: a Kazakh "Сценарийлер" does not go through
the Russian phrases again ("Sceneрийлер"), and the arrow of a line that leads further stands after a
tab, at the right edge. Checked for every Cyrillic-script pack, whose words share letters with Russian."""
import os
import re
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QApplication, QMenu

import fling_app as A
import fling_i18n_packs as PK

app = QApplication.instance() or QApplication([])
CYRILLIC = ("kk", "ky", "be", "uk")
LATIN = re.compile(r"[A-Za-z]{2,}")
OWN_LATIN = {"FlingPort", "LIVE", "ADB", "Wi", "Fi", "HDMI", "TV", "Ctrl", "Alt", "Shift"}


class Rx:
    dim_level = 40

    def scenes(self):
        return [{"name": "Название", "steps": [{"do": "wake"}]}]


def translating(cls, name):
    """The setter as install_translation leaves it in the running program: its first text goes
    through tr(). Only for the length of a test; Qt's own comes back after it."""
    orig = getattr(cls, name)

    def f(self, *a):
        a = list(a)
        for i, v in enumerate(a):
            if isinstance(v, str):
                a[i] = A.tr(v)
                break
        return orig(self, *a)
    return mock.patch.object(cls, name, f)


class MenuOnce(unittest.TestCase):
    def setUp(self):
        for cls, name in ((QMenu, "addAction"), (QMenu, "addMenu"), (QAction, "setText")):
            p = translating(cls, name)
            p.start()
            self.addCleanup(p.stop)

    def test_the_old_way_did_leak(self):
        """The check itself: a translated line with its arrow, given to a translating setter."""
        with mock.patch.object(A, "LANG", "kk"):
            A._TR.clear()
            m = QMenu()
            self.assertIn("Scene", m.addAction(PK.get_pack("kk")["Scenes"] + "  ›").text())
        A._TR.clear()

    def pages(self, lang):
        out = {}
        st = types.SimpleNamespace(conf={}, devices=[], device=None)
        with mock.patch.object(A, "LANG", lang), mock.patch.object(A.R, "controller", lambda s: Rx()), \
                mock.patch.object(A.R, "scene_templates", lambda s: []):
            A._TR.clear()
            for page in ("main", "scenes", "scene_edit", "dim"):
                m = QMenu()
                A.R.fill_more_menu(m, st, None, page)
                out[page] = [a.text() for a in m.actions() if not a.isSeparator()]
        A._TR.clear()
        return out

    def test_cyrillic_packs_are_not_translated_twice(self):
        for lang in CYRILLIC:
            pack = PK.get_pack(lang)
            got = self.pages(lang)
            with self.subTest(lang=lang):
                self.assertEqual(got["main"], [pack["Scenes"] + "\t›", pack["Sleep timer"] + "\t›",
                                               pack["Dimming"] + ": 40 %\t›"])
                self.assertEqual(got["scenes"][0], "‹  " + pack["Back"])
                self.assertIn(pack["Edit"] + "\t›", got["scenes"])
                self.assertIn(pack["New scene…"], got["scenes"])
                for page, lines in got.items():
                    for line in lines:
                        if line == "Название":
                            continue
                        leaked = [w for w in LATIN.findall(line) if w not in OWN_LATIN]
                        self.assertEqual(leaked, [], f"{lang} {page}: {line!r}")

    def test_the_panels_menu(self):
        """"Меню ▾": each line once translated ("Тема" of a Ukrainian menu was "Theme"), with its picture;
        a page's own look is gone with the page."""
        app.setStyleSheet("")
        A.T = getattr(A, "T", None) or A.Theme(app, {})
        st = types.SimpleNamespace(conf={}, adb_ok=lambda: True, panel="idle")
        panel = types.SimpleNamespace(state=st, open_setup=None, _adb_pad_toggle=None, _side="open")
        bar = types.SimpleNamespace(panel=panel)
        for lang in CYRILLIC:
            pack = PK.get_pack(lang)
            with self.subTest(lang=lang), mock.patch.object(A, "LANG", lang):
                A._TR.clear()
                m = QMenu()
                A.CornerBar.fill_menu(bar, m, "view")
                self.assertEqual([a.text() for a in m.actions()][0], "‹  " + pack["Back"])
                self.assertEqual([a.isChecked() for a in m.actions()][-3:], [False, True, False])
                self.assertTrue(all(not a.icon().isNull() for a in m.actions()[-3:]))
                m.clear()
                A.CornerBar.fill_menu(bar, m)
                lines = [a for a in m.actions() if not a.isSeparator()]
                self.assertIn(pack["Theme"] + "\t›", [a.text() for a in lines])
                self.assertTrue(all(not a.icon().isNull() for a in lines))
                self.assertEqual(m.styleSheet(), "")
            A._TR.clear()

    def test_a_scene_keeps_its_own_name(self):
        for lang in ("en", "kk"):
            with self.subTest(lang=lang):
                self.assertIn("Название", self.pages(lang)["scenes"])      # not "Name": the person's word
                self.assertIn("Название", self.pages(lang)["scene_edit"])

    def test_every_pack_value_of_these_lines_survives(self):
        """What the menu's lines are in each Cyrillic pack, through the same path: act() keeps them."""
        keys = ("Scenes", "Sleep timer", "Dimming", "Back", "Edit", "New scene…", "Ready-made scenes",
                "Several actions, one button", "Turn off the TV in", "Darkens the picture, not the backlight", "Off")
        for lang in CYRILLIC:
            pack = PK.get_pack(lang)
            with mock.patch.object(A, "LANG", lang):
                A._TR.clear()
                m = QMenu()
                for k in keys:
                    with self.subTest(lang=lang, key=k):
                        self.assertIn(k, pack)
                        self.assertEqual(A.R.act(m, pack[k], arrow=True).text(), pack[k] + "\t›")
            A._TR.clear()


if __name__ == "__main__":
    unittest.main()
