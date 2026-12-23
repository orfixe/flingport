# SPDX-License-Identifier: MIT
"""Choosing another TV: nothing of the last one — its session, a connect or a pairing half-way, a
volume not sent yet, a scene, the sleep timer, late answers — reaches or describes the new one.
No TV and no network: the remote session, catt and ADB are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import asyncio
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication  # noqa: E402

import fling_app as A  # noqa: E402
import fling_keys as KV  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_samsung as SV  # noqa: E402
import fling_tvaudio as TA  # noqa: E402

APP = QApplication.instance() or QApplication([])
TV_A = {"ip": "192.0.2.10", "name": "Living room", "model": "Demo A"}
TV_B = {"ip": "192.0.2.20", "name": "Bedroom", "model": "Demo B"}


class RemoteThreads(unittest.TestCase):
    def test_close_releases_threads(self):
        before = set(threading.enumerate())
        for _ in range(5):
            remote = A.ATV()
            remote.close()
            self.assertTrue(remote.loop.is_closed())
        self.assertEqual(set(threading.enumerate()), before)

class InvalidAuth(Exception):
    """By name, as fling_app tells androidtvremote2's apart."""


class FakeRemote:
    """androidtvremote2.AndroidTVRemote as ATV uses it. `how`: ok | refuse | silent."""
    def __init__(self, host, how):
        self.host, self.how = host, how
        self.is_on, self.current_app, self.volume_info = True, f"app.of.{host}", None
        self.keys, self.closed, self.cb = [], False, {}
        self.gate = asyncio.Event()

    def __getattr__(self, name):
        if name.startswith("add_") and name.endswith("_callback"):
            return lambda f: self.cb.__setitem__(name[4:-17], f)       # add_volume_info_updated_callback
        raise AttributeError(name)

    async def async_connect(self):
        if self.how == "refuse":
            await asyncio.sleep(0.05)
            raise InvalidAuth("Need to pair again")
        if self.how == "silent":
            await asyncio.sleep(30)

    async def async_generate_cert_if_missing(self):
        pass

    async def async_start_pairing(self):
        if self.how == "silent":
            await self.gate.wait()

    async def async_finish_pairing(self, pin):
        await self.gate.wait()

    def keep_reconnecting(self, invalid_auth_callback=None):
        pass

    def send_key_command(self, code):
        self.keys.append(code)

    def disconnect(self):
        self.closed = True


def spin(cond, timeout=4.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.005)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        ru = mock.patch.object(A, "LANG", "ru")       # the texts are checked as written, whatever this computer speaks
        ru.start()
        self.addCleanup(ru.stop)
        self.data = tempfile.mkdtemp(prefix="fling-test-")
        self.how, self.made = {}, []
        self.catt = []

        def make(atv, host, key):
            r = FakeRemote(host, self.how.get(host, "ok"))
            self.made.append(r)
            return r
        conf = os.path.join(self.data, "fling.json")
        self.vault = KV.Vault(os.path.join(self.data, "keys"))
        self.vault.load()
        for target, name, value in (
                (A, "DATA", self.data), (A, "CONF", conf), (A.ATV, "_make", make),
                (KV, "VAULT", self.vault), (A.KA, "neighbour_mac", lambda ip: ""),
                (KV, "new_atv", lambda name: {"cert": "Y2VydA==", "pkcs8": "a2V5"}),     # FakeRemote needs none
                (A, "catt_run", lambda args, timeout=25: self.catt.append(args) or ""),
                (A.State, "refresh", lambda s, *a, **k: None),
                (A.State, "check_online", lambda s, *a, **k: None),
                (A.P, "notify", lambda msg, *a, **k: self.told.append(msg)),
                (A.P, "adb_available", lambda *a: False)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.told = []

    def pair(self, *hosts):
        for h in hosts:
            self.vault.put("atv", {"cert": "Y2VydA==", "pkcs8": "a2V5", "paired": True}, h)

    def state(self, device=TV_A, **conf):
        A.save_conf({"devices": [dict(TV_A), dict(TV_B)], "device": device and dict(device), **conf})
        s = A.State()
        if device is None:
            s.device = None
        self.addCleanup(s.atv.close)
        self.addCleanup(s.tva._poll.stop)
        return s

    def up(self, s, host):
        self.assertTrue(spin(lambda: s.atv.connected and s.atv.host == host), f"no session with {host}")
        spin(lambda: False, 0.05)
        return self.made[-1]


class Session(Base):
    def test_a_refusal_never_unpairs_the_next_tv(self):
        self.pair(TV_A["ip"], TV_B["ip"])
        self.how[TV_A["ip"]] = "refuse"
        s = self.state()
        marked = s.atv.paired
        s.atv.paired = lambda h: marked(h) and h != TV_A["ip"]        # one try, no 12 s of retries
        s.atv._send(TV_A["ip"], lambda r: None)
        self.assertTrue(spin(lambda: self.made))
        s.atv._send(TV_B["ip"], lambda r: None)                # waits for the first TV's answer: no
        self.up(s, TV_B["ip"])
        self.assertTrue(marked(TV_B["ip"]))
        self.assertFalse(marked(TV_A["ip"]))

    def test_a_silent_tv_doesnt_hold_up_the_next(self):
        self.pair(TV_A["ip"], TV_B["ip"])
        self.how[TV_A["ip"]] = "silent"
        s = self.state()
        s.atv.connect(TV_A["ip"])
        self.assertTrue(spin(lambda: self.made))
        s.atv.key(TV_A["ip"], 19)                             # waits behind the connect
        spin(lambda: False, 0.05)
        s.select_device(dict(TV_B))
        self.assertIs(self.up(s, TV_B["ip"]).host, TV_B["ip"])
        self.assertEqual([r.host for r in self.made], [TV_A["ip"], TV_B["ip"]])     # no second try at the last TV
        self.assertIsNone(s.last_error)
        self.assertTrue(s.atv.paired(TV_A["ip"]))

    def test_an_unpaired_tv_doesnt_get_the_last_ones_events(self):
        self.pair(TV_A["ip"])
        s = self.state()
        s.atv.connect(TV_A["ip"])
        r = self.up(s, TV_A["ip"])
        self.assertEqual(s.tv_app, "app.of." + TV_A["ip"])
        s.select_device(dict(TV_B))
        s.atv.loop.call_soon_threadsafe(r.cb["volume_info"], {"level": 9, "max": 15, "muted": False})
        s.atv.loop.call_soon_threadsafe(r.cb["current_app"], "app.late")
        s.atv.loop.call_soon_threadsafe(r.cb["is_on"], False)
        spin(lambda: False, 0.15)
        self.assertEqual((s.tv_volume, s.tv_app, s.tv_on), (None, None, None))
        self.assertTrue(r.closed)

    def test_an_event_already_on_its_way_is_dropped(self):
        self.pair(TV_A["ip"])
        s = self.state()
        s.atv.connect(TV_A["ip"])
        r = self.up(s, TV_A["ip"])
        s.atv.loop.call_soon_threadsafe(r.cb["volume_info"], {"level": 9, "max": 15, "muted": False})
        time.sleep(0.1)                                       # emitted, waiting in the Qt queue
        s.select_device(dict(TV_B))
        spin(lambda: False, 0.1)
        self.assertIsNone(s.tv_volume)

    def test_back_to_the_first_tv(self):
        self.pair(TV_A["ip"], TV_B["ip"])
        s = self.state()
        s.atv.connect(TV_A["ip"])
        self.up(s, TV_A["ip"])
        s.select_device(dict(TV_B))
        s.select_device(dict(TV_A))
        self.up(s, TV_A["ip"])
        self.assertEqual(s.tv_app, "app.of." + TV_A["ip"])

    def test_voice_search_ends_with_the_tv(self):
        self.pair(TV_A["ip"])
        s = self.state()
        s.atv.connect(TV_A["ip"])
        self.up(s, TV_A["ip"])
        rec, stream = mock.Mock(), mock.Mock()
        s.atv._rec, s.atv._voice_stream, s.tv_voice = rec, stream, True
        s.select_device(dict(TV_B))
        self.assertTrue(spin(lambda: not s.tv_voice, 1))
        rec.stop.assert_called_once()


class Pairing(Base):
    def test_the_last_tvs_code_isnt_asked_for_on_the_next(self):
        self.how[TV_A["ip"]] = "silent"
        s = self.state()
        s.start_pairing()
        self.assertTrue(spin(lambda: s.tv_pairing == "starting" and self.made))
        r = self.made[0]
        s.select_device(dict(TV_B))
        s.atv.loop.call_soon_threadsafe(r.gate.set)
        spin(lambda: False, 0.15)
        self.assertEqual(s.tv_pairing, "idle")
        self.assertTrue(r.closed)

    def test_the_mark_goes_to_the_tv_whose_code_it_was(self):
        self.pair(TV_B["ip"])
        s = self.state()
        s.start_pairing()
        self.assertTrue(spin(lambda: s.tv_pairing == "pin"))
        r = self.made[0]
        s.atv.finish_pairing("A1B2C3")
        self.assertTrue(spin(lambda: s.tv_pairing == "verifying"))
        s.select_device(dict(TV_B))
        self.up(s, TV_B["ip"])
        s.atv.loop.call_soon_threadsafe(r.gate.set)            # the first TV accepts the code now
        self.assertTrue(spin(lambda: s.atv.paired(TV_A["ip"]), 1))
        self.assertEqual(s.atv.host, TV_B["ip"])


class Volume(Base):
    def test_a_level_not_sent_yet_stays_off_the_next_tv(self):
        s = self.state()
        s.set_volume(90)
        s.select_device(dict(TV_B))
        spin(lambda: False, 0.4)
        self.assertEqual([a for a in self.catt if "volume" in a], [])

    def test_the_next_tvs_level_waits_for_the_last_ones_walk(self):
        s = self.state()
        s.adb_ok = lambda: True
        sent = []

        def adb_set(ip, v):
            sent.append((ip, v))
            time.sleep(0.5 if ip == TV_A["ip"] else 0)
            return v, 100
        with mock.patch.object(A, "adb_set_volume", adb_set):
            s.set_volume(30)
            self.assertTrue(spin(lambda: sent))
            s.select_device(dict(TV_B))
            s.set_volume(40)
            self.assertTrue(spin(lambda: len(sent) > 1, 2), "the second TV's level was lost")
            self.assertEqual(sent, [(TV_A["ip"], 30), (TV_B["ip"], 40)])
            spin(lambda: not s._vol_busy, 1)

    def test_the_boxs_own_level(self):
        s = self.state()
        s.tva.box_level, s.tva.box_max, s.tva._box_at = 4, 15, time.monotonic()
        s.tva.set_box(15)
        s.select_device(dict(TV_B))
        self.assertIsNone(s.tva.box_volume())
        self.assertIsNone(s.tva.box_want)
        self.assertFalse(s.tva._box_timer.isActive())

    def test_a_late_box_level(self):
        s = self.state()

        def slow(ip, args, timeout=20):
            time.sleep(0.2)
            return types.SimpleNamespace(stdout="volume is 4 in range [0..15]", stderr="", returncode=0)
        with mock.patch.object(A, "adb_cmd", slow):
            s.tva._read_box(TV_A["ip"])
            s.select_device(dict(TV_B))
            self.assertTrue(spin(lambda: not s.tva._box_busy))
        self.assertIsNone(s.tva.box_level)


    def walked(self, s, kind, backend):
        """The TV behind the first box takes 30; meanwhile the second box is chosen and its TV asked for 60."""
        behind = {TV_A["ip"]: {"ip": "192.0.2.31", "name": "Behind A", "kind": kind},
                  TV_B["ip"]: {"ip": "192.0.2.32", "name": "Behind B", "kind": kind}}
        s.tva.tv = lambda: behind.get(s.ip)
        with mock.patch.object(TA, "backend", lambda k: backend):
            s.tva.set_level(30)
            spin(lambda: False, 0.1)
            s.select_device(dict(TV_B))
            s.tva.set_level(60)
            spin(lambda: False, 0.9)

    def test_the_tv_behind_the_last_box_keeps_its_level(self):
        sent = []

        def put(tv, conf, level):
            sent.append((tv["name"], level))
            time.sleep(0.3)
            return True
        s = self.state()
        self.walked(s, "webos", types.SimpleNamespace(can_set=True, can_read=False, set=put))
        self.assertEqual(sent, [("Behind A", 30), ("Behind B", 60)])

    def test_a_samsung_behind_the_last_box_too(self):
        s = self.state()
        steps = []
        s.tva._step = lambda t, gen=None: steps.append(t["name"])

        def refused(ip, level):
            time.sleep(0.3)
            return False
        with mock.patch.object(TA, "set_volume_direct", refused):
            self.walked(s, "samsung", None)
        self.assertEqual(steps, ["Behind B"])

    def test_waiting_volume_keys_go_with_the_box(self):
        s = self.state()
        s.tva._pending = ["KEY_VOLUP"] * 3
        s.select_device(dict(TV_B))
        self.assertEqual(s.tva._pending, [])


class Late(Base):
    def test_a_failed_dlna_play_isnt_the_next_tvs_error(self):
        tv = {"ip": "192.0.2.40", "name": "Samsung", "kind": "samsung", "dlna": "http://192.0.2.40/c"}
        s = self.state()
        with mock.patch.object(SV.SamsungRemote, "connect_to", lambda *a, **k: None):
            s.select_device(tv)

            def fail(*a):
                time.sleep(0.2)
                raise OSError("no")
            with mock.patch.object(SV, "play_url", fail):
                s.sv._dlna("http://192.0.2.1/a.mp4", "a", "video/mp4")
                s.select_device(dict(TV_B))
                spin(lambda: False, 0.4)
        self.assertIsNone(s.last_error)

    def test_each_samsung_has_its_own_retry(self):
        s = self.state()
        s.sv.samsung._tls_retry = True                        # used up by the last TV
        with mock.patch.object(SV.SamsungRemote, "connect_to", lambda *a, **k: None):
            s.select_device({"ip": "192.0.2.40", "name": "Samsung", "kind": "samsung"})
        self.assertFalse(s.sv.samsung._tls_retry)

    def test_the_connect_window_ignores_the_last_tvs_adb_answer(self):
        A.T = A.Theme(APP, {})
        s = self.state()
        w = A.SetupWindow(s)
        self.addCleanup(w.deleteLater)
        s.select_device(dict(TV_B))
        with mock.patch.object(w, "_adb_go") as go, mock.patch.object(w, "_adb_start_watch"),                 mock.patch.object(w, "_fetch_info"):
            w._adb_after(TV_A["ip"], "device", {})
            w._adb_after(TV_A["ip"], "unauthorized", {})
        go.assert_not_called()

    def test_a_tv_typed_by_address_starts_clean(self):
        A.T = A.Theme(APP, {})
        s = self.state()
        w = A.SetupWindow(s)
        self.addCleanup(w.deleteLater)
        s.tv_app, s.tv_on, s.tvm = "app.of.the.first", True, {"state": "PLAYING"}
        w._use_adb_ip("192.0.2.60")
        self.assertEqual((s.ip, s.tv_app, s.tv_on, s.tvm), ("192.0.2.60", None, None, {}))

    def test_forgetting_the_only_tv_ends_its_session(self):
        self.pair(TV_A["ip"])
        s = self.state()
        s.devices = [s.device]
        s.atv.connect(TV_A["ip"])
        r = self.up(s, TV_A["ip"])
        s.forget_device(s.device)
        self.assertTrue(spin(lambda: r.closed, 1))
        self.assertEqual((s.ip, s.tv_app, s.tv_on), (None, None, None))
        s.devices = [dict(TV_A)]                              # the next search finds it again
        s._choose()
        self.assertIsNone(s.device)

    def test_forgetting_the_chosen_tv_chooses_no_other(self):
        s = self.state()
        s.forget_device(s.device)
        self.assertIsNone(s.device)
        self.assertEqual([d["ip"] for d in s.devices], [TV_B["ip"]])
        s._choose()                                           # the end of the next search
        self.assertIsNone(s.device)
        s.select_device(s.devices[0])
        self.assertEqual(s.ip, TV_B["ip"])
        self.assertNotIn("pick_tv", s.conf)

    def test_a_new_youtube_link_replaces_the_running_one(self):
        class Api:
            def __init__(self, *a): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def pair(self, code): return True
            def store_auth_state(self): return {"demo": code[0]}
        code, runs = ["first"], []

        async def run(lounge):
            runs.append(lounge.conf["yt_lounge"]["demo"])
            await asyncio.sleep(30)
        s = self.state()
        with mock.patch.dict(sys.modules, {"pyytlounge": types.SimpleNamespace(YtLoungeApi=Api)}),                 mock.patch.object(A.Lounge, "_run", run):
            s.yt_link("123456789012")
            self.assertTrue(spin(lambda: runs == ["first"]))
            self.assertTrue(spin(lambda: s.yt_pairing == "idle"))
            s.select_device(dict(TV_B))
            code[0] = "second"
            s.yt_link("210987654321")
            self.assertTrue(spin(lambda: runs == ["first", "second"], 1))
            self.assertTrue(spin(lambda: s.yt_pairing == "idle"))
        self.assertTrue(s.yt_here)
        s.select_device(dict(TV_A))
        self.assertFalse(s.yt_here)

    def test_a_failed_cast_isnt_the_next_tvs_error(self):
        s = self.state()

        def fail(args, timeout=25):
            time.sleep(0.2)
            raise A.CattError("the first TV said no")
        with mock.patch.object(A, "catt_run", fail):
            s._catt(["stop"])
            s.select_device(dict(TV_B))
            spin(lambda: False, 0.4)
        self.assertIsNone(s.last_error)

    def test_a_cast_under_way_doesnt_block_the_next_tv(self):
        s = self.state()
        s.cast_in_flight = True
        s.select_device(dict(TV_B))
        self.assertFalse(s.cast_in_flight)

    def test_resume_position_isnt_read_off_the_next_tv(self):
        s = self.state()
        s.media._track("https://example.com/film.mp4")
        s.media._arm()
        s.select_device(dict(TV_B))
        s.media.observe({"state": "PLAYING", "content_id": "other", "elapsed": 600, "duration": 5000})
        self.assertIsNone(s.media.cur_key)

    def test_linked_youtube_is_one_tvs(self):
        s = self.state()
        s.conf["yt_lounge_tv"] = {"ip": TV_A["ip"], "name": TV_A["name"]}
        s.yt = {"video_id": "abcdefghijk", "state": "PLAYING", "elapsed": 5, "at": time.monotonic()}
        self.assertTrue(s.yt_live)
        s.select_device(dict(TV_B))
        self.assertFalse(s.yt_live)
        self.assertFalse(s.has_media)

    def test_dimming_is_per_tv(self):
        s = self.state()
        s.adb_ok = lambda: True
        rx = R.controller(s)
        lk = types.SimpleNamespace(has=lambda f: True, dim=lambda level: level)
        with mock.patch.object(A.AG, "link_for", lambda *a: lk):
            rx.set_dim(40)
            self.assertTrue(spin(lambda: rx.dim_level == 40, 1))
        s.select_device(dict(TV_B))
        self.assertEqual(rx.dim_level, 0)


class ScenesAndTimer(Base):
    def rx(self, s):
        rx = R.controller(s)
        self.did = []
        rx.tv_off = lambda: self.did.append(("off", s.ip)) or True
        s.tv_key = lambda code: self.did.append((code, s.ip))
        return rx

    def test_a_scene_stops_when_another_tv_is_chosen(self):
        s = self.state()
        rx = self.rx(s)
        rx.run_scene({"name": "Night", "steps": [{"do": "wait", "s": 1}, {"do": "off"}]})
        spin(lambda: False, 0.1)
        s.select_device(dict(TV_B))
        spin(lambda: False, 1.3)
        self.assertEqual(self.did, [])
        self.assertEqual(len([m for m in self.told if "Night" in m and ("другой" in m or "another" in m)]), 1)

    def test_a_scene_whose_tv_isnt_found_doesnt_run(self):
        s = self.state()
        self.rx(s).run_scene({"name": "Night", "tv": "Kitchen", "steps": [{"do": "off"}]})
        spin(lambda: False, 0.2)
        self.assertEqual(self.did, [])
        self.assertIn("Kitchen", s.last_error)

    def test_a_scene_switches_to_its_tv_and_runs_there(self):
        s = self.state()
        self.rx(s).run_scene({"name": "Night", "tv": TV_B["name"], "steps": [{"do": "key", "key": "home"}, {"do": "off"}]})
        self.assertTrue(spin(lambda: len(self.did) == 2))
        self.assertEqual({ip for _d, ip in self.did}, {TV_B["ip"]})

    def test_a_scene_without_a_tv(self):
        s = self.state(device=None)
        self.rx(s).run_scene({"name": "Night", "steps": [{"do": "wait", "s": 0}, {"do": "off"}]})
        s.select_device(dict(TV_B))
        spin(lambda: False, 0.6)
        self.assertEqual(self.did, [])

    def test_the_sleep_timer_needs_a_tv(self):
        s = self.state(device=None)
        rx = self.rx(s)
        rx.set_sleep(30)
        self.assertIsNone(rx.sleep_left)                      # it would turn off a TV chosen later
        self.assertTrue(s.last_error)

    def test_another_tv_cancels_the_timer(self):
        s = self.state()
        rx = self.rx(s)
        rx.set_sleep(30)
        s.select_device(dict(TV_B))
        self.assertIsNone(rx.sleep_left)

    def test_the_timer_follows_the_tv_to_a_new_address(self):
        s = self.state()
        rx = self.rx(s)
        rx.set_sleep(30)
        moved = dict(TV_A, ip="192.0.2.77")
        with mock.patch.object(A.CAST, "available", True), \
                mock.patch.object(A, "cast_scan", lambda known, **k: [moved, dict(TV_B)]), \
                mock.patch.object(SV, "miracast_sinks", lambda stop=None: []), \
                mock.patch.object(SV, "search", lambda *a: ([], "")):
            s.scan()
            self.assertTrue(spin(lambda: s.ip == "192.0.2.77"))
        self.assertIsNotNone(rx.sleep_left)
        self.assertEqual(rx.sleep_ip, "192.0.2.77")


class DamagedSettings(Base):
    def test_one_bad_scene_leaves_the_others(self):
        good = {"name": "Night", "steps": [{"do": "off"}]}
        s = self.state()
        s.conf["scenes"] = [{"name": 5, "steps": []}, {"name": "Broken", "steps": 7}, "x", good]
        rx = R.controller(s)
        ran = []
        rx.run_scene = ran.append
        self.assertEqual(rx.scenes(), [good])
        rx.run_scene_named("night")
        self.assertEqual(ran, [good])

    def test_a_bad_number_in_a_step(self):
        for st in ({"do": "key", "key": "home", "n": "x"}, {"do": "wait", "s": None}, {"do": "volume", "pct": []},
                   {"do": "sleep", "min": "soon"}):
            self.assertTrue(R.Remote.step_text(None, st))

    def test_one_bad_tv_added_by_ip_leaves_the_others(self):
        s = self.state(manual=["x", {"name": "no address"}, {"ip": "192.0.2.50", "name": "Kitchen"}])
        with mock.patch.object(A.CAST, "available", True), \
                mock.patch.object(A, "cast_scan", lambda known, **k: [dict(TV_A)]), \
                mock.patch.object(SV, "miracast_sinks", lambda stop=None: []), \
                mock.patch.object(SV, "search", lambda *a: ([], "")):
            s.devices = []
            s.scan()
            spin(lambda: len(s.devices) > 1, 2)            # the added one is on the list before the found one
        self.assertEqual({d["ip"] for d in s.devices}, {TV_A["ip"], "192.0.2.50"})


class PinField(unittest.TestCase):
    def test_only_hex(self):
        box = types.SimpleNamespace(text="", on=None)
        edit = types.SimpleNamespace(blockSignals=lambda b: None, setText=lambda t: setattr(box, "text", t))
        panel = types.SimpleNamespace(_RU_KEYS=A.Panel._RU_KEYS, pin_edit=edit,
                                      pin_ok=types.SimpleNamespace(setEnabled=lambda on: setattr(box, "on", on)))
        for typed, want in (("ß", ""), ("zя-1", "1"), ("фисвуа", "ABCDEF"), ("a1b2c3d4", "A1B2C3"), ("١٢", "")):
            box.text = typed
            A.Panel._pin_changed(panel, typed)
            self.assertEqual(box.text, want, typed)
            self.assertEqual(box.on, len(want) == 6)


if __name__ == "__main__":
    unittest.main()
