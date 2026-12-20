# SPDX-License-Identifier: MIT
"""Every key style x shape in both themes: readable at rest, its states, drawn without errors,
and Settings → Panel layout switches it live. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402

import fling_layout as LY  # noqa: E402

F, APP = M.F, M.APP


def over(c: QColor, bg: QColor) -> QColor:
    a = c.alphaF()
    return QColor.fromRgbF(*(x * a + y * (1 - a) for x, y in
                             ((c.redF(), bg.redF()), (c.greenF(), bg.greenF()), (c.blueF(), bg.blueF()))))


def contrast(a: QColor, b: QColor) -> float:
    def lum(c):
        f = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(c.redF()) + 0.7152 * f(c.greenF()) + 0.0722 * f(c.blueF())
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class KeyStyles(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})

    def tearDown(self):
        F.T = F.Theme(APP, {})

    def test_every_style_readable_in_both_themes(self):
        for theme in ("dark", "light"):
            F.T = T = F.Theme(APP, {"theme": theme})
            for st in LY.STYLES:
                T.key_style = st
                for acc in (False, True):
                    for quiet in (False, True):
                        bg, fg, hv, down, on_down, line = F.key_colors(acc, quiet)
                        rest = over(bg, T.bg)
                        need = 7.0 if st == "contrast" else 3.0
                        self.assertGreaterEqual(contrast(over(fg, rest), rest), need, (theme, st, acc, quiet))
                        self.assertGreaterEqual(contrast(over(on_down, over(down, T.bg)), over(down, T.bg)), 3.0,
                                                (theme, st, acc, "pressed"))
                        self.assertNotEqual(over(hv, T.bg).rgb(), rest.rgb(), (theme, st, acc, quiet, "hover"))

    def test_contrast_keys_have_a_firm_edge(self):
        F.T.key_style = "contrast"
        self.assertEqual(F.key_colors()[5], F.T.fg)
        self.assertEqual(F.key_line(), 2.0)
        self.assertIsNone(F.key_colors(quiet=True)[5])              # the ring marks the arrows

    def test_all_keys_drawn_in_every_look(self):
        pad, keys = F.build_dpad(lambda n: (lambda: None))
        extra = [F.PowerKey(size=32), F.Pill("spk_plus", " Громче", lambda: None),
                 F.KeyButton("home", size=34), F.KeyPill("Субтитры")]
        for theme in ("dark", "light"):
            F.T = T = F.Theme(APP, {"theme": theme})
            for st in LY.STYLES:
                for sh in LY.SHAPES:
                    T.key_style, T.key_shape = st, sh
                    for w in (pad, *extra):
                        self.assertFalse(w.grab().isNull(), (theme, st, sh))
                    extra[2].setDown(True); extra[2].grab(); extra[2].setDown(False)
                    extra[1].set_accent(True); extra[1].grab(); extra[1].set_accent(False)

    def test_pills_follow_the_key_shape(self):
        p = F.Pill("spk_plus", " Громче", lambda: None)
        p.resize(90, 26)
        F.T.key_shape = "round"
        self.assertEqual(F.key_radius(p.height()), 13)
        F.T.key_shape = "square"
        self.assertLess(F.key_radius(p.height()), 5)


class ButtonCss(unittest.TestCase):
    def test_outline_buttons_have_every_state(self):
        F.T = F.Theme(APP, {})
        css = F.outline_css(sel="QToolButton", extra="text-align:left")
        for state in (":hover", ":pressed", ":checked", ":disabled"):
            self.assertIn("QToolButton" + state, css)
        self.assertIn(f"border-radius:{F.BTN_R}px", css)
        self.assertIn("text-align:left", css)


class StylePickerTest(M.Base):
    def test_picks_and_saves(self):
        saved = []
        page = LY.LayoutPage(F.State(), None, lambda t: F.label(t), lambda t: F.label(t), lambda t: F.label(t))
        self.ws.append(page)
        page.state.conf.clear()
        orig = F.save_conf
        F.save_conf = lambda c: saved.append(dict(c))
        try:
            pick = page.style
            self.assertIsInstance(pick, LY.StylePicker)
            i = list(LY.STYLES).index("glass")
            from PyQt6.QtCore import Qt
            from PyQt6.QtTest import QTest
            page.show()
            QTest.mouseClick(pick, Qt.MouseButton.LeftButton, pos=pick._rect(i).center().toPoint())
            self.assertEqual(F.T.key_style, "glass")
            self.assertEqual(saved[-1].get("keys_style"), "glass")
            page.default()
            self.assertEqual((F.T.key_style, pick._idx), ("tonal", 0))
            self.assertNotIn("keys_style", page.state.conf)
        finally:
            F.save_conf = orig
            F.T.key_style = "tonal"


if __name__ == "__main__":
    unittest.main()
