# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The *.flingkeys file: TV keys moved from one FlingPort to another (PC, Mac, phone), always under a
passphrase. The same format on every platform; desktop/tests/data/vector.* is the shared test vector.

  {"format":"flingport-keys","v":1,"kdf":"PBKDF2-HMAC-SHA256","iter":600000,"salt":…,"nonce":…,"data":…}

AES-256-GCM, AAD "flingport-keys:1", the 16-byte tag after the ciphertext, base64 with padding, the
passphrase in UTF-8 after NFC. A wrong passphrase and a changed file look the same (GCM only says
"no"), so the user is told both. No Qt and no files here: bytes in, bytes out."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import unicodedata

import fling_tvtrust as TR

FORMAT, VERSION, KDF = "flingport-keys", 1, "PBKDF2-HMAC-SHA256"
AAD = b"flingport-keys:1"
ITER, ITER_MIN, ITER_MAX = 600_000, 100_000, 5_000_000
MAX_FILE = 4 * 1024 * 1024
MIN_PASS = 8
IDS = ("mac", "cast", "mdns", "serial")


class KeyFileError(Exception):
    """code: "short" (passphrase), "size", "format" (not such a file, or damaged), "version", "auth"
    (wrong passphrase or a changed file)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def _key(passphrase: str, salt: bytes, n: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", unicodedata.normalize("NFC", passphrase).encode("utf-8"), salt, n, 32)


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def unb64(s, size: int | None = None) -> bytes:
    if not isinstance(s, str):
        raise KeyFileError("format", "base64 expected")
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise KeyFileError("format", "bad base64") from None
    if size is not None and len(raw) != size:
        raise KeyFileError("format", "wrong length")
    return raw


def seal(content: dict, passphrase: str, iterations: int = ITER) -> bytes:
    """`content` (the plaintext dict) → the bytes of a *.flingkeys file."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(unicodedata.normalize("NFC", passphrase)) < MIN_PASS:
        raise KeyFileError("short")
    salt, nonce = os.urandom(16), os.urandom(12)
    plain = json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data = AESGCM(_key(passphrase, salt, iterations)).encrypt(nonce, plain, AAD)
    out = json.dumps({"format": FORMAT, "v": VERSION, "kdf": KDF, "iter": iterations, "salt": b64(salt),
                      "nonce": b64(nonce), "data": b64(data)}, indent=1).encode("ascii")
    if len(out) > MAX_FILE:
        raise KeyFileError("size")
    return out


def unseal(blob: bytes, passphrase: str) -> dict:
    """The bytes of a *.flingkeys file → its content, checked (`clean`). KeyFileError when it can't."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(blob) > MAX_FILE:
        raise KeyFileError("size")
    try:
        head = json.loads(blob.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise KeyFileError("format", "not JSON") from None
    if not isinstance(head, dict) or head.get("format") != FORMAT:
        raise KeyFileError("format", "not a flingkeys file")
    v, n = head.get("v"), head.get("iter")
    if type(v) is not int or v != VERSION or head.get("kdf") != KDF:
        raise KeyFileError("version")
    if type(n) is not int or not ITER_MIN <= n <= ITER_MAX:
        raise KeyFileError("format", "iter out of range")
    salt, nonce, data = unb64(head.get("salt"), 16), unb64(head.get("nonce"), 12), unb64(head.get("data"))
    try:
        plain = AESGCM(_key(passphrase, salt, n)).decrypt(nonce, data, AAD)
    except (InvalidTag, ValueError):                  # ValueError: shorter than the tag
        raise KeyFileError("auth") from None
    try:
        content = json.loads(plain.decode("utf-8"))
    except (ValueError, RecursionError):
        raise KeyFileError("format", "content is not JSON") from None
    return clean(content)


def norm_mac(s) -> str:
    """aa:bb:cc:dd:ee:ff, or "" for anything that isn't one TV's MAC."""
    h = re.sub(r"[^0-9a-f]", "", str(s or "").lower())
    if len(h) != 12 or h in ("0" * 12, "f" * 12):
        return ""
    return ":".join(h[i:i + 2] for i in range(0, 12, 2))


def _text(v, limit: int) -> str:
    return v.strip()[:limit] if isinstance(v, str) else ""


def _pkcs8(s) -> str | None:
    """The base64 of an RSA private key in DER PKCS#8 — checked, so nothing else lands in the vault."""
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import load_der_private_key
    try:
        key = load_der_private_key(unb64(s), None)
    except Exception:
        return None
    return s if isinstance(key, rsa.RSAPrivateKey) else None


def _atv(a) -> dict | None:
    """A remote's certificate with its own key: both, and they must belong together."""
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import load_der_private_key
    if not isinstance(a, dict) or not _pkcs8(a.get("pkcs8")):
        return None
    try:
        cert = x509.load_der_x509_certificate(unb64(a.get("cert")))
        if cert.public_key().public_numbers() != load_der_private_key(unb64(a["pkcs8"]), None).public_key().public_numbers():
            return None
    except Exception:
        return None
    return {"cert": a["cert"], "pkcs8": a["pkcs8"], "paired": a.get("paired") is True}


def clean(content) -> dict:
    """Only what FlingPort knows, in the right types; a broken record is left out, unknown fields too."""
    if not isinstance(content, dict):
        raise KeyFileError("format", "content")
    adb, tvs = [], []
    for a in content.get("adb") if isinstance(content.get("adb"), list) else []:
        k = _pkcs8(a.get("pkcs8")) if isinstance(a, dict) else None
        if k:
            adb.append({"pkcs8": k})
    for t in content.get("tvs") if isinstance(content.get("tvs"), list) else []:
        if not isinstance(t, dict):
            continue
        raw = t.get("ids") if isinstance(t.get("ids"), dict) else {}
        ids = {k: norm_mac(raw.get(k)) if k == "mac" else _text(raw.get(k), 200) for k in IDS}
        rec: dict = {"ids": {k: v for k, v in ids.items() if v}}
        for k, limit in (("name", 120), ("ip", 64)):
            if _text(t.get(k), limit):
                rec[k] = _text(t[k], limit)
        atv = _atv(t.get("atv"))
        if atv:
            rec["atv"] = atv
        for k, field in (("samsung", "token"), ("lg", "client_key")):
            s = _text(t[k].get(field), 1000) if isinstance(t.get(k), dict) else ""
            if s:
                rec[k] = {field: s}
        at = {k: v for k, v in TR.clean(t.get("at")).items() if k in rec}
        if at:
            rec["at"] = at
        if (rec["ids"] or rec.get("ip")) and any(k in rec for k in ("atv", "samsung", "lg")):
            tvs.append(rec)
    return {"adb": adb, "tvs": tvs}
