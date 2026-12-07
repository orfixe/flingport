# SPDX-License-Identifier: MIT
"""Settings → Appearance → Animations against the system's switch, and every animated widget's
final state with motion off. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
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
        w._pick_lang("en")
        self.assertTrue(w.art.isVisible())
        self.assertEqual(w.fx.opacity(), 1.0)
        for _ in range(len(W.PAGES) - 1):
            w._next()
            self.assertEqual(w.title.text(), w._s(W.PAGES[w.page][1]))
            self.assertEqual((w.art.enter, w.art.t), (1.0, W.Art.STILL[w.art.kind]))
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
            out.add(bytes(w.grab().toImage().constBits().asarray(w.grab().toImage().sizeInBytes())))
            QTest.qWait(ms)
        return len(out)

    def test_marks_say_that_work_goes_on(self):
        radar, spin, step, art = D.Radar(64), D.Spinner(14), F.StepIcon("tv"), F.Artwork(90, on_refresh=lambda: None)
        for w in (radar, spin, step, art):
            self.show(w)
        art.busy = lambda: True
        for self.os in (False, True):                        # the second round: switched while running
            radar.start(); spin.set_running(True); step.set_state("run"); art.start_spin()
            QTest.qWait(260)
            for w in (radar, spin, step, art):
                self.assertGreaterEqual(self._frames(w, 250, 8), 3, (type(w).__name__, self.os))
            self.assertEqual(spin._timer.interval(), 16 if self.os else 200)
        self.os = False
        art.busy = lambda: False
        art.spin_until = 0
        QTest.qWait(500)
        self.assertFalse(art.spin.isActive())
        self.assertEqual(art.angle, 0)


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
        self.panel.show_panel()
        QTest.qWait(400)
        self.assertEqual(self.panel.windowOpacity(), 1.0)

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
