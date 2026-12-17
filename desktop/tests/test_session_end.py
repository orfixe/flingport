# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Windows closing the session: no adb / catt is started then (a program started during a
shutdown fails with "Application Error 0xc0000142" over the shutdown screen)."""
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_platform as P


class SessionEnd(unittest.TestCase):
    def setUp(self):
        self._at = P._ENDING_AT
        P._ENDING_AT = 0.0

    def tearDown(self):
        P._ENDING_AT = self._at

    def test_not_ending_by_default(self):
        self.assertFalse(P.session_ending())

    def test_run_starts_nothing_once_windows_asked(self):
        P.session_end_seen()
        self.assertTrue(P.session_ending())
        with mock.patch.object(subprocess, "run") as real:
            r = P.run(["adb", "devices"], capture_output=True, text=True)
        real.assert_not_called()
        self.assertEqual((r.returncode, r.stdout, r.stderr), (1, "", ""))
        with mock.patch.object(subprocess, "run") as real:
            self.assertEqual(P.run(["adb", "devices"], capture_output=True).stdout, b"")
        real.assert_not_called()

    def test_popen_starts_nothing_once_windows_asked(self):
        P.session_end_seen()
        with mock.patch.object(subprocess, "Popen") as real:
            with self.assertRaises(OSError):
                P.popen(["adb", "kill-server"])
        real.assert_not_called()

    def test_a_shutdown_called_off_lets_programs_start_again(self):
        P._ENDING_AT = time.monotonic() - 61
        self.assertFalse(P.session_ending())
        with mock.patch.object(subprocess, "run", return_value="ran") as real:
            self.assertEqual(P.run(["adb", "devices"]), "ran")
        real.assert_called_once()

    @unittest.skipUnless(P.IS_WIN, "Windows only")
    def test_windows_own_flag_counts(self):
        import ctypes
        with mock.patch.object(ctypes.windll.user32, "GetSystemMetrics", return_value=1) as gm:
            self.assertTrue(P.session_ending())
        gm.assert_called_with(0x2000)

    @unittest.skipUnless(P.IS_WIN, "Windows only")
    def test_helpers_fail_without_a_system_window(self):
        import ctypes
        k = ctypes.windll.kernel32
        before = k.GetErrorMode()
        try:
            k.SetErrorMode(before & ~1)
            P.quiet_child_errors()
            self.assertTrue(k.GetErrorMode() & 1)
            self.assertEqual(k.GetErrorMode() & ~1, before & ~1)      # nothing else changed
        finally:
            k.SetErrorMode(before)

    def test_tv_agent_starts_no_adb(self):
        import fling_tvagent as A
        with open(A.__file__, encoding="utf-8") as f:
            src = f.read()
        # every direct subprocess.run there has the check before it
        self.assertEqual(src.count("subprocess.run("), src.count("P.session_ending()"))


if __name__ == "__main__":
    unittest.main()
