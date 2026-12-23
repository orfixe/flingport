# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""A release may be signed with either of two keys (fling_platform; fling-guard has the same tests in Rust).
All keys here are thrown away after the run."""
import base64
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

import fling_platform as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
EMPTY = "untrusted comment: no key yet\n"
TC = "fling-manifest version=9.9.9 platform=test"


class Key:
    def __init__(self):
        self.sk, self.id = Ed25519PrivateKey.generate(), os.urandom(8)
        self.raw = b"Ed" + self.id + self.sk.public_key().public_bytes_raw()
        self.pub = f"untrusted comment: test\n{base64.b64encode(self.raw).decode()}\n"

    def sign(self, data, tc=TC, as_id=None):
        s = self.sk.sign(hashlib.blake2b(data, digest_size=64).digest())
        g = self.sk.sign(s + tc.encode())
        b = lambda x: base64.b64encode(x).decode()
        return f"untrusted comment: t\n{b(b'ED' + (as_id or self.id) + s)}\ntrusted comment: {tc}\n{b(g)}\n"


class TwoKeys(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        (self.dir / "security").mkdir()
        self.app = self.dir / "app"
        self.app.mkdir()
        (self.app / P.GUARD_EXE).write_bytes(b"guard")
        p = mock.patch.object(sys, "_MEIPASS", str(self.dir), create=True)
        p.start()
        self.addCleanup(p.stop)

    def state(self, release, spare, signer, **kw):
        for n, text in (("release", release), ("spare", spare)):
            (self.dir / "security" / f"fling-{n}.pub").write_text(text)
        man = f"fling-manifest 1\nversion 9.9.9\nplatform test\n{hashlib.sha256(b'guard').hexdigest()}  {P.GUARD_EXE}\n"
        (self.app / "fling.manifest").write_bytes(man.encode())
        (self.app / "fling.manifest.minisig").write_text(signer.sign(man.encode(), **kw))
        return P.guard_state(str(self.app))[0]

    def test_either_key(self):
        a, b, c = Key(), Key(), Key()
        self.assertEqual(self.state(a.pub, b.pub, a), "signed")
        self.assertEqual(self.state(a.pub, b.pub, b), "signed")
        self.assertEqual(self.state(a.pub, b.pub, c), "unsigned")
        self.assertEqual(self.state(a.pub, b.pub, c, as_id=b.id), "unsigned")     # names the spare key, isn't it

    def test_an_empty_slot_accepts_nothing(self):
        a, b = Key(), Key()
        self.assertEqual(self.state(a.pub, EMPTY, a), "signed")
        self.assertEqual(self.state(a.pub, EMPTY, b), "unsigned")
        self.assertEqual(self.state(EMPTY, EMPTY, a), "unsigned")

    def test_a_retired_key(self):
        old, spare, new = Key(), Key(), Key()
        self.assertEqual(self.state(spare.pub, new.pub, spare), "signed")
        self.assertEqual(self.state(spare.pub, new.pub, old), "unsigned")

    def test_what_is_not_a_key(self):
        a, b = Key(), Key()
        zeros = base64.b64encode(b"Ed" + bytes(40)).decode()
        for text in ("", EMPTY, "placeholder", "RWQxyz", zeros, a.pub + b.pub, base64.b64encode(a.raw[:-1]).decode()):
            with self.subTest(text[:20]):
                self.assertIsNone(P._pubkey(text))
                self.assertEqual(self.state(a.pub, text, a), "signed")

    def test_signed_for_another_version(self):
        a, b = Key(), Key()
        self.assertEqual(self.state(a.pub, b.pub, b, tc="fling-manifest version=9.9.8 platform=test"), "unsigned")


class BuiltIn(unittest.TestCase):
    def test_the_slots_in_the_repository(self):
        first, spare = (P._pubkey((ROOT / "security" / f"fling-{n}.pub").read_text(encoding="utf-8")) for n in ("release", "spare"))
        self.assertEqual(first[2:10][::-1].hex().upper(), "2532E17649C7EA66")
        if spare is None:                       # the slot is either empty or a whole key, nothing in between
            lines = (ROOT / "security" / "fling-spare.pub").read_text(encoding="utf-8").splitlines()
            self.assertTrue(all(not l.strip() or l.startswith("untrusted comment:") for l in lines))
        else:
            self.assertNotEqual(first, spare)

    def test_every_place_knows_both(self):
        for f in ("windows/build.ps1", "guard/fling-guard/src/check.rs", "tools/package_manifests.py"):
            self.assertIn("fling-spare.pub", (ROOT / f).read_text(encoding="utf-8"), f)


if __name__ == "__main__":
    unittest.main()
