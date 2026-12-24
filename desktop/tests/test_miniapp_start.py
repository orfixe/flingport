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
from tests.test_miniapp_sleep import FakeEngine, as_pages, spin               # noqa: E402

NOW, KEYS, SLEEP = W.START_SET
TOOLS, AGENT, DIM = "MMM-FlingPortTools", W.AGENT_CARD, W.DIM_CARD
CARDS = (*W.START_SET, TOOLS)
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

    def test_a_list_an_old_flingport_left_empty_is_filled_once(self):
        """0.13.6 wrote its empty list at the first start; nobody had emptied it."""
        def old(data, when=W.RELEASED_100 - 86400):
            with open(self.file, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.utime(self.file, (when, when))
        old({"v": 1, "widgets": []})
        self.assertTrue(U.first_cards(self.root, []))
        self.assertEqual(self.names(), list(W.START_SET))
        lib = W.Library(self.root)
        for n in W.START_SET:                                  # now the person empties it
            lib.remove(n)
        os.utime(self.file, (1, 1))                            # a restored backup, a wrong clock
        self.assertFalse(U.first_cards(self.root, []))
        self.assertEqual(self.names(), [])
        for data, when in (({"v": 1, "widgets": []}, W.RELEASED_100 + 60),          # emptied in 1.0.0, which left no mark
                           ({"v": 1, "widgets": [{"module": SLEEP, "enabled": False}]}, 1), ({"v": 1, "widgets": {}}, 1), ({"v": 1}, 1)):
            old(data, when)
            self.assertFalse(U.first_cards(self.root, []), data)
            if os.path.exists(self.file + ".bad"):
                os.remove(self.file + ".bad")

    def test_a_list_that_is_no_list_is_put_aside_not_written_over(self):
        for text in ('{"v": 1, "widgets": {"a": 1}}', '{"v": 1}', "[]"):
            with open(self.file, "w") as f:
                f.write(text)
            lib = W.Library(self.root)
            self.assertTrue(lib.damaged)
            with open(self.file + ".bad") as f:
                self.assertEqual(f.read(), text)
            self.assertFalse(U.first_cards(self.root, []))
            os.remove(self.file + ".bad")

    def test_a_list_another_program_holds_is_not_lost(self):
        U.first_cards(self.root, [])
        with open(self.file, "rb") as f:
            was = f.read()
        with mock.patch.object(W.CF, "read_held", side_effect=PermissionError(13, "held")):
            lib = W.Library(self.root)
        self.assertTrue(lib.damaged)
        lib.save()
        with open(self.file + ".bad", "rb") as f:
            self.assertEqual(f.read(), was)

    def test_a_card_whose_files_are_gone_gets_them_again(self):
        U.first_cards(self.root, [])
        W.Library(self.root).update(KEYS, config={"keys": [{"name": "Mine", "steps": [{"key": "HOME"}]}]})
        shutil.rmtree(W.Library(self.root).folder(KEYS))
        lib = W.Library(self.root)
        self.assertEqual(lib.get(KEYS)["config"]["keys"][0]["name"], "Mine")
        self.assertTrue(os.path.isfile(os.path.join(lib.folder(KEYS), KEYS + ".js")))

    def test_the_first_set_can_be_asked_for_again(self):
        U.first_cards(self.root, [])
        lib = W.Library(self.root)
        mine = {"keys": [{"name": "Mine", "steps": [{"key": "HOME"}]}]}
        lib.update(KEYS, config=mine, enabled=False)
        lib.remove(NOW)
        src = next(p for p in W.bundled() if os.path.basename(p) == TOOLS)
        lib.install(W.Package(W.read_package(src)), ["tools"], [])
        W.restore_start(lib)
        self.assertEqual(self.names(), [*W.START_SET, TOOLS])
        self.assertEqual(W.Library(self.root).get(KEYS)["config"], mine)

    def test_the_set_of_100_keeps_its_cards_and_dimming_gets_its_own(self):
        """1.0.0 dimmed the picture from the Fling Agent card."""
        for start in (True, False):
            root = tempfile.mkdtemp(prefix="fling-test-")
            lib = W.Library(root)
            for n in (NOW, AGENT, TOOLS):
                pkg = W.Package(W.read_package(next(p for p in W.bundled() if os.path.basename(p) == n)))
                lib.install(pkg, pkg.permissions, [])
            js = os.path.join(lib.folder(AGENT), AGENT + ".js")
            with open(js, "a", encoding="utf-8") as f:
                f.write("\n// flingport.agent.dim(level)\n")               # as the card of 1.0.0 did
            W.write_json(os.path.join(root, "widgets.json"), {"v": 1, "widgets": lib.records, **({"start": True} if start else {})})
            got = W.Library(root)
            self.assertEqual([r["module"] for r in got.records], [NOW, AGENT, DIM, TOOLS])
            self.assertEqual((got.get(DIM)["permissions"], got.untouched), (["dim"], start))
            self.assertEqual(bool(got.get(AGENT).get("auto")), start)       # asked for by nobody: only beside a helper
            got = W.Library(root)
            got.remove(DIM)
            self.assertIsNone(W.Library(root).get(DIM))                      # once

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
        lib.remove(SLEEP)
        lib.update(KEYS, enabled=False)
        U.first_cards(self.root, [])
        self.assertEqual(self.names(), [NOW])
        for n in (NOW, KEYS):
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
        self.did, self.says = [], None
        S = A.State
        for name, value in (("refresh", lambda *a, **k: None), ("scan", lambda *a, **k: None),
                            ("tv_paired", property(lambda s: self.on["paired"])),
                            ("adb_ok", lambda s: self.on["adb"]),
                            ("tv_status", lambda s, d: self.on["online"]),
                            ("tv_key", lambda s, c, *a, **k: self.did.append(("key", c))),
                            ("adb_action", lambda s, a, then=lambda e: None: (self.did.append(("adb", a)), then(self.says))),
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
        pkg = W.Package(W.read_package(next(p for p in W.bundled() if os.path.basename(p) == TOOLS)))
        self.lib.install(pkg, pkg.permissions, [])
        as_pages(self)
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
        shown = [n for n in CARDS if self.cards.cards[n].fit]
        c = TV.can(self.state)
        keys = [k["name"] for k in self.lib.get(KEYS)["config"]["keys"] if c and TV.key_works(k["steps"], c)]
        return shown, keys if KEYS in shown else [], TV.tools(self.state)

    def test_android_tv(self):
        self.assertEqual(self.look(tv(), paired=True, adb=True),
                         (list(CARDS), ["YouTube", "PAUSE", "HOME"],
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

    def test_a_restart_the_tv_refused_is_not_called_done(self):
        self.cards.show()
        self.look(tv(), paired=True, adb=True)
        self.says = "no answer"
        self.assertEqual(self.ask(TOOLS, "tools.run", {"action": "reboot"})[1], "failed")

    def test_another_tv_chosen_meanwhile(self):
        """What was pressed for one TV doesn't go to another of the same name, nor does its late answer show there."""
        self.cards.show()
        a, b = tv(), {**tv(), "ip": "192.0.2.11"}
        self.look(a, paired=True, adb=True)
        first = self.ask(KEYS, "state")[0]["tv"]
        late = []
        with mock.patch.object(A.State, "adb_action", lambda s, what, then: late.append(then)):
            c = self.cards.cards[TOOLS]
            c.message(json.dumps([8, "tools.run", json.dumps({"action": "reboot"})]))
        self.assertFalse(any("__flingportReply(8," in j for j in c.view.js))
        self.state.device = b
        self.did.clear()
        self.assertEqual(self.ask(KEYS, "key", {"key": "PLAY_PAUSE"})[1], "switched")       # before the page heard of it
        self.assertEqual(self.did, [])
        self.cards.push()
        said = [j for j in c.view.js if "__flingportReply(8," in j]
        self.assertEqual(len(said), 1)
        self.assertIn('"switched"', said[0])
        late[0]("no answer")                                                              # the first TV, at last
        self.assertEqual(len([j for j in c.view.js if "__flingportReply(8," in j]), 1)
        now = self.ask(KEYS, "state")[0]["tv"]
        self.assertEqual(now["name"], first["name"])
        self.assertNotEqual(now["id"], first["id"])
        self.assertNotIn(b["ip"], json.dumps(now))
        self.assertIsNone(self.ask(KEYS, "key", {"key": "PLAY_PAUSE"})[1])

    def test_the_volume_is_the_one_heard_on_its_own_scale_or_none(self):
        s = self.state
        self.look(tv(), paired=True)
        with mock.patch.object(s, "tva") as tva:
            quiet = dict(active=False, direct=None, keys_only=False, asking=False, silent=False, takes=False, fresh_box=False)

            def at(**kw):
                for k, v in {**quiet, **kw}.items():
                    getattr(tva, k).side_effect, getattr(tva, k).return_value = None, v
                return TV.sound(s)
            s.status, s.volume, s.tv_volume = {}, 50, None
            self.assertIsNone(at())                                            # the 50 FlingPort starts with is nobody's
            s.tv_volume = {"level": 4, "max": 15, "muted": False}
            self.assertEqual(at(), {"level": 4, "max": 15, "muted": False, "of": None})
            self.assertIsNone(at(keys_only=True))                              # HDMI-CEC: steps, no number
            self.assertIsNone(at(silent=True))                                 # the TV behind the box is away: not the box's level
            tva.volume.return_value = {"level": 40, "max": 100, "muted": True, "tv": "Зал"}
            self.assertEqual(at(active=True), {"level": 40, "max": 100, "muted": True, "of": "Зал"})
            with mock.patch.object(A, "set_loudness") as other:                # and a level goes to that output or nowhere
                got = []
                tva.set_level.side_effect = lambda v, done, seen=None: done(False) or True
                TV.set_sound(s, 30, got.append)
                self.assertTrue(got[0])
                tva.set_level.side_effect = lambda v, done, seen=None: False
                self.assertRaises(W.ApiError, TV.set_sound, s, 30, got.append)
                for away in ({"silent": True}, {"takes": True}, {"keys_only": True}):
                    at(**away)
                    self.assertRaises(W.ApiError, TV.set_sound, s, 30, got.append)
                self.assertFalse(other.called)
                at()
                TV.set_sound(s, 30, got.append)
                other.assert_called_once_with(s, 30, 27)                       # from the 4 of 15 the card was told

    def test_a_card_that_waits_for_the_connection_is_not_called_unfit(self):
        with mock.patch.object(TV.fling_caps, "state", lambda st, op, tv=None: self.can):
            for self.can, later in (("ask", True), ("down", True), ("unknown", True), ("no", False), ("yes", False)):
                self.assertEqual(TV.not_yet(self.state, SLEEP), later, self.can)

    def test_no_volume_in_the_first_set_its_presets_and_pictures(self):
        self.assertFalse(set(W.START_SET) & set(W.VOLUME_CARDS))
        for path in W.bundled():
            name = os.path.basename(path)
            for lang in ("en", "ru"):
                text = json.dumps(W.bundled_start(path, lang).get("config", {}))
                if name not in W.VOLUME_CARDS:
                    for word in ("quiet", "volume", "MUTE", "VOLUME_"):
                        self.assertNotIn(word, text, name)

    def test_the_old_preset_gives_way_and_a_persons_own_keys_stay(self):
        own = {"keys": [{"name": "QUIET", "icon": "moon", "steps": [{"quiet": 10}]}]}
        for config, names in ((W.KEYS_100, ["YouTube", "PAUSE", "HOME"]), (own, ["QUIET"])):
            root = tempfile.mkdtemp(prefix="fling-test-")
            W.start_set(root)
            lib = W.Library(root)
            with open(os.path.join(lib.folder(KEYS), "package.json"), "r+", encoding="utf-8") as f:
                text = f.read().replace('"1.5.0"', '"1.2.0"')
                f.seek(0); f.truncate(); f.write(text)
            lib.update(KEYS, config=json.loads(json.dumps(config)))
            for _ in (0, 1):
                self.assertEqual([k["name"] for k in W.Library(root).get(KEYS)["config"]["keys"]], names)

    def test_volume_cards_are_not_offered_beside_the_panels_volume(self):
        from types import SimpleNamespace as N
        import fling_settings as S
        S.F = A
        lib = W.Library(tempfile.mkdtemp(prefix="fling-test-"))
        for name in ("MMM-FlingPortVolume", "MMM-FlingPortMute"):
            pkg = W.Package(W.read_package(next(p for p in W.bundled() if os.path.basename(p) == name)))
            lib.install(pkg, pkg.permissions, [])
        lib.update("MMM-FlingPortMute", enabled=False)
        row = [True]
        self.state.device = tv()
        page = U.WidgetsPage(self.state, N(library=lib, repeats=lambda name: row[0] and name in W.VOLUME_CARDS))
        self.addCleanup(page.deleteLater)
        names = lambda: {m for m in W.VOLUME_CARDS if any(t.accessibleName().endswith(": " + U.title_of(m)) for t in page.more.tiles)}
        self.assertFalse(names())
        self.assertIn(U.title_of("MMM-FlingPortVolume"), page.beside.text())
        self.assertFalse(page.beside.isHidden())
        self.assertEqual(len(lib.records), 2)                        # nothing is deleted
        row[0] = False                                               # the volume row was taken off the panel
        self.state.changed.emit()
        self.assertFalse(names())                                    # "Volume" is on; Mute alone is offered no more
        lib.update("MMM-FlingPortVolume", enabled=False)
        self.assertEqual(names(), {"MMM-FlingPortVolume"})
        self.assertTrue(page.beside.isHidden())
        self.assertIn("MMM-FlingPortVolStep", {os.path.basename(p) for p in U.offered(lib)})

    def test_the_pictures_in_the_settings_send_nothing_and_have_no_page(self):
        import fling_minicards as MC
        from PyQt6.QtTest import QTest
        with mock.patch.object(W.Api, "call") as call, mock.patch.object(TV, "set_sound") as sound, \
                mock.patch.object(A.State, "bg") as bg:
            for i, path in enumerate(W.bundled()):
                pic = MC.CardPicture(os.path.basename(path), {})
                self.addCleanup(pic.deleteLater)
                pic.resize(260, 120)
                pic.show()
                for x in (20, 80, 130, 180, 240):
                    QTest.mouseClick(pic, A.Qt.MouseButton.LeftButton, pos=A.QPoint(x, 70))
                self.assertTrue(pic.testAttribute(A.Qt.WidgetAttribute.WA_TransparentForMouseEvents))
                pic.hide()
        self.assertGreater(i, 15)
        for m in (call, sound, bg):
            m.assert_not_called()

    def test_a_folded_card_runs_nothing(self):
        self.cards.show()
        self.look(tv(), paired=True, adb=True)
        c = self.cards.cards[NOW]
        self.assertTrue(c.view)
        c.fold()
        self.assertTrue(c.folded())
        self.assertIsNone(c.view)
        self.cards.push()
        self.assertIsNone(c.view)
        c.fold()
        self.assertTrue(c.view)

    def test_without_a_web_view_the_keys_are_plain_buttons_and_the_reason_is_said_once(self):
        with mock.patch.object(type(self.cards), "engine_problem", lambda s: ("No engine.", "Repair", lambda: None)):
            self.cards.stop_views()
            self.cards.hide()
            self.cards.show()
            self.look(tv(), paired=True, adb=True)
            cs = self.cards.cards
            self.assertEqual([n for n in CARDS if not cs[n].say.isHidden()], [NOW])
            from PyQt6.QtWidgets import QAbstractButton
            keys = {n: [b for b in cs[n].plain.findChildren(QAbstractButton) if not b.isHidden()] for n in CARDS}
            self.assertEqual({n: len(k) for n, k in keys.items()}, {NOW: 0, KEYS: 3, SLEEP: 3, TOOLS: 4})
            self.did.clear()
            keys[KEYS][1].click()
            self.assertEqual(self.did, [("key", 85)])

    def test_youtube_opens_as_an_app_on_a_paired_tv(self):
        got = []
        self.cards.show()
        self.look(tv(), paired=True)
        with mock.patch.object(A.R.controller(self.state), "launch", lambda a, *k: got.append(a)):
            self.assertIsNone(self.ask(KEYS, "launch", {"url": "https://www.youtube.com/"})[1])
        self.assertEqual([a["name"] for a in got], ["YouTube"])

    def test_a_chromecast_can_pause_what_is_cast_and_nothing_else(self):
        self.cards.show()
        self.lib.get(KEYS).pop("auto", None)                   # the person's: the first set's own card needs two keys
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
        self.lib.untouched = True                              # (setUp added a card by hand)
        self.assertFalse(self.cards._side_shown())
        self.lib.update(NOW, height=200)                       # a list of their own now
        self.assertTrue(self.cards._side_shown())
        self.cards.panel = None


if __name__ == "__main__":
    unittest.main()
