# SPDX-License-Identifier: MIT
"""Linux system-wide TV keys through the XDG GlobalShortcuts portal (fling_portalkeys), with a
fake session bus: no real D-Bus here."""
import os
import sys
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtWidgets import QMenu  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

import fling_portalkeys as PK  # noqa: E402
import fling_remote as R  # noqa: E402

F = M.F
P = F.P
TV = {"name": "Гостиная", "ip": "192.0.2.10"}


class FakeBus:
    """Synchronous stand-in for GioBus: post / timers run when the test says so."""
    instances = []

    def __init__(self, version=1, fail=None):
        self.name = ":1.42"
        self.calls, self.subs, self.timers = [], {}, []
        self.version, self.fail = version, fail or set()
        self.closed = False
        self._n = 0
        FakeBus.instances.append(self)

    def var(self, sig, value):
        return value

    def call(self, iface, method, sig, args, path=PK.PATH, dest=PK.PORTAL, timeout=5000):
        if method in self.fail:
            raise RuntimeError(f"{method} failed")
        self.calls.append((iface, method, path, args))
        if method == "Get":
            return (self.version,)
        return ()

    def subscribe(self, iface, member, path, cb):
        self._n += 1
        self.subs[self._n] = (iface, member, path, cb)
        return self._n

    def unsubscribe(self, sid):
        self.subs.pop(sid, None)

    def emit(self, iface, member, path, *params):
        for i, m, p, cb in list(self.subs.values()):
            if (i, m, p) == (iface, member, path):
                cb(params)

    def post(self, fn):
        fn()

    def timer(self, ms, fn):
        t = [ms, fn, True]
        self.timers.append(t)
        return t

    def cancel(self, t):
        t[2] = False

    def run_timers(self):
        live = [t for t in self.timers if t[2]]
        self.timers = []
        for t in live:
            t[2] = False
            t[1]()
        return len(live)

    def close(self):
        self.closed = True

    def respond(self, method, code=0, results=None):
        """The portal's answer to the last `method` request."""
        args = next(a for _i, m, _p, a in reversed(self.calls) if m == method)
        opts = args[-1]
        path = f"{PK.PATH}/request/1_42/{opts['handle_token']}"
        self.emit(PK.REQUEST, "Response", path, code, results or {})

    def method(self, name):
        return [c for c in self.calls if c[1] == name]


SESSION = "/org/freedesktop/portal/desktop/session/1_42/fling1"
COMBOS = [(7, 0x26, "up", True), (7, 0x0D, "ok", False), (0, 0xAF, "vol_up", True),
          (0, 0xB3, "play_pause", False), (7, 0x20, "play_pause", False)]


class PortalKeysTest(unittest.TestCase):
    def setUp(self):
        self.pressed, self.results = [], []
        self.bus = FakeBus()
        self.k = PK.PortalKeys(COMBOS, self.pressed.append, self.results.append,
                               describe=lambda a: "TV " + a, bus_factory=lambda: self.bus)

    def bind(self, given=None):
        self.assertTrue(self.k.start())
        self.bus.respond("CreateSession", results={"session_handle": SESSION})
        ids = [i for i, *_ in self.k.items]
        given = {i: "x" for i in ids} if given is None else given
        self.bus.respond("BindShortcuts", results={"shortcuts": [(i, {"trigger_description": t})
                                                                 for i, t in given.items()]})

    def act(self, member, sid, session=SESSION):
        self.bus.emit(PK.IFACE, member, PK.PATH, session, sid, 0, {})

    def test_keys_become_portal_triggers(self):
        self.assertEqual(PK.trigger(7, 0x26), "CTRL+ALT+SHIFT+Up")
        self.assertEqual(PK.trigger(0, 0xAF), "XF86AudioRaiseVolume")
        self.assertEqual(PK.trigger(0, 0xB1), "XF86AudioPrev")
        self.assertIsNone(PK.trigger(0, 0x99))
        ids = [i for i, *_ in self.k.items]
        self.assertEqual(ids, ["remote-up", "remote-ok", "key-vol_up", "key-play_pause", "remote-play_pause"])

    def test_session_then_binding_with_the_preferred_keys(self):
        self.bind()
        reg = self.bus.method("Register")
        self.assertEqual(reg[0][3], (P.desktop_id(), {}))
        self.assertEqual(self.bus.calls[0][1], "Register")             # before any other portal call
        cs = self.bus.method("CreateSession")[0][3][0]
        self.assertTrue(cs["handle_token"] and cs["session_handle_token"])
        session, wanted, parent, opts = self.bus.method("BindShortcuts")[0][3]
        self.assertEqual((session, parent), (SESSION, ""))
        self.assertEqual(wanted[0], ("remote-up", {"description": "TV up", "preferred_trigger": "CTRL+ALT+SHIFT+Up"}))
        self.assertEqual(dict(wanted)["key-vol_up"]["preferred_trigger"], "XF86AudioRaiseVolume")
        self.assertEqual(self.results, [[]])

    def test_keys_the_desktop_did_not_give_are_named(self):
        self.bind({"remote-up": "Ctrl+Alt+Shift+Up", "remote-ok": "", "key-vol_up": "Volume Up"})
        self.assertEqual(self.results, [["CTRL+ALT+SHIFT+Return", "XF86AudioPlay", "CTRL+ALT+SHIFT+space"]])

    def test_an_empty_answer_counts_as_given(self):
        self.k.start()
        self.bus.respond("CreateSession", results={"session_handle": SESSION})
        self.bus.respond("BindShortcuts", results={})
        self.assertEqual(self.results, [[]])

    def test_refused_or_broken(self):
        self.k.start()
        self.bus.respond("CreateSession", code=1)
        self.assertEqual(self.results, [None])
        self.assertEqual(self.bus.method("BindShortcuts"), [])
        bus = FakeBus(fail={"CreateSession"})
        res = []
        PK.PortalKeys(COMBOS, print, res.append, bus_factory=lambda: bus).start()
        self.assertEqual(res, [None])
        self.assertEqual(bus.subs, {})                                    # the request's listener is gone too

    def test_no_bus_no_keys(self):
        def broken():
            raise ImportError("gi")
        self.assertFalse(PK.PortalKeys(COMBOS, print, print, bus_factory=broken).start())
        self.assertFalse(PK.PortalKeys([], print, print, bus_factory=FakeBus).start())

    def test_presses_only_from_our_session(self):
        self.bind()
        self.act("Activated", "remote-ok")
        self.act("Deactivated", "remote-ok")
        self.act("Activated", "remote-ok", session="/other")
        self.act("Activated", "someone-else")
        self.assertEqual(self.pressed, ["ok"])
        self.assertEqual(self.bus.run_timers(), 0)                        # OK never repeats

    def test_a_held_key_repeats_until_let_go(self):
        self.bind()
        self.act("Activated", "key-vol_up")
        self.assertEqual(self.pressed, ["vol_up"])
        self.assertEqual(self.bus.timers[0][0], PK.REPEAT_FIRST_MS)
        self.bus.run_timers()
        self.bus.run_timers()
        self.assertEqual(self.pressed, ["vol_up"] * 3)
        self.act("Deactivated", "key-vol_up")
        self.assertEqual(self.bus.run_timers(), 0)
        self.assertEqual(self.pressed, ["vol_up"] * 3)

    def test_a_held_key_stops_when_another_tv_is_chosen(self):
        self.bind()
        tv = ["192.0.2.20"]
        self.k._target = lambda: tv[0]
        self.act("Activated", "key-vol_up")
        self.bus.run_timers()
        tv[0] = "192.0.2.21"
        self.assertEqual(self.bus.run_timers(), 1)
        self.assertEqual(self.bus.run_timers(), 0)
        self.assertEqual(self.pressed, ["vol_up"] * 2)

    def test_no_key_that_types_is_ever_bound(self):
        """Letters, digits, and Space, Enter, Backspace or arrows without Ctrl+Alt+Shift stay with the program one is in."""
        rc = types.SimpleNamespace(s=types.SimpleNamespace(conf=dict.fromkeys(("tv_hotkeys", "tv_media_keys", "tv_volume_keys"), True)),
                                   volume_keys_live=lambda: "all")
        with mock.patch.object(R.F.P, "IS_WIN", False):
            combos = R.Remote.hotkey_combos(rc)
        self.assertEqual(len(combos), 18)
        for i, trigger, *_ in PK.shortcuts(combos, str):
            self.assertTrue(trigger.startswith(("CTRL+ALT+SHIFT+", "XF86Audio")), trigger)

    def test_a_lost_release_never_leaves_a_key_stuck(self):
        self.bind()
        self.act("Activated", "remote-up")
        while self.bus.run_timers():
            pass
        self.assertEqual(len(self.pressed), 1 + PK.REPEAT_MAX)

    def test_stop_closes_the_session(self):
        self.bind()
        self.act("Activated", "remote-up")
        self.k.stop()
        self.assertEqual(self.bus.method("Close")[0][2], SESSION)
        self.assertEqual(self.bus.method("Close")[0][0], PK.SESSION)
        self.assertEqual(self.bus.subs, {})
        self.assertTrue(self.bus.closed)
        self.assertEqual(self.bus.run_timers(), 0)
        self.act("Activated", "remote-ok")
        self.assertEqual(self.pressed, ["up"])
        self.k.stop()                                                     # twice is harmless

    def test_stop_never_waits_for_the_portal_thread(self):
        self.bind()
        stuck = []
        self.bus.post = stuck.append                                      # its thread is busy
        t = threading.Thread(target=self.k.stop)
        t.start()
        t.join(0.5)
        self.assertFalse(t.is_alive())
        done = self.k.stop()
        self.assertFalse(done.is_set())
        stuck[0]()                                                        # the thread gets to it
        self.assertTrue(done.is_set())
        self.assertTrue(self.bus.method("Close"))
        self.assertTrue(self.bus.closed)

    def test_a_new_session_binds_after_the_old_one_let_go(self):
        old = threading.Event()
        bus = FakeBus()
        k = PK.PortalKeys(COMBOS, print, print, bus_factory=lambda: bus, after=old)
        t = threading.Thread(target=k.start)                              # _begin runs on the bus thread
        t.start()
        t.join(0.3)
        self.assertEqual(bus.method("CreateSession"), [])
        old.set()
        t.join(3)
        self.assertEqual(len(bus.method("CreateSession")), 1)

    def test_routed_actions_keep_their_ids(self):
        k = PK.PortalKeys([(0, 0xAF, "sys:vol_up", True)], print, print, bus_factory=FakeBus)
        self.assertEqual(k.items[0][:2], ("key-vol_up", "XF86AudioRaiseVolume"))
        self.assertEqual(k.items[0][3], "sys:vol_up")


class ProbeTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(PK._probe, {"state": None, "waiters": []})
        p.start()
        self.addCleanup(p.stop)

    def ask(self, factory):
        done = threading.Event()
        got = []
        PK.probe_later(lambda ok: (got.append(ok), done.set()), bus_factory=factory)
        self.assertTrue(done.wait(3))
        return got[0]

    def test_a_portal_with_global_shortcuts(self):
        self.assertIsNone(PK.known())
        bus = FakeBus(version=1)
        self.assertTrue(self.ask(lambda: bus))
        self.assertEqual(bus.method("Get")[0][3], (PK.IFACE, "version"))
        self.assertTrue(bus.closed)
        self.assertIs(PK.known(), True)
        self.assertTrue(self.ask(lambda: 1 / 0))                          # asked once, kept

    def test_no_portal_or_no_interface(self):
        self.assertFalse(self.ask(lambda: FakeBus(fail={"Get"})))
        PK._probe["state"] = None
        self.assertFalse(self.ask(lambda: FakeBus(version=0)))
        PK._probe["state"] = None
        self.assertFalse(self.ask(lambda: 1 / 0))
        self.assertIs(PK.known(), False)


class LinuxRemoteTest(M.Base):
    """fling_remote on Linux: the keys go through the portal, the menu shows them only with one."""

    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(P.RemoteKeyHook, "start", lambda self, *a, **k: None),
                  mock.patch.object(P.GlobalHotkey, "start", lambda self, *a, **k: None),
                  mock.patch.object(F.State, "refresh", lambda self, *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.panel = F.Panel(F.State())
        self.ws.append(self.panel)
        self.s = self.panel.state
        self.s.devices, self.s.device = [TV], TV
        FakeBus.instances = []
        for p in (mock.patch.object(F, "save_conf", lambda conf: None),
                  mock.patch.object(P, "IS_WIN", False), mock.patch.object(P, "IS_LINUX", True),
                  mock.patch.object(PK, "GioBus", FakeBus),
                  mock.patch.dict(PK._probe, {"state": True, "waiters": []})):
            p.start()
            self.addCleanup(p.stop)
        self.rx = F.R.controller(self.s)
        self.addCleanup(self.rx.stop_hotkeys)

    def menu_titles(self):
        m = QMenu()
        F.R.fill_more_menu(m, self.s, self.panel, "keys")
        return [a.text() for a in m.actions()]

    def test_menu_only_with_the_portal(self):
        title = F.R.tr("Клавиши громкости управляют ТВ")
        self.assertIn(title, self.menu_titles())
        PK._probe["state"] = False
        self.assertNotIn(title, self.menu_titles())
        PK._probe["state"] = None                                         # not asked yet: hidden, no error
        self.assertNotIn(title, self.menu_titles())
        self.assertFalse(F.R.hotkeys_supported())

    def test_switching_on_binds_through_the_portal(self):
        self.s.conf.pop("tv_media_keys", None)
        self.assertFalse(self.s.conf.get("tv_volume_keys"))              # off out of the box
        F.R._toggle_conf(self.s, "tv_media_keys")
        k = self.rx._hotkeys
        self.assertIsInstance(k, PK.PortalKeys)
        self.assertEqual([t for _i, t, *_ in k.items],
                         ["XF86AudioPlay", "XF86AudioNext", "XF86AudioPrev", "XF86AudioStop"])
        self.assertEqual(k.items[0][2], F.R.tr("Пульт ТВ: ") + F.R.tr("Пауза / Играть"))
        bus = FakeBus.instances[-1]
        bus.respond("CreateSession", results={"session_handle": SESSION})
        bus.respond("BindShortcuts", results={"shortcuts": [("key-play_pause", {"trigger_description": ""})]})
        QTest.qWait(50)
        self.assertIn("XF86AudioNext", self.s.last_error)
        F.R._toggle_conf(self.s, "tv_media_keys")                         # off: the session is closed
        self.assertIsNone(self.rx._hotkeys)
        self.assertTrue(bus.method("Close"))

    def test_a_press_reaches_the_tv(self):
        self.s.conf["tv_hotkeys"] = True
        self.addCleanup(self.s.conf.pop, "tv_hotkeys", None)
        with mock.patch.object(type(self.rx), "hotkey") as hk:
            self.rx.restart_hotkeys()
            bus = FakeBus.instances[-1]
            bus.respond("CreateSession", results={"session_handle": SESSION})
            bus.respond("BindShortcuts", results={})
            bus.emit(PK.IFACE, "Activated", PK.PATH, SESSION, "remote-home", 0, {})
            QTest.qWait(50)
            hk.assert_called_once_with("home")

    def test_volume_keys_keep_one_session_and_follow_the_tv(self):
        """A TV going on and off (or another TV picked) must not open a new portal session:
        the desktop may ask the person again each time. The keys are routed by the state."""
        self.s.conf["tv_volume_keys"] = True
        self.addCleanup(self.s.conf.pop, "tv_volume_keys", None)
        ready = [False]
        for p in (mock.patch.object(type(self.s), "remote_ready", property(lambda _: ready[0])),
                  mock.patch.object(F.R, "system_volume")):
            p.start()
            self.addCleanup(p.stop)
        self.s.online[TV["ip"]] = False
        self.rx.restart_hotkeys()
        k = self.rx._hotkeys
        self.assertEqual({i for i, *_ in k.items}, {"key-vol_up", "key-vol_down", "key-mute"})
        n = len(FakeBus.instances)
        for online, rr in ((True, False), (True, True), (False, False)):
            self.s.online[TV["ip"]], ready[0] = online, rr
            self.s.changed.emit()
        self.assertIs(self.rx._hotkeys, k)
        self.assertEqual(len(FakeBus.instances), n)
        self.assertEqual(k.bus.method("Close"), [])
        with mock.patch.object(F.ACT, "nudge") as nudge, mock.patch.object(F.ACT, "steps") as steps:
            self.rx.hotkey("sys:vol_up")                                  # no TV takes them: the computer's
            self.rx.hotkey("sys:mute")
            self.assertEqual([c.args for c in F.R.system_volume.call_args_list], [("vol_up",), ("mute",)])
            self.s.online[TV["ip"]] = True                                # Cast only: volume and the Cast mute
            self.rx.hotkey("sys:vol_down")
            nudge.return_value.add.assert_called_once_with(-5)
            with mock.patch.object(type(self.s), "_cast_mute") as cast:
                self.rx.hotkey("sys:mute")
                cast.assert_called_once_with()
                with mock.patch.object(F.VK, "mute_way", lambda s: ""):   # none: the computer's
                    self.rx.hotkey("sys:mute")
            self.assertEqual(F.R.system_volume.call_args_list[-1].args, ("mute",))
            ready[0] = True
            self.rx.hotkey("sys:vol_up")
            steps.return_value.add.assert_called_once_with(1)
        self.assertEqual(F.R.system_volume.call_count, 3)

    def test_refused_says_so(self):
        self.rx._portal_bound(None)
        self.assertEqual(self.s.last_error, F.R.tr("Система не дала FlingPort сочетания клавиш."))

    def test_without_the_portal_nothing_is_bound(self):
        PK._probe["state"] = False
        self.s.conf["tv_hotkeys"] = True
        self.addCleanup(self.s.conf.pop, "tv_hotkeys", None)
        self.rx.restart_hotkeys()
        self.assertIsNone(self.rx._hotkeys)
        self.assertEqual(FakeBus.instances, [])


if __name__ == "__main__":
    unittest.main()
