# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""yt-dlp between releases (fling_ytdlp): what is accepted, what is refused, and the way back.

Signatures are made with a throw-away RSA key; yt-dlp's own key is checked on its real release list."""
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402

import fling_platform as P  # noqa: E402
import fling_ytdlp as Y  # noqa: E402

DATA = Path(__file__).parent / "data"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)
FPR = "11" * 20
OLD = 1_700_000_000


def sub(kind, body, critical=False):
    return bytes([len(body) + 1, kind | (128 if critical else 0)]) + body


def sign(data, key=KEY, made=OLD, fpr=FPR, kind=0, algo=1, extra=b"", digest=10, no_date=False):
    """A detached OpenPGP v4 signature, as gpg writes it."""
    hashed = sub(33, b"\x04" + bytes.fromhex(fpr)) + (b"" if no_date else sub(2, made.to_bytes(4, "big"))) + extra
    head = bytes([4, kind, algo, digest]) + len(hashed).to_bytes(2, "big") + hashed
    whole = data + head + b"\x04\xff" + len(head).to_bytes(4, "big")
    s = key.sign(whole, padding.PKCS1v15(), {8: hashes.SHA256(), 10: hashes.SHA512()}.get(digest, hashes.SHA1()))
    n = int.from_bytes(s, "big")
    unhashed = sub(16, b"\0" * 8)
    body = head + len(unhashed).to_bytes(2, "big") + unhashed + b"\0\0" + n.bit_length().to_bytes(2, "big") \
        + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return b"\x89" + len(body).to_bytes(2, "big") + body


def release(version="2026.12.20", channel="stable", origin="yt-dlp/yt-dlp", files=None):
    """A yt-dlp release file in small."""
    b = io.BytesIO(b"#!/usr/bin/env python3\n")
    b.seek(0, 2)
    with zipfile.ZipFile(b, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("yt_dlp/__init__.py", "from . import version\nfrom .part import WHO\n")
        z.writestr("yt_dlp/version.py", f"__version__ = '{version}'\n\nCHANNEL = '{channel}'\n\nORIGIN = '{origin}'\n")
        z.writestr("yt_dlp/part.py", f"WHO = 'downloaded {version}'\n")
        z.writestr("yt_dlp_ejs/__init__.py", "")
        z.writestr("yt_dlp_ejs/core.js", "js of " + version)
        for name, text in (files or {}).items():
            z.writestr(name, text)
    return b.getvalue()


def sums_of(blob):
    return f"{hashlib.sha256(blob).hexdigest()}  yt-dlp\n{'0' * 64}  yt-dlp.exe\n".encode()


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = os.path.join(t.name, "ytdlp")
        saved = dict(sys.modules)

        def back():
            for m in [m for m in sys.modules if m.partition(".")[0] in ("yt_dlp", "yt_dlp_ejs", "catt")]:
                del sys.modules[m]
            sys.modules.update({k: v for k, v in saved.items() if k.partition(".")[0] in ("yt_dlp", "yt_dlp_ejs", "catt")})
            sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, Y._Memory)]
        self.addCleanup(back)
        for p in (mock.patch.multiple(Y, DIR=d, STATE=os.path.join(d, "state.json"), KEY_FPR=FPR,
                                      KEY_N=KEY.public_key().public_numbers().n,
                                      builtin_version=lambda: "2026.12.1"),
                  mock.patch("sys.stderr", io.StringIO())):
            p.start()
            self.addCleanup(p.stop)

    def put(self, version, blob=None, sig=None, sums=None, folder=None):
        blob = blob or release(version)
        sums = sums or sums_of(blob)
        d = os.path.join(Y.DIR, folder or version)
        os.makedirs(d)
        for n, b in zip(Y.FILES, (blob, sums, sig or sign(sums))):
            Path(d, n).write_bytes(b)
        return d

    def use(self, use, prev="", **kw):
        Y._save({"use": use, "prev": prev, "bad": [], "strikes": 0, **kw})


class RealKey(unittest.TestCase):
    """What yt-dlp really published on 2026-12-13, and the key as written in the module."""
    sums = (DATA / "ytdlp-SHA2-256SUMS").read_bytes()
    sig = (DATA / "ytdlp-SHA2-256SUMS.sig").read_bytes()

    def test_the_published_list_is_accepted(self):
        self.assertEqual(time.gmtime(Y.check_signature(self.sums, self.sig))[:3], (2026, 12, 13))
        self.assertEqual(Y.listed_sha(self.sums), "64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf")

    def test_one_changed_bit_is_refused(self):
        for i in (0, 70, len(self.sums) - 2):
            b = bytearray(self.sums)
            b[i] ^= 1
            with self.assertRaises(Y.Refused):
                Y.check_signature(bytes(b), self.sig)
        for i in range(0, len(self.sig), 7):
            b = bytearray(self.sig)
            b[i] ^= 1
            try:
                Y.check_signature(self.sums, bytes(b))
            except Y.Refused:
                continue
            self.assertIn(i, range(3 + 6 + 29 + 2, 3 + 6 + 29 + 2 + 10 + 4))      # the part that is not signed

    def test_the_key_is_the_one_with_that_fingerprint(self):
        n, e = Y.KEY_N, Y.KEY_E
        body = b"\x04" + Y.KEY_CREATED.to_bytes(4, "big") + b"\x01" + n.bit_length().to_bytes(2, "big") \
            + n.to_bytes(512, "big") + e.bit_length().to_bytes(2, "big") + e.to_bytes(3, "big")
        self.assertEqual(hashlib.sha1(b"\x99" + len(body).to_bytes(2, "big") + body).hexdigest().upper(), Y.KEY_FPR)


class Signature(Base):
    def test_a_good_one(self):
        self.assertEqual(Y.check_signature(b"list", sign(b"list")), OLD)
        self.assertEqual(Y.check_signature(b"list", sign(b"list", digest=8)), OLD)

    def test_refusals(self):
        good = sign(b"list")
        body = good[3:]
        for name, sig in {
            "another key": sign(b"list", key=OTHER),
            "another key that names itself": sign(b"list", key=OTHER, fpr="22" * 20),
            "our key under another name": sign(b"list", fpr="22" * 20),
            "of another text": sign(b"lisT"),
            "a certification, not a file": sign(b"list", kind=0x13),
            "a text-mode signature": sign(b"list", kind=1),
            "SHA-1": sign(b"list", digest=2),
            "not RSA": sign(b"list", algo=17),
            "it expires": sign(b"list", extra=sub(3, b"\0\0\0\1")),
            "terms we don't know": sign(b"list", extra=sub(100, b"x", critical=True)),
            "no date": sign(b"list", no_date=True),
            "something after it": good + b"\0",
            "two of them": good + good,
            "cut short": good[:-1],
            "empty": b"",
            "text": b"-----BEGIN PGP SIGNATURE-----\n",
            "zero": good[:-256] + bytes(256),
            "the modulus itself": good[:-256] + Y.KEY_N.to_bytes(256, "big"),
            "version 3": b"\x89" + len(body).to_bytes(2, "big") + b"\x03" + body[1:],
        }.items():
            with self.subTest(name), self.assertRaises(Y.Refused):
                Y.check_signature(b"list", sig)


class Release(Base):
    def check(self, blob, sums=None, sig=None):
        sums = sums or sums_of(blob)
        return Y.open_release(blob, sums, sig or sign(sums))

    def test_a_good_one(self):
        self.assertEqual(self.check(release())[1:], ("2026.12.20", OLD))

    def test_refusals(self):
        a = release()
        big = release(files={"yt_dlp/x.py": "#" * 4096})
        for name, args in {
            "other bytes than listed": (a, sums_of(release("2026.12.21"))),
            "listed under another name": (a, sums_of(a).replace(b"  yt-dlp\n", b"  yt-dlp.old\n")),
            "a list signed by someone else": (a, sums_of(a), sign(sums_of(a), key=OTHER)),
            "a nightly build": (release("2026.12.20.232951", channel="nightly", origin="yt-dlp/yt-dlp-nightly-builds"),),
            "a fork's build": (release(origin="someone/yt-dlp"),),
            "an odd version": (release("../../x"),),
            "not a zip": (b"MZ" + bytes(500),),
        }.items():
            with self.subTest(name), self.assertRaises(Y.Refused):
                self.check(*args)
        with mock.patch.object(Y, "MAX_UNPACKED", 4000), self.assertRaises(Y.Refused):
            self.check(big)


class Importing(Base):
    def test_the_checked_one_is_imported_whole(self):
        self.put("2026.12.20")
        self.assertTrue(Y.activate("2026.12.20"))
        import yt_dlp
        import yt_dlp_ejs
        from importlib.resources import files
        self.assertEqual(yt_dlp.WHO, "downloaded 2026.12.20")
        self.assertEqual(files(yt_dlp_ejs).joinpath("core.js").read_text(), "js of 2026.12.20")
        with self.assertRaises(ModuleNotFoundError):          # never completed from the built-in one
            import yt_dlp.YoutubeDL  # noqa: F401
        self.assertFalse(os.path.exists(os.path.dirname(yt_dlp.__path__[0])))

    def test_nothing_else_comes_from_the_file(self):
        self.put("2026.12.20", release(files={"json/__init__.py": "raise SystemExit", "fling_x.py": "x = 1"}))
        self.assertTrue(Y.activate("2026.12.20"))
        with self.assertRaises(ModuleNotFoundError):
            import fling_x  # noqa: F401
        self.assertIsNone(sys.meta_path[0].find_spec("json"))

    def test_changed_on_the_disk_is_not_run(self):
        for n in Y.FILES:
            with self.subTest(n):
                d = self.put("2026.12.20")
                with open(os.path.join(d, n), "r+b") as f:
                    f.seek(60)
                    f.write(b"\xff\xfe")
                self.assertFalse(Y.activate("2026.12.20"))
                self.assertFalse([f for f in sys.meta_path if isinstance(f, Y._Memory)])
                Y.forget()

    def test_missing_or_misnamed(self):
        self.assertFalse(Y.activate("2026.12.20"))
        self.put("2026.12.10", folder="2026.12.30")            # an old signed release put under a new name
        self.assertFalse(Y.activate("2026.12.30"))
        self.assertFalse(Y.activate("..\\2026.12.10"))

    def test_older_than_the_built_in_one_is_not_used(self):
        self.put("2026.11.1", blob=release("2026.11.01"), folder="2026.11.01")
        self.assertFalse(Y.activate("2026.11.01"))
        self.use("2026.11.01")
        self.assertEqual(Y.current(), "2026.12.1")


class Update(Base):
    def setUp(self):
        super().setUp()
        self.version, self.made, self.why, self.asked = "2026.12.20", OLD, "", []
        for p in (mock.patch.object(Y, "_get", self.get), mock.patch.object(Y, "_try_it", lambda v: self.why)):
            p.start()
            self.addCleanup(p.stop)

    def get(self, url, limit, tries=3):
        self.asked.append(url.rsplit("/", 1)[-1])
        self.assertTrue(url.startswith("https://github.com/yt-dlp/yt-dlp/releases/"), url)
        if url.endswith("/latest"):
            return b"", f"{Y.SITE}tag/{self.version}"
        blob = release(getattr(self, "really", self.version))
        sums = sums_of(blob)
        return {"yt-dlp": blob, "SHA2-256SUMS": sums, "SHA2-256SUMS.sig": sign(sums, made=self.made)}[url.rsplit("/", 1)[-1]], url

    def test_new_then_newer_keeps_one_step_back(self):
        self.assertEqual(Y.update(), {"state": "new", "version": "2026.12.20"})
        self.assertEqual((Y.current(), Y.state()["prev"]), ("2026.12.20", ""))
        self.assertEqual(Y.update()["state"], "same")
        for v in ("2026.12.24", "2026.12.28"):
            self.version = v
            self.assertEqual(Y.update()["state"], "new")
        self.assertEqual((Y.state()["use"], Y.state()["prev"]), ("2026.12.28", "2026.12.24"))
        self.assertEqual(sorted(os.listdir(Y.DIR)), ["2026.12.24", "2026.12.28", "state.json"])

    def test_a_fresh_release_waits_unless_asked(self):
        self.made = int(time.time()) - 3600
        self.assertEqual(Y.update()["state"], "wait")
        self.assertNotIn("yt-dlp", self.asked)                 # not even downloaded
        self.assertEqual(Y.current(), "2026.12.1")
        self.assertEqual(Y.update(now=True)["state"], "new")

    def test_one_that_does_not_run_here_is_left_and_not_tried_again(self):
        Y.update()
        self.version, self.why = "2026.12.24", "No module named 'x'"
        self.assertEqual(Y.update()["state"], "bad")
        self.assertEqual(Y.current(), "2026.12.20")
        self.assertFalse(os.path.exists(os.path.join(Y.DIR, "2026.12.24")))
        self.why, self.asked = "", []
        self.assertEqual(Y.update()["state"], "bad")
        self.assertEqual(self.asked, ["latest"])

    def test_an_old_release_in_the_place_of_the_new_one(self):
        self.really = "2026.12.10"
        with self.assertRaises(Y.Refused):
            Y.update()
        self.assertFalse(os.path.exists(Y.DIR))

    def test_older_or_the_same_is_not_downloaded(self):
        for v in ("2026.12.01", "2026.10.01"):
            self.version = v
            self.assertEqual(Y.update()["state"], "same")
        self.assertEqual(set(self.asked), {"latest"})

    def test_switched_off(self):
        Y.update()
        Y.forget()
        self.assertFalse(os.path.exists(Y.DIR))
        self.assertEqual(Y.current(), "2026.12.1")


class Redirects(unittest.TestCase):
    def test_a_release_page_elsewhere_or_a_nightly_tag(self):
        for url in ("https://github.com/evil/yt-dlp/releases/tag/2026.12.20", Y.SITE + "tag/2026.12.20.1", Y.SITE):
            with self.subTest(url), mock.patch.object(Y, "_get", lambda *a, **k: (b"", url)), self.assertRaises(Y.Offline):
                Y.latest()


class StepBack(Base):
    """A cast with the new version fails, the one before it manages."""

    def setUp(self):
        super().setUp()
        self.put("2026.12.10")
        self.put("2026.12.20")
        self.use("2026.12.20", "2026.12.10")
        self.casts, self.broken = [], {"downloaded 2026.12.20"}

        def load():
            """catt with the yt-dlp that is imported now."""
            if any(isinstance(f, Y._Memory) for f in sys.meta_path):
                import yt_dlp
                who = yt_dlp.WHO
            else:
                who = "built-in"

            class StreamInfo:
                def __init__(s, url):
                    if who in self.broken:
                        raise SystemExit("Error: Remote resource not found.")

            sys.modules["catt"] = types.ModuleType("catt")
            m = sys.modules["catt.stream_info"] = types.ModuleType("catt.stream_info")
            m.StreamInfo = StreamInfo

            def main():
                m.StreamInfo(sys.argv[-1])
                self.casts.append(who)
                return 0
            return main
        p = mock.patch.object(Y, "_catt_main", load)
        p.start()
        self.addCleanup(p.stop)

    def cast(self, url="https://example.com/v"):
        args = ["-d", "192.0.2.5", "cast", url]
        with mock.patch.object(sys, "argv", ["catt", *args]):
            r = Y.catt_cli(args)()
        Y._drop()
        return r

    def test_the_link_plays_at_once_and_the_second_time_it_goes_back(self):
        self.cast()
        self.assertEqual((self.casts, Y.state()["use"], Y.state()["strikes"]), (["downloaded 2026.12.10"], "2026.12.20", 1))
        self.cast()
        s = Y.state()
        self.assertEqual((s["use"], s["prev"], s["bad"]), ("2026.12.10", "", ["2026.12.20"]))
        self.cast()
        self.assertEqual(self.casts, ["downloaded 2026.12.10"] * 3)

    def test_a_link_neither_can_read_is_not_held_against_it(self):
        self.broken.add("downloaded 2026.12.10")
        for _ in range(3):
            with self.assertRaises(SystemExit) as e:
                self.cast()
            self.assertIn("Remote resource not found", e.exception.code)
        self.assertEqual((Y.state()["use"], Y.state()["strikes"]), ("2026.12.20", 0))

    def test_without_a_version_before_it_the_built_in_one_is_next(self):
        self.use("2026.12.20")
        self.cast()
        self.cast()
        self.assertEqual((self.casts, Y.state()["use"]), (["built-in"] * 2, ""))

    def test_a_working_one_is_simply_used(self):
        self.broken.clear()
        self.cast()
        self.assertEqual((self.casts, Y.state()["strikes"]), (["downloaded 2026.12.20"], 0))

    def test_files_and_other_commands_keep_to_the_built_in_one(self):
        self.broken.clear()
        self.cast(r"C:\Videos\film.mp4")
        with mock.patch.object(sys, "argv", ["catt", "x"]):
            Y.catt_cli(["-d", "192.0.2.5", "volume", "20"])()
        self.assertEqual(self.casts, ["built-in"] * 2)

    def test_the_tvs_own_failure_is_not_retried(self):
        def main():
            self.casts.append("asked")
            raise SystemExit("Error: Chromecast is inactive.")
        with mock.patch.object(Y, "_catt_main", lambda: main), self.assertRaises(SystemExit):
            self.cast()
        self.assertEqual(self.casts, ["asked"])


class Command(Base):
    def test_from_source_catt_goes_through_the_check_only_when_there_is_one(self):
        here = os.path.dirname(sys.executable)
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(P, FROZEN=False, DATA=d):
            own, other = os.path.join(here, "catt"), os.path.join(d, "catt")
            self.assertEqual(P.catt_cmd(own, ["scan"]), [own, "scan"])
            os.makedirs(os.path.join(d, "ytdlp"))
            Path(d, "ytdlp", "state.json").write_text("{}")
            self.assertEqual(P.catt_cmd(own, ["scan"])[2:], ["catt", "scan"])
            self.assertTrue(P.catt_cmd(own, ["scan"])[1].endswith("fling_ytdlp.py"))
            self.assertEqual(P.catt_cmd(other, ["scan"]), [other, "scan"])     # a catt in a Python of its own

    def test_a_damaged_state_file(self):
        os.makedirs(Y.DIR)
        for text in ("", "[]", '{"use": "../../x", "prev": 5, "bad": "no", "strikes": "a"}'):
            Path(Y.STATE).write_text(text)
            self.assertEqual(Y.state(), {"use": "", "prev": "", "bad": [], "strikes": 0})

    def test_main(self):
        out = io.StringIO()
        with mock.patch.object(Y, "update", side_effect=Y.Offline("no network")), mock.patch("sys.stdout", out):
            self.assertEqual(Y.main(["update"]), 1)
        self.assertEqual(json.loads(out.getvalue())["state"], "offline")
        self.assertEqual(Y.main(["anything"]), 64)


class Words(unittest.TestCase):
    def test_plain_words(self):
        no = "Remote resource not found."
        self.assertEqual(Y.explain(no, "https://www.youtube.com/watch?v=x"), Y.YOUTUBE_NO)
        self.assertEqual(Y.explain("No suitable format was found.", "https://youtu.be/x"), Y.YOUTUBE_NO)
        self.assertEqual(Y.explain(no, "https://vimeo.com/1"), Y.CLOSED)
        self.assertEqual(Y.explain("yt-dlp extractor failed.", "https://www.dailymotion.com/video/x"), Y.CLOSED)
        self.assertEqual(Y.explain(no, "https://notvimeo.com/1"), Y.NO_VIDEO)

    def test_other_errors_stay(self):
        for e in (None, "", "ТВ не ответил."):
            self.assertEqual(Y.explain(e, "https://vimeo.com/1"), e)


if __name__ == "__main__":
    unittest.main()
