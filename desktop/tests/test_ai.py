# SPDX-License-Identifier: MIT
"""fling_ai against a stand-in for the Messages API (fake_claude): the loop, its limits, what is sent and what
each failure is called. No real model was asked anything.  Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fling_actions as AC  # noqa: E402
import fling_ai as AI  # noqa: E402
from fake_claude import KEY, THINKING, FakeClaude, call, text  # noqa: E402
from fake_ha import MemorySecrets  # noqa: E402

try:
    import anthropic  # noqa: F401
    HAS_SDK = True
except ImportError:
    HAS_SDK = False


@unittest.skipUnless(HAS_SDK, "the anthropic package is not installed")
class Base(unittest.TestCase):
    place = "anthropic"

    def setUp(self):
        p = mock.patch.object(anthropic._base_client, "INITIAL_RETRY_DELAY", 0.01)
        p.start()
        self.addCleanup(p.stop)

    def fake(self, *script, model="claude-opus-5-5", effort=True):
        f = FakeClaude(*script)
        self.addCleanup(f.close)
        p = mock.patch.dict(AI.PLACES, {k: f.url for k in AI.PLACES})       # nothing can reach the real services
        p.start()
        self.addCleanup(p.stop)
        self.saved = []
        self.set = AI.AiSettings({}, lambda c: self.saved.append(json.dumps(c)), MemorySecrets())
        self.set.store(self.place, AI.Model(model, "", effort, AI.price_of(model)), KEY)
        self.did = []
        return f

    def act(self, name, args):
        self.did.append((name, args))
        return AC.Result("done", "ok")

    def run_it(self, f, words="сделай как в кино", act=None, stopped=lambda: False):
        a = AI.Brain(self.set).run(words, act or self.act, stopped)
        self.assertEqual(f.wrong, [])
        return a

    def fails(self, f, code, **kw):
        with self.assertRaises(AI.AiError) as e:
            AI.Brain(self.set).run("сделай как в кино", kw.get("act") or self.act, kw.get("stopped") or (lambda: False))
        self.assertEqual(e.exception.code, code)
        return e.exception


class Loop(Base):
    def test_tools_then_an_answer(self):
        f = self.fake([THINKING, text("Сейчас."), call("dim", 1, percent=40), call("set_volume", 2, level=20)], [text("Готово.")])
        a = self.run_it(f)
        self.assertEqual((a.text, self.did), ("Готово.", [("dim", {"percent": 40}), ("set_volume", {"level": 20})]))
        self.assertEqual((a.usage.requests, a.usage.tokens), (2, 2100))

    def test_what_is_sent(self):
        f = self.fake([text("Не могу.")])
        self.run_it(f, "купи молоко")
        b = f.requests[0]
        self.assertEqual((b["model"], b["output_config"], b["messages"]), ("claude-opus-5-5", {"effort": "low"},
                                                                          [{"role": "user", "content": "купи молоко"}]))
        self.assertEqual({t["name"] for t in b["tools"]}, set(AC.ACTIONS))
        self.assertEqual(f.paths, ["POST /v1/messages"])

    def test_no_effort_for_a_model_without_it(self):
        f = self.fake([text("Ок")], model="claude-haiku-4-5-20251001", effort=False)
        self.run_it(f)
        self.assertNotIn("output_config", f.requests[0])

    def test_refusal_and_a_cut_off_answer_run_no_tool(self):
        for stop, code in (("refusal", "refused"), ("max_tokens", "cut_off"), ("model_context_window_exceeded", "cut_off")):
            f = self.fake((stop, [call("tv_power", on=False)]))
            self.fails(f, code)
            self.assertEqual(self.did, [])

    def test_after_a_failed_action_the_rest_is_not_done(self):
        f = self.fake([call("open_app", 1, name="Nope"), call("press_key", 2, key="ok", times=1)], [text("Нет такого.")])

        def act(name, args):
            self.did.append(name)
            return AC.Result("error", "нет такого приложения")
        self.run_it(f, act=act)
        self.assertEqual(self.did, ["open_app"])
        self.assertEqual([x["is_error"] for x in f.requests[1]["messages"][2]["content"]], [True, True])

    def test_limits(self):
        f = self.fake(*[[call("tv_status", i)] for i in range(20)])
        e = self.fails(f, "too_long")
        self.assertEqual((len(f.requests), e.usage.requests), (AI.MAX_REQUESTS,) * 2)
        with mock.patch.object(AI, "MAX_TOKENS", 1500):
            f = self.fake(*[[call("tv_status", i)] for i in range(20)])
            self.fails(f, "too_long")
            self.assertEqual(len(f.requests), 2)
        with mock.patch.object(AI, "MAX_SECONDS", 0.1):
            f = self.fake(*[[call("tv_status", i)] for i in range(20)])
            f.delay = 0.15
            self.fails(f, "too_long")
            self.assertEqual(len(f.requests), 1)
        f = self.fake([text("a " * 1000)])
        self.assertLessEqual(len(self.run_it(f, "x" * 5000).text), AI.MAX_ANSWER)
        self.assertEqual(len(f.requests[0]["messages"][0]["content"]), AI.MAX_TEXT)

    def test_a_server_that_never_ends_its_answer(self):
        def slow(*a, **kw):
            time.sleep(1.5)
        with mock.patch.object(AI, "REQUEST_TIME", 0.2):
            t = time.monotonic()
            with self.assertRaises(AI.AiError) as e:
                AI._within(0.2, slow)
        self.assertEqual(e.exception.code, "slow")
        self.assertLess(time.monotonic() - t, 1.0)

    def test_nothing_is_logged(self):
        import logging
        f = self.fake([text("Ок")])
        got = []
        h = logging.Handler()
        h.emit = got.append
        root, log = logging.getLogger(), logging.getLogger("anthropic._base_client")
        for x, n in ((root, root.level), (log, log.level)):
            self.addCleanup(x.setLevel, n)
            x.setLevel(logging.DEBUG)
        root.addHandler(h)
        self.addCleanup(root.removeHandler, h)
        self.run_it(f)
        self.assertEqual([r.name for r in got if r.name.split(".")[0] in ("anthropic", "httpx2", "httpcore2")], [])

    def test_cancel(self):
        f = self.fake([call("tv_power", on=False)])
        self.fails(f, "cancelled", stopped=lambda: bool(f.requests))             # pressed while the model thinks
        self.assertEqual((self.did, len(f.requests)), ([], 1))

    def test_addresses_and_folders_are_not_sent(self):
        f = self.fake([call("tv_status")], [text("Ок")])
        self.run_it(f, act=lambda n, a: AC.Result("error", r"TV 192.0.2.10 aa:bb:cc:dd:ee:ff C:\Users\demo name\film.mp4", {
            "title": "/home/demo/film.mp4", "tv": "TV (192.0.2.10)", "x": [r"\\nas\films\a b.mkv", "file:///C:/Users/demo/x"]}))
        sent = json.dumps(f.requests[1])
        for bad in ("192.0.2", "aa:bb", "demo name", "/home", "nas", "Users"):
            self.assertNotIn(bad, sent)


class Failures(Base):
    def test_each_has_its_name(self):
        for (answer, code) in (((401, "authentication_error"), "auth"), ((402, "billing_error"), "money"), ((403, "permission_error"), "forbidden"),
                               ((404, "not_found_error"), "model"), ((400, "invalid_request_error"), "rejected"),
                               ((400, "billing_error"), "money"),
                               ((429, "rate_limit_error"), "busy"),
                               ((429, "rate_limit_error", {"error_code": "enforced_spend_limit_reached"}), "limit"),
                               ((500, "api_error"), "down"), ((503, "x"), "down"), ((529, "overloaded_error"), "down"), ((418, "x"), "odd")):
            with self.subTest(answer=answer):
                f = self.fake(answer, answer, answer)
                e = self.fails(f, code)
                self.assertNotIn(KEY, repr(e) + str(e.__cause__) + str(e.usage))
                self.assertEqual(self.did, [])

    def test_something_else_answers(self):
        for raw in (b"<html>hotel wifi</html>", b"{}", b"[]", b"null", b'{"content": "x", "stop_reason": 5}'):
            f = self.fake([text("x")], [text("x")])
            f.raw = raw
            self.fails(f, "odd")

    def test_no_connection(self):
        f = self.fake()
        with mock.patch.dict(AI.PLACES, {"anthropic": "http://127.0.0.1:9"}):
            self.fails(f, "offline")

    def test_slow(self):
        f = self.fake([text("x")], [text("x")])
        f.delay = 1.0
        with mock.patch.object(AI, "REQUEST_TIME", 0.2):
            self.fails(f, "slow")

    def test_the_key_does_not_follow_a_redirect(self):
        other = FakeClaude([text("x")])
        self.addCleanup(other.close)
        f = self.fake([text("x")])
        f.location = other.url + "/v1/messages"
        self.fails(f, "odd")
        self.assertEqual(other.headers, [])


class Key(Base):
    def test_nothing_is_taken_from_the_environment(self):
        f = self.fake([text("Ок")])
        other = FakeClaude()
        self.addCleanup(other.close)
        env = {"ANTHROPIC_API_KEY": "sk-ant-of-another-program", "ANTHROPIC_AUTH_TOKEN": "token-of-another-program",
               "ANTHROPIC_BASE_URL": other.url, "ANTHROPIC_CUSTOM_HEADERS": "authorization: Bearer theirs\nX-Theirs: 1",
               "ANTHROPIC_PROFILE": "theirs", "ANTHROPIC_LOG": "debug"}
        with mock.patch.dict(os.environ, env):
            self.run_it(f)
            self.set.secrets.clear()
            self.fails(f, "no_key")                      # no key of ours: not theirs instead
        self.assertEqual((other.headers, len(f.headers)), ([], 1))
        self.assertEqual(f.headers[0]["Authorization"], "Bearer " + KEY)
        self.assertNotIn("X-Theirs", f.headers[0])

    def test_it_is_only_in_the_secrets(self):
        f = self.fake([text("Ок")])
        self.run_it(f)
        self.set.count(AI.Usage(1, 10, 10))
        self.assertTrue(self.saved)
        self.assertNotIn(KEY, "".join(self.saved))
        self.assertNotIn(KEY, json.dumps(f.requests))
        self.assertEqual(self.set.secrets["ai_anthropic"], KEY)
        self.set.forget()
        self.assertEqual((dict(self.set.secrets), self.set.ready), ({}, False))

    def test_a_key_is_for_its_own_place(self):
        self.fake()
        self.assertFalse(self.set.has_key("openrouter"))
        with self.assertRaises(AI.AiError) as e:
            AI.client("openrouter", self.set.key("openrouter"))
        self.assertEqual(e.exception.code, "no_key")

    def test_a_pasted_text_that_is_no_key(self):
        self.fake()
        for bad in ("ключ", "two words", "a\r\nX-Evil: 1"):
            with self.assertRaises(AI.AiError) as e:
                AI.client("anthropic", bad)
            self.assertEqual(e.exception.code, "auth")


class Choice(Base):
    def test_models(self):
        f = self.fake()
        got = AI.models("anthropic", KEY)
        self.assertEqual([(m.id, m.effort, m.price) for m in got], [
            ("claude-opus-5-5", True, (4.0, 20.0, 0.2)), ("claude-sonnet-5-5", True, (2.0, 10.0, 0.1)),
            ("claude-haiku-4-5-20251001", False, (1.0, 5.0, 0.1))])
        self.assertEqual(AI.default_model("anthropic", got).id, "claude-opus-5-5")
        f.key = "another"
        with self.assertRaises(AI.AiError) as e:
            AI.models("anthropic", KEY)
        self.assertEqual(e.exception.code, "auth")

    def test_openrouter_models(self):
        f = self.fake()
        f.list = {"data": [{"id": "demo/no-tools", "name": "No tools", "supported_parameters": ["temperature"], "pricing": {}},
                           {"id": "demo/a", "name": "Demo: A", "supported_parameters": ["tools"],
                            "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
                           {"id": "anthropic/claude-opus-5.5", "name": "Anthropic: Claude Opus 5.5", "supported_parameters": ["tools"],
                            "pricing": {"prompt": "-1", "completion": "-1"}}]}
        got = AI.models("openrouter", KEY)
        self.assertEqual([(m.id, m.name, m.price, m.effort) for m in got], [
            ("demo/a", "Demo: A", (1.0, 2.0, 1.0), False), ("anthropic/claude-opus-5.5", "Anthropic: Claude Opus 5.5", None, False)])
        self.assertEqual(AI.default_model("openrouter", got).id, "anthropic/claude-opus-5.5")

    def test_their_own_server(self):
        f = self.fake()
        f.key = None
        f.list = {"object": "list", "data": [{"id": "demo-model", "object": "model", "owned_by": "x"}]}
        self.assertEqual([m.id for m in AI.models("server", None, f.url)], ["demo-model"])
        f.list = {"object": "list", "data": [{"id": "C:\\models\\demo-Q4.gguf", "object": "model"}]}
        self.assertEqual([(m.id, m.name) for m in AI.models("server", None, f.url)], [("C:\\models\\demo-Q4.gguf", "demo-Q4.gguf")])
        f.list = {"object": "list", "data": []}
        for base, code in ((f.url, "no_models"), ("http://127.0.0.1:9", "server_off"), ("", "address"), (f.url + "/nope", "no_models")):
            with self.subTest(base), self.assertRaises(AI.AiError) as e:
                AI.models("server", None, base)
            self.assertEqual(e.exception.code, code)

    def test_a_command_on_their_own_server(self):
        f = self.fake([call("set_volume", 1, level=20)], [text("ok")], (404, "not_found_error"))
        self.set.store("server", AI.Model("demo-model"), KEY, f.url)
        self.assertEqual(AI.Brain(self.set).run("сделай как в кино", self.act).text, "ok")
        self.assertEqual((self.did, f.wrong), ([("set_volume", {"level": 20})], []))
        self.assertNotIn("cache_control", json.dumps(f.requests[0]["system"]))
        with self.assertRaises(AI.AiError) as e:                  # it has no /v1/messages
            AI.Brain(self.set).run("сделай как в кино", self.act)
        self.assertEqual(e.exception.code, "server_old")
        self.assertNotIn(KEY, self.saved[-1])
        self.set.store("server", AI.Model("demo-model"), None, f.url)
        self.assertEqual(self.set.key("server"), KEY)
        self.set.store("server", AI.Model("demo-model"), None, "http://192.0.2.7:1234")
        self.assertIsNone(self.set.key("server"))                 # another server: not the first one's key

    def test_addresses(self):
        for said, want in (("127.0.0.1:1234", "http://127.0.0.1:1234"), (" http://localhost:11434/ ", "http://localhost:11434"),
                           ("http://192.0.2.5:8080/v1", "http://192.0.2.5:8080"), ("http://192.0.2.5:8080/v1/messages", "http://192.0.2.5:8080"),
                           ("HTTPS://AI.example.com/llm/v1/", "https://ai.example.com/llm"), ("my-pc:1234", "http://my-pc:1234"),
                           ("my-pc.local:1234", "http://my-pc.local:1234"), ("http://[::1]:1234", "http://[::1]:1234"), ("100.100.1.2:1", "http://100.100.1.2:1")):
            self.assertEqual(AI.address(said), want)
        for said, code in (("", "address"), ("http://", "address"), ("ftp://127.0.0.1", "address"), ("http://a:b@127.0.0.1", "address"), ("my pc", "address"),
                           ("127.0.0.1:99999", "address"), ("http://127.0.0.1/?x=1", "address"), ("file:///c:/x", "address"),
                           ("http://ai.example.com", "open"), ("8.8.8.8:1234", "open")):
            with self.subTest(said), self.assertRaises(AI.AiError) as e:
                AI.address(said)
            self.assertEqual(e.exception.code, code)

    def test_the_test(self):
        m = AI.Model("claude-opus-5-5", effort=True)
        f = self.fake([THINKING, call("ready")])
        self.assertEqual(AI.test("anthropic", KEY, m).requests, 1)
        self.assertEqual(f.wrong, [])
        for answer, code in (([text("I can't call tools.")], "no_tools"), (("refusal", []), "refused"), ((402, "billing_error"), "money")):
            self.fake(answer)
            with self.assertRaises(AI.AiError) as e:
                AI.test("anthropic", KEY, m)
            self.assertEqual(e.exception.code, code)


class Counting(unittest.TestCase):
    def test_month_and_cost(self):
        s = AI.AiSettings({"ai": {"place": "anthropic", "model": "claude-opus-5-5", "price": [4.0, 20.0, 0.2]},
                           "ai_used": {"month": "2001-01", "commands": 9, "tokens": 9, "usd": 9}}, lambda c: None, MemorySecrets())
        self.assertEqual(s.used()["commands"], 0)
        s.count(AI.Usage(2, input=1000, output=100, cache_read=10000, cache_write=1000))
        self.assertEqual((s.used()["commands"], s.used()["tokens"]), (1, 12100))
        self.assertAlmostEqual(s.used()["usd"], 0.004 + 0.002 + 0.002 + 0.005)
        s.count(None)
        s.count(AI.Usage())
        self.assertEqual(s.used()["commands"], 1)

    def test_odd_settings(self):
        for bad in (None, 5, {}, {"place": "x", "model": "m"}, {"place": "anthropic"}, {"place": "anthropic", "model": 5}):
            self.assertFalse(AI.AiSettings({"ai": bad, "ai_used": bad}, None, MemorySecrets()).ready)


if __name__ == "__main__":
    unittest.main()
