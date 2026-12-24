# SPDX-License-Identifier: MIT
"""Mini, Standard and Studio (fling_studio): the panel's own widgets move between its windows and
back, nothing chosen or typed is lost, and what is off the screen rests."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QPoint, QRect, Qt, QTimer  # noqa: E402
from PyQt6.QtGui import QFontDatabase  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QAbstractButton, QMenu  # noqa: E402

import fling_settings as S  # noqa: E402
import fling_studio as ST  # noqa: E402

F = M.F
SCREEN = QRect(0, 0, 1920, 1040)
TVS = [{"name": "Living room", "ip": "192.0.2.10"}, {"name": "Bedroom", "ip": "192.0.2.11"}]


class Columns(unittest.TestCase):
    def test_every_part_once_and_inside_the_window(self):
        for remote in (282, 318, 386):
            for apps in (False, True):
                for w in range(ST.least_width(remote), 3900, 37):
                    c = ST.columns(w, remote, apps)
                    parts = [p for col in c["cols"] for p in col]
                    self.assertEqual(sorted(parts), sorted({"tvs", "scenes", "menu", "remote", "hint", "cast", "acts",
                                                                   "queue", "recent", "apps"}))
                    self.assertEqual(len(c["cols"]), len(c["w"]))
                    self.assertLessEqual(c["left"] + sum(c["w"]) + ST.GAP * (len(c["w"]) - 1), w)
                    self.assertEqual(c["w"][next(i for i, n in enumerate(c["cols"]) if "remote" in n)], remote)

    def test_how_many(self):
        n = lambda w, apps=True, remote=318: len(ST.columns(w, remote, apps)["cols"])
        self.assertEqual([n(400), n(660), n(900), n(1180), n(1300), n(3840)], [1, 2, 3, 3, 4, 4])
        self.assertEqual(n(3840, apps=False), 3)                      # no empty column for no mini apps

    def test_wide_stays_together_in_the_middle(self):
        c = ST.columns(3840, 318, True)
        right = 3840 - c["left"] - sum(c["w"]) - 3 * ST.GAP
        self.assertAlmostEqual(c["left"], right, delta=2)
        self.assertEqual(c["w"][2], ST.PLAY[1])


class Studio(M.PanelTest):
    def setUp(self):
        super().setUp()
        p = self.panel
        for x in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(F.State, "check_online", lambda self, *a, **k: None),
                  mock.patch.object(F.State, "warm_keys", lambda self, *a, **k: None),
                  mock.patch.object(ST.PIN, "_screens", lambda: [SCREEN.getRect()]),
                  mock.patch.object(type(p.screen()), "availableGeometry", lambda s: QRect(SCREEN))):
            x.start()
            self.addCleanup(x.stop)
        self.ws.append(p.side)
        self.addCleanup(lambda: p._studio and (p._studio.hide(), p._studio.deleteLater()))
        s = self.s = p.state
        s.catt_ok = True
        for k in ("compact", "studio", "studio_window", "side_window"):
            s.conf.pop(k, None)
        s.devices, s.device = [dict(d) for d in TVS], dict(TVS[0])
        p.sync()

    def tree(self):
        """Where everything of the panel stands: each widget's parent and place among its parent's."""
        p = self.panel
        lays = {n: [l.indexOf(w) for w in ws] for n, l, ws in (
            ("body", p._body_l, (p.corner, p.mini, p.flow, p.widgets, p.house, p.b_quick)),
            ("flow", p.flow_l, (*p.blocks.values(), p.b_status, p.b_cast)),
            ("side", p.side.menu_l, (p.house, p.b_quick)))}
        return lays, [w.parentWidget() for w in (p.body, p.b_cast, p.widgets, p.house, p.b_quick, p.flow)]

    def look(self):
        p = self.panel
        QTest.qWait(50)
        return self.tree(), p.body_w, p.c_art.minimumHeight(), p.body.autoFillBackground(), \
            [b.focusPolicy() for b in p.body.findChildren(QAbstractButton)], \
            [(w.objectName(), w.isHidden()) for w in p.body.children() if w.isWidgetType()]

    # --- the modes
    def test_nothing_changes_until_a_mode_is_chosen(self):
        self.assertEqual(ST.mode({}), "standard")
        self.assertEqual(ST.mode({"compact": True}), "mini")          # who had the compact view keeps it
        self._open()
        self.assertTrue(self.panel.isVisible())
        self.assertIsNone(self.panel._studio)
        self.assertNotIn("studio", self.s.conf)

    def test_there_and_back_through_every_mode(self):
        p = self.panel
        for start in ("standard", "mini"):
            ST.choose(p, start)
            self._open()
            before = self.look()
            for path in (("studio", start), ("studio", "mini", "studio", "standard", start)):
                with self.subTest(start=start, path=path):
                    for m in path:
                        ST.choose(p, m)
                        QTest.qWait(150)
                        self.assertEqual(ST.mode(self.s.conf), m)
                        self.assertEqual((p.isVisible(), ST.shown(p)), (m != "studio", m == "studio"))
                    self.assertEqual(self.look(), before)
            p.hide()

    def test_a_message_covers_no_key_and_moves_none(self):
        p, bar = self.panel, self.panel.notice
        self._open()
        ST.choose(p, "studio")
        w = p._studio
        for size in (ST.SIZE, (700, 420), (w.minimumWidth(), w.minimumHeight())):
            w.resize(*size)
            QTest.qWait(80)
            was = p.r_power.mapTo(w, p.r_power.rect().topLeft())
            self.s._set(last_error="ТВ не включился по сети. Включите его пультом — в следующий раз FlingPort сможет сам.")
            QTest.qWait(80)
            with self.subTest(size=size):
                self.assertTrue(bar.isVisible() and w.rect().contains(bar.geometry()))
                self.assertEqual(p.r_power.mapTo(w, p.r_power.rect().topLeft()), was)
                for b in p.body.findChildren(QAbstractButton):
                    if b.isVisible():
                        seen = b.visibleRegion().boundingRect()
                        self.assertFalse(seen.translated(b.mapTo(w, seen.topLeft()) - seen.topLeft()).intersects(bar.geometry()), b)
            bar.cross.click()
            QTest.qWait(50)
            self.assertFalse(bar.isVisible())
            self.assertEqual(w.root.contentsMargins().bottom(), 0)
        # back in the panel it stands among the panel's rows again
        self.s._set(last_error="ТВ не отвечает")
        ST.choose(p, "standard")
        QTest.qWait(150)
        self.assertTrue(p.isAncestorOf(bar) and bar.isVisible())
        ST.choose(p, "studio")
        QTest.qWait(150)
        self.assertTrue(bar.parent() is w and bar.isVisible())
        self.s._set(last_error=None)

    def test_state_is_kept(self):
        p = self.panel
        self._open()
        p.modes.set_mode("mouse")
        p.type_edit.show(); p.type_edit.setText("half a word")
        for m in ("studio", "standard", "studio"):
            ST.choose(p, m)
            QTest.qWait(100)
            self.assertEqual((p.modes.mode, p.type_edit.text(), p.type_edit.isHidden()),
                             ("mouse", "half a word", False))
        self.assertEqual(self.s.device["ip"], TVS[0]["ip"])

    def test_chosen_with_nothing_on_the_screen_opens_nothing(self):
        p = self.panel
        ST.choose(p, "studio")
        self.assertFalse(p.on_screen())
        p.toggle()
        self.assertTrue(ST.shown(p))
        ST.choose(p, "standard", show=False)
        self.assertFalse(p.on_screen())

    def test_chosen_in_settings_settings_stay(self):
        """Settings stands in the panel's place: with the panel gone it is a window over Studio."""
        p = self.panel
        self._open()
        view = S.QWidget()
        self.ws.append(view)
        view.resize(400, 300)
        p.open_view(view)
        QTest.qWait(300)
        ST.choose(p, "studio")
        QTest.qWait(300)
        self.assertTrue(ST.shown(p) and view.isVisible() and view.isWindow())
        ST.choose(p, "standard")
        QTest.qWait(300)
        self.assertTrue(p.isVisible() and p.b_cast.isVisible())

    def test_the_same_widgets_not_copies(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        for x in (p.body, p.b_cast, p.widgets, p.house, p.b_quick):
            self.assertTrue(w.isAncestorOf(x))
        self.assertEqual(p.scroll.widget(), None)
        p.toggle(); p.show_panel()
        self.assertIs(p._studio, w)

    def test_the_tiles_menus_open_in_studio(self):
        """The tiles see Studio through a stand-in for the panel, which is no window for Qt."""
        import fling_remote as R
        p = self.panel
        for mode in ("standard", "studio"):
            ST.choose(p, mode)
            self._open() if mode == "standard" else QTest.qWait(150)
            opened = []
            with mock.patch.object(QMenu, "exec", lambda m, *a: opened.append(m.parentWidget())), \
                    mock.patch.object(R, "fav_apps", lambda s: [{"name": "App", "pkg": "org.example.app"}]):
                p.grid_box._chip_menu(0, QPoint(0, 0))
                p.grid_box._add_menu(QPoint(0, 0))
            self.assertEqual(opened, [p.grid_box.window()] * 2, mode)

    def test_switches(self):
        p = self.panel
        m = QMenu()
        ST.fill_menu(m, p)
        self.assertEqual([a.isChecked() for a in m.actions()], [False, True, False])
        m.actions()[0].trigger()
        self.assertEqual(ST.mode(self.s.conf), "mini")
        self.s._panel_ref = p
        box = S.QWidget(); lay = S.QVBoxLayout(box)
        self.ws.append(box)
        page = S.SettingsWindow.__new__(S.SettingsWindow)
        S.QWidget.__init__(page)
        page.state = self.s
        page._view_switch(lay)
        self.assertEqual(page.view_seg.index(), 0)
        page.view_seg._click(1)
        self.assertEqual(ST.mode(self.s.conf), "standard")

    # --- what is hidden rests
    def running(self):
        p = self.panel
        return [t for root in (p, p.side, p.body, p.widgets, p._studio) if root is not None
                for t in root.findChildren(QTimer) if t.isActive() and not t.isSingleShot()]

    def test_timers_of_hidden_windows_stop(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        self.s.finder.jobs = 0
        w.parts["tvs"].spin.show(); w.parts["tvs"].spin.set_running(True)
        self.assertFalse(p._watch.isActive())                         # the panel itself is hidden
        self.assertTrue(p.widgets.panel.isVisible())
        w.hide()
        QTest.qWait(100)
        self.assertFalse(self.s.panel_visible() or p.on_screen() or p.widgets.panel.isVisible())
        self.assertEqual(self.running(), [])
        self.assertFalse(w._save_t.isActive())
        ST.choose(p, "standard", show=True)
        QTest.qWait(200)
        self.assertFalse(w.isVisible())
        self.assertEqual(p._watch.isActive(), M.P.IS_WIN)             # Linux and macOS: changeEvent instead of a timer
        p.hide()
        QTest.qWait(300)
        self.assertEqual(self.running(), [])

    def test_a_hidden_studio_builds_no_rows(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        w.hide()
        self.s.conf["scenes"] = [{"name": "Night", "steps": []}]
        with mock.patch.object(ST.Row, "__init__", side_effect=AssertionError):
            self.s.changed.emit()

    # --- the window
    def test_geometry_is_kept_and_stays_on_the_screen(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        QTest.qWait(200)                                             # X11: the window manager has put its frame on it
        w.resize(1000, 640)
        w.move(100, 80)
        QTest.qWait(600)
        self.assertEqual(self.s.conf["studio_window"], {"x": 100, "y": 80, "w": 1000, "h": 640})
        for saved, inside in (({"x": 9000, "y": 9000, "w": 1000, "h": 640}, True), ({"x": "?", "w": []}, True), ("x", True)):
            with self.subTest(saved=saved):
                ST.choose(p, "standard", show=False)
                p._studio.deleteLater(); p._studio = None
                self.s.conf["studio_window"] = saved
                ST.choose(p, "studio", show=True)
                self.assertTrue(SCREEN.adjusted(-8, 0, 8, 0).contains(p._studio.geometry()), p._studio.geometry())

    @unittest.skipUnless(QFontDatabase.families(), "the offscreen platform has no font here: every letter is a wide box")
    def test_fits_its_columns(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        for width in (340, 512, 660, 900, 1180, 1800):
            w.resize(width, 700)
            QTest.qWait(30)
            for c in w.cols:
                if c.isVisible():
                    self.assertLessEqual(c.geometry().right(), w.width())
                    self.assertLessEqual(c.inner.minimumSizeHint().width(), c.width(), width)

    # --- the lists
    def test_a_click_switches_the_tv(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        rows = p._studio.parts["tvs"].tvs
        self.assertEqual(list(rows), [d["ip"] for d in TVS])
        with mock.patch.object(self.s, "select_device") as pick:
            rows[TVS[1]["ip"]].click()
        self.assertEqual(pick.call_args[0][0]["ip"], TVS[1]["ip"])

    def test_scenes_and_queue(self):
        p, s = self.panel, self.s
        s.conf["scenes"] = [{"name": "Настройки", "steps": []}]       # a name is never translated
        m = s.media
        m.items = [{"src": f"C:/x/{i}.mp4", "title": f"Part {i}"} for i in range(100)]
        m.order, m.pos, m.phase = list(range(100)), 50, "playing"
        with mock.patch.object(F, "LANG", "en"):
            ST.choose(p, "studio", show=True)
            parts = p._studio.parts
            self.assertEqual(parts["scenes"].rows.itemAt(0).widget().name.text(), "Настройки")
        rows = [parts["queue"].rows.itemAt(i).widget() for i in range(parts["queue"].rows.count())]
        self.assertEqual(len(rows), ST.QUEUE)
        at = next(i for i, r in enumerate(rows) if r.current)
        self.assertEqual(rows[at].name.text(), "Part 50")
        with mock.patch.object(m, "jump") as jump:
            rows[at + 1].click()
        jump.assert_called_once_with(51)
        m.items, m.order, m.phase = [], [], "idle"
        s.changed.emit()
        self.assertTrue(parts["queue"].isHidden())

    # --- the keyboard
    def test_keys(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        w = p._studio
        w.setFocus()
        key = lambda k: M.F.QKeyEvent(M.F.QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier)
        with mock.patch.object(p, "_handle_key", return_value=True) as tv:
            self.assertTrue(w._key(key(Qt.Key.Key_Up), w))
            self.assertEqual(tv.call_count, 1)
            self.assertFalse(w._key(key(Qt.Key.Key_Tab), w))           # goes round the window
            row = w.parts["tvs"].tvs[TVS[0]["ip"]]
            hit = []
            row.clicked.connect(lambda: hit.append(1))
            with mock.patch.object(self.s, "select_device"):
                self.assertTrue(w._key(key(Qt.Key.Key_Return), row))   # a button reached with Tab: it is pressed
            self.assertEqual((hit, tv.call_count), ([1], 1))
            self.assertFalse(w._key(key(Qt.Key.Key_A), p.type_edit))   # typed, not sent
            self.assertTrue(w._key(key(Qt.Key.Key_Escape), row))
            self.assertTrue(w.isVisible())                             # Esc never closes the window
        self.assertEqual(p.i_cast.focusPolicy(), Qt.FocusPolicy.TabFocus)
        ST.choose(p, "standard")
        self.assertEqual(p.i_cast.focusPolicy(), Qt.FocusPolicy.NoFocus)

    def test_the_key_help_stays_through_a_sync(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        p._kb_help(True)
        self.s.changed.emit()
        self.assertTrue(p.kb_help.isVisible())

    def test_the_keyboard_row_does_not_say_that_esc_closes_studio(self):
        p = self.panel
        for m, says in (("standard", True), ("studio", False), ("standard", True)):
            ST.choose(p, m, show=True)
            QTest.qWait(100)
            p._set_kb_mode("all")
            said = " ".join(p.kb_switch._now())
            self.assertEqual("Esc" in said, says, m)
            self.assertEqual("Esc" in p.kb_switch.sub.text(), says, m)

    def test_close_hides_and_quits_only_with_no_tray(self):
        p = self.panel
        ST.choose(p, "studio", show=True)
        with mock.patch.object(ST.QApplication, "quit") as quit_:
            p._studio.close()
            quit_.assert_not_called()
            self.assertFalse(ST.shown(p))
            p.show_panel()
            with mock.patch.object(p, "tray_missing", lambda: True):
                p._studio.close()
            quit_.assert_called_once()


for _n in dir(M.PanelTest):
    if _n.startswith("test_"):
        setattr(Studio, _n, None)                                     # run in test_motion already

if __name__ == "__main__":
    unittest.main()
