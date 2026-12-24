# SPDX-License-Identifier: MIT
"""The second window (fling_side): casting, widgets and the menu beside the panel, which keeps the
remote; the panel as wide as its keys."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QRect, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_side as SIDE  # noqa: E402

F = M.F
WIDE, NARROW = QRect(0, 0, 1707, 1019), QRect(0, 0, 600, 1019)


class Side(M.PanelTest):
    def setUp(self):
        super().setUp()
        self.geo = WIDE
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(self.geo))):
            p.start()
            self.addCleanup(p.stop)
        self.ws.append(self.panel.side)
        # catt found or not on this machine (CI installs it, a dev venv may not): without it the
        # panel is the first setup, which keeps everything in one window
        self.panel.state.catt_ok = True
        self.panel.state.conf.pop("compact", None)
        self.panel.sync()

    def _tv(self):
        """A Chromecast that answers: there is somewhere to send things to."""
        s, was = self.panel.state, (self.panel.state.device, dict(self.panel.state.online))
        s.device = {"name": "Chromecast", "ip": "192.0.2.10", "model": "Chromecast"}
        s.online[s.device["ip"]] = True
        self.addCleanup(lambda: (setattr(s, "device", was[0]), setattr(s, "online", was[1])))
        self.panel.sync()

    def home(self, w):
        return "side" if self.panel.side.isAncestorOf(w) else "body" if self.panel.body.isAncestorOf(w) else None

    def homes(self):
        p = self.panel
        return {self.home(w) for w in (p.b_cast, p.widgets, p.house, p.b_quick)}

    def test_the_panel_keeps_the_remote_only(self):
        p = self.panel
        self.assertEqual((p._side, self.homes()), ("open", {"side"}))
        self.assertEqual({self.home(b) for b in p.r_blocks}, {"body"})
        self.assertFalse(p.sep_remote.isVisibleTo(p))

    def test_opens_and_closes_with_the_panel(self):
        p = self.panel
        self.assertFalse(p.side.isVisible())
        self._open()
        self.assertTrue(p.side.isVisible())
        QTest.qWait(200)
        self.assertEqual(p.side.windowOpacity(), 1.0)
        self.assertFalse(p.side.geometry().intersects(p.geometry()))
        self.assertEqual(p.side.geometry().bottom(), p.geometry().bottom())
        p.hide()
        self.assertFalse(p.side.isVisible())

    def test_hidden_by_its_button_and_back(self):
        p = self.panel
        self._open()
        p.side.close_btn.click()
        self.assertEqual((p._side, p.side.isVisible(), self.homes()), ("closed", False, {"side"}))
        self.assertFalse(p.state.conf["side_window"])
        p.corner.side.click()
        self.assertEqual((p._side, p.side.isVisible()), ("open", True))

    def test_compact_and_back_keeps_the_order(self):
        p = self.panel
        self._open()
        p.state.conf["compact"] = True
        p.sync()
        self.assertEqual((p._side, p.side.isVisible(), self.homes()), ("off", False, {"body"}))
        self.assertEqual([p._body_l.indexOf(w) for w, _ in p._body_at], [at for _, at in p._body_at])
        self.assertIn(p.b_cast, [p.flow_l.itemAt(i).widget() for i in range(p.flow_l.count())])
        p.state.conf["compact"] = False
        p.sync()
        self.assertEqual((p._side, self.homes()), ("open", {"side"}))
        self.assertTrue(p.foot_tools.isVisible())

    def test_the_extension_is_offered_until_told_not_to(self):
        p, c = self.panel, self.panel.state.conf
        self.addCleanup(lambda: (c.pop("ext_no", None), c.pop("sent_once", None), p.sync()))
        self._tv()
        self._open()
        self.assertFalse(p.i_ext.isVisible())                                    # nothing was sent yet: no offer
        with mock.patch.object(p.state, "cast_in_flight", True):
            p.sync()
        p.sync()
        if p.state.tab or c.get("ext_seen") or c.get("hide_tabs"):
            self.fail("this profile isn't a new one")
        self.assertTrue(p.i_ext.isVisible() and p.i_ext_no.isVisible())
        self.assertFalse(p.i_tabbox.isVisible())                                 # no page: nothing to name
        self.assertGreater(p.i_ext.y(), max(p.i_open.y(), p.i_vol.y()))          # an offer stands last
        self.assertLess(p.i_ext.height(), 45)                                    # and takes one line
        p.i_ext_no.click()
        p.sync()
        self.assertTrue(c["ext_no"])
        self.assertFalse(p.i_ext.isVisible() or p.i_tabbox.isVisible() or p.i_rows.isVisible() or c.get("hide_tabs"))
        self.assertTrue(p.i_clip.isVisible() and p.i_open.isVisible())
        with mock.patch.object(p.state, "tab", {"url": "https://example.com/", "title": "Page"}):
            p.sync()                                         # installed after all: it works at once
            self.assertTrue(p.i_tabbox.isVisible() and p.i_rows.isVisible())
        p.sync()

    def test_connection_theme_and_settings_are_in_the_last_row(self):
        p = self.panel
        self._open()
        self.assertFalse(p.setup_row.isVisible() or p.b_quick.isVisible())      # once is enough
        self.assertTrue(p.dev_name.shown().endswith("▾") and p.switch.isHidden() if p.state.device else p.switch.isVisible())
        y = {b.mapTo(p, b.rect().center()).y() for b in (p.foot_link, p.foot_theme, p.foot_gear)}
        self.assertEqual(len(y), 1)
        for b in (p.foot_link, p.foot_theme, p.foot_gear):
            self.assertTrue(b.isVisible() and b.toolTip() and b.accessibleName())
            self.assertLessEqual(b.mapTo(p, b.rect().topRight()).x(), p.width() - 6)
        with mock.patch.object(F, "open_settings") as f:
            p.foot_gear.click()
        f.assert_called_once_with(p)
        with mock.patch.object(F.QMenu, "exec") as f:
            p.foot_theme.click()
        f.assert_called_once()

    def test_a_narrow_screen_keeps_one_window(self):
        self.geo = NARROW
        self.panel.sync()
        self.assertEqual((self.panel._side, self.homes()), ("off", {"body"}))

    def test_away_under_a_view(self):
        p = self.panel
        self._open()
        w = QWidget(); w.resize(420, 380)
        p.open_view(w)
        self.assertEqual((p.side.isVisible(), self.homes()), (False, {"side"}))
        p.close_view(animate=False)
        self.assertTrue(p.side.isVisible())

    def test_its_text_field_gets_the_keyboard(self):
        p = self.panel
        self._open()
        self.assertIsNone(p._visible_field())
        f = F.field("x")
        p.side.widgets_l.addWidget(f)
        f.show()
        self.assertIs(p._visible_field(), f)
        self.assertTrue(p._owns(f) and not p._owns(QWidget()))

    def test_the_panel_is_as_wide_as_its_keys(self):
        p, seen = self.panel, []
        for size in "sml":
            p.apply_layout({**LY.preset("classic"), "keys": size})
            p.place()
            seen.append(p.width())
            self.assertEqual(p.width(), LY.PANEL_W[size] + 2)
        self.assertEqual(seen, sorted(set(seen)))

    def test_where_it_stands(self):
        av, panel = QRect(0, 0, 1707, 1019), QRect(1417, 500, 282, 511)
        r = SIDE.beside(panel, av, 350, top=False, left=False)
        # shorter cards: a shorter window, level with the panel by the taskbar
        self.assertEqual((r.right() + 1 + SIDE.GAP, r.height(), r.bottom()), (panel.left(), 350, panel.bottom()))
        r = SIDE.beside(panel, av, 700, top=False, left=False)         # more cards: taller, upwards
        self.assertEqual((r.bottom(), r.height()), (panel.bottom(), 700))
        r = SIDE.beside(QRect(8, 8, 282, 511), av, 350, top=True, left=True)
        self.assertEqual((r.left(), r.top(), r.height()), (290 + SIDE.GAP, 8, 350))
        self.assertTrue(av.contains(SIDE.beside(panel, av, 5000, top=False, left=False)))

    def test_it_is_as_wide_as_the_panel(self):
        av = QRect(0, 0, 1707, 1019)
        for size in "ml":
            w = LY.PANEL_W[size] + 2
            self.assertEqual(SIDE.beside(QRect(1000, 500, w, 511), av, 350, False, False).width(), w)
        # the smallest keys: the menu's theme and language row would not fit a window that narrow
        self.assertEqual(SIDE.beside(QRect(1000, 500, LY.PANEL_W["s"] + 2, 511), av, 350, False, False).width(), SIDE.MIN_W)
        p = self.panel
        for size in "sml":
            p.apply_layout({**LY.preset("classic"), "keys": size})
            p.place()
            if p._side == "open":
                self.assertEqual(p.side.width(), SIDE.width(p.width()))
                self.assertEqual(p.side.geometry().bottom(), p.geometry().bottom())
                self.assertGreaterEqual(p.side.height(), p.height())

    def test_a_window_keeps_its_size_in_the_panel(self):
        """Opened in place of the panel, a window was cut to the remote's size: by any change of
        state (place()), and at once with animations off."""
        p = self.panel
        for moving in (True, False):
            w = F.QWidget(None, Qt.WindowType.Window)
            w.setFixedWidth(380)
            with mock.patch.object(F, "motion", lambda: moving), mock.patch.object(F, "PANEL", [p]):
                self._open()
                QTest.qWait(300)
                was = p.width()
                F.present(w)
                QTest.qWait(500)
                wide = p.width()
                self.assertGreaterEqual(wide, 380, moving)
                self.assertGreater(wide, was, moving)
                p.state.changed.emit()
                QTest.qWait(300)
                self.assertEqual(p.width(), wide, moving)
                p.close_view()
                QTest.qWait(500)
                self.assertEqual(p.width(), was, moving)
                p.hide()
            w.deleteLater()

    def view(self, w, h, least=(0, 0)):
        v = QWidget(None, Qt.WindowType.Window)
        v.setMinimumSize(*least)
        v.resize(w, h)
        self.ws.append(v)
        return v

    def test_a_window_is_itself_again_after_the_panel(self):
        """Each time it was opened a window was a row smaller, the smallest it can be after a slide
        cut short, and on its own it then came up at the screen's top left corner."""
        p, w = self.panel, self.view(864, 640, (740, 460))
        with mock.patch.object(F, "PANEL", [p]):
            self._open()
            for wait in (400, 400, 40, 400):             # 40: closed while it still slides in
                F.present(w)
                QTest.qWait(wait)
                if wait == 400:
                    self.assertEqual((p.width(), p.height()), (864, 640))
                p.close_view()
                QTest.qWait(400)
                self.assertTrue(w.isWindow())
                self.assertEqual((w.width(), w.height()), (864, 640))
                self.assertFalse(w.testAttribute(Qt.WidgetAttribute.WA_Moved))   # Windows places it

    def test_a_window_fits_with_the_back_row_on_a_low_screen(self):
        """1080p at 200 %: the window's last rows were below the panel's edge."""
        self.geo = QRect(0, 0, 960, 492)
        p, w = self.panel, self.view(825, 423, (740, 423))
        self._open()
        p.open_view(w)
        QTest.qWait(400)
        self.assertTrue(p.rect().contains(QRect(w.mapTo(p, w.rect().topLeft()), w.size())))
        self.assertTrue(self.geo.contains(p.geometry()))

    def test_a_window_replaced_by_another_opens_again(self):
        p, a, b = self.panel, self.view(500, 400), self.view(520, 400)
        with mock.patch.object(F, "PANEL", [p]):
            self._open()
            F.present(a)
            F.present(b)
            p.hide()
            F.present(a)
            self.assertTrue(a.isWindow() and a.isVisible())

    def test_no_empty_sheet_when_another_window_opens(self):
        """Settings or Connect TV puts the guide away: it was gone at once and an empty sheet slid out."""
        p, a, b = self.panel, self.view(500, 400), self.view(520, 400)
        self._open()
        p.open_view(a)
        QTest.qWait(400)
        a.hide()
        QTest.qWait(1)
        self.assertFalse(p._view_box.isVisible())
        self.assertIsNone(p._view_closing)
        p.open_view(a)
        a.hide()
        p.open_view(b)                                   # the late "a is hidden" doesn't close b
        QTest.qWait(400)
        self.assertIs(p._view, b)

    def test_the_second_window_waits_for_the_slide(self):
        """It came up at its place at once, over the window still sliding out there."""
        p, w = self.panel, self.view(864, 640)
        self._open()
        p.open_view(w)
        QTest.qWait(400)
        p.close_view()
        p.sync()
        while p._view_closing is not None:
            self.assertFalse(p.side.isVisible())
            QTest.qWait(8)
        self.assertTrue(p.side.isVisible())
        self.assertFalse(p.side.geometry().intersects(p.geometry()))

    def test_a_menus_longer_page_stays_on_the_screen(self):
        import fling_remote as R
        long = "A line much longer than those of the first page of this menu"

        def fill(m, page, go):
            for i in range(2 if page == "main" else 12):
                m.addAction("One" if page == "main" else long)
        full = self.panel.screen().geometry()
        for fixed in (True, False):
            m = R.PagedMenu(self.panel, fill)
            self.ws.append(m)
            if fixed:
                m.setFixedWidth(200)
            m.popup(full.bottomRight())
            m.show_page("long")
            QTest.qWait(10)
            self.assertTrue(full.contains(m.geometry()), (fixed, m.geometry()))
            m.close()

    def test_the_guides_pages_fit_a_narrower_window(self):
        """A page's picture kept the size of the window it was first opened in: cut on the right."""
        g = F.HelpWindow()
        self.show(g)
        for width in (740, 864):
            g.resize(width, 500)
            QTest.qWait(200)
            for key, area in g._pages.items():
                g.show_topic(key)
                QTest.qWait(1)
                shots = area.widget().findChildren(F.HelpShot)
                for s in shots:
                    right = s.mapTo(area.widget(), s.rect().topRight()).x()
                    self.assertLessEqual(right, area.viewport().width(), (width, key))

    def test_the_tv_list_is_a_popover_over_the_panel(self):
        p = self.panel
        with mock.patch.object(type(p.state), "scan", lambda self: None):
            self._open()
            QTest.qWait(300)
            box = p.geometry()
            QTest.mousePress(p.dev_name, Qt.MouseButton.LeftButton)      # the TV's name opens it too
            w = p._devices
            self.assertTrue(w.isVisible() and p.isVisible())
            self.assertIsNone(p._view)
            QTest.qWait(400)
            self.assertEqual(p.geometry(), box)
            self.assertLess(w.geometry().bottom(), p.switch.mapToGlobal(p.switch.rect().topLeft()).y())
            QTest.keyClick(w, Qt.Key.Key_Escape)
            self.assertFalse(w.isVisible())
            p.switch.click()                                 # the click that closed it isn't one to open it
            self.assertFalse(w.isVisible())
            QTest.qWait(300)
            p.switch.click()
            self.assertTrue(w.isVisible())
            p._hook_key(0x1B, False, False)                  # Esc by the keyboard hook: the list only
            self.assertEqual((w.isVisible(), p.isVisible()), (False, True))
            p._picker_toggle(True)
            p.hide()
            self.assertFalse(w.isVisible())                  # gone with the panel

    def test_a_samsung_that_does_not_answer_is_not_an_empty_panel(self):
        p, s = self.panel, self.panel.state
        tv = {"name": "Samsung Q80 (55)", "ip": "192.0.2.30", "model": "QE55Q80", "kind": "samsung"}
        s.devices, s.device = [tv], tv
        s.conf["side_window"] = False                     # the menu's rows are out of sight
        with mock.patch.object(type(s), "remote_ready", property(lambda self: False)):
            p.sync()
            self._open()
            self.assertEqual(p._side, "closed")
            self.assertTrue(p.r_sv_wait.isVisibleTo(p))
            self.assertEqual(p.r_sv_state.text(), F.tr(s.sv.status_text()))
            self.assertTrue(p.r_sv_setup.isVisibleTo(p) and p.r_sv_mirror.isVisibleTo(p))
            for state, on in (("error", True), ("waiting", False)):
                with mock.patch.object(s.sv.samsung, "state", state):
                    p.sync()
                    self.assertEqual(p.r_sv_wake.isVisibleTo(p), on)      # asleep: it can be turned on here
            with mock.patch.object(R.Remote, "sleep_left", property(lambda self: 600)):
                p.sync()
                self.assertTrue(p.r_sleep_alone.isVisibleTo(p))           # the timer can be seen and cancelled
            s.conf["compact"] = True                      # no menu's rows there: these are the only ones
            p.sync()
            self.assertTrue(p.r_sv_setup.isVisibleTo(p) and p.r_sv_mirror.isVisibleTo(p))
            self.assertFalse(p.house.isVisibleTo(p))
        p.hide()


if __name__ == "__main__":
    unittest.main()
