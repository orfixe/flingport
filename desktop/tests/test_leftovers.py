# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Media keys and FlingPort's own queue, a TV that says "not yet", a TV whose answer never ends."""
import io
import types
import unittest
import urllib.error
from unittest import mock

import fling_cast_client as CC
import fling_remote as R
import fling_samsung as SV


class NextMovesTheQueue(unittest.TestCase):
    def remote(self, count=3, phase="playing", state="PLAYING", yt=False):
        self.calls = calls = []
        media = types.SimpleNamespace(count=count, phase=phase, next=lambda: calls.append("queue next"),
                                      prev=lambda: calls.append("queue prev"))
        s = types.SimpleNamespace(device={"ip": "192.0.2.7"}, media=media, status={"state": state}, yt_live=yt,
                                  panel="casting", remote_ready=True, tv_key=lambda k: calls.append(("key", k)),
                                  yt_next=lambda: calls.append("yt next"), yt_prev=lambda: calls.append("yt prev"))
        rx = R.Remote.__new__(R.Remote)
        rx.s = s
        return rx

    def test_own_queue(self):
        rx = self.remote()
        rx.hotkey("next"); rx.hotkey("prev")
        self.assertEqual(self.calls, ["queue next", "queue prev"])

    def test_no_queue_the_tv_gets_the_key(self):
        for kw in ({"count": 1}, {"phase": "idle"}, {"state": "UNKNOWN"}):
            with self.subTest(kw):
                self.remote(**kw).hotkey("next")
                self.assertEqual(self.calls, [("key", R.K["next"])])

    def test_youtubes_queue(self):
        self.remote(count=0, yt=True).hotkey("next")
        self.assertEqual(self.calls, ["yt next"])


def refusal(code):
    return urllib.error.HTTPError("http://192.0.2.7/", 500, "", {},
                                  io.BytesIO(f"<errorCode>{code}</errorCode>".encode()))


class NotYet(unittest.TestCase):
    def play(self, *plays):
        left, self.asked = list(plays), []

        def soap(_control, action, _args=""):
            self.asked.append(action)
            if action == "Play" and left:
                raise refusal(left.pop(0))
        clock = iter(range(0, 1000, 2))
        with mock.patch.object(SV, "soap", soap), mock.patch.object(SV.time, "sleep"), \
                mock.patch.object(SV.time, "monotonic", lambda: next(clock)):
            SV.play_url("http://192.0.2.7/avt", "http://192.0.2.2/a.mp4", "a", "video/mp4")

    def test_asked_again_on_701(self):
        self.play(701, 701)
        self.assertEqual(self.asked.count("Play"), 3)

    def test_other_errors_are_said_at_once(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.play(716)
        self.assertEqual(self.asked.count("Play"), 1)

    def test_not_for_ever(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.play(*[701] * 50)
        self.assertLess(self.asked.count("Play"), 8)


class EndlessAnswer(unittest.TestCase):
    def test_whole_answer(self):
        self.assertEqual(CC.whole(io.BytesIO(b'{"a":1}'), 4).read(), b'{"a":1}')

    def test_drip(self):
        clock = iter(range(1000))
        with mock.patch.object(CC.time, "monotonic", lambda: next(clock)), self.assertRaises(TimeoutError):
            CC.whole(types.SimpleNamespace(read1=lambda n: b" "), 4)

    def test_too_big(self):
        with self.assertRaises(TimeoutError):
            CC.whole(types.SimpleNamespace(read1=lambda n: b"x" * n), 60)


if __name__ == "__main__":
    unittest.main()
