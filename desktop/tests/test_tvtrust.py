# SPDX-License-Identifier: MIT
"""A kept Samsung token or LG key goes only where it is known to belong (fling_tvtrust): fake TVs on this
computer with certificates of their own. 127.0.0.1 is the TV's address, 127.0.0.2 a new one."""
import base64
import contextlib
import datetime
import hashlib
import json
import os
import socket
import ssl
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as S
from cryptography.hazmat.primitives.asymmetric import ec
from PyQt6.QtWidgets import QApplication

import fling_keys as KV
import fling_nettv as NT
import fling_samsung as SV
import fling_tvtrust as TR

HOME, MOVED, MAC = "127.0.0.1", "127.0.0.2", "02:00:00:00:00:01"


def certificate(folder: str, name: str, key=None):
    """(server context, pin, key): what one TV, or one generation of TVs, shows."""
    key = key or ec.generate_private_key(ec.SECP256R1())
    who = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "SmartViewSDK")])
    now = datetime.datetime.now(datetime.timezone.utc)
    crt = (x509.CertificateBuilder().subject_name(who).issuer_name(who).public_key(key.public_key())
           .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
           .not_valid_after(now + datetime.timedelta(days=30)).sign(key, hashes.SHA256()))
    pem = os.path.join(folder, name + ".pem")
    with open(pem, "wb") as f:
        f.write(crt.public_bytes(S.Encoding.PEM) + key.private_bytes(
            S.Encoding.PEM, S.PrivateFormat.PKCS8, S.NoEncryption()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(pem)
    return ctx, TR.pin_of(crt.public_bytes(S.Encoding.DER)), key


class FakeTv:
    """One WebSocket port of a TV: a Samsung (`kind`) hears its token in the address, an LG in "register".
    `heard`: everything that came through, so that a test can look for the key in it."""

    def __init__(self, kind: str, ip: str, ctx=None, gives: str = "new-key", takes: str = "old-key", allow=True):
        self.kind, self.ctx, self.gives, self.takes, self.allow = kind, ctx, gives, takes, allow
        self.heard, self.asked = "", 0                      # asked: how often "Allow?" stood on its screen
        self.sock = socket.create_server((ip, 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self):
        self.sock.close()

    def _serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    @staticmethod
    def _text(c, m: dict):
        d = json.dumps(m).encode()
        c.sendall(b"\x81" + (bytes([len(d)]) if len(d) < 126 else b"\x7e" + struct.pack(">H", len(d))) + d)

    def _one(self, c):
        with contextlib.suppress(OSError, ValueError):
            c.settimeout(20)
            if self.ctx:
                c = self.ctx.wrap_socket(c, server_side=True)
            with c, c.makefile("rb") as f:
                self._talk(c, f)
        c.close()

    def _talk(self, c, f):
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            line = f.readline()
            if not line:
                return
            head += line
        head = head.decode()
        self.heard += head
        key = next(x.split(":", 1)[1].strip() for x in head.splitlines() if x.lower().startswith("sec-websocket-key"))
        ok = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        c.sendall(("HTTP/1.1 101 x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Accept: {ok}\r\n\r\n").encode())
        if self.kind == "samsung":
            known = f"token={self.takes}" in head
            self.asked += not known
            if known or self.allow:
                self._text(c, {"event": "ms.channel.connect", "data": {} if known else {"token": self.gives}})
        while True:
            b = f.read(2)
            if len(b) < 2 or b[0] & 15 == 8:
                return
            n = b[1] & 127
            n = struct.unpack(">H", f.read(2))[0] if n == 126 else n
            mask, d = f.read(4), f.read(n)
            text = bytes(x ^ mask[i & 3] for i, x in enumerate(d)).decode("utf-8", "replace")
            self.heard += text
            m = json.loads(text) if b[0] & 15 == 1 else {}
            if self.kind == "lg" and m.get("type") == "register":
                known = m["payload"].get("client-key") == self.takes
                if not known:
                    self.asked += 1
                    self._text(c, {"type": "response", "id": "reg", "payload": {"pairingType": "PROMPT"}})
                if known or self.allow:
                    self._text(c, {"type": "registered", "id": "reg",
                                   "payload": {"client-key": self.takes if known else self.gives}})
            elif self.kind == "lg" and m.get("uri") == NT.URI_GET_VOLUME:
                self._text(c, {"type": "response", "id": m["id"], "payload": {"returnValue": True, "volume": 7}})


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, was = d.name, KV.VAULT
        self.addCleanup(lambda: setattr(KV, "VAULT", was))
        KV.VAULT = KV.Vault(os.path.join(self.dir, "keys"))
        self.one, self.pin1, self.key1 = certificate(self.dir, "one")
        self.two, self.pin2, _ = certificate(self.dir, "two")

    def tv(self, *a, **kw) -> FakeTv:
        t = FakeTv(*a, **kw)
        self.addCleanup(t.close)
        return t

    def until(self, cond, s=10.0):
        end = time.monotonic() + s
        while not cond() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(cond())


class Samsung(Base):
    def setUp(self):
        super().setUp()
        self.tokens = KV.store({}, "tokens")
        self.remote = SV.SamsungRemote(self.tokens, lambda: None)
        self.addCleanup(self.remote.close)
        self.states = []
        self.remote.state_changed.connect(self.states.append)

    def paired(self, pin=""):
        KV.put(self.tokens, {"ip": HOME, "mac": MAC, "name": "Living room"}, "old-key", pin)

    def join(self, tv, ip, end="ready"):
        with mock.patch.object(SV, "WS_PORT_TLS", tv.port), mock.patch.object(SV, "WS_PORT", 1):
            self.remote.connect_to({"ip": ip, "mac": MAC, "tls": True})
            self.until(lambda: self.remote.state == end)

    def test_paired_before_the_certificate_is_learnt_at_home(self):
        self.paired()
        tv = self.tv("samsung", HOME, self.one)
        self.join(tv, HOME)
        self.assertIn("token=old-key", tv.heard)
        self.assertEqual((tv.asked, KV.pin(self.tokens, {"ip": HOME, "mac": MAC})), (0, self.pin1))
        self.assertEqual(KV.Vault(KV.VAULT.folder).tvs, KV.VAULT.tvs)                # and it is in the file

    def test_another_certificate_at_its_address(self):
        """A firmware update, or somebody else: the TV asks, the key isn't in anything it heard."""
        self.paired(self.pin1)
        tv = self.tv("samsung", HOME, self.two)
        self.join(tv, HOME)
        self.assertNotIn("old-key", tv.heard)
        self.assertEqual(tv.asked, 1)
        self.assertTrue(self.remote.again)
        me = {"ip": HOME, "mac": MAC}
        self.assertEqual((KV.fetch(self.tokens, me), KV.pin(self.tokens, me)), ("new-key", self.pin2))

    def test_a_pretender_at_a_new_address_even_with_the_same_certificate(self):
        self.paired(self.pin1)
        tv = self.tv("samsung", MOVED, self.one, allow=False)
        self.join(tv, MOVED, "waiting")
        self.assertNotIn("old-key", tv.heard)
        self.assertTrue(self.remote.again)                                           # the line on the screen says why
        self.assertEqual(KV.fetch(self.tokens, {"ip": HOME, "mac": MAC}), "old-key")   # the real TV still opens

    def test_the_tv_moved_and_was_allowed_again(self):
        self.paired(self.pin1)
        tv = self.tv("samsung", MOVED, self.one)
        self.join(tv, MOVED)
        self.assertEqual(KV.fetch(self.tokens, {"ip": MOVED, "mac": MAC}), "new-key")
        self.assertIsNone(KV.fetch(self.tokens, {"ip": HOME, "mac": MAC}))
        self.assertEqual(len(KV.VAULT.tvs), 1)

    def test_a_renewed_certificate_around_the_same_key(self):
        self.paired(self.pin1)
        again, pin, _ = certificate(self.dir, "again", self.key1)
        self.assertEqual(pin, self.pin1)
        tv = self.tv("samsung", HOME, again)
        self.join(tv, HOME)
        self.assertEqual(tv.asked, 0)


class Lg(Base):
    def setUp(self):
        super().setUp()
        self.remote = NT.make_remotes({}, lambda: None)["webos"]
        self.addCleanup(self.remote.close)
        self.keys = KV.store({}, "webos_keys")
        self.me = {"ip": HOME, "mac": MAC, "kind": "webos"}

    def paired(self, pin=""):
        KV.put(self.keys, self.me, "old-key", pin)

    @contextlib.contextmanager
    def ports(self, tls=1, plain=1):
        real = NT.connect
        with mock.patch.dict(NT.PORTS, webos=(tls, plain)), \
                mock.patch.object(NT, "connect", lambda a, t: real((a[0], {3001: tls, 3000: plain}[a[1]]), t)):
            NT._webos_port.clear()
            yield

    def join(self, ip, end="ready", **ports):
        with self.ports(**ports):
            self.remote.connect_to(dict(self.me, ip=ip))
            self.until(lambda: self.remote.state == end)

    def test_learnt_at_home(self):
        self.paired()
        tv = self.tv("lg", HOME, self.one)
        self.join(HOME, tls=tv.port)
        self.assertEqual((tv.asked, KV.pin(self.keys, self.me)), (0, self.pin1))

    def test_another_certificate_at_its_address(self):
        self.paired(self.pin1)
        tv = self.tv("lg", HOME, self.two)
        self.join(HOME, tls=tv.port)
        self.assertNotIn("old-key", tv.heard)
        self.assertEqual((tv.asked, KV.fetch(self.keys, self.me), KV.pin(self.keys, self.me)), (1, "new-key", self.pin2))

    def test_a_new_address(self):
        self.paired(self.pin1)
        tv = self.tv("lg", MOVED, self.one, allow=False)
        self.join(MOVED, "waiting", tls=tv.port)
        self.assertNotIn("old-key", tv.heard)
        self.assertTrue(self.remote.again)
        self.assertEqual(KV.fetch(self.keys, self.me), "old-key")

    def test_the_open_port(self):
        """An old set has only ws://: it gets its key there. One that has shown a certificate never does."""
        old = self.tv("lg", HOME)
        self.paired()
        self.join(HOME, plain=old.port)
        self.assertEqual((old.asked, "old-key" in old.heard), (0, True))
        self.remote.close()
        self.paired(self.pin1)
        trap = self.tv("lg", HOME)
        self.join(HOME, "error", plain=trap.port)
        with self.ports(plain=trap.port):
            self.assertIsNone(NT._webos(self.me, {}, lambda req: 1))
        self.assertEqual(trap.heard, "")

    def test_the_volume_s_own_connection(self):
        self.paired()
        tv = self.tv("lg", HOME, self.one)
        read = NT._WebOsVolume().read
        with self.ports(tls=tv.port):
            self.assertEqual(read(self.me, {}), (7, False))
            self.assertEqual(KV.pin(self.keys, self.me), self.pin1)
            self.assertIsNone(read(dict(self.me, ip=MOVED), {}))
        other = self.tv("lg", HOME, self.two)
        with self.ports(tls=other.port):
            self.assertIsNone(read(self.me, {}))
        self.assertNotIn("old-key", other.heard)


class Records(Base):
    def test_a_search_moves_the_record_not_the_permission(self):
        s = KV.store({}, "tokens")
        KV.put(s, {"ip": "192.0.2.20", "mac": MAC, "name": "Living room"}, "old-key")
        KV.VAULT.saw("192.0.2.66", {"mac": MAC}, "Living room")
        KV.VAULT = KV.Vault(KV.VAULT.folder)                       # the next start reads the moved address
        s = KV.store({}, "tokens")
        self.assertIsNone(s.fetch({"ip": "192.0.2.66", "mac": MAC}))
        self.assertTrue(s.knows({"ip": "192.0.2.66", "mac": MAC}))
        self.assertEqual(s.fetch({"ip": "192.0.2.20", "mac": MAC}), "old-key")

    def test_a_record_of_0136_counts_where_the_tv_was_used_last_and_once(self):
        """0.13.6 sent a Samsung's key after its MAC and kept the address of the first pairing."""
        with tempfile.TemporaryDirectory() as data:
            v = KV.Vault(os.path.join(data, "keys"))
            v.migrated = True
            v.tvs = [{"ids": {"mac": MAC}, "ip": "192.0.2.20", "samsung": {"token": "k"}},
                     {"ids": {"mac": "02:00:00:00:00:02"}, "ip": "192.0.2.21", "lg": {"client_key": "l"}}]
            self.assertTrue(v.save())
            tv = {"ip": "192.0.2.66", "mac": MAC, "kind": "samsung"}
            shared = os.path.join(data, "none")
            with mock.patch.object(KV, "VAULT"), mock.patch.object(KV, "ADB"):
                KV.open_vault(data, {"devices": [tv]}, shared)
                self.assertEqual(KV.Store(KV.VAULT, "samsung").fetch(tv), "k")
                self.assertEqual(KV.Store(KV.VAULT, "lg").fetch({"ip": "192.0.2.21"}), "l")
                moved = dict(tv, ip="192.0.2.77")                      # after that an address is not enough
                KV.open_vault(data, {"devices": [moved]}, shared)
                self.assertIsNone(KV.Store(KV.VAULT, "samsung").fetch(moved))
                self.assertEqual(KV.Store(KV.VAULT, "samsung").fetch(tv), "k")

    def test_two_tvs_of_one_model_swap_addresses(self):
        s, mac2 = KV.store({}, "tokens"), "02:00:00:00:00:02"
        a, b = {"ip": "192.0.2.20", "mac": MAC}, {"ip": "192.0.2.21", "mac": mac2}
        KV.put(s, a, "a", "1" * 64)
        KV.put(s, b, "b", "1" * 64)
        self.assertEqual([s.fetch({"ip": x["ip"], "mac": y["mac"]}) for x, y in ((a, b), (b, a), (a, a), (b, b))],
                         [None, None, "a", "b"])

    def test_home_and_tailnet_side_by_side(self):
        s = KV.store({}, "tokens")
        for ip in ("192.0.2.20", "100.64.0.9", "192.0.2.30"):
            KV.put(s, {"ip": ip, "mac": MAC}, "k")
        self.assertEqual([s.fetch({"ip": ip, "mac": MAC}) for ip in ("192.0.2.20", "100.64.0.9", "192.0.2.30")],
                         [None, "k", "k"])

    def test_an_import_opens_the_tv_where_it_was_but_no_other_one(self):
        rec = {"ids": {"mac": MAC}, "ip": "192.0.2.20", "samsung": {"token": "k"}}
        v = KV.Vault(None)
        v.merge({"tvs": [rec]}, False)
        self.assertEqual(KV.Store(v, "samsung").fetch({"ip": "192.0.2.20"}), "k")
        v = KV.Vault(None)
        v.put("samsung", {"token": "mine"}, "192.0.2.20", {"mac": "02:00:00:00:00:02"})
        v.merge({"tvs": [rec]}, False)
        self.assertIsNone(KV.Store(v, "samsung").fetch({"ip": "192.0.2.20", "mac": MAC}))

    def test_a_forgotten_key_leaves_no_address(self):
        KV.put(KV.store({}, "tokens"), {"ip": "192.0.2.20", "mac": MAC}, "k")
        r = KV.VAULT.tvs[0]
        r["atv"] = {}
        KV.VAULT.forget(r, ("samsung",))
        self.assertNotIn("at", r)

    def test_a_file_with_nonsense(self):
        for bad in (None, 1, [], {"samsung": 5}, {"samsung": [5, {"ip": 1, "pin": ""}, {"ip": "a", "pin": "<b>"}]}):
            self.assertFalse(any(TR.clean(bad).values()))
        self.assertEqual(TR.pin_of(b"not a certificate"), "unreadable")


if __name__ == "__main__":
    unittest.main()
