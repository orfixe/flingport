# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Vizio, Sony Bravia (REST/IRCC) and Hisense VIDAA (MQTT) — protocol text with no Qt.

Wired into fling_nettv (KINDS / identify / remotes / volume). VIDAA needs user-supplied
client certificate paths; FlingPort never ships vendor app certs. An address that answers
Android TV remote port 6466 is never taken as one of these.
"""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import struct
import threading
import time
import uuid


def loads(text):
    """A device's JSON. Brackets in brackets without end are a RecursionError, which no `except ValueError` catches
    and which in a Qt slot takes the whole program down: here they are one more answer that isn't JSON."""
    try:
        return json.loads(text)
    except RecursionError:
        raise ValueError("JSON nested too deep") from None


# ---------------------------------------------------------------- Vizio (SmartCast HTTPS)

VIZIO_PORTS = (7345, 9000)
VIZIO_MDNS = "_viziocast._tcp"
VIZIO_DEVICE = "flingport"
VIZIO_NAME = "FlingPort"
# Android keycode → (CODESET, CODE) for a TV class device (pyvizio DEVICE_CLASS_TV)
VIZIO_KEYS = {
    19: (3, 8), 20: (3, 0), 21: (3, 1), 22: (3, 7), 23: (3, 2), 66: (3, 2),
    4: (4, 0), 3: (4, 15), 82: (4, 8), 176: (4, 8), 165: (4, 6),
    24: (5, 1), 25: (5, 0), 164: (5, 4),
    126: (2, 3), 127: (2, 2), 85: (2, 3), 89: (2, 1), 90: (2, 0),
    166: (8, 1), 167: (8, 0), 178: (7, 1), 111: (9, 0),
    26: (11, 2), 223: (11, 0), 224: (11, 1),
}


def vizio_url(ip: str, port: int, path: str) -> str:
    return f"https://{ip}:{port}{path}"


def vizio_auth_headers(token: str | None) -> dict:
    return {"AUTH": token} if token else {}


def vizio_pair_start_body(device_id: str = VIZIO_DEVICE, name: str = VIZIO_NAME) -> str:
    return json.dumps({"DEVICE_ID": device_id, "DEVICE_NAME": name})


def vizio_pair_finish_body(pin: str, challenge_type, pair_token,
                           device_id: str = VIZIO_DEVICE, name: str = VIZIO_NAME) -> str:
    return json.dumps({
        "DEVICE_ID": device_id, "DEVICE_NAME": name,
        "CHALLENGE_TYPE": int(challenge_type), "RESPONSE_VALUE": str(pin).strip(),
        "PAIRING_REQ_TOKEN": pair_token})


def vizio_key_body(codeset: int, code: int, action: str = "KEYPRESS") -> str:
    return json.dumps({"KEYLIST": [{"CODESET": int(codeset), "CODE": int(code), "ACTION": action}]})


def vizio_item(obj, *names: str):
    """VALUE of the first ITEM whose CNAME/NAME matches one of names (case-insensitive)."""
    if not isinstance(obj, dict):
        return None
    items = obj.get("ITEMS") or obj.get("ITEMS".lower())
    if not isinstance(items, list):
        # flat {name: value} answers some firmwares use
        for n in names:
            if n in obj:
                return obj[n]
            for k, v in obj.items():
                if str(k).lower() == n.lower():
                    return v
        return None
    want = {n.lower() for n in names}
    for it in items:
        if not isinstance(it, dict):
            continue
        cname = str(it.get("CNAME") or it.get("NAME") or "").lower()
        if cname in want:
            return it.get("VALUE")
    return None


def vizio_info(text: str) -> dict | None:
    """{name, model} from /state/device/deviceinfo (or similar); None when it isn't Vizio JSON."""
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict):
        return None
    # a genuine answer has ITEMS or known flat keys; HTML / empty is not
    if "ITEMS" not in m and not any(k in m for k in ("model_name", "ModelName", "NAME", "name")):
        if m.get("STATUS") is None and m.get("URI") is None:
            return None
    name = vizio_item(m, "name", "friendly_name", "device_name") or "Vizio TV"
    model = vizio_item(m, "model_name", "model", "ModelName") or ""
    if isinstance(name, dict):
        name = name.get("VALUE") or name.get("name") or "Vizio TV"
    if isinstance(model, dict):
        model = model.get("VALUE") or model.get("name") or ""
    name, model = str(name).strip() or "Vizio TV", str(model).strip()
    return {"name": name, "model": ("Vizio " + model).strip()}


def vizio_pair_start_parse(text: str) -> dict | None:
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict):
        return None
    items = m.get("ITEMS") if isinstance(m.get("ITEMS"), list) else None
    chall = pair = None
    if items:
        chall = vizio_item(m, "challenge_type", "CHALLENGE_TYPE")
        pair = vizio_item(m, "pairing_req_token", "PAIRING_REQ_TOKEN")
    else:
        chall = m.get("CHALLENGE_TYPE") or m.get("challenge_type")
        pair = m.get("PAIRING_REQ_TOKEN") or m.get("pairing_req_token")
    if chall is None or pair is None:
        return None
    return {"challenge_type": chall, "pairing_req_token": pair}


def vizio_pair_token(text: str) -> str | None:
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict):
        return None
    tok = vizio_item(m, "auth_token", "AUTH_TOKEN") if "ITEMS" in m else (m.get("AUTH_TOKEN") or m.get("auth_token"))
    return str(tok).strip() if tok else None


def vizio_power_on(text: str) -> bool | None:
    """True when the set reports power on from /state/device/power_mode."""
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    v = vizio_item(m, "power_mode", "PowerMode") if isinstance(m, dict) else None
    if v is None and isinstance(m, dict):
        v = m.get("VALUE") or m.get("value")
    try:
        return int(v) == 1
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- Sony Bravia (JSON-RPC + IRCC)

BRAVIA_PORTS = (80,)
BRAVIA_IRCC = "urn:schemas-sony-com:service:IRCC:1"
# Well-known IRCC codes (same set braviarc / HA use); a live set may replace them via getRemoteControllerInfo
BRAVIA_IRCC_CODES = {
    19: "AAAAAQAAAAEAAAB0Aw==",   # Up
    20: "AAAAAQAAAAEAAAB1Aw==",   # Down
    21: "AAAAAQAAAAEAAAA0Aw==",   # Left
    22: "AAAAAQAAAAEAAAAzAw==",   # Right
    23: "AAAAAQAAAAEAAABlAw==",   # Confirm
    66: "AAAAAQAAAAEAAABlAw==",
    4: "AAAAAQAAAAEAAAAjAw==",    # Return
    3: "AAAAAQAAAAEAAABgAw==",    # Home
    24: "AAAAAQAAAAEAAAAwAw==",   # VolumeUp
    25: "AAAAAQAAAAEAAAAxAw==",   # VolumeDown
    164: "AAAAAQAAAAEAAAAUAw==",  # Mute
    26: "AAAAAQAAAAEAAAAVAw==",   # Power (toggle)
    223: "AAAAAQAAAAEAAAAvAw==",  # PowerOff
    224: "AAAAAQAAAAEAAAAuAw==",  # PowerOn
    126: "AAAAAQAAAAEAAAAaAw==",  # Play
    127: "AAAAAQAAAAEAAAAZAw==",  # Pause
    85: "AAAAAQAAAAEAAAAaAw==",
    86: "AAAAAQAAAAEAAAAYAw==",   # Stop
    89: "AAAAAQAAAAEAAAAbAw==",   # Rewind
    90: "AAAAAQAAAAEAAAAcAw==",   # Forward
    165: "AAAAAQAAAAEAAAA6Aw==",  # Display
    166: "AAAAAQAAAAEAAAAQAw==",  # ChannelUp
    167: "AAAAAQAAAAEAAAARAw==",  # ChannelDown
    178: "AAAAAQAAAAEAAAAlAw==",  # Input
    82: "AAAAAgAAAJcAAAA2Aw==",   # Options / ActionMenu
    176: "AAAAAgAAAJcAAAA2Aw==",
}
_BRAVIA_DIGITS = {
    7: "AAAAAQAAAAEAAAAJAw==", 8: "AAAAAQAAAAEAAAAKAw==", 9: "AAAAAQAAAAEAAAALAw==",
    10: "AAAAAQAAAAEAAAAMAw==", 11: "AAAAAQAAAAEAAAANAw==", 12: "AAAAAQAAAAEAAAAOAw==",
    13: "AAAAAQAAAAEAAAAPAw==", 14: "AAAAAQAAAAEAAAAQAw==", 15: "AAAAAQAAAAEAAAARAw==",
    16: "AAAAAQAAAAEAAAAIAw==",  # 0 — digit codes vary; 16→0 uses Num0 alternate
}
# Num0..Num9 (braviarc): fix digit 0 and 7-9 properly
_BRAVIA_DIGITS = {
    7: "AAAAAQAAAAEAAAAJAw==",  # 1
    8: "AAAAAQAAAAEAAAAKAw==",  # 2
    9: "AAAAAQAAAAEAAAALAw==",  # 3
    10: "AAAAAQAAAAEAAAAMAw==", # 4
    11: "AAAAAQAAAAEAAAANAw==", # 5
    12: "AAAAAQAAAAEAAAAOAw==", # 6
    13: "AAAAAQAAAAEAAAAPAw==", # 7
    14: "AAAAAQAAAAEAAAAQAw==", # 8 — conflicts ChannelUp in some tables; IRCC Num8
    15: "AAAAAQAAAAEAAAARAw==", # 9
    16: "AAAAAQAAAAEAAAAIAw==", # 0
}
BRAVIA_IRCC_CODES = {**BRAVIA_IRCC_CODES, **_BRAVIA_DIGITS}


def bravia_rpc(method: str, params=None, version: str = "1.0", id_: int = 1) -> str:
    return json.dumps({"method": method, "params": params if params is not None else [],
                       "id": id_, "version": version})


def bravia_headers(psk: str | None) -> dict:
    h = {"Content-Type": "application/json"}
    if psk:
        h["X-Auth-PSK"] = str(psk)
    return h


def bravia_ircc_body(code: str) -> tuple[str, str]:
    """(SOAPACTION, body) for POST /sony/IRCC."""
    body = ('<?xml version="1.0"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:X_SendIRCC xmlns:u="{BRAVIA_IRCC}"><IRCCCode>{code}</IRCCCode></u:X_SendIRCC>'
            '</s:Body></s:Envelope>')
    return f'"{BRAVIA_IRCC}#X_SendIRCC"', body


def bravia_system_info(text: str) -> dict | None:
    """{name, model, mac?} from getSystemInformation result JSON."""
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict):
        return None
    if m.get("error"):
        return None
    res = m.get("result")
    info = res[0] if isinstance(res, list) and res and isinstance(res[0], dict) else res if isinstance(res, dict) else None
    if not info:
        # getPowerStatus alone also proves Bravia REST
        if isinstance(res, list) and res and isinstance(res[0], dict) and "status" in res[0]:
            return {"name": "Sony Bravia", "model": "Sony"}
        return None
    name = str(info.get("name") or info.get("product") or "Sony Bravia").strip() or "Sony Bravia"
    model = str(info.get("model") or info.get("productName") or "").strip()
    mac = str(info.get("macAddr") or info.get("mac") or "").strip().lower()
    out = {"name": name, "model": ("Sony " + model).strip() if model else "Sony Bravia"}
    if len(re.sub(r"[^0-9a-f]", "", mac)) == 12:
        out["mac"] = mac
    return out


def bravia_power_status(text: str) -> bool | None:
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    res = m.get("result") if isinstance(m, dict) else None
    st = ""
    if isinstance(res, list) and res and isinstance(res[0], dict):
        st = str(res[0].get("status") or "").lower()
    return True if st == "active" else False if st == "standby" else None


def bravia_remote_map(text: str) -> dict[str, str]:
    """name → IRCC code from getRemoteControllerInfo."""
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return {}
    res = m.get("result") if isinstance(m, dict) else None
    rows = res[1] if isinstance(res, list) and len(res) > 1 and isinstance(res[1], list) else (
        res[0] if isinstance(res, list) and res and isinstance(res[0], list) else [])
    out = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("name") and row.get("value"):
            out[str(row["name"])] = str(row["value"])
    return out


def bravia_psk_of(conf: dict, ip: str) -> str | None:
    """Pre-shared key from conf (samsung section or top-level)."""
    for c in (conf, conf.get("samsung") if isinstance(conf.get("samsung"), dict) else None):
        if not isinstance(c, dict):
            continue
        by = c.get("bravia_psk")
        if isinstance(by, dict) and by.get(ip):
            return str(by[ip])
        if isinstance(by, str) and by.strip():
            return by.strip()
    return None


# ---------------------------------------------------------------- Hisense VIDAA (MQTT over TLS :36669)

VIDAA_PORT = 36669
VIDAA_KEYS = {
    19: "KEY_UP", 20: "KEY_DOWN", 21: "KEY_LEFT", 22: "KEY_RIGHT", 23: "KEY_OK", 66: "KEY_OK",
    4: "KEY_RETURNS", 3: "KEY_HOME", 82: "KEY_MENU", 176: "KEY_MENU",
    24: "KEY_VOLUMEUP", 25: "KEY_VOLUMEDOWN", 164: "KEY_MUTE",
    26: "KEY_POWER", 223: "KEY_POWER", 224: "KEY_POWER",
    126: "KEY_PLAY", 127: "KEY_PAUSE", 85: "KEY_PLAY", 86: "KEY_STOP",
    89: "KEY_BACKWARD", 90: "KEY_FORWARD", 166: "KEY_CHANNELUP", 167: "KEY_CHANNELDOWN",
    178: "KEY_INPUT", 165: "KEY_INFO",
    **{7 + i: f"KEY_{i}" for i in range(10)},
}


def vidaa_client_id(mac: str = "") -> str:
    mac = re.sub(r"[^0-9A-Fa-f]", "", mac or "") or uuid.uuid4().hex[:12]
    return f"{mac[:12].upper()}$his$fling_vidaa"


def vidaa_tv_topic(client_id: str, service: str, action: str) -> str:
    return f"/remoteapp/tv/{service}/{client_id}/actions/{action}"


def vidaa_mobile_topic(client_id: str, service: str, data: str) -> str:
    return f"/remoteapp/mobile/{client_id}/{service}/data/{data}"


def vidaa_connect_body() -> str:
    return json.dumps({"app_version": 2, "connect_result": 0, "device_type": "Mobile App"})


def vidaa_auth_body(pin: str) -> str:
    return json.dumps({"authNum": str(pin).strip()})


def vidaa_key_body(key: str) -> str:
    return json.dumps({"keyCode": key})


def vidaa_volume_body(level: int) -> str:
    return json.dumps({"volume_value": max(0, min(100, int(level)))})


def vidaa_certs_of(conf: dict) -> tuple[str | None, str | None]:
    """(cert_path, key_path) from conf; both must exist on disk."""
    for c in (conf, conf.get("samsung") if isinstance(conf.get("samsung"), dict) else None):
        if not isinstance(c, dict):
            continue
        cert, key = c.get("vidaa_cert"), c.get("vidaa_key")
        if cert and key and os.path.isfile(str(cert)) and os.path.isfile(str(key)):
            return str(cert), str(key)
    return None, None


def vidaa_token_parse(text: str) -> dict | None:
    try:
        m = loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict):
        return None
    access = m.get("accesstoken") or m.get("access_token")
    if not access:
        return None
    return {"access": str(access), "refresh": str(m.get("refreshtoken") or m.get("refresh_token") or "")}


# ---------------------------------------------------------------- Minimal MQTT 3.1.1 (TLS) for VIDAA

class MqttError(Exception):
    pass


class MqttClient:
    """Enough MQTT 3.1.1 for VIDAA: CONNECT, SUBSCRIBE, PUBLISH, read PUBLISH."""

    def __init__(self, sock):
        self.s = sock
        self._buf = b""
        self._mid = 1
        self._lock = threading.Lock()

    @classmethod
    def connect_tls(cls, host: str, port: int, cert: str, key: str,
                    client_id: str, username: str = "", password: str = "",
                    timeout: float = 8.0) -> "MqttClient":
        raw = socket.create_connection((host, port), timeout=timeout)
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            ctx.load_cert_chain(certfile=cert, keyfile=key)
            s = ctx.wrap_socket(raw, server_hostname=host)
            s.settimeout(timeout)
            c = cls(s)
            c._handshake(client_id, username, password)
            return c
        except BaseException:
            raw.close()
            raise

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass

    def _pkt(self, typ: int, var: bytes, flags: int = 0) -> bytes:
        rem = bytearray()
        n = len(var)
        while True:
            b = n % 128
            n //= 128
            rem.append(b | (0x80 if n else 0))
            if not n:
                break
        return bytes([((typ & 0xF) << 4) | (flags & 0xF)]) + bytes(rem) + var

    def _str(self, s: str) -> bytes:
        b = (s or "").encode()
        return struct.pack("!H", len(b)) + b

    def _handshake(self, client_id: str, username: str, password: str):
        flags = 0x02  # clean session
        payload = self._str(client_id)
        if username:
            flags |= 0x80
            payload += self._str(username)
            if password:
                flags |= 0x40
                payload += self._str(password)
        var = self._str("MQTT") + bytes([4, flags]) + struct.pack("!H", 60) + payload
        self.s.sendall(self._pkt(1, var))
        typ, data = self._read()
        if typ != 2 or len(data) < 2 or data[1] != 0:
            raise MqttError(f"CONNACK refused: {data[1] if len(data) > 1 else -1}")

    def subscribe(self, topic: str):
        mid = self._mid
        self._mid = mid + 1 & 0xFFFF or 1
        var = struct.pack("!H", mid) + self._str(topic) + bytes([0])
        with self._lock:
            self.s.sendall(self._pkt(8, var))
        typ, _ = self._read()
        if typ != 9:
            raise MqttError("no SUBACK")

    def publish(self, topic: str, payload: str | bytes = b""):
        data = payload.encode() if isinstance(payload, str) else (payload or b"")
        var = self._str(topic) + data
        with self._lock:
            self.s.sendall(self._pkt(3, var))

    def _read(self, deadline: float | None = None) -> tuple[int, bytes]:
        deadline = deadline or (time.monotonic() + 8.0)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise socket.timeout("mqtt read")
            self.s.settimeout(left)
            if len(self._buf) < 2:
                chunk = self.s.recv(4096)
                if not chunk:
                    raise ConnectionError("closed")
                self._buf += chunk
                continue
            typ = self._buf[0] >> 4
            mul, rem, i = 1, 0, 1
            while True:
                if i >= len(self._buf):
                    chunk = self.s.recv(4096)
                    if not chunk:
                        raise ConnectionError("closed")
                    self._buf += chunk
                    continue
                b = self._buf[i]
                i += 1
                rem += (b & 0x7F) * mul
                if not (b & 0x80):
                    break
                mul *= 128
                if mul > 128 ** 3:
                    raise MqttError("bad remaining length")
            need = i + rem
            while len(self._buf) < need:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise socket.timeout("mqtt read")
                self.s.settimeout(left)
                chunk = self.s.recv(4096)
                if not chunk:
                    raise ConnectionError("closed")
                self._buf += chunk
            data, self._buf = self._buf[i:need], self._buf[need:]
            if typ == 13:  # PINGRESP
                continue
            return typ, data

    def wait_publish(self, timeout: float = 8.0) -> tuple[str, bytes] | None:
        """Next PUBLISH (topic, payload) or None on timeout."""
        try:
            typ, data = self._read(time.monotonic() + timeout)
        except (socket.timeout, TimeoutError, OSError):
            return None
        if typ != 3 or len(data) < 2:
            return None
        n = struct.unpack("!H", data[:2])[0]
        topic = data[2:2 + n].decode("utf-8", "replace")
        return topic, data[2 + n:]

# ---------------------------------------------------------------- discovery (mDNS + ARP brand ports)

# SSDP search targets that may name a Bravia / Sony set (identify still skips :6466)
BRAVIA_SSDP = (
    "urn:schemas-sony-com:service:IRCC:1",
    "urn:schemas-sony-com:service:ScalarWebAPI:1",
)
# mDNS service types (zeroconf browse)
BRAND_MDNS_TYPES = (
    "_viziocast._tcp.local.",
)


def brand_hint_text(*words: str) -> str:
    """Synthetic SSDP-shaped text so identify() / net_search get useful hints."""
    st = "fling:brand"
    body = " ".join(words)
    return f"HTTP/1.1 200 OK\r\nST: {st}\r\nSERVER: {body}\r\n\r\n"


def mdns_brand_answers(timeout: float = 2.0, stop=None, interfaces=None):
    """(hints, ip) for TVs announced over mDNS (Vizio SmartCast). Yields unique IPv4."""
    try:
        from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
    except ImportError:
        return
    found: dict[str, str] = {}
    lock = threading.Lock()

    class _L(ServiceListener):
        def add_service(self, zc, type_, name):
            self._take(zc, type_, name)

        def update_service(self, zc, type_, name):
            self._take(zc, type_, name)

        def remove_service(self, zc, type_, name):
            pass

        def _take(self, zc, type_, name):
            try:
                info = zc.get_service_info(type_, name, timeout=800)
            except Exception:
                return
            if not info or not info.addresses:
                return
            for raw in info.addresses:
                if len(raw) != 4:
                    continue
                ip = socket.inet_ntoa(raw)
                word = "vizio" if "vizio" in (type_ or "").lower() else "brand"
                with lock:
                    found.setdefault(ip, brand_hint_text(word, name or ""))

    zc = None
    try:
        try:
            zc = Zeroconf(interfaces=interfaces) if interfaces else Zeroconf()
        except OSError:
            zc = Zeroconf()
        browsers = [ServiceBrowser(zc, t, _L()) for t in BRAND_MDNS_TYPES]
        end = time.monotonic() + max(0.3, timeout)
        while time.monotonic() < end:
            if stop is not None and getattr(stop, "is_set", lambda: False)():
                break
            time.sleep(0.1)
        for b in browsers:
            try:
                b.cancel()
            except Exception:
                pass
    except Exception:
        return
    finally:
        if zc is not None:
            try:
                zc.close()
            except Exception:
                pass
    for ip, hints in list(found.items()):
        yield hints, ip


def arp_neighbor_ips() -> list[str]:
    """IPv4 neighbours from the ARP / neighbour table (no traffic)."""
    import subprocess
    out, seen = [], set()
    for cmd in (["arp", "-a"], ["ip", "neigh"]):
        try:
            text = subprocess.run(
                cmd, capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or ""
        except (OSError, subprocess.SubprocessError):
            continue
        for line in text.splitlines():
            m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
            if not m:
                continue
            ip = m.group(1)
            if ip.startswith(("127.", "169.254.", "224.", "239.")) or ip in seen:
                continue
            if not re.search(r"([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})", line):
                continue
            seen.add(ip)
            out.append(ip)
    return out


def brand_port_answers(skip=None, stop=None, limit: int = 32, open_port=None, neighbors=None):
    """(hints, ip) for ARP neighbours that answer Vizio (:7345/:9000) or VIDAA (:36669).
    Port 80 is never swept. `open_port(ip, port)` / `neighbors` injectable for tests."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    skip = set(skip or ())
    open_port = open_port or (lambda ip, port: False)
    ips = [ip for ip in (neighbors if neighbors is not None else arp_neighbor_ips()) if ip not in skip][:96]
    if not ips:
        return

    def one(ip):
        if stop is not None and getattr(stop, "is_set", lambda: False)():
            return None
        for port, word in ((7345, "vizio"), (9000, "vizio"), (VIDAA_PORT, "vidaa hisense")):
            try:
                if open_port(ip, port):
                    return brand_hint_text(word), ip
            except Exception:
                continue
        return None

    got = 0
    with ThreadPoolExecutor(min(32, max(4, len(ips))), "fling-brand-port") as ex:
        futs = [ex.submit(one, ip) for ip in ips]
        for f in as_completed(futs):
            if stop is not None and getattr(stop, "is_set", lambda: False)():
                break
            try:
                r = f.result()
            except Exception:
                continue
            if r:
                yield r
                got += 1
                if got >= limit:
                    break


def brand_extra_answers(skip=None, stop=None, mdns_s: float = 2.0, open_port=None, interfaces=None):
    """mDNS brand announcements, then ARP neighbours on brand ports — after SSDP already ran."""
    skip = set(skip or ())
    for hints, ip in mdns_brand_answers(timeout=mdns_s, stop=stop, interfaces=interfaces):
        if ip not in skip:
            skip.add(ip)
            yield hints, ip
    yield from brand_port_answers(skip=skip, stop=stop, open_port=open_port)
