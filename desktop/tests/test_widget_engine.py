# SPDX-License-Identifier: MIT
"""A hostile module in the real web views (widget_attack.py, one process per run): WebView2 on
Windows, PyQt6-WebEngine wherever it is installed. Skipped where the engine is missing.
Run: python -m unittest discover -s desktop/tests"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))


def has_webview2():
    if sys.platform != "win32":
        return False
    import fling_webview2
    return bool(fling_webview2.loader_path() and fling_webview2.version())


def has_qt():
    return importlib.util.find_spec("PyQt6.QtWebEngineCore") is not None


# what each attack may answer; anything that is not here must be "error"
FINE = {"good": ("200 ok",), "own": ("200 ",), "beacon": ("sent",), "form": ("sent",), "download": ("clicked",), "popup": ("none",),
        "frame": ("loaded", "timeout"), "frame-srcdoc": ("made",), "store": ("null",), "storage": ("null",), "cookies": ("",),
        "rtc": ("candidates 0",), "worker": ("got", "timeout")}      # "loaded" / "got": an error page, the proxy's 403
OPAQUE = {"loop-nocors", "redirect-loop", "redirect-loops", "redirect-name"}     # no-cors: a 403 looks like any answer


class Attacks:
    engine = ""

    def run_mode(self, mode):
        env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM" or self.engine == "qt"}
        r = subprocess.run([sys.executable, os.path.join(HERE, "widget_attack.py"), self.engine, mode], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=150, env=env)
        self.assertTrue(r.stdout.strip(), r.stderr[-2000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def check(self, mode):
        d = self.run_mode(mode)
        self.assertEqual(d["hits"], [], "something reached this computer")
        self.assertEqual(d["windows"], 0)
        self.assertTrue(d["other_alive"])
        steps = d["steps"]
        self.assertTrue(steps and len(steps) > 45, d)
        self.assertTrue(steps.pop("href").endswith(".invalid/index.html"))
        steps.pop("nav")
        shared = {"redirect-other", "other-widgets-host"} if mode == "proxy" else set()    # one proxy for all widgets
        for name, got in steps.items():
            ok = got.split("\n")[0] == "error" or got.startswith("refused ") or got in FINE.get(name, ()) or \
                (name == "own" and got.startswith("200 ")) or (name in OPAQUE and got == "opaque") or name in shared
            self.assertTrue(ok, f"{name}: {got}")
        self.assertEqual(steps["good"], "200 ok")            # the way that must stay open
        hosts = {n.split("/")[0] for n in d["net"]}
        self.assertEqual(hosts, {"good.example", "other.example"} if shared else {"good.example"})
        # it stayed on its page, or was stopped when it left for about:blank
        self.assertIn(d["result"], ("stayed", "crash"))

    def test_every_rule(self):
        self.check("all")

    def test_without_the_content_policy(self):
        self.check("filter")

    def test_the_proxy_alone(self):
        self.check("proxy")

    def test_a_page_that_hangs(self):
        d = self.run_mode("hang")
        self.assertEqual((d["problem"], d["other_alive"]), ("hung", True))

    def test_pages_come_back_after_the_browser_was_let_go(self):
        d = self.run_mode("again")
        self.assertEqual((d["result"], d["problem"]), (2, None))


def walk(engine):
    r = subprocess.run([sys.executable, os.path.join(HERE, "widget_keys.py"), engine], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=150)
    lines = [s for s in r.stdout.splitlines() if s.startswith('{"steps"')]
    if not lines:
        raise AssertionError((r.stdout + r.stderr)[-3000:])
    return json.loads(lines[-1])


@unittest.skipUnless(has_webview2(), "no WebView2 runtime or loader")
class KeyboardTest(unittest.TestCase):
    """widget_keys.py: Tab, Enter, Esc and a text field in the real page on the real panel."""

    def test_the_whole_way(self):
        d = walk("webview2")
        s = d["steps"]
        self.assertNotIn("error", s)
        typed = s.pop("typed")
        self.assertEqual(len(typed), 11, typed)              # 8 keys and 4 letters, one taken by Backspace
        self.assertLessEqual(set("цфыв 1"), set(typed))      # the keys' own letters are the layout's
        self.assertEqual(s, {
            "loaded": True, "into form": True, "first": "a", "ring": "solid", "enter": "a", "field": "t", "typing": True,
            "page has the keyboard": True, "hook off": True, "window": True, "sent while typing": [], "after field": "r",
            "typing after": False, "hook on": True, "slider": "6", "last": "b", "out": True, "mark gone": True,
            "back in": [True, "b"], "field again": ["t", True], "esc leaves the field": [False, True, True],
            "esc leaves the card": [True, True, ""], "into own": True, "own open": True, "own closed": [False, True, True],
            "keys": 4})
        self.assertEqual(d["sent"], [])


@unittest.skipUnless(has_webview2(), "no WebView2 runtime or loader")
class WebView2Test(Attacks, unittest.TestCase):
    engine = "webview2"


@unittest.skipUnless(has_qt(), "no PyQt6-WebEngine")
class QtWebEngineTest(Attacks, unittest.TestCase):
    engine = "qt"


if __name__ == "__main__":
    unittest.main()
