# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""The widgets' way to the internet: a small proxy on 127.0.0.1 that the web view must use for
everything. It looks names up and checks the addresses itself, so a widget gets https to the
hosts the user approved, at public addresses, and nothing else: no LAN, no this computer, whether
asked for directly, by a redirect or by a DNS name that points there."""
from __future__ import annotations

import ipaddress
import re
import select
import socket
import threading

from fling_widgets import good_host

_NAT64 = ipaddress.ip_network("64:ff9b::/96")
# VPN programs and routers with "fake IP" DNS answer with these for sites they tunnel (RFC 2544, a
# range for lab tests: no home network uses it). Without them widgets would be offline there.
_FAKE_IP = ipaddress.ip_network("198.18.0.0/15")
_GLOBAL6 = ipaddress.ip_network("2000::/3")


def public_address(ip: str) -> bool:
    """An address on the internet: not this computer, the LAN, a VPN, or one of those inside IPv6."""
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if a.version == 6:
        inner = a.ipv4_mapped or a.sixtofour or (a.teredo and a.teredo[1]) or \
            (ipaddress.ip_address(int(a) & 0xFFFFFFFF) if a in _NAT64 else None)
        if inner is not None:
            return public_address(str(inner))
        if a not in _GLOBAL6:
            return False
    elif a in _FAKE_IP:
        return True
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_private)


def resolve_public(host: str) -> list[str]:
    """The host's addresses, or nothing when even one of them is not public (DNS rebinding)."""
    if not good_host(host):
        return []
    try:
        got = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        return []
    return got if got and all(map(public_address, got)) else []


class Proxy:
    """CONNECT <host>:443 for a host that `allowed(host)` accepts (called on the proxy's threads);
    403 for the rest: plain http, other ports, addresses, names that lead to the LAN. A redirect is
    a new connection, so it is checked like the first one."""

    MAX_OPEN = 64

    def __init__(self, allowed, resolve=resolve_public, connect=None):
        self.allowed, self.resolve = allowed, resolve
        self.connect = connect or (lambda ip: socket.create_connection((ip, 443), 10))
        self.refused: list[str] = []                         # the last request lines refused
        self._slots = threading.BoundedSemaphore(self.MAX_OPEN)
        s = self._sock = socket.socket()
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(("127.0.0.1", 0))
        s.listen(32)
        self.port = s.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True, name="widget-proxy").start()

    def close(self):
        self._sock.close()

    def _serve(self):
        while True:
            try:
                c, _ = self._sock.accept()
            except OSError:
                return
            if not self._slots.acquire(blocking=False):
                c.close()
                continue
            threading.Thread(target=self._one, args=(c,), daemon=True, name="widget-tunnel").start()

    def _target(self, line: bytes) -> str | None:
        m = re.fullmatch(rb"CONNECT ([A-Za-z0-9.-]{1,253}):443 HTTP/1\.[01]", line)
        host = m.group(1).decode().lower() if m else ""
        return host if good_host(host) and self.allowed(host) else None

    def _one(self, c: socket.socket):
        up = None
        try:
            c.settimeout(10)
            head = b""
            while b"\r\n\r\n" not in head:
                got = c.recv(4096)
                if not got or len(head) > 16384:
                    return
                head += got
            head, _, early = head.partition(b"\r\n\r\n")
            line = head.split(b"\r\n")[0]
            host = self._target(line)
            ips = self.resolve(host) if host else []
            for ip in ips[:4]:
                try:
                    up = self.connect(ip)
                    break
                except OSError:
                    continue
            if up is None:
                if not ips:
                    self.refused = [*self.refused[-49:], line[:200].decode("latin-1")]
                c.sendall(b"HTTP/1.1 %s\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                          % (b"502 Bad Gateway" if ips else b"403 Forbidden"))
                return
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            if early:
                up.sendall(early)
            self._pump(c, up)
        except (OSError, ValueError):                # ValueError: select on a socket closed meanwhile
            pass
        finally:
            for s in (c, up):
                if s is not None:
                    s.close()
            self._slots.release()

    @staticmethod
    def _pump(a: socket.socket, b: socket.socket):
        for s in (a, b):
            s.settimeout(30)
        to = {a: b, b: a}
        while to:
            ready, _, _ = select.select(list(to), [], [], 120)
            if not ready:
                return
            for s in ready:
                data = s.recv(65536)
                if data:
                    to[s].sendall(data)
                else:
                    to.pop(s).shutdown(socket.SHUT_WR)


def browser_args(port: int) -> list[str]:
    """Chromium switches for both web views: everything through the proxy (this computer's own
    addresses too), no name lookups, no WebRTC around the proxy, a small script heap."""
    return [f"--proxy-server=http://127.0.0.1:{port}", "--proxy-bypass-list=<-loopback>",
            "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-quic", "--dns-prefetch-disable",
            "--disable-background-networking", "--disable-component-update", "--disable-domain-reliability",
            "--disable-sync", "--no-pings", "--js-flags=--max-old-space-size=128"]
