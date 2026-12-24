# SPDX-License-Identifier: MIT
"""The Android TV remote session (fling_app.ATV): Turn on / off by what the TV says once the
session is up, and a refused app link is said on the panel.
Seen on a Google TV 14 emulator: SLEEP and WAKEUP are ignored over this protocol, POWER works.
Run: python -m unittest discover -s desktop/tests"""
import logging
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_app as A  # noqa: E402
import fling_remote as R  # noqa: E402


def atv(is_on):
    keys, told = [], []
    remote = types.SimpleNamespace(is_on=is_on, send_key_command=keys.append)
    return types.SimpleNamespace(_send=lambda host, fn: fn(remote), _tell=lambda *a: told.append(a), told=told), keys


class Power(unittest.TestCase):
    def test_power_toggles_only_towards_the_state_asked_for(self):
        for is_on, want, sent in ((True, False, [26]), (False, True, [26]), (True, True, []), (False, False, [])):
            a, keys = atv(is_on)
            A.ATV.set_power(a, "192.0.2.20", want)
            self.assertEqual(keys, sent, (is_on, want))
            self.assertEqual(a.told, [("off_sent", "192.0.2.20")] if sent and not want else [])    # for the sleep timer's words

    def test_a_tv_that_says_nothing_gets_the_one_way_key(self):
        a, keys = atv(None)
        A.ATV.set_power(a, "192.0.2.20", False)
        A.ATV.set_power(a, "192.0.2.20", True)
        self.assertEqual(keys, [223, 224])

    def test_the_menu_asks_the_session_not_the_last_known_state(self):
        asked = []
        for tv_on in (None, True, False):          # what the panel last heard: not what decides
            s = types.SimpleNamespace(device={"ip": "192.0.2.20"}, ip="192.0.2.20", tv_paired=True, tv_on=tv_on,
                                      online={}, adb_ok=lambda: False,
                                      atv=types.SimpleNamespace(set_power=lambda ip, on: asked.append((ip, on))))
            rx = types.SimpleNamespace(s=s, wake_box=lambda: self.fail("Wake-on-LAN for a TV that answers"))
            self.assertTrue(R.Remote.tv_off(rx))
            self.assertTrue(R.Remote.tv_on(rx))
        self.assertEqual(asked, [("192.0.2.20", False), ("192.0.2.20", True)] * 3)


class PowerKey(unittest.TestCase):
    """The red key: by the state the TV reports; a press while it still switches is not sent."""
    def state(self, tv_on, paired=True, online=True, adb=False):
        self.sent, self.now = [], 100.0
        s = types.SimpleNamespace(
            device={"ip": "192.0.2.20"}, ip="192.0.2.20", tv_paired=paired, tv_on=tv_on, bt_connected=False,
            online={"192.0.2.20": online}, adb_ok=lambda: adb, _power_at=None, POWER_HOLD=A.State.POWER_HOLD,
            atv=types.SimpleNamespace(retrying=lambda ip: False), _adb_power=lambda ip: self.sent.append("adb"),
            _tv_key=lambda code: self.sent.append(code))
        s.power_key = lambda: A.State.power_key(s)
        rx = types.SimpleNamespace(tv_on=lambda: self.sent.append("on"), tv_off=lambda: self.sent.append("off"))
        for p in (mock.patch.object(A.R, "controller", lambda _: rx),
                  mock.patch.object(A.time, "monotonic", lambda: self.now)):
            p.start()
            self.addCleanup(p.stop)
        return s

    def test_by_the_reported_state(self):
        for kw, want in (({"tv_on": True}, "off"), ({"tv_on": False}, "on"), ({"tv_on": None}, 26),
                         ({"tv_on": True, "online": False}, "off"), ({"tv_on": None, "online": False}, "on"),
                         ({"tv_on": None, "online": False, "adb": True}, 26), ({"tv_on": True, "paired": False}, 26),
                         ({"tv_on": None, "paired": False, "adb": True}, "adb"),
                         ({"tv_on": None, "paired": False, "online": False, "adb": True}, "adb")):
            s = self.state(**kw)
            A.State.tv_key(s, 26)
            self.assertEqual(self.sent, [want], kw)

    def test_a_second_press_does_not_turn_it_back_on(self):
        for tv_on in (True, None):
            s = self.state(tv_on)
            A.State.tv_key(s, 26)
            first = list(self.sent)
            if tv_on:
                s.tv_on = False                              # the box says it sleeps; the TV is still lit
            for self.now in (100.2, 101.5, 102.9):
                A.State.tv_key(s, 26)
            self.assertEqual(self.sent, first)
            self.now = 103.1
            A.State.tv_key(s, 26)
            self.assertEqual(len(self.sent), 2)

    def test_other_keys_and_another_tv_are_not_held(self):
        s = self.state(True)
        A.State.tv_key(s, 26)
        A.State.tv_key(s, 24)
        s.device, s.ip = {"ip": "192.0.2.21"}, "192.0.2.21"
        A.State.tv_key(s, 26)
        self.assertEqual(self.sent, ["off", 24, "off"])


class AdbPower(unittest.TestCase):
    def test_one_command_that_goes_one_way(self):
        ran, said = [], []
        rc = types.SimpleNamespace(returncode=0, stdout="off\n", stderr="")

        def bg(work, done):
            try:
                done(work(), None)
            except Exception as e:
                done(None, e)
        s = types.SimpleNamespace(bg=bg, _ADB_POWER=A.State._ADB_POWER, _say_for=lambda ip, m: said.append(m))
        with mock.patch.object(A, "adb_cmd", lambda ip, args, timeout: ran.append(args) or rc):
            A.State._adb_power(s, "192.0.2.20")
            self.assertEqual((ran, said), ([["shell", A.State._ADB_POWER]], []))
            rc.returncode = 1
            A.State._adb_power(s, "192.0.2.20")
        self.assertEqual(said, ["Нет соединения с ТВ"])


class Refusals(unittest.TestCase):
    def test_a_refused_app_link_is_said_once_on_the_panel(self):
        said = []
        log = logging.getLogger("androidtvremote2")
        before = list(log.handlers)
        A.ATV._watch_refusals(types.SimpleNamespace(error=types.SimpleNamespace(emit=said.append)))
        try:
            log.error("Received an error from the device: %s",
                      'value: true message { remote_app_link_launch_request { app_link: "market://launch?id=x" } }')
            log.error("Received an error from the device: %s", "value: true message { remote_key_inject { } }")
            log.error("Something else: %s", "app_link")
        finally:
            for h in log.handlers[:]:
                if h not in before:
                    log.removeHandler(h)
        self.assertEqual(len(said), 1)
        self.assertEqual(A.tr(said[0]) != "", True)


if __name__ == "__main__":
    unittest.main()
