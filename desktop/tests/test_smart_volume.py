"""One volume slider: gentle clicks, louder only in steps, the box's note and "Even out"."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)
import fling_app as A

A.T = A.T or A.Theme(app, {"theme": "dark"})


def press(slider, x):
    e = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(x, 6), QPointF(x, 6),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    slider.mousePressEvent(e)
    r = QMouseEvent(QMouseEvent.Type.MouseButtonRelease, QPointF(x, 6), QPointF(x, 6),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    slider.mouseReleaseEvent(r)


class Gentle(unittest.TestCase):
    def setUp(self):
        self.s = A.SlimSlider(); self.s.gentle = True
        self.s.resize(200, 13); self.s.setRange(0, 100); self.s.setValue(20)

    def test_a_click_at_the_far_end_is_one_step_not_full(self):
        press(self.s, 199)
        self.assertEqual(self.s.value(), 25)

    def test_a_click_below_the_knob_is_one_step_down(self):
        press(self.s, 2)
        self.assertEqual(self.s.value(), 15)

    def test_the_knob_itself_still_drags(self):
        press(self.s, 40)                        # on the knob (20 % of 200 px)
        self.assertEqual(self.s.value(), 20)


class Ramp(unittest.TestCase):
    def row(self):
        st = mock.MagicMock()
        st.tva.active.return_value = True
        r = A.VolumeRow(st)
        r.slider.setRange(0, 100)
        r._sent = 20
        return r, st

    def test_louder_goes_out_in_steps(self):
        r, st = self.row()
        r._moved(80)
        sent = [c.args[0] for c in st.tva.set_level.call_args_list]
        self.assertEqual(sent, [24])             # the first step only, the rest on the timer
        for _ in range(30):
            r._ramp_step()
        sent = [c.args[0] for c in st.tva.set_level.call_args_list]
        self.assertEqual(sent[-1], 80)
        self.assertTrue(all(b - a <= 4 for a, b in zip([20] + sent, sent)))

    def test_quieter_goes_at_once(self):
        r, st = self.row()
        r._moved(5)
        self.assertEqual([c.args[0] for c in st.tva.set_level.call_args_list], [5])

    def test_never_above_the_scale(self):
        r, st = self.row()
        r._target = 500
        for _ in range(60):
            r._ramp_step()
        self.assertLessEqual(max(c.args[0] for c in st.tva.set_level.call_args_list), 100)


class EvenOut(unittest.TestCase):
    def test_a_second_press_does_not_lower_the_tv_again(self):
        st = mock.MagicMock()
        st.tva.box_volume.return_value = {"level": 7, "max": 15}
        st.tva.active.return_value = True
        st.tva.want = None
        st.tva.box_want = None
        st.tva.volume.return_value = {"level": 30, "max": 100}
        me = mock.MagicMock(); me.state = st
        with mock.patch.object(A.QTimer, "singleShot"):
            A.Panel._even_volume(me)
            A.Panel._even_volume(me)
        self.assertEqual([c.args[0] for c in st.tva.set_level.call_args_list], [14])   # 30 * 7 / 15
        self.assertEqual(st.tva.box_want, 15)

    def test_the_box_goes_up_only_if_it_is_still_the_chosen_one(self):
        """The box is raised 1.5 s after the TV is lowered: another box chosen meanwhile is not
        set to its maximum."""
        for switched in (False, True):
            st = mock.MagicMock()
            st.tva.box_volume.return_value = {"level": 7, "max": 15}
            st.tva.active.return_value = True
            st.tva.want = None
            st.tva.box_want = None
            st.tva._gen = 3
            st.tva.volume.return_value = {"level": 30, "max": 100}
            me = mock.MagicMock(); me.state = st
            with mock.patch.object(A.QTimer, "singleShot") as later:
                A.Panel._even_volume(me)
            if switched:
                st.tva._gen = 4                      # TvAudio.switched(): another box
            later.call_args.args[1]()
            self.assertEqual(st.tva.set_box.called, not switched, switched)


if __name__ == "__main__":
    unittest.main()
