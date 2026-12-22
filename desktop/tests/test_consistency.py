# SPDX-License-Identifier: MIT
"""One segmented control, one small icon button and a focus ring for the keyboard only, in both
themes and every key look. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QFocusEvent, QMouseEvent  # noqa: E402
from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_tools  # noqa: E402

F, APP = M.F, M.APP


class TextTest(M.Base):
    """Small grey text with coloured edges was hard on the eyes on Windows at 100 %."""

    def test_letters_have_no_coloured_edges_on_windows(self):
        from unittest import mock
        import fling_platform as P
        for given, want in (({}, "windows:fontengine=freetype"), ({"QT_QPA_PLATFORM": "offscreen"}, "offscreen")):
            with mock.patch.dict(os.environ, given, clear=False), mock.patch.object(P, "IS_WIN", True), \
                    mock.patch.object(P, "IS_LINUX", False), mock.patch.object(P, "_apply_ui_scale"):
                if not given:
                    os.environ.pop("QT_QPA_PLATFORM", None)
                P.prepare_qt_env()
                self.assertEqual(os.environ["QT_QPA_PLATFORM"], want)

    def test_letters_are_never_tiny(self):
        for px in (9.0, 9.5, 10.5, 11, 12.5, 20):
            for mono in (False, True):
                self.assertGreaterEqual(F.font(px, mono=mono).pixelSize(), F.TEXT_MIN)

    def test_quiet_text_is_not_pale(self):
        for a, want in ((1.0, 1.0), (0.85, 0.85), (0.55, F.QUIET_MIN), (0.25, 0.5)):
            self.assertAlmostEqual(F.ink(F.T.fg_a(a)).alphaF(), want, 2)
        self.assertEqual(F.ink(F.T.accent), F.T.accent)
        self.assertEqual(F.ink(None), F.T.fg)


class SegmentedTest(M.Base):
    def test_one_height_and_radius(self):
        a = self.show(F.Segmented(["Авто", "Светлая", "Тёмная"], 0, lambda i: None))
        b = self.show(F.Segmented(["a", "b", "c", "d"], 1, lambda i: None, stretch=True))
        self.assertEqual(a.height(), F.SEG_H)
        self.assertEqual(b.height(), F.SEG_H)
        self.assertIn(f"border-radius:{F.SEG_R}px", a.styleSheet())
        self.assertEqual(a._pill.radius, F.SEG_PILL_R)
        self.assertIs(F.MiniSeg, F.Segmented)

    def test_click_selects_and_reports(self):
        self.os = False
        got = []
        s = self.show(F.Segmented(["a", "b", "c"], 0, got.append))
        s._b[2].click()
        self.assertEqual((got, s.index()), ([2], 2))
        self.assertEqual(s._pill.geometry(), s._b[2].geometry())

    def test_follow_off_leaves_the_pill_to_the_owner(self):
        got = []
        s = self.show(F.Segmented(["a", "b"], 0, got.append, follow=False))
        s._b[0].click()
        s._b[1].click()
        self.assertEqual((got, s.index()), ([1], 0))
        s.select(1)
        self.assertEqual(s.index(), 1)

    def test_disabled_dims(self):
        s = self.show(F.Segmented(["a", "b"], 0, lambda i: None))
        on = s._b[1].styleSheet()
        s.setEnabled(False)
        self.assertNotEqual(s._b[1].styleSheet(), on)
        self.assertEqual(s._pill.color, F.T.fg_a(0.10))
        s.setEnabled(True)
        self.assertEqual(s._b[1].styleSheet(), on)

    def test_every_switch_is_the_one_widget(self):
        sw = F.SectionSwitch("live", lambda: None, lambda: None)
        self.ws.append(sw)
        self.assertIsInstance(sw, F.Segmented)
        self.assertEqual(sw.index(), 1)
        tabs = fling_tools.Tabs([("catalog", "Каталог"), ("tools", "Инструменты")], lambda k: None)
        self.ws.append(tabs)
        self.assertIsInstance(tabs, F.Segmented)
        tabs.set_current("tools")
        self.assertEqual(tabs.index(), 1)

    def test_tab_reaches_items_off_the_panel(self):
        panel = F.Segmented(["a", "b"], 0, lambda i: None)
        page = F.Segmented(["a", "b"], 0, lambda i: None, focus=True)
        self.ws += [panel, page]
        self.assertEqual(panel._b[0].focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(page._b[0].focusPolicy(), Qt.FocusPolicy.TabFocus)
        self.assertTrue(F.ringed(page._b[0]))
        self.assertEqual(F.ring_radius(page._b[0]), F.SEG_PILL_R)

    def test_drawn_in_both_themes_and_every_look(self):
        for theme in ("dark", "light"):
            F.T = T = F.Theme(APP, {"theme": theme})
            for st in LY.STYLES:
                T.key_style = st
                s = F.Segmented(["a", "b"], 1, lambda i: None)
                b = F.IconBtn("more", "Ещё")
                self.ws += [s, b]
                self.assertFalse(s.grab().isNull(), (theme, st))
                self.assertFalse(b.grab().isNull(), (theme, st))


class IconBtnTest(M.Base):
    def test_one_size_for_every_role(self):
        for icon in ("close", "more"):
            b = F.IconBtn(icon, "x")
            self.ws.append(b)
            self.assertEqual((b.width(), b.height()), (F.ICON_BTN, F.ICON_BTN))
            self.assertIn(f"border-radius:{F.ICON_BTN_R}px", b.styleSheet())
            self.assertFalse(b.icon().isNull())

    def test_click_menu_and_focus(self):
        got = []
        b = F.IconBtn("close", "", lambda: got.append(1))
        self.ws.append(b)
        b.click()
        self.assertEqual(got, [1])
        self.assertEqual(b.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(F.IconBtn("more", focus=True).focusPolicy(), Qt.FocusPolicy.TabFocus)

    def test_lit_state(self):
        b = F.IconBtn("more")
        self.ws.append(b)
        b.set_icon("more", F.T.accent, F.T.acc_a(0.16))
        self.assertIn("background:rgba", b.styleSheet())
        b.set_icon("more")
        self.assertIn("background:transparent", b.styleSheet())

    def test_more_glyph_drawn(self):
        img = F.glyph("more", 14, F.T.fg).pixmap(14, 14).toImage()
        self.assertTrue(any(img.pixelColor(x, y).alpha() for x in range(img.width()) for y in range(img.height())))


class FocusRingTest(M.Base):
    def setUp(self):
        super().setUp()
        self.ring = F.install_focus_ring(APP)
        self.addCleanup(self.ring.hide)

    def focus(self, w, reason):
        QApplication.sendEvent(w, QFocusEvent(QEvent.Type.FocusIn, reason))

    def button(self, css):
        b = QPushButton("OK")
        b.setStyleSheet(css)
        return self.show(b)

    def test_tab_shows_click_does_not(self):
        b = self.button(F.primary_css())
        self.focus(b, Qt.FocusReason.TabFocusReason)
        self.assertIs(self.ring.on, b)
        self.assertTrue(self.ring.ring.isVisible())
        self.focus(b, Qt.FocusReason.MouseFocusReason)
        self.assertIsNone(self.ring.on)

    def test_click_after_tab_hides(self):
        b = self.button(F.outline_css())
        self.focus(b, Qt.FocusReason.BacktabFocusReason)
        self.assertIs(self.ring.on, b)
        p = QPointF(5, 5)
        QApplication.sendEvent(b, QMouseEvent(QEvent.Type.MouseButtonPress, p, p, Qt.MouseButton.LeftButton,
                                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        self.assertIsNone(self.ring.on)

    def test_focus_out_hides(self):
        b = self.button(F.tonal_css(6))
        self.focus(b, Qt.FocusReason.TabFocusReason)
        QApplication.sendEvent(b, QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.TabFocusReason))
        self.assertIsNone(self.ring.on)

    def test_radius_follows_the_button(self):
        self.assertEqual(F.ring_radius(self.button(F.primary_css())), F.BTN_R)
        self.assertEqual(F.ring_radius(self.button(F.tonal_css(5))), 5)
        t = F.TonalButton(radius=11)
        self.ws.append(t)
        self.assertEqual(F.ring_radius(t), 11)
        i = F.IconBtn("close")
        self.ws.append(i)
        self.assertEqual(F.ring_radius(i), F.ICON_BTN_R)

    def test_which_buttons_ring(self):
        self.assertTrue(F.ringed(self.button(F.primary_css())))
        self.assertFalse(F.ringed(self.show(QPushButton("system"))))
        from PyQt6.QtWidgets import QToolButton
        tool = QToolButton()                                 # the ADB commands in "Connect TV"
        tool.setStyleSheet(F.outline_css(sel="QToolButton"))
        self.assertTrue(F.ringed(self.show(tool)))
        self.focus(tool, Qt.FocusReason.TabFocusReason)
        self.assertIs(self.ring.on, tool)
        self.assertEqual(F.ring_radius(tool), F.BTN_R)
        self.assertFalse(F.ringed(self.show(QToolButton())))
        k = F.KeyPill("Субтитры")
        self.ws.append(k)
        self.assertFalse(F.ringed(k))
        self.focus(k, Qt.FocusReason.TabFocusReason)
        self.assertIsNone(self.ring.on)

    def test_ring_follows_resize(self):
        b = self.button(F.primary_css())
        self.focus(b, Qt.FocusReason.TabFocusReason)
        b.resize(140, 40)
        self.assertEqual(self.ring.ring.geometry(), b.rect())
        self.assertFalse(b.grab().isNull())


if __name__ == "__main__":
    unittest.main()
