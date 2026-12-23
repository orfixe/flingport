# SPDX-License-Identifier: MIT
"""FlingPort in ordinary messy life: settings damaged, held, read-only or of the wrong kind, a clock that
was wrong, a helper killed in the middle of a film, an update that would cut a film off."""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as MT  # noqa: E402

import fling_conf as CF  # noqa: E402
import fling_keys as KV  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_tools as K  # noqa: E402
import fling_update as U  # noqa: E402
import fling_widgets as WI  # noqa: E402

F = MT.F
GOOD = {"device": {"ip": "192.0.2.10", "name": "Living room"}, "theme": "dark", "scenes": [{"name": "Movie"}]}


def held(path):
    """Opens `path` as an antivirus does: nobody else may. → a function that lets go."""
    import ctypes
    from ctypes import wintypes as W
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = W.HANDLE
    h = k.CreateFileW(path, 0x80000000, 0, None, 3, 0, None)
    return lambda: k.CloseHandle(W.HANDLE(h))


class Files(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.conf = os.path.join(d.name, "fling.json")
        for p in (mock.patch.object(F, "CONF", self.conf), mock.patch.object(F, "notify_send", lambda s: self.said.append(s)),
                  *(mock.patch.object(CF, k, v) for k, v in dict(note=None, _waited=False, _copied=False, _unread=False,
                                                                _failing=False, _told=False).items())):
            p.start()
            self.addCleanup(p.stop)
        self.said = []

    def write(self, raw, path=None):
        with open(path or self.conf, "wb") as f:
            f.write(raw)

    def names(self, part):
        return [n for n in os.listdir(self.dir) if part in n]


class Settings(Files):
    def started_once(self):
        self.write(json.dumps(GOOD).encode())
        self.assertEqual(F.load_conf(), GOOD)

    def test_a_damaged_file_gives_way_to_the_last_start(self):
        self.started_once()
        whole = json.dumps(GOOD).encode()
        for raw, kept in ((whole[:40], 1), (b"", 0), (b"\0" * 300, 0), (whole.replace(b", ", b" ", 1), 1), (b"[1]", 1)):
            for n in self.names(".bad-"):
                os.remove(os.path.join(self.dir, n))
            self.write(raw)
            self.assertEqual(F.load_conf(), GOOD, raw[:20])
            self.assertEqual(len(self.names(".bad-")), kept, raw[:20])
        CF.tell_note(self.said.append)
        CF.tell_note(self.said.append)
        self.assertEqual(self.said, [CF.RESTORED])           # once

    def test_deleted_means_start_over(self):
        self.started_once()
        os.remove(self.conf)
        self.assertEqual(F.load_conf(), {})

    def test_a_forgotten_key_leaves_no_copy(self):
        self.started_once()
        CF.forget_copy(self.conf)
        F.load_conf()
        self.assertEqual(self.names(".bak"), [])

    def test_notepad_unicode(self):
        self.write(json.dumps(GOOD).encode("utf-16"))
        self.assertEqual(F.load_conf(), GOOD)

    def test_values_of_the_wrong_kind_are_left_out(self):
        got = CF.sane({**GOOD, "accent": ["x"], "history": None, "bridge_port": {}, "adb_ports": "5555", "upd_checked": True,
                       "slideshow_sec": float("nan"), "unknown": [1], "device": None})
        self.assertEqual(got, {**GOOD, "unknown": [1], "device": None})
        self.assertEqual(CF.sane({"bridge_port": "47614"}), {"bridge_port": 47614})

    def test_what_is_inside_a_value_and_a_port_that_is_none(self):
        """Each of these ended the start: a port with one digit too many (the guide names "bridge_port"), and
        what a damaged list held."""
        for port in (476130, -1, 0, 65536):
            self.assertEqual(CF.sane({"bridge_port": port, "adb_port": port}), {})
        self.assertEqual(CF.sane({"bridge_port": 65535, "adb_port": 5555}), {"bridge_port": 65535, "adb_port": 5555})
        tv = {"ip": "192.0.2.40", "name": "Hall"}
        got = CF.sane({"widgets_min": [None, "MMM-A", {}], "samsung": {"tvs": [None, 5, {"ip": 4}, tv], "tokens": [1], "webos_keys": {"a": "b"}},
                       "gateway": {"on": False, "tvs": [None, "192.0.2.40"]}})
        self.assertEqual(got, {"widgets_min": ["MMM-A"], "samsung": {"tvs": [tv], "webos_keys": {"a": "b"}},
                               "gateway": {"on": False, "tvs": ["192.0.2.40"]}})
        self.assertEqual(CF.sane({"samsung": {"tvs": 5}, "gateway": {"tvs": 5}}), {"samsung": {}, "gateway": {"tvs": []}})
        whole = {"samsung": {"tvs": [tv], "tokens": {"192.0.2.40": "1"}}, "gateway": {"on": True, "tvs": ["192.0.2.40"], "iface": "lan"}}
        self.assertEqual(CF.sane(json.loads(json.dumps(whole))), whole)

    def test_a_disk_that_is_full(self):
        self.started_once()
        with mock.patch.object(CF.os, "fsync", side_effect=OSError(28, "No space left on device")):
            F.save_conf({"a": 1})
            F.save_conf({"a": 2})
        self.assertEqual(self.said, [CF.NOT_SAVED])
        self.assertEqual((F.load_conf(), self.names(".tmp")), (GOOD, []))

    @unittest.skipUnless(P.IS_WIN, "Windows' read-only attribute")
    def test_read_only(self):
        self.started_once()
        os.chmod(self.conf, stat.S_IREAD)
        F.save_conf({"a": 1})
        self.assertEqual((F.load_conf(), self.said), ({"a": 1}, []))

    @unittest.skipUnless(P.IS_WIN, "a file held by another program")
    def test_held(self):
        self.started_once()
        release = held(self.conf)
        threading.Timer(0.4, release).start()
        self.assertEqual(F.load_conf(), GOOD)
        release = held(self.conf)
        try:
            with mock.patch.object(CF, "read_held", side_effect=PermissionError):
                self.assertEqual(F.load_conf(), GOOD)         # the copy
            F.save_conf({"a": 1})
            t = time.monotonic()
            F.save_conf({"a": 2})
            self.assertLess(time.monotonic() - t, 0.5)        # doesn't hold the window up each time
        finally:
            release()
        F.save_conf({"a": 3})
        self.assertEqual(F.load_conf(), {"a": 3})
        self.assertEqual(len(self.names(".bad-")), 1)         # never read: put aside, not lost

    @unittest.skipUnless(P.IS_WIN, "a file held by another program")
    def test_the_other_files_wait_too(self):
        v = KV.Vault(self.dir)
        v.put("samsung", {"token": "1"}, "192.0.2.5")
        threading.Timer(0.3, held(v.path)).start()
        self.assertEqual((len(KV.Vault(self.dir).tvs), KV.Vault(self.dir).error), (1, None))
        with mock.patch.object(K, "STORE", os.path.join(self.dir, "tools.json")):
            K._save({"use": {"adb": {"path": "a"}}})
            threading.Timer(0.3, held(K.STORE)).start()
            K._update(lambda d: d.setdefault("latest", 1))
            self.assertEqual(sorted(K._load()), ["latest", "use"])
        f = os.path.join(self.dir, "widgets.json")
        os.makedirs(os.path.join(self.dir, "files", WI.key_of("MMM-A")))
        self.write(b"x", os.path.join(self.dir, "files", WI.key_of("MMM-A"), "MMM-A.js"))
        WI.write_json(f, {"v": 1, "widgets": [{"module": "MMM-A", "enabled": True, "config": {"t": "\ud83d"}}]})
        threading.Timer(0.3, held(f)).start()
        self.assertEqual(len(WI.Library(self.dir).records), 1)     # and half an emoji in a card's settings


class Log(unittest.TestCase):
    def test_it_does_not_grow_for_months(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(P, "LOG", os.path.join(d, "app.log")), \
                mock.patch.object(P, "LOG_MAX", 8000), open(P.LOG, "a", buffering=1, encoding="utf-8") as f:
            s = P._LogStream(f)
            for i in range(2000):
                s.write(f"line {i}\n")
            self.assertLess(os.path.getsize(P.LOG), 10_000)
            self.assertLess(os.path.getsize(P.LOG + ".old"), 10_000)
            with open(P.LOG, encoding="utf-8") as g:
                self.assertIn("line 1999", g.read())


class Update(unittest.TestCase):
    def updater(self, **state):
        s = types.SimpleNamespace(conf={}, panel_visible=lambda: False, **state)
        return U.Updater(types.SimpleNamespace(VERSION="1.0.0", tr=str, save_conf=lambda c: None), s, print, lambda: None)

    def test_a_film_is_not_cut_off(self):
        media = lambda phase, count=1: types.SimpleNamespace(phase=phase, count=count)
        for busy, state in ((False, {}), (True, {"media": media("playing")}), (True, {"media": media("showing", 9)}),
                            (False, {"media": media("showing")}), (False, {"media": media("stopped", 3)}),
                            (True, {"cast_in_flight": True}), (True, {"rx": types.SimpleNamespace(sleep_at=5.0, _run=None)}),
                            (False, {"rx": types.SimpleNamespace(sleep_at=None, _run=None)})):
            self.assertEqual(self.updater(**state)._busy_with_tv(), busy, state)

    def test_a_clock_that_was_ahead(self):
        for at, asks in ((0, True), (time.time() - 60, False), (time.time() + 400 * 86400, True)):
            u, asked = self.updater(), []
            u.conf["upd_checked"], u.check = at, lambda manual: asked.append(1)
            u.update_ytdlp = lambda now=False: None
            u._maybe()
            self.assertEqual(bool(asked), asks, at)


class Playing(MT.PanelTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(F, "save_conf", lambda c: None)
        p.start()
        self.addCleanup(p.stop)

    def test_a_killed_helper_does_not_copy_the_film_to_the_tv(self):
        s = self.panel.state
        m, pushed = s.media, []
        with mock.patch.object(s, "adb_push", lambda *a, **k: pushed.append(a), create=True):
            for count, pos, phase, copies in ((1, 2400.0, "idle", 0), (3, 2400.0, "stopped", 0), (1, None, "idle", 1)):
                pushed.clear()
                m.items, m.pos = [{"src": f"{i}.mp4"} for i in range(count)], 0
                m.order = list(range(count))
                m.cur_key, m.last_pos = "film", (pos, 6000.0 if pos else None)
                s.conf["positions"] = {}
                m._failed(m.gen, m.items[0], "catt 1")
                self.assertEqual((m.phase, len(pushed)), (phase, copies), (count, pos))
                self.assertEqual("film" in s.conf["positions"], bool(pos))
            m.items, m.pos, m.order = [{"src": "a.mp4", "private": True}], 0, [0]
            m.cur_key, m.last_pos, m.private = "film", (2400.0, 6000.0), {"film"}
            s.conf["positions"] = {}
            m._failed(m.gen, m.items[0], "catt 1")
            self.assertEqual((s.last_error, s.conf["positions"]), (F.M.BROKE, {}))      # nothing kept, nothing promised

    def test_another_make_at_the_chosen_tvs_address(self):
        s, ip = self.panel.state, "192.0.2.20"
        old, new = {"ip": ip, "name": "Old", "kind": "samsung"}, {"ip": ip, "name": "New", "kind": "roku"}
        with mock.patch.object(s, "check_online", lambda force=False: None), mock.patch.object(s.sv, "select", lambda d: None):
            s.devices, s.device, s._found_now, s._no_tv = [old], old, {}, ""
            s._net_ended(([new], ""))
            self.assertEqual(s.device["kind"], "roku")
            s.device = old                                   # the same by a click in the list
            s.select_device(new)
            self.assertEqual(s.device["kind"], "roku")
            s.device = old                                   # only its media player answered: asleep, not replaced
            s._net_ended(([{**old, "kind": "dlna"}], ""))
            self.assertEqual(s.device["kind"], "samsung")

    def test_another_phone_takes_the_tv(self):
        m, went = self.panel.state.media, []
        m._advance = lambda auto: went.append(auto)
        for taken in (True, False):
            went.clear()
            m.items, m.order, m.pos, m.phase = [{"src": "a.mp4"}, {"src": "b.mp4"}], [0, 1], 0, "playing"
            m._track("film")
            m._arm()
            m.item_started = time.monotonic()
            at = {"state": "PLAYING", "idle": None, "t": 50.0, "dur": 600.0}
            m._on_status({**at, "cid": "http://pc/a"})
            if taken:
                m._on_status({**at, "cid": "http://phone/x"})
            m._on_status({**at, "cid": None, "state": "IDLE", "idle": "FINISHED"})
            m._decide(m.gen)
            self.assertEqual(went, [] if taken else [True])
        for since, paused in ((0, False), (10, True)):       # a status from before the photo says nothing
            went.clear()
            m.item_started, m.slide_paused = time.monotonic() - since, False
            m._on_status({**at, "cid": "http://phone/x"})
            m._slide_due()
            self.assertEqual((m.slide_paused, went), (paused, [] if paused else [True]))

    def test_a_switch_takes_any_saved_value(self):
        import fling_settings
        for v, on in ((None, False), ("x", True), ([1], True), (0, False)):
            self.assertEqual(fling_settings.Toggle(v).isChecked(), on)

    def test_no_window_refuses_to_quit(self):
        from PyQt6.QtGui import QCloseEvent
        side = self.panel.side
        e = QCloseEvent()
        side.closeEvent(e)
        self.assertTrue(e.isAccepted())
        self.assertFalse(self.panel.isVisible() or side.isVisible())

    def test_the_tray_menu_does_not_pile_up(self):
        tray = types.SimpleNamespace(state=self.panel.state, panel=self.panel, menu=F.QMenu(), toggle_notify=print,
                                     _forget_old=lambda: None)
        tray._remote_row = lambda m: m.addAction(F.QWidgetAction(m))
        n = []
        for _ in range(6):
            F.Tray.build_menu(tray)
            MT.QTest.qWait(5)
            n.append(len(tray.menu.findChildren(F.QObject)))
        self.assertEqual(n[1], n[-1])


if __name__ == "__main__":
    unittest.main()
