# SPDX-License-Identifier: MIT
"""The position of a video whose app dates its reports by a clock of its own. The numbers are those of a Google TV
box with YouTube (2026-12-08).  Run: python -m unittest discover -s desktop/tests"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as A  # noqa: E402

IP, YT, LONG = "192.0.2.10", "com.google.android.youtube.tv", 2079360


class Clocks(unittest.TestCase):
    def setUp(self):
        self.c = A.AppClocks()

    def at(self, pos, upd, now, seen, length=LONG, playing=True):
        return self.c.position(IP, YT, pos, upd, 1.0 if playing else 0.0, now, length, playing, seen)

    def test_the_tvs_own_clock(self):
        self.assertEqual(self.at(60000, 100000, 130000, 0), 90000)
        self.assertFalse(self.c.own(IP, YT))
        self.assertEqual(self.at(500000, 133000, 134000, 4000), 501000)             # moved
        self.assertEqual(self.at(700000, 1134000, 1234000, 1104000), 800000)        # after a long time without a look

    def test_youtubes_clock_is_learnt_from_a_new_report(self):
        self.assertIsNone(self.at(68882, 85818858, 246525190, 0))
        self.assertIsNone(self.at(68882, 85818858, 246526000, 800))
        self.assertTrue(self.c.own(IP, YT))
        self.assertEqual(self.at(1602425, 87352397, 246526510, 1300, playing=False), 1602425)
        self.assertAlmostEqual(self.at(1603224, 87355017, 246528790, 3600), 1603224, delta=1500)
        self.assertAlmostEqual(self.at(1603224, 87355017, 246544110, 18900), 1603224 + 15320, delta=1500)
        # a report that came while nobody looked: the clock is still as far behind
        self.assertAlmostEqual(self.at(100000, 87955017, 247138790, 613600), 110000, delta=1500)

    def test_the_box_slept_again(self):
        self.test_youtubes_clock_is_learnt_from_a_new_report()
        self.assertIsNone(self.at(100000, 87955017, 257138790, 10613600))
        self.assertIsNone(self.at(5000, 88000000, 258000000, 11500000))             # not seen when it came

    def test_without_the_length(self):
        self.assertIsNone(self.at(68882, 85818858, 246525190, 0, None))


class FromTheTv(unittest.TestCase):
    def test_the_agent_says_the_end_and_the_report_says_where(self):
        link = mock.Mock()
        link.has.return_value = True
        link.now.side_effect = lambda: {"uptime": 246528790, "sessions": [
            {"pkg": YT, "state": 3, "pos": LONG, "speed": 1, "upd": 246528786, "dur": LONG, "title": "Demo", "artist": "A"}]}
        rep = {"pos": 68882, "upd": 85818858, "up": 246525.19}

        def run(cmd, **kw):
            out = (f"package={YT}\n active=true\n state=PlaybackState {{state=PLAYING(3), position={rep['pos']}, buffered position=0, "
                   f"speed=1.0, updated={rep['upd']}, actions=382}}\n metadata: size=5, description=Demo, A, null\n__UP__\n{rep['up']} 1.0\n")
            return subprocess.CompletedProcess(cmd, 0, out, "")
        with mock.patch.object(A, "CLOCKS", A.AppClocks()), mock.patch.object(A.P, "adb_available", lambda: True), \
                mock.patch.object(A, "_adb_cached", lambda ip: "device"), mock.patch.object(A, "_adb_good"), \
                mock.patch.object(A.AG, "link_for", lambda *a: link), mock.patch.object(A.P, "run", run):
            d = A.adb_now_playing(IP)
            self.assertEqual((d["state"], d["elapsed"], d["duration"]), ("PLAYING", None, LONG / 1000))
            rep.update(pos=1603224, upd=87355017, up=246528.79)
            self.assertAlmostEqual(A.adb_now_playing(IP)["elapsed"], 1603.2, delta=0.1)
            rep.update(up=246538.79)
            self.assertAlmostEqual(A.adb_now_playing(IP)["elapsed"], 1613.2, delta=0.1)


if __name__ == "__main__":
    unittest.main()
