# SPDX-License-Identifier: MIT
"""Settings → Remote → "Управлять с клавиатуры" follows the panel's keyboard mode (conf "kb_mode"),
not the older "kb_capture" switch that choosing a mode removes. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class FakePanel:
    """What Settings uses of the panel: its mode and the way to set one."""
    def __init__(self, conf):
        self.conf, self.calls = conf, []

    def _kb_mode(self):
        m = self.conf.get("kb_mode")
        return m if m in ("all", "remote", "off") else ("all" if self.conf.get("kb_capture", True) else "off")

    def _kb_capture(self):
        return self._kb_mode() != "off"

    def _set_kb_mode(self, m):
        self.calls.append(m)
        self.conf["kb_mode"] = m
        self.conf.pop("kb_capture", None)

    def _switch_kb(self, on):
        self._set_kb_mode("all" if on else "off")

    def _toggle_kb_capture(self):                            # the strip's menu: never from Settings
        raise AssertionError("Settings opened the panel's menu")


class SettingsKeyboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        import fling_app  # noqa: F401  (binds fling_settings.F)
        import fling_settings as S
        cls.app = QApplication.instance() or QApplication([])
        cls.S = S

    def win(self, conf, panel=True):
        saved = {}

        def save(**kw):
            for k, v in kw.items():
                if v is None:
                    conf.pop(k, None)
                else:
                    conf[k] = v
            saved.update(kw)
        w = SimpleNamespace(state=SimpleNamespace(conf=conf), holder=FakePanel(conf) if panel else None,
                            _save=save)
        w._kb_on = lambda: self.S.SettingsWindow._kb_on(w)
        w._set_kb = lambda on: self.S.SettingsWindow._set_kb(w, on)
        return w, saved

    def test_shows_the_mode_not_the_removed_switch(self):
        for panel in (True, False):
            w, _ = self.win({"kb_mode": "off"}, panel)       # "kb_capture" is gone after a mode was chosen
            self.assertFalse(w._kb_on(), panel)
            w, _ = self.win({"kb_mode": "remote"}, panel)
            self.assertTrue(w._kb_on(), panel)
            w, _ = self.win({"kb_capture": False}, panel)    # a fling.json from before the modes
            self.assertFalse(w._kb_on(), panel)
            w, _ = self.win({}, panel)
            self.assertTrue(w._kb_on(), panel)

    def test_toggle_sets_the_mode_without_the_menu(self):
        conf = {"kb_mode": "all"}
        w, _ = self.win(conf)
        w._set_kb(False)
        self.assertEqual(conf.get("kb_mode"), "off")
        self.assertEqual(w.holder.calls, ["off"])
        w._set_kb(True)
        self.assertEqual(conf.get("kb_mode"), "all")
        w._set_kb(True)                                      # already on: nothing more
        self.assertEqual(w.holder.calls, ["off", "all"])

    def test_remote_only_stays_when_switched_on(self):
        conf = {"kb_mode": "remote"}
        w, _ = self.win(conf)
        w._set_kb(True)
        self.assertEqual(conf["kb_mode"], "remote")
        self.assertEqual(w.holder.calls, [])

    def test_off_and_on_again_keeps_remote_only(self):
        import fling_app as A
        conf = {"kb_mode": "remote"}
        w, _ = self.win(conf, panel=False)
        w._set_kb(False)
        w._set_kb(True)
        self.assertEqual(conf, {"kb_mode": "remote"})
        shown, small = [], []
        p = SimpleNamespace(state=SimpleNamespace(conf=conf), _grab_keys=lambda: None, _ungrab_keys=lambda: None,
                            _kb_help=lambda on: None, _update_keyhook=lambda: None,
                            kb_switch=SimpleNamespace(set_on=lambda on: shown.append(on)),
                            kb_mini=SimpleNamespace(set_on=lambda on: small.append(on)))
        p._kb_mode = lambda: A.Panel._kb_mode(p)
        p._set_kb_mode = lambda m: A.Panel._set_kb_mode(p, m)
        with mock.patch.object(A, "save_conf"):
            A.Panel._switch_kb(p, False)
            self.assertEqual(conf["kb_mode"], "off")
            A.Panel._switch_kb(p, True)
            self.assertEqual(conf["kb_mode"], "remote")
            A.Panel._set_kb_mode(p, "all")                   # chosen by name: that one from now on
            A.Panel._switch_kb(p, False)
            A.Panel._switch_kb(p, True)
            self.assertEqual(conf["kb_mode"], "all")
        self.assertEqual(shown, [False, True, True, False, True])     # the panel's own switch goes along
        self.assertEqual(small, shown)                                # and the compact view's

    def test_without_the_panel_saves_the_mode(self):
        conf = {"kb_capture": True}
        w, saved = self.win(conf, panel=False)
        w._set_kb(False)
        self.assertEqual(conf, {"kb_mode": "off"})
        self.assertFalse(w._kb_on())


if __name__ == "__main__":
    unittest.main()
