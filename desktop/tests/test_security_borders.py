# SPDX-License-Identifier: MIT
"""What crosses from a stranger (a page's title, a TV's answer, a device on the Wi-Fi) into FlingPort, and
from FlingPort into a file given away: docs/threat-model.md. Local fakes only."""
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_motion as M  # noqa: E402
from PyQt6.QtCore import QPoint, QUrl  # noqa: E402
from PyQt6.QtGui import QColor, QPixmap  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QLabel, QMessageBox, QPushButton, QToolTip, QWidget  # noqa: E402

import fling_keys as KV  # noqa: E402
import fling_media as MEDIA  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_nowcard as NC  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_report as REP  # noqa: E402
import fling_samsung as SV  # noqa: E402

F, APP = M.F, M.APP
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
ME = "127.0.0.1"


@contextlib.contextmanager
def server(answer):
    """A fake TV: answer(path) → (code, headers, body). Gives (port, the paths asked for)."""
    asked = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            asked.append(self.path)
            code, head, body = answer(self.path)
            self.send_response(code)
            for k, v in head.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            with contextlib.suppress(OSError):
                self.wfile.write(body)
        do_POST = do_GET

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer((ME, 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_port, asked
    finally:
        srv.shutdown()
        srv.server_close()


class Titles(M.Base):
    """A title or a TV's name is text: Qt must not open the picture it names (on Windows a picture on
    //host/share gives that host the user's login hash)."""

    def setUp(self):
        super().setUp()
        d = tempfile.TemporaryDirectory(prefix="fling-sec-")
        self.addCleanup(d.cleanup)
        self.pic = os.path.join(d.name, "x.png").replace("\\", "/")
        pm = QPixmap(300, 200)
        pm.fill(QColor("#ff0000"))
        self.assertTrue(pm.save(self.pic))
        self.title = f"Film <img src='{self.pic}'>"

    def red(self, w) -> bool:
        img = w.grab().toImage()
        return any(img.pixelColor(x, y).name() == "#ff0000"
                   for x in range(0, img.width(), 7) for y in range(0, img.height(), 7))

    def tip(self, text) -> QWidget:
        QToolTip.showText(QPoint(10, 10), text)
        QTest.qWait(30)
        w = next(w for w in APP.topLevelWidgets() if w.inherits("QTipLabel") and w.isVisible())
        self.addCleanup(QToolTip.hideText)
        return w

    def test_the_fault_is_real(self):
        """Qt itself loads it: if this stops being so, the guard is no longer needed."""
        self.assertTrue(self.red(self.tip(self.title)))

    def test_tooltips(self):
        one = F.OneLine(12, plain=True)
        one.resize(30, 20)
        one.setText(self.title)
        name = F.NameLabel(12)
        name.resize(30, 20)
        name.setText(self.title)
        b, v = QPushButton(), QWidget()
        b.setToolTip(self.title)
        F.set_tip_verbatim(v, self.title)
        clamp = F.ClampLabel(12)
        clamp.resize(40, 20)
        clamp.setText(self.title)
        clamp.grab()
        for w in (one, name, b, v, clamp):
            with self.subTest(type(w).__name__):
                self.assertIn("Film", w.toolTip())
                self.assertFalse(self.red(self.tip(w.toolTip())))

    def test_ordinary_tooltips_are_untouched(self):
        w = QWidget()
        for t in ("Громкость 5 < 10 & ещё", "a\nb", ""):
            w.setToolTip(t)
            self.assertEqual(w.toolTip(), t)

    def test_labels_and_questions(self):
        self.assertFalse(self.red(self.show(F.label(self.title))))
        one = F.OneLine(12)
        one.resize(600, 220)
        one.setText(self.title)
        self.assertFalse(self.red(self.show(one)))
        box = QMessageBox()
        box.setText(self.title)
        box.setInformativeText(self.title)
        self.assertFalse(self.red(self.show(box)))

    def test_other_ways_to_name_a_file(self):
        for t in (f"<body background='{self.pic}'>Film", f"<p style=\"background-image: url({self.pic})\">Film</p>",
                  "<link rel=stylesheet href=//host/x.css>Film", f"<IMG\nsrc={self.pic}>Film"):
            l = QLabel()
            l.setText(t)
            self.assertIn("&lt;", l.text(), t)

    def test_the_programs_own_links_still_work(self):
        l = QLabel()
        t = '<a href="https://example.com">Site</a>'
        l.setText(t)
        self.assertEqual(l.text(), t)


class Cover(unittest.TestCase):
    def test_the_card_asks_only_the_web(self):
        for url in ("file:////192.0.2.66/share/a.png", "//192.0.2.66/a.png", "qrc:/x", "data:image/png,x"):
            nam, cards = mock.Mock(), []
            with mock.patch.object(F.Artwork, "nam", nam), mock.patch.object(NC, "wanted_now", lambda: True), \
                    mock.patch.object(NC, "NowCard", lambda *a: cards.append(a) or mock.Mock()):
                NC.show("T", "x", url, None, lambda: None)
            nam.get.assert_not_called()
            self.assertEqual(len(cards), 1, url)                 # told at once, without the cover


DESCRIPTION = """<root>{base}<device><friendlyName>Living room</friendlyName><service>
<serviceType>urn:schemas-upnp-org:service:RenderingControl:1</serviceType>
<controlURL>{control}</controlURL><SCPDURL>{scpd}</SCPDURL></service></device></root>"""


class HostileTv(unittest.TestCase):
    def test_a_local_file_is_never_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "secret.txt")
            with open(p, "w") as f:
                f.write("secret")
            with self.assertRaises(Exception):
                NT.http("GET", QUrl.fromLocalFile(p).toString())
        with self.assertRaises(Exception):
            NT.http("GET", "ftp://127.0.0.1:9/x", timeout=0.5)

    def test_a_redirect_stays_on_the_tv(self):
        with server(lambda p: (200, {}, b"inside")) as (inner, seen):
            to = {"/away": f"http://localhost:{inner}/admin", "/file": "file:///C:/x", "/here": "/there"}
            with server(lambda p: (302, {"Location": to[p]}, b"") if p in to else (200, {}, b"ok")) as (port, _):
                for p in ("/away", "/file"):
                    with self.assertRaises(NT.Refused):
                        NT.http("GET", f"http://{ME}:{port}{p}")
                self.assertEqual(seen, [])
                self.assertEqual(NT.http("GET", f"http://{ME}:{port}/here"), b"ok")

    def renderer(self, **kw):
        xml = DESCRIPTION.format(**{"base": "", "control": "/ctl", "scpd": "/scpd", **kw}).encode()
        volume = b"<stateVariable><name>Volume</name><minimum>0</minimum><maximum>50</maximum></stateVariable>"
        with server(lambda p: (200, {}, xml if p == "/d" else volume)) as (port, asked):
            import time
            return NT._renderer_at(ME, f"http://{ME}:{port}/d", time.monotonic() + 3), asked

    def test_volume_urls_are_the_tvs_own(self):
        rc, _ = self.renderer()
        self.assertEqual((rc["max"], rc["control"].endswith("/ctl")), (50, True))
        with server(lambda p: (200, {}, b"")) as (other, seen):
            rc, _ = self.renderer(scpd=f"http://localhost:{other}/x")
            self.assertEqual((rc["max"], seen), (100, []))
            self.assertIsNone(self.renderer(control=f"http://localhost:{other}/x")[0])
            self.assertIsNone(self.renderer(base=f"<URLBase>http://localhost:{other}/</URLBase>")[0])
            self.assertIsNone(self.renderer(control=f"file://{ME}/share/x")[0])
            self.assertEqual(seen, [])

    def test_an_endless_answer_is_cut(self):
        with server(lambda p: (200, {}, b"x" * (3 << 20))) as (port, _):
            self.assertLessEqual(len(SV.soap(f"http://{ME}:{port}/c", "Play")), 1 << 20)


class Report(unittest.TestCase):
    """What the zip for a public GitHub issue must not hold."""

    def test_bravia_key(self):
        conf = {"bravia_psk": {"192.0.2.20": "4711"}, "samsung": {"bravia_psk": "4711"}}
        self.assertNotIn("4711", json.dumps(REP._clean_obj(conf)))

    def test_what_was_watched(self):
        conf = {"history": [{"src": "https://example.com/private-film", "title": "Private film"}],
                "positions": {"https://example.com/private-film": [60, 7200, 1], "C:/Private film.mkv": [60, 7200, 1]}}
        got = REP._clean_obj(conf)
        self.assertNotIn("rivate", json.dumps(got))
        self.assertIn("1", str(got["history"]))                  # how many: that explains problems
        self.assertIn("2", str(got["positions"]))

    def test_the_youtube_link(self):
        conf = {"yt_lounge": {"version": 1, "screenId": "s3cretscreen", "deviceId": "d3vice", "refreshToken": "r3fresh"},
                "yt_lounge_tv": {"name": "TV", "ip": "192.0.2.20"}}
        got = json.dumps(REP._clean_obj(conf))
        for bad in ("s3cretscreen", "d3vice", "r3fresh"):
            self.assertNotIn(bad, got)
        self.assertIn("192.0.2.20", got)

    def test_what_was_typed_into_the_adb_console(self):
        got = json.dumps(REP._clean_obj({"adb_history": ["pair 192.0.2.20:37000 482913", "shell input text hunter22"]}))
        self.assertNotIn("482913", got)
        self.assertNotIn("hunter22", got)
        log = "a\nadb console: pair 192.0.2.20:37000 482913 → 0\nadb console: shell input text hunter22 → 0\nb\n"
        self.assertEqual(REP.clean(log), "a\nadb console: pair → 0\nadb console: shell → 0\nb\n")

    def test_the_user_name_in_any_spelling(self):
        for home in ("C:\\Users\\Jane Roe", "C:\\Users\\jr", "/home/jane"):
            user = re.split(r"[\\/]", home)[-1]
            with mock.patch.object(os.path, "expanduser", lambda p, h=home: h), \
                    mock.patch.object(os.path, "basename", lambda p: re.split(r"[\\/]", p)[-1]):
                for t in (home + "/Videos/a.mkv", repr(home + "\\Videos\\a.mkv"), json.dumps({home + "\\a": home}),
                          home.replace("\\", "/") + "/a", home.lower() + "/a", f"\\\\?\\{home}\\a"):
                    self.assertNotIn(user.lower(), REP.clean(t).lower(), t)

    def test_names_inside_names(self):
        self.assertNotIn("person@example.com", json.dumps(REP._clean_obj({"x": {"person@example.com": 1}})))

    def test_logins_in_links(self):
        for t, bad in (("https://jane:hunter22@example.com/a.m3u8", "hunter22"),
                       ("http://jane:hunter22@192.0.2.9:8080/a", "hunter22"),
                       ("https://example.com/a?X-Amz-Signature=abcdef0123&x=1", "abcdef0123"),
                       ("https://example.com/a?username=jane1&password=hunter22", "hunter22"),
                       ("https://example.com/a?hdnts=exp=1~hmac=abcdef0123", "abcdef0123")):
            self.assertNotIn(bad, REP.clean(t))
        self.assertIn("v=aqz-KE-bpKQ", REP.clean("https://www.youtube.com/watch?v=aqz-KE-bpKQ"))


class ThisComputer(unittest.TestCase):
    def test_linux_copies_are_not_in_the_shared_tmp(self):
        self.assertEqual(MEDIA.tmp_folder(True), os.path.join(P.CACHE, "cast"))
        self.assertTrue(MEDIA.tmp_folder(False).startswith(tempfile.gettempdir()))

    def test_a_title_is_not_an_option_of_notify_send(self):
        with mock.patch.object(P, "IS_LINUX", True), mock.patch.object(P, "_notifier", None), \
                mock.patch.object(P, "popen") as run:
            P.notify("text", "--hint=string:x:y")
        a = run.call_args[0][0]
        self.assertLess(a.index("--"), a.index("--hint=string:x:y"))


class ReleaseKey(unittest.TestCase):
    """The release key's password is in the environment of the two signing calls only, not of pip, cargo and
    the other programs of the build."""

    def test_only_the_signing_calls_get_it(self):
        for name in ("build.ps1", "release.ps1"):
            with open(os.path.join(ROOT, "windows", name), encoding="utf-8") as f:
                lines = [l.split("#")[0] for l in f.read().splitlines()]
            has = False
            for i, l in enumerate(lines, 1):
                if re.search(r"\$env:FLING_SIGN_PASSWORD\s*=", l):
                    has = True
                if re.search(r"Remove-Item Env:FLING_SIGN_PASSWORD", l):
                    has = False
                run = re.search(r"\bExec \S+|^\s*(?:try \{ )?& \S+|\bgh (?:run|release)\b|\bgit -C\b", l)
                if run and has:
                    self.assertRegex(l, r"fling-sign\.exe|build\.ps1", f"{name}:{i}")


CAST = """
import sys, time, urllib.request, urllib.error, socket
sys.path.insert(0, sys.argv[1])
import fling_cast_files
if sys.argv[4] == "guard":
    fling_cast_files.guard()
from catt import cli, stream_info, subs_info
s = stream_info.StreamInfo.__new__(stream_info.StreamInfo)
with socket.socket() as k:
    k.bind(("127.0.0.1", 0)); port = k.getsockname()[1]
s.local_ip, s.port, s._local_file, s.is_local_file = "127.0.0.1", port, sys.argv[2], True
once = sys.argv[3] == "once"
if once:
    v = subs_info.SubsInfo.__new__(subs_info.SubsInfo)
    v.local_ip, v.port, v.local_subs, v.file = "127.0.0.1", port, True, sys.argv[2]
    url = v.url
else:
    url = s.video_url
t = cli.create_server_thread(sys.argv[2], "127.0.0.1", port, "video/mp4", single_req=once)
time.sleep(.5)
def ask(u, **h):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except OSError as e:
        return type(e).__name__, b""
base = "http://127.0.0.1:%d" % port
if sys.argv[4] == "guard":
    idle = socket.create_connection(("127.0.0.1", port))          # says nothing, holds on
print([ask(base + p)[0] for p in ("/", "/?loaded_from_catt", "/?loaded_from_catt&x")])
print(ask(url), ask(url, Range="bytes=2-4") if not once else "")
print(sys.argv[2] in url)
t.join(3)
print(t.is_alive())
"""


class CastFile(unittest.TestCase):
    """The file cast to the TV, served by the real catt in a child process."""

    def cast(self, how, guard="guard"):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "film.mp4")
            with open(p, "wb") as f:
                f.write(b"0123456789")
            r = subprocess.run([sys.executable, "-c", CAST, os.path.join(ROOT, "desktop"), p, how, guard],
                               stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.splitlines()

    def test_the_fault_is_real(self):
        """catt alone gives the file to whoever asks: when this fails, the guard is no longer needed."""
        self.assertEqual(self.cast("film", "none")[0], "[200, 200, 200]")

    def test_only_with_the_address_the_tv_was_given(self):
        others, tv, path, _ = self.cast("film")
        self.assertEqual(others, "[404, 404, 404]")
        self.assertEqual(tv, "(200, b'0123456789') (206, b'234')")
        self.assertEqual(path, "False")

    def test_a_stranger_does_not_use_up_the_photo(self):
        others, tv, path, alive = self.cast("once")
        self.assertEqual((others, path, alive), ("[404, 404, 404]", "False", "False"))
        self.assertTrue(tv.startswith("(200, b'0123456789')"), tv)

    def test_the_media_window_asks_for_it(self):
        with mock.patch.object(P, "FROZEN", False):
            self.assertIn("--catt", P.catt_cmd("catt", ["cast"], files=True))
            self.assertEqual(P.catt_cmd("catt", ["scan"]), ["catt", "scan"])


class Impostor(unittest.TestCase):
    """A device that says it has the TV's MAC doesn't get that TV's token (fling_tvtrust; more in test_tvtrust)."""

    def test_a_claimed_mac_does_not_get_the_token(self):
        with tempfile.TemporaryDirectory() as d:
            v = KV.Vault(d)
            s = KV.Store(v, "samsung")
            s.put({"ip": "192.0.2.20", "mac": "02:00:00:00:00:01", "name": "Living room"}, "12345678")
            self.assertIsNone(s.fetch({"ip": "192.0.2.66", "mac": "02:00:00:00:00:01"}))


if __name__ == "__main__":
    unittest.main()
