# SPDX-License-Identifier: MIT
"""A TV FlingPort drives directly (Samsung, LG, Roku, Philips, Panasonic, Kodi, DLNA) has neither Cast
nor, mostly, ADB: every button of the panel goes to that TV's own remote, and none sends the person
to look for something the TV doesn't have. No TV and no network: the remotes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import sys
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_link_nettv import LG, ROKU, SAMSUNG, HubCase  # noqa: E402
from test_tv_switch import TV_A, TV_B, spin  # noqa: E402

from PyQt6.QtWidgets import QMenu, QToolButton  # noqa: E402

import fling_app as A  # noqa: E402
import fling_media as M  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_remote as R  # noqa: E402
import fling_samsung as SV  # noqa: E402

PHILIPS = {"kind": "philips", "ip": "192.0.2.33", "name": "Philips"}
KODI = {"kind": "kodi", "ip": "192.0.2.34", "name": "Kodi"}
MIRACAST = {"kind": "miracast", "ip": "miracast:Living room", "name": "Living room"}

# the address the TV would fetch the file from: the same on a computer with no network at all
HERE = mock.patch.object(SV, "local_ip_for", lambda ip: "192.0.2.2")


class Files(HubCase):
    """"File to TV" put a film into the Cast queue of a TV without Cast: "Sending to the TV…", and
    nothing ever reached it. Dropping the same film on the panel worked."""

    def film(self, name="film.mp4"):
        p = os.path.join(self.data, name)
        with open(p, "wb") as f:
            f.write(bytes(range(256)) * 8)
        return p

    def test_send_files_goes_the_same_way_as_a_drop(self):
        p = self.film()
        for tv in (SAMSUNG, LG, ROKU, KODI):
            s, h, _r = self.hub(tv)
            with mock.patch.object(h, "send_files") as sent, mock.patch.object(s.media, "play") as queue, \
                    mock.patch("PyQt6.QtWidgets.QFileDialog.getOpenFileNames", return_value=([p], "")):
                s.media.play_files_dialog()
                s.media.recast({"src": p, "kind": "file"})
                s.send_files([p])
                spin(lambda: False, 0.1)
            self.assertEqual([c.args for c in sent.call_args_list], [([p],)] * 3, tv["kind"])
            queue.assert_not_called()
            self.assertEqual([x["src"] for x in s.media.history()], [p])

    def test_a_cast_tv_still_has_the_queue(self):
        p, s = self.film(), self.state(TV_A)
        with mock.patch.object(s.media, "play") as queue, mock.patch.object(s.sv, "send_files") as sent:
            s.media.send([p])
            self.assertTrue(spin(lambda: queue.called))
        sent.assert_not_called()

    def test_no_folders_offered_where_one_file_is_taken_at_a_time(self):
        def texts(tv):
            s = self.state(tv)
            s.conf["history"] = [{"src": "a", "title": "a", "kind": "folder"}, {"src": "b.mp4", "title": "b", "kind": "file"}]
            m = QMenu()
            M.fill_open_menu(m, s)
            return " | ".join(a.text() for a in m.actions() if a.text())
        self.assertIn("Целая папка", texts(TV_A))
        self.assertIn("папка", texts(TV_A).split("Недавнее")[1])
        got = texts(LG)
        self.assertNotIn("папк", got.lower())
        self.assertIn("Видео, музыка или фото…", got)
        self.assertIn("файл", got)

    def test_without_a_network_it_says_so(self):
        s, h, _r = self.hub(SAMSUNG)
        with mock.patch.object(SV, "local_ip_for", side_effect=OSError(101, "Network is unreachable")):
            h.send_files([self.film()])
        self.assertIn("Нет сети", s.last_error or "")

    @HERE
    def test_a_refused_file_is_said(self):
        s, h, r = self.hub(ROKU)
        r.play = mock.Mock(side_effect=RuntimeError("ТВ отклонил команду"))
        h.send_files([self.film()])
        self.assertTrue(spin(lambda: "не принял" in (s.last_error or "")), s.last_error)
        self.assertIn("ТВ отклонил команду", s.last_error)

    @HERE
    def test_a_samsung_gets_the_file_by_dlna_and_a_refusal_is_said(self):
        s, h, _r = self.hub(SAMSUNG)
        got = []
        with mock.patch.object(SV, "avtransport_url", lambda ip, loc: "http://192.0.2.30/avt"), \
                mock.patch.object(SV, "play_url", lambda *a: got.append(a)):
            h.send_files([self.film()])
            self.assertTrue(spin(lambda: got))
        self.assertEqual((got[0][0], got[0][2:]), ("http://192.0.2.30/avt", ("film.mp4", "video/mp4")))
        with mock.patch.object(SV, "avtransport_url", lambda ip, loc: None):
            SAMSUNG.pop("dlna", None); h.device.pop("dlna", None)
            h.send_files([self.film()])
            self.assertTrue(spin(lambda: "DLNA" in (s.last_error or "")), s.last_error)


class FileServer(unittest.TestCase):
    """The one file a TV was given: to that TV, by its secret address, from any place in it."""

    def setUp(self):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "film.mp4")
        with open(self.path, "wb") as f:
            f.write(bytes(range(200)))
        self.srv = SV.FileServer()
        self.addCleanup(self.srv.stop)
        with mock.patch.object(SV, "local_ip_for", lambda ip: "127.0.0.1"):
            self.url = self.srv.share(self.path, "127.0.0.1")

    def get(self, url, rng=None):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                    urllib.request.Request(url, headers={"Range": rng} if rng else {}), timeout=5) as r:
                return r.status, r.read(), r.headers.get("Content-Range")
        except urllib.error.HTTPError as e:
            e.close()
            return e.code, b"", None

    def test_seeking(self):
        data = bytes(range(200))
        self.assertEqual(self.get(self.url)[:2], (200, data))
        self.assertEqual(self.get(self.url, "bytes=50-59"), (206, data[50:60], "bytes 50-59/200"))
        self.assertEqual(self.get(self.url, "bytes=190-"), (206, data[190:], "bytes 190-199/200"))
        self.assertEqual(self.get(self.url, "bytes=-5"), (206, data[-5:], "bytes 195-199/200"))
        self.assertEqual(self.get(self.url, "bytes=500-")[0], 416)

    def test_nobody_else_and_nothing_else(self):
        self.assertEqual(self.get(self.url.replace(self.srv.token, "guess"))[0], 404)
        self.srv.client = "192.0.2.9"                         # the TV it was shared with is another one
        self.assertEqual(self.get(self.url)[0], 404)
        self.srv.client = "127.0.0.1"
        self.srv.path = ""                                    # another TV chosen: stop() clears it first
        self.assertEqual(self.get(self.url)[0], 404)

    def test_another_tv_ends_it(self):
        self.srv.stop()
        self.assertEqual((self.srv.path, self.srv.httpd), ("", None))


class Dlna(unittest.TestCase):
    DESC = ('<root><service><serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType>'
            '<controlURL>%s</controlURL></service></root>')

    def test_the_control_address_stays_on_the_tv(self):
        for control, want in (("/avt", "http://192.0.2.30:9197/avt"), ("http://192.0.2.99/avt", None)):
            with mock.patch.object(SV.NT, "http", lambda *a, c=control, **k: (self.DESC % c).encode()):
                self.assertEqual(SV.avtransport_url("192.0.2.30", None), want)

    def test_the_address_is_set_and_then_played(self):
        did = []
        with mock.patch.object(SV, "soap", lambda c, action, args="": did.append((action, args))):
            SV.play_url("http://192.0.2.30/avt", "http://192.0.2.2/a&b.mp4", "A <b>", "video/mp4")
        self.assertEqual([a for a, _ in did], ["Stop", "SetAVTransportURI", "Play"])
        self.assertIn("<CurrentURI>http://192.0.2.2/a&amp;b.mp4</CurrentURI>", did[1][1])


class Buttons(HubCase):
    def test_the_card_buttons_are_the_tvs_own_keys(self):
        for tv in (SAMSUNG, LG):
            s, h, _r = self.hub(tv)
            with mock.patch.object(h, "key") as key, mock.patch.object(h, "power_on") as on:
                s.toggle_play(); s.seek(30); s.seek(-10); s.stop(); s.wake()
            self.assertEqual([c.args[0] for c in key.call_args_list], [85, A.KEY["ffwd"], A.KEY["rewind"], 86])
            on.assert_called_once_with()
            self.assertEqual(self.catt, [])

    def test_a_samsungs_pause_and_play_take_turns(self):
        s, h, r = self.hub(SAMSUNG)
        for _ in range(3):
            s.tv_key(85)
        self.assertEqual([x[1] for x in r.sent], ["KEY_PAUSE", "KEY_PLAY", "KEY_PAUSE"])

    def test_choosing_it_tells_its_remote_and_keeps_the_choice(self):
        s = self.state(TV_A)
        s.media.phase = "stopped"
        with mock.patch.object(s.sv, "select") as chosen, mock.patch.object(s.media, "stop") as stopped:
            s.select_device(dict(LG))
            self.assertEqual(chosen.call_args.args[0]["ip"], LG["ip"])
            stopped.assert_called_once_with(quiet=True)          # the last TV's queue ends with it
            self.assertEqual(A.load_conf()["device"]["ip"], LG["ip"])
            s.forget_device(dict(LG))
            self.assertEqual(chosen.call_args.args, (None,))

    def test_another_tv_ends_the_shared_file(self):
        s, h, _r = self.hub(LG)
        with mock.patch.object(h.server, "stop") as stop:
            s.select_device(dict(TV_B))
        stop.assert_called_once_with()


class Links(HubCase):
    """A link for a TV without Cast: its own app or browser, never catt."""

    def test_a_link_goes_to_the_tv_itself(self):
        s, h, _r = self.hub(LG)
        with mock.patch.object(h, "launch") as launch, mock.patch.object(h, "_play_net") as play:
            s.cast("https://youtu.be/dQw4w9WgXcQ")
            s.cast("http://192.0.2.5/film.mp4", title="Film")
        launch.assert_called_once_with("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(play.call_args.args[1:], ("http://192.0.2.5/film.mp4", "Film", "video/mp4"))
        self.assertEqual(self.catt, [])

    def test_a_samsung_opens_youtube_in_its_app_and_a_page_in_its_browser(self):
        s, _h, r = self.hub(SAMSUNG)
        r.launch = mock.Mock(return_value=True)
        s.cast("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(r.launch.call_args_list, [mock.call("111299001912", 2, "v=dQw4w9WgXcQ")])
        s.cast("https://example.com/page")
        self.assertEqual(r.launch.call_args.args, (SV.BROWSER_APP, 4, "https://example.com/page"))
        self.assertEqual(self.catt, [])

    def test_an_lg_that_is_gone_takes_no_film(self):
        r = self.state(LG).sv.net["webos"]
        with mock.patch.object(r, "_request", return_value=False), self.assertRaises(RuntimeError):
            r.play("http://192.0.2.5/film.mp4", "Film", "video/mp4")

    def test_the_token_a_samsung_gives_is_kept(self):
        """Without it the TV asks "allow this device?" at every start."""
        h = self.state(TV_A).sv
        r = h.samsung
        r.tv = dict(SAMSUNG)
        r._plain = r._tried_plain = True                      # no socket here: nothing to read a certificate from
        with mock.patch.object(r, "request_apps"):
            r._on_message(json.dumps({"event": "ms.channel.connect", "data": {"token": "12345678"}}))
        self.assertEqual(SV.KV.fetch(r.tokens, SAMSUNG), "12345678")
        r.tv = None


class OnlyAndroid(HubCase):
    """These TVs have no ADB: "Connection… → step 3" was a way to nowhere."""

    def test_dimming_screenshot_and_live(self):
        fetch = mock.patch.object(A.fling_tools, "need_adb", side_effect=AssertionError("adb is fetched for a TV without ADB"))
        fetch.start(); self.addCleanup(fetch.stop)
        for tv in (SAMSUNG, LG, ROKU):
            s, _h, _r = self.hub(tv)
            R.controller(s).set_dim(40)
            self.assertEqual(s.last_error, SV.ONLY_ANDROID)
            s._set(last_error=None)
            s.tv_screenshot(show=False)
            self.assertTrue(spin(lambda: s.last_error), tv["kind"])
            self.assertEqual(s.last_error, SV.ONLY_ANDROID)
            s._set(last_error=None)
            s.screen.open("screen")
            self.assertTrue(spin(lambda: s.last_error and s.last_error != s.screen.CONNECTING), tv["kind"])
            self.assertEqual(s.last_error, SV.ONLY_ANDROID)

    def test_an_apk(self):
        """It said so only after ADB was downloaded. On an Android TV the first install still fetches it."""
        with mock.patch.object(A.fling_tools, "need_adb", return_value="404") as fetch:
            for tv in (SAMSUNG, LG, ROKU):
                s, _h, _r = self.hub(tv)
                self.told.clear()
                s.tv_install_apk(["app.apk"])
                self.assertTrue(spin(lambda: s.last_error), tv["kind"])
                self.assertEqual(s.last_error, SV.ONLY_ANDROID)
                self.assertFalse([x for x in self.told if "Устанавливаю" in x])
                with mock.patch.object(A.fling_catalog, "_STATE", [s]):                 # "Install Tailscale on the TV"
                    self.assertEqual(A.fling_catalog.ADB_READY(tv["ip"]), SV.ONLY_ANDROID)
                fetch.assert_not_called()
            for tv in (TV_A, KODI):
                fetch.reset_mock()
                s = self.state(tv)
                s.tv_install_apk(["app.apk"])
                self.assertTrue(spin(lambda: s.last_error))
                self.assertIn("ADB", s.last_error)
                fetch.assert_called_once()
                with mock.patch.object(A.fling_catalog, "_STATE", [s]):
                    self.assertIn("ADB", A.fling_catalog.ADB_READY(tv["ip"]))

    def test_an_android_tv_is_still_told_about_adb(self):
        s = self.state(TV_A)
        with mock.patch.object(A.fling_tools, "need_adb", lambda said=None: "404"):       # nothing is downloaded here
            s.tv_screenshot(show=False)
            self.assertTrue(spin(lambda: s.last_error))
        self.assertIn("ADB", s.last_error)
        self.assertFalse(SV.no_adb(KODI))                     # a program, maybe on an Android TV box
        self.assertFalse(SV.no_adb(TV_A))

    def test_the_mouse_page(self):
        drawn = []

        class Painter(R.QPainter):
            def drawText(self, *a):
                drawn.append(a[-1])
                super().drawText(*a)
        if A.T is None:
            A.T = A.Theme(A.QApplication.instance(), {})
        for tv, want in ((LG, SV.ONLY_ANDROID), (TV_A, "Нужна отладка (ADB)")):
            pad = R.MousePad(self.state(tv))
            drawn.clear()
            with mock.patch.object(R, "QPainter", Painter):
                pad.grab()
            self.assertEqual(drawn[0], want)


class Tab(HubCase):
    def test_a_page_a_tv_cannot_open_is_not_called_castable(self):
        no, files = "Этот ТВ не открывает ссылки", "Этот ТВ не принимает файлы"
        for tv, page, video in ((PHILIPS, no, files), ({"kind": "viera", "ip": "192.0.2.35"}, no, None),
                                ({"kind": "dlna", "ip": "192.0.2.36"}, no, None), (MIRACAST, no, no),
                                (LG, None, None), (SAMSUNG, None, None), (KODI, None, None)):
            st = self.state(tv)
            st.device = dict(tv)                              # a Miracast one isn't kept between starts
            h = st.sv
            self.assertEqual((h.no_link("youtube"), h.no_link("maybe"), h.no_link("direct")), (page, page, video), tv["kind"])

    def test_the_same_kinds_really_cannot(self):
        """no_link is a list by hand: it has to be what the remotes do."""
        for kind, r in self.state(LG).sv.net.items():
            if kind in NT.KINDS:
                own = any("launch" in vars(c) for c in type(r).__mro__ if vars(c).get("kind") == kind)
                self.assertEqual(self.state({"kind": kind, "ip": "192.0.2.40"}).sv.no_link("youtube") is None, own, kind)


class TrayRow(HubCase):
    """Power, pause and mute on top of the tray menu. A Chromecast answered them with "enter the code
    from the TV's screen", which it never shows (it has a mute of its own); a Miracast display with nothing at all."""

    def keys(self, tv, casting=False):
        s = self.state(TV_A)
        s.device = tv and dict(tv)
        t = types.SimpleNamespace(_forget_old=lambda: None, state=s, menu=QMenu(), panel=mock.Mock(), toggle_notify=lambda: None)
        for n in ("_has_remote", "_remote_row"):
            setattr(t, n, types.MethodType(getattr(A.Tray, n), t))
        with mock.patch.object(A.State, "panel", "casting" if casting else "idle"), \
                mock.patch.object(A.State, "is_playing", True), mock.patch.object(A, "login_enabled", lambda: False):
            A.Tray.build_menu(t)
        if A.P.IS_LINUX:                                         # words there: the desktop draws the menu itself
            self.assertEqual(t.menu.findChildren(QToolButton), [])
            words = {A.tr(w): w for w in ("Питание", "Пауза", "Продолжить", "Без звука")}
            return [words[a.text()] for a in t.menu.actions() if a.text() in words]
        return [b.toolTip() for b in t.menu.findChildren(QToolButton)]

    def test_only_where_something_takes_them(self):
        cast = {"ip": "192.0.2.50", "name": "Speaker", "model": "Chromecast"}
        every = ["Питание", "Пауза", "Без звука"]
        for tv, casting, want in ((TV_A, False, every), (LG, False, every), (SAMSUNG, False, every), (None, False, []),
                                  (cast, False, ["Без звука"]), (cast, True, ["Пауза", "Без звука"]), (MIRACAST, False, [])):
            self.assertEqual(self.keys(tv, casting), want, tv)


class Refusals(HubCase):
    def test_a_samsung_that_takes_no_keys_says_so(self):
        """2014–2015 sets let the link up and answer every key with ms.error: the remote looked fine
        and did nothing."""
        s = self.state(SAMSUNG)
        r = s.sv.samsung
        r.state = "ready"
        with mock.patch.object(r, "sender", lambda: r.ws):
            r._on_message(json.dumps({"event": "ms.error", "data": {"message": "unrecognized method value : ms.remote.control"}}))
        self.assertEqual(s.last_error, "ТВ отклонил команду")


if __name__ == "__main__":
    unittest.main()
