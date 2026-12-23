# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The key vault: what lets FlingPort into each TV, so a TV is paired once.

  DATA/keys/vault.json      Android TV remote certificates with their keys, Samsung tokens, LG keys:
                            one record per TV. Windows: encrypted with DPAPI for this user. Linux:
                            readable by the owner only (0600).
  DATA/keys/climate_token.json   The Home Assistant address and token (class Secrets), protected the same way.
                            A file of its own: it is never in an export, and it opens when the vault doesn't.
  DATA/keys/adb/*.adb_key   ADB keys. The adb program reads them itself, so they are plain files for
                            the owner only — as adb keeps its own in ~/.android.

A record is found by what stays with the TV (`ids`: MAC, Cast id), the address is only a fallback; a TV
that took over another one's address is never given that one's secret once their ids are known to
differ. What older versions kept (DATA/atv/<ip>/, fling.json, ~/.android) is copied, not moved.

DPAPI protects the file on a stolen disk, in a backup and from other accounts. It does not protect from
a program running as the same user: that one can ask Windows to decrypt it, just as FlingPort does.

ADB. The adb *server* holds the keys, and it takes ADB_VENDOR_KEYS only when it starts; the usual one
(port 5037) belongs to Android Studio and others too. So FlingPort runs its own server on its own port
(`adb_env`), which loads the folder above besides ~/.android/adbkey. It looks at no USB device and no
emulator and connects to nothing by itself: those stay with the usual server. On Windows adb takes
~/.android from the system, not from the environment, and a TV that knows none of the keys is always
asked about ~/.android/adbkey — so that key is copied here too, and TVs that allowed it stay open even
if another program replaces it.

No Qt here; fling_keys_ui.py is the Settings page, fling_keyfile.py the export file."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import secrets
import shutil
import socket
import sys
import threading
import time
import zlib

import fling_conf as CF
import fling_keyfile as KF
from fling_keyfile import norm_mac
import fling_tvtrust as TR

KINDS = {"atv": None, "samsung": "token", "lg": "client_key"}      # secret → its one field (atv: several)
_TOGETHER = 120.0        # s: ids seen this close together belong to the same TV
IS_WIN = sys.platform == "win32"


# ---------------------------------------------------------------- files for the owner only

def _write(path: str, data: bytes) -> None:
    """Atomic, 0600 (on Windows the profile folder's own rights: the user, SYSTEM, administrators)."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(5):                  # an antivirus holds the target for a moment
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.2)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _dpapi(data: bytes, protect_it: bool) -> bytes:
    import ctypes
    from ctypes import wintypes as W

    class Blob(ctypes.Structure):
        _fields_ = [("n", W.DWORD), ("p", ctypes.c_void_p)]
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    fn = crypt32.CryptProtectData if protect_it else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   W.DWORD, ctypes.POINTER(Blob)]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.c_void_p)), Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):      # 1: never ask on the screen
        raise OSError(ctypes.get_last_error(), "DPAPI")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(out.p)


def protect(data: bytes) -> tuple[str, bytes]:
    return ("dpapi", _dpapi(data, True)) if IS_WIN else ("none", data)


def unprotect(how: str, data: bytes) -> bytes:
    if how == "dpapi" and IS_WIN:
        return _dpapi(data, False)
    if how == "none":
        return data
    raise OSError(f"can't open protection {how!r} here")


class Secrets:
    """Secrets that belong to no TV, a file each, protected as the vault. get() gives None when there is
    nothing and raises when there is something it can't open; set() then writes over it (unlike a TV's
    key, such a secret is easy to make again, and the user has just entered a new one)."""

    def __init__(self, folder: str):
        self.folder = folder

    def _path(self, name: str) -> str:
        return os.path.join(self.folder, name + ".json")

    def get(self, name: str) -> str | None:
        try:
            with open(self._path(name), "rb") as f:
                head = json.loads(f.read().decode("utf-8"))
        except FileNotFoundError:
            return None
        if not isinstance(head, dict) or head.get("format") != "flingport-secret" or head.get("v") != 1:
            raise ValueError("not a secret")
        return unprotect(str(head.get("protect")), KF.unb64(head.get("data"))).decode("utf-8")

    def set(self, name: str, value: str) -> None:
        how, data = protect(value.encode("utf-8"))
        _write(self._path(name), json.dumps({"format": "flingport-secret", "v": 1, "protect": how,
                                             "data": KF.b64(data)}).encode("ascii"))

    def delete(self, name: str) -> None:
        try:
            os.remove(self._path(name))
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------- which TV

def _norm(k: str, v) -> str:
    v = str(v or "")
    return norm_mac(v) if k == "mac" else v.strip().lower().replace("-", "")     # a Cast id comes with or without "-"


def same_tv(a: dict, b: dict) -> bool | None:
    """The surest id both have decides; None: nothing to compare. The MAC comes after the Cast id: a TV
    on a cable and on Wi-Fi has two, and behind some Wi-Fi repeaters several TVs show the same one."""
    for k in ("serial", "cast", "mac", "mdns"):
        if _norm(k, a.get(k)) and _norm(k, b.get(k)):
            return _norm(k, a[k]) == _norm(k, b[k])
    return None


class Vault:
    """folder=None: in memory only (tests, and until the app opens the real one)."""

    def __init__(self, folder: str | None = None):
        self.folder = folder
        self.path = os.path.join(folder, "vault.json") if folder else None
        self.lock = threading.RLock()
        self.tvs: list[dict] = []
        self.migrated = False
        self.error: str | None = None       # "locked" | "damaged" | "newer": the file stays, nothing is written over it
        self._old: list[tuple] = []         # (record, kind) kept by a version that didn't remember where a key works
        self._seen: dict[str, dict] = {}    # ip → {id name: (value, when)}: what the network says in this run
        self.load()

    def load(self) -> bool:
        """Reads the vault. On failure `error` is set and the file is kept as it is."""
        with self.lock:
            self.error = None
            if not self.path:
                return True
            try:
                raw = CF.read_held(self.path)
            except FileNotFoundError:
                return True
            except OSError as e:
                return self._bad("locked", e)
            try:
                head = json.loads(raw.decode("utf-8"))
                if head.get("format") != "flingport-vault" or not isinstance(head.get("v"), int):
                    raise ValueError("not a vault")
                if head["v"] > 1:
                    return self._bad("newer", head["v"])
                data = KF.unb64(head.get("data"))
            except (ValueError, AttributeError, KF.KeyFileError) as e:
                return self._bad("damaged", type(e).__name__)
            try:
                plain = unprotect(str(head.get("protect")), data)
            except OSError as e:
                return self._bad("locked", e)
            try:
                content = json.loads(plain.decode("utf-8"))
                tvs = KF.clean(content)["tvs"]
            except (ValueError, KF.KeyFileError) as e:
                return self._bad("damaged", type(e).__name__)
            self._old = [(r, k) for r in tvs for k in TR.KINDS if k in r and k not in r.get("at", {})]
            for r in tvs:
                TR.settle(r)
            self.tvs, self.migrated = tvs, bool(content.get("migrated"))
            return True

    def _bad(self, code: str, why) -> bool:
        self.error, self.tvs = code, []
        print(f"keys: the vault can't be opened ({code}: {why}); the file is kept", flush=True)
        return False

    def save(self) -> bool:
        with self.lock:
            if self.error:
                return False
            if not self.path:
                return True
            try:
                how, data = protect(json.dumps({"migrated": self.migrated, "tvs": self.tvs}, ensure_ascii=False).encode())
                _write(self.path, json.dumps({"format": "flingport-vault", "v": 1, "protect": how,
                                              "data": KF.b64(data)}).encode("ascii"))
                return True
            except OSError as e:
                print("keys: could not save the vault:", e, flush=True)
                return False

    def start_over(self) -> str | None:
        """The user's choice when the vault can't be opened: an empty one, the old file kept beside it."""
        with self.lock:
            kept = None
            if self.error and self.path and os.path.exists(self.path):
                kept = f"{self.path}.unreadable-{time.strftime('%Y%m%d-%H%M%S')}"
                os.replace(self.path, kept)
            self.error, self.tvs, self.migrated = None, [], True
            self.save()
            return kept

    # ---- finding a TV's record
    def saw(self, ip: str, ids: dict, name: str = "") -> None:
        """The network just said who is at `ip`. A known TV's record follows it to its new address."""
        ids = {k: str(v) for k, v in (ids or {}).items() if k in KF.IDS and _norm(k, v)}
        if not ip or not ids:
            return
        with self.lock:
            now = time.monotonic()
            self._seen.setdefault(ip, {}).update({k: (v, now) for k, v in ids.items()})
            live, changed = self.live(ip), False
            for r in self.tvs:
                who = same_tv(r["ids"], live)
                # copied from an older version, no ids yet: the same address under the same name is that TV
                if who is None and not r["ids"] and name and r.get("ip") == ip and r.get("name") == name:
                    who = True
                if who:
                    changed |= self._update(r, live, ip, name)
                elif who is False and r.get("ip") == ip:
                    del r["ip"]                           # another TV lives there now
                    changed = True
            if changed:
                self.save()

    def live(self, ip: str) -> dict:
        """The ids seen at `ip` in this run. Only the newest and what was seen together with it: an
        address can go to another TV between two looks."""
        seen = self._seen.get(ip) or {}
        newest = max((t for _v, t in seen.values()), default=0.0)
        return {k: v for k, (v, t) in seen.items() if newest - t <= _TOGETHER}

    @staticmethod
    def _update(r: dict, ids: dict, ip: str = "", name: str = "") -> bool:
        before = copy.deepcopy((r["ids"], r.get("ip"), r.get("name")))
        for k, v in ids.items():
            if _norm(k, v) and _norm(k, r["ids"].get(k)) != _norm(k, v):
                r["ids"][k] = norm_mac(v) if k == "mac" else v
        if ip:
            r["ip"] = ip
        if name:
            r["name"] = name
        return before != (r["ids"], r.get("ip"), r.get("name"))

    def find(self, kind: str, ip: str = "", ids: dict | None = None) -> dict | None:
        """The record whose `kind` secret belongs to the TV at `ip` / with `ids`, or None."""
        with self.lock:
            live = {**self.live(ip), **{k: v for k, v in (ids or {}).items() if v}}
            have = [r for r in self.tvs if kind in r]
            for r in have:
                if same_tv(r["ids"], live):
                    return r
            for r in have:
                if ip and r.get("ip") == ip and same_tv(r["ids"], live) is None:
                    return r
            return None

    def secret(self, kind: str, ip: str = "", ids: dict | None = None) -> dict | None:
        with self.lock:
            r = self.find(kind, ip, ids)
            return dict(r[kind]) if r else None

    def sendable(self, kind: str, ip: str, ids: dict | None = None) -> tuple[dict, str] | None:
        """(secret, pin) when this TV's key may be sent to `ip` (fling_tvtrust). `find` only knows whose
        key it is, by what the device says about itself."""
        with self.lock:
            r = self.find(kind, ip, ids)
            at = TR.row(r, kind, ip)
            return (dict(r[kind]), at["pin"]) if at else None

    def good(self, kind: str, ip: str, ids: dict | None, pin: str) -> None:
        """The TV took the key we have: its certificate is remembered."""
        with self.lock:
            r = self.find(kind, ip, ids)
            if TR.row(r, kind, ip) and TR.good(r, kind, ip, pin):
                self.save()

    def put(self, kind: str, value: dict, ip: str = "", ids: dict | None = None, name: str = "",
            pin: str = "") -> bool:
        """A TV let us in with this secret: keep it, and who and where the TV is. False: not saved."""
        with self.lock:
            if self.error:
                return False
            live = {**self.live(ip), **{k: v for k, v in (ids or {}).items() if v}}
            r = self.find(kind, ip, ids) or next((x for x in self.tvs if same_tv(x["ids"], live)), None)
            changed = r is None
            if r is None:
                r = {"ids": {}}
                self.tvs.append(r)
            changed |= self._update(r, live, ip, name)
            if r.get(kind) != value:
                r[kind] = dict(value)
                changed = True
            if kind in TR.KINDS:
                changed |= TR.good(r, kind, ip, pin)
            for x in self.tvs:                            # one address, one TV
                if x is not r and ip and x.get("ip") == ip and same_tv(x["ids"], r["ids"]) is False:
                    del x["ip"]
                    changed = True
            return self.save() if changed else True

    def set_paired(self, ip: str, on: bool) -> None:
        """The TV refused the remote's certificate, or took it again. The certificate stays either way."""
        with self.lock:
            r = self.find("atv", ip)
            if r and r["atv"].get("paired") is not on:
                r["atv"]["paired"] = on
                self.save()

    def forget(self, rec: dict, kinds=tuple(KINDS)) -> None:
        with self.lock:
            for k in kinds:
                rec.pop(k, None)
            TR.settle(rec)
            if not any(k in rec for k in KINDS):
                self.tvs = [r for r in self.tvs if r is not rec]
            self.save()

    def name_from(self, devices) -> None:
        """Names for records that have none, from the TVs FlingPort knows."""
        with self.lock:
            names = {d.get("ip"): d.get("name") for d in devices or [] if isinstance(d, dict)}
            for r in self.tvs:
                if not r.get("name") and names.get(r.get("ip")):
                    r["name"] = str(names[r["ip"]])

    # ---- what older versions kept: copied once, left where it is
    def last_used(self, conf: dict) -> None:
        """Up to 0.13 a Samsung found by its MAC at a new address got its key there and said nothing new, so the
        record kept the first address. Where such a TV was used last the settings know: that address counts,
        once, or the update would make a TV that hasn't moved since ask again."""
        with self.lock:
            old, self._old = self._old, []
            if not old:
                return
            sam = conf.get("samsung") if isinstance(conf.get("samsung"), dict) else {}
            known = [d for lst in ([conf.get("device")], conf.get("devices"), sam.get("tvs"), conf.get("manual"))
                     if isinstance(lst, list) for d in lst if isinstance(d, dict)]
            for r, kind in old:
                mac = norm_mac(r["ids"].get("mac"))
                ip = next((d["ip"] for d in known if mac and norm_mac(d.get("mac")) == mac and isinstance(d.get("ip"), str)
                           and d.get("kind") in (None, "", "webos" if kind == "lg" else kind)), "")
                TR.good(r, kind, ip, "")
            self.save()                                   # from now on a new address needs the TV's own "Allow"

    def migrate(self, data: str, conf: dict) -> int:
        """DATA/atv/<ip>/ and fling.json's Samsung tokens and LG keys → records. Returns how many."""
        with self.lock:
            if self.error or self.migrated:
                return 0
            sam = conf.get("samsung") if isinstance(conf.get("samsung"), dict) else {}
            known = [d for lst in (conf.get("devices"), conf.get("manual"), sam.get("tvs")) if isinstance(lst, list)
                     for d in lst if isinstance(d, dict)]
            names = {d.get("ip"): str(d.get("name") or "") for d in known}
            new: list[dict] = []
            base = os.path.join(data, "atv")
            for host in sorted(os.listdir(base)) if os.path.isdir(base) else []:
                atv = _read_old_atv(os.path.join(base, host))
                if atv:
                    new.append({"ids": {}, "ip": host, "name": names.get(host) or "", "atv": atv})
            for kind, where in (("samsung", "tokens"), ("lg", "webos_keys")):
                old = sam.get(where) if isinstance(sam.get(where), dict) else {}
                by_value: dict[str, dict] = {}            # an LG key is kept twice: by MAC and by address
                for key, value in old.items():
                    if not isinstance(value, str) or not value:
                        continue
                    r = by_value.setdefault(value, {"ids": {}, kind: {KINDS[kind]: value}})
                    mac = norm_mac(key) if ":" in key else ""
                    d = next((d for d in known if (mac and norm_mac(d.get("mac")) == mac) or d.get("ip") == key), {})
                    if mac:
                        r["ids"]["mac"] = mac
                        if d.get("ip"):
                            r["ip"] = d["ip"]
                    else:
                        r.setdefault("ip", key)
                    if d.get("name"):
                        r["name"] = str(d["name"])
                new += by_value.values()
            for r in new:
                if not r.get("name"):
                    r.pop("name", None)
                TR.settle(r)
            self.tvs += new
            self.migrated = True
            if not self.save():
                self.migrated = False                     # try again at the next start
            print(f"keys: {len(new)} pairing(s) copied into the vault", flush=True)
            return len(new)

    # ---- export / import
    def content(self) -> dict:
        with self.lock:
            return {"tvs": copy.deepcopy(self.tvs)}

    def _match(self, t: dict) -> dict | None:
        for r in self.tvs:
            if same_tv(r["ids"], t["ids"]):
                return r
        return next((r for r in self.tvs if t.get("ip") and r.get("ip") == t["ip"]
                     and same_tv(r["ids"], t["ids"]) is None), None)

    @staticmethod
    def _differs(r: dict, t: dict, kind: str) -> bool:
        if kind not in r or kind not in t:
            return False
        if kind == "atv":                                 # one the TV has refused is nothing to keep
            return r["atv"].get("paired") is True and any(r["atv"][k] != t["atv"][k] for k in ("cert", "pkcs8"))
        return r[kind] != t[kind]

    def conflicts(self, content: dict) -> list[tuple[str, str]]:
        """(TV, kind) where the file has another secret than the vault."""
        with self.lock:
            out = []
            for t in content["tvs"]:
                r = self._match(t)
                out += [(r.get("name") or t.get("name") or r.get("ip") or "?", k) for k in KINDS
                        if r and self._differs(r, t, k)]
            return out

    def merge(self, content: dict, replace: bool) -> int:
        """Adds the file's secrets; a different one that is here stays unless `replace`. Returns how
        many secrets came in."""
        with self.lock:
            if self.error:
                raise OSError("the vault is not open")
            before, n = copy.deepcopy(self.tvs), 0
            for t in copy.deepcopy(content["tvs"]):
                TR.settle(t)
                r = self._match(t)
                if r is None:
                    r = {"ids": {}}
                    if t.get("name"):
                        r["name"] = t["name"]
                    # an address from another network may be another TV's here
                    if t.get("ip") and not any(x.get("ip") == t["ip"] for x in self.tvs):
                        r["ip"] = t["ip"]
                    self.tvs.append(r)
                for k, v in t["ids"].items():
                    r["ids"].setdefault(k, v)
                for k in KINDS:
                    if k not in t or r.get(k) == t[k] or (self._differs(r, t, k) and not replace):
                        continue
                    if k == "atv" and k in r and r[k]["cert"] == t[k]["cert"] and not t[k]["paired"]:
                        continue                          # the same certificate, and ours is known to work
                    r[k] = dict(t[k])
                    if k in TR.KINDS:                     # where it worked, unless another TV lives there here
                        taken = {x.get("ip") for x in self.tvs if x is not r}
                        r.setdefault("at", {})[k] = \
                            [a for a in t["at"][k] if a["ip"] not in taken] or r.get("at", {}).get(k, [])
                    n += 1
            if not self.save():
                self.tvs = before
                raise OSError("the vault could not be saved")
            return n


def _read_old_atv(folder: str) -> dict | None:
    try:
        with open(os.path.join(folder, "cert.pem"), "rb") as c, open(os.path.join(folder, "key.pem"), "rb") as k:
            return atv_from_pem(c.read(), k.read(), os.path.exists(os.path.join(folder, "paired")))
    except (OSError, ValueError, TypeError) as e:
        if os.path.exists(os.path.join(folder, "cert.pem")):
            print("keys: an old remote pairing could not be read:", type(e).__name__, flush=True)
        return None


# ---------------------------------------------------------------- the Android TV remote's certificate

def atv_from_pem(cert: bytes, key: bytes, paired: bool) -> dict:
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as S
    der = S.load_pem_private_key(key, None).private_bytes(S.Encoding.DER, S.PrivateFormat.PKCS8, S.NoEncryption())
    return {"cert": KF.b64(x509.load_pem_x509_certificate(cert).public_bytes(S.Encoding.DER)),
            "pkcs8": KF.b64(der), "paired": paired}


def new_atv(client_name: str) -> dict:
    from androidtvremote2.certificate_generator import generate_selfsigned_cert
    return atv_from_pem(*generate_selfsigned_cert(client_name), False)


def use_atv(remote_class, client_name: str, host: str, atv: dict, folder: str, **kw):
    """An AndroidTVRemote with this certificate. The library (and Python's ssl) want file names: the
    certificate, which is public, becomes a file; the private key is on the disk only for the moment
    of loading, encrypted with a password that exists only in memory."""
    import ssl
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as S
    der = KF.unb64(atv["cert"])
    cert = os.path.join(folder, hashlib.sha256(der).hexdigest()[:16] + ".pem")
    _write(cert, x509.load_der_x509_certificate(der).public_bytes(S.Encoding.PEM))
    r = remote_class(client_name, cert, cert + ".key", host, **kw)
    if not hasattr(r, "_ssl_context"):                    # never fall through to "no key file: pair again"
        raise RuntimeError("androidtvremote2: this version is not supported")
    password = secrets.token_hex(32).encode()
    tmp = f"{cert}.{secrets.token_hex(8)}.key"
    _write(tmp, S.load_der_private_key(KF.unb64(atv["pkcs8"]), None).private_bytes(
        S.Encoding.PEM, S.PrivateFormat.PKCS8, S.BestAvailableEncryption(password)))
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE                   # as the library does: the TV's certificate is self-signed
        ctx.load_cert_chain(cert, tmp, password)
    finally:
        os.remove(tmp)
    r._ssl_context = ctx
    return r


# ---------------------------------------------------------------- Samsung tokens and LG keys, as the remotes use them

class Store:
    """One kind of secret with the face of the dict it replaced ({MAC or address: secret})."""

    def __init__(self, vault: Vault, kind: str):
        self.vault, self.kind, self.field = vault, kind, KINDS[kind]

    def _of(self, tv: dict) -> tuple[str, dict | None]:
        mac = norm_mac(tv.get("mac"))
        return tv.get("ip") or "", {"mac": mac} if mac else None

    def _get(self, ip: str, mac: str) -> str | None:
        s = self.vault.secret(self.kind, ip, {"mac": mac} if mac else None)
        return s[self.field] if s else None

    def get(self, key, default=None):
        """What is kept, not what may be sent: that is fetch()."""
        mac = norm_mac(key) if ":" in (key or "") else ""
        return self._get("" if mac else key or "", mac) or default

    def fetch(self, tv: dict) -> str | None:
        s = self.vault.sendable(self.kind, *self._of(tv))
        return s[0][self.field] if s else None

    def pin(self, tv: dict) -> str:
        s = self.vault.sendable(self.kind, *self._of(tv))
        return s[1] if s else ""

    def knows(self, tv: dict) -> bool:
        return self.vault.find(self.kind, *self._of(tv)) is not None

    def good(self, tv: dict, pin: str) -> None:
        self.vault.good(self.kind, *self._of(tv), pin)

    def put(self, tv: dict, value: str, pin: str = "") -> None:
        ip, ids = self._of(tv)
        self.vault.put(self.kind, {self.field: value}, ip, ids, tv.get("name") or "", pin)

    def __iter__(self):
        with self.vault.lock:
            recs = [r for r in self.vault.tvs if self.kind in r]
            return iter([k for r in recs for k in (r["ids"].get("mac"), r.get("ip")) if k])

    def clear(self) -> None:
        with self.vault.lock:
            for r in [r for r in self.vault.tvs if self.kind in r]:
                self.vault.forget(r, (self.kind,))


def fetch(store_, tv: dict) -> str | None:
    """This TV's secret, if it may be sent to where the TV is now (fling_tvtrust). `store_`: a Store, or
    the plain dict of the settings."""
    if isinstance(store_, Store):
        return store_.fetch(tv)
    v = store_.get(tv.get("mac") or "") or store_.get(tv.get("ip") or "")
    return str(v) if v else None


def put(store_, tv: dict, value: str, pin: str = "") -> None:
    if isinstance(store_, Store):
        store_.put(tv, value, pin)
    else:
        store_[tv.get("mac") or tv["ip"]] = value


def knows(store_, tv: dict) -> bool:
    """This TV (as it calls itself) was paired once, here or at another address."""
    return store_.knows(tv) if isinstance(store_, Store) else bool(fetch(store_, tv))


def pin(store_, tv: dict) -> str:
    """The certificate the TV must show before it gets its key; "": none seen yet."""
    return store_.pin(tv) if isinstance(store_, Store) else ""


def good(store_, tv: dict, pin_: str) -> None:
    if isinstance(store_, Store):
        store_.good(tv, pin_)


VAULT = Vault(None)                                       # open_vault() replaces it when the app starts


def store(sam: dict, where: str):
    """Samsung tokens ("tokens") / LG keys ("webos_keys") of conf["samsung"]: from the vault once it is
    open, otherwise the dict in the settings."""
    if VAULT.folder is None:
        return sam.setdefault(where, {})
    return Store(VAULT, "samsung" if where == "tokens" else "lg")


def forget_old(data: str, conf: dict, secret: dict) -> None:
    """The copies an older version left of a secret the user forgets."""
    sam = conf.get("samsung") if isinstance(conf.get("samsung"), dict) else {}
    for kind, where in (("samsung", "tokens"), ("lg", "webos_keys")):
        old, value = sam.get(where), (secret.get(kind) or {}).get(KINDS[kind])
        if isinstance(old, dict) and value:
            for k in [k for k, v in old.items() if v == value]:
                del old[k]
    base = os.path.join(data, "atv")
    if secret.get("atv") and os.path.isdir(base):
        for host in os.listdir(base):
            a = _read_old_atv(os.path.join(base, host))
            if a and a["cert"] == secret["atv"]["cert"]:
                shutil.rmtree(os.path.join(base, host), ignore_errors=True)


# ---------------------------------------------------------------- ADB keys

def shared_adb_key() -> str:
    """Where adb keeps this user's key. (adb 37 ignores ANDROID_USER_HOME.)"""
    return os.path.join(os.path.expanduser("~"), ".android", "adbkey")


class AdbKeys:
    """The folder FlingPort's adb server gets as ADB_VENDOR_KEYS (it reads *.adb_key)."""

    def __init__(self, folder: str, shared: str | None = None):
        self.folder, self.shared = folder, shared or shared_adb_key()
        self._skip = os.path.join(folder, "forgotten")    # fingerprints the user told FlingPort to forget

    @staticmethod
    def _parse(raw: bytes, pem: bool) -> tuple[str, bytes, bytes]:
        """(fingerprint, PEM, DER) of an RSA private key."""
        from cryptography.hazmat.primitives import serialization as S
        from cryptography.hazmat.primitives.asymmetric import rsa
        key = (S.load_pem_private_key if pem else S.load_der_private_key)(raw, None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("not RSA")
        pub = key.public_key().public_bytes(S.Encoding.DER, S.PublicFormat.SubjectPublicKeyInfo)
        out = [key.private_bytes(e, S.PrivateFormat.PKCS8, S.NoEncryption()) for e in (S.Encoding.PEM, S.Encoding.DER)]
        return hashlib.sha256(pub).hexdigest()[:16], out[0], out[1]

    def _forgotten(self) -> set[str]:
        try:
            with open(self._skip, encoding="ascii") as f:
                return set(f.read().split())
        except (OSError, UnicodeDecodeError):
            return set()

    def prints(self) -> list[str]:
        try:
            return sorted(n[:-8] for n in os.listdir(self.folder) if n.endswith(".adb_key"))
        except OSError:
            return []

    def _add(self, fp: str, pem: bytes) -> bool:
        if fp in self.prints():
            return False
        _write(os.path.join(self.folder, fp + ".adb_key"), pem)
        return True

    def capture(self) -> bool:
        """Copy adb's own key unless it is here already or was forgotten. True: a new one came in."""
        try:
            with open(self.shared, "rb") as f:
                fp, pem, _der = self._parse(f.read(), True)
            return fp not in self._forgotten() and self._add(fp, pem)
        except FileNotFoundError:
            return False                                  # adb makes it when its server first starts
        except (OSError, ValueError, TypeError) as e:
            print("keys: adb's own key could not be copied:", type(e).__name__, flush=True)
            return False

    def merge(self, content: dict) -> int:
        n, skip = 0, self._forgotten()
        for a in content["adb"]:
            fp, pem, _der = self._parse(KF.unb64(a["pkcs8"]), False)
            n += self._add(fp, pem)
            skip.discard(fp)                              # brought back on purpose
        if skip != self._forgotten():
            _write(self._skip, "\n".join(sorted(skip)).encode("ascii"))
        return n

    def content(self) -> list[dict]:
        out = []
        for fp in self.prints():
            try:
                with open(os.path.join(self.folder, fp + ".adb_key"), "rb") as f:
                    out.append({"pkcs8": KF.b64(self._parse(f.read(), True)[2])})
            except (OSError, ValueError, TypeError) as e:
                print(f"keys: ADB key {fp} could not be read:", type(e).__name__, flush=True)
        return out

    def forget(self) -> int:
        """Only FlingPort's copies: ~/.android/adbkey belongs to every program that uses adb."""
        fps = self.prints()
        if fps:
            _write(self._skip, "\n".join(sorted(self._forgotten() | set(fps))).encode("ascii"))
        for fp in fps:
            os.remove(os.path.join(self.folder, fp + ".adb_key"))
        return len(fps)


ADB: AdbKeys | None = None

# a server address the user set by hand (adb in another machine, WSL): theirs, not ours
_HAND_SET = ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT")
_can: dict[tuple, bool] = {}
_port: dict[str, int] = {}


def own_server_possible(adb: str) -> bool:
    """Only an adb that knows ADB_USB=0: an older one would fight the usual server over USB phones."""
    try:
        st = os.stat(adb)
        key = (adb, st.st_size, st.st_mtime_ns)
        if key not in _can:
            with open(adb, "rb") as f:
                _can[key] = b"\0ADB_USB\0" in f.read()
        return _can[key]
    except OSError:
        return False


def _adb_or_free(port: int) -> bool:
    """Nothing listens on the port, or an adb server does."""
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            pass
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5) as s:
            s.settimeout(1.0)
            s.sendall(b"000chost:version")
            return s.recv(4) == b"OKAY"
    except OSError:
        return False


def own_port(folder: str) -> int:
    """This user's port, the same every time: another account's FlingPort has another one."""
    if folder not in _port:
        first = 5137 + zlib.crc32(os.path.normcase(os.path.abspath(folder)).encode()) % 200
        _port[folder] = next((p for p in range(first, first + 10) if _adb_or_free(p)), first)
    return _port[folder]


def adb_env(adb: str) -> dict | None:
    """What adb and scrcpy get on top of the environment so that they use FlingPort's own server.
    None: the usual shared server, as before (an old adb, a server address set by hand)."""
    if ADB is None or any(os.environ.get(k) for k in _HAND_SET) or not own_server_possible(adb):
        return None
    theirs = os.environ.get("ADB_VENDOR_KEYS")
    return {"ANDROID_ADB_SERVER_PORT": str(own_port(ADB.folder)),
            "ADB_VENDOR_KEYS": ADB.folder + (os.pathsep + theirs if theirs else ""),
            "ADB_USB": "0", "ADB_EMU": "0", "ADB_MDNS_AUTO_CONNECT": "0"}


# ---------------------------------------------------------------- start

def open_vault(data: str, conf: dict, shared: str | None = None) -> Vault:
    """Opens DATA/keys, copying what older versions kept the first time."""
    global VAULT, ADB
    folder = os.path.join(data, "keys")
    VAULT = Vault(folder)
    VAULT.migrate(data, conf)
    VAULT.last_used(conf)
    ADB = AdbKeys(os.path.join(folder, "adb"), shared)
    ADB.capture()
    return VAULT


def export_file(passphrase: str) -> bytes:
    return KF.seal({"adb": ADB.content() if ADB else [], **VAULT.content()}, passphrase)
