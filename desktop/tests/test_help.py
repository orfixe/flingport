# SPDX-License-Identifier: MIT
"""The "How to use" guide: every line that names a part of a picture finds it, in each language,
theme and system, and the window builds every page."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fling_help as H
import fling_help_shots as S


class Guide(unittest.TestCase):
    def test_pictures_for_each_language_and_theme(self):
        self.assertEqual(set(S.SHOTS), {f"{lang}-{theme}" for lang in H.HELP for theme in ("dark", "light")})

    def test_named_parts_exist(self):
        for variant, shots in S.SHOTS.items():
            for windows in (False, True):
                for t in H.topics(variant.split("-")[0], windows):
                    names = [n for n, _ in t["lines"] if n]
                    if not t["picture"]:
                        self.assertEqual(names, [], t["key"])
                        continue
                    window, cut = t["picture"]
                    self.assertTrue(names, t["key"])
                    for n in (*names, *cut):
                        x, y, w, h = shots[window]["rects"][n]
                        self.assertTrue(w > 0 and h > 0, (variant, t["key"], n))
                        self.assertTrue(x + w <= shots[window]["size"][0] and y + h <= shots[window]["size"][1],
                                        (variant, t["key"], n))

    def test_languages_have_the_same_topics(self):
        self.assertEqual(len(H.HELP["ru"]), len(H.TOPICS))
        self.assertEqual(len(H.HELP["en"]), len(H.TOPICS))
        for windows in (False, True):
            ru, en = H.topics("ru", windows), H.topics("en", windows)
            self.assertEqual([(t["key"], [n for n, _ in t["lines"]]) for t in ru],
                             [(t["key"], [n for n, _ in t["lines"]]) for t in en])

    def test_plain_text_has_no_part_names(self):
        for lang in H.HELP:
            for windows in (False, True):
                for _, body in H.sections(lang, windows):
                    self.assertNotRegex(body, r"• \[\w+\]")


class Window(unittest.TestCase):
    def test_every_page_builds(self):
        from PyQt6.QtWidgets import QApplication
        import fling_app as F
        app = QApplication.instance() or QApplication(sys.argv[:1])
        was = F.T
        try:
            for theme in ("dark", "light"):
                F.T = F.Theme(app, {"theme": theme})
                w = F.HelpWindow()
                for t in w.topics:
                    w.show_topic(t["key"])
                    self.assertIs(w.stack.currentWidget(), w._pages[t["key"]])
                    self.assertIsNotNone(w._pages[t["key"]].widget())
                    if t["picture"]:
                        shot = w._pages[t["key"]].widget().findChild(F.HelpShot)
                        self.assertIsNotNone(shot, t["key"])
                        self.assertLessEqual(shot.width(), w.width() - w.SIDE)
                        self.assertFalse(shot.grab().isNull())
                w.deleteLater()
        finally:
            F.T = was


if __name__ == "__main__":
    unittest.main()
