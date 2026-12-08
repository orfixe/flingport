# SPDX-License-Identifier: MIT
"""fling_actions: what a command may do, checked on State and Remote with a simulated remote session.
No TV and no network.  Run: python -m unittest discover -s desktop/tests"""
import json
import unittest
from unittest import mock

import test_tv_switch as SW                                   # the profile folders and the stand-ins

A, R, spin, TV_A, TV_B = SW.A, SW.R, SW.spin, SW.TV_A, SW.TV_B
import fling_actions as AC  # noqa: E402


class Tv(SW.FakeRemote):
    """A TV that answers: its volume moves with the keys, POWER toggles it, a link opens its app."""
    top, step_ok = 100, True

    def __init__(self, host, how):
        super().__init__(host, how)
        self.volume_info = {"level": 30, "max": self.top, "muted": False}
        self.texts, self.links = [], []

    def tell(self, what, v):
        for name, fn in self.cb.items():
            if what in name:
                fn(v)

    def send_key_command(self, code):
        super().send_key_command(code)
        v = dict(self.volume_info or {})
        if code in (24, 25) and v and self.step_ok:
            v["level"] = max(0, min(v["max"], v["level"] + (1 if code == 24 else -1)))
        elif code == 164 and v:
            v["muted"] = not v["muted"]
        elif code == 26:
            self.is_on = not self.is_on
            return self.tell("is_on", self.is_on)
        if self.volume_info is not None:
            self.volume_info = v
            self.tell("volume_info", v)

    def send_launch_app_command(self, link):
        self.links.append(link)
        self.current_app = next((p for _, x, p in A.TV_APPS if x == link), "app.other")
        self.tell("current_app", self.current_app)

    def send_text(self, s):
        self.texts.append(s)


class Base(SW.Base):
    remote = Tv

    def setUp(self):
        super().setUp()

        def make(atv, host, key):                              # as ATV._make: the TV's news reach State
            r = self.remote(host, self.how.get(host, "ok"))
            r.add_is_on_updated_callback(lambda v: atv._tell("power", host, v))
            r.add_current_app_updated_callback(lambda v: atv._tell("app", host, v))
            r.add_volume_info_updated_callback(lambda v: atv._tell("volume", host, v))
            self.made.append(r)
            return r
        # the texts expected here are the Russian ones, whatever language this computer has
        for p in (mock.patch.object(A.ATV, "_make", make), mock.patch.object(A, "LANG", "ru")):
            p.start()
            self.addCleanup(p.stop)

    def ready(self, **conf):
        """A paired TV with its session up, and the runner."""
        self.pair(TV_A["ip"], TV_B["ip"])
        s = self.state(**conf)
        s.atv.connect(s.ip)
        tv = self.up(s, s.ip)
        s.tv_on, s.tv_volume = tv.is_on, tv.volume_info
        self.runner = AC.runner(A, s)
        self.asked = []
        return s, tv

    def do(self, name, args=None, origin="person", words="", cmd=None, timeout=15.0):
        got = []
        cmd = cmd or self.runner.command(origin, words)
        self.runner.run(cmd, name, args if args is not None else {}, got.append)
        self.assertTrue(spin(lambda: got, timeout), f"{name}: no result")
        spin(lambda: False, 0.05)
        self.assertEqual(len(got), 1)
        return got[0]


class OnTheTv(Base):
    def test_volume_is_done_only_when_the_tv_says_so(self):
        s, tv = self.ready()
        r = self.do("set_volume", {"level": 33})
        self.assertEqual((r.status, tv.volume_info["level"], r.undo), ("done", 33, ("set_volume", {"level": 30})))
        self.assertEqual(self.do("set_volume", {"level": 33}).status, "nothing")
        r = self.do("change_volume", {"by": -5})
        self.assertEqual((r.status, tv.volume_info["level"]), ("done", 28))

    def test_a_tv_that_ignores_the_volume(self):
        s, tv = self.ready()
        tv.step_ok = False
        r = self.do("set_volume", {"level": 40})
        self.assertEqual((r.status, tv.volume_info["level"]), ("sent", 30))

    def test_a_tv_with_few_steps(self):
        with mock.patch.object(Tv, "top", 15):
            s, tv = self.ready()
        tv.volume_info = s.tv_volume = {"level": 5, "max": 15, "muted": False}
        r = self.do("change_volume", {"by": 5})                # less than one of its steps: one step
        self.assertEqual((r.status, tv.volume_info["level"]), ("done", 6))

    def test_a_tv_that_tells_no_volume(self):
        s, tv = self.ready()
        tv.volume_info = s.tv_volume = None
        r = self.do("change_volume", {"by": -15})
        self.assertEqual((r.status, tv.keys), ("sent", [25, 25, 25]))
        r = self.do("mute", {"on": True})
        self.assertEqual((r.status, r.undo), ("sent", None))

    def test_mute_never_unmutes(self):
        s, tv = self.ready()
        self.assertEqual(self.do("mute", {"on": False}).status, "nothing")
        self.assertEqual(self.do("mute", {"on": True}).status, "done")
        self.assertEqual(self.do("mute", {"on": True}).status, "nothing")
        self.assertEqual(tv.keys, [164])

    def test_pause_is_the_one_way_key(self):
        s, tv = self.ready()
        for do, code in (("pause", 127), ("pause", 127), ("play", 126)):
            self.assertEqual(self.do("playback", {"do": do}).status, "sent")
            self.assertEqual(tv.keys[-1], code)

    def test_power(self):
        s, tv = self.ready()
        self.assertEqual(self.do("tv_power", {"on": True}).status, "nothing")
        self.assertEqual(tv.keys, [])
        r = self.do("tv_power", {"on": False})
        self.assertEqual((r.status, tv.is_on, r.undo), ("done", False, ("tv_power", {"on": True})))

    def test_apps(self):
        s, tv = self.ready()
        r = self.do("open_app", {"name": "ютуб"})
        self.assertEqual((r.status, tv.links), ("done", ["vnd.youtube.launch://"]))
        r = self.do("open_app", {"name": "com.android.vending"})
        self.assertEqual((r.status, len(tv.links)), ("error", 1))
        self.assertIn("YouTube", self.do("list_apps").data["apps"])

    def test_keys_go_one_by_one(self):
        s, tv = self.ready()
        with mock.patch.object(AC, "KEY_GAP", 10):
            self.assertEqual(self.do("press_key", {"key": "down", "times": 3}).status, "sent")
        self.assertEqual(tv.keys, [20, 20, 20])

    def test_text(self):
        s, tv = self.ready()
        self.assertEqual(self.do("type_text", {"text": "кот и пёс"}).status, "sent")
        self.assertEqual(tv.texts, ["кот и пёс"])

    def test_sleep_timer(self):
        s, tv = self.ready()
        r = self.do("sleep_timer", {"minutes": 30})
        self.assertEqual((r.status, r.undo), ("done", ("sleep_timer", {"minutes": 0})))
        self.assertAlmostEqual(s.rx.sleep_left, 1800, delta=5)
        self.assertEqual(self.do("sleep_timer", {"minutes": 0}).undo, ("sleep_timer", {"minutes": 30}))
        self.assertEqual(self.do("sleep_timer", {"minutes": 0}).status, "nothing")

    def test_an_error_of_the_app_is_the_result(self):
        s, tv = self.ready()
        r = self.do("dim", {"percent": 40})                    # no ADB here
        self.assertEqual(r.status, "error")
        self.assertIn("ADB", r.text)

    def test_seek_without_anything_playing(self):
        s = self.state()                                       # not paired
        self.runner = AC.runner(A, s)
        self.assertEqual(self.do("seek", {"seconds": 30}).status, "error")
        self.assertEqual(self.do("press_key", {"key": "ok", "times": 1}).text, AC.NO_REMOTE)
        self.assertEqual(self.catt, [])

    def test_status(self):
        s, tv = self.ready()
        s.status = {"state": "PLAYING", "title": "Demo film", "app": "Demo", "elapsed": 61.2, "duration": float("nan")}
        d = self.do("tv_status").data
        self.assertEqual((d["tv"], d["title"], d["state"], d["position_seconds"], d["duration_seconds"], d["volume"]),
                         ("Living room", "Demo film", "playing", 61, None, 30))
        json.dumps(d, allow_nan=False)

    def test_no_tv(self):
        s = self.state(device=None)
        self.runner = AC.runner(A, s)
        self.assertEqual(self.do("set_volume", {"level": 5}).text, AC.NO_TV)
        self.assertEqual(self.do("list_tvs").status, "done")


class WhichTv(Base):
    def test_another_tv_stops_the_command(self):
        s, tv = self.ready()
        cmd = self.runner.command("person")
        got = []
        with mock.patch.object(AC, "KEY_GAP", 60):
            self.runner.run(cmd, "press_key", {"key": "down", "times": 10}, got.append)
            spin(lambda: len(tv.keys) >= 2)
            s.select_device(s.devices[1])
            self.assertTrue(spin(lambda: got))
        self.assertEqual((got[0].status, got[0].text), ("error", AC.OTHER_TV))
        new = self.up(s, TV_B["ip"])
        self.assertEqual(self.do("press_key", {"key": "ok", "times": 1}, cmd=cmd).text, AC.OTHER_TV)
        self.assertEqual(new.keys, [])

    def test_the_same_tv_under_a_new_address_goes_on(self):
        s, tv = self.ready()
        cmd = self.runner.command("person")
        s.device = dict(s.device, ip="192.0.2.11")
        s.rx.moved(TV_A["ip"], s.ip)
        self.assertEqual(self.do("sleep_timer", {"minutes": 5}, cmd=cmd).status, "done")

    def test_select(self):
        s, tv = self.ready()
        cmd = self.runner.command("person")
        r = self.do("select_tv", {"name": "bedroom"}, cmd=cmd)
        self.assertEqual((r.status, s.ip, r.undo), ("done", TV_B["ip"], ("select_tv", {"name": "Living room"})))
        self.assertEqual(self.do("press_key", {"key": "ok", "times": 1}, cmd=cmd).status, "sent")
        self.assertEqual((tv.keys, self.made[-1].keys), ([], [23]))             # the rest goes to the new TV
        s.devices.append(dict(s.devices[0], ip="192.0.2.30"))
        self.assertEqual(self.do("select_tv", {"name": "Living room"}).status, "error")      # which one?

    def test_cancel(self):
        s, tv = self.ready()
        cmd, got = self.runner.command("person"), []
        self.runner.run(cmd, "press_key", {"key": "down", "times": 10}, got.append)
        cmd.cancel()
        self.assertTrue(spin(lambda: got))
        self.assertEqual((got[0].status, tv.keys), ("cancelled", [20]))


class Asking(Base):
    def asker(self, answer):
        def ask(cmd, q, reply):
            self.asked.append(q)
            if q and answer is not None:
                reply(answer)
        self.runner.ask = ask

    def test_a_model_needs_a_yes(self):
        s, tv = self.ready(scenes=[{"name": "Movie night", "steps": [{"do": "off"}]}])
        acts = (("open_link", {"url": "https://example.com/a.mp4"}), ("select_tv", {"name": "Bedroom"}),
                ("run_scene", {"name": "Movie night"}))
        for origin in ("model", "mcp"):
            for name, args in acts:
                with self.subTest(origin=origin, name=name):
                    self.runner.ask = None
                    self.assertEqual(self.do(name, args, origin).status, "declined")
                    self.asker(False)
                    self.assertEqual(self.do(name, args, origin).status, "declined")
        self.assertEqual((self.catt, s.ip, tv.keys), ([], TV_A["ip"], []))
        self.assertIn("Выключить ТВ", self.asked[2])           # the scene's steps are in the question

    def test_the_site_of_a_long_link_is_shown(self):
        s, tv = self.ready()
        self.asker(False)
        host = "www.youtube.com." + ".".join(["a" * 60] * 3) + ".evil.example.com"
        self.do("open_link", {"url": f"https://{host}/" + "x" * 900}, "model")
        self.assertIn(f"https://{host}/x", self.asked[0])
        self.assertIn("…", self.asked[0])
        self.assertLess(len(self.asked[0]), 400)

    def test_a_scene_for_another_tv_says_so(self):
        s, tv = self.ready(scenes=[{"name": "Movie", "tv": TV_B["name"], "steps": [{"do": "off"}] * 10}])
        self.asker(False)
        self.do("run_scene", {"name": "Movie"}, "mcp")
        self.assertIn("Переключиться на ТВ «Bedroom»; Выключить ТВ", self.asked[0])
        self.assertEqual(self.asked[0].count("Выключить ТВ"), 10)

    def test_after_a_no_it_may_not_ask_again(self):
        s, tv = self.ready()
        self.asker(False)
        cmd = self.runner.command("model")
        for name, args in (("open_link", {"url": "https://example.com/"}),) * 2 + (("select_tv", {"name": "Bedroom"}),):
            self.assertEqual(self.do(name, args, cmd=cmd).status, "declined")
        self.assertEqual(len(self.asked), 1)
        self.assertEqual(self.do("set_volume", {"level": 33}, cmd=cmd).status, "done")

    def test_a_tv_named_after_its_address(self):
        s, tv = self.ready()
        s.devices[1]["name"] = "192.0.2.20"
        tvs = self.do("list_tvs", origin="model").for_model()
        self.assertNotIn("192.0.2", json.dumps(tvs))
        self.asker(True)
        self.do("select_tv", {"name": tvs["data"]["tvs"][1]["name"]}, "model")
        self.assertEqual(s.ip, TV_B["ip"])

    def test_yes(self):
        s, tv = self.ready()
        self.asker(True)
        with mock.patch.object(s, "cast") as cast:
            self.assertEqual(self.do("open_link", {"url": "https://example.com/a.mp4"}, "model").status, "done")
        cast.assert_called_once_with("https://example.com/a.mp4")

    def test_a_link_the_person_gave(self):
        s, tv = self.ready()
        self.asker(False)
        with mock.patch.object(s, "cast") as cast:
            r = self.do("open_link", {"url": "https://example.com/a.mp4"}, "model", "включи https://example.com/a.mp4, пожалуйста")
            self.assertEqual((r.status, self.asked), ("done", []))
            self.do("open_link", {"url": "https://example.com/b.mp4"}, "model", "включи https://example.com/a.mp4")
            self.do("open_link", {"url": "https://example.com/a.mp4"}, "mcp")
        self.assertEqual(cast.call_count, 1)
        self.assertEqual(len(self.asked), 2)

    def test_no_answer_is_no_and_a_late_yes_does_nothing(self):
        s, tv = self.ready()
        late = []

        def ask(cmd, q, reply):
            self.asked.append(q)
            late.append(reply)
        self.runner.ask = ask
        with mock.patch.object(AC, "ASK_TIME", 0.1):
            self.assertEqual(self.do("select_tv", {"name": "Bedroom"}, "model").status, "declined")
        self.assertIsNone(self.asked[-1])                      # the question was taken away
        late[0](True)
        self.assertEqual(s.ip, TV_A["ip"])

    def test_a_yes_for_a_tv_no_longer_chosen(self):
        s, tv = self.ready()
        replies, got = [], []
        self.runner.ask = lambda cmd, q, reply: replies.append(reply)
        self.runner.run(self.runner.command("model"), "open_link", {"url": "https://example.com/"}, got.append)
        s.select_device(s.devices[1])
        with mock.patch.object(s, "cast") as cast:
            replies[0](True)
            spin(lambda: got)
        self.assertEqual((got[0].text, cast.call_count), (AC.OTHER_TV, 0))


class Checks(Base):
    def test_what_is_not_there(self):
        self.ready()
        for name in ("adb", "install_apk", "power", "quit", "__init__", None, 5, ["mute"]):
            self.assertEqual(self.do(name).status, "error")

    def test_arguments(self):
        s, tv = self.ready()
        bad = [("set_volume", x) for x in ({}, {"level": 101}, {"level": -1}, {"level": "20"}, {"level": True}, {"level": 2.5},
                                           {"level": float("inf")}, {"level": 5, "x": 1}, [], None, "5")]
        bad += [("press_key", {"key": k, "times": 1}) for k in ("power", "sleep", "wakeup", "KEY_HOME", "", None, 26)]
        bad += [("press_key", {"key": "ok", "times": 21}), ("mute", {"on": "yes"}), ("mute", {"on": 1}), ("type_text", {"text": " "}),
                ("type_text", {"text": "a\nb"}), ("type_text", {"text": "a" * 501}), ("type_text", {"text": "\ud800"}),
                ("sleep_timer", {"minutes": 1441}), ("dim", {"percent": 100}), ("seek", {"seconds": 99999})]
        for name, args in bad:
            with self.subTest(name=name, args=args):
                got = []
                self.runner._at.clear()
                self.runner.run(self.runner.command("model"), name, args, got.append)
                self.assertEqual(got[0].status, "error")
        self.assertEqual((tv.keys, tv.texts, s.rx.sleep_at), ([], [], None))

    def test_links(self):
        for bad in ("http://192.0.2.1/", "http://[2001:db8::1]/", "https://router/", "http://tv.local/", "http://localhost:8080/",
                    "https://example.com:8443/", "ftp://example.com/", "file:///c:/x.mp4", "javascript:alert(1)", r"\\srv\share\x",
                    "//srv/share", "https://user:pw@example.com/", "https://example.com\\@192.0.2.1/", "intent://x#Intent;end",
                    "http://2130706433/", "http://0x7f000001/", "http://fritz.home.arpa/", "", "C:\\film.mp4"):
            with self.subTest(bad):
                self.assertIsNone(AC.public_link(bad))
        self.assertEqual(AC.public_link(" HTTPS://Example.com/фильм 1?q=a b "),
                         "https://example.com/%D1%84%D0%B8%D0%BB%D1%8C%D0%BC%201?q=a%20b")
        self.assertEqual(AC.public_link("http://пример.испытание/"), "http://xn--e1afmkfd.xn--80akhbyknj4f/")

    def test_a_command_has_a_limit(self):
        self.ready()
        cmd = self.runner.command("model")
        got = [self.do("sleep_timer", {"minutes": 5 + i}, cmd=cmd).status for i in range(AC.MAX_ACTIONS + 2)]
        self.assertEqual(got, ["done"] * AC.MAX_ACTIONS + ["error"] * 2)

    def test_all_commands_together_have_a_limit(self):
        self.ready()
        with mock.patch.object(AC, "PER_MINUTE", 3):
            self.assertEqual([self.do("list_tvs", origin="mcp").status for _ in range(4)], ["done"] * 3 + ["error"])

    def test_a_model_sees_no_addresses(self):
        s, tv = self.ready()
        s.device["name"] = s.devices[0]["name"] = "TV 192.0.2.10"
        s.status = {"state": "PLAYING", "title": "http 192.0.2.77 aa:bb:cc:dd:ee:ff"}
        for name in ("tv_status", "list_tvs"):
            text = json.dumps(self.do(name).for_model())
            self.assertNotIn("192.0.2", text)
            self.assertNotIn("aa:bb", text)
        self.assertNotIn("192.0.2", json.dumps(AC.Result("error", "catt: 192.0.2.10 refused").for_model()))

    def test_every_text_is_in_both_languages(self):
        import re
        with open(AC.__file__, encoding="utf-8") as f:
            src = f.read()
        body = src[:src.index("\nEN = [")]
        en = dict(AC.EN) | dict(A.EN_PHRASES)
        for t in set(re.findall(r'"([^"\n]*[А-Яа-я][^"\n]*)"', body.split("# ---------------------------------------------------------------- the actions")[1])):
            self.assertIn(t, en)
            self.assertEqual(t.count("%s"), en[t].count("%s"), t)


if __name__ == "__main__":
    unittest.main()
