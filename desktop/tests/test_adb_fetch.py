# SPDX-License-Identifier: MIT
"""A FlingPort without adb gets it from Google the first time it is needed (fling_tools.need_adb).
No network: the install job is a stand-in. Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_adb_link import IP, WithAdb  # noqa: E402

import fling_app as A  # noqa: E402
import fling_tools as T  # noqa: E402


class NeedAdbTest(unittest.TestCase):
    def need(self, error=None):
        have, self.said, self.runs = [], [], 0

        def run_now(key, action="install"):
            self.runs += 1
            if error:
                raise T.ToolError(error)
            have.append(key)
        with mock.patch.object(T.P, "adb_available", lambda: bool(have)), mock.patch.object(T, "run_now", run_now):
            return T.need_adb(self.said.append), T.need_adb(self.said.append)

    def test_once(self):
        self.assertEqual(self.need(), (None, None))
        self.assertEqual((self.runs, self.said), (1, [T.ADB_FETCHING]))

    def test_offline_says_what_to_do(self):
        self.assertEqual(self.need(T.NO_NET)[0], T.ADB_OFFLINE)

    def test_other_reasons_are_kept(self):
        self.assertEqual(self.need("архив повреждён: контрольная сумма не сошлась")[0],
                         "архив повреждён: контрольная сумма не сошлась")

    def test_after_an_update(self):
        for used, have, frozen, runs in ((True, False, True, 1), (False, False, True, 0), (True, True, True, 0),
                                         (True, False, False, 0)):
            got = []
            with mock.patch.object(T.P, "adb_available", lambda: have), mock.patch.object(T.P, "FROZEN", frozen), \
                    mock.patch.object(T.P, "IS_WIN", True), mock.patch.object(T, "need_adb", lambda: got.append(1)):
                T.adb_after_update(used)
                for t in __import__("threading").enumerate():
                    if t.name == "toolkit-adb":
                        t.join(5)
            self.assertEqual(len(got), runs)


class FirstUseTest(WithAdb):
    """The thing asked for goes on by itself once adb is here."""
    def test_goes_on_after_the_download(self):
        self.adb.tv[f"{IP}:5555"] = "device"
        fetched = []
        with mock.patch.object(T, "need_adb", lambda said=None: fetched.append(1)):
            self.assertIsNone(A._adb_ready_error(IP, "Снимок экрана"))
        self.assertTrue(fetched)

    def test_offline(self):
        with mock.patch.object(T, "need_adb", lambda said=None: T.ADB_OFFLINE):
            self.assertEqual(A._adb_ready_error(IP, "Снимок экрана"), T.ADB_OFFLINE)


if __name__ == "__main__":
    unittest.main()
