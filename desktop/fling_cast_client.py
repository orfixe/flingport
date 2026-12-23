# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
"""Cast transport shared by the panel and its standalone catt subprocess."""
import io
import os
import sys
import time

import fling_nettv as NT
import fling_platform as P


def whole(answer, seconds: float, most: int = 1 << 20) -> io.BytesIO:
    """The answer, read to its end within `seconds`: the socket's own limit starts again with every byte, so a
    TV that sends one now and then would hold the Cast status of all TVs for good."""
    end, got = time.monotonic() + seconds, bytearray()
    while True:
        part = answer.read1(1 << 16)
        if not part:
            return io.BytesIO(bytes(got))
        got += part
        if len(got) > most or time.monotonic() > end:
            raise TimeoutError("the TV's answer doesn't end")


def cast_asks_direct(setup_card) -> None:
    """pychromecast asks a TV who it is over HTTP with urlopen, which goes through the system's proxy: that
    proxy can't reach the home network, and Cast said "the TV doesn't answer". Straight to the TV
    instead (a private name: if a later version lacks it, it asks as before)."""
    import urllib.error
    import urllib.request
    from pychromecast import dial
    setup_card()
    host = getattr(dial, "_url_host_header", None)
    if getattr(dial, "_urlopen", None) is None or host is None or getattr(dial, "_fling_direct", False):
        return

    def direct(url, timeout, context=None):               # the library's own headers and its second try
        def ask(name):
            with NT.lan_open(urllib.request.Request(
                    url, headers={"content-type": "application/json", "host": name}), timeout) as r:
                return whole(r, timeout)
        try:
            return ask(host(url))
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            return ask("")
    dial._urlopen, dial._fling_direct = direct, True


class _CastSockets:
    """The `socket` module as pychromecast's connection sees it: all its own, but a connection is
    made by NT.connect (the home card first when a VPN has the route, then the ordinary way)."""

    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        return getattr(self._real, name)

    def create_connection(self, address, timeout=None, *a, **kw):
        if a or kw:                                        # asked for more than NT.connect knows: as before
            return self._real.create_connection(address, timeout, *a, **kw)
        return NT.connect(address, timeout)


def cast_by_card() -> None:
    """pychromecast opens its connection to the TV (port 8009) itself and takes no socket: under a
    VPN that has the route it went into the tunnel. NT.connect instead (a private name: if a
    later version has no `socket` there, it connects as before)."""
    try:
        import socket
        from pychromecast import socket_client
        if getattr(socket_client, "socket", None) is socket:
            socket_client.socket = _CastSockets(socket)
    except Exception:                                      # it connects as before
        pass


def helper_stdio() -> None:
    if P.IS_WIN and (sys.stdout is None or sys.stderr is None):
        # windowed build: Python has no stdio, but the parent gave us pipes — attach to them
        import ctypes, msvcrt
        k32 = ctypes.windll.kernel32
        for std, name, mode in ((-11, "stdout", "w"), (-12, "stderr", "w")):
            h = k32.GetStdHandle(std)
            if h and h != -1:
                try:
                    fd = msvcrt.open_osfhandle(h, os.O_WRONLY)
                    setattr(sys, name, open(fd, mode, encoding="utf-8", errors="replace", buffering=1))
                except OSError:
                    pass
            if getattr(sys, name) is None:
                setattr(sys, name, open(os.devnull, "w"))


def catt_main(args):
    """Frozen build: `Fling.exe --catt …` is the bundled catt CLI."""
    sys.argv = ["catt", *args]
    helper_stdio()
    try:
        cast_asks_direct(cast_by_card)                                 # as in the panel: not by the proxy, by the home card
    except Exception:                                      # nothing is printed here: FlingPort reads catt's output
        pass
    from fling_ytdlp import catt_cli
    cm = catt_cli(args)                                    # catt's main(), with the newest checked yt-dlp for a link
    try:
        import fling_cast_files
        fling_cast_files.guard()                           # a file is served to the TV, not to the whole network
    except Exception:                                      # another catt: it casts as it does
        pass
    try:
        fling_cast_files.own_session()                     # a file sent while another one plays
    except Exception:
        pass
    try:
        return cm()
    except OSError as e:
        # The FlingPort that started us went away (an update or restart closed it) and took our
        # pipe with it: Windows reports the write as EINVAL (22) or EPIPE. Nobody reads us
        # any more — exit quietly instead of PyInstaller's "Unhandled exception" window.
        import errno
        # only a broken stdio pipe (no file name): a real "invalid argument" on a path is reported
        if e.filename is None and (e.errno in (errno.EINVAL, errno.EPIPE) or isinstance(e, BrokenPipeError)):
            os._exit(1)
        raise
