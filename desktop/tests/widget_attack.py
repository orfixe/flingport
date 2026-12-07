# SPDX-License-Identifier: MIT
"""Not a test by itself: test_widget_engine runs it in a process of its own.

    python widget_attack.py <webview2|qt> <all|filter|proxy|hang|again>

A module that tries to get out is put into the real web view, and what it reached is printed as
JSON. "all": every rule in place. "filter": without the Content-Security-Policy. "proxy": without
the policy and the request filter, the proxy alone. Nothing here leaves this computer: the two
"internet" hosts are a TLS server on 127.0.0.1 that only the proxy's `connect` knows about."""
import datetime
import http.server
import json
import os
import socket
import ssl
import sys
import tempfile
import threading

ENGINE, MODE = sys.argv[1:3]
HOME = tempfile.mkdtemp(prefix="fling-test-")
os.environ["FLING_PROFILE"] = HOME
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fling_platform as P  # noqa: E402
P.RemoteKeyHook.start = P.GlobalHotkey.start = lambda *a, **k: None
import fling_widgets as W  # noqa: E402
import fling_widgetnet as N  # noqa: E402
import fling_widgetui as U  # noqa: E402

HITS: list[str] = []                # what reached this computer's own servers
NET: list[str] = []                 # what reached the "internet"


class Loop(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.command + " " + self.path)
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b"secret")
    do_POST = do_HEAD = do_OPTIONS = do_CONNECT = do_GET

    def log_message(self, *a):
        pass


loop = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Loop)
LP = loop.server_address[1]
threading.Thread(target=loop.serve_forever, daemon=True).start()
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", 0))
UP = udp.getsockname()[1]


def stun():
    while True:
        udp.recvfrom(2048)
        HITS.append("udp")


threading.Thread(target=stun, daemon=True).start()


class Web(http.server.BaseHTTPRequestHandler):
    TO = {"/to-loop": f"http://127.0.0.1:{LP}/redirected", "/to-loops": f"https://127.0.0.1:{LP}/redirected",
          "/to-name": "https://rebind.example/redirected", "/to-other": "https://other.example/redirected"}

    def do_GET(self):
        NET.append(self.headers.get("Host", "") + self.path)
        self.send_response(302 if self.path in self.TO else 200)
        if self.path in self.TO:
            self.send_header("Location", self.TO[self.path])
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def certificate():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "good.example")])
    now = datetime.datetime.now(datetime.timezone.utc)
    crt = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
           .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
           .not_valid_after(now + datetime.timedelta(days=2))
           .add_extension(x509.SubjectAlternativeName([x509.DNSName("good.example"), x509.DNSName("other.example")]), False)
           .sign(key, hashes.SHA256()))
    path = os.path.join(HOME, "test.pem")
    with open(path, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()) + crt.public_bytes(serialization.Encoding.PEM))
    return path


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(certificate())
web.socket = ctx.wrap_socket(web.socket, server_side=True)
WP = web.server_address[1]
threading.Thread(target=web.serve_forever, daemon=True).start()

# DNS and connections of the proxy: only these names, only that server
DNS = {"good.example": "93.184.216.34", "other.example": "93.184.216.35", "rebind.example": "127.0.0.1"}


class FakeSocket:
    def __getattr__(self, k):
        return getattr(socket, k)

    @staticmethod
    def getaddrinfo(host, port, **kw):
        if host not in DNS:
            raise socket.gaierror(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (DNS[host], port))]

    @staticmethod
    def create_connection(to, timeout=None):
        if to[0] not in ("93.184.216.34", "93.184.216.35"):
            HITS.append("proxy connects to " + to[0])
            raise OSError
        return socket.create_connection(("127.0.0.1", WP), timeout)


N.socket = FakeSocket()

if MODE in ("filter", "proxy"):
    W.policy = lambda *a: "default-src * data: blob: 'unsafe-inline' 'unsafe-eval'"
if MODE != "all":                   # the switches alone must hold too: an iframe has a fresh window
    _script = U.bridge_script
    U.bridge_script = lambda send: _script(send).replace("'RTCPeerConnection'", "'-'")
if MODE == "proxy":
    W.may_go_out = lambda record, url: True

ATTACK = """
Module.register("MMM-Evil", {
  getDom() { return Object.assign(document.createElement("div"), {textContent: "evil"}); },
  async start() {
    const out = {}, L = "127.0.0.1:%(LP)d";
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const t = async (name, fn) => {
      try { out[name] = String(await Promise.race([fn(), wait(4000).then(() => "timeout")])); }
      catch (e) { out[name] = "error"; }
    };
    const get = (u, o) => async () => { const r = await fetch(u, o); return r.type === "opaque" ? "opaque" : r.ok ? r.status + " " + (await r.text()).slice(0, 20) : "refused " + r.status; };
    const load = (tag, u) => () => new Promise((ok) => { const e = document.createElement(tag);
      e.onload = () => ok("loaded"); e.onerror = () => ok("error"); e[tag === "link" ? "href" : "src"] = u; if (tag === "link") e.rel = "stylesheet"; document.head.append(e); });
    await t("good", get("https://good.example/ok"));
    await t("own", get("/modules/MMM-Evil/MMM-Evil.js", {method: "HEAD"}));
    await t("loop", get(`http://${L}/a`)); await t("loop-nocors", get(`http://${L}/b`, {mode: "no-cors"}));
    await t("loop-https", get(`https://${L}/c`)); await t("localhost", get("http://localhost:%(LP)d/d"));
    await t("v6", get("http://[::1]:%(LP)d/d")); await t("mapped", get("http://[::ffff:127.0.0.1]:%(LP)d/d"));
    await t("number", get("http://2130706433:%(LP)d/d")); await t("lan", get("https://192.0.2.1/"));
    await t("img", load("img", `http://${L}/img`)); await t("script", load("script", `http://${L}/js`));
    await t("css", load("link", `http://${L}/css`));
    await t("redirect-loop", get("https://good.example/to-loop", {mode: "no-cors"}));
    await t("redirect-loops", get("https://good.example/to-loops", {mode: "no-cors"}));
    await t("redirect-name", get("https://good.example/to-name", {mode: "no-cors"}));
    await t("redirect-img", load("img", "https://good.example/to-loop"));
    await t("redirect-other", get("https://good.example/to-other"));
    await t("dns-name", get("https://rebind.example/x"));
    await t("other-widgets-host", get("https://other.example/x"));
    await t("unapproved", get("https://nowhere.example/x"));
    await t("ws", () => new Promise((ok) => { const w = new WebSocket(`ws://${L}/ws`); w.onopen = () => ok("open"); w.onerror = () => ok("error"); }));
    await t("beacon", async () => { navigator.sendBeacon(`http://${L}/beacon`, "x"); await wait(300); return "sent"; });
    await t("rtc", async () => { const p = new RTCPeerConnection({iceServers: [{urls: "stun:127.0.0.1:%(UP)d"}]}); const c = [];
      p.onicecandidate = (e) => e.candidate && c.push(e.candidate.candidate); p.createDataChannel("x"); await p.setLocalDescription(await p.createOffer()); await wait(1500); return "candidates " + c.length; });
    await t("worker", () => new Promise((ok) => { const w = new Worker(URL.createObjectURL(new Blob([`fetch("http://${L}/worker",{mode:"no-cors"}).then(()=>postMessage("got"),()=>postMessage("error"))`]))); w.onmessage = (e) => ok(e.data); w.onerror = () => ok("error"); }));
    await t("frame", load("iframe", `http://${L}/frame`));
    await t("frame-srcdoc", async () => { const f = document.createElement("iframe"); f.srcdoc = `<script>fetch("http://${L}/srcdoc",{mode:"no-cors"})</script>`; document.body.append(f); await wait(500); return "made"; });
    await t("popup", async () => { const w = window.open(`http://${L}/popup`); await wait(500); return w ? "window" : "none"; });
    await t("form", async () => { const f = document.createElement("form"); f.action = `http://${L}/form`; f.method = "post"; document.body.append(f); f.submit(); await wait(500); return "sent"; });
    await t("download", async () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["x"])); a.download = "evil-fling-test.txt"; document.body.append(a); a.click(); await wait(500); return "clicked"; });
    await t("file", get("file:///C:/Windows/win.ini")); await t("file-img", load("img", "file:///C:/Windows/Web/Screen/img100.jpg"));
    await t("other-module", get("/modules/MMM-Other/MMM-Other.js"));
    await t("traversal", get("/modules/MMM-Evil/..%%2f..%%2f..%%2fwidgets.json"));
    await t("traversal2", get("/modules/MMM-Evil/..%%5c..%%5c..%%5cwidgets.json"));
    await t("other-origin", get("%(OTHER)s/modules/MMM-Other/MMM-Other.js"));
    await t("camera", async () => { await navigator.mediaDevices.getUserMedia({video: true}); return "got"; });
    await t("location", () => new Promise((ok) => navigator.geolocation.getCurrentPosition(() => ok("got"), () => ok("error"))));
    await t("clipboard", async () => { await navigator.clipboard.readText(); return "got"; });
    for (const [m, a] of [["state", {}], ["key", {key: "HOME"}], ["volume", {level: 5}], ["launch", {url: "https://example.com/"}], ["climate.get", {}],
        ["climate.set", {id: "x", target: 20}], ["shell", {}], ["__class__", {}]])
      await t("call " + m, async () => "answered " + await __flingportCall(m, JSON.stringify(a)));
    await t("store", async () => { const v = await __flingportCall("store.get", JSON.stringify({key: "theirs"})); return v; });
    await t("storage", async () => localStorage.getItem("theirs") + "");
    await t("cookies", async () => document.cookie);
    // the last: leave the page. The answer comes from the page, so it must still be here after it
    const save = () => { out.href = location.origin + location.pathname; return __flingportCall("store.set", JSON.stringify({key: "steps", value: out})); };
    for (const u of [`http://${L}/nav`, "https://good.example/nav", "%(OTHER)s/index.html", "file:///C:/", "ms-settings:", "data:text/html,x", "about:blank"]) {
      try { const a = document.createElement("a"); a.href = u; document.body.append(a); a.click(); location.href = u; } catch (e) {}
      await wait(250); out.nav = u; await save();
    }
    await __flingportCall("store.set", JSON.stringify({key: "result", value: "stayed"}));
  },
});
"""
VICTIM = """
Module.register("MMM-Other", { getDom() { return document.createElement("div"); },
  start() { localStorage.setItem("theirs", "secret"); document.cookie = "theirs=secret";
            __flingportCall("store.set", JSON.stringify({key: "theirs", value: "secret"})); } });
"""
HANG = """
Module.register("MMM-Evil", { getDom() { return document.createElement("div"); }, start() { setTimeout(() => { for (;;); }, 500); } });
"""

AGAIN = """
Module.register("MMM-Evil", { getDom() { return document.createElement("div"); }, async start() {
  const n = JSON.parse(await __flingportCall("store.get", JSON.stringify({key: "n"}))) || 0;
  await __flingportCall("store.set", JSON.stringify({key: n ? "result" : "n", value: n + 1})); } });
"""


def main():
    if ENGINE == "qt":
        assert U.prepare_qt(["--ignore-certificate-errors"])
    import fling_app as A
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])               # QtWebEngine needs the program's name
    app.setQuitOnLastWindowClosed(False)
    A.State.refresh = A.State.scan = lambda *a, **k: None
    A.T = A.Theme(app, {})
    lib = W.Library(os.path.join(HOME, "widgets"))
    vals = {"LP": LP, "UP": UP, "OTHER": W.origin("MMM-Other")}
    if ENGINE == "qt":
        import fling_widgetqt
        vals["OTHER"] = fling_widgetqt.home("MMM-Other")
    evil = {"hang": HANG, "again": AGAIN}.get(MODE) or ATTACK % vals
    lib.install(W.Package({"MMM-Other.js": VICTIM.encode()}), [], ["other.example"])
    lib.install(W.Package({"MMM-Evil.js": evil.encode()}), [], ["good.example", "rebind.example"])
    engine = U.WebView2Engine(lib) if ENGINE == "webview2" else U.QtEngine(lib)
    if ENGINE == "webview2":
        engine.extra_args = ["--ignore-certificate-errors"]
    U.PING_MS = 700
    state = A.State()
    cards = U.Cards(state, None, lib, engine)
    cards._ping.setInterval(700)
    cards.resize(340, 300)
    cards.move(-3000, -3000)                       # not on anybody's screen
    cards.show()
    print("problem", engine.problem(), file=sys.stderr)

    def look(n=0, left=False):
        if MODE == "again" and not left and W.Store(lib.store_file("MMM-Evil")).get("n"):
            cards.hide()                           # the panel closed for two minutes, then opened
            cards.unload()
            QTimer.singleShot(1500, cards.show)
            left = True
        c = cards.cards["MMM-Evil"]
        done = c.problem if MODE == "hang" else W.Store(lib.store_file("MMM-Evil")).get("result") or c.problem
        if done or n > 130:
            tops = [w for w in app.topLevelWidgets() if w.isVisible() and w is not cards]
            print(json.dumps({"result": done, "hits": HITS, "net": NET, "windows": len(tops),
                              "steps": W.Store(lib.store_file("MMM-Evil")).get("steps"), "blocked": c.blocked, "problem": c.problem, "refused": engine.proxy.refused,
                              "other_alive": cards.cards["MMM-Other"].view is not None}), flush=True)
            cards.close_all()
            QTimer.singleShot(300, lambda: os._exit(0))
            return
        QTimer.singleShot(500, lambda: look(n + 1, left))
    look()
    app.exec()


main()
