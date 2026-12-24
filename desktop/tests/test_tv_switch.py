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
        # A worker of an earlier test's loop may still be ending when this starts (loop.close() doesn't wait
        # for it): that one going away is no leak. One that this test starts and that stays is.
        before = set(threading.enumerate())
        for _ in range(5):
            remote = A.ATV()
            work = asyncio.run_coroutine_threadsafe(self.worker(remote.loop), remote.loop)
            self.assertNotIn(work.result(5), before)          # the loop had a worker thread of its own too
            remote.close()
            self.assertTrue(remote.loop.is_closed())
            self.assertFalse(remote._thread.is_alive())
        self.assertTrue(spin(lambda: not set(threading.enumerate()) - before, 5), set(threading.enumerate()) - before)

    @staticmethod
    async def worker(loop):
        return await loop.run_in_executor(None, threading.current_thread)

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

    def test_nothing_of_the_last_tvs_slider_is_the_next_ones(self):
        for leave in (lambda s: s.select_device(dict(TV_B)), lambda s: s.forget_device(s.device)):
            s = self.state()
            s.volume, s._vol_at, s._vol_seen, s._vol_missed = 83, time.monotonic(), 80, TV_A["ip"]
            s.tva._read_at = s.tva._set_at = time.monotonic()
            leave(s)
            self.assertNotEqual(s.volume, 83)
            self.assertEqual((s._vol_seen, s._vol_missed), (None, None))
            self.assertGreater(time.monotonic() - s._vol_at, 60)      # not "heard just now": it is asked before a slider moves it
            self.assertEqual((s.tva._read_at, s.tva._set_at), (0.0, 0.0))

    def test_no_number_is_shown_before_this_tv_has_told_one(self):
        A.T = A.T or A.Theme(APP, {"theme": "dark"})
        s = self.state()
        s.volume, s._vol_at, s.status = 83, time.monotonic(), {"volume": 83, "state": "PLAYING"}
        rows = [A.VolumeRow(s), A.VolumeRow(s)]                       # the panel's and the small view's
        for r in rows:
            r.sync()
            self.assertEqual((r.num.text(), r._sent), ("83%", 83))
        s.select_device(dict(TV_B))
        s.tva._new_at -= 60                                           # it was asked, and says nothing
        for r in rows:
            r.sync()
            self.assertEqual((r.num.text(), r.icon), ("…", "spk"))
            self.assertNotEqual(r._sent, 83)
        self.assertEqual(A.ACT.level(s), (None, None))                # another program, the wheel
        s.status, s.volume, s._vol_at = {"volume": 20}, 20, time.monotonic()
        rows[0].sync()
        self.assertEqual((rows[0].num.text(), A.ACT.level(s)[0]), ("20%", 20))

    def test_a_rise_on_its_way_ends_with_the_tv(self):
        A.T = A.T or A.Theme(APP, {"theme": "dark"})
        s = self.state()
        s.volume, s._vol_at, s.status = 20, time.monotonic(), {"volume": 20}
        r = A.VolumeRow(s)
        r.sync()
        r.slider._drag = True
        r.slider.setValue(80)
        self.assertTrue(r._ramp.isActive())
        s.select_device(dict(TV_B))
        sent = []
        s.set_volume = lambda v, seen=None: sent.append(v)
        r.slider.setValue(70)                                         # the finger is still down
        r._ramp_step()
        r.slider.setValue(5)
        self.assertEqual((sent, r._ramp.isActive()), ([], False))

    def test_the_next_tvs_own_start_of_a_drag_counts(self):
        """The last TV's walk still runs when this one's slider moves: it is asked first, from this slider's level."""
        s = self.state()
        s.adb_ok = lambda: True
        sent, asked = [], []

        def adb_set(ip, v):
            sent.append((ip, v))
            time.sleep(0.4 if ip == TV_A["ip"] else 0)
            return v, 100
        with mock.patch.object(A, "adb_set_volume", adb_set), \
                mock.patch.object(A, "adb_volume", lambda ip: asked.append(ip) or (10, 100)):
            s.set_volume(30)
            self.assertTrue(spin(lambda: sent))
            s.select_device(dict(TV_B))
            s.set_volume(64, seen=60)                                 # it is at 10: 64 isn't what the hand meant
            self.assertTrue(spin(lambda: asked, 2), sent)
            spin(lambda: False, 0.4)
        self.assertEqual((sent, asked), ([(TV_A["ip"], 30)], [TV_B["ip"]]))

    def test_there_and_back_the_first_walk_is_an_old_one(self):
        s = self.state()
        s.adb_ok = lambda: True
        sent = []

        def adb_set(ip, v):
            sent.append((ip, v))
            time.sleep(0.4)
            return v, 100
        with mock.patch.object(A, "adb_set_volume", adb_set):
            s.set_volume(30)
            self.assertTrue(spin(lambda: sent))
            s.set_volume(35)                                          # waits for the walk
            spin(lambda: False, 0.25)
            s.select_device(dict(TV_B))
            s.select_device(dict(TV_A))
            spin(lambda: False, 0.8)
        self.assertEqual(sent, [(TV_A["ip"], 30)])

    def test_a_click_after_there_and_back_reads_the_level(self):
        s = self.state()
        n, got = A.ACT.nudge(A, s), []
        s.set_volume = got.append
        with mock.patch.object(A.CAST, "available", True), mock.patch.object(A.CAST, "info", lambda ip: {"volume": 12}):
            n.add(5)
            self.assertTrue(spin(lambda: got))
            s.select_device(dict(TV_B))
            s.select_device(dict(TV_A))
            n.add(5)
            self.assertTrue(spin(lambda: len(got) > 1))
        self.assertEqual(got, [17, 17])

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
        on = [0]                                             # the agent keeps the level and tells it when asked
        lk = types.SimpleNamespace(has=lambda f: True, dim=lambda level=None: on.append(level) or level if level is not None else on[-1])
        with mock.patch.object(A.AG, "link_for", lambda *a: lk):
            rx.set_dim(40)
            self.assertTrue(spin(lambda: rx.dim_level == 40, 3))
        s.select_device(dict(TV_B))
        self.assertEqual(rx.dim_level, 0)


class ScenesAndTimer(Base):
    def rx(self, s):
        rx = R.controller(s)
        self.did = []
        rx.tv_off = lambda sure=False: self.did.append(("off", s.ip)) or True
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
        mine = dict(TV_A, uuid="a")
        s = self.state(device=dict(mine))
        s.devices = [dict(mine), dict(TV_B)]
        rx = self.rx(s)
        rx.set_sleep(30)
        moved = dict(mine, ip="192.0.2.77")
        with mock.patch.object(A.CAST, "available", True), \
                mock.patch.object(A, "cast_scan", lambda known, **k: [moved, dict(TV_B)]), \
                mock.patch.object(SV, "miracast_sinks", lambda stop=None: []), \
                mock.patch.object(SV, "search", lambda *a: ([], "")):
            s.scan()
            self.assertTrue(spin(lambda: s.ip == "192.0.2.77"))
        self.assertIsNotNone(rx.sleep_left)
        self.assertEqual(rx.sleep_ip, "192.0.2.77")


class Forgotten(Base):
    def test_a_tv_taken_off_the_list_leaves_the_group_too(self):
        s = self.state()
        s.conf["tv_group"] = [R.GR.ref(TV_A), R.GR.ref(TV_B)]
        s.forget_device(dict(TV_B))
        self.assertEqual([d["ip"] for d in s.conf["tv_group"]], [TV_A["ip"]])
        self.assertNotIn(TV_B["ip"], [d["ip"] for d in s.devices])


class WhoseVolume(Base):
    """State.set_volume and the clicks behind it (the slider, a wheel, the hotkeys, another program): a Samsung, an LG
    and the like have a volume of their own; the Cast one is another output, on an LG with Cast built in too."""
    LG = {"ip": "192.0.2.30", "name": "LG", "kind": "webos"}

    def make(self, tv, takes=True):
        s = self.state(device=dict(tv))
        got, cast = [], []
        for name, fake in (("set_level", lambda v, done=None, seen=None: got.append(v) or takes),
                           ("change", lambda v, done=None: got.append(("by", v)) or takes)):
            p = mock.patch.object(s.tva, name, fake); p.start(); self.addCleanup(p.stop)
        s._catt = lambda args, **k: cast.append(args)
        return s, got, cast

    def test_a_level_goes_to_the_tv_not_to_cast(self):
        for kind in ("samsung", "webos", "philips", "viera", "dlna"):
            s, got, cast = self.make(dict(self.LG, kind=kind))
            s.set_volume(30)
            spin(lambda: False, 0.3)
            self.assertEqual((got, cast), ([30], []), kind)

    def test_a_refusal_is_said_and_nothing_else_is_turned(self):
        s, got, cast = self.make(self.LG, takes=False)
        s.set_volume(30)
        spin(lambda: False, 0.3)
        self.assertEqual(cast, [])
        self.assertIn("Громкость телевизора", s.last_error)

    def test_a_chromecast_keeps_its_cast_volume(self):
        s, got, cast = self.make(TV_A)
        s.set_volume(30)
        self.assertTrue(spin(lambda: cast))
        self.assertEqual((got, cast), ([], [["volume", "30"]]))

    def test_clicks_with_the_remote_down(self):
        s, got, cast = self.make(self.LG)
        with mock.patch.object(A.CAST, "available", True), mock.patch.object(A.CAST, "info", lambda ip: {"volume": 50}):
            n = A.ACT.nudge(A, s)
            n.add(5)
            n.add(5)                                     # the level is still being read
            s.tva.want = 60                              # it was 50, and the TV is on its way
            n.add(5)
            spin(lambda: False, 0.4)
        self.assertEqual((got, cast), ([("by", 5), ("by", 10), ("by", 5)], []))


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
