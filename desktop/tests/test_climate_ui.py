# SPDX-License-Identifier: MIT
"""The Climate window (fling_climate_ui) against the fake Home Assistant, offscreen.
Run: python -m unittest discover -s desktop/tests"""
import os
import re
import sys
import time
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_app as F  # noqa: E402
import fling_climate as C  # noqa: E402
import fling_climate_ui as UI  # noqa: E402
from fake_ha import TOKEN, FakeHA, ecobee, sensor  # noqa: E402

APP = QApplication.instance() or QApplication([])
if getattr(F, "T", None) is None:
    F.T = F.Theme(APP, {})          # {}: not the settings of whoever runs the tests


class ClimateWindowTest(unittest.TestCase):
    def setUp(self):
        self.ha = FakeHA([ecobee(), ecobee("climate.demo_attic", "Attic & roof"),
                          sensor("sensor.demo_t", "temperature", "20", "°C")])
        self.addCleanup(self.ha.close)
        self.conf = {}
        self.hub = C.ClimateHub(C.ClimateSettings(self.conf, lambda c: None))
        self.holder = types.SimpleNamespace()
        self.win = UI.open_climate(F, self.holder, self.hub)
        self.addCleanup(self.win.close)

    def type(self, url=None, token=None):
        for field, text in ((self.win.url, url), (self.win.token, token)):
            if text is not None:
                field.setText(text)
                field.textEdited.emit(text)

    def test_and_wait(self):
        self.win.run_test()
        end = time.monotonic() + 8
        while not self.win.test.isEnabled() and time.monotonic() < end:
            APP.processEvents()
            time.sleep(0.01)
        APP.processEvents()

    def test_set_up_and_forget(self):
        self.assertFalse(self.win.save.isVisibleTo(self.win))
        self.type(self.ha.url, TOKEN)
        self.assertTrue(self.win.http.isVisibleTo(self.win))
        self.test_and_wait()
        self.assertEqual([t["name"] for _, t in self.win.boxes], ["Attic & roof", "Demo hallway"])
        self.win.run_save()                                 # nothing chosen yet
        self.assertEqual(self.conf, {})
        self.win.boxes[1][0].setChecked(True)
        self.win.temperature.setCurrentIndex(1)
        self.win.run_save()
        self.assertEqual(self.conf["climate"], {"thermostats": [{"entity": "climate.demo_hallway", "name": "Demo hallway"}],
                                                "temperature": "sensor.demo_t", "humidity": ""})
        self.assertEqual(self.win.token.text(), "")
        self.assertTrue(self.hub.snapshot()["configured"])
        self.win.run_forget()
        self.assertEqual(self.conf, {})
        self.assertFalse(self.hub.snapshot()["configured"])

    def test_wrong_token(self):
        self.type(self.ha.url, "another-token-1234")
        self.test_and_wait()
        self.assertEqual(self.win.status.text(), F.tr(UI.ERRORS["auth"]))
        self.assertFalse(self.win.save.isVisibleTo(self.win))

    def test_saved_token_stays_with_its_address(self):
        self.hub.settings.store(self.ha.url, TOKEN, [{"entity": "climate.demo_hallway", "name": "x"}])
        other = FakeHA([ecobee()])
        self.addCleanup(other.close)
        self.win.close()
        self.win = UI.open_climate(F, self.holder, self.hub)
        self.assertEqual(self.win.token.text(), "")         # never shown
        self.type(url=other.url)
        self.test_and_wait()
        self.assertEqual(self.win.status.text(), F.tr(UI.NEED_TOKEN))
        self.assertEqual(other.auth, [])

    def test_editing_after_a_test(self):
        self.type(self.ha.url, TOKEN)
        self.test_and_wait()
        self.assertTrue(self.win.save.isVisibleTo(self.win))
        self.type(url=self.ha.url + "1")
        self.assertFalse(self.win.save.isVisibleTo(self.win))
        self.win.run_save()
        self.assertEqual(self.conf, {})

    def test_every_text_has_english(self):
        with open(UI.__file__, encoding="utf-8") as f:
            src = f.read()
        ru = {r for r, _ in UI.EN}
        for text in UI.ERRORS.values():
            self.assertIn(text, ru)
        code = src.split("def bind", 1)[1]
        for text in re.findall(r'"([^"\n]*[а-яё][^"\n]*)"', code):
            self.assertIn(text, ru)
        for _, en in UI.EN:
            self.assertIsNone(re.search("[а-яё]", en, re.I))


if __name__ == "__main__":
    unittest.main()
