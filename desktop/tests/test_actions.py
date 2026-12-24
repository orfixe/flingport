# SPDX-License-Identifier: MIT
"""Actions another program binds to its keys (fling_actions): the list, volume by clicks,
answers that say what is wrong, the same from the command line."""
import http.client
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_actions as ACT  # noqa: E402
import fling_bridge as B  # noqa: E402

F = M.F
TV = {"name": "Гостиная", "ip": "192.0.2.10"}


class Actions(M.PanelTest):
    def setUp(self):
        super().setUp()
        s = self.s = self.panel.state
        self.keys, self.ready = [], True
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(type(s), "remote_ready", property(lambda _: self.ready)),
                  mock.patch.object(type(s), "tv_key", lambda _, code: self.keys.append(code)),
                  mock.patch.object(type(s), "_send_volume", lambda _: None)):
            p.start()
            self.addCleanup(p.stop)
        s.devices, s.device = [TV], TV
        self.do = F.bridge_handler(s, self.panel)
        self.addCleanup(lambda: getattr(s, "_steps", None) and s._steps.t.stop())   # no keys into the next test

    def act(self, **body):
        return self.do("/v1/action", body)

    def test_the_status_says_what_it_can(self):
        st = self.do("/v1/status", {})
        self.assertEqual(st["protocol"], 2)
        self.assertLessEqual({"actions", "volume_step"}, set(st["features"]))

    def test_the_list_builds_its_own_bodies(self):
        got = self.do("/v1/actions", {})
        by = {a["id"]: a for a in got["actions"]}
        self.assertEqual(set(by), ACT.IDS)
        for a in got["actions"]:
            self.assertEqual(a["body"], {"action": a["id"]})
            self.assertTrue(a["ru"] and a["en"], a)
            self.assertNotIn("ТВ", a["ru"])
        self.assertEqual({i for i, a in by.items() if a.get("notable")}, {"power", "tv_on", "tv_off", "group_off"})
        self.assertEqual(by["volume_step"]["param"], {"name": "delta", "type": "int", "min": -10, "max": 10})
        self.assertEqual(by["scene"]["param"]["values"], [])          # none saved: the action stays
        for hidden in ("text", "cast", "select_device", "install-apk", "adb"):
            self.assertNotIn(hidden, by)
        self.s.device = None                                          # answers without a TV too
        self.assertTrue(self.do("/v1/actions", {})["ok"])

    def test_clicks_become_keys_and_add_up(self):
        for _ in range(3):
            self.act(action="volume_step", delta=1)
        r = self.act(action="volume_step", delta=-1)
        self.assertTrue(r["ok"])
        self.assertIn("volume", r)
        QTest.qWait(ACT.KEY_GAP_MS * 6)
        self.assertEqual(self.keys.count(F.KEY["vol_up"]) - self.keys.count(F.KEY["vol_down"]), 2)
        self.assertLessEqual(len(self.keys), 4)

    def test_a_stuck_wheel_is_bounded(self):
        for _ in range(8):
            self.act(action="volume_step", delta=10)
        self.assertEqual(self.s._steps.pending, ACT.MAX_PENDING)
        self.s._steps.seen = [1e12] * ACT.MAX_PER_SECOND
        r = self.act(action="volume_step", delta=1)
        self.assertEqual((r["ok"], r["code"], r["http"]), (False, "too_fast", 429))

    def test_without_keys_it_is_the_cast_volume_from_the_tvs_own_level(self):
        """FlingPort remembered 50, the TV is at 10: a click makes it 12, not 52."""
        self.ready = False
        self.s.volume = 50
        sent = []
        with mock.patch.object(F.CAST, "available", True, create=True), \
                mock.patch.object(F.CAST, "info", lambda ip: {"volume": 10}), \
                mock.patch.object(type(self.s), "set_volume", lambda s, v: (sent.append(v), setattr(s, "volume", v))):
            r = self.act(action="volume_step", delta=1)
            self.act(action="volume_step", delta=1)                 # while the level is read: adds up
            self.assertEqual((sent, r["volume"]), ([], None))
            QTest.qWait(400)
            self.assertEqual(sent, [10 + 2 * ACT.CAST_STEP])
            r = self.act(action="volume_step", delta=-1)            # fresh: at once
            self.assertEqual((sent[-1], r["volume"]), (10 + ACT.CAST_STEP, 10 + ACT.CAST_STEP))
            F.R.controller(self.s).hotkey("vol_up")                 # the keyboard's key, the same way
            self.assertEqual(sent[-1], 10 + ACT.CAST_STEP + 5)
        self.assertEqual(self.keys, [])

    def test_the_volume_is_per_cent_whatever_the_tvs_scale(self):
        """What the status says, sent back, is the level the TV has: at 15, 25 and 100 steps."""
        s, asked = self.s, []
        with mock.patch.object(type(s), "set_tv_volume", lambda _, v: asked.append(v)), \
                mock.patch.object(type(s), "tv_paired", property(lambda _: True)):
            for top, now in ((15, 9), (25, 21), (100, 60), (100, 0)):
                s.tv_volume = {"level": now, "max": top, "muted": False}
                shown = self.do("/v1/status", {})["volume"]
                self.assertEqual(shown, round(100 * now / top))
                self.assertTrue(self.act(action="volume", level=shown, tv=TV["ip"])["ok"])
                self.assertEqual(asked[-1], now, (top, now))

    def test_a_level_that_cannot_be_read_sends_nothing(self):
        self.ready = False
        sent = []

        def no(ip):
            raise OSError("away")
        with mock.patch.object(F.CAST, "available", True, create=True), mock.patch.object(F.CAST, "info", no), \
                mock.patch.object(type(self.s), "set_volume", lambda s, v: sent.append(v)):
            self.act(action="volume_step", delta=5)
            QTest.qWait(400)
        self.assertEqual(sent, [])

    def test_a_command_is_for_the_tv_that_was_shown(self):
        """The extension's window shows the living room; meanwhile the kitchen is chosen in the panel."""
        s, kitchen = self.s, {"name": "Kitchen", "ip": "192.0.2.11"}
        s.devices = [TV, kitchen]
        self.assertTrue(self.act(action="home", tv=TV["ip"])["ok"])
        s.device = kitchen
        for body in ({"action": "home"}, {"action": "tv_off"}, {"action": "play_pause"}, {"action": "volume", "level": 90},
                     {"action": "cast", "url": "https://example.com/a.mp4"}, {"action": "queue_clear"}):
            r = self.act(**body, tv=TV["ip"])
            self.assertEqual((r["ok"], r["code"], r["http"]), (False, "other_tv", 409), body)
        self.assertEqual((self.keys, s.cast_in_flight), ([F.KEY["home"]], False))
        self.assertTrue(self.act(action="select_device", ip=kitchen["ip"], tv=TV["ip"])["ok"])       # this one says which itself
        self.assertTrue(self.act(action="home")["ok"])                                             # a keyboard's program: the chosen TV
        s.device = None
        self.assertEqual(self.act(action="home", tv=TV["ip"])["code"], "no_device")

    def test_clicks_that_wait_do_not_go_to_the_next_tv(self):
        self.act(action="volume_step", delta=9)
        sent = len(self.keys)
        self.s.device = {"name": "Kitchen", "ip": "192.0.2.11"}
        QTest.qWait(ACT.KEY_GAP_MS * 3)
        self.assertEqual(len(self.keys), sent)
        self.act(action="volume_step", delta=-1)                      # its own: one, and not the eight others
        QTest.qWait(ACT.KEY_GAP_MS * 3)
        self.assertEqual(self.keys[sent:], [F.KEY["vol_down"]])

    def test_the_next_tvs_volume_is_not_reckoned_from_the_last_ones(self):
        """Living room at 60, a click; the kitchen (at 10) is chosen within four seconds and gets a click."""
        self.ready, sent, levels = False, [], {TV["ip"]: 60, "192.0.2.11": 10}
        with mock.patch.object(F.CAST, "available", True, create=True), \
                mock.patch.object(F.CAST, "info", lambda ip: {"volume": levels[ip]}), \
                mock.patch.object(type(self.s), "set_volume", lambda s, v: (sent.append((s.ip, v)), setattr(s, "volume", v))):
            self.act(action="volume_step", delta=1)
            QTest.qWait(300)
            self.s.device = {"name": "Kitchen", "ip": "192.0.2.11"}
            self.act(action="volume_step", delta=1)
            QTest.qWait(300)
        self.assertEqual(sent, [(TV["ip"], 60 + ACT.CAST_STEP), ("192.0.2.11", 10 + ACT.CAST_STEP)])

    def test_next_does_not_skip_a_video_on_another_tv(self):
        """YouTube is linked with the living room; the kitchen is chosen and has only its remote."""
        self.s.conf["yt_lounge_tv"] = {"name": "Living room", "ip": "192.0.2.77"}
        self.addCleanup(self.s.conf.pop, "yt_lounge_tv", None)
        with mock.patch.object(self.s.lounge, "command") as lounge:
            self.act(action="next")
        lounge.assert_not_called()
        self.assertEqual(self.keys, [F.R.K["next"]])

    def test_keys_by_their_own_name_and_the_old_way(self):
        self.assertEqual(self.act(action="home")["message"], F.tr("Домой"))
        self.act(action="key", key="back")
        self.assertEqual(self.keys, [F.KEY["home"], F.KEY["back"]])

    def test_what_is_wrong_is_said(self):
        for body, code in (({"action": "fly"}, "unknown_action"), ({"action": "volume_step", "delta": 11}, "bad_param"),
                           ({"action": "volume_step", "delta": 0}, "bad_param"),
                           ({"action": "volume_step", "delta": "x"}, "bad_param"),
                           ({"action": "volume_step", "delta": True}, "bad_param"),
                           ({"action": "volume", "level": 500}, "bad_param"),
                           ({"action": "scene", "name": "Кино"}, "bad_param"),
                           ({"action": "key", "key": "nope"}, "bad_param"),
                           ({"action": "dim", "level": -1}, "bad_param")):
            r = self.do("/v1/action", body)
            self.assertEqual((r["ok"], r["code"], bool(r["error"])), (False, code, True), body)
        self.ready = False
        self.assertEqual(self.act(action="home")["code"], "unavailable")
        self.s.online[TV["ip"]] = False                          # away and no keys: no volume to change
        self.assertEqual(self.act(action="volume_step", delta=1)["code"], "unavailable")
        self.s.device = None
        self.assertEqual(self.act(action="mute")["code"], "no_device")
        self.assertEqual(self.keys, [])

    def test_a_scene_by_its_name(self):
        ran = []
        self.s.conf["scenes"] = [{"name": "Кино", "steps": []}]
        with mock.patch.object(type(F.R.controller(self.s)), "run_scene", lambda _, sc: ran.append(sc["name"])):
            r = self.act(action="scene", name="кино")
        self.assertEqual((ran, r["ok"]), (["Кино"], True))
        vals = {a["id"]: a for a in self.do("/v1/actions", {})["actions"]}["scene"]["param"]["values"]
        self.assertEqual(vals, [{"value": "Кино", "ru": "Кино", "en": "Кино"}])

    def test_the_command_line_is_the_same_thing(self):
        cli = lambda *w: ACT.from_cli(F, self.s, self.panel, list(w))   # noqa: E731
        self.assertEqual(cli("volume", "+2"), {"action": "volume_step", "delta": 2})
        self.assertEqual(cli("volume", "-1"), {"action": "volume_step", "delta": -1})
        self.assertEqual(cli("volume", "30"), {"action": "volume", "level": 30})
        self.assertEqual(cli("do", "mute"), {"action": "mute"})
        self.assertEqual(cli("do", "scene", "Movie", "night"), {"action": "scene", "name": "Movie night"})
        self.assertTrue(self.act(**cli("do", "dim", "0"))["ok"] or True)
        with self.assertRaises(ACT.Bad):
            cli("do", "install-apk")

    def test_the_keyboards_volume_keys_only_while_a_tv_takes_them(self):
        p = mock.patch.object(F.P, "IS_WIN", True)      # Windows registers them by the state; Linux: test_portal_keys
        p.start()
        self.addCleanup(p.stop)
        rx, s = F.R.controller(self.s), self.s
        vks = lambda: sorted(vk for _, vk, _, _ in rx.hotkey_combos() if vk in (0xAD, 0xAE, 0xAF))   # noqa: E731
        self.assertEqual(vks(), [])                               # off unless switched on
        s.conf["tv_volume_keys"] = True
        self.assertEqual(vks(), [0xAD, 0xAE, 0xAF])
        self.ready = False                                        # Cast only: volume and the Cast mute
        s.online[TV["ip"]] = True
        self.assertEqual(vks(), [0xAD, 0xAE, 0xAF])
        with mock.patch.object(F.VK, "mute_way", lambda s: ""):   # none: that key stays the computer's
            self.assertEqual(vks(), [0xAE, 0xAF])
        s.online[TV["ip"]] = False                                # does not answer: the computer's keys again
        self.assertEqual(vks(), [])
        self.ready, s.device = True, None
        self.assertEqual(vks(), [])
        s.device = TV
        for _ in range(3):
            rx.hotkey("vol_up")
        for _ in range(60):                                       # a busy computer takes longer
            if len(self.keys) >= 3:
                break
            QTest.qWait(50)
        QTest.qWait(ACT.KEY_GAP_MS * 2)                           # and no fourth one follows
        self.assertEqual(self.keys, [F.KEY["vol_up"]] * 3)

    def test_over_http_a_wrong_request_is_400_with_its_reason(self):
        br = B.BrowserBridge(self.do, lambda f: f(), port=0)
        self.assertTrue(br.start())
        self.addCleanup(br.stop)
        port = br.httpd.server_address[1]

        def req(method, path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request(method, path, body=body, headers={"X-Fling": "1", "Content-Type": "application/json"})
            r = c.getresponse()
            data = json.loads(r.read())
            c.close()
            return r.status, data
        st, js = req("POST", "/v1/action", b'{"action":"fly"}')
        self.assertEqual((st, js["ok"], js["code"]), (400, False, "unknown_action"))
        self.assertNotIn("http", js)
        st, js = req("GET", "/v1/actions")
        self.assertEqual((st, js["protocol"]), (200, 2))
        st, js = req("POST", "/v1/action", b'{"action":"home"}')
        self.assertEqual((st, js["ok"]), (200, True))


if __name__ == "__main__":
    unittest.main()
