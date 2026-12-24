# SPDX-License-Identifier: MIT
"""Widgets without a web view: packages, files of the page, the API and the proxy, mostly by trying
to break them. The same rules in the real web views: test_widget_engine.
Run: python -m unittest discover -s desktop/tests"""
import json
import os
import socket
import stat
import sys
import tempfile
import unittest
import unittest.mock
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_HOME = tempfile.mkdtemp(prefix="fling-test-")
for _k in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    os.environ[_k] = _HOME                                   # never the user's fling.json / TVs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import fling_widgetnet as N  # noqa: E402
import fling_widgets as W  # noqa: E402

JS = b'Module.register("MMM-Demo", { defaults: { a: 1 }, start() { fetch("https://api.example.com/v1"); } });'


def make_zip(files, links=(), folder=None):
    path = os.path.join(folder or tempfile.mkdtemp(prefix="fling-test-"), "m.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files:
            i = zipfile.ZipInfo(n)
            i.filename = n                                   # as given: ZipInfo would tidy "\\" up
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, d)
        for n, target in links:
            i = zipfile.ZipInfo(n)
            i.create_system, i.external_attr = 3, (stat.S_IFLNK | 0o777) << 16
            z.writestr(i, target)
    return path


class PackageTest(unittest.TestCase):
    def test_github_zip_with_one_top_folder(self):
        p = W.Package(W.read_package(make_zip([("MMM-Demo-main/", b""), ("MMM-Demo-main/MMM-Demo.js", JS),
                                               ("MMM-Demo-main/img/a.png", b"x"), ("MMM-Demo-main/node_helper.js", b"")])))
        self.assertEqual((p.name, p.helper, p.hosts, p.permissions), ("MMM-Demo", True, ["api.example.com"], []))
        self.assertEqual(sorted(p.files), ["MMM-Demo.js", "img/a.png", "node_helper.js"])

    def test_paths_that_leave_the_folder(self):
        for bad in ("../MMM-Demo.js", "a/../../x.js", "/etc/x", "C:/x.js", "C:x.js", "..\\x.js", "\\\\srv\\share\\x", "a/.. /x",
                    "a/.../x", "x.js:stream", "nul", "a/CON.txt", "a\x01b"):
            with self.subTest(bad), self.assertRaises(W.WidgetError):
                W.read_package(make_zip([("MMM-Demo.js", JS), (bad, b"x")]))

    def test_links(self):
        with self.assertRaises(W.WidgetError):
            W.read_package(make_zip([("MMM-Demo.js", JS)], [("secret", "../../fling.json")]))
        d = tempfile.mkdtemp(prefix="fling-test-")
        with open(os.path.join(d, "MMM-Demo.js"), "wb") as f:
            f.write(JS)
        try:
            os.symlink(_HOME, os.path.join(d, "out"), target_is_directory=True)
        except OSError:
            self.skipTest("no right to make links")
        with self.assertRaises(W.WidgetError):
            W.read_package(d)

    def test_limits(self):
        with self.assertRaises(W.WidgetError):               # a small zip that unpacks to 21 MB
            W.read_package(make_zip([("MMM-Demo.js", JS), ("big", bytes(21 << 20))]))
        with self.assertRaises(W.WidgetError):
            W.read_package(make_zip([("MMM-Demo.js", JS), ("a", os.urandom(5 << 20))]))
        with self.assertRaises(W.WidgetError):
            W.read_package(make_zip([(f"f{i}", b"") for i in range(201)]))
        W.read_package(make_zip([(f"f{i}", b"") for i in range(200)]))

    def test_header_that_lies_about_the_size(self):
        path = make_zip([("MMM-Demo.js", JS), ("big", bytes(21 << 20))])
        with open(path, "rb") as f:
            raw = bytearray(f.read())
        size = (21 << 20).to_bytes(4, "little")
        for i in range(len(raw) - 4):
            if raw[i:i + 4] == size:
                raw[i:i + 4] = (10).to_bytes(4, "little")
        with open(path, "wb") as f:
            f.write(raw)
        with self.assertRaises(W.WidgetError):
            files = W.read_package(path)
            if len(files["big"]) <= 10:                      # cut to the size it claims: no bomb either
                raise W.WidgetError

    def test_not_a_module(self):
        for files in ([("a.js", JS)], [("MMM-Demo.js", b"// " + JS)], [("readme.txt", b"")],
                      [("a/MMM-Demo.js", JS), ("b/MMM-Demo.js", JS)]):
            with self.subTest(files), self.assertRaises(W.WidgetError):
                W.Package(W.read_package(make_zip(files)))
        bad = os.path.join(tempfile.mkdtemp(prefix="fling-test-"), "x.zip")
        with open(bad, "wb") as f:
            f.write(b"PK not really")
        with self.assertRaises(W.WidgetError):
            W.read_package(bad)

    def test_network_folder(self):
        with self.assertRaises(W.WidgetError):
            W.read_package(r"\\192.0.2.1\share\m.zip")

    def test_permissions_come_from_package_json_only(self):
        pj = json.dumps({"flingport": {"permissions": ["keys", "shell", 5], "hosts": ["A.Example.com", "192.168.1.1", "localhost"]}})
        p = W.Package({"MMM-Demo.js": JS, "package.json": pj.encode()})
        self.assertEqual((p.permissions, p.hosts), (["keys"], ["a.example.com", "api.example.com"]))
        for junk in (b"[]", b"{", b'{"flingport":[]}', b'{"flingport":{"permissions":"keys"}}'):
            self.assertEqual(W.Package({"MMM-Demo.js": JS, "package.json": junk}).permissions, [])

    def test_defaults_are_read_without_running_code(self):
        d = W.find_defaults('''Module.register("MMM-X", { defaults: { // a comment
            url: "https://a.example/x", every: 10 * 60 * 1000, on: true, "q-k": [1, 'two', {z: null}], neg: -1.5,
            lang: config.language, fn: function () { return {a: 1}; }, arrow: (a) => [a], m(x) { return x }, last: `t` }, start() {} })''')
        self.assertEqual(d, {"url": "https://a.example/x", "every": 600000, "on": True, "q-k": [1, "two", {"z": None}],
                             "neg": -1.5, "last": "t"})
        for junk in ("", "defaults: {", "defaults: {" * 500, "defaults: { a: " + "[" * 3000):
            self.assertEqual(W.find_defaults(junk), {})

    def test_config_text(self):
        self.assertEqual(W.parse_config(' {"a": [1]} '), {"a": [1]})
        for bad in ("[1]", "{a: 1}", '{"a": NaN}', "[" * 100000, '{"a":"' + "x" * 70000 + '"}'):
            with self.subTest(bad[:20]), self.assertRaises(W.WidgetError):
                W.parse_config(bad)


class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="fling-test-")
        self.lib = W.Library(self.root)

    def add(self, name, perms=(), hosts=()):
        return self.lib.install(W.Package({name + ".js": JS.replace(b"MMM-Demo", name.encode()), "package.json": json.dumps(
            {"flingport": {"permissions": list(W.PERMISSIONS)}}).encode()}), list(perms), list(hosts))

    def test_install_order_remove(self):
        self.add("A"); self.add("B", ["keys"], ["b.example.com"])
        self.lib.move("B", -1)
        again = W.Library(self.root)
        self.assertEqual([r["module"] for r in again.records], ["B", "A"])
        self.assertEqual(again.get("b")["hosts"], ["b.example.com"])
        W.Store(self.lib.store_file("B")).set("k", 1)
        self.lib.remove("B")
        self.assertEqual(os.listdir(os.path.join(self.root, "files")), ["m-a"])
        self.assertEqual(os.listdir(os.path.join(self.root, "store")), [])

    def test_update_keeps_config_and_takes_the_new_approvals(self):
        self.add("A", ["keys"], ["a.example.com"])
        self.lib.update("A", config={"x": 1})
        r = self.add("A", [], [])
        self.assertEqual((r["config"], r["permissions"], r["hosts"], len(self.lib.records)), ({"x": 1}, [], [], 1))

    def test_a_record_edited_by_hand(self):
        self.add("A")
        rec = {"module": "A", "height": 9999, "hosts": ["127.0.0.1", "ok.example.com", "x.local"], "permissions": ["root", "keys"],
               "enabled": 1, "config": []}
        W.write_json(os.path.join(self.root, "widgets.json"), {"widgets": [rec, {"module": "../../x"}, 5, rec]})
        self.assertEqual(W.Library(self.root).records, [{"v": 1, "module": "A", "config": {}, "height": 400,
                                                         "hosts": ["ok.example.com"], "permissions": ["keys"], "enabled": False}])
        with open(os.path.join(self.root, "widgets.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(W.Library(self.root).records, [])
        self.assertTrue(os.path.exists(os.path.join(self.root, "widgets.json.bad")))

    def test_files_of_the_page(self):
        self.add("A"); self.add("B")
        rec, folder = self.lib.get("A"), self.lib.folder("A")
        home = W.origin("A")
        for ok in ("/index.html", "/", "/runtime/main.js", "/modules/A/A.js", "/modules/A//A.js", "/modules/A/A.js?x=1"):
            self.assertEqual(W.respond(rec, folder, home + ok, "GET")[0], 200, ok)
        for bad in ("/modules/B/B.js", "/modules/A/../B/B.js", "/modules/A/..%2f..%2fwidgets.json", "/modules/A/%2e%2e/%2e%2e/widgets.json",
                    "/modules/A/..%5c..%5cwidgets.json", "/runtime/../modules/MMM-FlingPortKeys/MMM-FlingPortKeys.js",
                    "/modules/a/A.js", "/modules/MMM-FlingPortKeys/MMM-FlingPortKeys.js", "/widgets.json", "/modules/A/C:/Windows/win.ini",
                    "/modules/A/A.js::$DATA", "/modules/A/%00", "/modules/A/%ff", "/licenses/x", "//etc/passwd"):
            self.assertEqual(W.respond(rec, folder, home + bad, "GET")[0], 404, bad)
        self.assertEqual(W.respond(rec, folder, home + "/index.html", "POST")[0], 404)

    def test_requests_out(self):
        rec = self.add("A", hosts=["good.example.com"])
        go = lambda u: W.respond(rec, self.lib.folder("A"), u, "GET")
        self.assertIsNone(go("https://good.example.com/x"))
        for bad in ("http://good.example.com/", "https://good.example.com:8443/", "https://u:p@good.example.com/", "https://127.0.0.1/",
                    "https://good.example.com.evil.example/", "https://x.good.example.com/", "wss://good.example.com/", "file:///C:/x",
                    "ftp://good.example.com/", "https://[::1]/", W.origin("B") + "/index.html", W.origin("A") + ".evil.example/",
                    W.origin("A") + "@evil.example/", "https://good.example.com:99999/"):
            self.assertEqual(go(bad), W.NO, bad)

    def test_origins_differ(self):
        self.assertNotEqual(W.origin("A"), W.origin("B"))
        self.assertEqual(W.origin("a"), W.origin("A"))       # one widget, as its folder


class FakeApp:
    def __init__(self):
        self.did = []

    def state(self):
        return {"tv": {"name": "Demo TV (192.0.2.7)", "online": True, "ip": "192.0.2.7"}, "title": "02:00:5E:00:53:01", "app": "YouTube",
                "playing": True, "volume": 41.6, "lang": "en", "theme": {"dark": True, "accent": "#aabbcc"}, "motion": True, "key": "secret"}

    def look(self):
        return {"lang": "en", "theme": {}, "motion": True}

    def tv_id(self):
        return ""

    def volume(self, level, done):
        self.did.append(("volume", level))
        done(None)

    def later(self, fn, done):
        try:
            done(fn(), None)
        except Exception as e:
            done(None, e)

    def __getattr__(self, name):
        return lambda *a: self.did.append((name, *a))


class Climate:
    def __init__(self):
        self.did = []

    def get(self, allow_set):
        self.did.append(("get", allow_set))
        return {"configured": True, "sources": []}

    def set(self, sid, change):
        if sid == "bad":
            e = ValueError("secret text")
            e.code = "not_found"
            raise e
        if sid == "boom":
            raise RuntimeError("secret text")
        self.did.append(("set", sid, change))
        return {"id": sid}

    def setup(self):
        self.did.append(("setup",))


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.app = FakeApp()
        self.dir = tempfile.mkdtemp(prefix="fling-test-")
        self.addCleanup(W.unregister_provider, "climate")

    def api(self, *perms, hosts=(), name="A"):
        rec = W.clean_record({"module": name, "permissions": list(perms), "hosts": list(hosts), "enabled": True})
        return W.Api(rec, W.Store(os.path.join(self.dir, W.key_of(name) + ".json")), self.app, lambda: self.now)

    def call(self, api, method, args=None, raw=None):
        got = []
        api.call(method, json.dumps(args or {}) if raw is None else raw, lambda v, c: got.append((v, c)))
        self.assertEqual(len(got), 1)
        return got[0]

    CALLS = {"state": ({}, "state"), "key": ({"key": "HOME"}, "keys"), "volume": ({"level": 5}, "volume"),
             "launch": ({"url": "https://example.com/"}, "launch"), "climate.get": ({}, "climate"),
             "climate.set": ({"id": "a", "target": 20}, "climate.set"), "climate.setup": ({}, "climate")}

    def test_no_call_without_its_permission(self):
        W.register_provider("climate", Climate())
        for method, (args, need) in self.CALLS.items():
            others = [p for p in W.PERMISSIONS if p != need]
            self.assertEqual(self.call(self.api(*others), method, args), (None, "denied"), method)
        self.assertEqual((self.app.did, W.provider("climate").did), ([], []))

    def test_calls_with_permission(self):
        a = self.api("state", "keys", "volume", "launch")
        self.assertEqual(self.call(a, "key", {"key": "KEYCODE_DPAD_UP"}), (None, None))
        self.call(a, "volume", {"level": 250})
        self.call(a, "launch", {"url": "https://example.com/watch?v=1&t=2"})
        self.assertEqual(self.app.did, [("key", "up"), ("volume", 100), ("launch", "https://example.com/watch?v=1&t=2")])

    def test_state_has_no_addresses_and_no_extra_fields(self):
        s, _ = self.call(self.api("state"), "state")
        self.assertNotRegex(json.dumps(s), r"192\.0\.2|00:53|secret")
        self.assertEqual(set(s), {"tv", "app", "title", "playing", "volume", "lang", "theme", "motion"})
        self.assertEqual((s["tv"], s["volume"]), ({"name": "Demo TV", "online": True}, 42))

    def test_bad_arguments(self):
        a = self.api(*W.PERMISSIONS)
        W.register_provider("climate", Climate())
        for method, args in [("key", {"key": "F1; reboot"}), ("key", {}), ("key", {"key": 3}), ("volume", {"level": "5"}),
                             ("volume", {"level": True}), ("shell", {}), ("_key", {}), ("climate.set", {"id": "a"}),
                             ("climate.set", {"id": "a", "target": 1, "mode": "x"}), ("climate.set", {"id": 1, "target": 1}),
                             ("climate.set", {"id": "a", "target": "1"}), ("resize", {"height": "9"}), ("store.set", {"key": ""})]:
            self.assertEqual(self.call(a, method, args), (None, "bad"), (method, args))
        for raw in ("[]", "{", "null", "[" * 99999, "x" * (W.MAX_CALL + 1), '{"level": Infinity}'):
            self.assertEqual(self.call(a, "volume", raw=raw), (None, "bad"), raw[:20])
        self.assertEqual((self.app.did, W.provider("climate").did), ([], []))

    def test_links_a_widget_may_not_open(self):
        a = self.api("launch")
        for url in ("http://example.com/", "https://192.168.1.1/", "https://localhost/", "https://tv.local/", "https://router/",
                    "https://u:p@example.com/", "https://example.com:8080/", "intent://x#Intent;end", "file:///x", "https://example.com/'$(x)",
                    "https://example.com/ x", "https://example.com/`x`", "https://example.com/\n", "https://[::1]/",
                    "https://example.com/" + "a" * 2048, None, 5):
            self.assertEqual(self.call(a, "launch", {"url": url}), (None, "bad"), url)
            self.now += 1
        self.assertEqual(self.app.did, [])

    def test_twenty_keys_a_second(self):
        a = self.api("keys")
        got = [self.call(a, "key", {"key": "UP"})[1] for _ in range(25)]
        self.assertEqual(got, [None] * 20 + ["rate"] * 5)
        self.now = 1.01
        self.assertEqual(self.call(a, "key", {"key": "UP"}), (None, None))

    def test_storage_is_the_widgets_own_and_small(self):
        a, b = self.api(), self.api(name="B")
        self.call(a, "store.set", {"key": "k", "value": {"x": [1]}})
        self.assertEqual(self.call(self.api(), "store.get", {"key": "k"}), ({"x": [1]}, None))
        self.assertEqual(self.call(b, "store.get", {"key": "k"}), (None, None))
        self.assertEqual(self.call(b, "store.get", {"key": "../m-a.json"}), (None, None))
        self.assertEqual(self.call(a, "store.set", {"key": "big", "value": "x" * (64 << 10)}), (None, "full"))
        self.assertEqual(self.call(a, "store.set", {"key": "s", "value": "\ud800"}), (None, None))     # half a character
        self.assertEqual(self.call(self.api(), "store.get", {"key": "k"}), ({"x": [1]}, None))

    def test_height_is_clamped_here(self):
        a = self.api()
        for h in (1, 222.2, 99999):
            self.call(a, "resize", {"height": h})
        self.assertEqual(self.app.did, [("resize", 40), ("resize", 223), ("resize", 400)])

    def test_blocked_is_only_a_hint(self):
        a = self.api(hosts=["ok.example.com"])
        for h in ("new.example.com", "ok.example.com", "192.168.1.1", "localhost", 5):
            self.call(a, "blocked", {"host": h})
        self.assertEqual(self.app.did, [("blocked", "new.example.com")])
        self.assertEqual(a.record["hosts"], ["ok.example.com"])

    def test_climate_without_a_provider(self):
        a = self.api("climate", "climate.set")
        self.assertEqual(self.call(a, "climate.get"), ({"configured": False, "sources": []}, None))
        self.assertEqual(self.call(a, "climate.set", {"id": "a", "target": 20}), (None, "unavailable"))
        self.assertEqual(self.call(a, "climate.setup"), (None, "unavailable"))

    def test_climate_provider(self):
        p = Climate()
        W.register_provider("climate", p)
        self.call(self.api("climate"), "climate.get")
        a = self.api("climate", "climate.set")
        self.call(a, "climate.get")
        self.call(a, "climate.set", {"id": "a", "low": 19, "high": 23.5, "evil": 1})
        self.call(a, "climate.setup")
        self.assertEqual(p.did, [("get", False), ("get", True), ("set", "a", {"low": 19, "high": 23.5}), ("setup",)])
        self.assertEqual(self.call(a, "climate.set", {"id": "bad", "mode": "off"}), (None, "not_found"))
        self.assertEqual(self.call(a, "climate.set", {"id": "boom", "mode": "off"}), (None, "failed"))


class NetworkTest(unittest.TestCase):
    def test_public_addresses(self):
        for ip in ("93.184.216.34", "2606:4700::1111", "198.18.0.1"):     # the last: "fake IP" DNS of a VPN
            self.assertTrue(N.public_address(ip), ip)
        for ip in ("127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "255.255.255.255",
                   "224.0.0.1", "192.0.2.1", "::1", "::", "fe80::1%3", "fc00::1", "::ffff:192.168.1.1", "::192.168.1.1",
                   "64:ff9b::c0a8:101", "2002:c0a8:0101::1", "ff02::1", "2001:db8::1", "", "x"):
            self.assertFalse(N.public_address(ip), ip)

    def test_a_name_with_one_private_address_is_refused(self):
        def dns(*ips):
            return lambda *a, **k: [(0, 0, 0, "", (ip, 443)) for ip in ips]
        with unittest.mock.patch.object(N.socket, "getaddrinfo", dns("93.184.216.34", "192.168.1.1")):
            self.assertEqual(N.resolve_public("a.example.com"), [])
        with unittest.mock.patch.object(N.socket, "getaddrinfo", dns("93.184.216.34")):
            self.assertEqual(N.resolve_public("a.example.com"), ["93.184.216.34"])
            self.assertEqual(N.resolve_public("localhost"), [])

    def ask(self, proxy, request: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", proxy.port), 5) as c:
            c.sendall(request)
            return c.recv(4096)

    def test_proxy(self):
        went = []
        a, b = socket.socketpair()
        self.addCleanup(a.close); self.addCleanup(b.close)

        def connect(ip):
            went.append(ip)
            return b
        lan = {"good.example.com": ["93.184.216.34"], "lan.example.com": []}     # resolve_public: [] for a LAN address
        p = N.Proxy(lambda h: h in ("good.example.com", "lan.example.com"), lambda h: lan.get(h, []), connect)
        self.addCleanup(p.close)
        for bad in ("GET http://127.0.0.1/ HTTP/1.1", "GET http://good.example.com/ HTTP/1.1", "CONNECT 127.0.0.1:443 HTTP/1.1",
                    "CONNECT good.example.com:80 HTTP/1.1", "CONNECT good.example.com:22 HTTP/1.1", "CONNECT lan.example.com:443 HTTP/1.1",
                    "CONNECT other.example.com:443 HTTP/1.1", "CONNECT [::1]:443 HTTP/1.1", "CONNECT localhost:443 HTTP/1.1",
                    "CONNECT good.example.com.:443 HTTP/1.1", "CONNECT good.example.com:443", "POST / HTTP/1.1"):
            self.assertTrue(self.ask(p, bad.encode() + b"\r\n\r\n").startswith(b"HTTP/1.1 403"), bad)
        self.assertEqual(went, [])
        with socket.create_connection(("127.0.0.1", p.port), 5) as c:
            c.sendall(b"CONNECT GOOD.example.com:443 HTTP/1.1\r\nHost: x\r\n\r\nhello")
            self.assertTrue(c.recv(4096).startswith(b"HTTP/1.1 200"))
            a.settimeout(5)
            self.assertEqual(a.recv(99), b"hello")
            a.sendall(b"world")
            self.assertEqual(c.recv(99), b"world")
        self.assertEqual(went, ["93.184.216.34"])            # the address that was checked, not the name again

    def test_policy_names_only_good_hosts(self):
        p = W.policy(["a.example.com", "x; script-src *", "127.0.0.1"])
        self.assertIn("connect-src 'self' https://a.example.com;", p)
        self.assertNotIn("*", p)
        self.assertNotIn("127", p)


if __name__ == "__main__":
    unittest.main()
