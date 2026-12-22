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


class RelativeVolumeTest(unittest.TestCase):
    def setUp(self):
        self.state = mock.Mock(device={"id": 1})
        self.slider = A.RelativeVolume(self.state)
        self.slider.resize(240, 26)
        self.addCleanup(self.slider.deleteLater)

    def test_one_step_and_return_to_centre(self):
        for x, name in ((239, "vol_up"), (1, "vol_down")):
            press(self.slider, x)
            self.state.tv_key.assert_called_once_with(A.KEY[name])
            self.state.tv_key.reset_mock()
            self.assertEqual(self.slider.value(), 0)
            self.assertFalse(self.slider._drag)

    def test_no_keys_after_a_device_change(self):
        self.slider._origin = self.state.device
        self.state.device = {"id": 2}
        self.slider._step_to(1)
        self.state.tv_key.assert_not_called()
        self.assertEqual(self.slider.value(), 0)

    def test_hiding_resets_the_slider_without_sending_a_key(self):
        self.slider.show()
        self.slider._drag = True
        self.slider.setValue(2)
        self.slider.hide()
        self.assertFalse(self.slider._drag)
        self.assertEqual(self.slider.value(), 0)
        self.state.tv_key.assert_not_called()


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


class Asking(unittest.TestCase):
    """The panel opens before the TV has answered: no "100 %" that isn't the TV's."""
    TV = {"ip": "192.0.2.20", "kind": "samsung", "name": "TV"}

    def tva(self, **kw):
        import time
        import fling_tvaudio as TA
        s = mock.MagicMock()
        s.device = {"ip": "192.0.2.10"}
        s.conf, s.tv_paired = {}, True
        s.tv_volume = {"level": 15, "max": 15, "muted": False}      # the box at its top
        a = TA.TvAudio(s)
        a._poll.stop()
        s.tva = a
        now = time.monotonic()
        a._pref = lambda: None
        a.tv = lambda: kw.get("tv")
        a._cec = dict(kw.get("cec", {}))
        a._ask_at = a._new_at = now - kw.get("since", 0)
        a._miss_at = now + kw["miss"] if "miss" in kw else 0.0
        if "level" in kw:
            a.level, a._tv, a._read_at = kw["level"], self.TV, now - kw.get("old", 0)
        return s, a

    def test_the_box_level_is_not_shown_while_the_tv_is_asked(self):
        s, a = self.tva(tv=self.TV, cec={"192.0.2.10": 240})
        self.assertIsNone(A.tv_volume_known(s))
        self.assertTrue(A.volume_asked(s))
        r = A.VolumeRow(s)
        r.sync()
        self.assertEqual(r.num.text(), "…")
        self.assertFalse(r.slider.isEnabled())

    def test_an_old_level_stays_until_the_tv_answers(self):
        s, a = self.tva(tv=self.TV, cec={"192.0.2.10": 240}, level=12, old=4000)
        self.assertEqual(A.tv_volume_known(s)["level"], 12)
        self.assertFalse(A.volume_asked(s))

    def test_a_tv_that_failed_to_answer_leaves_the_box(self):
        s, a = self.tva(tv=self.TV, cec={"192.0.2.10": 240}, since=1, miss=0)
        self.assertEqual(A.tv_volume_known(s)["level"], 15)

    def test_everything_sets_and_reads_the_tv_not_the_box(self):
        import fling_actions as ACT
        s, a = self.tva(tv=self.TV, cec={"192.0.2.10": 240}, level=36)
        s.remote_ready = True
        a.set_level = mock.MagicMock()
        A.set_loudness(s, 40)
        a.set_level.assert_called_once_with(40)
        s.set_tv_volume.assert_not_called()
        self.assertEqual(ACT.level(s), (36, False))
        a.level = None
        self.assertEqual(ACT.level(s), (None, None))               # asked: not the box's 100

    def test_the_wait_ends(self):
        s, a = self.tva(tv=self.TV, cec={"192.0.2.10": 240}, since=60)
        self.assertEqual(A.tv_volume_known(s)["level"], 15)

    def test_a_box_not_asked_yet(self):
        s, a = self.tva()
        self.assertTrue(A.volume_asked(s))
        s.tv_volume = {"level": 6, "max": 15, "muted": False}       # below its top: its own, real level
        self.assertFalse(A.volume_asked(s))

    def test_a_tv_driven_directly_shows_its_keys_at_once(self):
        s, a = self.tva()
        s.device, s.tv_paired, s.tv_volume, s.status = self.TV, False, None, {}
        self.assertFalse(A.volume_asked(s))

    def test_the_tv_itself_at_full_volume_is_shown_in_the_end(self):
        s, a = self.tva(cec={"192.0.2.10": None})
        self.assertEqual(A.tv_volume_known(s)["level"], 15)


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
            st.tva.volume.return_value = {"level": 14, "max": 100}     # the TV did go down
            later.call_args.args[1]()
            self.assertEqual(st.tva.set_box.called, not switched, switched)

    def test_a_tv_that_does_not_go_down_leaves_the_box_alone(self):
        st = mock.MagicMock()
        st.tva.box_volume.return_value = {"level": 7, "max": 15}
        st.tva.active.return_value = True
        st.tva.want = st.tva.box_want = None
        st.tva.volume.return_value = {"level": 30, "max": 100}
        me = mock.MagicMock(); me.state = st
        with mock.patch.object(A.QTimer, "singleShot") as later:
            A.Panel._even_volume(me)
        later.call_args.args[1]()
        st.tva.set_box.assert_not_called()
        self.assertIsNone(st.tva.box_want)


class AdbVolume(unittest.TestCase):
    def test_no_blind_second_burst(self):
        """The level can't be read after the keys went: they are not sent again."""
        sent = []
        with mock.patch.object(A.AG, "link_for", return_value=None), mock.patch.object(A.time, "sleep"), \
                mock.patch.object(A, "adb_cmd", side_effect=lambda ip, a, timeout=0: sent.append(a)), \
                mock.patch.object(A, "adb_volume", side_effect=[(5, 15), (5, 15), None, None, None]):
            with self.assertRaises(OSError):
                A.adb_set_volume("192.0.2.10", 67)
        self.assertEqual(len([a for a in sent if "keyevent" in a]), 1)


class Scale(unittest.TestCase):
    def test_a_number_is_not_sent_on_another_scale(self):
        r, st = Ramp().row()
        r._shown = r._scale()
        st.device = {"ip": "192.0.2.99"}                             # another TV under the hand
        st.tva.set_level.reset_mock()
        r._send(60)
        st.tva.set_level.assert_not_called()


if __name__ == "__main__":
    unittest.main()
