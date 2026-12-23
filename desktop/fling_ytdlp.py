# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""yt-dlp between FlingPort's releases.

catt finds the video on a page with yt-dlp, and sites break yt-dlp every few weeks. FlingPort carries the
yt-dlp of the day it was built; this module gets a newer official one and casts links with it.

What is downloaded is the release file "yt-dlp" of github.com/yt-dlp/yt-dlp: a zip of Python source, no
program. It never becomes a process of its own: the cast helper that exists anyway (`Fling.exe --catt`)
imports it, so fling-guard sees nothing new and its rules stay as they are. Before *every* import the
helper itself checks, in memory:

  SHA2-256SUMS.sig   an OpenPGP signature by yt-dlp's own release key, which is written down below;
  SHA2-256SUMS       names the SHA-256 of "yt-dlp";
  yt-dlp             has it, says it is a stable release of yt-dlp/yt-dlp, and is newer than the built-in one.

The bytes that were checked are the bytes that are imported: the file is not opened again. Anything that
doesn't fit → the built-in yt-dlp, as if there had never been another one.

  <DATA>/ytdlp/<version>/{yt-dlp,SHA2-256SUMS,SHA2-256SUMS.sig}
  <DATA>/ytdlp/state.json   {"use", "prev", "bad": [...], "strikes"}

A new version is tried in a process of its own before it is used, and waits two days when it comes by
itself (a stolen yt-dlp release is usually noticed within hours). When it fails on a link and the version
before it manages, the link is played by that one; after the second time FlingPort goes back to it for good.

Runs in helper processes; no Qt here. conf (fling_update): ytdlp_auto, ytdlp_checked."""
from __future__ import annotations

import base64
import hashlib
import hmac
import importlib.abc
import importlib.machinery
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile

import fling_platform as P

DIR = os.path.join(P.DATA, "ytdlp")
STATE = os.path.join(DIR, "state.json")
SITE = "https://github.com/yt-dlp/yt-dlp/releases/"
FILES = ("yt-dlp", "SHA2-256SUMS", "SHA2-256SUMS.sig")
MAX = {"yt-dlp": 30 << 20, "SHA2-256SUMS": 1 << 16, "SHA2-256SUMS.sig": 1 << 14}
MAX_UNPACKED = 200 << 20
WAIT = 2 * 86400                    # how old a release must be before it is installed by itself
STRIKES = 2                         # links the older version had to play before FlingPort goes back to it
TOP = ("yt_dlp", "yt_dlp_ejs")      # the only packages taken from the file

# The key yt-dlp signs its releases with: "Simon Sawicki (yt-dlp signing key)", RSA 4096, of 2023-02-26.
# From public.key in yt-dlp's repository; keys.openpgp.org and keyserver.ubuntu.com list the same one.
# If yt-dlp ever changes it, updates stop here until a FlingPort release brings the new key.
KEY_FPR = "AC0CBBE6848D6A873464AF4E57CF65933B5A7581"
KEY_CREATED = 1677455406
KEY_E = 65537
KEY_N = int.from_bytes(base64.b64decode(
    "9Kxfc4xjwLdLYZbeQtXm83HAFV+zW9b/nqkI5PlhGXUxE1QoN1gDOZ4AK5R3Zv32as1IDvqQGKwetBinoO331A3/ktFxShGX"
    "XkS2HgGqqioUom1WpQ47zgTs7bt1utOxyxE0AKgO8Ez7iLdlqpqS+tDSHMq9uy8apoHTd5jb2doizvmz9Jykfwvj4BPR+Mrc"
    "sA2tdszMej5mQp1Tjjrul2RBZnVMcXUPXxQ6nfS3ASmNiwznEmKNbGmNGFomVh7c1aGbtZDs450uRY6v8gRySyJgx+6TcR5u"
    "7Pz52rq6ZkBbQxa7pLftpYQ56SlJhq/yP9yB6h/1/vZz6EuLoqkOR6W5QfASvuFn6WohIO+S577jj32SDymMl2v9AO0KIzMI"
    "Dqw/PKM0/lQpCpJCfoo12e4BzY5nAWlHSiu3wyBDmCOty8nOkFpBkE4oBX30lF1hwwjvWlzYT93o6hVoBjLQlLK25HCZFrlm"
    "O6uQEcv9OR20jNyuA1PXqrZ8ZoldVkPJ17iPSYCUEb4eT05J8uS7cas3Jqr1jvU4xwW67NeATxDvX3F8Si/whQW81w0r7wIA"
    "K3aqpTKJ3EP8onE5Xy+qsyfBChYqlteEDE3QJ+krrmU6HVwk4iJ8KE+1o47hTyinb3x9Rj+G56nc058y8QkgyBLX8nz7CF/v"
    "RiOyZJP82Y0="), "big")


class Refused(Exception):
    """These files must not be used."""


class Offline(Exception):
    """The release can't be reached or downloaded now."""


def ver(s) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(s or ""))[:4])


def _is_version(s) -> bool:
    """A stable release: 2026.12.12. The nightly and master builds have a fourth number."""
    return bool(isinstance(s, str) and re.fullmatch(r"20\d\d\.\d\d\.\d\d", s))


# ---------------------------------------------------------------- the signature

_SHA_ID = {8: ("sha256", "3031300d060960864801650304020105000420"),       # DigestInfo of PKCS #1 v1.5
           9: ("sha384", "3041300d060960864801650304020205000430"),
           10: ("sha512", "3051300d060960864801650304020305000440")}


def _packet(sig: bytes) -> bytes:
    """The body of the one OpenPGP signature packet (tag 2) `sig` consists of."""
    head = sig[0]
    if head & 0xC0 == 0x80 and head >> 2 & 15 == 2 and head & 3 < 3:         # old format, as gpg writes it
        n = 1 << (head & 3)
        size, at = int.from_bytes(sig[1:1 + n], "big"), 1 + n
    elif head == 0xC2:                                                       # new format
        a = sig[1]
        if a < 192:
            size, at = a, 2
        elif a < 224:
            size, at = (a - 192 << 8) + sig[2] + 192, 3
        elif a == 255:
            size, at = int.from_bytes(sig[2:6], "big"), 6
        else:
            raise Refused("signature: partial packet")
    else:
        raise Refused("not a signature")
    if len(sig) != at + size:                                                # one packet and nothing after it
        raise Refused("signature: wrong length")
    return sig[at:]


def _signed_facts(hashed: bytes) -> int:
    """When the signature was made. Only the part that is itself signed is read."""
    made, i = None, 0
    while i < len(hashed):
        a = hashed[i]
        if a < 192:
            size, i = a, i + 1
        elif a < 255:
            size, i = (a - 192 << 8) + hashed[i + 1] + 192, i + 2
        else:
            size, i = int.from_bytes(hashed[i + 1:i + 5], "big"), i + 5
        body = hashed[i:i + size]
        i += size
        if not body or len(body) != size:
            raise Refused("signature: damaged")
        kind, value = body[0] & 127, body[1:]
        if kind == 2 and len(value) == 4:
            made = int.from_bytes(value, "big")
        elif kind == 33:
            if value != b"\x04" + bytes.fromhex(KEY_FPR):
                raise Refused("signed with another key")
        elif kind == 3 or body[0] & 128:                  # it expires, or something that must be understood
            raise Refused("signature: unknown terms")
    if made is None:
        raise Refused("signature: no date")
    return made


def check_signature(data: bytes, sig: bytes) -> int:
    """A detached binary OpenPGP signature of `data` by yt-dlp's release key → when it was made (Unix time).
    Raises Refused for anything else.

    By hand because neither gpg nor an OpenPGP library is there. The comparison is of the whole padded
    block (PKCS #1 v1.5 the encoding way), so there is no padding to parse and get wrong."""
    try:
        b = _packet(sig)
        if b[0] != 4 or b[1] != 0 or b[2] != 1 or b[3] not in _SHA_ID:       # v4, of a binary file, RSA, SHA-2
            raise Refused("signature: unknown kind")
        n = int.from_bytes(b[4:6], "big")
        signed, rest = b[:6 + n], b[6 + n:]
        made = _signed_facts(signed[6:])
        rest = rest[2 + int.from_bytes(rest[:2], "big"):]                    # the unsigned part: not looked at
        mpi = rest[4:]                                                       # after 2 bytes of the hash and the bit count
        bits = int.from_bytes(rest[2:4], "big")
        if len(mpi) != (bits + 7) // 8:
            raise Refused("signature: damaged")
        s = int.from_bytes(mpi, "big")
    except IndexError:
        raise Refused("signature: damaged") from None
    if not 0 < s < KEY_N:
        raise Refused("signature: damaged")
    name, prefix = _SHA_ID[b[3]]
    digest = hashlib.new(name, data + signed + b"\x04\xff" + len(signed).to_bytes(4, "big")).digest()
    size = (KEY_N.bit_length() + 7) // 8
    tail = b"\x00" + bytes.fromhex(prefix) + digest
    want = b"\x00\x01" + b"\xff" * (size - 2 - len(tail)) + tail
    if not hmac.compare_digest(pow(s, KEY_E, KEY_N).to_bytes(size, "big"), want):
        raise Refused("the signature is not yt-dlp's")
    return made


def listed_sha(sums: bytes, name: str = "yt-dlp") -> str:
    for line in sums.decode("ascii", "replace").splitlines():
        h, _, f = line.partition("  ")
        if f.strip() == name and re.fullmatch(r"[0-9a-f]{64}", h):
            return h
    raise Refused(f"{name} is not in the signed list")


def _const(text: str, name: str) -> str:
    m = re.search(rf"^{name} = '([^'\n]*)'$", text, re.M)
    return m.group(1) if m else ""


def open_release(blob: bytes, sums: bytes, sig: bytes) -> tuple[zipfile.ZipFile, str, int]:
    """The checked release file → (zip in memory, version, when it was signed). Nothing of it has run."""
    made = check_signature(sums, sig)
    if hashlib.sha256(blob).hexdigest() != listed_sha(sums):
        raise Refused("yt-dlp differs from the signed list")
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
        if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
            raise Refused("yt-dlp is suspiciously large")
        about = z.read("yt_dlp/version.py").decode()
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError):
        raise Refused("yt-dlp: not the zip it should be") from None
    v = _const(about, "__version__")
    # the nightly and master builds are signed with the same key
    if not _is_version(v) or _const(about, "CHANNEL") != "stable" or _const(about, "ORIGIN") != "yt-dlp/yt-dlp":
        raise Refused("not a stable release of yt-dlp")
    return z, v, made


def _read(path: str, name: str) -> bytes:
    with open(path, "rb") as f:
        b = f.read(MAX[name] + 1)
    if len(b) > MAX[name]:
        raise Refused(f"{name} is too large")
    return b


def load(version: str) -> tuple[zipfile.ZipFile, int]:
    """The downloaded version from the disk, checked → (zip in memory, when it was signed)."""
    if not _is_version(version):
        raise Refused("odd version")
    try:
        z, v, made = open_release(*(_read(os.path.join(DIR, version, n), n) for n in FILES))
    except OSError as e:
        raise Refused(f"{version}: {e}") from None
    if v != version:                                      # an older signed release under a newer name
        raise Refused(f"{version} is really {v}")
    return z, made


# ---------------------------------------------------------------- which version

def builtin_version() -> str:
    try:
        from importlib.metadata import version
        return version("yt-dlp")
    except Exception:
        return ""


def state() -> dict:
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    ok = lambda k: d.get(k) if _is_version(d.get(k)) else ""
    bad = d.get("bad") if isinstance(d.get("bad"), list) else []
    n = d.get("strikes")
    return {"use": ok("use"), "prev": ok("prev"), "bad": [v for v in bad if _is_version(v)][-10:],
            "strikes": n if isinstance(n, int) and n > 0 else 0}


def _save(s: dict) -> None:
    os.makedirs(DIR, exist_ok=True)
    tmp = f"{STATE}.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(tmp, STATE)


def current() -> str:
    """The version links are cast with now, for the Tools window. Cheap: nothing is checked."""
    s, own = state(), builtin_version()
    return s["use"] if s["use"] and ver(s["use"]) > ver(own) else own


def possible() -> bool:
    """Can this FlingPort use another yt-dlp? Not when catt lives in a Python of its own
    (windows/install.ps1): that one is updated with catt."""
    if P.FROZEN:
        return True
    try:
        import importlib.util
        return importlib.util.find_spec("catt") is not None and importlib.util.find_spec("yt_dlp") is not None
    except Exception:
        return False


def forget() -> None:
    """Switched off: back to the built-in yt-dlp."""
    shutil.rmtree(DIR, ignore_errors=True)


def _step_back(version: str) -> None:
    s = state()
    if s["use"] != version:
        return                                            # another helper did it already
    print(f"yt-dlp: {version} fails where the older one works, back to {s['prev'] or 'the built-in one'}",
          file=sys.stderr, flush=True)
    _save({"use": s["prev"], "prev": "", "bad": s["bad"] + [version], "strikes": 0})


def _strike(version: str) -> None:
    s = state()
    if s["use"] == version:
        s["strikes"] += 1
        if s["strikes"] >= STRIKES:
            _step_back(version)
        else:
            _save(s)


# ---------------------------------------------------------------- importing it

class _Memory(importlib.abc.MetaPathFinder, importlib.abc.InspectLoader):
    """yt_dlp and yt_dlp_ejs from the checked bytes. A module the file lacks is missing: it is never
    looked up in the built-in yt-dlp (two versions mixed) or on the disk."""

    def __init__(self, z: zipfile.ZipFile, version: str):
        self.z, self.names = z, set(z.namelist())
        # not a real folder; yt-dlp looks for plugins beside itself, so it is one the guard watches
        self.root = os.path.join(os.path.dirname(sys.executable), f"yt-dlp {version} (in memory)")

    def _file(self, name: str) -> str | None:
        rel = name.replace(".", "/")
        return next((f for f in (rel + "/__init__.py", rel + ".py") if f in self.names), None)

    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] not in TOP:
            return None
        f = self._file(name)
        if f is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        spec = importlib.machinery.ModuleSpec(name, self, origin=f"{self.root}/{f}", is_package=f.endswith("/__init__.py"))
        spec.has_location = True
        if spec.submodule_search_locations is not None:
            spec.submodule_search_locations.append(f"{self.root}/{name.replace('.', '/')}")
        return spec

    def is_package(self, name):
        return (self._file(name) or "").endswith("/__init__.py")

    def get_source(self, name):
        return self.z.read(self._file(name)).decode("utf-8")

    def get_code(self, name):
        return compile(self.z.read(self._file(name)), f"{self.root}/{self._file(name)}", "exec", dont_inherit=True)

    def get_resource_reader(self, name):                  # yt_dlp_ejs keeps its scripts beside its modules
        from importlib.resources.abc import TraversableResources
        folder = zipfile.Path(self.z, name.replace(".", "/") + "/")

        class Files(TraversableResources):
            def files(self):
                return folder
        return Files()


def _drop() -> None:
    """Forget the yt-dlp that was imported, and catt with it: it holds on to its modules."""
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _Memory)]
    for m in [m for m in sys.modules if m.partition(".")[0] in (*TOP, "catt")]:
        del sys.modules[m]


def activate(version: str) -> bool:
    """From now on `import yt_dlp` in this process gives `version`. False: it gives the built-in one."""
    if not version or ver(version) <= ver(builtin_version()):      # a FlingPort update brought a newer one
        return False
    try:
        z, _ = load(version)
    except Refused as e:
        print("yt-dlp:", e, "- using the built-in one", file=sys.stderr, flush=True)
        return False
    _drop()
    sys.meta_path.insert(0, _Memory(z, version))
    return True


# ---------------------------------------------------------------- casting with it

FAILED = ("Remote resource not found", "yt-dlp extractor failed", "No suitable format")   # catt's words


def _is_link(args) -> bool:
    return "cast" in args and args[-1].lower().startswith(("http://", "https://"))


def _failed(e: BaseException) -> str:
    """Did yt-dlp (not the TV, not the network to it) stop catt? Which way."""
    if isinstance(e, SystemExit):
        return next((x for x in FAILED if x in str(e.code)), "")
    tb = e.__traceback__
    while tb:
        if str(tb.tb_frame.f_globals.get("__name__")).partition(".")[0] in TOP:
            return "error"
        tb = tb.tb_next
    return ""


def _catt_main():
    from catt.cli import main
    return main


def _when_it_works(how: str, then) -> None:
    """Call `then` once the yt-dlp loaded now got past the point the other one failed at."""
    from catt.stream_info import StreamInfo
    name = "_get_stream_url" if how == "No suitable format" else "__init__"
    real = getattr(StreamInfo, name)

    def wrapped(self, *a, **kw):
        r = real(self, *a, **kw)
        try:
            then()
        except OSError:
            pass
        return r
    setattr(StreamInfo, name, wrapped)


def catt_cli(args: list):
    """catt's main() for these arguments. A web link is read with the downloaded yt-dlp when there is one; when
    that fails, the version before it gets its turn (nothing has been sent to the TV by then)."""
    s = state() if _is_link(args) else {"use": ""}
    if not s["use"] or not activate(s["use"]):
        return _catt_main()
    first = _catt_main()

    def main():
        try:
            return first()
        except (Exception, SystemExit) as e:
            how = _failed(e)
            if not how:
                raise
        _drop()
        activate(s["prev"])
        second = _catt_main()
        _when_it_works(how, lambda: _strike(s["use"]))
        return second()
    return main


# ---------------------------------------------------------------- getting it

def _get(url: str, limit: int, tries: int = 3) -> tuple[bytes, str]:
    """(body, final address). HTTPS all the way; what is in it is checked afterwards."""
    import urllib.request

    class Https(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not newurl.startswith("https://"):
                raise Offline("redirected away from HTTPS")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    last = None
    for n in range(tries):
        if n:
            time.sleep(3 * n)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": P.UA})
            with urllib.request.build_opener(Https).open(req, timeout=30) as r:
                b = r.read(limit + 1)
                if len(b) > limit:
                    raise Refused("the download is too large")
                if getattr(r, "length", None):
                    raise OSError("cut off")
                return b, r.geturl()
        except (OSError, ValueError) as e:                # URLError is an OSError
            last = e
    raise Offline(str(last))


def latest() -> str:
    _, url = _get(SITE + "latest", 5 << 20)
    v = url.rsplit("/tag/", 1)[-1]
    if not url.startswith(SITE + "tag/") or not _is_version(v):
        raise Offline("no release found")
    return v


def self_cmd(*args) -> list:
    """This module as a helper process."""
    return [sys.executable, "--ytdlp", *args] if P.FROZEN else [sys.executable, os.path.abspath(__file__), *args]


def _try_it(version: str) -> str:
    """Run the new version in a process of its own → "" or what went wrong."""
    try:
        r = P.run(self_cmd("test", version), capture_output=True, text=True, encoding="utf-8", errors="replace",
                  timeout=180, env=P.CATT_ENV)
    except Exception as e:
        return repr(e)
    if r.returncode == 0 and f"works {version}" in r.stdout:
        return ""
    return ((r.stderr or "").strip().splitlines() or [f"exit {r.returncode}"])[-1][:300]


def update(now: bool = False) -> dict:
    """Get the newest release if it is newer than what is in use → {"state": same | wait | new | bad, "version"}.
    `now`: the person asked, so a release of today is fine too. Raises Offline or Refused."""
    s, own = state(), builtin_version()
    have = max((v for v in (s["use"], own) if v), key=ver, default="")
    v = latest()
    if ver(v) <= ver(have):
        return {"state": "same", "version": have}
    if v in s["bad"]:
        return {"state": "bad", "version": v}
    base = f"{SITE}download/{v}/"
    sums, sig = (_get(base + n, MAX[n])[0] for n in FILES[1:])
    made = check_signature(sums, sig)                     # before the 3 MB
    if not now and time.time() - made < WAIT:
        return {"state": "wait", "version": v}
    blob, _ = _get(base + FILES[0], MAX[FILES[0]])
    _, really, _ = open_release(blob, sums, sig)
    if really != v:
        raise Refused(f"the release {v} holds {really}")
    folder = os.path.join(DIR, v)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for n, b in zip(FILES, (blob, sums, sig)):
        with open(os.path.join(folder, n), "wb") as f:
            f.write(b)
    why = _try_it(v)
    if why and (P.UPDATING or P.session_ending()):        # cut short, it says nothing about the version
        raise Offline(why)
    s = state()
    if why:
        print(f"yt-dlp: {v} does not work here:", why, file=sys.stderr, flush=True)
        s["bad"].append(v)
    else:
        prev = s["use"] if ver(s["use"]) > ver(own) else ""
        s = {"use": v, "prev": prev, "bad": s["bad"], "strikes": 0}
    _save(s)
    for d in os.listdir(DIR):                             # what neither is used nor may be gone back to
        if d not in (s["use"], s["prev"], os.path.basename(STATE)):
            p = os.path.join(DIR, d)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    return {"state": "bad" if why else "new", "version": v}


def test(version: str) -> None:
    """In a process of its own: everything of the new version loads in this Python, and catt gets the address
    of a video with it - from a page of this computer, so nothing is asked from any site."""
    if not activate(version):
        raise Refused(f"{version} can't be used")
    import importlib
    import yt_dlp
    if yt_dlp.version.__version__ != version:
        raise Refused("another yt-dlp was loaded")
    importlib.import_module("yt_dlp.extractor._extractors")      # every site: a missing part shows here
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from catt.stream_info import StreamInfo

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", "4096")
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(b"\0\0\0\x18ftypmp42".ljust(4096, b"\0"))
        do_HEAD = do_GET

        def log_message(self, *a):
            pass
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
    srv = HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}/video.mp4"
        info = StreamInfo(url)
        if info.video_url != url or not info.is_remote_file:
            raise Refused(f"wrong address: {info.video_url}")
    finally:
        srv.shutdown()


def update_in_helper(now: bool = False) -> dict:
    """update() in a process of its own: FlingPort's memory stays as it is. Blocks; for a worker thread."""
    try:
        r = P.run(self_cmd("update", *(["now"] if now else [])), capture_output=True, text=True, encoding="utf-8",
                  errors="replace", timeout=600, env=P.CATT_ENV)
        for l in (r.stderr or "").splitlines()[-3:]:
            print("update:", l, flush=True)
        return json.loads((r.stdout or "").strip().splitlines()[-1])
    except Exception as e:
        return {"state": "error", "why": repr(e)[:300]}


def main(args: list) -> int:
    """Fling.exe --ytdlp update [now] | test <version>; from source: python fling_ytdlp.py …, and catt <args>."""
    if args[:1] == ["catt"]:
        sys.argv = ["catt", *args[1:]]
        return catt_cli(args[1:])()
    try:
        if args[:1] == ["update"]:
            print(json.dumps(update("now" in args[1:])), flush=True)
        elif args[:1] == ["test"] and len(args) == 2:
            test(args[1])
            print("works", args[1], flush=True)
        else:
            return 64
    except (Offline, Refused) as e:
        print(json.dumps({"state": "offline" if isinstance(e, Offline) else "refused", "why": str(e)}), flush=True)
        return 1
    return 0


# ---------------------------------------------------------------- what the person is told

YOUTUBE_NO = "YouTube не отдал это видео. Попробуйте ещё раз, лучше на телевизоре с приложением YouTube."
CLOSED = "Этот сайт не отдаёт видео другим программам. Откройте его в приложении на ТВ или включите повтор экрана."
NO_VIDEO = "Не нашлось видео на этой странице. Проверьте ссылку и интернет."
EN_PHRASES = [
    (YOUTUBE_NO, "YouTube didn't give this video. Try again, best on a TV that has the YouTube app."),
    (CLOSED, "This site doesn't give its videos to other programs. Open it in its app on the TV or mirror the screen."),
    (NO_VIDEO, "No video was found on this page. Check the link and the internet connection."),
    ("Обновлять поиск видео на сайтах", "Update the video finder for websites"),
    ("yt-dlp с проверкой подписи; если новая версия хуже, вернётся прежняя",
     "yt-dlp, with its signature checked; if a new version is worse, the old one comes back"),
]


def explain(err: str | None, url: str) -> str | None:
    """catt's English words about a link it could not read, as a sentence that says what to do."""
    if not err or not any(x in err for x in FAILED):
        return err
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or "").lower()
    of = lambda *names: any(host == n or host.endswith("." + n) for n in names)
    if of("youtube.com", "youtu.be"):
        return YOUTUBE_NO
    if of("vimeo.com", "dailymotion.com", "dai.ly"):      # tried 2026-12-23: a login, or a browser's own connection
        return CLOSED
    return NO_VIDEO


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
