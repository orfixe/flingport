# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
""""Optimise TV" when the connection breaks in the middle: what the TV had before can always be put back.
The real window over a stand-in for the TV. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import types
import unittest
from unittest import mock

from PyQt6.QtWidgets import QToolButton

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import APP, TV_A, Base, spin  # noqa: E402

import fling_app as A  # noqa: E402

W = A.tvtweaks()
APPS = ["com.google.android.leanbacklauncher.recommendations", *(f"org.demo.app{i}" for i in range(12))]
AD = APPS[0]
SLOW = {"window_animation_scale": "1.0", "transition_animation_scale": "0.75", "animator_duration_scale": "null"}


class Tv:
    """`cut`: the connection is gone after this many changes, the last one made but not answered; `refuse`: says no."""
    def __init__(self):
        self.anim, self.off, self.up, self.cut, self.refuse, self.changes = dict(SLOW), set(), True, None, False, 0
        self.gone = False                                        # the link breaks at the question before the first change
        self.forgets, self.dump, self.opens = False, "", ""      # turns apps straight back on; `dumpsys package`; who opens the inputs

    def ready(self, ip):
        return None if self.up else "ADB: offline"

    def adb(self, ip, args, timeout=20):
        def said(out="", code=0):
            return types.SimpleNamespace(returncode=code, stdout=out, stderr="")
        a = list(args[1:])
        if not self.up:
            return said("error: device offline", 1)
        if a[:1] == ["settings"] or a[:2] in (["pm", "disable-user"], ["pm", "enable"]):
            if self.refuse:
                return said("java.lang.SecurityException: no", 255)
            out = ""
            if a[1] == "put":
                self.anim[a[3]] = a[4]
            elif a[1] == "delete":
                self.anim[a[3]] = "null"
            else:
                (self.off.add if a[1] == "disable-user" and not self.forgets else self.off.discard)(a[-1])
                out = "new state: " + ("disabled-user" if a[1] == "disable-user" else "enabled")
            self.changes += 1
            if self.changes == self.cut:
                self.up = False
                return said("", 1)
            return said(out)
        if a[:3] == ["pm", "list", "packages"]:
            return said("".join(f"package:{p}\n" for p in (sorted(self.off) if "-d" in a else APPS)))
        if a[:2] == ["dumpsys", "package"] and self.gone:
            self.up = False
            return said("error: device offline", 1)
        if a[:2] == ["dumpsys", "package"]:
            return said(f"Packages:\n  Package [{a[2]}] (1a2b):\n" + self.dump if self.dump is not None else "")
        if a == [W._OPENS]:
            return said(self.opens)
        if a == [W._PROBE]:
            return said("maker=Demo\nmodel=Box\nserial=ABC123\n" + "".join(f"{k}={v}\n" for k, v in self.anim.items()))
        return said()


class LinkLost(Base):
    def setUp(self):
        super().setUp()
        if A.T is None:
            A.T = A.Theme(APP, {})
        self.tv = Tv()
        yes = types.SimpleNamespace(exec=lambda box: box.setProperty("asked", True))
        from PyQt6.QtWidgets import QMessageBox
        for p in (mock.patch.object(W, "ADB", self.tv.adb), mock.patch.object(W, "ADB_READY", self.tv.ready),
                  mock.patch.object(QMessageBox, "exec", yes.exec), mock.patch.object(A, "ask", lambda *a, **k: True),
                  mock.patch.object(QMessageBox, "clickedButton", lambda box: next(
                      b for b in box.buttons() if box.buttonRole(b) == QMessageBox.ButtonRole.DestructiveRole))):
            p.start()
            self.addCleanup(p.stop)
        self.s = self.state(TV_A)
        self.w = W.window_class()(self.s)
        self.addCleanup(self.w.deleteLater)
        self.look()
        self.key = self.w.det.key

    def wait(self):
        self.assertTrue(spin(lambda: not self.w.busy))

    def look(self):
        self.w.refresh()
        self.wait()

    def disable(self, app=False, anim=False):
        if app:
            self.w._rows[AD][0].setChecked(True)
        if anim:
            self.w.anim_box.setChecked(True)
        self.w.apply()
        self.wait()

    def saved(self):
        conf = A.load_conf()                                 # as after a restart
        return W.rec_pkgs(conf, self.key), W.rec_anim(conf, self.key)

    def back(self):
        """The TV is reachable again: "Check", "Restore all"."""
        self.tv.up, self.tv.cut = True, None
        self.look()
        self.w.restore_all()
        self.wait()
        self.assertEqual((self.tv.anim, self.tv.off, self.saved()), (SLOW, set(), ([], {})))

    def test_the_answer_about_the_speeds_is_lost(self):
        self.tv.cut = 1
        self.disable(anim=True)
        self.assertEqual(self.tv.anim["window_animation_scale"], "0.5")
        self.assertEqual(self.saved()[1], SLOW)
        self.back()

    def test_the_link_breaks_before_anything_is_sent(self):
        """Nothing was switched off, so later nothing "was turned back on by the TV"."""
        self.tv.gone = True
        self.disable(app=True)
        self.assertEqual((self.tv.off, self.saved()[0]), (set(), []))
        self.tv.up, self.tv.gone = True, False
        self.look()
        self.assertIsNone(self.w.again_btn)

    def test_the_second_try_finds_no_tv(self):
        self.tv.cut = 1
        self.disable(app=True)
        self.disable(app=True)                               # still ticked; the TV isn't there: nothing is sent
        self.assertEqual(self.saved()[0], [AD])
        self.back()

    def test_the_second_try_of_the_speeds_finds_no_tv(self):
        self.tv.cut = 2
        self.disable(anim=True)
        self.disable(anim=True)
        self.assertEqual(self.saved()[1], SLOW)
        self.back()

    def test_a_tv_that_refuses_leaves_nothing_to_restore(self):
        self.tv.refuse = True
        self.disable(app=True, anim=True)
        self.assertEqual(self.saved(), ([], {}))

    def test_a_tv_that_is_not_there_leaves_nothing_to_restore(self):
        self.tv.up = False
        self.disable(app=True, anim=True)
        self.assertEqual(self.saved(), ([], {}))

    def test_an_update_turned_it_back_on(self):
        """One button, one question, and it is off again: only that app, whatever else is ticked."""
        self.disable(app=True)
        self.assertIsNone(self.w.again_btn)
        self.tv.off.clear()                                  # the firmware update
        self.look()
        self.assertTrue(self.w.again_btn.isEnabled())
        self.w.anim_box.setChecked(True)
        self.w.again_btn.click()
        self.wait()
        self.assertEqual((self.tv.off, self.tv.anim, self.saved()), ({AD}, SLOW, ([AD], {})))
        self.assertIsNone(self.w.again_btn)
        self.back()

    def test_all_ticks_the_safe_group_only(self):
        """Ticks what is safe and still on, a second press unticks it; the TV hears nothing of it."""
        more = mock.patch.object(sys.modules[__name__], "APPS", [*APPS, "com.google.android.feedback"])
        more.start(); self.addCleanup(more.stop)
        self.look()
        every = next(b for b in self.w.findChildren(QToolButton) if b.text() == W._tr("Все"))
        boxes = {p: row[0] for p, row in self.w._rows.items()}
        safe = {o.pkg for o in self.w.det.offers if o.tweak.risk == W.SAFE}
        self.assertTrue(safe and safe < set(boxes), (safe, set(boxes)))
        every.click()
        self.assertEqual({p for p, b in boxes.items() if b.isChecked()}, safe)
        every.click()
        self.assertEqual({p for p, b in boxes.items() if b.isChecked()}, set())
        self.assertEqual(self.tv.changes, 0)

    def test_a_tv_that_turns_it_straight_back_on(self):
        self.tv.forgets = True
        self.disable(app=True)
        self.assertIn(AD, self.w.summary.text())             # said as a failure, not "disabled: 1 of 1"
        self.assertEqual(self.saved(), ([], {}))
        self.assertIsNone(self.w.again_btn)                  # and no nagging about it

    def test_an_app_the_hdmi_inputs_need(self):
        self.tv.dump = "    requested permissions:\n      android.permission.TV_INPUT_HARDWARE\n    install permissions:\n"
        self.disable(app=True)
        self.assertEqual((self.tv.off, self.tv.changes, self.saved()), (set(), 0, ([], {})))

    def test_no_word_on_what_the_app_is_needed_for(self):
        self.tv.dump = None
        self.disable(app=True)
        self.assertEqual((self.tv.off, self.tv.changes, self.saved()), (set(), 0, ([], {})))
        self.assertIn(W._tr("ТВ не ответил. Попробуйте ещё раз."), self.w._rows[AD][1].text() + self.w.summary.text())

    def test_who_opens_the_inputs_is_not_offered(self):
        self.tv.opens = f"  {AD}/.TvActivity\n"
        self.look()
        self.assertNotIn(AD, self.w._rows)

    def test_an_old_tv_that_refuses_to_restore(self):
        """Its adb gives no exit code: only the words tell."""
        self.assertFalse(W.anim_restore(lambda a, t: types.SimpleNamespace(
            returncode=0, stdout="java.lang.SecurityException: no", stderr=""), SLOW)[0].ok)


if __name__ == "__main__":
    unittest.main()
