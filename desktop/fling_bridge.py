# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Local bridge between the FlingPort browser extensions (Chrome, Edge, Firefox,
Safari) and the desktop app.

A tiny HTTP server on 127.0.0.1 only.  It accepts requests from browser
*extensions* and local tools, never from web pages:

* the Host header must be 127.0.0.1:<port> or localhost:<port> (defeats DNS rebinding);
* a request that carries an Origin must come from an extension origin
  (chrome-extension://, moz-extension://, safari-web-extension://);
* POST needs the custom header ``X-Fling: 1`` and a JSON body, so a web page
  can't even send a "simple" cross-site request without a CORS preflight —
  and preflights from web origins are refused;
* what a page can load without asking (an image, a script, a frame: no Origin is sent) is refused
  by the browser's own Sec-Fetch headers, so a page can't tell that FlingPort is here from an answer;
* an extension FlingPort doesn't know is refused and the person is asked about it (fling_extgate);
* headers alone are not believed: an extension may rewrite its own (declarativeNetRequest). A browser's
  request without the browser's marks is refused, and so is another account of this computer (fling_peer).
  Not stopped: an extension that puts the ID of an allowed one in its Origin, if it knows that ID;
* there is no token: another program of this user could read one from the settings anyway. So any
  local program can do what the extension can: the handler takes web addresses only, never a path
  (fling_browser);
* optionally (``allowed_ids`` on the handler, from ``bridge_extension_ids`` in
  fling.json) only the listed extension IDs are accepted.  Chrome / Edge IDs are
  fixed per store listing; Firefox and Safari use a random UUID per install, and Firefox may send
  "Origin: null" in its place, which this list can't tell from a local tool.

Requests are handled on the server thread; ``handler(path, body)`` is called
on the Qt thread through ``run_on_ui`` and its dict result is sent back as JSON.

Never in another program's way: the port is taken exclusively (Windows
SO_EXCLUSIVEADDRUSE — no sharing a port with a program bound to 0.0.0.0 or with
SO_REUSEADDR), and when 47613 is busy the next free one of PORTS is used. The
extension finds Fling by asking each of PORTS for /v1/ping and talks only to the one
that answers ``"app": "fling"`` — another program on the port gets nothing but that GET.
A port set by hand (``bridge_port``) is used alone.
"""
from __future__ import annotations

import io
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fling_peer as PEER
from fling_extgate import NAMELESS

DEFAULT_PORT = 47613
READS = ("/v1/status", "/v1/recent")      # with POST too: only a POST carries the extension's name
SPARE_PORTS = 10                  # 47613…47622: the extension looks for FlingPort on the same range
EXTENSION_SCHEMES = ("chrome-extension://", "moz-extension://", "safari-web-extension://",
                     "extension://")          # Edge uses chrome-extension:// too; "extension://" is future-proofing
MAX_BODY = 64 * 1024
MAX_CLIENTS = 16                  # connections served at once; more wait for a free slot


def whole(v):
    """JSON may carry half of a surrogate pair (an emoji a title was cut in): it can't be written
    as UTF-8, so one such title kept in the settings stopped every later save of them."""
    if isinstance(v, str):
        return v.encode("utf-8", "replace").decode("utf-8") if any("\ud800" <= c <= "\udfff" for c in v) else v
    if isinstance(v, dict):
        return {whole(k): whole(x) for k, x in v.items()}
    if isinstance(v, list):
        return [whole(x) for x in v]
    return v


class _Reader(io.RawIOBase):
    """Reads a connection until it is over, silent for `timeout` seconds, or its place is needed (_Server.waiting).
    In short waits: Windows doesn't wake a thread that waits for bytes when its socket is shut from here."""
    def __init__(self, handler):
        self.h = handler

    def readable(self):
        return True

    def readinto(self, b):
        h, until = self.h, time.monotonic() + self.h.timeout
        try:
            while h.connection in h.server.waiting:
                h.connection.settimeout(0.25)
                try:
                    return h.connection.recv_into(b)
                except TimeoutError:
                    if time.monotonic() > until:
                        raise
        finally:
            h.connection.settimeout(h.timeout)
        return 0


class _Handler(BaseHTTPRequestHandler):
    server_version = "Fling"
    protocol_version = "HTTP/1.1"
    timeout = 30                  # an idle kept-alive connection (or a short body) can't hold a thread forever

    def log_message(self, fmt, *args):          # keep the app log quiet
        pass

    def _origin_ok(self) -> tuple[bool, str | None]:
        origin = self.headers.get("Origin")
        if not origin or origin == "null":
            # No Origin: a local tool (curl, `fling` CLI).  A Safari/Firefox extension
            # background page may also omit it, or send "null" in place of its UUID.
            return True, None
        if not origin.startswith(EXTENSION_SCHEMES):
            return False, origin
        allowed = getattr(self.server, "allowed_ids", ())
        if allowed:
            ext_id = origin.split("://", 1)[1].split("/", 1)[0].lower()
            if ext_id not in allowed:
                return False, origin
        return True, origin

    def setup(self):
        super().setup()
        self.rfile = io.BufferedReader(_Reader(self))
        # asked before anything is read: a program that ends right after sending can't be looked up any more
        self.ours = PEER.same_account(self.client_address[1], self.server.server_address[1])

    def _program(self) -> str:
        return PEER.program(self.client_address[1], self.server.server_address[1])

    def _page_load(self) -> bool:
        """An <img>, <script>, <iframe> or link of a web page. A page can't change these headers;
        an extension's fetch() says "cors", a local tool says nothing."""
        return (self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site")
                and self.headers.get("Sec-Fetch-Mode") in ("no-cors", "navigate"))

    def _refused(self, origin, body=None) -> bool:
        """An extension nobody has allowed: answered here. A browser says Sec-Fetch-Site, a local tool doesn't."""
        gate = getattr(self.server, "gate", None)
        named = bool(origin)
        if gate is None:
            return False
        if not named and self.headers.get("Sec-Fetch-Site") is None:
            if self._program() not in PEER.BROWSERS:
                return False
            self._send(403, gate.refusal(), origin)      # an extension took the marks away to pass for a tool
            return True
        who = origin.split("://", 1)[1].split("/", 1)[0].lower() if named else \
            "null" if self.command == "POST" else NAMELESS
        if gate.check(who, self.headers.get("User-Agent") or "", self._program):
            path = self.path.split("?", 1)[0]
            if self.command == "POST" and (path in READS or path == "/v1/tab" and (body or {}).get("reads") == "post"):
                gate.named()
            return False
        if who == NAMELESS and self.path.split("?", 1)[0] == "/v1/status":
            self._send(200, gate.older(), origin)
        else:
            self._send(403, gate.refusal(who), origin)
        return True

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        port = self.server.server_address[1]
        return host in (f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}")

    def _send(self, code: int, obj: dict | None, origin: str | None = None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(code)
        if code >= 400:
            # a refused POST leaves its body unread: on a kept-alive connection those bytes
            # would be parsed as the next request
            self.close_connection = True
            self.send_header("Connection", "close")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if obj is not None:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _guard(self) -> tuple[bool, str | None]:
        if not self._host_ok():
            self._send(403, {"ok": False, "error": "bad host"})
            return False, None
        if not self.ours:
            # the extension looks on, and finds the FlingPort of its own account on the next port
            self._send(403, {"ok": False, "error": "another account of this computer"})
            return False, None
        ok, origin = self._origin_ok()
        if not ok or self._page_load():
            self._send(403, {"ok": False, "error": "origin not allowed"})
            return False, None
        return True, origin

    def do_OPTIONS(self):
        if not self._host_ok():
            self._send(403, None)
            return
        ok, origin = self._origin_ok()
        if not ok or not origin:
            self._send(403, None)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Fling")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        ok, origin = self._guard()
        if not ok:
            return
        path = self.path.split("?", 1)[0]
        if self.headers.get("Content-Length", "0") != "0" or self.headers.get("Transfer-Encoding"):
            self.close_connection = True        # a body nobody reads: not the next request (see _send)
        if path not in ("/v1/ping", "/v1/status", "/v1/actions", "/v1/recent"):
            self._send(404, {"ok": False, "error": "not found"}, origin)
            return
        if path == "/v1/ping" and getattr(self.server, "gate", None) and self.headers.get("Sec-Fetch-Site") is not None:
            self._send(200, {"ok": True, "app": "fling"}, origin)      # who is here, and nothing about the TV
            return
        if self._refused(origin):
            return
        self._dispatch(path, {}, origin)

    def do_POST(self):
        ok, origin = self._guard()
        if not ok:
            return
        if self.headers.get("X-Fling") != "1":
            self._send(403, {"ok": False, "error": "missing X-Fling header"}, origin)
            return
        if self.headers.get("Transfer-Encoding"):
            # only Content-Length bodies: a chunked body left unread would be parsed as the
            # next request on this kept-alive connection
            self._send(411, {"ok": False, "error": "Content-Length required"}, origin)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            self._send(413, {"ok": False, "error": "body too large"}, origin)
            return
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
            body = whole(body)
        except (ValueError, RecursionError):        # RecursionError: thousands of brackets
            self._send(400, {"ok": False, "error": "JSON object expected"}, origin)
            return
        path = self.path.split("?", 1)[0]
        if path not in ("/v1/action", "/v1/tab", *READS):
            self._send(404, {"ok": False, "error": "not found"}, origin)
            return
        if self._refused(origin, body):
            return
        self._dispatch(path, body, origin)

    def _dispatch(self, path, body, origin):
        try:
            self.server.waiting.pop(self.connection, None)       # at work: not to be cut off
            result = self.server.call(path, body)
            # a request FlingPort does not carry out says why: {"ok": false, "error", "code", "http": 400}
            status = result.pop("http", 200) if isinstance(result, dict) else 200
            self._send(status if isinstance(status, int) and 200 <= status < 500 else 200, result, origin)
        except TimeoutError:
            self._send(503, {"ok": False, "error": "FlingPort is busy"}, origin)
        except Exception as e:
            self._send(500, {"ok": False, "error": str(e) or type(e).__name__}, origin)
        finally:
            self.server.waiting[self.connection] = True          # the newest again


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def server_bind(self):
        # Windows lets a second program bind 127.0.0.1:<port> next to one bound to 0.0.0.0:<port>
        # (and SO_REUSEADDR even lets it steal connections): exclusive use, or a clean failure
        ex = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if ex is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, ex, 1)
        super().server_bind()

    def __init__(self, *a, **k):
        self.waiting = {}                   # connections nobody works for now, the oldest first
        super().__init__(*a, **k)
        # one thread per connection, but never more than MAX_CLIENTS: a local program
        # opening thousands of idle connections can't pile up threads in FlingPort
        self._slots = threading.BoundedSemaphore(MAX_CLIENTS)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            # full: the one that has been silent (or dripping bytes) longest makes room
            self.waiting.pop(next(iter(list(self.waiting)), None), None)
            if not self._slots.acquire(timeout=5):
                self.shutdown_request(request)      # all at work: drop this one, keep serving
                return
        self.waiting[request] = True
        try:
            super().process_request(request, client_address)
        except Exception:
            self.waiting.pop(request, None)
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.waiting.pop(request, None)
            self._slots.release()

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return                      # a browser closed the popup mid-request: not an error
        super().handle_error(request, client_address)


def _listening(port: int) -> bool:
    """Something on this computer already accepts connections on the port. Windows would still let
    FlingPort bind 127.0.0.1:<port> next to a program listening on 0.0.0.0:<port>, and connections
    would then go to either one — so a port someone answers on is left alone."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


class BrowserBridge:
    """Start with ``start()``; ``run_on_ui(fn)`` must execute fn on the Qt thread."""

    def __init__(self, handler, run_on_ui, port: int = DEFAULT_PORT, fixed: bool = False):
        self.handler = handler
        self.run_on_ui = run_on_ui
        self.port = port              # the one asked for; after start(): the one in use
        self.fixed = fixed            # a port set by hand: that one or none
        self.httpd = None
        self.error = None

    def _call(self, path, body, timeout=4.0):
        done = threading.Event()
        lock = threading.Lock()
        box = {}

        def job():
            with lock:
                if box.get("late"):         # "busy" was the answer: a press must not work a minute later
                    return
                box["started"] = True
            try:
                box["r"] = self.handler(path, body)
            except Exception as e:      # reported to the extension, not swallowed
                box["e"] = e
            finally:
                done.set()
        self.run_on_ui(job)
        if not done.wait(timeout):
            with lock:
                box["late"] = not box.get("started")
            raise TimeoutError
        if "e" in box:
            raise box["e"]
        return box["r"]

    def start(self) -> bool:
        tries = [self.port] if self.fixed or self.port == 0 else \
            list(range(self.port, self.port + SPARE_PORTS))
        busy = []
        for port in tries:
            if port and _listening(port):
                busy.append(f"{port}: another program listens there")
                continue
            try:
                self.httpd = _Server(("127.0.0.1", port), _Handler)
                break
            except OSError as e:
                busy.append(f"{port}: {e}")
        else:
            self.error = "; ".join(busy) or f"port {self.port}: busy"
            print("bridge: no free port —", self.error, flush=True)
            return False
        if busy:
            print(f"bridge: {len(busy)} port(s) taken by other programs, using the next free one", flush=True)
        self.port = self.httpd.server_address[1]
        self.httpd.call = self._call
        self.httpd.allowed_ids = tuple(getattr(self.handler, "allowed_ids", ()) or ())
        self.httpd.gate = getattr(self.handler, "gate", None)
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="fling-bridge").start()
        print(f"bridge: listening on 127.0.0.1:{self.port}", flush=True)
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
