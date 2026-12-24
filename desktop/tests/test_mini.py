# SPDX-License-Identifier: MIT
"""The compact view (fling_mini): its row of keys, its menu, what it shows while something needs
the person, and the switch to the full view and back in one step."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
if sys.platform == "win32":                 # real letters: words are measured below
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, QObject, QRect, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QAbstractButton, QMenu  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_mini as MINI  # noqa: E402

F = M.F
TV = {"name": "Mi TV Stick 4K", "ip": "192.0.2.20"}
TAB = {"title": "Big Buck Bunny", "url": "https://vimeo.com/1084537"}


class Boxes(QObject):
    """Every place and size a window takes."""
    def __init__(self, w):
        super().__init__(w)
        self.w, self.seen = w, []
        w.installEventFilter(self)

    def eventFilter(self, o, e):
        if e.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            g = QRect(self.w.geometry())
            if not self.seen or self.seen[-1] != g:
                self.seen.append(g)
        return False


class Mini(M.PanelTest):
    playing = queue = stuck = False
    status = {"state": "PLAYING", "title": "Big Buck Bunny", "subtitle": "Blender", "elapsed": 9.0, "duration": 600.0}

    def setUp(self):
        super().setUp()
        self.geo = QRect(0, 0, 1707, 1019)
        S = F.State
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(type(self.panel.screen()), "availableGeometry", lambda s: QRect(self.geo)),
                  mock.patch.object(S, "panel", property(lambda s: "casting" if self.playing else "idle")),
                  mock.patch.object(S, "yt_live", property(lambda s: self.queue)),
                  mock.patch.object(S, "cast_stuck", property(lambda s: self.stuck)),
                  mock.patch.object(S, "status", property(lambda s: self.status)),
                  mock.patch.object(S, "scan", lambda s: None),
                  mock.patch.object(S, "check_online", lambda s, *a, **k: None),
                  mock.patch.object(F.Artwork, "set_url", lambda s, u: None)):
            p.start()
            self.addCleanup(p.stop)
        self.ws.append(self.panel.side)
        st = self.st = self.panel.state
        st.catt_ok = True
        st.devices, st.device, st.tab = [TV], TV, dict(TAB)
        st.adb_ok = lambda *a, **k: self.ready
        st.atv.paired = lambda ip: self.ready
        st.tv_volume = {"level": 20, "max": 100, "muted": False}
        self.ready = True
        st.conf.update(compact=True, ext_seen=True)
        st.conf.pop("hide_tabs", None)
        self.panel.sync()

    def show(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self.panel.sync()
        QTest.qWait(30)
        return self.panel.mini

    def seen(self, *ws):
        return [w.isVisibleTo(self.panel) for w in ws]

    def menu(self):
        m = QMenu()
        self.addCleanup(m.deleteLater)
        self.panel.corner.fill_menu(m)
        return [a.text() for a in m.actions() if a.text()]

    def test_theme_menu_uses_saved_presets_and_keeps_the_current_one(self):
        conf = self.st.conf
        conf.update(theme="forest", theme_light="paper", theme_dark="midnight")
        with mock.patch.object(F, "restart_ui") as restart, mock.patch.object(F, "save_conf") as save:
            for index, expected in ((2, "forest"), (1, "paper"), (2, "midnight"), (0, "auto")):
                menu = QMenu()
                self.panel.corner.fill_menu(menu, "theme")
                actions = [a for a in menu.actions() if a.isCheckable()]
                self.assertEqual(len(actions), 3)
                self.assertEqual(sum(a.isChecked() for a in actions), 1)
                actions[index].trigger()
                self.assertEqual(conf["theme"], expected)
                menu.deleteLater()
            self.assertEqual(restart.call_count, 3)
            self.assertEqual(save.call_count, 3)

    def test_quit_is_last_in_both_views(self):
        self._open()
        for compact in (True, False):
            self.st.conf["compact"] = compact
            self.panel.sync()
            names = self.menu()
            self.assertEqual(names[-1], F.tr("Выйти из FlingPort"))
            self.assertEqual(names.count(names[-1]), 1)
            self.assertIn(F.tr("Подключение…"), names)

    def test_no_card_of_the_second_window_under_it(self):
        """1.1.0: the mini apps and the "Browser" card stood under the compact view once a card had been changed,
        and it was as tall as the screen."""
        import fling_widgets as W
        p, lib = self.panel, self.panel.widgets.library
        self.st.conf["side_window"] = False                  # as closed by the person: the compact view all the same
        self._open()
        bare = {}
        for playing in (False, True):
            self.show(playing=playing)
            bare[playing] = p.height()
        for n in ("MMM-FlingPortSleep", "MMM-FlingPortTools"):
            pkg = W.Package(W.read_package(os.path.join(W.assets(), "modules", n)))
            lib.install(pkg, list(pkg.permissions), [], W.bundled_start(os.path.join(W.assets(), "modules", n), "ru"))
        self.assertFalse(lib.untouched)
        on = lambda: [n for n, c in p.widgets.cards.items() if c.isVisibleTo(p)]
        for playing in (False, True):
            self.show(playing=playing)
            self.assertEqual((on(), p.widgets.isVisibleTo(p), p.height()), ([], False, bare[playing]), playing)
        p.toggle_compact()                                   # the full view has them, in the panel or beside it
        QTest.qWait(30)
        self.assertEqual(p._side, "closed")
        self.st.conf["side_window"] = True
        p.sync()
        QTest.qWait(30)
        self.assertEqual(p._side, "open")
        self.assertTrue({"MMM-FlingPortSleep", "MMM-FlingPortTools"} <= {n for n, c in p.widgets.cards.items() if c.isVisibleTo(p.side)})
        p.toggle_compact()
        QTest.qWait(30)
        self.assertEqual((on(), p.height()), ([], bare[True]))

    def test_the_row_while_something_plays(self):
        self._open()
        k = self.show(playing=True).keys
        for size in "sml":
            self.panel.apply_layout({**LY.preset("classic"), "keys": size})
            QTest.qWait(30)
            row = [k.back, k.home, k.rew, k.play, k.fwd, k.stop, k.power]
            g = [b.geometry() for b in row]
            self.assertEqual([b for b in k.all if b.isVisible()], row)
            self.assertEqual((g[0].left(), g[-1].right() + 1), (0, k.width()))
            self.assertAlmostEqual(g[3].center().x() * 2 + 1, k.width(), delta=1)
            gaps = [b.left() - a.right() - 1 for a, b in zip(g, g[1:])]
            inside, between = [gaps[i] for i in (0, 2, 3)], [gaps[i] for i in (1, 4)]
            self.assertGreaterEqual(gaps[5], 2 * max(inside), (size, gaps))           # Power isn't hit for Stop
            self.assertGreaterEqual(min(between), 2 * max(inside), (size, gaps))      # Stop isn't hit for forward
            self.assertGreaterEqual(min(r.width() for r in g), MINI.KEY_MIN)

    def test_a_queue_has_eight_keys_and_stop_in_the_menu(self):
        self._open()
        k = self.show(playing=True).keys
        self.assertNotIn(F.tr("Остановить трансляцию"), self.menu())
        self.show(queue=True)
        for size in "sml":
            self.panel.apply_layout({**LY.preset("classic"), "keys": size})
            QTest.qWait(30)
            row = [b for b in k.all if b.isVisible()]
            self.assertEqual(row, [k.back, k.home, k.prev, k.rew, k.play, k.fwd, k.next, k.power])
            self.assertGreaterEqual(min(b.width() for b in row), MINI.KEY_MIN)
            self.assertGreaterEqual(min(b.x() - a.geometry().right() - 1 for a, b in zip(row, row[1:])), 4)
        self.assertEqual(self.menu().count(F.tr("Остановить трансляцию")), 1)

    def test_a_tv_without_a_remote_keeps_stop_on_the_row(self):
        k = self.show(playing=True, queue=True, ready=False).keys
        self.assertEqual(self.seen(k.stop, k.prev, k.next, k.back, k.power), [True, True, True, False, False])

    def test_the_files_row_goes_with_the_full_view(self):
        p = self.panel
        for compact in (False, True, False, True):
            self.st.conf["compact"] = compact
            p.sync()                                                        # at once, with no signal of the state
            self.assertEqual(p.i_open.isHidden(), compact)

    def test_the_menu_has_what_works_only(self):
        send, again = F.tr("Отправить эту вкладку"), F.tr("Обновить, что играет")
        self.assertFalse({send, again} & set(self.menu()))                  # nothing plays: the key is on the card
        self.show(playing=True)
        self.assertEqual([self.menu().count(x) for x in (send, again)], [1, 1])
        self.st.conf["hide_tabs"] = True
        self.assertNotIn(send, self.menu())
        self.st.conf.pop("hide_tabs")
        self.st.tab = None
        self.assertNotIn(send, self.menu())
        self.st.conf["compact"] = False
        self.assertNotIn(again, self.menu())
        self.assertEqual(len(self.menu()), len(set(self.menu())))

    def test_every_icon_key_has_a_name(self):
        for kw in ({}, {"playing": True, "queue": True}):
            m = self.show(**kw)
            for b in self.panel.findChildren(QAbstractButton):
                # the picture beside a slider without the TV's own mute is no key
                if b.isVisibleTo(self.panel) and not b.text().strip() and b.cursor().shape() != Qt.CursorShape.ArrowCursor:
                    self.assertTrue(b.toolTip(), (type(b), b.parent(), b.geometry(), b.icon().isNull()))
                    if m.isAncestorOf(b) or m.tools.isAncestorOf(b):
                        self.assertTrue(b.accessibleName(), b.toolTip())

    def test_nothing_plays(self):
        m = self.show()
        self.assertEqual(self.seen(m.send, m.link, m.file, m.pick), [True, True, False, False])
        self.st.tab = None                                                  # no page: a file or the copied link
        self.show()
        self.assertEqual(self.seen(m.tab, m.send, m.file, m.link), [False, False, True, True])
        with mock.patch.object(self.st.media, "play_files_dialog") as f:
            m.file.click()
        f.assert_called_once_with()
        self.assertFalse(self.panel.isVisible())                            # the dialog isn't behind the panel
        self.panel.show()
        self.st.conf.pop("ext_seen")                                        # no extension: the full view offers it
        self.show()
        self.assertEqual(self.seen(m.tab, m.file, m.link), [False, True, True])
        self.st.conf["hide_tabs"] = True
        self.show()
        self.assertEqual(self.seen(m.tab, m.file, m.send, m.link), [False, True, False, True])

    @unittest.skipUnless(sys.platform == "win32", "measured with the fonts of Windows")
    def test_two_long_words_stand_apart(self):
        """French at the smallest keys: both words whole, neither key over the other."""
        self.st.tab = None
        self.show()
        self.panel.apply_layout({**LY.preset("classic"), "keys": "s"})
        m = self.panel.mini
        m.file.setText(" Fichier vers la TV"); m.link.setText(" Lien vers la TV")
        self.show()
        self._open()
        at = [QRect(b.mapTo(m, b.rect().topLeft()), b.size()) for b in (m.file, m.link)]
        self.assertFalse(at[0].intersects(at[1]), at)
        self.assertLessEqual(at[1].right(), self.panel.body_w - F.EDGE_KEY)
        for b in (m.file, m.link):
            pad = int(b._pad.split(":0 ")[1].split("px")[0])
            self.assertGreaterEqual(b.width(), b.fontMetrics().horizontalAdvance(b.text()) + 19 + 2 * pad, b.text())

    def test_no_tv_offers_the_list(self):
        self.st.device = None
        m = self.show(ready=False)
        self.assertEqual(self.seen(m.pick, m.link, m.keys, self.panel.i_vol), [True, False, False, False])
        with mock.patch.object(self.panel, "_picker_toggle") as f:
            m.pick.click()
        f.assert_called_once_with()

    def test_the_name_opens_the_list_above_the_footer(self):
        p = self.panel
        self._open()
        QTest.mousePress(p.dev_name, Qt.MouseButton.LeftButton)
        w = p._devices
        self.assertTrue(w.isVisible() and self.geo.contains(w.geometry()))
        self.assertLess(w.geometry().bottom(), p.dev_name.mapToGlobal(p.dev_name.rect().topLeft()).y())
        w.hide()

    def test_a_long_name_keeps_its_mark_and_its_tooltip(self):
        name = "Телевизор в гостиной на втором этаже"
        n = F.NameLabel(12)
        self.ws.append(n)
        n.set_tail(" ▾")
        n.resize(120, 20)
        n.setText(name)
        n.show()
        self.assertTrue(n.shown().endswith("… ▾"), n.shown())
        self.assertIn(name, n.toolTip())
        n.resize(900, 20)
        self.assertEqual(n.shown(), name + " ▾")
        self.assertEqual(n.text(), name)

    def test_pairing_is_not_hidden(self):
        p = self.panel
        with mock.patch.object(F.State, "device_kind", lambda s, d: "googletv"):
            self.show(ready=False)
            self.assertTrue(p.r_setup_pair.isVisibleTo(p))
            self.st.tv_pairing = "pin"
            self.show()
            self.assertTrue(p.pin_edit.isVisibleTo(p))
            self.assertFalse(p.b_modes.isVisibleTo(p))
        self.st.tv_pairing = "idle"
        self.st.last_error = "x"
        self.show(ready=True)
        self.assertTrue(p.err_box.isVisibleTo(p))

    def test_a_stream_has_no_dead_bar(self):
        self.status = {**self.status, "duration": None, "elapsed": None}
        m = self.show(playing=True)
        self.assertFalse(m.time.isVisibleTo(self.panel))

    def test_one_step_to_the_full_view_and_back(self):
        p = self.panel
        away = mock.patch.object(F.Panel, "_hide_if_away", lambda s: None)      # Linux: no window manager here
        away.start()                                                            # says the panel is the active one
        self.addCleanup(away.stop)
        for geo in (QRect(0, 0, 1707, 1019), QRect(0, 0, 600, 1019)):       # with a second window and without
            for side in (True, False):
                for playing in (False, True):
                    self.geo, self.playing = geo, playing
                    self.st.conf.update(compact=True, side_window=side)
                    p.sync()
                    self._open()
                    box, log = QRect(p.geometry()), Boxes(p)
                    for _ in range(2):
                        log.seen.clear()
                        p.toggle_compact()
                        QTest.qWait(250)
                        end = p.geometry()
                        with self.subTest(geo=geo.width(), side=side, playing=playing, compact=self.st.conf["compact"]):
                            self.assertLessEqual(len({(g.width(), g.height()) for g in log.seen}), 1, log.seen)
                            self.assertTrue(geo.contains(end), end)
                            self.assertEqual(end.right(), box.right())
                            self.assertEqual(end.bottom(), box.bottom())
                    self.assertEqual(p.geometry(), box)
                    p.hide()

    def test_the_layout_of_the_full_view_survives(self):
        lay = LY.normalize({"order": ["cast", "volume", "tv", "modes", "apps", "keyboard"], "hidden": ["modes"], "keys": "l"})
        p = self.panel
        p.apply_layout(lay)
        self.assertEqual(p.body_w, MINI.W["l"])
        self.st.conf["compact"] = False
        p.sync()
        self.assertEqual((p.layout_now, p.body_w), (lay, LY.PANEL_W["l"]))
        self.assertEqual(self.seen(p.corner, p.foot_tools, p.mini, p.mini.tools, p.b_modes), [True, True, False, False, False])

    def test_hidden_blocks_stay_hidden(self):
        p = self.panel
        p.apply_layout({**LY.preset("classic"), "hidden": ["volume", "cast"], "preset": None})
        m = self.show(playing=True)
        self.assertEqual(self.seen(p.b_vol, m.cast, m.idle), [False, False, False])
        self.assertEqual(self.seen(m.keys.back, m.keys.play), [True, False])

    def test_the_menu_opens_inside_the_screen(self):
        self._open()
        got = []
        with mock.patch.object(F.R.PagedMenu, "exec", lambda m, at: got.append(QRect(at, m.sizeHint()))):
            self.panel.mini.tools.menu.click()
        self.assertTrue(self.geo.contains(got[0]), got)

    def test_esc_closes(self):
        self._open()
        self.panel._hook_key(0x1B, False, False)
        QTest.qWait(300)
        self.assertFalse(self.panel.isVisible())


for _n in [n for n in dir(M.PanelTest) if n.startswith("test_")]:     # that module's own tests run there
    setattr(Mini, _n, None)

if __name__ == "__main__":
    unittest.main()
