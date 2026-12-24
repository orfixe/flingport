# SPDX-License-Identifier: MIT
"""One press, one command, to the TV it was pressed for: held keys, the keyboard, shortcuts, a
second click, another TV chosen meanwhile, a link that is down.
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent, QShortcut  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

F = M.F
A = {"name": "Living room", "ip": "192.0.2.20"}
B = {"name": "Kitchen", "ip": "192.0.2.21"}
LEFT = Qt.MouseButton.LeftButton


def setUpModule():
    """The texts looked for here are the Russian ones, whatever this computer speaks."""
    p = mock.patch.object(F, "LANG", "ru")
    p.start()
    unittest.addModuleCleanup(p.stop)


class Bench(M.PanelTest):
    for _n in dir(M.PanelTest):
        if _n.startswith("test_"):
            locals()[_n] = None                         # its own tests run in their own file

    def setUp(self):
        super().setUp()
        self.sent = []
        self.paired, self.adb = True, False
        S = F.State
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(S, "scan", lambda s: None),
                  mock.patch.object(S, "check_online", lambda s, *a, **k: None),
                  mock.patch.object(S, "_catt", lambda s, args, **k: self.sent.append((s.ip, *args))),
                  mock.patch.object(F.ATV, "key", lambda a, ip, code: self.sent.append((ip, code))),
                  mock.patch.object(F.Artwork, "set_url", lambda s, u: None)):
            p.start()
            self.addCleanup(p.stop)
        st = self.st = self.panel.state
        self.ws.append(self.panel.side)
        st.catt_ok, st.conf["ext_seen"] = True, True
        st.devices, st.device = [A, B], A
        st.adb_ok = lambda *a, **k: self.adb
        st.atv.paired = lambda ip: self.paired
        st.atv.connected, st.atv.host = True, A["ip"]
        self.panel.modes.set_mode("dpad")
        self.panel.sync()
        self.panel.show_panel(fade=False)
        QTest.qWait(60)

    def play(self, **kw):
        self.st.status = dict({"state": "PLAYING", "title": "Big Buck Bunny", "elapsed": 60.0, "duration": 600.0}, **kw)
        self.panel.sync()

    def hold_ring(self, way="up"):
        ring = self.panel._dpad[way].parent()
        c = ring.width() // 2
        at = {"up": QPoint(c, 14), "right": QPoint(ring.width() - 14, c)}[way]
        QTest.mousePress(ring, LEFT, pos=at)
        return lambda: QTest.mouseRelease(ring, LEFT, pos=at)

    def key(self, k, repeat=False, text=""):
        self.panel._handle_key(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier, text, repeat))


class Held(Bench):
    def test_an_arrow_held_while_another_tv_is_chosen(self):
        let_go = self.hold_ring()
        QTest.qWait(600)
        n = len(self.sent)
        self.assertGreaterEqual(n, 2)
        self.st.device = B
        self.st.atv.host = B["ip"]
        QTest.qWait(400)
        let_go()
        self.assertEqual([x for x in self.sent if x[0] == B["ip"]], [])
        self.hold_ring()()                              # a new press is the new TV's
        self.assertEqual(self.sent[-1], (B["ip"], 19))

    def test_an_arrow_held_while_the_link_is_down(self):
        self.st.atv.connected = False                   # the first press starts the connect; twenty more
        let_go = self.hold_ring()                       # would all land at once when it is up
        QTest.qWait(900)
        let_go()
        self.assertEqual(self.sent, [(A["ip"], 19)])
        self.hold_ring()()                              # but each press of its own goes
        self.assertEqual(len(self.sent), 2)

    def test_channels(self):
        self.panel.modes.set_mode("num")
        up = next(b for b in self.panel.modes.pages["num"].findChildren(F.KeyButton) if b.toolTip() == F.tr("Канал +"))
        QTest.mousePress(up, LEFT)
        QTest.qWait(600)
        self.assertGreaterEqual(len(self.sent), 2)
        self.st.device = B
        n = len(self.sent)
        QTest.qWait(400)
        QTest.mouseRelease(up, LEFT)
        self.assertEqual(len(self.sent), n)

    def test_the_keyboards_repeat(self):
        self.key(Qt.Key.Key_Down)
        self.key(Qt.Key.Key_Down, repeat=True)
        self.assertEqual(self.sent, [(A["ip"], 20)] * 2)
        self.st.device = B
        for _ in range(3):
            self.key(Qt.Key.Key_Down, repeat=True)
        self.assertEqual(len(self.sent), 2)
        self.key(Qt.Key.Key_Down)
        self.assertEqual(self.sent[-1], (B["ip"], 20))
        self.st.atv.connected = False
        self.key(Qt.Key.Key_Down, repeat=True)
        self.assertEqual(len(self.sent), 3)

    def test_only_what_may_repeat(self):
        for k in (Qt.Key.Key_Return, Qt.Key.Key_Backspace, Qt.Key.Key_H, Qt.Key.Key_M, Qt.Key.Key_PowerOff,
                  Qt.Key.Key_Space, Qt.Key.Key_P):
            self.key(k, repeat=True)
        self.assertEqual(self.sent, [])


class OneCommand(Bench):
    def test_shortcuts_do_not_repeat(self):
        for sc in self.panel.findChildren(QShortcut):
            self.assertFalse(sc.autoRepeat(), sc.key().toString())

    def test_a_held_arrow_seeks_once_without_a_remote(self):
        self.paired = False
        self.play()
        self.key(Qt.Key.Key_Right)
        for _ in range(4):
            self.key(Qt.Key.Key_Right, repeat=True)
        self.assertEqual(self.sent, [(A["ip"], "ffwd", str(F.SEEK))])

    def test_a_tile_double_clicked_opens_once(self):
        rx, went = F.R.controller(self.st), []
        app = {"name": "YouTube", "pkg": "com.google.android.youtube.tv", "link": "vnd.youtube.launch://"}
        self.st.conf["tv_prefs"] = {F.R.tv_id(self.st): {"apps": [app, {"name": "Plex", "link": "plex://"}]}}
        self.panel.sync()
        QTest.qWait(30)
        with mock.patch.object(F.ATV, "launch", lambda a, ip, link: went.append((ip, link))):
            one, two = self.panel.grid_box.chips[:2]
            one.click(); one.click()
            two.click()
            self.assertEqual(went, [(A["ip"], app["link"]), (A["ip"], "plex://")])
            rx.launch(app)                              # a scene or a script: as asked
            self.assertEqual(len(went), 3)

    def test_power_double_clicked(self):
        self.st.tv_on = True
        with mock.patch.object(F.ATV, "set_power", lambda a, ip, on: self.sent.append((ip, "on" if on else "off"))):
            self.panel.r_power.click(); self.panel.r_power.click()
        self.assertEqual(self.sent, [(A["ip"], "off")])

    def test_turn_on_isnt_offered_while_it_plays(self):
        """"Turn on" sends a page to a Chromecast and stops it: over a film it ended the film."""
        self.paired = False
        self.panel.sync()
        self.assertTrue(self.panel.r_setup_wake.isVisibleTo(self.panel))
        self.play()
        self.assertFalse(self.panel.r_setup_wake.isVisibleTo(self.panel))


class Near(Bench):
    """A small key takes the clicks beside it (fling_access.Reach)."""

    def click(self, w, dx, dy):
        body = self.panel.body
        at = w.mapTo(body, w.rect().center()) + QPoint(dx, dy)
        child = body.childAt(at)
        while child is not None and child is not body and not isinstance(child, F.QAbstractButton):
            child = child.parentWidget()
        self.assertIs(child, body, "the click was to fall beside every key")
        QTest.mouseClick(self.panel.windowHandle(), LEFT, pos=body.mapTo(self.panel, at))

    def test_the_mute_key(self):
        self.st.tv_volume = {"level": 20, "max": 100, "muted": False}
        self.panel.sync(); QTest.qWait(30)
        ic = self.panel.r_vol.ic
        self.click(ic, 0, -14)
        self.assertEqual(self.sent, [(A["ip"], 164)])
        self.click(ic, 0, -22)                               # too far: nobody's
        self.assertEqual(len(self.sent), 1)

    def test_between_two_keys_the_nearer_one(self):
        back, home = self.panel._dpad["back"], self.panel._dpad["home"]
        body = self.panel.body
        gap = home.mapTo(body, QPoint(0, 0)).x() - back.mapTo(body, QPoint(back.width(), 0)).x()
        self.assertGreater(gap, 0)
        for w in (back, home):
            z = F.ACCESS.zone(w, body)
            self.assertGreaterEqual(z.height(), F.ACCESS.TARGET)
        self.click(back, 0, 1 + back.height() // 2)
        self.assertEqual(self.sent, [(A["ip"], 4)])

    def test_let_go_elsewhere_is_nothing(self):
        back, body = self.panel._dpad["back"], self.panel.body
        win, at = self.panel.windowHandle(), body.mapTo(self.panel, back.mapTo(body, QPoint(40, back.height())))
        QTest.mousePress(win, LEFT, pos=at)
        self.assertTrue(back.isDown())
        QTest.mouseMove(win, at + QPoint(0, 120))
        QTest.mouseRelease(win, LEFT, pos=at + QPoint(0, 120))
        self.assertFalse(back.isDown())
        self.assertEqual(self.sent, [])


class OnlyWhatItHas(Bench):
    def test_a_box_has_no_input_and_no_channel_keys(self):
        p = self.panel
        p.modes.set_mode("num")
        words = lambda: {b.toolTip() for b in p.modes.pages["num"].findChildren(F.QAbstractButton) if b.isVisibleTo(p)}
        said = {"inputs": "yes", "channels": "unknown"}
        with mock.patch.object(F.R.CAPS, "state", lambda st, op, tv=None: said.get(op, "yes")):
            p.sync()
            for tip in ("Источник сигнала (HDMI, антенна…)", "Канал +", "Канал −"):
                self.assertIn(F.tr(tip), words())
            said.update(inputs="no", channels="no")
            p.sync()
            for tip in ("Источник сигнала (HDMI, антенна…)", "Канал +", "Канал −"):
                self.assertNotIn(F.tr(tip), words())
            self.assertIn(F.tr("Настройки ТВ"), words())


class NoBlindToggle(Bench):
    def test_sleep_over_adb_that_failed_is_not_followed_by_power(self):
        """SLEEP may have landed before the link fell: POWER after it would turn the TV on again."""
        ran = []

        def adb(ip, args, timeout=20):
            ran.append(args[-1])
            return type("R", (), dict(returncode=1, stdout="", stderr="error: closed"))()
        self.st.bg = lambda fn, done=None: done(fn(), None)
        with mock.patch.object(F, "adb_cmd", adb), mock.patch.object(F, "_adb_quick", lambda ip: True):
            self.st.adb_action("sleep")
        self.assertEqual(ran, ["KEYCODE_SLEEP"])


class AtHand(Bench):
    """Pause and the volume are one click away in the panel itself, whatever is in the second window."""

    def test_pause_stands_between_back_and_home(self):
        b = self.panel._dpad["play_pause"]
        x = lambda n: self.panel._dpad[n].mapTo(self.panel.body, QPoint(0, 0)).x()
        self.assertTrue(b.isVisible())
        self.assertLess(x("back"), x("play_pause"))
        self.assertLess(x("play_pause"), x("home"))
        b.click()
        self.assertEqual(self.sent, [(A["ip"], 85)])

    def test_space_is_ok_and_p_is_pause(self):
        self.key(Qt.Key.Key_Space, text=" ")
        self.key(Qt.Key.Key_P, text="p")
        self.key(Qt.Key.Key_MediaTogglePlayPause)
        self.assertEqual([c for _, c in self.sent], [23, 85, 85])
        self.assertEqual((self.panel._lit(Qt.Key.Key_Space), self.panel._lit(Qt.Key.Key_P)), ("ok", "play_pause"))

    def test_a_chromecast_with_apps_closed(self):
        self.paired = False
        self.st.device = dict(A, kind="chromecast")
        p = self.panel
        self.play()
        p.show_side(True)
        if p._side != "open":
            self.skipTest("no room for two windows")
        self.assertFalse(p.mini.isVisibleTo(p))
        self.assertFalse(p.b_vol.isVisibleTo(p))
        p.show_side(False)
        keys = p.mini.keys
        self.assertTrue(keys.play.isVisibleTo(p) and keys.stop.isVisibleTo(p) and p.r_vol.isVisibleTo(p))
        self.assertFalse(keys.power.isVisibleTo(p) or keys.back.isVisibleTo(p))
        keys.play.click()
        self.assertEqual(self.sent, [(A["ip"], "pause")])
        self.st.status = {}
        p.sync()
        self.assertFalse(p.mini.isVisibleTo(p))
        self.assertTrue(p.r_vol.isVisibleTo(p))

    def test_a_remote_keeps_its_place_when_something_plays(self):
        p = self.panel
        p.show_side(False)
        QTest.qWait(30)
        y = p.modes.mapTo(p.body, QPoint(0, 0)).y()
        self.play()
        QTest.qWait(30)
        self.assertEqual(p.modes.mapTo(p.body, QPoint(0, 0)).y(), y)


class WhatItCanDoNow(Bench):
    def test_a_tv_that_does_not_answer_looks_so(self):
        p, st = self.panel, self.panel.state
        faded = lambda: [w.graphicsEffect() is not None for w in (p.modes, p.grid_box, p.kb_btn)]
        st.online[st.ip] = True; p.sync()
        self.assertEqual(faded(), [False] * 3)
        st.online[st.ip] = False; p.sync()
        self.assertEqual(faded(), [True] * 3)
        self.assertIsNone(p.r_power.graphicsEffect())           # it can wake the TV
        self.assertTrue(p._dpad["ok"].isEnabled())              # a press still tries
        st.online[st.ip] = True; p.sync()
        self.assertEqual(faded(), [False] * 3)

    def test_a_file_can_be_sent_while_something_plays(self):
        p = self.panel
        self.play()
        p.sync()
        self.assertEqual([p.c_open.isVisible(), p.browse.open.isVisible()].count(True), 1)          # one row for it, not two
        self.assertEqual([p.c_clip.isVisible(), p.browse.b_clip.isVisible()].count(True), 1)

    def test_a_low_screen_keeps_the_foot_and_gives_the_ring_back(self):
        p = self.panel
        with mock.patch.dict(os.environ, {"FLING_PANEL_CAP": "5000"}):
            p.place(); p.place()
            whole, big = p.body.height(), p._ring.height()
        for page in ("dpad", "num"):
            p.modes.set_mode(page)
            with mock.patch.dict(os.environ, {"FLING_PANEL_CAP": str(whole - 20)}):
                p.place(); p.place()
                self.assertLess(p._ring.height(), big)
                self.assertLessEqual(p.body.height(), p.scroll.height(), page)      # all of it, nothing to scroll
                self.assertGreaterEqual((p._ring.height() - 2 * p._ring._ok_r) / 2, 32)
            with mock.patch.dict(os.environ, {"FLING_PANEL_CAP": "5000"}):
                p.place(); p.place()
                self.assertEqual((p._ring.height(), p.body.height()), (big, whole), page)


class Named(Bench):
    def test_a_restart_is_asked_with_the_tvs_name(self):
        asked = []
        with mock.patch.object(F, "ask", lambda parent, text, *a, **k: asked.append(text)):
            F.adb_tool(self.st, "reboot", self.panel)
        self.assertIn(A["name"], asked[0])

    def test_the_tvs_settings_are_called_so(self):
        import re
        self.adb = True
        self.panel._adb_pad_toggle(True)
        words = [b.text() for b in self.panel.adb_pad.findChildren(F.QToolButton)]
        words += [b.text() for b in self.panel.modes.pages["num"].findChildren(F.KeyPill)]
        self.assertEqual([w for w in words if w == F.tr("Настройки")], [])
        self.assertEqual(len([w for w in words if w == F.tr("Настройки ТВ")]), 2, re.escape(str(words)))


if __name__ == "__main__":
    unittest.main()
