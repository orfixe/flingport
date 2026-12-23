# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The mini apps a new user finds, on every kind of TV, and the "TV tools" card.  From desktop/:
    python3 -m unittest tests.test_miniapp_start"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_PROFILE", tempfile.mkdtemp(prefix="fling-test-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PyQt6.QtWidgets import QApplication                            # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv[:1])
import fling_app as A                                               # noqa: E402
import fling_widgets as W                                           # noqa: E402
import fling_widgettv as TV                                         # noqa: E402
import fling_widgetui as U                                          # noqa: E402
from tests.test_miniapp_sleep import FakeEngine, spin               # noqa: E402

NOW, KEYS, SLEEP, TOOLS, AGENT = W.START_SET
IP = "192.0.2.10"


def tv(kind=None, model="Demo TV"):
    return {"ip": IP, "name": "Living room", "model": model, **({"kind": kind} if kind else {})}


class Set(unittest.TestCase):
    """Who gets the cards."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="fling-test-")
        self.file = os.path.join(self.root, "widgets.json")
        p = mock.patch.object(U, "engine_here", lambda: True)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(U.P, "IS_MAC", False)
        p.start()
        self.addCleanup(p.stop)

    def names(self):
        return [r["module"] for r in W.Library(self.root).records if r["enabled"]]

    def test_a_new_user_has_them_in_order_and_ready(self):
        self.assertTrue(U.first_cards(self.root, []))
        self.assertEqual(self.names(), list(W.START_SET))
        for r in W.Library(self.root).records:
            pkg = W.Package(W.read_package(W.Library(self.root).folder(r["module"])))
            self.assertEqual((r["permissions"], r["hosts"]), (pkg.permissions, []))
        self.assertFalse(U.first_cards(self.root, []))

    def test_whoever_has_a_list_keeps_it_an_empty_one_too(self):
        for rows in ([], [{"module": SLEEP, "enabled": False}]):
            W.write_json(self.file, {"v": 1, "widgets": rows})
            with open(self.file, "rb") as f:
                was = f.read()
            self.assertFalse(U.first_cards(self.root, []))
            with open(self.file, "rb") as f:
                self.assertEqual(f.read(), was)

    def test_a_list_that_could_not_be_read_is_not_a_new_user(self):
        with open(self.file, "w") as f:
            f.write("{broken")
        self.assertFalse(U.first_cards(self.root, []))
        W.Library(self.root)                                   # puts it aside
        self.assertFalse(os.path.exists(self.file))
        self.assertFalse(U.first_cards(self.root, []))

    def test_what_is_removed_stays_removed(self):
        U.first_cards(self.root, [])
        lib = W.Library(self.root)
        lib.remove(TOOLS)
        lib.update(KEYS, enabled=False)
        U.first_cards(self.root, [])
        self.assertEqual(self.names(), [NOW, SLEEP, AGENT])
        for n in (NOW, KEYS, SLEEP, AGENT):
            lib.remove(n)
        self.assertFalse(U.first_cards(self.root, []))
        self.assertEqual(self.names(), [])

    def test_without_a_web_view_nothing_is_added_and_a_later_start_looks_again(self):
        with mock.patch.object(U, "engine_here", lambda: False):
            self.assertFalse(U.first_cards(self.root, []))
        self.assertEqual(os.listdir(self.root), [])
        self.assertTrue(U.first_cards(self.root, []))

    def test_only_when_the_panel_itself_starts(self):
        for argv in (["--make-icon", "x.ico"], ["volume", "+2"], ["quit"]):
            self.assertFalse(U.first_cards(self.root, argv))
        self.assertTrue(U.first_cards(self.root, ["background"]))

    def test_a_full_disk_stops_nothing_and_leaves_no_list(self):
        with mock.patch.object(W.Library, "_put", side_effect=W.WidgetError("full")):
            self.assertFalse(U.first_cards(self.root, []))
        self.assertFalse(os.path.exists(self.file))


class Box(unittest.TestCase):
    """A box with a name that says nothing is known by its place on the HDMI cable."""

    def test_the_tv_is_asked_once(self):
        for said, box in (("4\n\n", True), ("0\n", False), ("0,4\n", False), ("\n", False)):
            TV._KIND.clear()
            self.addCleanup(TV._KIND.clear)
            s, asked = mock.Mock(device=tv(model="X1")), []
            s.adb_ok.return_value = True
            with mock.patch.object(TV.threading, "Thread", lambda target, args, daemon: mock.Mock(start=lambda: target(*args))), \
                 mock.patch.object(A, "adb_cmd", lambda *a, **k: asked.append(a) or mock.Mock(returncode=0, stdout=said)):
                TV.box(s)
                self.assertEqual((TV.box(s), len(asked), s.changed.emit.called), (box, 1, box), said)


class OwnOnly(unittest.TestCase):
    """The "tools" access goes to FlingPort's own files, not to a name."""

    def setUp(self):
        self.src = next(p for p in W.bundled() if os.path.basename(p) == TOOLS)

    def test_a_package_with_the_name_and_other_files_does_not_get_it(self):
        self.assertEqual(W.Package(W.read_package(self.src)).permissions, ["tools"])
        d = os.path.join(tempfile.mkdtemp(prefix="fling-test-"), TOOLS)
        shutil.copytree(self.src, d)
        self.assertEqual(W.Package(W.read_package(d)).permissions, ["tools"])      # the same files
        with open(os.path.join(d, TOOLS + ".js"), "a", encoding="utf-8") as f:
            f.write("\n// mine\n")
        self.assertEqual(W.Package(W.read_package(d)).permissions, [])

    def test_the_bridge_answers_only_genuine_files_a_fixed_list_and_not_too_fast(self):
        did = []

        class Link:
            def tools(self):
                return {"actions": ["screenshot", "reboot", "shell"], "online": True}

            def tool(self, action, done):
                did.append(action)
                done("no" if action == "screenshot" else None)
        rec = W.clean_record({"module": TOOLS, "permissions": ["tools"], "enabled": True})
        store = W.Store(os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "s.json"))

        def ask(api, method, args=None):
            got = []
            api.call(method, json.dumps(args or {}), lambda v, c: got.append((v, c)))
            self.assertEqual(len(got), 1)
            return got[0]
        no = W.Api(rec, store, Link(), lambda: 0.0)
        self.assertEqual(ask(no, "tools.get")[1], "denied")
        self.assertEqual(ask(no, "tools.run", {"action": "reboot"})[1], "denied")
        api = W.Api(rec, store, Link(), lambda: 0.0, own=True)
        self.assertEqual(ask(api, "tools.get")[0], {"actions": ["screenshot", "reboot"], "online": True})
        for bad in ("shell", "reboot; rm", None, ["reboot"]):
            self.assertEqual(ask(api, "tools.run", {"action": bad})[1], "bad")
        self.assertEqual(ask(api, "tools.run", {"action": "reboot", "cmd": "id"})[1], "bad")
        self.assertEqual(ask(api, "tools.run", {"action": "optimize"})[1], "unavailable")
        self.assertEqual(did, [])
        self.assertEqual(ask(api, "tools.run", {"action": "reboot"}), (None, None))
        self.assertEqual(ask(api, "tools.run", {"action": "screenshot"})[1], "failed")
        self.assertEqual(ask(api, "tools.run", {"action": "reboot"})[1], "rate")
        self.assertEqual(did, ["reboot", "screenshot"])


class Kinds(unittest.TestCase):
    """The set beside each kind of TV: which cards are there, and that each key left on them works."""

    def setUp(self):
        self.on = {"paired": False, "adb": False, "online": True}
        self.did = []
        S = A.State
        for name, value in (("refresh", lambda *a, **k: None), ("scan", lambda *a, **k: None),
                            ("tv_paired", property(lambda s: self.on["paired"])),
                            ("adb_ok", lambda s: self.on["adb"]),
                            ("tv_status", lambda s, d: self.on["online"]),
                            ("tv_key", lambda s, c, *a, **k: self.did.append(("key", c))),
                            ("adb_action", lambda s, a, *k: self.did.append(("adb", a))),
                            ("tv_screenshot", lambda s, show=True, then=None: (self.did.append(("shot",)), then(None))),
                            ("toggle_play", lambda s: self.did.append(("pause",)))):
            p = mock.patch.object(S, name, value)
            p.start()
            self.addCleanup(p.stop)
        A.T = A.Theme(APP, A.load_conf())
        self.state = A.State()
        root = tempfile.mkdtemp(prefix="fling-test-")
        W.start_set(root)
        self.lib = W.Library(root)
        self.cards = U.Cards(self.state, None, self.lib, FakeEngine(self.lib))
        self.addCleanup(self.drop)

    def drop(self):
        U.ALL.remove(self.cards)
        self.cards.close_all()
        self.cards.deleteLater()

    def look(self, device, **on):
        self.on.update(paired=False, adb=False, online=True)
        self.on.update(on)
        self.state.device = device
        self.cards.push()
        shown = [n for n in W.START_SET if self.cards.cards[n].fit]
        c = TV.can(self.state)
        keys = [k["name"] for k in self.lib.get(KEYS)["config"]["keys"] if c and TV.key_works(k["steps"], c)]
        return shown, keys if KEYS in shown else [], TV.tools(self.state)

    def test_android_tv(self):
        self.assertEqual(self.look(tv(), paired=True, adb=True),
                         (list(W.START_SET), ["YouTube", "PAUSE", "QUIET"],
                          ["screenshot", "input", "settings", "optimize", "reboot"]))
        self.assertEqual(self.look(tv(), paired=True)[2], ["input", "settings", "connect"])
        shown, keys, tools = self.look(tv())                    # found, not connected in any way
        self.assertNotIn(SLEEP, shown)
        self.assertEqual(tools, ["connect"])
        self.assertNotIn("YouTube", keys)

    def test_a_box_has_no_inputs(self):
        self.assertNotIn("input", self.look(tv(model="Mi Box S"), paired=True, adb=True)[2])
        self.assertNotIn("input", self.look(tv(model="MiTV-AFKR0"), paired=True, adb=True)[2])   # a Mi Box S by its real name

    def test_every_other_kind_has_no_dead_card_and_no_adb_tool(self):
        for kind in ("samsung", "webos", "roku", "philips", "viera", "vizio", "bravia", "vidaa", "kodi", "dlna", "miracast"):
            with self.subTest(kind):
                shown, keys, tools = self.look(tv(kind))
                self.assertIn(NOW, shown)
                self.assertEqual(KEYS in shown, bool(keys))
                self.assertEqual(TOOLS in shown, bool(tools))
                self.assertLessEqual(set(tools), {"input", "settings"})
                for t in tools:
                    code = A.R.K[t]
                    self.assertTrue(kind == "samsung" and code in A.SV.ANDROID_KEYS or kind != "samsung" and A.SV.NT.has_key(kind, code))
        self.assertEqual(self.look(tv("roku"))[2], [])
        self.assertEqual(self.look(tv("miracast"))[0], [NOW])

    def test_no_tv_one_card_says_so(self):
        self.assertEqual(self.look(None)[0], [NOW])
        self.lib.remove(NOW)
        self.assertTrue(TV.fits(self.state, self.lib.get(SLEEP), []))      # alone it says it itself

    def test_a_card_that_is_not_there_has_no_page(self):
        self.cards.show()
        self.look(tv(), paired=True, adb=True)
        self.assertTrue(all(c.view for c in self.cards.cards.values()))
        self.look(tv("miracast"))
        self.assertEqual([n for n, c in self.cards.cards.items() if c.view], [NOW])
        self.assertTrue(self.cards.cards[TOOLS].isHidden())
        self.look(tv(), paired=True, adb=True)
        self.assertTrue(self.cards.cards[TOOLS].view)

    def test_closed_no_page_is_started(self):
        from PyQt6.QtWidgets import QWidget
        window = self.window = QWidget()                                     # the second window, not shown
        self.cards.setParent(window)
        self.addCleanup(self.cards.setParent, None)
        self.cards.stop_views()
        self.look(tv(), paired=True, adb=True)
        self.assertFalse(any(c.view for c in self.cards.cards.values()))

    def ask(self, name, method, args=None):
        c = self.cards.cards[name]
        c.message(json.dumps([7, method, json.dumps(args or {})]))
        js = [j for j in c.view.js if "__flingportReply(7," in j][-1]
        value, code = json.loads("[" + js.split("__flingportReply(7,", 1)[1].rsplit(")", 1)[0] + "]")
        return json.loads(value) if value else value, code

    def test_the_tools_do_what_flingport_does(self):
        self.cards.show()
        self.look(tv(), paired=True, adb=True)
        for action, want in (("screenshot", ("shot",)), ("input", ("key", A.R.K["input"])),
                             ("settings", ("adb", "settings")), ("reboot", ("adb", "reboot"))):
            self.did.clear()
            self.cards.cards[TOOLS].api.tool_calls = W.Rate(9, time.monotonic)
            self.assertIsNone(self.ask(TOOLS, "tools.run", {"action": action})[1], action)
            self.assertEqual(self.did, [want])
        self.look(tv(), paired=True)
        self.did.clear()
        self.assertEqual(self.ask(TOOLS, "tools.run", {"action": "reboot"})[1], "unavailable")
        self.assertIsNone(self.ask(TOOLS, "tools.run", {"action": "settings"})[1])
        self.assertEqual(self.did, [("key", A.R.K["settings"])])

    def test_youtube_opens_as_an_app_on_a_paired_tv(self):
        got = []
        self.cards.show()
        self.look(tv(), paired=True)
        with mock.patch.object(A.R.controller(self.state), "launch", lambda a, *k: got.append(a)):
            self.assertIsNone(self.ask(KEYS, "launch", {"url": "https://www.youtube.com/"})[1])
        self.assertEqual([a["name"] for a in got], ["YouTube"])

    def test_a_chromecast_can_pause_what_is_cast_and_nothing_else(self):
        self.cards.show()
        with mock.patch.object(A.State, "device_kind", lambda s, d: "chromecast"):
            shown, keys, tools = self.look(tv(model="Chromecast"))
            self.assertEqual(tools, [])
            self.assertNotIn(SLEEP, shown)
            self.assertNotIn("PAUSE", keys)
            with mock.patch.object(A.State, "has_media", True):
                self.assertIn("PAUSE", self.look(tv(model="Chromecast"))[1])
                self.assertIsNone(self.ask(KEYS, "key", {"key": "PLAY_PAUSE"})[1])
                self.assertEqual(self.ask(KEYS, "key", {"key": "HOME"})[1], "unavailable")
        self.assertEqual(self.did, [("pause",)])

    def test_the_first_set_is_not_put_under_the_small_remote(self):
        self.cards.panel = mock.Mock(_side="off", slot_hosts=None)
        self.look(tv(), paired=True)
        self.assertFalse(self.cards._side_shown())
        self.lib.update(NOW, height=200)                       # a list of their own now
        self.assertTrue(self.cards._side_shown())
        self.cards.panel = None


if __name__ == "__main__":
    unittest.main()
