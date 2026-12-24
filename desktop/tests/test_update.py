# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""After an update: was it installed, and what happens if it was not."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_update as U  # noqa: E402
import fling_ytdlp as YD  # noqa: E402


class LastInstall(unittest.TestCase):
    def make(self, version, **conf):
        self.said, self.saved, self.loads = [], [], []
        F = types.SimpleNamespace(VERSION=version, tr=lambda s: s, save_conf=lambda c: self.saved.append(dict(c)))
        u = U.Updater(F, types.SimpleNamespace(conf=conf), self.said.append, lambda: None)
        u.can_install = lambda: True
        u.download = lambda rel=None, now=False: self.loads.append(rel["version"])
        return u

    def test_installed(self):
        u = self.make("1.1.0", upd_installing="1.1.0", upd_failed="1.1.0")
        u._last_install()
        self.assertEqual((u.conf, self.said), ({}, []))
        self.assertEqual(self.saved, [{}])

    def test_not_installed_is_said_once_and_not_repeated_by_itself(self):
        u = self.make("1.0.0", upd_installing="1.1.0")
        u._last_install()
        u._last_install()
        self.assertEqual(len(self.said), 1)
        self.assertIn("1.1.0", self.said[0])
        u._checked({"version": "1.1.0"}, None, False)
        self.assertEqual((self.loads, len(self.said)), ([], 1))
        self.assertEqual(u.rel, {"version": "1.1.0"})          # Settings still offers it
        u._checked({"version": "1.2.0"}, None, False)           # the next version is tried again
        self.assertEqual(self.loads, ["1.2.0"])

    def test_yt_dlps_update_never_holds_up_flingports(self):
        u, asked = self.make("1.0.0"), []
        u.check = lambda manual=True: asked.append(manual)
        with mock.patch.object(u, "update_ytdlp", side_effect=TypeError("float() argument")):
            u._maybe()
        self.assertEqual(asked, [False])

    def test_no_update_before(self):
        u = self.make("1.0.0")
        u._last_install()
        self.assertEqual((self.said, self.saved), ([], []))


class Verified(unittest.TestCase):
    """What stands between a release file and this computer: the list's signature, made for this very
    version, and the setup's checksum in it. Only fling-guard and the download are stand-ins."""
    V = "1.2.0"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.setup = b"the real setup"
        self.sums = f"{hashlib.sha256(self.setup).hexdigest()}  Flingport-Setup-{self.V}.exe\n"
        self.guard = (0, f"trusted comment: fling-release version={self.V}\n")
        self.fetched = []

        def download(url, out, tries=6):
            self.fetched.append(url)
            with open(out, "wb") as f:
                f.write({"sums": self.sums.encode(), "sig": b"sig"}.get(url, self.setup))
        for target, name, value in (
                (U, "DIR", self.dir), (U, "_download", download), (U, "_guard", lambda: "fling-guard"),
                (U.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=self.guard[0], stdout=self.guard[1], stderr=""))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.rel = {"version": self.V, "assets": {"SHA256SUMS.txt": "sums", "SHA256SUMS.txt.minisig": "sig",
                                                  f"Flingport-Setup-{self.V}.exe": "setup"}}

    def left(self):
        return [f for f in os.listdir(self.dir) if f.endswith(".exe")]

    def test_a_good_one(self):
        path = U.fetch_verified(self.rel)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.setup)
        U.recheck(self.V, path)

    def test_swapped_while_it_waited(self):
        """The setup may wait hours for an idle moment: another file in its place, or elsewhere, never runs."""
        path = U.fetch_verified(self.rel)
        with self.assertRaises(OSError):
            U.recheck(self.V, path + ".other")
        with open(path, "wb") as f:
            f.write(b"another setup")
        with self.assertRaises(OSError):
            U.recheck(self.V, path)

    def refused(self):
        with self.assertRaises(OSError):
            U.fetch_verified(self.rel)
        self.assertEqual(self.left(), [])

    def test_a_bad_signature(self):
        self.guard = (1, "signature verification failed")
        self.refused()

    def test_a_good_signature_of_another_version(self):
        for v in ("1.1.0", "1.2.0.1", "1.2"):                 # an old signed list put beside a new setup
            self.guard = (0, f"trusted comment: fling-release version={v}\n")
            self.refused()

    def test_another_file_than_the_signed_one(self):
        self.setup = b"something else"
        self.refused()

    def test_not_in_the_list(self):
        self.sums = self.sums.replace("Flingport-Setup", "Other")
        self.refused()

    def test_no_signature_in_the_release(self):
        del self.rel["assets"]["SHA256SUMS.txt.minisig"]
        self.refused()
        self.assertEqual(self.fetched, [])

    def test_a_version_that_is_a_path(self):
        self.rel["version"] = "..\\..\\x"
        self.refused()


class FakeGitHub(unittest.TestCase):
    """The whole download against a release server on this computer: real connections, cut and damaged ones.
    Only the signature is a stand-in (Verified checks what it is for)."""
    V = "1.1.0"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.setup = bytes(range(256)) * 4096                  # 1 MB
        self.asked, self.cut, self.damage = [], [], False      # cut: how many bytes each next answer has before it breaks
        me = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.rsplit("/", 1)[1]
                if name == "latest":
                    body = json.dumps({"tag_name": f"v{me.V}", "html_url": me.web, "assets": [
                        {"name": n, "browser_download_url": f"{me.web}/{n}"} for n in
                        ("SHA256SUMS.txt", "SHA256SUMS.txt.minisig", f"Flingport-Setup-{me.V}.exe")]}).encode()
                elif name.endswith(".exe"):
                    me.asked.append(self.headers.get("Range"))
                    body = me.setup[::-1] if me.damage else me.setup
                else:
                    body = b"sig" if name.endswith("sig") else \
                        f"{hashlib.sha256(me.setup).hexdigest()}  Flingport-Setup-{me.V}.exe\n".encode()
                start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
                if start >= len(body):
                    self.send_response(416)
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                body = body[start:]
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body[:me.cut.pop(0)] if name.endswith(".exe") and me.cut else body)

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.web = f"http://127.0.0.1:{srv.server_port}"
        threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        for target, name, value in (
                (U, "DIR", self.dir), (U, "API", self.web + "/latest"), (U.time, "sleep", lambda s: None),
                (U, "_guard", lambda: "fling-guard"),
                (U.subprocess, "run", lambda *a, **k: types.SimpleNamespace(
                    returncode=0, stdout=f"trusted comment: fling-release version={self.V}\n", stderr=""))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def whole(self, path):
        with open(path, "rb") as f:
            self.assertEqual(f.read(), self.setup)

    def test_a_cut_download_goes_on_where_it_stopped(self):
        self.cut = [300_000, 0, 200_000]
        self.whole(U.fetch_verified(U.latest()))
        self.assertEqual(self.asked, [None, "bytes=300000-", "bytes=300000-", "bytes=500000-"])

    def test_what_a_bad_line_brought_is_kept_for_the_next_press(self):
        self.cut = [100_000] * 6
        with self.assertRaises(OSError):
            U.fetch_verified(U.latest())
        self.asked.clear()
        self.whole(U.fetch_verified(U.latest()))
        self.assertEqual(self.asked, ["bytes=600000-"])

    def test_a_damaged_beginning_is_not_kept_for_ever(self):
        """The bytes from before (a power cut leaves zeros) don't fit the rest: once more, from nothing."""
        with open(os.path.join(self.dir, f"Fling-Setup-{self.V}.exe"), "wb") as f:
            f.write(bytes(500_000))
        self.whole(U.fetch_verified(U.latest()))
        self.assertEqual(self.asked, ["bytes=500000-", None])

    def test_a_damaged_file_is_never_kept(self):
        self.damage = True
        with self.assertRaises(OSError):
            U.fetch_verified(U.latest())
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith(".exe")], [])
        self.assertEqual(len(self.asked), 1)

    def test_downloaded_already(self):
        U.fetch_verified(U.latest())
        self.whole(U.fetch_verified(U.latest()))
        self.assertEqual(self.asked, [None, f"bytes={len(self.setup)}-"])


class Pressed(unittest.TestCase):
    """The person's own buttons while a download is under way."""

    def make(self, **conf):
        self.said, self.installed, self.shown = [], [], []
        calls = self.calls = []
        F = types.SimpleNamespace(VERSION="1.0.0", tr=lambda s: s, save_conf=lambda c: None)
        state = types.SimpleNamespace(conf=conf, bridge=types.SimpleNamespace(call=types.SimpleNamespace(emit=calls.append)),
                                      panel_visible=lambda: False, screen=types.SimpleNamespace(running=lambda: False))
        u = U.Updater(F, state, self.said.append, lambda: None)
        u.rel = {"version": "1.1.0"}
        u.install = lambda: self.installed.append(u.ready[0])
        u.status.connect(self.shown.append)
        p = mock.patch.object(U.threading, "Thread", lambda target, **k: types.SimpleNamespace(start=target))
        q = mock.patch.object(U, "fetch_verified", lambda rel: "setup.exe")
        for x in (p, q):
            x.start()
            self.addCleanup(x.stop)
        return u

    def test_install_pressed_while_it_downloads_by_itself(self):
        u = self.make()
        u.download()
        self.assertTrue(u.downloading)
        u.state.panel_visible = lambda: True                    # Settings is open: it would wait for the panel
        u.download(now=True)
        self.calls[0]()
        self.assertEqual((len(self.calls), self.installed, u.downloading), (1, ["1.1.0"], False))

    def test_skipped_while_it_downloads(self):
        for now in (False, True):
            u = self.make()
            u.download(now=now)
            u.skip()
            self.calls[0]()
            self.assertEqual((self.installed, u.ready), ([], None))

    def test_a_failed_download_can_be_pressed_again(self):
        u = self.make()
        with mock.patch.object(U, "fetch_verified", side_effect=OSError("cut off")):
            u.download(now=True)
        self.calls.pop()()
        self.assertTrue(self.shown[-1].startswith("error:"))
        u.download(now=True)
        self.calls.pop()()
        self.assertEqual(self.installed, ["1.1.0"])


class WhenToInstall(LastInstall):
    """Only over nobody's head: not while the panel or the TV's picture is open, not a version that
    was skipped, never an older one."""
    test_installed = test_not_installed_is_said_once_and_not_repeated_by_itself = test_no_update_before = None

    def ready(self, **conf):
        u = self.make("1.0.0", **conf)
        self.installed, self.open, self.live = [], False, False
        u.state.panel_visible = lambda: self.open
        u.state.screen = types.SimpleNamespace(running=lambda: self.live)
        u.state.sv = types.SimpleNamespace(mirroring=False)
        u.install = lambda: self.installed.append(u.ready[0])
        u.ready = ("1.1.0", "setup.exe")
        return u

    def test_only_when_nobody_is_there(self):
        u = self.ready()
        for self.open, self.live, u.state.sv.mirroring in ((True, False, False), (False, True, False), (False, False, True)):
            u._install_if_idle()
            self.assertEqual(self.installed, [])
        self.open = self.live = u.state.sv.mirroring = False
        u._install_if_idle()
        self.assertEqual(self.installed, ["1.1.0"])

    def test_skipped_or_switched_off_meanwhile(self):
        for conf in ({"upd_skip": "1.1.0"}, {"upd_auto": False}):
            u = self.ready(**conf)
            u._install_if_idle()
            self.assertEqual(self.installed, [])

    def test_a_skipped_version_is_not_downloaded_by_itself(self):
        u = self.make("1.0.0")
        u.rel = {"version": "1.1.0"}
        u.skip()
        u._checked({"version": "1.1.0"}, None, False)
        self.assertEqual((self.loads, self.said), ([], []))
        u._checked({"version": "1.2.0"}, None, False)
        self.assertEqual(self.loads, ["1.2.0"])

    def test_never_back_to_an_older_one(self):
        u = self.make("1.10.0")
        for v in ("1.9.0", "1.10.0"):
            u._checked({"version": v}, None, False)
        self.assertEqual((self.loads, u.rel), ([], None))


class StartSetup(unittest.TestCase):
    """Windows refused a freshly downloaded setup once ("[WinError 14001] … side-by-side
    configuration is incorrect") and started it fine a minute later: a refusal is tried again."""

    def test_a_refusal_is_tried_again(self):
        calls, naps = [], []

        def popen(cmd, **kw):
            calls.append(cmd)
            if len(calls) < 3:
                raise OSError(14001, "side-by-side configuration is incorrect")
            return "started"
        self.assertEqual(U.start_setup(["setup.exe"], popen=popen, sleep=naps.append), "started")
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(naps), 2)

    def test_a_setup_that_never_starts_is_an_error_after_the_last_try(self):
        calls = []

        def popen(cmd, **kw):
            calls.append(cmd)
            raise OSError(5, "Access is denied")
        with self.assertRaises(OSError):
            U.start_setup(["setup.exe"], tries=4, popen=popen, sleep=lambda s: None)
        self.assertEqual(len(calls), 4)


class Install(unittest.TestCase):
    """From the button to the setup: FlingPort closes only for a setup that is there."""

    def make(self, exit_code=None):
        self.said, self.started, self.timers, self.quits, self.polls = [], [], [], [], []
        F = types.SimpleNamespace(VERSION="1.0.0", tr=lambda s: s, save_conf=lambda c: None)
        state = types.SimpleNamespace(conf={}, atv=mock.Mock(), pause_polling=lambda: self.polls.append("off"),
                                      resume_polling=lambda: self.polls.append("on"))
        u = U.Updater(F, state, self.said.append, lambda: self.quits.append(1))
        u.ready = ("1.1.0", "setup.exe")

        def start(cmd):
            self.started.append(cmd)
            return types.SimpleNamespace(pid=1, poll=lambda: exit_code)
        for p in (mock.patch.object(U, "recheck", lambda v, path: None), mock.patch.object(U, "start_setup", start),
                  mock.patch.object(U.P, "kill_helpers", lambda keep=(): 0), mock.patch.object(U.P, "UPDATING", False),
                  mock.patch.object(U.QTimer, "singleShot", lambda ms, f: self.timers.append(f))):
            p.start()
            self.addCleanup(p.stop)
        return u

    def test_a_double_click_starts_one_setup(self):
        u = self.make()
        u.install()
        u.install()
        self.assertEqual(len(self.started), 1)
        self.timers[0]()
        self.assertEqual((self.quits, u.conf), ([1], {"upd_installing": "1.1.0"}))

    def test_a_setup_that_ended_at_once_does_not_close_flingport(self):
        """Stopped by the guard or an antivirus, or refused by this Windows: nobody would start FlingPort again."""
        u = self.make(exit_code=0xF1)
        shown = []
        u.status.connect(shown.append)
        u.install()
        self.timers[0]()
        self.assertEqual((self.quits, self.polls, U.P.UPDATING), ([], ["off", "on"], False))
        self.assertEqual(u.conf, {"upd_failed": "1.1.0"})
        self.assertIn("1.1.0", self.said[-1])
        self.assertTrue(shown[-1].startswith("error:"))
        u.install()                                             # the button in Settings tries again
        self.assertEqual(len(self.started), 2)


class PageGone(unittest.TestCase):
    """The project's page on GitHub is not there any more: said once, in plain words."""
    DAY = 86400

    def make(self, **conf):
        self.said, self.shown = [], []
        F = types.SimpleNamespace(VERSION="1.0.0", tr=lambda s: s, save_conf=lambda c: None)
        u = U.Updater(F, types.SimpleNamespace(conf=conf), self.said.append, lambda: None)
        u.status.connect(self.shown.append)
        return u

    def later(self, u, t, manual=False):
        with mock.patch.object(U.time, "time", lambda: t):
            u._checked(None, U.GONE, manual)

    def test_only_a_404_of_the_website_means_gone(self):
        def answer(code, location=""):
            r = mock.MagicMock(status=code, headers={"Location": location})
            r.__enter__.return_value = r
            return lambda url, follow=True, **kw: r if not follow else self.fail_api()
        self.fail_api = mock.Mock(side_effect=OSError("HTTP Error 404: Not Found"))
        with mock.patch.object(U, "_get", answer(404)), self.assertRaises(U.Gone):
            U.latest()
        for code, loc in ((500, ""), (429, ""), (302, "https://github.com/orfixe/flingport/releases")):
            with mock.patch.object(U, "_get", answer(code, loc)), self.assertRaises(OSError) as e:
                U.latest()
            self.assertNotIsInstance(e.exception, U.Gone)
        with mock.patch.object(U, "_get", answer(302, U.WEB + "/releases/tag/v1.2.3")):
            self.assertEqual(U.latest()["version"], "1.2.3")

    def test_said_once_after_three_days(self):
        u, t = self.make(), 1_800_000_000
        for day in (0, 1, 2):
            self.later(u, t + day * self.DAY)
        self.assertEqual(self.said, [])
        for day in (3, 4, 90):
            self.later(u, t + day * self.DAY)
        self.assertEqual(self.said, [U.GONE])
        self.assertEqual(u.conf["upd_checked"], t + 90 * self.DAY)       # once a day, not every 3 hours

    def test_the_page_came_back(self):
        u, t = self.make(), 1_800_000_000
        self.later(u, t)
        u._checked({"version": "1.0.0"}, None, False)
        self.assertNotIn("upd_gone", u.conf)
        self.later(u, t + 5 * self.DAY)
        self.assertEqual(self.said, [])

    def test_asked_by_hand_it_is_shown_there_and_not_repeated(self):
        u, t = self.make(), 1_800_000_000
        self.later(u, t, manual=True)
        self.assertEqual((self.shown, self.said), (["gone"], []))
        self.later(u, t + 9 * self.DAY)
        self.assertEqual(self.said, [])


class YtDlp(unittest.TestCase):
    """When yt-dlp's own update runs, and its switch."""

    def make(self, **conf):
        self.runs, self.forgot = [], []
        F = types.SimpleNamespace(VERSION="1.0.0", tr=lambda s: s, save_conf=lambda c: None)
        call = types.SimpleNamespace(call=types.SimpleNamespace(emit=lambda f: f()))
        u = U.Updater(F, types.SimpleNamespace(conf=conf, bridge=call), print, lambda: None)
        thread = lambda target, **kw: types.SimpleNamespace(start=target)
        for p in (mock.patch.object(YD, "possible", lambda: True), mock.patch.object(U.threading, "Thread", thread),
                  mock.patch.object(YD, "forget", lambda: self.forgot.append(1)),
                  mock.patch.object(YD, "update_in_helper", lambda now: self.runs.append(now) or self.answer)):
            p.start()
            self.addCleanup(p.stop)
        self.answer = {"state": "same"}
        return u

    def test_once_a_day_and_by_hand(self):
        u = self.make()
        u.update_ytdlp()
        u.update_ytdlp()
        self.assertEqual(self.runs, [False])
        u.update_ytdlp(now=True)
        self.assertEqual(self.runs, [False, True])

    def test_no_connection_is_tried_again_soon(self):
        u = self.make()
        self.answer = {"state": "offline"}
        u.update_ytdlp()
        u.update_ytdlp()
        self.assertEqual(self.runs, [False, False])

    def test_switched_off(self):
        for conf in ({"ytdlp_auto": False}, {"upd_check": False}):
            u = self.make(**conf)
            u.update_ytdlp()
            self.assertEqual(self.runs, [])
        u = self.make(ytdlp_auto=False)
        u.update_ytdlp(now=True)
        self.assertEqual(self.runs, [])

    def test_the_switch(self):
        u = self.make()
        u.set_ytdlp(False)
        self.assertEqual((u.conf["ytdlp_auto"], self.forgot, self.runs), (False, [1], []))
        u.set_ytdlp(True)
        self.assertEqual(self.runs, [False])

    def test_switched_off_while_it_downloads(self):
        u = self.make()
        u._ytdlp_busy = True
        u.set_ytdlp(False)
        self.assertEqual(self.forgot, [])
        u._ytdlp_done({"state": "new", "version": "2026.12.20"})
        self.assertEqual(self.forgot, [1])


if __name__ == "__main__":
    unittest.main()
