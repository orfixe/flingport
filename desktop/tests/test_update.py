# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""After an update: was it installed, and what happens if it was not."""
import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_update as U  # noqa: E402


class LastInstall(unittest.TestCase):
    def make(self, version, **conf):
        self.said, self.saved, self.loads = [], [], []
        F = types.SimpleNamespace(VERSION=version, tr=lambda s: s, save_conf=lambda c: self.saved.append(dict(c)))
        u = U.Updater(F, types.SimpleNamespace(conf=conf), self.said.append, lambda: None)
        u.can_install = lambda: True
        u.download = lambda rel=None, now=False: self.loads.append(rel["version"])
        return u

    def test_installed(self):
        u = self.make("1.1.0", upd_installing="1.1.0", upd_failed="1.1.0")
        u._last_install()
        self.assertEqual((u.conf, self.said), ({}, []))
        self.assertEqual(self.saved, [{}])

    def test_not_installed_is_said_once_and_not_repeated_by_itself(self):
        u = self.make("1.0.0", upd_installing="1.1.0")
        u._last_install()
        u._last_install()
        self.assertEqual(len(self.said), 1)
        self.assertIn("1.1.0", self.said[0])
        u._checked({"version": "1.1.0"}, None, False)
        self.assertEqual((self.loads, len(self.said)), ([], 1))
        self.assertEqual(u.rel, {"version": "1.1.0"})          # Settings still offers it
        u._checked({"version": "1.2.0"}, None, False)           # the next version is tried again
        self.assertEqual(self.loads, ["1.2.0"])

    def test_no_update_before(self):
        u = self.make("1.0.0")
        u._last_install()
        self.assertEqual((self.said, self.saved), ([], []))


if __name__ == "__main__":
    unittest.main()
