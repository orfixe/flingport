# SPDX-License-Identifier: MIT
"""What the browser extension asks for (fling_browser): the queue is the panel's own, recent casts are
the PC's list, a private window leaves nothing behind, and nothing but a web address gets through."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_browser as BR  # noqa: E402

F, MD = M.F, M.F.M
TV = {"name": "Living room", "ip": "192.0.2.10"}
SAMSUNG = {"name": "Kitchen", "ip": "192.0.2.11", "kind": "samsung"}
A, B, C, D = (f"https://example.com/{x}.mp4" for x in "abcd")


class Asked(M.PanelTest):
    def setUp(self):
        super().setUp()
        s = self.s = self.panel.state
        s.conf.pop("history", None)
        s.conf.pop("positions", None)
        s.conf.update(repeat="off", shuffle=False)
        self.catt, self.started = [], []

        def start(media, start_at=None):                 # no catt process: what would be played
            media._halt()
            media._track(MD.resume_key(media.current["src"]))
            media.phase = "playing"
            media.item_started = time.monotonic()
            self.started.append(media.current["src"])
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(F, "notify_send", lambda *a, **k: None),
                  mock.patch.object(F.State, "_catt",
                                    lambda s, args, timeout=25, after=None, run=None: self.catt.append((args, after))),
                  mock.patch.object(MD.Media, "_ensure_listener", lambda *a: False),
                  mock.patch.object(MD.Media, "_start", start)):
            p.start()
            self.addCleanup(p.stop)
        s.catt_ok, s.devices, s.device = True, [TV, SAMSUNG], TV
        self.do = F.bridge_handler(s, self.panel)
        self.addCleanup(lambda: getattr(s, "_browser_queue", None) and s._browser_queue.t.stop())

    def act(self, action, **body):
        return self.do("/v1/action", {"action": action, **body})

    def add(self, url, **body):
        return self.act("queue_add", url=url, title=url[-5], **body)

    def delivered(self, cid=None):
        """catt has handed the link to the TV, and the TV plays it."""
        args, after = self.catt[-1]
        self.s.last_error = None
        after()
        self.tv(cid or args[-1], 5)
        QTest.qWait(1)

    def tv(self, cid, at, dur=600, state="PLAYING"):
        self.s.status = {"state": state, "content_id": cid, "elapsed": at, "duration": dur}
        self.s.media.observe(self.s.status)

    def titles(self):
        return [i["title"] for i in self.do("/v1/status", {})["queue"]["items"]]

    def ids(self):
        return {i["title"]: i["id"] for i in self.do("/v1/status", {})["queue"]["items"]}


class QueueTest(Asked):
    def test_nothing_plays_so_it_starts(self):
        r = self.add(A, start=95)
        self.assertTrue(r["started"])
        self.assertEqual(self.catt[-1][0], ["cast", "-f", "-t", "95", "-l", "a", A])

    def test_added_behind_a_link_that_plays(self):
        self.act("cast", url=A, title="a")
        self.delivered()
        self.assertFalse(self.add(B)["started"])
        self.add(C)
        self.assertEqual(self.titles(), ["a", "b", "c"])
        self.assertEqual(self.s.media.count, 3)                      # the panel's queue, not another
        q = self.s._browser_queue
        self.tv(A, 599)
        q._watch()
        self.s.status = {"state": "IDLE"}
        for _ in range(2):
            q._watch()
        self.assertEqual(self.started, [])                           # one silent answer is not the end
        q._watch()
        self.assertEqual(self.started, [B])
        self.assertEqual(self.titles(), ["b", "c"])

    def test_stopped_on_the_tv_the_queue_waits(self):
        self.act("cast", url=A, title="a")
        self.delivered()
        self.add(B)
        q = self.s._browser_queue
        self.tv(A, 100)
        q._watch()
        self.s.status = {"state": "IDLE"}
        for _ in range(3):
            q._watch()
        self.assertEqual((self.started, self.s.media.phase), ([], "stopped"))
        self.act("queue_play", id=self.ids()["b"])
        self.assertEqual(self.started, [B])

    def test_youtube_goes_on_to_a_video_of_its_own(self):
        yt = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
        self.act("cast", url=yt, title="a")
        self.delivered("aaaaaaaaaaa")
        self.add(B)
        q = self.s._browser_queue
        self.tv("aaaaaaaaaaa", 598)
        q._watch()
        self.tv("bbbbbbbbbbb", 1)                                    # its autoplay
        for _ in range(3):
            q._watch()
        self.assertEqual(self.started, [B])

    def test_added_while_the_first_is_being_sent(self):
        self.act("cast", url=A, title="a")
        self.assertFalse(self.add(B)["started"])
        st = self.do("/v1/status", {})["queue"]
        self.assertTrue(st["items"][0]["waiting"])
        self.delivered()
        QTest.qWait(20)
        self.assertEqual(self.titles(), ["a", "b"])
        self.assertEqual(len(self.catt), 1)                          # nothing was cut off

    def test_waiting_is_not_for_another_tv(self):
        self.act("cast", url=A, title="a")
        self.add(B)
        self.s.device = dict(TV, ip="192.0.2.12")
        self.s.cast_in_flight = False
        self.s.changed.emit()
        QTest.qWait(20)
        self.assertEqual((self.titles(), len(self.catt)), ([], 1))

    def test_something_else_on_the_tv_is_left_alone(self):
        self.tv("someone-elses", 50)
        self.assertFalse(self.add(A)["started"])
        self.assertEqual((self.catt, self.s.media.phase, self.titles()), ([], "stopped", ["a"]))
        self.act("queue_play")
        self.assertEqual(self.started, [A])

    def play_three(self):
        self.s.media.play([{"src": u, "title": u[-5], "web": True} for u in (A, B, C, D)])

    def test_order(self):
        self.play_three()
        i = self.ids()
        self.act("queue_move", id=i["d"], by=-1)
        self.assertEqual(self.titles(), ["a", "b", "d", "c"])
        self.act("queue_move", id=i["d"], by=-9)                     # never before the one that plays
        self.assertEqual(self.titles(), ["a", "d", "b", "c"])
        self.act("queue_move", id=i["d"], by=9)
        self.assertEqual(self.titles(), ["a", "b", "c", "d"])
        self.act("queue_remove", id=i["b"])
        self.assertEqual(self.titles(), ["a", "c", "d"])
        self.assertEqual(self.act("queue_remove", id=i["b"])["code"], "gone")
        self.assertEqual(self.act("queue_remove", id=i["a"])["code"], "playing")
        self.assertEqual(self.act("queue_move", id=i["a"], by=1)["code"], "playing")
        self.assertEqual(self.act("queue_move", id=i["c"], by=True)["code"], "bad_param")
        self.s.media._advance(auto=True)
        self.assertEqual(self.started[-1], C)
        self.act("queue_clear")
        self.assertEqual(self.titles(), ["c"])                       # it plays on

    def test_removing_after_a_shuffle(self):
        self.play_three()
        m = self.s.media
        m.order, m.pos = [2, 0, 3, 1], 1                             # c a d b, a plays
        self.assertEqual(self.titles(), ["a", "d", "b"])
        self.act("queue_remove", id=self.ids()["d"])
        self.assertEqual((self.titles(), [m.item_name(m.items[k]) for k in m.order]), (["a", "b"], ["c", "a", "b"]))

    def test_removing_the_last_of_a_stopped_queue(self):
        self.tv("someone-elses", 50)
        self.add(A)
        self.act("queue_remove", id=self.ids()["a"])
        self.assertEqual((self.s.media.phase, self.s.media.count), ("idle", 0))

    def test_full(self):
        self.play_three()
        with mock.patch.object(BR, "QUEUE_MAX", 4):
            self.assertEqual(self.add(A)["code"], "queue_full")

    def test_no_queue_on_a_samsung(self):
        self.s.device = SAMSUNG
        self.assertIsNone(self.do("/v1/status", {})["queue"])
        self.assertEqual(self.add(A)["code"], "no_queue")
        self.s.device = None
        self.assertEqual(self.add(A)["code"], "no_device")


class InputTest(Asked):
    def test_only_web_addresses(self):
        with tempfile.TemporaryDirectory() as d:
            secret = os.path.join(d, "secret.mp4")
            open(secret, "wb").close()
            for bad in (secret, "\\\\192.0.2.9\\share\\a.mp4", "file:///c:/x.mp4", "javascript:1", "http://[", 7, None, ["x"]):
                self.assertEqual(self.add_raw(bad)["code"], "not_web", bad)
                self.assertFalse(self.act("cast", url=bad)["ok"])
                self.act("cast", url="https://example.com/page", media_src=bad)
                self.assertEqual(self.catt.pop()[0][-1], "https://example.com/page")
                self.s.cast_in_flight = False
        self.assertEqual(self.catt, [])

    def test_a_page_can_not_send_the_tv_into_the_home_network(self):
        """og:video or a player's src on a page of the internet, naming the router."""
        page = "https://example.com/page"
        for src in ("http://192.168.1.1/reboot.mp4", "http://router/a.mp4", "http://nas.local./a.mp4", "http://3232235777/a.mp4",
                    "http://0xC0.0xA8.1.1/a.mp4", "http://[::1]/a.mp4", "http://127.1/a.mp4", "http://user@10.0.0.1:80/a.mp4",
                    # one program reads these as an address of the internet, another as the router's
                    "http://010.0.0.1/a.mp4", "http://192.168.1.1\\@example.com/a.mp4", "http://192.168.1%2E1/a.mp4",
                    "http://\uff11\uff19\uff12.168.1.1/a.mp4", "http://[64:ff9b::c0a8:101]/a.mp4", "http://[2002:c0a8:101::]/a.mp4"):
            self.act("cast", url=page, media_src=src)
            self.assertEqual(self.catt.pop()[0][-1], page, src)
            self.s.cast_in_flight = False
            self.do("/v1/tab", {"url": page, "title": "t", "media": {"src": src}})
            self.assertEqual(self.s.browser_tab["media"]["src"], "", src)
        for url, src in ((page, "https://cdn.example.net/a.mp4"), ("http://nas.local/film", "http://192.168.1.5/a.mp4")):
            self.act("cast", url=url, media_src=src)
            self.assertEqual(self.catt.pop()[0][-1], src)
            self.s.cast_in_flight = False

    def add_raw(self, url):
        return self.act("queue_add", url=url)

    def test_a_reported_tab_can_not_name_a_file(self):
        """/v1/tab, then "cast the tab": the player's address went into os.path.isfile unchecked, so an
        extension could have a file of this computer served to the network, or the login hash sent out."""
        asked = []
        for bad in ("\\\\192.0.2.9\\share\\a.mp4", __file__):
            self.do("/v1/tab", {"url": "https://example.com/page", "title": "t",
                                "media": {"src": bad, "time": "12", "duration": [3]}})
            with mock.patch.object(F.State, "bg", lambda s, work, done, *a, **k: done(work(), None)), \
                    mock.patch.object(F.os.path, "isfile", lambda p: asked.append(p) or False):
                self.act("cast_tab")
            self.s.cast_in_flight = False
            self.assertEqual(self.catt.pop()[0][-1], "https://example.com/page")
        self.assertEqual({a for a in asked if not a.startswith("https://")}, set())

    def test_numbers(self):
        for bad in (float("inf"), float("nan"), -1, True, "12", 8 * 86400):
            self.assertIsNone(BR.seconds(bad))
        self.assertEqual(BR.seconds(0), 0)                           # "from the beginning" is an answer


class RecentTest(Asked):
    def test_the_pcs_own_list_without_paths(self):
        film = os.path.join(tempfile.gettempdir(), "flingport-no-such", "Film.mkv")
        m = self.s.media
        m._remember({"src": film, "title": "Film", "kind": "file"})
        self.act("cast", url=A, title="a")
        self.delivered()
        r = self.do("/v1/recent", {})["recent"]
        self.assertEqual([(x["title"], x["host"], x["kind"]) for x in r], [("a", "example.com", "web"), ("Film", "", "file")])
        self.assertNotIn("flingport-no-such", json.dumps(r))
        self.assertTrue(self.act("recast", id=r[0]["id"])["ok"])
        self.assertEqual(self.catt[-1][0][-1], A)
        self.s.cast_in_flight = False
        self.assertTrue(self.act("recast", id=r[1]["id"])["error"])  # the file is gone: said, not silent
        self.assertEqual(self.act("recast", id="nope")["code"], "gone")
        self.act("recent_clear")
        self.assertEqual(self.do("/v1/recent", {})["recent"], [])

    def test_a_private_window_leaves_nothing(self):
        self.act("cast", url=A, title="a", private=True)
        self.delivered()
        self.tv(A, 300)
        self.add(B, private=True)
        self.s.media._store_pos(MD.resume_key(B), 300, 600, force=True)
        self.s.media._remember({"src": B, "title": "b", "kind": "web"})
        self.assertEqual((self.s.conf.get("history"), self.s.conf.get("positions")), (None, None))
        self.s.media.clear()
        self.act("cast", url=A, title="a")                           # the same link, openly this time
        self.delivered()
        self.assertEqual(len(self.s.conf["history"]), 1)


class TvTest(Asked):
    def test_why_it_is_silent(self):
        s = self.s
        s.online = {TV["ip"]: False}
        BR._why[:] = [None, 0.0, None]
        with mock.patch.object(type(s), "remote_ready", property(lambda _: False)), \
                mock.patch.object(F.SV.NT, "why_silent", return_value="vpn") as why:
            for _ in range(3):
                d = self.do("/v1/status", {})["device"]
            self.assertEqual((d["online"], d["why"], why.call_count), (False, "vpn", 1))
            s.online[TV["ip"]] = True
            self.assertEqual(self.do("/v1/status", {})["device"]["why"], None)

    def test_the_status_says_which_extension_it_needs(self):
        st = self.do("/v1/status", {})
        self.assertEqual(st["browser_api"], BR.API)
        self.assertLessEqual({"queue", "recent", "volume_step"}, set(st["features"]))
        json.dumps(st)


class SaveTest(unittest.TestCase):
    def test_a_broken_title_does_not_end_all_saving(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(F, "CONF", os.path.join(d, "fling.json")):
            F.save_conf({"history": [{"title": "half \ud83d"}], "a": 1})
            with open(F.CONF, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["a"], 1)


for _c in (QueueTest, InputTest, RecentTest, TvTest):                # PanelTest's own tests run in its module
    for _n in [n for n in dir(M.PanelTest) if n.startswith("test_")]:
        setattr(_c, _n, None)
del Asked

if __name__ == "__main__":
    unittest.main()
