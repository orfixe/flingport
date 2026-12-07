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
from PyQt6.QtCore import QEvent, QObject  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
