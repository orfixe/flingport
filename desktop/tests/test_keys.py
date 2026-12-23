# SPDX-License-Identifier: MIT
"""The key vault (fling_keys), the *.flingkeys file (fling_keyfile) and Settings → Keys (fling_keys_ui).
Everything in temp folders with throwaway keys; no adb, no TV.
Run: python -m unittest discover -s desktop/tests"""
import asyncio
import json
import os
import socket
import ssl
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLING_NO_GUARD", "1")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, ".."))
from PyQt6.QtWidgets import QApplication, QDialog  # noqa: E402

import fling_app as F  # noqa: E402
import fling_keyfile as KF  # noqa: E402
import fling_keys as KV  # noqa: E402
import fling_keys_ui as KUI  # noqa: E402
import fling_platform as P  # noqa: E402
import fling_settings as S  # noqa: E402
import fling_tvaudio as TA  # noqa: E402

APP = QApplication.instance() or QApplication([])
MAC1, MAC2 = "02:00:00:00:00:01", "02:00:00:00:00:02"
IP1, IP2 = "192.0.2.10", "192.0.2.11"
ATV1, ATV2 = KV.new_atv("Fling (test)"), KV.new_atv("Fling (test)")
PAIRED1, PAIRED2 = {**ATV1, "paired": True}, {**ATV2, "paired": True}
LOW = KF.ITER_MIN                                    # fast enough for tests, still allowed


def pem(atv):
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as C
    return (x509.load_der_x509_certificate(KF.unb64(atv["cert"])).public_bytes(C.Encoding.PEM),
            C.load_der_private_key(KF.unb64(atv["pkcs8"]), None).private_bytes(
                C.Encoding.PEM, C.PrivateFormat.TraditionalOpenSSL, C.NoEncryption()))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


class Temp(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        old = KV.VAULT, KV.ADB
        self.addCleanup(lambda: (setattr(KV, "VAULT", old[0]), setattr(KV, "ADB", old[1])))

    def open(self, conf=None):
        return KV.open_vault(self.dir, conf or {}, shared=os.path.join(self.dir, "home", "adbkey"))


class KeyFile(unittest.TestCase):
    """The format every platform reads."""
    CONTENT = {"adb": [], "tvs": [{"ids": {"mac": MAC1}, "name": "Спальня", "samsung": {"token": "demo-token-1"}}]}

    def test_shared_vector(self):
        data = os.path.join(_HERE, "data")
        want = json.loads(read(os.path.join(data, "vector.json")).decode("utf-8"))
        self.assertEqual(KF.unseal(read(os.path.join(data, "vector.flingkeys")), "correct horse 1"), want)

    def test_round_trip_and_nfc(self):
        word = "пароль й é"
        blob = KF.seal(self.CONTENT, unicodedata.normalize("NFD", word), LOW)
        self.assertEqual(KF.unseal(blob, unicodedata.normalize("NFC", word)), self.CONTENT)
        self.assertNotIn(b"demo-token-1", blob)

    def fails(self, blob, code, word="long enough"):
        with self.assertRaises(KF.KeyFileError) as c:
            KF.unseal(blob, word)
        self.assertEqual(c.exception.code, code)

    def test_wrong_passphrase(self):
        self.fails(KF.seal(self.CONTENT, "long enough", LOW), "auth", "long enougH")

    def test_short_passphrase(self):
        with self.assertRaises(KF.KeyFileError) as c:
            KF.seal(self.CONTENT, "1234567", LOW)
        self.assertEqual(c.exception.code, "short")

    def test_tampered(self):
        head = json.loads(KF.seal(self.CONTENT, "long enough", LOW))
        raw = bytearray(KF.unb64(head["data"]))
        for at in (0, len(raw) - 1):                          # the ciphertext, the tag
            bad = bytearray(raw)
            bad[at] ^= 1
            self.fails(json.dumps({**head, "data": KF.b64(bytes(bad))}).encode(), "auth")
        self.fails(json.dumps({**head, "iter": LOW + 1}).encode(), "auth")
        self.fails(json.dumps({**head, "data": KF.b64(b"short")}).encode(), "auth")

    def test_bad_heads(self):
        head = json.loads(KF.seal(self.CONTENT, "long enough", LOW))
        for change, code in (({"iter": 99_999}, "format"), ({"iter": 5_000_001}, "format"), ({"iter": True}, "format"),
                             ({"iter": "600000"}, "format"), ({"salt": "AAAA"}, "format"), ({"nonce": "!"}, "format"),
                             ({"data": None}, "format"), ({"format": "x"}, "format"), ({"v": 2}, "version"),
                             ({"kdf": "scrypt"}, "version")):
            with self.subTest(change):
                self.fails(json.dumps({**head, **change}).encode(), code)
        for raw in (b"", b"[]", b"\xff\xfe", b"not json"):
            self.fails(raw, "format")
        self.fails(b" " * (KF.MAX_FILE + 1), "size")

    def test_only_sound_records(self):
        mixed = {**ATV1, "pkcs8": ATV2["pkcs8"]}              # a certificate with another one's key
        got = KF.clean({"x": 1, "adb": [{"pkcs8": "AAAA"}, 5, {"pkcs8": ATV1["pkcs8"]}], "tvs": [
            None, {"ids": {"mac": MAC1}}, {"ids": {"mac": "nope"}, "samsung": {"token": "t"}},
            {"ids": {"mac": "02-00-00-00-00-02", "new": "x"}, "future": {}, "atv": mixed, "lg": {"client_key": "k"}}]})
        self.assertEqual(got, {"adb": [{"pkcs8": ATV1["pkcs8"]}],
                               "tvs": [{"ids": {"mac": MAC2}, "lg": {"client_key": "k"}}]})


class Migration(Temp):
    def old(self):
        for ip, atv, paired in ((IP1, ATV1, True), (IP2, ATV2, False)):
            c, k = pem(atv)
            write(os.path.join(self.dir, "atv", ip, "cert.pem"), c)
            write(os.path.join(self.dir, "atv", ip, "key.pem"), k)
            if paired:
                write(os.path.join(self.dir, "atv", ip, "paired"), b"")
        write(os.path.join(self.dir, "atv", "192.0.2.99", "cert.pem"), b"broken")
        return {"devices": [{"ip": IP1, "name": "Demo Box"}],
                "samsung": {"tokens": {MAC1: "tok", "192.0.2.21": "tok2"},
                            "webos_keys": {"192.0.2.30": "lgkey", MAC2: "lgkey"},
                            "tvs": [{"ip": "192.0.2.20", "mac": MAC1, "name": "Demo Samsung"}]}}

    def test_copies_once_and_deletes_nothing(self):
        conf = self.old()
        before = json.dumps(conf), sorted((d, tuple(f)) for d, _, f in os.walk(os.path.join(self.dir, "atv")))
        v = self.open(conf)
        self.assertEqual((json.dumps(conf), sorted((d, tuple(f)) for d, _, f in os.walk(os.path.join(self.dir, "atv")))),
                         before)
        self.assertEqual(v.secret("atv", IP1), PAIRED1)
        self.assertEqual(v.find("atv", IP1)["name"], "Demo Box")
        self.assertEqual(v.secret("atv", IP2), {**ATV2, "paired": False})
        tokens, keys = KV.store({}, "tokens"), KV.store({}, "webos_keys")
        self.assertEqual(KV.fetch(tokens, {"ip": "192.0.2.20", "mac": MAC1}), "tok")
        at_a_new_address = {"ip": "192.0.2.77", "mac": MAC1}  # known, but the key isn't sent there (test_tvtrust)
        self.assertEqual((KV.knows(tokens, at_a_new_address), KV.fetch(tokens, at_a_new_address)), (True, None))
        self.assertEqual(KV.fetch(tokens, {"ip": "192.0.2.21"}), "tok2")
        self.assertEqual(KV.fetch(keys, {"ip": "192.0.2.30", "mac": MAC2}), "lgkey")
        self.assertEqual(len(v.tvs), 5)                       # the LG is one TV, the broken pair is left out
        KV.VAULT.forget(v.find("atv", IP1))
        self.assertIsNone(self.open(conf).find("atv", IP1))   # a second start doesn't bring back what was forgotten

    def test_at_rest(self):
        v = self.open(self.old())
        raw = read(v.path)
        head = json.loads(raw)
        self.assertEqual(head["protect"], "dpapi" if P.IS_WIN else "none")
        if P.IS_WIN:
            self.assertNotIn(b"tok2", KF.unb64(head["data"]))
        else:
            self.assertEqual(os.stat(v.path).st_mode & 0o077, 0)

    def test_forget_takes_the_old_copies_too(self):
        conf = self.old()
        v = self.open(conf)
        for rec in (v.find("atv", IP1), v.find("samsung", ids={"mac": MAC1}), v.find("lg", ids={"mac": MAC2})):
            KV.forget_old(self.dir, conf, rec)
            v.forget(rec)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "atv", IP1)))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "atv", IP2, "key.pem")))
        self.assertEqual((conf["samsung"]["tokens"], conf["samsung"]["webos_keys"]), ({"192.0.2.21": "tok2"}, {}))


class WhichTv(Temp):
    def test_new_address(self):
        v = self.open()
        v.saw(IP1, {"mac": MAC1, "cast": "aa-bb"})
        v.put("atv", PAIRED1, IP1)
        v = self.open()                                       # another day, another address
        self.assertIsNone(v.find("atv", IP2))
        v.saw(IP2, {"cast": "AABB"}, "Demo Box")              # found by the search: the id without dashes
        self.assertEqual(v.secret("atv", IP2), PAIRED1)
        self.assertEqual((v.tvs[0]["ip"], v.tvs[0]["name"]), (IP2, "Demo Box"))
        self.assertEqual(self.open().tvs[0]["ip"], IP2)

    def test_another_tv_on_the_old_address(self):
        v = self.open()
        v.saw(IP1, {"mac": MAC1})
        v.put("atv", PAIRED1, IP1)
        v.put("samsung", {"token": "t1"}, IP1)
        v = self.open()
        self.assertIsNotNone(v.find("atv", IP1))              # nothing known about who is there: the address
        v.saw(IP1, {"mac": MAC2})
        self.assertIsNone(v.find("atv", IP1))
        self.assertIsNone(v.find("samsung", IP1))
        v.put("atv", PAIRED2, IP1)
        self.assertEqual(v.secret("atv", IP1), PAIRED2)
        self.assertEqual(v.secret("atv", ids={"mac": MAC1}), PAIRED1)      # the first TV's key is still its own

    def test_samsung_asks_by_its_own_mac(self):
        self.open()
        tokens = KV.store({}, "tokens")
        KV.put(tokens, {"ip": IP1, "mac": MAC1, "name": "Demo Samsung"}, "t1")
        self.assertEqual(KV.fetch(tokens, {"ip": IP1, "mac": MAC1}), "t1")
        self.assertTrue(KV.knows(tokens, {"ip": IP2, "mac": MAC1}))
        self.assertIsNone(KV.fetch(tokens, {"ip": IP2, "mac": MAC1}))     # anyone can say that MAC: test_tvtrust
        self.assertFalse(KV.knows(tokens, {"ip": IP1, "mac": MAC2}))
        self.assertEqual([d["ip"] for d in TA.known_tvs([{"ip": IP2, "mac": MAC1, "kind": "samsung"},
                                                         {"ip": IP1, "mac": MAC2, "kind": "samsung"}], {})], [IP2])

    def test_ids_by_weight(self):
        same = KV.same_tv
        self.assertTrue(same({"cast": "a", "mac": MAC1}, {"cast": "a", "mac": MAC2}))        # cable, then Wi-Fi
        self.assertFalse(same({"cast": "a", "mac": MAC1}, {"cast": "b", "mac": MAC1}))       # two TVs behind a repeater
        self.assertIsNone(same({"cast": "a"}, {"mac": MAC1}))

    def test_old_look_does_not_vouch_for_a_new_one(self):
        v = self.open()
        with mock.patch.object(KV.time, "monotonic", lambda: 100.0):
            v.saw(IP1, {"cast": "a"})
        with mock.patch.object(KV.time, "monotonic", lambda: 5000.0):
            v.saw(IP1, {"mac": MAC2})
        self.assertEqual(v.live(IP1), {"mac": MAC2})

    def test_copied_record_gets_its_ids_by_name_and_address(self):
        v = self.open()
        v.tvs = [{"ids": {}, "ip": IP1, "name": "Demo Box", "atv": PAIRED1}]
        v.saw(IP1, {"cast": "other"}, "Another name")
        self.assertEqual(v.tvs[0]["ids"], {})
        v.saw(IP1, {"cast": "c1"}, "Demo Box")
        v.saw(IP2, {"cast": "c1"}, "Demo Box")
        self.assertEqual(v.secret("atv", IP2), PAIRED1)


class Broken(Temp):
    def broken(self, make):
        v = self.open()
        v.put("samsung", {"token": "t1"}, IP1)
        make(v.path)
        before = read(v.path)
        v = self.open()
        return v, before

    def no_new_identity(self, v, before):
        self.assertFalse(v.put("atv", PAIRED2, IP2))
        self.assertFalse(v.save())
        with self.assertRaises(OSError):
            v.merge({"adb": [], "tvs": []}, False)
        self.assertEqual(read(v.path), before)
        kept = v.start_over()
        self.assertEqual(read(kept), before)
        self.assertTrue(v.put("atv", PAIRED2, IP2))
        self.assertIsNone(self.open().error)

    def test_decryption_fails(self):
        def other_user(path):
            head = json.loads(read(path))
            write(path, json.dumps({**head, "protect": "dpapi", "data": KF.b64(b"\x01" * 200)}).encode())
        v, before = self.broken(other_user)
        self.assertEqual(v.error, "locked")
        self.no_new_identity(v, before)

    def test_damaged_and_newer(self):
        for text, code in ((b"{", "damaged"), (b'{"format":"flingport-vault","v":2}', "newer")):
            v, before = self.broken(lambda path, text=text: write(path, text))
            self.assertEqual(v.error, code)
            self.no_new_identity(v, before)

    def test_retry(self):
        v = self.open()
        v.put("samsung", {"token": "t1"}, IP1)
        with mock.patch.object(KV, "unprotect", side_effect=OSError(13, "DPAPI")):
            self.assertFalse(v.load())
        self.assertTrue(v.load())
        self.assertEqual(v.secret("samsung", IP1), {"token": "t1"})


class Merge(Temp):
    FILE = {"adb": [], "tvs": [{"ids": {"mac": MAC1}, "ip": IP2, "name": "Theirs", "samsung": {"token": "new"}},
                               {"ids": {"mac": MAC2}, "ip": IP1, "lg": {"client_key": "k"}}]}

    def test_conflict_asks_then_keeps_or_replaces(self):
        v = self.open()
        v.put("samsung", {"token": "mine"}, IP1, {"mac": MAC1}, "Mine")
        self.assertEqual(v.conflicts(self.FILE), [("Mine", "samsung")])
        self.assertEqual(v.merge(self.FILE, replace=False), 1)
        self.assertEqual(v.secret("samsung", ids={"mac": MAC1}), {"token": "mine"})
        lg = v.find("lg", ids={"mac": MAC2})
        self.assertNotIn("ip", lg)                            # that address is our Samsung's here
        self.assertEqual(v.merge(self.FILE, replace=True), 1)
        self.assertEqual(v.secret("samsung", ids={"mac": MAC1}), {"token": "new"})
        self.assertEqual(v.conflicts(self.FILE), [])
        self.assertEqual(v.merge(self.FILE, replace=False), 0)

    def test_what_could_not_be_saved_is_not_there(self):
        """Else the TVs work until FlingPort is closed, and every key of the file is gone after it."""
        v = self.open()
        v.put("samsung", {"token": "mine"}, IP1, {"mac": MAC1}, "Mine")
        with mock.patch.object(v, "save", return_value=False), self.assertRaises(OSError):
            v.merge(self.FILE, replace=True)
        self.assertEqual(v.secret("samsung", ids={"mac": MAC1}), {"token": "mine"})
        self.assertIsNone(v.find("lg", ids={"mac": MAC2}))

    def test_refused_certificate_is_no_conflict(self):
        v = self.open()
        v.put("atv", {**ATV1, "paired": False}, IP1, {"mac": MAC1})
        content = {"adb": [], "tvs": [{"ids": {"mac": MAC1}, "atv": PAIRED2}]}
        self.assertEqual(v.conflicts(content), [])
        v.merge(content, replace=False)
        self.assertEqual(v.secret("atv", IP1), PAIRED2)
        v.merge({"adb": [], "tvs": [{"ids": {"mac": MAC1}, "atv": ATV2}]}, replace=False)
        self.assertTrue(v.secret("atv", IP1)["paired"])       # the same one, marked unpaired in the file

    def test_whole_way_to_another_computer(self):
        write(os.path.join(self.dir, "home", "adbkey"), pem(ATV1)[1])
        v = self.open()
        v.put("atv", PAIRED1, IP1, {"mac": MAC1}, "Demo Box")
        blob = KV.export_file("long enough")
        with tempfile.TemporaryDirectory() as other:
            w = KV.open_vault(other, {}, shared=os.path.join(other, "none"))
            content = KF.unseal(blob, "long enough")
            self.assertEqual((w.merge(content, False), KV.ADB.merge(content)), (1, 1))
            w.saw("192.0.2.200", {"mac": MAC1})
            self.assertEqual(w.secret("atv", "192.0.2.200"), PAIRED1)


class Adb(Temp):
    def test_copies_the_shared_key_and_never_touches_it(self):
        self.open()
        a = KV.ADB
        self.assertEqual(a.prints(), [])                      # no ~/.android/adbkey yet
        write(a.shared, pem(ATV1)[1])
        before = read(a.shared)
        self.assertTrue(a.capture())
        self.assertFalse(a.capture())
        write(a.shared, pem(ATV2)[1])                         # another program made a new one
        self.assertTrue(a.capture())
        self.assertEqual(len(a.prints()), 2)                  # TVs that allowed the old one still let us in
        write(a.shared, before)
        self.assertEqual(a.forget(), 2)
        self.assertEqual(read(a.shared), before)
        self.assertFalse(a.capture())                         # forgotten: not taken again by itself
        self.assertEqual(a.merge({"adb": [{"pkcs8": ATV1["pkcs8"]}]}), 1)      # an import brings it back
        a.forget()
        write(a.shared, b"garbage")
        self.assertFalse(a.capture())

    def exe(self, name, marker):
        p = os.path.join(self.dir, name)
        write(p, b"MZ\0" + marker + b"\0")
        return p

    def test_own_server_only_where_it_is_safe(self):
        self.open()
        new, old = self.exe("adb.exe", b"ADB_USB"), self.exe("old-adb.exe", b"ADB_USB_LEGACY")
        with mock.patch.dict(os.environ):
            for k in (*KV._HAND_SET, "ADB_VENDOR_KEYS"):
                os.environ.pop(k, None)
            env = KV.adb_env(new)
            self.assertNotEqual(env["ANDROID_ADB_SERVER_PORT"], "5037")
            self.assertEqual((env["ADB_USB"], env["ADB_EMU"], env["ADB_VENDOR_KEYS"]), ("0", "0", KV.ADB.folder))
            self.assertIsNone(KV.adb_env(old))
            os.environ["ADB_VENDOR_KEYS"] = "theirs"
            self.assertEqual(KV.adb_env(new)["ADB_VENDOR_KEYS"], KV.ADB.folder + os.pathsep + "theirs")
            os.environ["ANDROID_ADB_SERVER_PORT"] = "5040"    # chosen by hand
            self.assertIsNone(KV.adb_env(new))

    def test_port_taken_by_something_else(self):
        folder = os.path.join(self.dir, "p")
        first = KV.own_port(folder)
        KV._port.clear()
        with socket.create_server(("127.0.0.1", first)) as srv:
            srv.settimeout(5)
            t = threading.Thread(target=lambda: srv.accept()[0].close())
            t.start()
            self.assertNotEqual(KV.own_port(folder), first)
            t.join()
        KV._port.clear()

    def test_every_adb_and_scrcpy_gets_it(self):
        seen = []
        with mock.patch.object(P, "TOOL_ENV", lambda exe: {"X_OWN": "1"}), \
                mock.patch.object(P.subprocess, "run", lambda cmd, **kw: seen.append((cmd[0], kw.get("env")))), \
                mock.patch.object(P.subprocess, "Popen", lambda cmd, **kw: seen.append((cmd[0], kw.get("env")))):
            for exe in ("C:/x/adb.exe", "/usr/bin/scrcpy", "arp"):
                P.run([exe, "a"])
                P.popen([exe, "a"])
        self.assertEqual([(e, bool(env and env["X_OWN"] == "1" and "PATH" in env)) for e, env in seen],
                         [("C:/x/adb.exe", True)] * 2 + [("/usr/bin/scrcpy", True)] * 2 + [("arp", False)] * 2)

    def test_tools_never_stop_the_shared_server(self):
        self.exe("adb.exe" if P.IS_WIN else "adb", b"OLD")
        calls = []
        with mock.patch.object(P, "run", lambda cmd, **kw: calls.append(cmd)):
            F.fling_tools._adb_kill_server(self.dir)
        self.assertFalse([c for c in calls if "kill-server" in c])


class Remote(Temp):
    """The Android TV remote class with the vault: which certificate goes to which address."""

    def setUp(self):
        super().setUp()
        self.vault = self.open()
        for name, value in (("DATA", self.dir),):
            p = mock.patch.object(F, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.arp = {}
        p = mock.patch.object(F.KA, "neighbour_mac", lambda ip: self.arp.get(ip, ""))
        p.start()
        self.addCleanup(p.stop)
        self.used = []
        test = self

        class Lib:
            refuse, is_on, current_app, volume_info = False, True, None, None

            def __init__(self, name, cert, key, host, **kw):
                self.host, self._ssl_context, self.cert = host, None, cert

            def __getattr__(self, name):                      # callbacks, disconnect, keep_reconnecting
                return lambda *a, **k: None

            async def async_connect(self):
                test.used.append((self.host, read(self.cert)))
                if Lib.refuse:
                    raise type("InvalidAuth", (Exception,), {})()

            async def async_start_pairing(self):
                test.used.append((self.host, read(self.cert)))

            async def async_finish_pairing(self, pin):
                pass
        self.Lib = Lib
        p = mock.patch("androidtvremote2.AndroidTVRemote", Lib)
        p.start()
        self.addCleanup(p.stop)
        self.atv = F.ATV()
        self.addCleanup(lambda: self.atv.loop.call_soon_threadsafe(self.atv.loop.stop))

    def connect(self, ip):
        return asyncio.run_coroutine_threadsafe(self.atv._connect(ip), self.atv.loop).result(10)

    def test_learns_the_tv_then_follows_it(self):
        self.vault.tvs = [{"ids": {}, "ip": IP1, "atv": PAIRED1}]          # copied from an older version
        self.arp = {IP1: MAC1}
        self.connect(IP1)
        self.assertEqual(self.vault.tvs[0]["ids"], {"mac": MAC1})
        self.arp = {IP2: MAC1, IP1: MAC2}
        self.connect(IP2)
        self.assertEqual(self.used, [(IP1, pem(ATV1)[0]), (IP2, pem(ATV1)[0])])
        with self.assertRaises(F._Closed):                                 # another TV at the first address
            self.connect(IP1)
        self.assertEqual(len(self.used), 2)
        self.assertFalse(self.atv.paired(IP1))

    def test_refusal_keeps_the_certificate(self):
        self.vault.put("atv", PAIRED1, IP1)
        self.Lib.refuse = True
        with mock.patch.object(F.asyncio, "sleep", new=_no_sleep), self.assertRaises(Exception):
            self.atv._go(self.atv._connect(IP1), IP1).result(10)
        time.sleep(0.2)
        self.assertTrue(self.atv.paired(IP1))       # dropped handshakes alone are not a "no"
        with mock.patch.object(F.asyncio, "sleep", new=_no_sleep), self.assertRaises(Exception):
            self.atv._auth_fail.clear()
            self.atv._distrusted[IP1] = True        # clear rejections for over a minute
            self.atv._go(self.atv._connect(IP1), IP1).result(10)
        for _ in range(100):
            if not self.atv.paired(IP1):
                break
            time.sleep(0.02)
        self.assertTrue(self.atv.forgotten(IP1))
        self.assertEqual(self.vault.secret("atv", IP1)["cert"], ATV1["cert"])

    def test_forgotten_only_after_a_minute_of_clear_rejections(self):
        no = Exception("Need to pair")
        no.__cause__ = OSError("[SSL: SSLV3_ALERT_CERTIFICATE_UNKNOWN] sslv3 alert certificate unknown")
        with mock.patch.object(F.time, "monotonic") as clock:
            for at, gone in ((1000, False), (1002, False), (1006, False), (1062, True)):
                clock.return_value = at
                self.atv._rejected(IP1, no)
                self.assertEqual(bool(self.atv._distrusted.get(IP1)), gone, at)
            self.atv._rejected(IP2, Exception("connection reset"))
        self.assertNotIn(IP2, self.atv._rejections)

    def pair(self, ip):
        said = []
        self.atv.pairing.connect(lambda st, msg: said.append((st, msg)), type=F.Qt.ConnectionType.DirectConnection)
        self.atv.start_pairing(ip)
        for _ in range(500):
            APP.processEvents()                               # ATV tells the panel on the Qt thread
            if said and said[-1][0] in ("pin", "failed"):
                return said[-1]
            time.sleep(0.02)
        self.fail(said)

    def test_pairing_is_kept_only_when_it_worked(self):
        self.arp = {IP1: MAC1}
        self.assertEqual(self.pair(IP1)[0], "pin")
        self.assertEqual(self.vault.tvs, [])
        self.atv.finish_pairing("123456")
        for _ in range(500):
            if self.atv.connected:
                break
            time.sleep(0.02)
        self.assertTrue(self.atv.paired(IP1))
        self.assertEqual(self.vault.tvs[0]["ids"], {"mac": MAC1})
        left = os.listdir(os.path.join(self.dir, "keys", "remote"))
        self.assertTrue(left and all(n.endswith(".pem") for n in left))    # certificates only, no keys

    def test_no_pairing_over_a_vault_that_does_not_open(self):
        self.vault.error = "locked"
        st, msg = self.pair(IP1)
        self.assertEqual(st, "failed")
        self.assertIn("Настройки → Ключи", msg)
        self.assertEqual(self.used, [])


async def _no_sleep(_s):
    return None


class RealTls(Temp):
    def test_the_library_gets_a_working_key_from_memory(self):
        """A TLS server that lets in only this certificate, the real library class on the other side."""
        from androidtvremote2 import AndroidTVRemote
        c, k = pem(ATV2)
        write(os.path.join(self.dir, "tv.pem"), c + k)
        write(os.path.join(self.dir, "known.pem"), pem(ATV1)[0])
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(os.path.join(self.dir, "tv.pem"))
        ctx.load_verify_locations(os.path.join(self.dir, "known.pem"))
        ctx.verify_mode = ssl.CERT_REQUIRED
        got = []

        async def run(atv):
            srv = await asyncio.start_server(
                lambda r, w: (got.append(w.get_extra_info("ssl_object").getpeercert(True)), w.close()),
                "127.0.0.1", 0, ssl=ctx)
            port = srv.sockets[0].getsockname()[1]
            r = KV.use_atv(AndroidTVRemote, "Fling (test)", "127.0.0.1", atv, os.path.join(self.dir, "remote"),
                           api_port=port, loop=asyncio.get_running_loop())
            try:
                await asyncio.wait_for(r.async_connect(), 10)
            except Exception:                                 # this TV says nothing more: only the handshake matters
                pass
            srv.close()
        asyncio.run(run(PAIRED1))
        self.assertEqual(got, [KF.unb64(ATV1["cert"])])
        asyncio.run(run(PAIRED2))
        self.assertEqual(len(got), 1)                         # a stranger's certificate stays outside


class Page(Temp):
    def setUp(self):
        super().setUp()
        p = [mock.patch.object(F, "DATA", self.dir), mock.patch.object(F, "save_conf", lambda c: None),
             mock.patch.object(F, "load_conf", lambda: {}), mock.patch.object(KUI, "_restart_sessions")]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        self.restart = KUI._restart_sessions
        if F.T is None:
            F.T = F.Theme(APP, {})
        S.F = F
        self.vault = self.open()
        from PyQt6.QtWidgets import QWidget

        class Win(QWidget):
            _page = staticmethod(S.SettingsWindow._page)
        self.win = Win()
        self.win.state = mock.Mock(conf={}, devices=[{"ip": IP1, "name": "Demo Box"}])

        def bg(fn, done=None):                                # at once, in this thread
            try:
                r, e = fn(), None
            except Exception as ex:
                r, e = None, ex
            if done:
                done(r, e)
        self.win.state.bg = bg

    def page(self):
        return KUI.KeysPage(self.win)

    def test_list_and_forget(self):
        self.vault.put("atv", PAIRED1, IP1)
        self.vault.put("samsung", {"token": "t"}, IP2, {"mac": MAC2}, "Demo Samsung")
        page = self.page()
        self.assertEqual(page.list.count(), 2)
        self.assertEqual(self.vault.tvs[0]["name"], "Demo Box")
        with mock.patch.object(page, "_ask", return_value=False):
            page._forget(self.vault.tvs[0])
        self.assertEqual(len(self.vault.tvs), 2)
        with mock.patch.object(page, "_ask", return_value=True):
            page._forget(self.vault.tvs[0])
        self.assertEqual((page.list.count(), [t["name"] for t in self.vault.tvs]), (1, ["Demo Samsung"]))
        self.restart.assert_called_once()

    def test_export_then_import_with_a_wrong_passphrase_first(self):
        self.vault.put("samsung", {"token": "t"}, IP2, {"mac": MAC2}, "Demo Samsung")
        page, path = self.page(), os.path.join(self.dir, "out")
        words = iter(["long enough", "wrong word", "long enough"])
        errors = []

        class Dlg:
            def __init__(self, F_, S_, parent, new, error=""):
                errors.append(error)

            def exec(self):
                self.passphrase = next(words)
                return QDialog.DialogCode.Accepted
        with mock.patch.object(KUI, "PassDialog", Dlg), \
                mock.patch.object(KUI.QFileDialog, "getSaveFileName", lambda *a: (path, "")), \
                mock.patch.object(KUI.QFileDialog, "getOpenFileName", lambda *a: (path + ".flingkeys", "")):
            page.export()
            self.vault.forget(self.vault.tvs[0])
            page.import_()
        self.assertEqual(errors, ["", "", KUI.FILE_ERRORS["auth"]])        # asked again right there
        self.assertEqual(self.vault.secret("samsung", IP2, {"mac": MAC2}), {"token": "t"})

    def test_conflict_cancel_changes_nothing(self):
        self.vault.put("samsung", {"token": "mine"}, IP1, {"mac": MAC1})
        page = self.page()
        for answer, want in ((None, "mine"), (False, "mine"), (True, "new")):
            with mock.patch.object(page, "_ask_replace", return_value=answer):
                page._merge({"adb": [], "tvs": [{"ids": {"mac": MAC1}, "samsung": {"token": "new"}}]})
            self.assertEqual(self.vault.secret("samsung", IP1), {"token": want})

    def test_locked_vault_says_so_and_offers_ways_out(self):
        self.vault.error = "locked"
        page = self.page()
        self.assertFalse(page.bad.isHidden())
        self.assertTrue(page.box.isHidden())
        self.assertFalse(page.exp.isEnabled())
        page._retry()
        self.assertTrue(page.bad.isHidden())

    def test_every_text_has_english(self):
        known = {ru for ru, _en in KUI.PHRASES}
        for text in (*KUI.ERRORS.values(), *KUI.FILE_ERRORS.values(), *KUI.KIND_NAMES.values()):
            self.assertIn(text, known)
        with mock.patch.object(F, "LANG", "en"):
            for ru in known:
                self.assertNotRegex(F.tr(ru), "[а-яё]", ru)


if __name__ == "__main__":
    unittest.main()
