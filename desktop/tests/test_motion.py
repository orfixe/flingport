# SPDX-License-Identifier: MIT
"""Settings → Appearance → Animations against the system's switch, and every animated widget's
final state with motion off. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import Qt  # noqa: E402
from PyQt6.QtGui import QPixmap  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget  # noqa: E402

import fling_app as F  # noqa: E402
import fling_devices as D  # noqa: E402
import fling_motion as MO  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_welcome as W  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Base(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {})
        D.F = S.F = W.F = F
        self.os = True
        env = dict(os.environ)
        env.pop("FLING_NO_MOTION", None)
        for p in (mock.patch.object(MO, "system", lambda: self.os), mock.patch.object(MO, "_mode", "system"),
                  mock.patch.dict(os.environ, env, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.ws = []
        self.addCleanup(lambda: [(w.hide(), w.deleteLater()) for w in self.ws])

    def show(self, w):
        self.ws.append(w)
        w.show()
        QTest.qWait(1)
        return w


class AnswerTest(Base):
    def test_modes_and_system(self):
        for m, sys_on, want in (("system", True, True), ("system", False, False), ("on", True, True),
                                ("on", False, True), ("off", True, False), ("off", False, False)):
            MO.set_mode(m)
            self.os = sys_on
            self.assertEqual(F.motion(), want, (m, sys_on))

    def test_environment_wins(self):
        MO.set_mode("on")
        with mock.patch.dict(os.environ, {"FLING_NO_MOTION": "1"}):
            self.assertFalse(F.motion())
        self.assertTrue(F.motion())

    def test_live_change(self):
        self.assertTrue(F.motion())
        self.os = False
        self.assertFalse(F.motion())
        self.os = True
        self.assertTrue(F.motion())

    def test_from_conf(self):
        for conf, want in (({}, "system"), ({"motion": "on"}, "on"), ({"motion": "off"}, "off"),
                           ({"motion": ["?"]}, "system")):
            with mock.patch.object(MO, "_mode", None), mock.patch.object(MO, "_load", lambda c=conf: c):
                self.assertEqual(MO.mode(), want)

    def test_qt_effects_follow(self):
        fade = Qt.UIEffect.UI_FadeMenu
        self.addCleanup(lambda: MO.set_mode("system"))
        MO.set_mode("off")
        self.assertFalse(QApplication.isEffectEnabled(fade))
        MO.set_mode("on")
        self.assertTrue(QApplication.isEffectEnabled(fade))
        MO.set_mode("system")
        self.os = False
        MO.sync_qt()
        self.assertFalse(QApplication.isEffectEnabled(fade))


class LinuxTest(unittest.TestCase):
    def test_kde(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"XDG_CURRENT_DESKTOP": "KDE", "XDG_CONFIG_HOME": d, "XDG_CONFIG_DIRS": os.path.join(d, "none")}
            f = os.path.join(d, "kdeglobals")
            self.assertTrue(MO.read_linux(env))
            for text, want in (("[KDE]\nAnimationDurationFactor=0\n", False),
                               ("[KDE]\nAnimationDurationFactor=0.5\n", True),
                               ("[KDE]\nAnimationDurationFactor[$i]=0\n", False),
                               ("[Other]\nAnimationDurationFactor=0\n", True), ("[KDE]\nAnimationDurationFactor=x\n", True)):
                with open(f, "w", encoding="utf-8") as h:
                    h.write(text)
                self.assertEqual(MO.read_linux(env), want, text)

    def test_gnome(self):
        env = {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}
        for out, want in (("false\n", False), ("true\n", True), ("", True)):
            self.assertEqual(MO.read_linux(env, lambda *a, **k: types.SimpleNamespace(stdout=out)), want)

        def missing(*a, **k):
            raise FileNotFoundError("gsettings")
        self.assertTrue(MO.read_linux(env, missing))

    def test_read_again_later(self):
        answers = [True, False]
        with mock.patch.object(MO, "_linux", [None, 0.0, False]), \
                mock.patch.object(MO, "read_linux", lambda: answers.pop(0)):
            self.assertTrue(MO._linux_kept())
            self.assertTrue(MO._linux_kept())                # kept: no second read yet
            MO._linux[1] -= MO.LINUX_AGE + 1
            MO._linux_kept()
            for _ in range(100):
                if not MO._linux[2]:
                    break
                QTest.qWait(10)
            self.assertFalse(MO._linux_kept())


class FinalStateTest(Base):
    def test_fade_in_leaves_nothing(self):
        for self.os in (True, False):
            w = self.show(QWidget())
            F.fade_in(w)
            self.assertEqual(w.graphicsEffect() is not None, self.os)
            QTest.qWait(F.ANIM_MS + 150)
            self.assertIsNone(w.graphicsEffect())

    def test_fade_in_switched_off_midway(self):
        w = self.show(QWidget())
        with mock.patch.object(F, "motion", mock.Mock(side_effect=[True, False])):
            F.fade_in(w)
        self.assertIsNone(w.graphicsEffect())

    def test_a_window_page_fades_in_and_leaves_nothing(self):
        """Settings, the guide and Tools turn their pages with turn_page: the new one fades in in
        place; with motion off, hidden, or to the same page nothing is put on it."""
        from PyQt6.QtWidgets import QStackedWidget
        for self.os in (True, False):
            stack = QStackedWidget()
            pages = [QLabel(str(i)) for i in range(3)]
            for pg in pages:
                stack.addWidget(pg)
            F.turn_page(stack, pages[1])                         # not shown yet: just there
            self.assertIs(stack.currentWidget(), pages[1])
            self.assertIsNone(pages[1].graphicsEffect())
            self.show(stack)
            F.turn_page(stack, pages[1])                         # the same page: nothing
            self.assertIsNone(pages[1].graphicsEffect())
            F.turn_page(stack, pages[2])
            self.assertIs(stack.currentWidget(), pages[2])       # there at once, whatever moves
            self.assertEqual(pages[2].graphicsEffect() is not None, self.os)
            F.turn_page(stack, pages[0])                         # away mid-fade: the page left is whole
            self.assertIsNone(pages[2].graphicsEffect())
            QTest.qWait(F.ANIM_MS + 150)
            self.assertTrue(all(pg.graphicsEffect() is None for pg in pages))

    def test_a_page_with_an_effect_inside_is_not_faded(self):
        from PyQt6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget
        stack, a, b = QStackedWidget(), QWidget(), QWidget()
        inner = QLabel("x", b)
        fx = QGraphicsOpacityEffect(inner)
        inner.setGraphicsEffect(fx)                              # effects do not nest in Qt
        stack.addWidget(a); stack.addWidget(b)
        self.show(stack)
        F.turn_page(stack, b)
        self.assertIsNone(b.graphicsEffect())
        self.assertIs(inner.graphicsEffect(), fx)

    def test_a_page_with_a_native_window_inside_is_not_faded(self):
        from PyQt6.QtWidgets import QStackedWidget
        stack, a, b = QStackedWidget(), QWidget(), QWidget()
        view = QWidget(b)                                        # as a web view is
        view.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        stack.addWidget(a); stack.addWidget(b)
        self.show(stack)
        F.turn_page(stack, b)
        self.assertIs(stack.currentWidget(), b)
        self.assertIsNone(b.graphicsEffect())

    def test_hover_and_press_paint_without_motion(self):
        """The same button made with motion on follows a later switch, and the other way round."""
        b = self.show(F.TonalButton(6))
        self.os = False
        b._tint._tweens()[0].to(1.0)
        self.assertEqual(b._tint.hov, 1.0)
        self.os = True
        b._tint._tweens()[0].to(0.0)
        self.assertGreater(b._tint.hov, 0.5)                 # on its way

    def test_toggle(self):
        self.os = False
        t = self.show(S.Toggle(False))
        t.setChecked(True)
        self.assertEqual(t._knob.v, 1.0)

    def test_pill_stands_under_its_button(self):
        self.os = False
        m = self.show(F.MiniSeg(["a", "bbbb", "c"], 0, lambda i: None))
        m._b[2].click()
        self.assertEqual(m._pill.geometry(), m._b[2].geometry())

    def test_cover_lets_the_old_one_go(self):
        self.os = False
        a = self.show(F.Artwork(90))
        a._old = QPixmap(4, 4)
        a._show(QPixmap(8, 8))
        self.assertIsNone(a._old)
        self.assertEqual(a._mix.v, 1.0)

    def test_connected_shows_and_goes(self):
        for self.os in (True, False):
            b = self.show(F.AdbBadge())
            b.set_state("ok")
            QTest.qWait(400)
            self.assertFalse(b.ok.isHidden())
            self.assertGreater(b._fx.opacity(), 0.95)
            b.set_state("ok")                                # again: its own full time
            QTest.qWait(1500)
            self.assertFalse(b.ok.isHidden())
            QTest.qWait(1200)
            self.assertTrue(b.ok.isHidden())

    def test_morph_calls_done(self):
        self.os = False
        done = []
        g = self.show(QWidget()).geometry()
        F.Morph(QPixmap(), QPixmap(), g, g, lambda: done.append(1)).start()
        self.assertEqual(done, [1])

    def test_welcome(self):
        self.os = False
        w = self.show(W.Welcome("en"))
        self.assertTrue(w.art.isVisible())
        w._pick_lang("ru")
        self.assertEqual(w.title.text(), W.UI["title"][0])
        self.assertIsNone(w.title.graphicsEffect())          # no fade left half-way
        self.assertEqual((w.art.enter, w.art.t), (1.0, W.Art.STILL))
        t = w.art.t
        QTest.qWait(300)
        self.assertEqual(w.art.t, t)                         # still
        self.os = True
        QTest.qWait(400)
        self.assertTrue(w.art._moved)                        # and moving again, on the same page


class WorkingMarkTest(Base):
    def _frames(self, w, ms, n):
        out = set()
        for _ in range(n):
            img = w.grab().toImage()    # kept alive: constBits() of a temporary is freed memory
            out.add(bytes(img.constBits().asarray(img.sizeInBytes())))
            QTest.qWait(ms)
        return len(out)

    def test_marks_say_that_work_goes_on(self):
        spin, step, art = D.Spinner(14), F.StepIcon("tv"), F.Artwork(90, on_refresh=lambda: None)
        for w in (spin, step, art):
            self.show(w)
        art.busy = lambda: True
        for self.os in (False, True):                        # the second round: switched while running
            spin.set_running(True); step.set_state("run"); art.start_spin()
            QTest.qWait(260)
            for w in (spin, step, art):
                self.assertGreaterEqual(self._frames(w, 250, 8), 3, (type(w).__name__, self.os))
            self.assertEqual(spin._timer.interval(), 16 if self.os else 200)
        self.os = False
        art.busy = lambda: False
        art.spin_until = 0
        QTest.qWait(500)
        self.assertFalse(art.spin.isActive())
        self.assertEqual(art.angle, 0)

    def test_the_tvs_menus_move_only_with_motion(self):
        for self.os in (False, True):
            w = D.Howto(270)
            self.show(w)
            self.assertIsNone(w.movie)                       # nothing read before it is asked for
            w.play()
            self.assertTrue(w.isVisible())
            self.assertEqual(self._frames(w, 300, 6) > 1, self.os)
            w.stop()
            self.assertIsNone(w.movie)
            self.assertFalse(w.isVisible())
        with mock.patch.object(D.Howto, "path", staticmethod(lambda: None)):
            w.play()                                         # no picture here: the steps alone
        self.assertFalse(w.isVisible())


class PanelTest(Base):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(P.RemoteKeyHook, "start", lambda self, *a, **k: None),
                  mock.patch.object(P.GlobalHotkey, "start", lambda self, *a, **k: None),
                  mock.patch.object(P, "foreground_foreign", lambda *a: False),
                  mock.patch.object(P, "outside_click", lambda: False),
                  mock.patch.object(F.State, "refresh", lambda self, *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.panel = F.Panel(F.State())
        self.ws.append(self.panel)

    def _open(self):
        p = self.panel
        p.show_panel()
        QTest.qWait(400)
        # by the fade's own end: on a busy machine 400 ms may pass before its last step
        until = time.monotonic() + 5
        while (p._unrevealed or p._fade.running()) and time.monotonic() < until:
            QTest.qWait(10)
        self.assertEqual(p._fade.ms, 120)
        self.assertEqual(p.windowOpacity(), 1.0)

    def test_views(self):
        p = self.panel
        for self.os in (True, False):
            self._open()
            a, b = QWidget(), QWidget()
            for w in (a, b):
                w.resize(420, 380)
                QVBoxLayout(w).addWidget(QLabel("x"))
            wait = 350 if self.os else 0
            p.open_view(a)
            QTest.qWait(wait)
            self.assertEqual((p._view_box.x(), p._view_box.width()), (1, p.width() - 2))
            p.close_view()
            p.open_view(b)                                   # while the first still slides out
            QTest.qWait(wait)
            self.assertTrue(p._view_box.isVisible() and b.isVisible())
            self.assertFalse(a.isVisible())
            p.close_view()
            QTest.qWait(wait)
            self.assertFalse(p._view_box.isVisible())
            for _ in range(20):                              # X11: the window manager's word on the size comes later
                if p.width() == p._fit(p.screen().availableGeometry()).width():
                    break
                QTest.qWait(50)
            self.assertEqual(p.width(), p._fit(p.screen().availableGeometry()).width())
            p.hide()

    def test_hidden_while_sliding_out(self):
        p = self.panel
        self._open()
        w = QWidget()
        p.open_view(w)
        p.close_view()
        p.hide()
        self.assertIsNone(p._view_closing)
        self.assertTrue(w.isWindow())

    def test_view_closes_without_a_jump(self):
        """Back from a window in the panel's place: the panel shrinks with the slide, from the
        window's size to its own, not to its own size first (and the window in it is not laid out
        again on every frame)."""
        p = self.panel
        self._open()
        w = QWidget()
        w.resize(460, 420)
        QVBoxLayout(w).addWidget(QLabel("x"))
        p.open_view(w)
        QTest.qWait(F.WINDOW_MS + 150)
        big, box = p.geometry(), p._view_box.size()
        self.assertGreater(big.width(), 400)
        p.close_view()
        self.assertEqual(p.geometry(), big)                  # nothing snapped yet
        QTest.qWait(F.WINDOW_MS // 2)
        mid = p.geometry()
        self.assertLess(mid.width(), big.width())            # on its way
        self.assertEqual(p._view_box.size(), box)
        QTest.qWait(F.WINDOW_MS + 150)
        self.assertIsNone(p._view_closing)
        self.assertFalse(p._view_box.isVisible())
        self.assertEqual(p.size(), p._fit(p.screen().availableGeometry()))
        self.assertEqual(p.geometry().bottomRight(), big.bottomRight())

    def test_view_slides_in_and_out_alike(self):
        p = self.panel
        self._open()
        w = QWidget()
        w.resize(420, 380)
        p.open_view(w)
        into = p._view_anim
        durations = {into.animationAt(i).duration() for i in range(into.animationCount())}
        curves = {into.animationAt(i).easingCurve().type() for i in range(into.animationCount())}
        QTest.qWait(F.WINDOW_MS + 100)
        p.close_view()
        out = p._view_anim
        durations |= {out.animationAt(i).duration() for i in range(out.animationCount())}
        curves |= {out.animationAt(i).easingCurve().type() for i in range(out.animationCount())}
        self.assertEqual((durations, curves), ({F.WINDOW_MS}, {F.EASE}))

    def test_view_without_motion_is_at_once(self):
        p = self.panel
        self._open()
        self.os = False
        w = QWidget()
        w.resize(420, 380)
        p.open_view(w)
        self.assertEqual(p._view_box.pos(), F.QPoint(1, 1))
        p.close_view()
        self.assertIsNone(p._view_closing)
        self.assertFalse(p._view_box.isVisible())

    def test_second_window_comes_in_with_the_panel(self):
        p = self.panel
        side = p.side
        p._unrevealed = True                                 # show_panel: before its reveal
        side.set_shown(True)
        self.ws.append(side)
        self.assertFalse(side._fade.running())
        self.assertLess(side.windowOpacity(), 0.01)
        side.reveal()
        self.assertTrue(side._fade.running())
        side.set_shown(False)
        p._unrevealed = False
        side.set_shown(True)                                 # shown later (back from a view): its own fade
        self.assertTrue(side._fade.running())

    def test_glide_never_leaves_the_panel_invisible(self):
        p = self.panel
        self._open()
        row = p.adb_pad_box
        with mock.patch.object(F.Tween, "running", lambda s: False):      # off between the decision and the start
            row.setVisible(row.isHidden())
            p.place()
        self.assertEqual(p.windowOpacity(), 1.0)
        for self.os in (False, True):
            row.setVisible(row.isHidden())
            p.place()
            QTest.qWait(500)
            self.assertEqual(p.windowOpacity(), 1.0)


class SteadyTest(Base):
    """A running animation goes on to its end when asked for the same end again (a repeated sync):
    a restart begins the ease-out again, and the motion stalls and lurches."""

    def test_tween_same_end_keeps_running(self):
        steps = []
        t = F.Tween(self.show(QWidget()), steps.append, 0.0, ms=300)
        t.to(1.0)
        QTest.qWait(120)
        self.assertTrue(t.running())
        at = t.currentTime()
        t.to(1.0)                                            # the same value again
        self.assertTrue(t.running())
        self.assertGreaterEqual(t.currentTime(), at)
        self.assertEqual(t.startValue(), 0.0)
        t.to(0.0)                                            # a new end: from where it is now
        self.assertGreater(float(t.startValue()), 0.0)
        t.to(1.0, now=True)
        self.assertEqual((t.running(), t.v), (False, 1.0))
        t.to(0.0)
        self.os = False                                      # switched off on the way: there at once
        t.to(0.0)
        self.assertEqual((t.running(), t.v), (False, 0.0))

    def test_tween_moved_by_hand_restarts(self):
        t = F.Tween(self.show(QWidget()), lambda v: None, 0.0, ms=300)
        t.to(1.0)
        QTest.qWait(60)
        t.v = 0.0                                            # SlidePill / the cover: from the start again
        t.to(1.0)
        self.assertEqual(float(t.startValue()), 0.0)
        self.assertLess(t.currentTime(), 60)

    def test_progress_bar_not_restarted_by_sync(self):
        bar = self.show(F.SlimProgress())
        bar.set_value(0.8)
        QTest.qWait(150)
        at = bar._tw.currentTime()
        bar.set_value(0.8)
        self.assertGreaterEqual(bar._tw.currentTime(), at)

    def test_pill_same_tab_keeps_sliding(self):
        m = self.show(F.MiniSeg(["a", "bbbb", "c"], 0, lambda i: None))
        m._b[2].click()
        QTest.qWait(60)
        tw = m._pill.tw
        self.assertTrue(tw.running())
        at = tw.currentTime()
        m._select(2)
        self.assertTrue(tw.running())
        self.assertGreaterEqual(tw.currentTime(), at)
        QTest.qWait(F.ANIM_MS + 100)
        self.assertEqual(m._pill.geometry(), m._b[2].geometry())

    def test_morph_takes_the_window_time(self):
        m = F.Morph(QPixmap(), QPixmap(), F.QRect(), F.QRect(), lambda: None)
        self.ws.append(m)
        self.assertEqual(m.anim.duration(), F.WINDOW_MS)


class SettingTest(Base):
    def test_row(self):
        saved = []
        host = types.SimpleNamespace(_save=lambda **k: saved.append(k))
        for n in ("_set_motion", "_motion_text"):
            setattr(host, n, types.MethodType(getattr(S.SettingsWindow, n), host))
        w = self.show(S.SettingsWindow._motion_row(host))
        self.assertTrue(w.isVisible())
        first = host.motion_note.text()
        self.os = False
        host._motion_text()
        self.assertNotEqual(host.motion_note.text(), first)
        for i, want in ((1, "on"), (2, "off"), (0, None)):
            host.motion_seg._b[i].click()
            self.assertEqual(saved[-1], {"motion": want})
            self.assertEqual(F.motion(), want == "on")


if __name__ == "__main__":
    unittest.main()
