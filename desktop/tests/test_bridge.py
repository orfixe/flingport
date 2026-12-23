# SPDX-License-Identifier: MIT
"""The local bridge for the browser extensions (fling_bridge): only extensions and local
tools get in, bodies are bounded, and the update setup is checked again before it runs.
Run: python -m unittest discover -s desktop/tests"""
import http.client
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_bridge as B  # noqa: E402
import fling_peer as PEER  # noqa: E402


class BridgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls = []

        def handler(path, body):
            cls.calls.append((path, body))
            return {"ok": True, "path": path}
        cls.br = B.BrowserBridge(handler, lambda f: f(), port=0)
        assert cls.br.start()
        cls.port = cls.br.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.br.stop()

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": host or f"127.0.0.1:{self.port}", **(headers or {})}
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, (json.loads(data) if data else None), r

    def post(self, body=b'{"action":"stop"}', **h):
        return self.req("POST", "/v1/action", body, {"X-Fling": "1", "Content-Type": "application/json", **h})

    def test_ping_local_tool(self):
        st, js, _ = self.req("GET", "/v1/ping")
        self.assertEqual((st, js["ok"]), (200, True))

    def test_dns_rebinding_host_refused(self):
        self.assertEqual(self.req("GET", "/v1/ping", host=f"evil.example:{self.port}")[0], 403)

    def test_web_origin_refused(self):
        self.assertEqual(self.req("GET", "/v1/status", headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.post(Origin="https://evil.example")[0], 403)
        st, _, _ = self.req("OPTIONS", "/v1/action", headers={"Origin": "https://evil.example",
                                                              "Access-Control-Request-Method": "POST"})
        self.assertEqual(st, 403)
        # a sandboxed page sends Origin: null: no preflight is granted to it
        self.assertEqual(self.req("OPTIONS", "/v1/action", headers={"Origin": "null"})[0], 403)

    def test_extension_origin(self):
        o = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        st, js, r = self.post(Origin=o)
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Access-Control-Allow-Origin"), o)

    def test_post_needs_custom_header(self):
        st, _, _ = self.req("POST", "/v1/action", b'{"action":"stop"}', {"Content-Type": "text/plain"})
        self.assertEqual(st, 403)

    def test_body_limits(self):
        # the server answers 413 and closes without reading the body; on Windows the client can
        # see the reset before it reads the answer. Refused either way.
        try:
            status = self.post(b"x" * (B.MAX_BODY + 1))[0]
        except (ConnectionError, http.client.HTTPException):
            status = 413
        self.assertEqual(status, 413)
        self.assertEqual(self.post(b"[1,2]")[0], 400)
        self.assertEqual(self.post(b"{bad")[0], 400)

    def test_chunked_refused(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(f"POST /v1/action HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nX-Fling: 1\r\n"
                  "Transfer-Encoding: chunked\r\n\r\n".encode()
                  + b"0\r\n\r\n")
        data = s.recv(4096)
        s.close()
        self.assertIn(b" 411 ", data.split(b"\r\n", 1)[0] + b" ")

    def test_what_a_page_loads_without_asking(self):
        """<img>, <script>, <iframe>: no Origin comes with them, only the browser's Sec-Fetch."""
        n = len(self.calls)
        for mode in ("no-cors", "navigate"):
            h = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": mode}
            self.assertEqual(self.req("GET", "/v1/status", headers=h)[0], 403)
        self.assertEqual(len(self.calls), n)                      # FlingPort was not even asked
        for h in ({"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors"},                  # Chrome's extension
                  {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors", "Origin": "null"},     # Firefox's
                  {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate"}):             # typed into the address bar
            self.assertEqual(self.req("GET", "/v1/ping", headers=h)[0], 200, h)
        _, _, r = self.req("GET", "/v1/ping")
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")

    def test_half_an_emoji(self):
        """A title cut in the middle of a surrogate pair can't be written as UTF-8."""
        self.assertEqual(self.post(b'{"action":"cast","title":"ok \\ud83d","a":["\\udc00"],"b":"\\ud83d\\ude00"}')[0], 200)
        got = self.calls[-1][1]
        self.assertEqual((got["title"], got["a"], got["b"]), ("ok ?", ["?"], "\U0001F600"))
        json.dumps(got, ensure_ascii=False).encode("utf-8")

    def test_thousands_of_brackets(self):
        self.assertEqual(self.post(b'{"a":' + b"[" * 60000)[0], 400)
        self.assertEqual(self.post()[0], 200)

    def test_a_body_on_a_get_is_not_the_next_request(self):
        inner = f"POST /v1/action HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nX-Fling: 1\r\nContent-Length: 2\r\n\r\n{{}}"
        n = len(self.calls)
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(f"GET /v1/ping HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nContent-Length: {len(inner)}\r\n\r\n{inner}".encode())
        try:
            while s.recv(4096):
                pass
        except ConnectionError:
            pass
        s.close()
        self.assertEqual([p for p, _ in self.calls[n:]], ["/v1/ping"])

    def test_unknown_path(self):
        self.assertEqual(self.req("GET", "/etc/passwd")[0], 404)
        self.assertEqual(self.post(b"{}", )[0], 200)
        self.assertEqual(self.req("POST", "/v1/../x", b"{}", {"X-Fling": "1"})[0], 404)


class WhoAsks(unittest.TestCase):
    """127.0.0.1 is shared by all accounts of the computer."""
    def setUp(self):
        self.calls = []
        self.br = B.BrowserBridge(lambda p, b: self.calls.append(p) or {"ok": True, "app": "fling"}, lambda f: f(), port=0)
        self.assertTrue(self.br.start())
        self.addCleanup(self.br.stop)

    def ping(self, timeout=10):
        c = http.client.HTTPConnection("127.0.0.1", self.br.port, timeout=timeout)
        c.request("GET", "/v1/ping")
        r = c.getresponse()
        c.close()
        return r.status

    @unittest.skipUnless(sys.platform == "win32" or sys.platform.startswith("linux"), "asks the system")
    def test_this_very_program_is_found(self):
        got = []
        look = lambda c, s: got.append((PEER.program(c, s), real(c, s))) or True      # noqa: E731
        real = PEER.same_account
        with mock.patch.object(PEER, "same_account", look):
            self.assertEqual(self.ping(), 200)
        self.assertIn("python", got[0][0])
        self.assertIs(got[0][1], True)

    @unittest.skipUnless(sys.platform == "win32", "Windows sessions")
    def test_another_account_is_refused_even_the_ping(self):
        mine = PEER._windows_session(os.getpid())
        for theirs, status in ((mine + 1, 403), (0, 200), (mine, 200)):
            with mock.patch.object(PEER, "_windows_session", lambda pid, t=theirs: mine if pid == os.getpid() and self.me() else t):
                self.asked = 0
                self.assertEqual(self.ping(), status)
        self.assertEqual(len(self.calls), 2)

    def me(self):
        """The first look is at the other end, the second at FlingPort: here both are this process."""
        self.asked += 1
        return self.asked == 2

    def test_linux_table(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "tcp"), "w") as f:
                f.write("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
                        "   0: 0100007F:B9FD 0100007F:C350 01 00000000:00000000 00:00000000 00000000  1000        0 111 1\n"
                        "   1: 0100007F:C350 0100007F:B9FD 01 00000000:00000000 00:00000000 00000000  1001        0 222 1\n")
            self.assertEqual(PEER._linux_row(0xC350, 47613, d), (1001, "222"))
            self.assertIsNone(PEER._linux_row(1, 47613, d))

    def test_silent_connections_make_room(self):
        held = []
        self.addCleanup(lambda: [s.close() for s in held])
        for _ in range(B.MAX_CLIENTS + 4):
            held.append(socket.create_connection(("127.0.0.1", self.br.port), timeout=5))
            time.sleep(0.02)
        t = time.monotonic()
        self.assertEqual(self.ping(), 200)
        self.assertLess(time.monotonic() - t, 3)


class BusyTest(unittest.TestCase):
    def test_what_was_answered_busy_does_not_happen_later(self):
        ran, jobs = [], []
        br = B.BrowserBridge(lambda p, b: ran.append(p) or {}, jobs.append, port=0)      # the window hangs
        with self.assertRaises(TimeoutError):
            br._call("/v1/action", {}, timeout=0.05)
        jobs[0]()                                                                        # …and wakes up
        self.assertEqual(ran, [])
        br.run_on_ui = lambda f: f()
        br._call("/v1/action", {})
        self.assertEqual(ran, ["/v1/action"])


class UpdateRecheckTest(unittest.TestCase):
    def test_swapped_setup_never_runs(self):
        import fling_update as U
        with tempfile.TemporaryDirectory() as d, mock.patch.object(U, "DIR", d):
            setup = os.path.join(d, "Fling-Setup-9.9.9.exe")
            with open(setup, "wb") as f:
                f.write(b"good")
            with mock.patch.object(U, "_signed_sha", return_value=U._sha256(setup)):
                U.recheck("9.9.9", setup)                       # unchanged: fine
                with open(setup, "wb") as f:
                    f.write(b"evil")
                with self.assertRaises(OSError):
                    U.recheck("9.9.9", setup)
                with self.assertRaises(OSError):                # not the downloaded path
                    U.recheck("9.9.9", os.path.join(d, "..", "Fling-Setup-9.9.9.exe"))


class PortTest(unittest.TestCase):
    """Never in another program's way: a busy port is skipped, never shared."""

    def _free_base(self):
        # SPARE_PORTS free ports in a row, high up (not the real 47613 a running FlingPort may hold)
        for base in range(52000, 60000, 37):
            socks = []
            try:
                for p in range(base, base + B.SPARE_PORTS):
                    s = socket.socket(); s.bind(("127.0.0.1", p)); socks.append(s)
                return base
            except OSError:
                continue
            finally:
                for s in socks:
                    s.close()
        self.skipTest("no free port range")

    def test_busy_port_moves_to_the_next(self):
        base = self._free_base()
        other = socket.socket()
        other.bind(("0.0.0.0", base))        # another program, on every address
        other.listen(1)
        try:
            br = B.BrowserBridge(lambda p, b: {"ok": True, "app": "fling"}, lambda f: f(), port=base)
            self.assertTrue(br.start())
            try:
                self.assertEqual(br.port, base + 1)
            finally:
                br.stop()
        finally:
            other.close()

    def test_fixed_port_busy_gives_up(self):
        base = self._free_base()
        other = socket.socket()
        other.bind(("127.0.0.1", base))
        other.listen(1)
        try:
            br = B.BrowserBridge(lambda p, b: {"ok": True}, lambda f: f(), port=base, fixed=True)
            self.assertFalse(br.start())
            self.assertIn(str(base), br.error)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
