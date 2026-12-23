# SPDX-License-Identifier: MIT
"""Pictures instead of tables: the panel arranged on its own picture (fling_panelboard), choices and
actions as tiles (fling_tiles), the TV's facts in cards (fling_tvinfo).
Run: python -m unittest tests.test_pictures"""
import os
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QPoint, QPointF, QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QMouseEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_layout as LY  # noqa: E402
import fling_panelboard as PB  # noqa: E402
import fling_tiles as TL  # noqa: E402
import fling_tvinfo as TV  # noqa: E402

F, APP = M.F, M.APP
NoMod = Qt.KeyboardModifier.NoModifier
Ctrl = Qt.KeyboardModifier.ControlModifier


class Page(M.Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(F, "save_conf", lambda c: None)
        p.start()
        self.addCleanup(p.stop)

    def page(self, conf=None):
        lab = lambda t: F.label(t, wrap=True)
        s = types.SimpleNamespace(conf=dict(conf or {}))
        page = LY.LayoutPage(s, None, lab, lab, lab)
        self.ws.append(page)
        page.resize(760, 1100)
        page.show()
        QTest.qWait(30)
        return page

    def order(self, page):
        return [s.block for s in page.board.shown()]

    def mouse(self, w, kind, at):
        """`at`: a point of `w`; one that has moved under the mouse gets the same point on the screen."""
        up = kind == QEvent.Type.MouseButtonRelease
        APP.sendEvent(w, QMouseEvent(kind, QPointF(w.mapFromGlobal(at)), QPointF(at),
                                     Qt.MouseButton.NoButton if kind == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton,
                                     Qt.MouseButton.NoButton if up else Qt.MouseButton.LeftButton, NoMod))

    def drag(self, page, block, onto, drop=True):
        s, t = page.board.strips[block], page.board.strips[onto]
        a = s.mapToGlobal(QPoint(12, 12))
        by = t.y() - s.y() + (t.height() if t.y() > s.y() else 0)
        self.mouse(s, QEvent.Type.MouseButtonPress, a)
        for k in range(1, 11):
            self.mouse(s, QEvent.Type.MouseMove, a + QPoint(0, round(by * k / 10)))
        if drop:
            self.mouse(s, QEvent.Type.MouseButtonRelease, a + QPoint(0, by))
            QTest.qWait(250)                        # the blocks come to rest
        return s


class BoardTest(Page):
    def test_dragged_with_the_mouse(self):
        page = self.page()
        self.drag(page, "cast", "tv")
        self.assertEqual(self.order(page), ["cast", "tv", "modes", "volume", "apps", "keyboard"])
        self.assertEqual(page.state.conf["layout"]["order"][0], "cast")
        self.drag(page, "tv", "keyboard")
        self.assertEqual(self.order(page)[-1], "tv")
        page.undo()
        self.assertEqual(self.order(page), ["cast", "tv", "modes", "volume", "apps", "keyboard"])
        page.revert()
        self.assertEqual(self.order(page), list(LY.MOVABLE))
        self.assertNotIn("layout", page.state.conf)

    def test_a_click_moves_nothing(self):
        page = self.page()
        QTest.mouseClick(page.board.strips["volume"], Qt.MouseButton.LeftButton, pos=QPoint(12, 12))
        self.assertEqual(page.history, [])

    def test_esc_puts_it_back(self):
        page = self.page()
        s = self.drag(page, "cast", "tv", drop=False)
        self.assertEqual(self.order(page)[0], "cast")
        QTest.keyClick(s, Qt.Key.Key_Escape)
        self.assertEqual(self.order(page), list(LY.MOVABLE))
        self.assertIsNone(page.board.drag)
        self.assertEqual(page.history, [])

    def test_taken_off_and_put_back(self):
        page = self.page()
        s = page.board.strips["volume"]
        QTest.mouseClick(s.minus, Qt.MouseButton.LeftButton)
        self.assertEqual(page.lay["hidden"], ["volume"])
        QTest.qWait(400)
        self.assertGreater(s.y() + 1, page.board._foot)              # below the panel's last row
        QTest.mouseClick(s, Qt.MouseButton.LeftButton, pos=QPoint(12, 12))
        self.assertEqual((page.lay["hidden"], self.order(page)), ([], list(LY.MOVABLE)))   # at its old place

    def test_the_settings_row_stays_in_its_place(self):
        page = self.page()
        q = page.board.strips["quick"]
        self.drag(page, "quick", "tv")
        QTest.keyClick(q, Qt.Key.Key_Up, Ctrl)
        self.assertEqual(self.order(page), list(LY.MOVABLE))
        QTest.keyClick(q, Qt.Key.Key_Delete)
        self.assertEqual(page.lay["hidden"], ["quick"])

    def test_keyboard(self):
        page = self.page()
        s = page.board.strips["volume"]
        QTest.keyClick(s, Qt.Key.Key_Up, Ctrl)
        self.assertEqual(self.order(page)[:3], ["tv", "volume", "modes"])
        self.assertEqual(s.accessibleName().split(", ")[1], "2 / 6")         # what a screen reader says after it
        QTest.keyClick(s, Qt.Key.Key_Delete)
        self.assertIn("volume", page.lay["hidden"])
        QTest.keyClick(s, Qt.Key.Key_Return)
        self.assertNotIn("volume", page.lay["hidden"])

    def test_steps_over_a_hidden_block(self):
        """The hidden one is not in the picture: one press moves past the next block that is."""
        page = self.page({"layout": {"order": list(LY.MOVABLE), "hidden": ["modes"], "tiles": 0, "keys": "m", "pad": None}})
        QTest.keyClick(page.board.strips["volume"], Qt.Key.Key_Up, Ctrl)
        self.assertEqual(self.order(page)[:2], ["volume", "tv"])

    def test_menu_has_the_same(self):
        page, seen = self.page(), []
        with mock.patch.object(PB.QMenu, "exec", lambda m, *a: seen.append([(a.text(), a.isEnabled()) for a in m.actions()])):
            QTest.keyClick(page.board.strips["tv"], Qt.Key.Key_Return)
        self.assertEqual([e for _, e in seen[0]], [False, True, True])

    def test_beside_the_remote(self):
        """With the second window, casting and the Settings row stand in it: hidden or shown, not dragged."""
        page = self.page()
        page.panel = types.SimpleNamespace(_side="open", apply_layout=lambda lay: None)
        page._paint()
        QTest.qWait(250)                                 # the blocks come to rest
        b = page.board
        self.assertEqual(self.order(page), [x for x in LY.MOVABLE if x != "cast"])
        self.assertGreater(b.strips["cast"].y(), b._foot)
        self.assertEqual(b.strips["keyboard"].accessibleName().split(", ")[1], "5 / 5")
        QTest.keyClick(b.strips["cast"], Qt.Key.Key_Up, Ctrl)
        self.assertEqual(page.history, [])
        self.drag(page, "volume", "tv")
        self.assertEqual(page.lay["order"], ["volume", "tv", "modes", "apps", "keyboard", "cast"])
        QTest.mouseClick(b.strips["cast"].minus, Qt.MouseButton.LeftButton)
        self.assertEqual(page.lay["hidden"], ["cast"])
        page.panel._side = "off"                         # a narrow screen, the mini remote: under the remote again
        page.lay = LY.toggle(page.lay, "cast")
        page._paint()
        self.assertEqual(self.order(page)[-1], "cast")
        self.assertFalse(page.grab().isNull())

    def test_the_mini_remote_says_what_it_takes(self):
        for conf, says in (({}, False), ({"compact": True}, True), ({"compact": True, "studio": True}, False)):
            self.assertEqual(self.page(conf).mini_note.isVisible(), says)

    def test_undo_takes_the_look_back_too(self):
        page = self.page({"keys_style": "outline"})
        self.addCleanup(setattr, F.T, "key_style", F.T.key_style)
        self.addCleanup(setattr, F.T, "key_shape", F.T.key_shape)
        page.shape.b[2].click()
        page.keys.b[2].click()
        page.default()
        self.assertEqual((page.state.conf, page.style.index(), page.shape.index()), ({}, 0, 0))
        self.assertFalse(page.b_default.isEnabled())
        page.undo()
        self.assertEqual((page.lay["keys"], LY.look(page.state.conf)), ("l", {"keys_style": "outline", "keys_shape": "square"}))
        page.undo(); page.undo()
        self.assertEqual((page.state.conf, page.b_undo.isEnabled()), ({"keys_style": "outline"}, False))
        page.style.b[1].click()
        page.revert()
        self.assertEqual((page.state.conf, page.style.index()), ({"keys_style": "outline"}, 2))

    def test_everything_drawn(self):
        for theme in ("dark", "light"):
            F.T = F.Theme(APP, {"theme": theme})
            for pid in LY.PRESETS:
                for st in LY.STYLES:
                    F.T.key_style = st
                    page = self.page({"layout": LY.preset(pid)})
                    self.assertEqual(page.presets.index(), list(LY.PRESETS).index(pid))
                    self.assertFalse(page.grab().isNull())
                    page.hide()
        F.T = F.Theme(APP, {})

    def test_arrange(self):
        d = LY.normalize({"order": list(LY.MOVABLE), "hidden": ["modes", "apps"]})
        out = LY.arrange(d, ["cast", "tv", "volume", "keyboard"])
        self.assertEqual(out["order"], ["cast", "modes", "tv", "apps", "volume", "keyboard"])
        self.assertEqual(out["hidden"], ["modes", "apps"])
        # neither named nor hidden (it stands in the second window): it keeps its place
        self.assertEqual(LY.arrange(LY.preset("classic"), ["volume", "tv", "modes", "apps", "keyboard"])["order"][-1], "cast")


class Pictures(Page):
    def test_template_and_choices(self):
        page = self.page()
        page.presets.b[1].click()
        self.assertEqual(page.lay["preset"], "compact")
        self.assertEqual((page.keys.index(), page.tiles.index()), (0, LY.TILES.index(5)))
        page.keys.b[2].click()
        self.assertEqual((page.lay["keys"], page.lay["preset"], page.presets.index()), ("l", None, -1))
        self.assertFalse(any(b.isChecked() for b in page.presets.b))
        page.pad.b[2].click()
        self.assertEqual(page.lay["pad"], "media")

    def test_arrow_keys(self):
        got = []
        w = TL.Picker([(n, lambda p, r: None) for n in "abc"], 0, got.append, cols=3)
        self.ws.append(w)
        w.show()
        QTest.keyClick(w.b[0], Qt.Key.Key_Left)
        QTest.keyClick(w.b[0], Qt.Key.Key_Right)
        QTest.keyClick(w.b[1], Qt.Key.Key_Return)
        self.assertEqual((got, w.index()), ([1, 1], 1))

    def test_names_are_whole(self):
        for name in ("OK", "Schließen erzwingen und Zurücksetzen", "Закрыть приложение"):
            for row in (False, True):
                t = TL.Tile("home", name, lambda: None, row=row)
                self.ws.append(t)
                t.resize(t.sizeHint())
                self.assertFalse(t.cut())
                t.resize(t.least() - 4, t.height())
                self.assertTrue(t.cut())


SAID = """maker=Xiaomi
model=MiTV-AFKR0
patch=2026-09-01
mem=MemTotal:        1992294 kB MemAvailable:     461824 kB
up=100923
apps=146
"""


class TvFacts(M.Base):
    def test_what_the_tv_says(self):
        self.assertEqual(TV.more(SAID), {"patch": "2026-09-01", "mem_total": 1992294 * 1024, "mem_free": 461824 * 1024,
                                         "uptime": 100923, "apps": 146})
        self.assertEqual(TV.more("patch=\nmem=\nup=\napps=0\nmem=grep: denied\n"), {})       # an old or a strict TV
        self.assertEqual(TV.more(None), {})

    def test_a_slow_list_of_apps_costs_no_other_fact(self):
        """`pm list packages` can outlast the call: the facts are on the screen before it is asked."""
        calls = []

        def adb(ip, cmd, **kw):
            calls.append(cmd[-1])
            if "pm list" in cmd[-1]:
                if slow:
                    raise F.AdbTimeout(cmd, 20)
                return types.SimpleNamespace(returncode=0, stdout="apps=146\n", stderr="")
            return types.SimpleNamespace(returncode=0, stderr="", stdout=SAID.replace("apps=146\n", "")
                                         + "data=/dev/x 4.3G 3.3G 1.0G 77% /data\n")

        def bg(fn, done):
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            done(r, e)
        for slow in (True, False):
            calls.clear()
            w = types.SimpleNamespace(_info={}, state=types.SimpleNamespace(bg=bg), _tools_sync=lambda: None)
            with mock.patch.object(F, "adb_cmd", adb):
                F.SetupWindow._fetch_info(w, "192.0.2.20")
            i = w._info["192.0.2.20"]
            self.assertEqual((i["model"], i["total"], i["free"], i["uptime"]), ("MiTV-AFKR0", "4.3G", "1.0G", 100923))
            self.assertEqual((len(calls), i.get("apps")), (2, None if slow else 146))

    def test_sizes(self):
        self.assertEqual(TV.size_of("1.0G"), 1 << 30)
        self.assertEqual(TV.size_of("812M"), 812 << 20)
        for bad in (None, "", "-", "lots"):
            self.assertIsNone(TV.size_of(bad))

    def test_cards(self):
        i = {**TV.more(SAID), "maker": "Xiaomi", "model": "MiTV", "screen": "3840x2160", "free": "1.0G", "total": "4.3G"}
        f = TV.facts(i, "192.0.2.20:5555")
        self.assertEqual(len(f), 6)
        self.assertNotIn(" ГБ", f[0][1] + f[1][1])                 # a number and its unit stay on one line
        self.assertAlmostEqual(f[1][2], 1 - 1 / 4.3, 2)
        self.assertEqual([x[2] for x in f[2:]], [None] * 4)
        self.assertEqual(len(TV.facts({"model": "X"}, "192.0.2.20:5555")), 1)            # only what is known

    def test_arabic_reads_from_the_right(self):
        said = {"свободно {free} из {total}": "{free} حرة من {total}", "патч %s": "تصحيح %s"}
        with mock.patch.object(F, "tr", lambda s: said.get(s, s)):
            i = {"mem_free": 1 << 30, "mem_total": 4 << 30, "patch": "2026-09-01"}
            self.assertTrue(TV.facts(i, "x")[0][1].startswith("\u200f\u2066"))
            self.assertIn("\u20662026-09-01\u2069", TV.about(i))

    def test_every_action_is_there_and_the_restart_is_last(self):
        got = []
        c = TV.Card(got.append)
        self.ws.append(c)
        for b in c.cmds:
            b.click()
        self.assertEqual(sorted(got), sorted(["screenshot", "apk", "home", "wake", "sleep", "settings", "apps", "devopts",
                                              "force_stop", "console", "reconnect", "disconnect", "tvtweaks", "reboot"]))
        self.assertEqual((got[-1], [b.tone for b in c.cmds].count("danger")), ("reboot", 1))
        c.again.click()
        self.assertEqual(got[-1], "info")
        for i in (None, {}, {"model": "X", "maker": "Y", "android": "14"}):
            c.show_tv("Living room", i, "192.0.2.20:5555")
            self.assertFalse(c.grab().isNull())


if __name__ == "__main__":
    unittest.main()
