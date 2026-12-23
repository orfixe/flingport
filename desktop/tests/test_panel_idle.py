# SPDX-License-Identifier: MIT
"""Initial command scheduling and background tray polling without a TV."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_app as A


class FirstCommand(unittest.TestCase):
    def delay(self, cmd, **changes):
        flags = dict(login=False, restarting=False, welcome=False, tour=False)
        return A.initial_command_delay(cmd, **{**flags, **changes})

    def test_show_queued_without_extra_wait(self):
        self.assertEqual(self.delay("show"), 0)

    def test_special_starts_keep_their_delay(self):
        for flag in ("login", "restarting", "welcome", "tour"):
            with self.subTest(flag=flag):
                self.assertEqual(self.delay("show", **{flag: True}), 300)
        self.assertEqual(self.delay("install-apk\tfile.apk"), 300)
        self.assertEqual(self.delay("settings"), 300)

    def test_background_stays_hidden(self):
        for cmd in ("tray", "background"):
            self.assertIsNone(self.delay(cmd, login=True))


@unittest.skipUnless(sys.platform == "win32", "Windows power API")
class PowerStatus(unittest.TestCase):
    def test_reads_fresh_status_without_rebuilding_layout(self):
        import ctypes
        self.assertEqual(ctypes.sizeof(A.P._SystemPowerStatus), 12)
        readings = iter([0, 1, 255])
        seen = []

        def read(pointer):
            seen.append(pointer._obj)
            pointer._obj.ACLineStatus = next(readings)
            return 1

        with patch.object(ctypes.windll.kernel32, "GetSystemPowerStatus", side_effect=read):
            self.assertEqual([A.P.on_battery() for _ in range(3)], [True, False, False])
        self.assertIsNot(seen[0], seen[1])
        self.assertIs(type(seen[0]), type(seen[1]))

    def test_failed_query(self):
        import ctypes
        with patch.object(ctypes.windll.kernel32, "GetSystemPowerStatus", return_value=0):
            self.assertFalse(A.P.on_battery())


class Polling(unittest.TestCase):
    def setUp(self):
        self.state = Mock(_pinned=None, tvm_live=False, has_media=True, panel="casting",
                          yt_live=False, agent_push=False, tv_on=True, cast_stuck=False)
        self.timer = Mock()
        self.timer.isActive.return_value = True
        self.timer.interval.return_value = 2000
        self.tray = SimpleNamespace(state=self.state, panel=Mock(), timer=self.timer, _bg_at=-100)
        self.tray.panel.on_screen.return_value = False

    def test_battery_still_checks_link(self):
        with patch.object(A, "on_battery", return_value=True) as battery:
            A.Tray.poll(self.tray)
            battery.assert_called_once()
        self.timer.setInterval.assert_called_once_with(10000)
        self.state.check_online.assert_called_once()
        self.state.refresh.assert_not_called()
        self.state.poll_tvm.assert_not_called()
        self.state.poll_bt.assert_not_called()

    def test_hidden_youtube_on_battery(self):
        self.state.yt_live = True
        with patch.object(A, "on_battery", return_value=True):
            A.Tray.poll(self.tray)
        self.timer.setInterval.assert_called_once_with(10000)
        self.state.changed.emit.assert_not_called()

    def test_visible_panel_stays_responsive(self):
        self.timer.interval.return_value = 10000
        self.tray.panel.on_screen.return_value = True
        with patch.object(A, "on_battery") as battery:
            A.Tray.poll(self.tray)
            battery.assert_not_called()
        self.timer.setInterval.assert_called_once_with(2000)
        self.state.refresh.assert_called_once_with()

    def test_pinned_remote_is_visible(self):
        self.state._pinned = Mock()
        self.state._pinned.isVisible.return_value = True
        with patch.object(A, "on_battery", return_value=True):
            A.Tray.poll(self.tray)
        self.timer.setInterval.assert_not_called()
        self.state.refresh.assert_called_once_with()

    def test_mains_restores_playback_poll(self):
        self.timer.interval.return_value = 10000
        with patch.object(A, "on_battery", return_value=False):
            A.Tray.poll(self.tray)
        self.timer.setInterval.assert_called_once_with(2000)
        self.state.refresh.assert_called_once_with(with_tab=False)

    def test_still_icon_skips_power_query(self):
        self.tray._casting = (False, True)
        self.tray._wave_left = 0
        with patch.object(A, "on_battery") as battery:
            self.assertFalse(A.Tray._wave_wanted(self.tray))
            battery.assert_not_called()
