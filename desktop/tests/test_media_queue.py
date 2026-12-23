# SPDX-License-Identifier: MIT
"""The queue of files FlingPort plays on a Cast TV: what comes next, after the end, after a failure,
and where a film goes on from. Only the catt process is a stand-in (Media._run).
Run: python -m unittest discover -s desktop/tests"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_tv_switch import Base, spin  # noqa: E402

import fling_media as M  # noqa: E402


class Queue(Base):
    def setUp(self):
        super().setUp()
        self.sent = []

        def run(media, gen, it, kind, ip, start_at):
            self.sent.append((os.path.basename(it["src"]), start_at))
        for name, value in (("_run", run), ("_ensure_listener", lambda m, ip: False)):
            p = mock.patch.object(M.Media, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.s = self.state()
        self.s.adb_push = mock.Mock()
        self.m = self.s.media
        self.addCleanup(self.m._halt)

    def play(self, *names, **kw):
        paths = []
        for n in names:
            p = os.path.join(self.data, n)
            with open(p, "wb") as f:
                f.write(b"x")
            paths.append(p)
        self.sent.clear()
        self.m.play([{"src": p, "title": None} for p in paths], **kw)
        self.on(names[0])

    def on(self, name, start=None):
        """The film `name` was just handed to catt, from `start`."""
        self.assertTrue(spin(lambda: self.sent and self.sent[-1][0] == name), self.sent)
        self.assertEqual(self.sent[-1][1] or None, start)

    def loaded(self):
        self.m._loaded(self.m.gen, self.m.current)

    def ended(self, why="FINISHED"):
        self.m.last_idle = (why, self.m.item_started + 1)
        self.m._decide(self.m.gen)

    def failed(self, err="failed to load media"):
        self.m._failed(self.m.gen, self.m.current, err)

    def test_next_and_back(self):
        self.play("a.mp4", "b.mp4", "c.mp4")
        self.loaded()
        self.m.next(); self.on("b.mp4")
        self.m.next(); self.on("c.mp4")
        n = len(self.sent)
        self.m.next()                                         # the last one: said, nothing sent
        spin(lambda: False, 0.05)
        self.assertEqual(len(self.sent), n)
        self.assertIn("последний", self.told[-1])
        self.m.prev(); self.on("b.mp4")
        self.m.phase, self.s.status = "playing", {"elapsed": 50}
        self.m.prev(); self.on("b.mp4")                       # well into it: from its start
        self.assertEqual(self.m.pos, 1)

    def test_a_finished_film_leads_to_the_next_and_the_last_one_ends_it(self):
        self.play("a.mp4", "b.mp4")
        self.loaded()
        self.ended(); self.on("b.mp4")
        self.loaded()
        self.ended()
        self.assertEqual((self.m.phase, self.m.count), ("idle", 0))

    def test_stopped_on_the_tv_is_not_finished(self):
        self.play("a.mp4", "b.mp4")
        self.loaded()
        self.ended("CANCELLED")
        self.assertEqual((self.m.phase, self.m.count, len(self.sent)), ("stopped", 2, 1))
        self.m.resume_queue(); self.on("a.mp4")

    def test_repeat(self):
        self.play("a.mp4", "b.mp4")
        self.m.set_repeat("one"); self.loaded(); self.ended()
        self.assertTrue(spin(lambda: len(self.sent) == 2))
        self.on("a.mp4")
        self.m.set_repeat("all"); self.loaded(); self.ended(); self.on("b.mp4")
        self.loaded(); self.ended(); self.on("a.mp4")

    def test_a_film_the_tv_cant_play_is_skipped(self):
        self.play("a.mp4", "b.mp4", "c.mp4")
        self.loaded()
        self.failed(); self.on("b.mp4")
        self.assertTrue(any("Пропускаю a" in t for t in self.told), self.told)

    def test_nothing_plays_the_queue_stops_and_says_so(self):
        self.play("a.mp4", "b.mp4", "c.mp4", "d.mp4")
        self.failed(); self.on("b.mp4")
        self.failed()
        self.assertEqual((self.m.phase, self.m.count), ("stopped", 4))
        self.assertIn("не воспроизводит такой формат", self.s.last_error)

    def test_one_film_that_fails_goes_to_the_tvs_own_player(self):
        self.play("a.mp4")
        self.failed()
        self.assertEqual(self.m.count, 0)
        self.assertEqual(os.path.basename(self.s.adb_push.call_args.args[0]), "a.mp4")

    def test_an_old_films_end_does_not_touch_the_new_one(self):
        self.play("a.mp4", "b.mp4")
        old = self.m.gen
        self.m.next(); self.on("b.mp4")
        n = len(self.sent)
        self.m._decide(old); self.m._failed(old, self.m.current, "late")
        spin(lambda: False, 0.05)
        self.assertEqual((len(self.sent), self.m.pos, self.s.last_error), (n, 1, None))

    def test_shuffle_keeps_what_plays_and_every_film_once(self):
        names = [f"{c}.mp4" for c in "abcdefgh"]
        self.play(*names)
        self.m.next(); self.on("b.mp4")
        self.m.toggle_shuffle()
        self.assertEqual(os.path.basename(self.m.current["src"]), "b.mp4")
        self.assertEqual(sorted(self.m.order), list(range(8)))
        self.m.toggle_shuffle()
        self.assertEqual((self.m.order, self.m.pos), (list(range(8)), 1))

    def test_a_film_goes_on_where_it_was_left(self):
        self.play("a.mp4")
        self.loaded()
        self.m.last_pos = (1000.0, 5000.0)
        self.m.stop()
        self.play("b.mp4")
        self.m.stop()
        a = os.path.join(self.data, "a.mp4")
        self.m.play([{"src": a, "title": None}])
        self.on("a.mp4", 1000.0)
        self.m.last_pos = (4990.0, 5000.0)                    # watched: from the beginning next time
        self.ended()
        self.m.play([{"src": a, "title": None}])
        self.assertTrue(spin(lambda: len(self.sent) == 3), self.sent)
        self.on("a.mp4")

    def test_a_recent_file_that_is_gone(self):
        gone = os.path.join(self.data, "gone.mp4")
        self.s.conf["history"] = [{"src": gone, "title": "gone", "kind": "file"}]
        self.m.recast(self.s.conf["history"][0])
        spin(lambda: False, 0.05)
        self.assertEqual((self.sent, self.m.history()), ([], []))
        self.assertIn("не найден", self.s.last_error)

    def test_a_damaged_recent_line_is_passed_over(self):
        good = {"src": "https://example.org/a.mp4", "title": "a"}
        self.s.conf["history"] = [None, 5, {"src": 5}, {"title": "no address"}, good]
        self.assertEqual(self.m.history(), [good])               # Studio's "Recent" shows all of them

    def test_a_network_share_is_never_opened(self):
        """Windows would hand the other computer this user's login hash."""
        with mock.patch.object(M, "scan_folder") as look:
            self.m.start_slideshow("\\\\192.0.2.9\\photos")
            spin(lambda: False, 0.05)
        look.assert_not_called()
        self.assertEqual(self.s.last_error, M.UNC_ERROR)


if __name__ == "__main__":
    unittest.main()
