# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Where a Samsung token or an LG key may be sent.

Such a key opens the TV for whoever holds it, and it travels as plain text inside the connection. Everything
a device says about itself (name, MAC, serial) can be copied by another device on the same Wi-Fi, so that
only *finds* the TV's record. The key itself goes to the address where the TV last took it, and nowhere else.

The certificate can't do this job alone. Samsung's port 8002 shows a certificate of the "SmartView SDK" that
sets of one generation share, and LG ships one certificate with its private key on every webOS TV: it says
"a TV of this make", not "your TV". It is remembered all the same (its public key, `pin`): when the known
address shows another one, somebody else may be sitting there, and the key stays here.

On doubt FlingPort connects without the key. The TV then asks on its own screen, as at the first pairing:
only the person in front of the real TV can say yes, and a pretender gets nothing. A new address by the
router, a firmware update with a new certificate and a factory reset each cost one press of "Allow". The old
key is kept until the TV gives a new one.

What is left: a device that takes the TV's own address while the TV is off and shows the same certificate.

A record keeps `at`: {"samsung": [{"ip", "pin"}], "lg": […]}: at most one address at home and one in the
tailnet (Tailscale proves who is there by itself, so the two don't replace each other)."""
from __future__ import annotations

import hashlib
import ipaddress
import re

KINDS = ("samsung", "lg")
_TAILNET = ipaddress.ip_network("100.64.0.0/10")


def pin_of(der: bytes | None) -> str:
    """The SHA-256 of the certificate's public key; "" when there is none to read. The key, not the whole
    certificate: a set may renew its certificate around the same key."""
    if not der:
        return ""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization as S
    try:
        pub = x509.load_der_x509_certificate(bytes(der)).public_key()
        return hashlib.sha256(pub.public_bytes(S.Encoding.DER, S.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    except Exception:                                     # a certificate made to break the reader is no known one
        return "unreadable"


def qt_pin(ws) -> str:
    """The same of what a QWebSocket is talking to."""
    cert = ws.sslConfiguration().peerCertificate()
    return "" if cert.isNull() else pin_of(bytes(cert.toDer()))


def _tailnet(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip) in _TAILNET
    except ValueError:
        return False


def clean(raw) -> dict:
    """`at` as it comes from a file, only what is known here."""
    out: dict = {}
    for kind in KINDS:
        rows = raw.get(kind) if isinstance(raw, dict) else None
        if isinstance(rows, list):
            out[kind] = [{"ip": r["ip"], "pin": r["pin"]} for r in rows[:2] if isinstance(r, dict)
                         and isinstance(r.get("ip"), str) and 0 < len(r["ip"]) <= 64
                         and isinstance(r.get("pin"), str) and re.fullmatch(r"([0-9a-f]{64})?", r["pin"])]
    return out


def settle(rec: dict) -> None:
    """A key kept by a version that didn't remember where it works: its last address counts, once. From
    then on the record may follow the TV to a new address, the permission to send the key doesn't."""
    for kind in KINDS:
        if kind in rec and kind not in rec.setdefault("at", {}):
            rec["at"][kind] = [{"ip": rec["ip"], "pin": ""}] if rec.get("ip") else []
        elif kind not in rec and "at" in rec:
            rec["at"].pop(kind, None)
    if not rec.get("at"):
        rec.pop("at", None)


def row(rec: dict | None, kind: str, ip: str) -> dict | None:
    """{"ip", "pin"} when this record's key may go to `ip`."""
    return next((r for r in ((rec or {}).get("at") or {}).get(kind, []) if ip and r["ip"] == ip), None)


def good(rec: dict, kind: str, ip: str, pin: str) -> bool:
    """The TV at `ip` let us in. True: the record changed."""
    if not ip:
        return False
    rows = rec.setdefault("at", {}).setdefault(kind, [])
    here = row(rec, kind, ip)
    new = {"ip": ip, "pin": pin or (here or {}).get("pin", "")}
    if new["pin"] == "unreadable":
        new["pin"] = ""
    if here == new:
        return False
    rec["at"][kind] = [new] + [r for r in rows if r["ip"] != ip and _tailnet(r["ip"]) != _tailnet(ip)]
    return True
