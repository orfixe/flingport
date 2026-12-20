# SPDX-License-Identifier: MIT
"""Connect TV: a step's change cross-fades, "done" writes its check in, and with motion off every
mark is in its final state at once. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QRectF  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_app as F  # noqa: E402
import fling_motion as MO  # noqa: E402

APP = QApplication.instance() or QApplication([])


class SetupMotionTest(unittest.TestCase):
    def setUp(self):
        F.T = F.Theme(APP, {"theme": "dark"})
        self.on = True
        env = dict(os.environ)
        env.pop("FLING_NO_MOTION", None)
        for p in (mock.patch.object(MO, "system", lambda: self.on), mock.patch.object(MO, "_mode", "system"),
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

    def test_icon_moves_to_its_new_state(self):
        i = self.show(F.StepIcon("tv"))
        i.set_state("run")
        i.set_state("ok")
        self.assertEqual((i._was, i.st), ("run", "ok"))
        self.assertLess(i._k.v, 1.0)                        # on its way
        self.assertFalse(i._spin.isActive())                 # the ring is gone with "run"
        QTest.qWait(F.StepIcon.CHANGE_MS + 200)
        self.assertEqual(i._k.v, 1.0)

    def test_motion_off_stands_still(self):
        self.on = False
        i, m, bar = self.show(F.StepIcon("tv")), self.show(F.DoneMark()), self.show(F.StepsBar())
        bar.set_states(["run", "need"])
        bar.set_states(["ok", "fail"])
        i.set_state("ok")
        m.set_done(True)
        self.assertEqual((i._k.v, m._k.v, bar._k.v), (1.0, 1.0, 1.0))
        card = self.show(F.StepCard("tv", "1"))
        card.show_view("run", "a")
        card.show_view("ok", "b")
        self.assertTrue(all(w.graphicsEffect() is None for w in (card.pill, card.info, card.help)))

    def test_card_words_fade_in_on_a_new_state_only(self):
        card = self.show(F.StepCard("tv", "1"))
        card.show_view("run", "a")                          # the first state: as it is
        self.assertEqual(card.icon._k.v, 1.0)
        self.assertIsNone(card.info.graphicsEffect())
        card.show_view("ok", "b")
        self.assertIsNotNone(card.info.graphicsEffect())
        QTest.qWait(F.StepCard.FADE_MS + 200)
        self.assertIsNone(card.info.graphicsEffect())

    def test_done_mark_appears_once(self):
        m = self.show(F.DoneMark())
        m.set_done(True, animate=False)
        self.assertTrue(m.isVisible())
        self.assertEqual(m._k.v, 1.0)
        m.set_done(False)
        self.assertFalse(m.isVisible())

    def test_check_draws_partly(self):
        def ink(k):
            img = QImage(40, 40, QImage.Format.Format_ARGB32)
            img.fill(0)
            p = QPainter(img)
            F.paint_check(p, QRectF(0, 0, 40, 40), QColor("white"), 3, k)
            p.end()
            return sum(img.pixelColor(x, y).alpha() > 0 for x in range(40) for y in range(40))
        self.assertEqual(ink(0), 0)
        self.assertLess(0, ink(0.3))
        self.assertLess(ink(0.3), ink(1.0))


if __name__ == "__main__":
    unittest.main()
