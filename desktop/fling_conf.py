# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""fling.json in a rough life, without Qt: read when it is damaged, empty or held by another program,
and replaced when it is read-only. fling_app.load_conf / save_conf are the only users.

  * a file that can't be read as settings gives way to the copy of the last start (fling.json.bak):
    a power cut leaves it empty or full of zeros, and a comma forgotten by hand (the guides say to add
    "bridge_port" there) cost every TV and scene. The damaged file itself is kept beside it.
  * no file at all means "start over", as before: the copy is not used then.
  * a value of the wrong kind (another version's, a slip by hand) is left out: one of them was enough
    for FlingPort not to start at all."""
from __future__ import annotations

import json
import os
import stat
import sys
import threading
import time

PHRASES = [
    ("В файле настроек ошибка. FlingPort взял настройки с прошлого запуска.",
     "The settings file is damaged. FlingPort went back to the settings of its last start."),
    ("Настройки не сохраняются: диск полон или файл занят другой программой.",
     "Settings can't be saved: the disk is full or another program holds the file."),
]
RESTORED, NOT_SAVED = (ru for ru, _en in PHRASES)

_DICT, _LIST, _STR, _NUM = dict, list, str, (int, float)
# what the program takes for granted. Not here: what is only asked "is it on", and what checks itself
KINDS = {
    **dict.fromkeys(("adb_ports", "adb_wifi", "gateway", "kodi_auth", "live_enc", "macs", "positions", "samsung", "tv_agent", "tv_owner", "tv_prefs",
                     "tv_tweaks", "vizio_tokens", "yt_lounge"), _DICT),
    **dict.fromkeys(("adb_history", "adb_wifi_checked", "bridge_extension_ids", "devices", "ext_allowed", "ext_denied", "history", "live_plain",
                     "manual", "pair_not_needed", "scenes", "widgets_min"), _LIST),
    **dict.fromkeys(("accent", "cast_hotkey", "kb_mode", "kb_was", "lang", "live_mouse", "live_quality", "live_size",
                     "media_dir", "remote_mode", "remote_pad", "repeat", "theme", "theme_dark", "theme_light",
                     "upd_failed", "upd_installing", "upd_skip"), _STR),
    **dict.fromkeys(("adb_port", "bridge_port", "pc_mouse_speed", "slideshow_sec", "upd_checked", "upd_gone",
                     "ytdlp_checked"), _NUM),
}

note: str | None = None          # RESTORED, until the person was told
_waited = _copied = _unread = _failing = False
_lock = threading.Lock()


def sane(conf: dict) -> dict:
    """`conf` without the values of a kind the program can't use."""
    for k, kind in KINDS.items():
        if k not in conf:
            continue
        v = conf[k]
        if kind is _NUM and isinstance(v, str):          # a number in quotes: a slip by hand
            try:
                v = conf[k] = int(v)
            except ValueError:
                pass
        if not isinstance(v, kind) or isinstance(v, bool) or (kind is _NUM and not -1e15 < v < 1e15):    # NaN too
            if v is not None:
                print(f"fling: setting {k!r} left out: not of the expected kind", file=sys.stderr)
            del conf[k]
    for k in ("adb_port", "bridge_port"):                # one digit too many ended the start
        if k in conf and not 0 < conf[k] < 65536:
            print(f"fling: setting {k!r} left out: no such port", file=sys.stderr)
            del conf[k]
    if "widgets_min" in conf:
        conf["widgets_min"] = [n for n in conf["widgets_min"] if isinstance(n, str)]
    sam = conf.get("samsung", {})
    for k, kind in (("tvs", list), ("tokens", dict), ("webos_keys", dict)):
        if k in sam and not isinstance(sam[k], kind):
            del sam[k]
    if "tvs" in sam:
        sam["tvs"] = [d for d in sam["tvs"] if isinstance(d, dict) and isinstance(d.get("ip"), str)]
    gw = conf.get("gateway", {})
    if "tvs" in gw:
        gw["tvs"] = [ip for ip in gw["tvs"] if isinstance(ip, str)] if isinstance(gw["tvs"], list) else []
    return conf


def _parse(raw: bytes) -> dict | None:
    try:
        # Notepad's "Unicode" is UTF-16 with a mark in front
        c = json.loads(raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"))
        return c if isinstance(c, dict) else None
    except (ValueError, RecursionError):
        return None


def read_held(path: str, wait: float = 2.0) -> bytes:
    """The file's content. An antivirus or a backup may hold it for a moment: that is waited for, not taken
    for "nothing there" (what is saved next would then replace everything). OSError when it stays so."""
    end = time.monotonic() + wait
    while True:
        try:
            with open(path, "rb") as f:
                return f.read()
        except FileNotFoundError:
            raise
        except OSError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.1)


def load(path: str, keep) -> dict:
    """The settings. `keep(raw)`: puts a damaged file's content aside."""
    global note, _unread, _copied, _waited
    try:
        raw = read_held(path, 0 if _waited else 2.0)     # read several times at the start: waits once
    except FileNotFoundError:
        return {}
    except OSError as e:
        _waited = True
        print(f"fling: {path} can't be read: {type(e).__name__}", file=sys.stderr)
        raw, _unread = None, True
    c = _parse(raw) if raw is not None else None
    if c is not None:
        _unread = False
        if c and not _copied:
            _copied = True
            _copy(path + ".bak", raw)
        return sane(c)
    if raw and raw.strip(b"\0 \t\r\n"):
        keep(raw)
    try:
        with open(path + ".bak", "rb") as f:
            c = _parse(f.read())
    except OSError:
        c = None
    if not c:
        return {}
    print(f"fling: using the copy of the last start, {path}.bak", file=sys.stderr)
    if raw is not None:
        note = RESTORED
    return sane(c)


def _copy(bak: str, raw: bytes) -> None:
    tmp = f"{bak}.{os.getpid()}.tmp"
    try:
        try:
            with open(bak, "rb") as f:
                if f.read() == raw:
                    return
        except OSError:
            pass
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as f:
            f.write(raw)
            flush(f)
        os.replace(tmp, bak)
    except OSError as e:
        print("fling: no copy of the settings:", type(e).__name__, file=sys.stderr)
        try:
            os.remove(tmp)
        except OSError:
            pass


def forget_copy(path: str) -> None:
    """The person had FlingPort forget a TV's key: an old copy must not go on holding it."""
    try:
        os.remove(path + ".bak")
    except OSError:
        pass


def flush(f) -> None:
    """Really on the disk before it takes the old file's place: a power cut right after left zeros."""
    f.flush()
    os.fsync(f.fileno())


def replace(tmp: str, path: str) -> None:
    """`tmp` in place of `path`. Raises PermissionError when that stays impossible."""
    global _unread, _failing
    if _unread:                                          # never read: put aside, not lost
        try:
            os.rename(path, f"{path}.bad-{time.strftime('%Y%m%d-%H%M%S')}")
            _unread = False
        except OSError:
            pass
    tries = 1 if _failing else 5                         # a save runs on the UI thread: 0.8 s once, not each time
    for attempt in range(tries):
        try:
            os.replace(tmp, path)
            _failing = False
            return
        except PermissionError:
            if attempt == 0 and _writable(path):
                try:
                    os.replace(tmp, path)
                    _failing = False
                    return
                except PermissionError:
                    pass
            if attempt == tries - 1:
                _failing = True
                raise
            time.sleep(0.2)


def _writable(path: str) -> bool:
    """Windows won't replace a read-only file (copied back from a disc or a backup). True: it was one."""
    try:
        if os.name != "nt" or os.stat(path).st_mode & stat.S_IWRITE:
            return False
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        return True
    except OSError:
        return False


_told = False


def not_saved(tell) -> None:
    """Said once in a run: what is changed now is gone after a restart, and nothing else shows it."""
    global _told
    with _lock:
        if _told:
            return
        _told = True
    tell(NOT_SAVED)


def tell_note(tell) -> None:
    global note
    if note:
        n, note = note, None
        tell(n)
