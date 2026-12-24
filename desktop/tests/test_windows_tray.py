# SPDX-License-Identifier: MIT
"""The icon by the clock: its pictures pixel by pixel, what the shell is given at each scale, the five
states and their tooltips, how often it is drawn, the panel's screen. Offscreen; the real taskbar is looked at with
tools/tray_check.py. Run: desktop/tests/run-windows.sh test_windows_tray"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

if __name__ == "__main__" or "FLING_CONFIG_HOME" not in os.environ:
    _home = tempfile.mkdtemp()
    for k in ("APPDATA", "LOCALAPPDATA"):
        os.environ[k] = _home
os.environ["QT_QPA_PLATFORM"] = "offscreen"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import test_first_use as FU  # noqa: E402   the panel on demo data
import fling_trayicon as TI  # noqa: E402
from PyQt6.QtCore import QPoint, QRect, QSize  # noqa: E402
from PyQt6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402
from PyQt6.QtWidgets import QSystemTrayIcon  # noqa: E402

F, P, APP = FU.F, FU.P, FU.APP
setUpModule = FU.setUpModule
SIZES = (16, 20, 24, 28, 32)
TV = {"name": "Громкость", "ip": "192.0.2.7", "kind": None}      # the name is a phrase of the app: it must stay


def grey(im: QImage, x, y) -> float:
    c = im.pixelColor(x, y)
    return 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()


def picture(n, what, wave=None, colors=TI.GREY) -> QImage:
    return TI.draw(n, what, wave, colors).toImage().convertToFormat(QImage.Format.Format_ARGB32)


class Pictures(unittest.TestCase):
    def test_exact_size_whole_and_centred(self):
        for n in SIZES + (40, 48, 64):
            for what in TI.LOOKS:
                with self.subTest(n=n, what=what):
                    im = picture(n, what)
                    self.assertEqual((im.width(), im.height(), im.devicePixelRatio()), (n, n, 1.0))
                    for x, y in ((n // 2, 0), (n // 2, n - 1), (0, n // 2), (n - 1, n // 2)):
                        self.assertEqual(im.pixelColor(x, y).alpha(), 255)           # up to the edge, not cut
                    self.assertEqual(im.pixelColor(0, 0).alpha() < 60, True)         # a rounded corner …
                    for y in range(n):                                               # … with no light halo on it
                        for x in range(n):
                            c = im.pixelColor(x, y)
                            if 16 < c.alpha() < 255:         # fainter: only rounding is left of its colour
                                self.assertLess(max(c.red(), c.green(), c.blue()), 200)

    def test_the_frame_stands_on_whole_pixels(self):
        """Along the middle a line of the frame goes from the body to full white and back with nothing between."""
        for n in SIZES:
            im = picture(n, "none")
            line = max(1, round(n / 14))
            for across in (lambda i: im.pixelColor(i, n // 2), lambda i: im.pixelColor(n // 2, i)):
                white = [i for i in range(n) if across(i).lightness() > 250]
                self.assertEqual(len(white), 2 * line, (n, white))
                self.assertEqual([n - 1 - i for i in reversed(white)], white)        # the same margins at both sides
                self.assertFalse([i for i in range(n) if 170 < across(i).lightness() <= 250], n)

    def test_the_states_differ_without_colour(self):
        """In shades of grey: at least a dozen pixels, and 2 % of all, are plainly another shade."""
        for n in SIZES:
            ims = {w: picture(n, w) for w in TI.LOOKS}
            for i, a in enumerate(TI.LOOKS):
                for b in TI.LOOKS[i + 1:]:
                    far = sum(abs(grey(ims[a], x, y) - grey(ims[b], x, y)) > 40 for x in range(n) for y in range(n))
                    self.assertGreaterEqual(far, max(12, 0.02 * n * n), (n, a, b))

    def test_every_icon_set_keeps_the_sign_readable(self):
        for key in F.fling_themes.ICON_SETS:
            colors = F.fling_themes.icon_colors(key, QColor("#3E8BFF"))
            for what in ("connecting", "connected", "casting"):
                im = picture(16, what, colors=colors)
                row = [grey(im, x, 8) for x in range(3, 13)]                         # inside the screen, through the sign
                self.assertGreater(max(row) - min(row), 60, (key, what))


class Handed(unittest.TestCase):
    def test_the_taskbar_s_pixels_at_every_scale(self):
        """Qt multiplied the size by its own scale: 25, 36, 49 and 64 px went to the shell for 20, 24, 28 and 32."""
        code = ("import sys; sys.path.insert(0, sys.argv[1])\nimport fling_trayicon as TI\n"
                "from PyQt6.QtCore import QSize\nfrom PyQt6.QtWidgets import QApplication, QSystemTrayIcon\n"
                "a = QApplication([]); n = int(sys.argv[2]); TI.small_icon_px = lambda: n\n"
                "t = QSystemTrayIcon(TI.Pictures().icon('connected')); i = t.icon()\n"
                "s = i.actualSize(QSize(n, n)); pm = i.pixmap(s)\nprint(a.devicePixelRatio(), pm.toImage().width(), pm.toImage() == TI.draw(n, 'connected').toImage() or "
                "pm.toImage().constBits().asstring(n*n*4) == TI.draw(n, 'connected').toImage().constBits().asstring(n*n*4))")
        for n, k in zip(SIZES, ("1", "1.25", "1.5", "1.75", "2")):
            r = subprocess.run([sys.executable, "-c", code, os.path.join(HERE, ".."), str(n)], capture_output=True, text=True,
                               timeout=60, env={**os.environ, "QT_SCALE_FACTOR": k})
            self.assertEqual(r.stdout.split(), [str(float(k)), str(n), "True"], r.stderr)

    def test_another_scale_is_drawn_without_a_new_icon(self):
        icon = TI.Pictures().icon("lost")
        for n in (16, 32, 20):
            with mock.patch.object(TI, "small_icon_px", lambda n=n: n):
                self.assertEqual(icon.actualSize(QSize(16, 16)), QSize(n, n))
                self.assertEqual(icon.pixmap(QSize(16, 16)).toImage().width(), n)

    def test_the_cache_is_bounded(self):
        pics = TI.Pictures()
        for n in range(16, 65):
            for what in TI.LOOKS:
                pics.get(n, what)
        self.assertEqual(len(pics), pics.MOST)
        with mock.patch.object(TI, "draw", side_effect=AssertionError("drawn again")):
            pics.get(64, "lost")

    def test_a_tray_that_picks_for_itself_gets_every_size(self):
        pics = TI.Pictures()
        seen = []
        for what in TI.LOOKS:
            ic = pics.icon(what, sizes=TI.SIZES)
            self.assertEqual(sorted(s.width() for s in ic.availableSizes()), list(TI.SIZES))
            self.assertIs(pics.icon(what, sizes=TI.SIZES), ic)                  # drawn once
            for n in TI.SIZES:
                img = ic.pixmap(n, n).toImage()
                self.assertEqual((img.width(), img), (n, TI.draw(n, what).toImage()))
                self.assertNotIn(img, seen)                                     # connected != casting, …
                seen.append(img)
        for k in range(30):
            pics.colors = lambda k=k: ("#%06x" % k, "#000000", "#FFFFFF")
            pics.icon("connecting", k % TI.DOTS, TI.SIZES)
        self.assertLessEqual(len(pics._icons), pics.MOST)

    @unittest.skipUnless(sys.platform == "win32", "the Windows taskbar")
    def test_the_size_is_a_sane_one(self):
        self.assertTrue(16 <= TI.small_icon_px() <= 128)


class States(FU.App):
    def setUp(self):
        super().setUp()
        import fling_update
        self.panel.hide()
        self.s.online, self.s._links, self.s.status = {}, {}, {}
        with mock.patch.object(fling_update, "Updater", mock.MagicMock()), mock.patch.object(P, "set_notifier", lambda f: None):
            self.t = F.Tray(self.s, self.panel)
        self.addCleanup(F.P.set_panel_notifier, None)
        self.addCleanup(lambda: (self.t.timer.stop(), self.t._wave_timer.stop(), self.t.icon.hide()))
        self.addCleanup(lambda: self.s.changed.disconnect(self.t.sync))
        self.t.timer.stop()
        for m in (mock.patch.object(F, "on_battery", lambda: False), mock.patch.object(F.MO, "on", lambda: self.moves)):
            m.start(); self.addCleanup(m.stop)
        self.moves = False

    def now(self, look, *words):
        self.t.sync()
        self.assertEqual(self.t._look, look)
        tip = self.t.icon.toolTip()
        self.assertEqual(tip, tip.strip())
        self.assertLess(len(tip), 128)
        for w in words:
            self.assertIn(w, tip)
        return tip

    def play(self, title):
        self.s.status = {"title": title, "state": "PLAYING", "elapsed": 1, "duration": 100}
        p = mock.patch.object(type(self.s), "panel", "casting")
        p.start(); self.addCleanup(p.stop)

    def test_five_states_and_the_tv_s_name(self):
        tips = [self.now("none")]
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        tips.append(self.now("connecting", TV["name"]))                   # nothing known of it yet
        self.s._links[TV["ip"]], self.s.online[TV["ip"]] = (None, 1), None
        self.now("connecting", TV["name"])                                # the first miss isn't the end
        self.s.online[TV["ip"]] = True
        tips.append(self.now("connected", TV["name"]))
        self.s.online[TV["ip"]] = False
        tips.append(self.now("lost", TV["name"]))
        self.play("A film")
        self.s.online[TV["ip"]] = True
        tips.append(self.now("casting", TV["name"], "A film"))
        self.assertEqual(len(set(tips)), 5)

    def test_a_display_nobody_can_check_is_not_connecting_for_ever(self):
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        self.s._links[TV["ip"]], self.s.online[TV["ip"]] = (None, 0), None
        self.now("none", TV["name"])

    def test_long_words_fit_the_tooltip(self):
        self.s.devices, self.s.device = [dict(TV, name="Я" * 200)], dict(TV, name="Я" * 200)
        self.play("длинное\nназвание " * 30)
        self.now("casting")

    def test_drawn_only_when_something_changed(self):
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        self.s.online[TV["ip"]] = True
        with mock.patch.object(QSystemTrayIcon, "setIcon") as pic, mock.patch.object(QSystemTrayIcon, "setToolTip") as tip:
            for _ in range(50):
                self.t.sync(); self.t._show_icon()
            self.assertEqual((pic.call_count, tip.call_count), (1, 1))
            self.play("A film")
            for i in range(50):                                           # the clock runs on: not a new picture or word
                self.s.status["elapsed"] = i
                self.t.sync(); self.t._show_icon()
            self.assertEqual((pic.call_count, tip.call_count), (2, 2))
            with mock.patch.object(TI, "small_icon_px", lambda: 32):      # another scale of the taskbar
                self.t._show_icon(); self.t._show_icon()
            self.assertEqual(pic.call_count, 3)

    def run_wave(self) -> int:
        self.t._wave_timer.stop()                                         # its ticks are given here by hand
        n = 0
        while self.t._wave_wanted() and n < 100:
            self.t._wave_tick(); n += 1
        return n

    def test_the_signal_ends_by_itself(self):
        self.moves = True
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        self.now("connecting")
        self.assertEqual(self.run_wave(), 2 * TI.DOTS + 1)
        self.assertIsNone(self.t._wave)                                   # the still picture is what stays
        self.assertFalse(self.t._wave_timer.isActive())
        self.play("A film")
        self.now("casting")
        self.assertFalse(self.t._wave_timer.isActive())                   # it ran for as long as a film did

    def test_no_motion_no_timer(self):
        self.s.devices, self.s.device = [dict(TV)], dict(TV)
        self.now("connecting")
        self.assertFalse(self.t._wave_timer.isActive())
        self.assertIsNone(self.t._wave)

    def test_the_icon_goes_with_the_program(self):
        """hard_exit skips Qt's clean-up: a dead icon could stay beside the new one."""
        self.assertTrue(self.t.icon.isVisible())
        APP.aboutToQuit.emit()
        self.assertFalse(self.t.icon.isVisible())

    def test_a_click_opens_on_the_icon_s_screen_and_closes(self):
        asked = []
        with mock.patch.object(self.t.icon, "geometry", lambda: QRect(10, 10, 16, 16)), \
                mock.patch.object(self.panel, "toggle", lambda: asked.append(self.panel._asked_scr)):
            self.t.activated(QSystemTrayIcon.ActivationReason.Trigger)
        self.assertEqual(asked, [QGuiApplication.primaryScreen()])
        self.assertIsNone(self.panel._asked_scr)
        self.panel.hidden_at = time.monotonic() - 5
        self.t.activated(QSystemTrayIcon.ActivationReason.Trigger)
        self.assertTrue(self.panel.isVisible())
        av = QGuiApplication.primaryScreen().availableGeometry()
        self.assertTrue(av.contains(self.panel.geometry()), (av, self.panel.geometry()))
        self.t.activated(QSystemTrayIcon.ActivationReason.Trigger)
        self.assertFalse(self.panel.isVisible())


class Screens(unittest.TestCase):
    def test_the_open_panel_does_not_follow_the_mouse(self):
        class Scr:
            pass
        a, b = Scr(), Scr()
        shown = [False]
        p = mock.Mock(_scr=None, _asked_scr=None, isVisible=lambda: shown[0])
        with mock.patch.object(F, "QGuiApplication", mock.Mock(screens=lambda: [a, b], screenAt=lambda _p: under[0])), \
                mock.patch.object(F, "QCursor", mock.Mock(pos=QPoint)):
            under = [a]
            self.assertIs(F.Panel._where(p), a)
            shown[0], under[0] = True, b
            self.assertIs(F.Panel._where(p), a)
            shown[0] = False
            self.assertIs(F.Panel._where(p), b)
            p._asked_scr = a                                              # the clicked icon's
            self.assertIs(F.Panel._where(p), a)
            shown[0], p._scr, p._asked_scr = True, object(), None         # its monitor was unplugged
            self.assertIs(F.Panel._where(p), b)


class Words(unittest.TestCase):
    def test_the_tv_s_name_is_not_translated(self):
        s = mock.Mock(device=dict(TV), status={})
        with mock.patch.object(F, "LANG", "en"):
            tip = F.Tray._tip_now(mock.Mock(state=s), "lost")
            self.assertEqual(tip, "FlingPort — Громкость · Not responding")
            self.assertEqual(F.tr(tip), tip)                              # the setter hands it to tr() once more
            s.device = None
            self.assertEqual(F.Tray._tip_now(mock.Mock(state=s), "none"), "FlingPort — No TV selected")


if __name__ == "__main__":
    unittest.main()
