# SPDX-License-Identifier: MIT
"""TVs with their own network remote (Samsung, LG, Roku, Philips, Panasonic): the sleep timer
and "Turn off / on" reach them, play / pause is two keys where the TV has two, a press that
waited behind a silent TV is dropped, and a stopped gateway port is really closed.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import socket
import sys
import time
import types
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import fling_app  # noqa: E402,F401  (binds fling_remote and fling_samsung)
import fling_gateway as GW  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_samsung as SV  # noqa: E402
from test_nettv import HAVE_QT, _serve, setUpModule, tearDownModule  # noqa: E402,F401  (the TV ports lead to stand-ins)

SAMSUNG = {"kind": "samsung", "ip": "192.0.2.30", "name": "TV", "mac": "aa:bb:cc:dd:ee:01"}
LG = {"kind": "webos", "ip": "192.0.2.31", "name": "LG"}


class _Now:
    """bridge.run that answers at once, on this thread."""
    def run(self, work, cb):
        cb(SV._safe(work))


def hub(device, state="ready", net=None):
    keys, said, calls = [], [], []
    sam = types.SimpleNamespace(
        state=state, key=lambda name: keys.append(name) or sam.state == "ready",
        launch=lambda aid, typ=2, meta="": calls.append(("launch", aid)) or sam.state == "ready",
        connect_to=lambda d: calls.append(("connect", d["ip"])))
    h = types.SimpleNamespace(device=device, samsung=sam, apps=[], bridge=_Now(), _pause_next=True, _msg=None,
                              _off_busy=False, _off_when_ready=None, _held=[], _asked=set(),
                              _net=lambda: net, _reconnect=lambda: calls.append(("reconnect",)),
                              _say=lambda t: said.append(t), _clear=lambda: None)
    h._app_for = lambda link: SV.Hub._app_for(h, link)
    h._hold = lambda what, value: SV.Hub._hold(h, what, value)
    h._send_held = lambda: SV.Hub._send_held(h)
    return h, keys, said, calls


class PowerOff(unittest.TestCase):
    def test_samsung_that_is_on_gets_the_power_key(self):
        h, keys, _, _ = hub(dict(SAMSUNG))
        with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            self.assertTrue(SV.Hub.power_off(h))
        self.assertEqual(keys, ["KEY_POWER"])

    def test_samsung_in_standby_is_left_asleep(self):
        h, keys, _, _ = hub(dict(SAMSUNG))
        with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": "standby"}):
            self.assertTrue(SV.Hub.power_off(h))
        self.assertEqual(keys, [])                       # its power key toggles: it would turn on

    def test_samsung_that_doesnt_answer_gets_no_key(self):
        for state in ("ready", "error"):
            h, keys, _, calls = hub(dict(SAMSUNG), state=state)
            with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: None):
                self.assertTrue(SV.Hub.power_off(h))
            self.assertEqual((keys, calls), ([], []))    # a key on a guess would turn a sleeping TV on

    def test_samsung_on_with_a_dropped_link_goes_off_once_it_is_back(self):
        h, keys, _, calls = hub(dict(SAMSUNG), state="error")
        h.state = types.SimpleNamespace(changed=types.SimpleNamespace(emit=lambda: None))
        h.power_off = lambda: SV.Hub.power_off(h)
        with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            SV.Hub.power_off(h)
            self.assertEqual((keys, calls), ([], [("connect", SAMSUNG["ip"])]))
            h.samsung.state = "ready"
            SV.Hub._on_remote(h, "ready")
            SV.Hub._on_remote(h, "ready")
        self.assertEqual(keys, ["KEY_POWER"])            # once

    def test_samsung_that_went_to_standby_while_the_link_came_back_is_left_asleep(self):
        h, keys, _, calls = hub(dict(SAMSUNG), state="error")
        h.state = types.SimpleNamespace(changed=types.SimpleNamespace(emit=lambda: None))
        h.power_off = lambda: SV.Hub.power_off(h)
        power = {"now": "on"}
        with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": power["now"]}):
            SV.Hub.power_off(h)
            power["now"] = "standby"
            h.samsung.state = "ready"
            SV.Hub._on_remote(h, "ready")
        self.assertEqual(keys, [])

    def test_two_requests_at_once_send_one_key(self):
        h, keys, _, _ = hub(dict(SAMSUNG))
        waiting = []
        h.bridge = types.SimpleNamespace(run=lambda work, cb: waiting.append((work, cb)))
        with unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            SV.Hub.power_off(h)
            SV.Hub.power_off(h)
            self.assertEqual(len(waiting), 1)
            work, cb = waiting[0]
            cb(work())
        self.assertEqual(keys, ["KEY_POWER"])

    def test_another_tv_chosen_meanwhile_gets_nothing(self):
        h, keys, _, _ = hub(dict(SAMSUNG))

        def info(ip, t=2.5):
            h.device = dict(SAMSUNG, ip="192.0.2.99")
            return {"power": "on"}
        with unittest.mock.patch.object(SV, "device_info", info):
            SV.Hub.power_off(h)
        self.assertEqual(keys, [])

    def test_lg_roku_philips_get_the_off_key(self):
        sent = []
        net = types.SimpleNamespace(key=lambda code: sent.append(code) or True, state="ready")
        h, keys, _, _ = hub(dict(LG), net=net)
        self.assertTrue(SV.Hub.power_off(h))
        self.assertEqual((sent, keys), ([223], []))

    def test_miracast_cant(self):
        h, keys, _, _ = hub({"kind": "miracast", "ip": "wfd:TV", "name": "TV"})
        self.assertFalse(SV.Hub.power_off(h))


class RemoteMenu(unittest.TestCase):
    """fling_remote.Remote.tv_off / tv_on: what the sleep timer, a scene and the "⋯" menu call."""
    def rx(self, device, ready=True, off=True, off_lately=False):
        calls, errors = [], []
        sv = types.SimpleNamespace(ready=ready, power_off=lambda: calls.append("off") or off,
                                   power_on=lambda: calls.append("on"), off_lately=lambda: off_lately)
        s = types.SimpleNamespace(device=device, ip=device["ip"], sv=sv, tv_paired=False, adb_ok=lambda: False,
                                  online={}, _set=lambda **kw: errors.append(kw.get("last_error")))
        return types.SimpleNamespace(s=s, wake_box=lambda: self.fail("a box's Wake-on-LAN for a network TV")), calls, errors

    def test_off_goes_to_the_tvs_own_remote(self):
        for d in (SAMSUNG, LG, {"kind": "roku", "ip": "192.0.2.32"}, {"kind": "philips", "ip": "192.0.2.33"},
                  {"kind": "viera", "ip": "192.0.2.34"}):
            rx, calls, errors = self.rx(dict(d))
            self.assertTrue(R.Remote.tv_off(rx), d)
            self.assertEqual((calls, errors), (["off"], []), d)

    def test_off_says_so_when_the_tv_cant(self):
        rx, calls, errors = self.rx({"kind": "miracast", "ip": "wfd:TV"}, off=False)
        self.assertFalse(R.Remote.tv_off(rx))
        self.assertEqual(len(errors), 1)

    def test_on_wakes_only_a_tv_that_isnt_answering(self):
        rx, calls, _ = self.rx(dict(SAMSUNG), ready=True)
        self.assertTrue(R.Remote.tv_on(rx))
        self.assertEqual(calls, [])
        rx, calls, _ = self.rx(dict(LG), ready=False)
        self.assertTrue(R.Remote.tv_on(rx))
        self.assertEqual(calls, ["on"])
        # a Roku's or a Philips's "ready" only says the last request was answered: it may be off since
        for kind in ("roku", "philips"):
            rx, calls, _ = self.rx({"kind": kind, "ip": "192.0.2.32"}, ready=True)
            self.assertTrue(R.Remote.tv_on(rx))
            self.assertEqual(calls, ["on"], kind)

    def test_on_acts_on_a_samsung_flingport_has_just_turned_off(self):
        # it still takes the link from its standby: "ready" is not "on" then
        rx, calls, _ = self.rx(dict(SAMSUNG), ready=True, off_lately=True)
        self.assertTrue(R.Remote.tv_on(rx))
        self.assertEqual(calls, ["on"])


class SamsungKeys(unittest.TestCase):
    def test_a_key_the_tv_hasnt_is_said(self):
        import fling_nettv as NT
        for kind, code, has in (("roku", 183, False), ("roku", 23, True), ("webos", 222, False), ("webos", 85, True),
                                ("kodi", 85, True), ("dlna", 19, False), ("philips", 222, False), ("viera", 222, False)):
            self.assertIs(NT.has_key(kind, code), has, (kind, code))
        h, sam = SV.Hub.__new__(SV.Hub), unittest.mock.Mock(state="ready")
        h.__dict__.update(samsung=sam, _msg=None, _quiet=False, _pause_next=True)
        said = []
        h._say, h._clear = (lambda t: (said.append(t), setattr(h, "_msg", SV.F.tr(t)))), lambda: setattr(h, "_msg", None)
        with unittest.mock.patch.object(SV.Hub, "device", {"kind": "samsung", "ip": "192.0.2.5"}, create=True), \
                unittest.mock.patch.object(SV.Hub, "_net", lambda s: None):
            h.key(222)
            self.assertEqual(said, [SV.NO_KEY])
            sam.key.assert_not_called()
            h.key(175)
        sam.key.assert_called_once_with("KEY_CAPTION")
        self.assertIsNone(h._msg)

    def test_the_remotes_keys_exist_on_a_samsung(self):
        import fling_remote as R
        names = [n for n in R.K if n not in ("audio", "wakeup")]      # it has no audio track key; waking is Wake-on-LAN
        self.assertEqual([n for n in names if R.K[n] not in SV.ANDROID_KEYS], [])

    def test_play_pause_is_two_keys(self):
        h, keys, _, _ = hub(dict(SAMSUNG))
        for _ in range(3):
            SV.Hub.key(h, 85)
        SV.Hub.key(h, 19)
        self.assertEqual(keys, ["KEY_PAUSE", "KEY_PLAY", "KEY_PAUSE", "KEY_UP"])

    def test_a_press_that_didnt_go_doesnt_flip_it(self):
        h, keys, _, calls = hub(dict(SAMSUNG), state="off")
        SV.Hub.key(h, 85)
        h.samsung.state = "ready"
        SV.Hub.key(h, 85)
        self.assertEqual(keys, ["KEY_PAUSE", "KEY_PAUSE"])
        self.assertEqual(calls, [("reconnect",)])

    def test_a_tile_on_a_dropped_link_connects_again(self):
        h, _, said, calls = hub(dict(SAMSUNG), state="off")
        SV.Hub.launch(h, "tizen:111299001912:2")
        self.assertEqual(calls, [("launch", "111299001912"), ("reconnect",)])
        h, _, said, calls = hub(dict(SAMSUNG))
        h._pause_next = False
        SV.Hub.launch(h, "tizen:111299001912:2")
        self.assertEqual(calls, [("launch", "111299001912")])
        self.assertTrue(h._pause_next)                   # a new app plays: the next press pauses
        SV.Hub.launch(h, "some.unknown.app")
        self.assertEqual(len(said), 1)

    def test_turning_on_doesnt_take_the_remote_from_another_tv(self):
        h, _, _, calls = hub(dict(SAMSUNG), state="off")
        later = []
        timer = types.SimpleNamespace(singleShot=lambda ms, fn: later.append(fn))
        with unittest.mock.patch.object(SV, "QTimer", timer), unittest.mock.patch.object(SV, "wake", lambda *a: True), \
                unittest.mock.patch.object(SV, "device_info", lambda ip, t=2.5: {"power": "on"}):
            SV.Hub.power_on(h)
            h.device = dict(SAMSUNG, ip="192.0.2.99")     # another Samsung is chosen before the TV answers
            later.pop(0)()
            self.assertEqual(calls, [])
            h2, _, _, calls2 = hub(dict(SAMSUNG), state="off")
            SV.Hub.power_on(h2)
            later.pop(0)()
            self.assertEqual(calls2, [("connect", SAMSUNG["ip"])])


class SamsungSoftStandby(unittest.TestCase):
    """A Samsung that tells no PowerState (UE50NU7002) answers and takes the link for a minute or
    two after it was turned off. After FlingPort's own "off" it counts as off for OFF_WINDOW_S:
    no second (toggling) power key, "turn on" acts, and the dot and the mini apps say off."""
    QUIET = {"device": {"name": "TV", "modelName": "UE50NU7002", "wifiMac": "AA:BB:CC:DD:EE:01"}}
    TELLS = {"device": {"name": "TV", "modelName": "QE55Q60", "PowerState": "on"}}

    def setUp(self):
        self.answer = self.QUIET                         # what the TV's :8001 says; None: nothing
        self.clock = 1000.0
        self.later = []                                  # [(ms, fn)]
        self.changed = []

        def http(method, url, **kw):
            if self.answer is None:
                raise OSError("no answer")
            return json.dumps(self.answer)
        for p in (unittest.mock.patch.object(SV.NT, "http", http),
                  unittest.mock.patch.object(SV.time, "monotonic", lambda: self.clock),
                  unittest.mock.patch.object(SV, "QTimer", types.SimpleNamespace(      # _later and power_on's own
                      singleShot=lambda ms, fn: self.later.append((ms, fn)))),
                  unittest.mock.patch.object(SV, "wake", lambda *a: self.woken.append(a) or True),
                  unittest.mock.patch.dict(SV.SAYS_POWER, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.woken = []

    def hub(self, state="ready"):
        h, keys, said, calls = hub(dict(SAMSUNG), state=state)
        h.state = types.SimpleNamespace(changed=types.SimpleNamespace(emit=lambda: self.changed.append(1)),
                                        device=h.device)
        h._off_sent, h._off_again, h._on_when_ready, h._quiet = {}, set(), None, True
        h.power_off = lambda: SV.Hub.power_off(h)
        h.power_on = lambda: SV.Hub.power_on(h)
        return h, keys, calls

    def run_later(self):
        todo, self.later[:] = list(self.later), []
        for _ms, fn in todo:
            fn()

    def test_the_description_says_whether_the_tv_tells_its_power(self):
        self.assertEqual(SV.device_info(SAMSUNG["ip"])["power"], "on")       # as before: no word is "on"
        self.assertIs(SV.SAYS_POWER[SAMSUNG["ip"]], False)
        self.answer = self.TELLS
        SV.device_info(SAMSUNG["ip"])
        self.assertIs(SV.SAYS_POWER[SAMSUNG["ip"]], True)

    def test_the_sleep_timer_and_a_scene_dont_guess(self):
        ip = SAMSUNG["ip"]

        def off(answer=self.QUIET):
            self.answer, said = answer, []
            h, keys, _ = self.hub()
            h._say = said.append
            self.assertTrue(SV.Hub.power_off(h, sure=True))
            self.assertEqual(said, [] if keys or answer is None else [SV.NT.DOESNT_SAY])
            return len(keys)
        with unittest.mock.patch.dict(SV._power_at, clear=True), unittest.mock.patch.dict(SV._back_at, clear=True):
            self.addCleanup(SV._silent.clear)
            self.assertEqual((off(), off(None)), (1, 0))     # it answers: off, once; silent: nothing
            SV.power_sent(ip)                                # the panel, a group, a card: any power key
            self.clock += 179
            self.assertEqual((off(), off(self.TELLS)), (0, 1))
            self.clock += 2
            self.assertEqual(off(), 1)
            SV.heard(ip, True)                               # answered all along
            self.assertEqual(off(), 1)
            SV.heard(ip, False)
            SV.heard(ip, None)
            SV.heard(ip, True)                               # silent and back
            SV.heard(ip, True)
            self.assertEqual(off(), 0)
            self.clock += 181
            self.assertEqual(off(), 1)

    def test_every_power_key_is_remembered(self):
        r = types.SimpleNamespace(tv={"ip": SAMSUNG["ip"]}, _send=lambda m: self.sends)
        with unittest.mock.patch.dict(SV._power_at, clear=True):
            for self.sends, code, known in ((False, "KEY_POWER", False), (True, "KEY_MUTE", False), (True, "KEY_POWER", True)):
                SV.SamsungRemote.key(r, code)
                self.assertEqual(SAMSUNG["ip"] in SV._power_at, known, code)

    def test_a_second_off_sends_no_second_key(self):
        h, keys, _ = self.hub()
        self.assertTrue(SV.Hub.power_off(h))
        self.assertEqual(keys, ["KEY_POWER"])
        self.assertTrue(SV.Hub.off_lately(h))
        self.assertEqual(len(self.changed), 1)           # the dot is told
        for at in (10, 60, 95, 119):                     # the TV answers "on" from its standby all this time
            self.clock = 1000.0 + at
            self.assertTrue(SV.Hub.power_off(h), at)     # the sleep timer, a scene: not "this TV can't"
            self.assertEqual(keys, ["KEY_POWER"], at)

    def test_after_the_window_an_off_is_an_off_again(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        self.clock += SV.OFF_WINDOW_S + 1
        self.assertFalse(SV.Hub.off_lately(h))
        self.later.clear()
        SV.Hub.power_off(h)                              # it answers after two minutes: somebody turned it on
        self.assertEqual(keys, ["KEY_POWER", "KEY_POWER"])

    def test_an_off_asked_in_the_window_is_sent_when_it_ends_if_the_tv_is_on_then(self):
        # the TV was turned on by its own remote meanwhile, and the sleep timer ran out
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        self.clock += 30
        SV.Hub.power_off(h)
        self.assertEqual(keys, ["KEY_POWER"])
        self.assertEqual([ms for ms, _ in self.later], [SV.OFF_WINDOW_S * 1000 + 500])
        self.clock = 1000.0 + SV.OFF_WINDOW_S + 0.5
        self.run_later()
        self.assertEqual(keys, ["KEY_POWER", "KEY_POWER"])
        self.assertTrue(SV.Hub.off_lately(h))            # and that one is remembered in its turn

    def test_the_window_ends_with_nothing_sent_when_no_off_was_asked_or_the_tv_is_silent(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        self.clock = 1000.0 + SV.OFF_WINDOW_S + 0.5
        self.run_later()
        self.assertEqual((keys, len(self.changed)), (["KEY_POWER"], 2))      # the dot is told once more
        h, keys, _ = self.hub()
        self.clock = 2000.0
        SV.Hub.power_off(h)
        SV.Hub.power_off(h)
        self.answer = None                               # really off by then
        self.clock = 2000.0 + SV.OFF_WINDOW_S + 0.5
        self.run_later()
        self.assertEqual(keys, ["KEY_POWER"])
        self.assertFalse(SV.Hub.off_lately(h))

    def test_on_with_the_link_up_sends_the_key_once(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        self.clock += 40
        SV.Hub.power_on(h)
        self.assertEqual((keys, self.woken), (["KEY_POWER"] * 2, []))
        self.assertFalse(SV.Hub.off_lately(h))           # on again: the dot follows the network
        self.run_later()                                 # the window's end changes nothing now
        self.assertEqual(keys, ["KEY_POWER"] * 2)
        SV.Hub.power_off(h)                              # and "off" works at once
        self.assertEqual(keys, ["KEY_POWER"] * 3)

    def test_on_cancels_an_off_that_waited_for_the_window_to_end(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        SV.Hub.power_off(h)
        SV.Hub.power_on(h)
        self.clock = 1000.0 + SV.OFF_WINDOW_S + 0.5
        self.run_later()
        self.assertEqual(keys, ["KEY_POWER"] * 2)        # off, on — and no late off

    def test_on_with_the_link_down_connects_first_and_sends_no_wake_packet(self):
        h, keys, calls = self.hub()
        SV.Hub.power_off(h)
        self.clock += 20
        h.samsung.state = "error"
        SV.Hub.power_on(h)
        self.assertEqual((keys, calls, self.woken), (["KEY_POWER"], [("connect", SAMSUNG["ip"])], []))
        h.samsung.state = "ready"
        SV.Hub._on_remote(h, "ready")
        SV.Hub._on_remote(h, "ready")
        self.assertEqual(keys, ["KEY_POWER"] * 2)        # once
        self.assertFalse(SV.Hub.off_lately(h))

    def test_on_while_its_ports_are_dead_waits_for_them(self):
        h, keys, calls = self.hub()
        SV.Hub.power_off(h)
        self.clock += 5
        h.samsung.state, self.answer = "error", None     # some 5 s after "off" nothing answers
        self.later.clear()
        SV.Hub.power_on(h)
        self.assertEqual((calls, self.woken, [ms for ms, _ in self.later]), ([], [], [1500]))
        self.answer = self.QUIET                         # then it is back, in standby
        self.run_later()
        self.assertEqual((calls, self.woken), ([("connect", SAMSUNG["ip"])], []))
        h.samsung.state = "ready"
        SV.Hub._on_remote(h, "ready")
        self.assertEqual(keys, ["KEY_POWER"] * 2)

    def test_on_for_a_tv_that_stays_silent_falls_back_to_the_wake_packet(self):
        h, keys, calls = self.hub()
        SV.Hub.power_off(h)
        self.clock += 100
        h.samsung.state, self.answer = "error", None     # off for good already
        self.later.clear()
        SV.Hub.power_on(h)
        for _ in range(3):
            self.assertEqual(self.woken, [])
            self.run_later()
        self.assertEqual(self.woken, [(SAMSUNG["mac"], SAMSUNG["ip"])])
        self.assertFalse(SV.Hub.off_lately(h))
        self.assertEqual(keys, ["KEY_POWER"])
        self.answer = self.QUIET                         # woken: the usual way connects, and sends no key
        self.run_later()
        h.samsung.state = "ready"
        SV.Hub._on_remote(h, "ready")
        self.assertEqual((keys, calls), (["KEY_POWER"], [("connect", SAMSUNG["ip"])]))

    def test_a_late_link_sends_no_key(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        h.samsung.state = "error"
        SV.Hub.power_on(h)
        self.clock += 21                                 # the link took longer than 20 s
        h.samsung.state = "ready"
        SV.Hub._on_remote(h, "ready")
        self.assertEqual(keys, ["KEY_POWER"])

    def test_the_power_button_in_the_window_turns_it_on_and_ends_the_window(self):
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        SV.Hub.key(h, 26)
        self.assertEqual(keys, ["KEY_POWER"] * 2)
        self.assertFalse(SV.Hub.off_lately(h))
        h, keys, calls = self.hub()
        SV.Hub.power_off(h)
        h.samsung.state = "error"
        SV.Hub.key(h, 26)                                # the link is down: the same way as "turn on"
        self.assertEqual((calls, self.woken), ([("connect", SAMSUNG["ip"])], []))

    def test_a_tv_that_tells_its_power_is_treated_as_before(self):
        self.answer = self.TELLS
        h, keys, _ = self.hub()
        SV.Hub.power_off(h)
        self.assertEqual((keys, self.later, self.changed), (["KEY_POWER"], [], []))
        self.assertFalse(SV.Hub.off_lately(h))
        self.answer = {"device": dict(self.TELLS["device"], PowerState="standby")}
        SV.Hub.power_off(h)
        self.assertEqual(keys, ["KEY_POWER"])            # it says standby: left asleep
        self.answer = self.TELLS
        SV.Hub.power_off(h)
        self.assertEqual(keys, ["KEY_POWER"] * 2)        # it says on: off at once, no window
        h.samsung.state = "error"
        SV.Hub.power_on(h)                               # the usual wake over the network
        self.assertEqual(self.woken, [(SAMSUNG["mac"], SAMSUNG["ip"])])

    def test_a_key_that_wasnt_sent_starts_no_window(self):
        h, keys, _ = self.hub()
        h.samsung.key = lambda name: False               # the socket dropped under it
        SV.Hub.power_off(h)
        self.assertFalse(SV.Hub.off_lately(h))

    def test_the_window_is_this_tvs_only(self):
        h, _, _ = self.hub()
        SV.Hub.power_off(h)
        self.assertFalse(SV.Hub.off_lately(h, "192.0.2.99"))
        h.device = dict(SAMSUNG, ip="192.0.2.99")
        self.assertFalse(SV.Hub.off_lately(h))

    def test_the_dot_and_the_mini_apps_say_off(self):
        import fling_app as F
        sv = types.SimpleNamespace(off_lately=lambda ip=None: ip == SAMSUNG["ip"])
        s = types.SimpleNamespace(online={SAMSUNG["ip"]: True, "192.0.2.99": True}, sv=sv)
        self.assertIs(F.State.tv_status(s, dict(SAMSUNG)), False)
        self.assertIs(F.State.tv_status(s, {"ip": "192.0.2.99"}), True)
        self.assertIsNone(F.State.tv_status(s, None))


class SamsungLinkBack(unittest.TestCase):
    """The TV answered all along but its remote session dropped (standby and back): the online
    check brings the remote back with the saved token, as "Try again" did by hand."""

    def _hub(self, state="off", token=True):
        h, _, _, calls = hub(dict(SAMSUNG), state=state)
        h.remote, h._quiet = h.samsung, False
        h.has_token = lambda: token
        h.asks_nothing = lambda: SV.Hub.asks_nothing(h)
        return h, calls

    def test_a_dropped_remote_reconnects_while_the_tv_answers(self):
        for st in ("off", "error"):
            h, calls = self._hub(st)
            SV.Hub.link_up(h, again=True)
            self.assertEqual(calls, [("reconnect",)], st)
            self.assertTrue(h._quiet)                    # nobody pressed anything: no error line

    def test_not_more_often_than_the_retry_interval(self):
        h, calls = self._hub()
        t = [1000.0]
        with unittest.mock.patch.object(SV.time, "monotonic", lambda: t[0]):
            SV.Hub.link_up(h, again=True)
            t[0] += SV.LINK_RETRY_S - 1
            SV.Hub.link_up(h, again=True)
            t[0] += 2
            SV.Hub.link_up(h, again=True)
        self.assertEqual(calls, [("reconnect",), ("reconnect",)])

    def test_no_token_no_retry(self):
        h, calls = self._hub(token=False)               # each try would ask "Allow?" on the TV again
        SV.Hub.link_up(h, again=True)
        self.assertEqual(calls, [])

    def test_a_live_or_refused_remote_is_left_alone(self):
        for st in ("ready", "connecting", "waiting", "denied"):
            h, calls = self._hub(st)
            SV.Hub.link_up(h, again=True)
            self.assertEqual(calls, [], st)

    def test_the_tv_coming_back_still_reconnects_at_once(self):
        h, calls = self._hub(token=False)
        h._link_try = SV.time.monotonic()               # a retry a moment ago doesn't hold it back
        SV.Hub.link_up(h)
        self.assertEqual(calls, [("reconnect",)])

    def test_has_token_reads_the_vault(self):
        tokens = {}
        h = types.SimpleNamespace(device=dict(SAMSUNG), samsung=types.SimpleNamespace(tokens=tokens))
        self.assertFalse(SV.Hub.has_token(h))
        tokens[SAMSUNG["mac"]] = "12345678"
        self.assertTrue(SV.Hub.has_token(h))
        h.device = dict(LG)
        self.assertFalse(SV.Hub.has_token(h))


@unittest.skipUnless(HAVE_QT, "PyQt6 with QtWebSockets is not installed")
class NetRemotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtCore import QCoreApplication
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.conf, self.saves = {}, []
        self.remotes = NT.make_remotes(self.conf, lambda: self.saves.append(1))
        self.servers = []

    def tearDown(self):
        for r in self.remotes.values():
            r.close()
        for s in self.servers:
            s.shutdown()
            s.server_close()

    def pump(self, until, sec=5.0):
        end = time.monotonic() + sec
        while time.monotonic() < end:
            self.app.processEvents()
            if until():
                return True
            time.sleep(0.005)
        return False

    def test_a_press_that_waited_too_long_is_dropped(self):
        r = self.remotes["roku"]
        r.tv = {"ip": "192.0.2.32", "kind": "roku"}
        ran = []
        r._q.put((r._gen, lambda: ran.append("old"), False, time.monotonic() - NT.STALE_PRESS - 1))
        r._q.put((r._gen, lambda: ran.append("hello"), False, None))       # the hello never goes stale
        r._do(lambda: ran.append("new"), ok=False)
        self.assertTrue(self.pump(lambda: len(ran) == 2), ran)
        self.assertEqual(ran, ["hello", "new"])

    def test_panasonic_play_pause_is_two_keys(self):
        srv, h = _serve(55000, {"/nrc/ddd.xml": "<root><friendlyName>Viera</friendlyName>"
                                                "<manufacturer>Panasonic</manufacturer></root>"})
        self.servers.append(srv)
        r = self.remotes["viera"]
        r.connect_to({"ip": "127.0.0.1", "kind": "viera", "name": "tv"})
        self.assertTrue(self.pump(lambda: r.state == "ready"))
        r.key(85); r.key(85); r.key(85)
        posts = lambda: [b for m, _p, b, _ in h.seen if m == "POST"]
        self.assertTrue(self.pump(lambda: len(posts()) == 3), h.seen)
        self.assertEqual(["PAUSE" in b for b in posts()], [True, False, True])
        self.assertIn("NRC_PLAY-ONOFF", posts()[1])

    def test_lg_key_is_kept_under_the_tvs_mac_too(self):
        r = self.remotes["webos"]
        r.tv = {"ip": "192.0.2.31", "kind": "webos"}
        r.state, r._plain = "connecting", True           # no socket here, so no certificate either
        r._on_message(json.dumps({"type": "registered", "id": "reg", "payload": {"client-key": "k1"}}))
        self.assertEqual(self.conf["webos_keys"], {"192.0.2.31": "k1"})
        r._on_message(json.dumps({"type": "response", "id": "net",
                                  "payload": {"wiredInfo": {"macAddress": "AA:BB:CC:DD:EE:03"}}}))
        self.assertEqual(self.conf["webos_keys"], {"192.0.2.31": "k1", "aa:bb:cc:dd:ee:03": "k1"})
        # the same TV under a new address: found by its MAC, so it doesn't ask on its screen again
        moved = {"ip": "192.0.2.77", "mac": "aa:bb:cc:dd:ee:03"}
        self.assertEqual(NT._webos_key(moved, self.conf), "k1")
        r.tv, r.state = moved, "connecting"
        r._on_message(json.dumps({"type": "registered", "id": "reg", "payload": {"client-key": "k2"}}))
        self.assertEqual(self.conf["webos_keys"]["aa:bb:cc:dd:ee:03"], "k2")
        # another address that claims the same MAC doesn't replace that TV's key
        r.tv, r.state = {"ip": "192.0.2.88", "kind": "webos"}, "connecting"
        r._on_message(json.dumps({"type": "registered", "id": "reg", "payload": {"client-key": "other"}}))
        r._on_message(json.dumps({"type": "response", "id": "net",
                                  "payload": {"wiredInfo": {"macAddress": "AA:BB:CC:DD:EE:03"}}}))
        self.assertEqual(self.conf["webos_keys"]["aa:bb:cc:dd:ee:03"], "k2")


class GatewayStop(unittest.TestCase):
    def test_a_stopped_port_is_closed_and_free(self):
        tv = socket.socket()
        tv.bind(("127.0.0.1", 0))
        tv.listen(4)
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        lp = probe.getsockname()[1]
        probe.close()
        orig, GW.is_tailnet_ip = GW.is_tailnet_ip, lambda ip: ip.startswith("127.")
        f = g = None
        try:
            f = GW.Forward(None, "127.0.0.1", lp, "127.0.0.1", tv.getsockname()[1], "ADB")
            self.assertTrue(f.start(), f.error)
            with socket.create_connection(("127.0.0.1", lp), timeout=3):
                pass
            f.stop()
            with self.assertRaises(OSError):             # nobody listens there any more
                socket.create_connection(("127.0.0.1", lp), timeout=1).close()
            g = GW.Forward(None, "127.0.0.1", lp, "127.0.0.1", tv.getsockname()[1], "ADB")
            self.assertTrue(g.start(), g.error)          # and the port can be taken again at once
        finally:
            GW.is_tailnet_ip = orig
            for x in (f, g):
                if x is not None:
                    x.stop()
            tv.close()


class Search(unittest.TestCase):
    def test_search_runs_and_gives_pairs(self):
        got = list(NT.ssdp_search(("urn:flingport-test:none:1",), timeout=0.3, mx=1))
        for text, ip in got:
            self.assertIsInstance(text, str)
            self.assertIsInstance(ip, str)

    def test_local_addresses_leave_loopback_out(self):
        for a in NT.local_ipv4():
            self.assertFalse(a.startswith(("127.", "169.254.")), a)


if __name__ == "__main__":
    unittest.main()
