# SPDX-License-Identifier: MIT
"""The panel's background refresh shows or hides each row once. A row shown and hidden again in the
same pass took its place for one frame: the open panel twitched every few seconds.
Run: python -m unittest discover -s desktop/tests"""
import itertools
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtCore import QEvent, QObject, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import fling_app as A  # noqa: E402

APP = QApplication.instance() or QApplication([])
GOOGLE = {"ip": "192.0.2.10", "name": "Living room", "model": "Demo A"}
SAMSUNG = {"ip": "192.0.2.20", "name": "Bedroom", "model": "Demo B", "kind": "samsung"}


class Seen(QObject):
    """What was shown and hidden, by widget."""
    def __init__(self):
        super().__init__()
        self.by = {}

    def eventFilter(self, o, e):
        if e.type() in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent) and isinstance(o, QWidget):
            self.by.setdefault(o, set()).add(e.type())
        return False


class Twitch(unittest.TestCase):
    def setUp(self):
        conf = os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "fling.json")
        for target, name, value in (
                (A, "CONF", conf),
                (A, "T", A.Theme(APP, {})),
                (A.State, "refresh", lambda s, *a, **k: None),
                (A.State, "check_online", lambda s, *a, **k: None),
                (A.P, "adb_available", lambda *a: False)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def twice(self, device, ready, **conf):
        """Names of the rows both shown and hidden in one refresh of a panel that has settled."""
        A.save_conf({"devices": [dict(device)], "device": dict(device), **conf})
        s = A.State()
        self.addCleanup(s.atv.close)
        self.addCleanup(s.tva._poll.stop)
        with mock.patch.object(A.State, "remote_ready", new_callable=mock.PropertyMock, return_value=ready):
            panel = A.Panel(s)
            self.addCleanup(panel.deleteLater)
            panel.sync()
            panel.sync()
            seen = Seen()
            APP.installEventFilter(seen)
            try:
                panel.sync()
            finally:
                APP.removeEventFilter(seen)
        names = {id(v): k for k, v in vars(panel).items() if isinstance(v, QWidget)}
        return sorted(names.get(id(w), type(w).__name__) for w, kinds in seen.by.items() if len(kinds) == 2)

    def test_each_row_once(self):
        for device, ready, tabs, compact in itertools.product((GOOGLE, SAMSUNG), (False, True), (False, True), (False, True)):
            with self.subTest(tv=device["name"], ready=ready, hide_tabs=tabs, compact=compact):
                self.assertEqual(self.twice(device, ready, hide_tabs=tabs, compact=compact), [])


    def test_a_click_on_the_time(self):
        A.save_conf({"devices": [dict(GOOGLE)], "device": dict(GOOGLE)})
        s = A.State()
        self.addCleanup(s.atv.close)
        self.addCleanup(s.tva._poll.stop)
        s.tvm = {"state": "PAUSED", "elapsed": 1731.0, "duration": 2079.0, "title": "Demo", "package": "com.google.android.youtube.tv", "at": 0}
        panel = A.Panel(s)
        self.addCleanup(panel.deleteLater)
        panel.sync()
        seen = [(panel.c_el.text(), panel.c_rem.text())]
        for x in (panel.c_rem, panel.c_el):
            x.resize(40, 14)
            QTest.mouseClick(x, Qt.MouseButton.LeftButton)
            seen.append((panel.c_el.text(), panel.c_rem.text()))
            self.assertEqual(A.load_conf().get("time_whole"), len(seen) == 2)
        self.assertEqual(seen, [("28:51", "−5:48"), ("28:51", "34:39"), ("28:51", "−5:48")])

    def test_a_panel_higher_than_the_screen_comes_to_rest(self):
        """The low cover was put back to the high one at every fit, which asked for the next fit: the panel changed
        its size 70 times a second for as long as something played."""
        A.save_conf({"devices": [dict(GOOGLE)], "device": dict(GOOGLE)})
        s = A.State()
        self.addCleanup(s.atv.close)
        self.addCleanup(s.tva._poll.stop)
        with mock.patch.object(A.State, "remote_ready", new_callable=mock.PropertyMock, return_value=True),                 mock.patch.object(A.Panel, "sync", lambda p, *a: None):
            panel = A.Panel(s)
            self.addCleanup(panel.deleteLater)
            panel.casting.show()
            with mock.patch.dict(os.environ, {"FLING_PANEL_CAP": "5000"}):
                panel.show()
                panel.place()
                QTest.qWait(300)
                whole = panel.body.height()
            self.assertEqual(panel.c_art.height(), panel.ART_H)
            saved = panel.ART_H - panel.ART_LOW
            # the low cover is enough; it isn't, and the panel scrolls; there is room again
            for cap, art, bar in ((whole - 20, panel.ART_LOW, 0), (whole - saved - 40, panel.ART_LOW, 1), (whole + 20, panel.ART_H, 0)):
                with self.subTest(cap=cap), mock.patch.dict(os.environ, {"FLING_PANEL_CAP": str(cap)}):
                    panel.place()
                    QTest.qWait(300)
                    sizes, place = set(), panel.place
                    with mock.patch.object(panel, "place", side_effect=lambda: (place(), sizes.add((panel.width(), panel.height())))) as again:
                        QTest.qWait(500)
                    self.assertEqual((again.call_count, sizes), (0, set()))
                    self.assertEqual((panel.c_art.height(), panel.scroll.width() > 340), (art, bool(bar)))
            panel.hide()


if __name__ == "__main__":
    unittest.main()
