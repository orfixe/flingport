# SPDX-License-Identifier: MIT
"""What a deliberate breakage of fling_app.py / fling_remote.py showed no other test to notice: what
is left of the old TV after a switch or after "forget", the Cast commands themselves (seek, the tab's
position, the clipboard), the steps of a scene, a settings file that can't be written.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import TV_A, TV_B, Base, spin  # noqa: E402

import fling_app as A  # noqa: E402
import fling_remote as R  # noqa: E402

LEVEL = {"level": 5, "max": 50, "muted": False}


class LeftOfTheOldTv(Base):
    def busy(self):
        """A TV with a queue, a known level and a level chosen a moment ago, not sent yet."""
        s = self.state()
        self.stopped = []
        s.media.stop = lambda quiet=False: self.stopped.append(quiet)
        s.atv.set_volume = lambda ip, level: self.sent.append((ip, level))
        self.sent = []
        s.tv_volume = dict(LEVEL)
        s.set_tv_volume(30)
        self.assertTrue(s._tv_vol_timer.isActive())
        return s

    def nothing_left(self, s):
        self.assertEqual(self.stopped, [True])                # its queue and file server ended, without a word
        self.assertIsNone(s.tv_volume)                        # its level isn't shown as the new TV's
        self.assertFalse(s._tv_vol_timer.isActive())
        spin(lambda: False, 0.25)
        self.assertEqual(self.sent, [])                       # and the level chosen for it goes nowhere

    def test_another_tv(self):
        s = self.busy()
        s.select_device(dict(TV_B))
        self.nothing_left(s)

    def test_forgotten(self):
        s = self.busy()
        s.forget_device(dict(TV_A))
        self.nothing_left(s)
        self.assertIsNone(s.device)

    def test_a_forgotten_direct_tv_is_let_go(self):
        s = self.state()
        s.sv.select = mock.Mock()
        s.forget_device(dict(TV_A))
        s.sv.select.assert_called_once_with(None)


class CastCommands(Base):
    def said(self, n=1):
        self.assertTrue(spin(lambda: len(self.catt) >= n), self.catt)
        return self.catt[-1]

    def test_seek_goes_the_way_that_was_pressed(self):
        s = self.state()
        s.seek(30)
        self.assertEqual(self.said(1), ["-d", TV_A["ip"], "ffwd", "30"])
        s.seek(-10)
        self.assertEqual(self.said(2), ["-d", TV_A["ip"], "rewind", "10"])

    def tab(self, time_, duration):
        s = self.state()
        s.cast = mock.Mock()
        tab = {"url": "https://video.example/film", "title": "Film", "media": {"time": time_, "duration": duration}}
        with mock.patch.object(A, "current_tab", lambda *_: tab):
            s.cast_tab()
            self.assertTrue(spin(lambda: s.cast.called))
        return s.cast.call_args.kwargs["start"]

    def test_the_tab_goes_on_where_the_browser_was(self):
        self.assertEqual(self.tab(754.0, 3600.0), 754.0)
        self.assertIsNone(self.tab(3595.0, 3600.0))           # at its end: from the start

    def test_the_clipboard(self):
        s = self.state()
        s.cast = mock.Mock()
        clip = types.SimpleNamespace(text=lambda: self.text)
        with mock.patch.object(A.QApplication, "clipboard", lambda *_: clip):
            for self.text in ("", "  \n"):
                s.cast_clipboard()
                s.cast.assert_not_called()
                self.assertIn("буфере", s.last_error)
            self.text = " https://video.example/film \n"
            s.cast_clipboard()
        self.assertEqual(s.cast.call_args.args[0], "https://video.example/film")


class SceneSteps(Base):
    def test_a_key_is_pressed_as_often_as_asked(self):
        s = self.state()
        keys = []
        s.tv_key = keys.append
        R.controller(s).run_scene({"name": "Night", "steps": [{"do": "key", "key": "home", "n": 3}]})
        spin(lambda: len(keys) > 3, 1.6)
        self.assertEqual(keys, [R.K["home"]] * 3)

    def test_the_volume_is_a_share_of_the_tvs_own_scale(self):
        s = self.state()
        s.atv.set_volume = mock.Mock()
        with mock.patch.object(A, "tv_volume_known", lambda _s: dict(LEVEL)):
            R.controller(s).run_scene({"name": "Night", "steps": [{"do": "volume", "pct": 20}]})
            self.assertTrue(spin(lambda: s.atv.set_volume.called))
        s.atv.set_volume.assert_called_once_with(TV_A["ip"], 10)       # 20 % of 50


class Settings(Base):
    def on_disk(self):
        with open(A.CONF, encoding="utf-8") as f:
            return json.load(f)

    def test_a_file_locked_for_a_moment_is_written_all_the_same(self):
        A.save_conf({"a": 1})
        real, tries = os.replace, []

        def replace(a, b):
            tries.append(b)
            if len(tries) < 3:
                raise PermissionError("OneDrive has it")
            real(a, b)
        with mock.patch.object(A.os, "replace", replace), mock.patch.object(A.time, "sleep"):
            A.save_conf({"a": 2})
        self.assertEqual(self.on_disk(), {"a": 2})

    def test_a_failed_save_keeps_the_old_file_and_the_app(self):
        A.save_conf({"a": 1})
        with mock.patch.object(A.os, "replace", side_effect=PermissionError("locked")), \
                mock.patch.object(A.time, "sleep"), mock.patch.object(A.sys, "stderr"):
            A.save_conf({"a": 2})                             # says so on stderr, raises nothing
        self.assertEqual(self.on_disk(), {"a": 1})
        self.assertEqual([n for n in os.listdir(self.data) if n.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main()
