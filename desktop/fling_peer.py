# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Who is at the other end of a connection to the local bridge.

127.0.0.1 is shared by every account signed in on the computer, and what a browser says about itself
in its headers an extension can rewrite (declarativeNetRequest). The system knows better: it says
which process, and so which account and which program, holds the other end.

Where the system doesn't tell, nobody is refused: "" and True are the answers."""
from __future__ import annotations

import os
import sys

# Programs whose requests always carry Sec-Fetch-*: without it an extension took it away
CHROMIUM = {"chrome": "Chrome", "msedge": "Edge", "browser": "Yandex", "opera": "Opera", "vivaldi": "Vivaldi", "brave": "Brave",
            "chromium": "Chromium", "chromium-browser": "Chromium", "thorium": "Thorium", "arc": "Arc",
            "google-chrome": "Chrome", "vivaldi-bin": "Vivaldi", "yandex_browser": "Yandex"}
BROWSERS = {**CHROMIUM, "firefox": "Firefox", "firefox-bin": "Firefox", "firefox-esr": "Firefox", "librewolf": "LibreWolf",
            "waterfox": "Waterfox", "zen": "Zen", "zen-bin": "Zen", "floorp": "Floorp"}


def _windows_pid(client: int, server: int) -> int | None:
    import ctypes
    import socket
    import struct
    from ctypes import wintypes as W
    table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    size = W.DWORD(0)
    for _ in range(4):                                   # connections come and go between the two calls
        buf = ctypes.create_string_buffer(size.value + 4096)
        size.value = len(buf)
        if table(buf, ctypes.byref(size), False, 2, 4, 0) == 0:      # AF_INET, connections with their process
            break
    else:
        return None
    for i in range(struct.unpack_from("<I", buf)[0]):
        _, _, lport, _, rport, pid = struct.unpack_from("<6I", buf, 4 + 24 * i)
        if socket.ntohs(lport & 0xFFFF) == client and socket.ntohs(rport & 0xFFFF) == server:
            return pid
    return None


def _windows_session(pid: int) -> int | None:
    import ctypes
    from ctypes import wintypes as W
    n = W.DWORD()
    return n.value if ctypes.windll.kernel32.ProcessIdToSessionId(W.DWORD(pid), ctypes.byref(n)) else None


def _windows_program(pid: int) -> str:
    import ctypes
    from ctypes import wintypes as W
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = W.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k.CloseHandle.argtypes = [W.HANDLE]
    h = k.OpenProcess(0x1000, False, pid)                # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = W.DWORD(len(buf))
        return buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k.CloseHandle(h)


def _linux_row(client: int, server: int, folder: str = "/proc/net") -> tuple[int, str] | None:
    """(uid, inode) of the client's socket; a program may reach 127.0.0.1 through IPv6 too."""
    for name in ("tcp", "tcp6"):
        try:
            with open(f"{folder}/{name}", encoding="ascii") as f:
                rows = f.read().splitlines()[1:]
        except OSError:
            continue
        for row in rows:
            p = row.split()
            if len(p) > 9 and p[1].endswith(f":{client:04X}") and p[2].endswith(f":{server:04X}"):
                return int(p[7]), p[9]
    return None


def _linux_program(inode: str) -> str:
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            for fd in os.scandir(f"/proc/{pid}/fd"):
                if os.readlink(fd.path) == f"socket:[{inode}]":
                    # an update took its file away while it runs: still the same browser
                    return os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)")
        except OSError:                                  # another account's, or it has just ended
            continue
    return ""


def same_account(client: int, server: int) -> bool:
    """False: the other end belongs to another account signed in on this computer. Services count as ours
    (session 0, root): an antivirus may stand between a browser and FlingPort."""
    try:
        if sys.platform == "win32":
            pid = _windows_pid(client, server)
            if pid is None:
                return True
            theirs = _windows_session(pid) if pid else None      # None: it has already ended, and nobody can say whose it was
            return theirs is not None and theirs in (0, _windows_session(os.getpid()))
        if sys.platform.startswith("linux"):
            row = _linux_row(client, server)
            return row is None or row[1] != "0" and row[0] in (0, os.getuid())     # inode 0: already ended
    except Exception as e:
        print("bridge: whose connection it is:", repr(e), flush=True)
    return True


def program(client: int, server: int) -> str:
    """The name of the program at the other end, in small letters and without .exe; "" when not known."""
    path = ""
    try:
        if sys.platform == "win32":
            pid = _windows_pid(client, server)
            path = _windows_program(pid) if pid else ""
        elif sys.platform.startswith("linux"):
            row = _linux_row(client, server)
            path = _linux_program(row[1]) if row else ""
    except Exception as e:
        print("bridge: which program it is:", repr(e), flush=True)
    return path.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
