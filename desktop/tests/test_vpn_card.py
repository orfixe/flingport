# SPDX-License-Identifier: MIT
"""Links to a TV at home while a VPN has the route: each connection FlingPort opens itself leaves
by the home network card first, and falls back to the ordinary way. What can't choose its card
(adb, Qt's WebSocket) names the VPN when the TV answers by the card. No TV, no VPN and no network
but this computer's own loopback: cards and routes are stand-ins.
Run: python -m unittest discover -s desktop/tests"""
import asyncio
import errno
import ipaddress
import os
import socket
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_link_nettv import HubCase, LG, ROKU, SAMSUNG  # noqa: E402

import fling_app as A  # noqa: E402
import fling_gateway as GW  # noqa: E402
import fling_nettv as NT  # noqa: E402
import fling_samsung as SV  # noqa: E402


def card(name, ip, net, vpn=False, index=7, dev="eth0"):
    return {"name": name, "ip": ip, "net": ipaddress.ip_network(net), "vpn": vpn, "index": index, "dev": dev}


HOME = card("Ethernet", "192.0.2.5", "192.0.2.0/24")
TUN = card("Meta", "198.18.0.1", "198.18.0.0/15", index=9, dev="tun0")          # Clash / sing-box: not marked a VPN
TAIL = card("Tailscale", "100.101.102.103", "100.64.0.0/10", vpn=True, index=10, dev="tailscale0")
ZT = card("ZeroTier One [abc]", "10.147.17.5", "10.147.17.0/24", vpn=True, index=11, dev="zt0")
NB = card("wt0", "100.92.1.5", "100.92.0.0/16", vpn=True, index=12, dev="wt0")
TV = "192.0.2.9"


class Cards(unittest.TestCase):
    def cards(self, *cs, route="198.18.0.1"):
        for p in (mock.patch.object(NT, "cards", lambda max_age=5.0: list(cs)),
                  mock.patch.object(NT, "route_source", lambda ip: route)):
            p.start()
            self.addCleanup(p.stop)


class TheCard(Cards):
    """Which card a destination gets (NT.detour): a home card whose network it is in, and only
    when the system's route leads elsewhere."""

    def test_the_home_network_past_a_vpn(self):
        self.cards(HOME, TUN, TAIL, ZT, NB)
        self.assertEqual(NT.detour(TV), HOME)
        self.assertEqual(NT.detour("192.0.2.254"), HOME)

    def test_another_network_keeps_its_route(self):
        self.cards(HOME, TUN, TAIL, ZT, NB)
        for ip in ("192.0.3.9", "10.0.0.9", "8.8.8.8", "203.0.113.7"):
            self.assertIsNone(NT.detour(ip), ip)

    def test_remote_access_keeps_its_route(self):
        """Tailscale, ZeroTier, NetBird: their addresses are never sent by the home card."""
        self.cards(HOME, TUN, TAIL, ZT, NB)
        for ip in ("100.64.0.9", "100.101.102.9", "10.147.17.9", "100.92.1.9"):
            self.assertIsNone(NT.detour(ip), ip)

    def test_a_tailnet_address_even_on_a_wide_home_network(self):
        self.cards(card("Ethernet", "100.70.0.5", "100.64.0.0/10"), TAIL)
        self.assertIsNone(NT.detour("100.70.0.9"))

    def test_fake_addresses_loopback_ipv6_and_names(self):
        self.cards(HOME, TUN, TAIL)
        # link-local too: the computer's own 169.254 addresses are no card (fling_gateway.interfaces)
        for ip in ("198.18.0.7", "198.19.255.1", "127.0.0.1", "::1", "fe80::1", "fd00::9", "tv.local", "", "192.0.2",
                   "169.254.7.9"):
            self.assertIsNone(NT.detour(ip), ip)

    def test_no_cards(self):
        self.cards()
        self.assertIsNone(NT.detour(TV))
        self.cards(TUN, TAIL)                                    # only tunnels
        self.assertIsNone(NT.detour(TV))

    def test_no_vpn_no_card(self):
        """The route already leaves by the home card: nothing is bound, everything is as before."""
        self.cards(HOME, TAIL, route=HOME["ip"])
        self.assertIsNone(NT.detour(TV))
        with mock.patch.object(socket, "create_connection", return_value=mock.Mock()) as plain, \
                mock.patch.object(NT, "bind_card", side_effect=AssertionError("bound")):
            self.assertIs(NT.connect((TV, 8009), 3.0), plain.return_value)
        plain.assert_called_once_with((TV, 8009), timeout=3.0)

    def test_the_narrowest_network_wins(self):
        wide = card("Bridge", "192.0.0.5", "192.0.0.0/16", index=3)
        self.cards(wide, HOME)
        self.assertEqual(NT.detour(TV), HOME)


class Connect(Cards):
    """NT.connect: the card first, then the ordinary way; nothing but the TV's own "no" is raised
    before the ordinary way was tried."""

    def sock(self, error=None):
        s = mock.Mock()
        s.connect.side_effect = error
        return s

    def test_by_the_card(self):
        self.cards(HOME, TUN)
        s = self.sock()
        with mock.patch.object(NT.socket, "socket", return_value=s), mock.patch.object(NT, "bind_card") as bind, \
                mock.patch.object(socket, "create_connection", side_effect=AssertionError("the route")):
            self.assertIs(NT.connect((TV, 6466), 4.0), s)
        bind.assert_called_once_with(s, HOME)
        s.connect.assert_called_once_with((TV, 6466))

    def test_a_bind_that_fails_is_the_ordinary_connection(self):
        self.cards(HOME, TUN)
        for err in (PermissionError(errno.EPERM, "no"), OSError(errno.ENODEV, "the card is gone"),
                    OSError(errno.ENOTSUP, "no way"), OSError(10022, "WSAEINVAL")):
            s = self.sock()
            with mock.patch.object(NT.socket, "socket", return_value=s), \
                    mock.patch.object(NT, "bind_card", side_effect=err), \
                    mock.patch.object(socket, "create_connection", return_value=mock.Mock()) as plain:
                self.assertIs(NT.connect((TV, 8009), 2.0), plain.return_value)
            s.close.assert_called()

    def test_a_card_that_gets_nowhere_is_the_ordinary_connection(self):
        """A VPN client that drops what leaves by the card (Happ)."""
        self.cards(HOME, TUN)
        s = self.sock(socket.timeout("timed out"))
        with mock.patch.object(NT.socket, "socket", return_value=s), mock.patch.object(NT, "bind_card"), \
                mock.patch.object(socket, "create_connection", return_value=mock.Mock()) as plain:
            self.assertIs(NT.connect((TV, 8009), 2.0), plain.return_value)

    def test_the_tvs_own_no_is_a_no(self):
        self.cards(HOME, TUN)
        s = self.sock(ConnectionRefusedError(errno.ECONNREFUSED, "refused"))
        with mock.patch.object(NT.socket, "socket", return_value=s), mock.patch.object(NT, "bind_card"), \
                mock.patch.object(socket, "create_connection", side_effect=AssertionError("asked twice")):
            with self.assertRaises(ConnectionRefusedError):
                NT.connect((TV, 8009), 2.0)

    def test_http_to_a_tv_connects_this_way(self):
        seen = []

        def connect(address, timeout=None, source_address=None):
            seen.append(address)
            raise OSError(errno.EHOSTUNREACH, "stop here")
        with mock.patch.object(NT, "connect", connect):
            for url in (f"http://{TV}:8060/query/device-info", f"https://{TV}:1926/6/system"):
                with self.assertRaises(OSError):
                    NT.http("GET", url, timeout=1)
        self.assertEqual(seen, [(TV, 8060), (TV, 1926)])


class Listener:
    """A TCP listener on this computer's loopback that says "hi" (or nothing) to whoever connects."""
    def __init__(self, case, say=b"hi"):
        self.s = socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(4)
        self.port, self.say, self.got = self.s.getsockname()[1], say, []
        case.addCleanup(self.s.close)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            with c:
                try:
                    c.settimeout(2)
                    self.got.append(c.recv(64))
                    if self.say:
                        c.sendall(self.say)
                except OSError:
                    pass


class Proto(asyncio.Protocol):
    def __init__(self):
        self.got = asyncio.get_running_loop().create_future()

    def data_received(self, data):
        if not self.got.done():
            self.got.set_result(data)


class ForAsyncio(unittest.TestCase):
    """The Android TV Remote library connects with loop.create_connection: NT.CardLoop."""

    def run_(self, coro):
        return asyncio.run(asyncio.wait_for(coro, 10))

    def test_no_vpn_is_the_loops_own_call(self):
        calls = []

        class Loop:
            marker = "its own"

            def run_in_executor(self, ex, f, *a):
                fut = asyncio.get_running_loop().create_future()
                fut.set_result(f(*a))
                return fut

            async def create_connection(self, factory, host=None, port=None, **kw):
                calls.append((factory, host, port, kw))
                return "T", "P"

        async def go():
            loop = NT.CardLoop(Loop())
            self.assertEqual(loop.marker, "its own")             # everything else is the loop's
            return await loop.create_connection(Proto, TV, 6466, ssl="CTX")
        with mock.patch.object(NT, "detour", lambda ip: None), \
                mock.patch.object(NT, "bind_card", side_effect=AssertionError("bound")):
            self.assertEqual(self.run_(go()), ("T", "P"))
        self.assertEqual(calls, [(Proto, TV, 6466, {"ssl": "CTX"})])

    def test_by_the_card_then_the_same_protocol(self):
        tv = Listener(self)
        bound = []

        async def go():
            loop = asyncio.get_running_loop()
            transport, p = await NT.CardLoop(loop).create_connection(Proto, "127.0.0.1", tv.port)
            transport.write(b"hello")
            try:
                return await p.got
            finally:
                transport.close()
        with mock.patch.object(NT, "detour", lambda ip: HOME), \
                mock.patch.object(NT, "bind_card", lambda s, c: bound.append(c)):
            self.assertEqual(self.run_(go()), b"hi")
        self.assertEqual(bound, [HOME])

    def test_tls_keeps_the_host_the_loop_would_use(self):
        calls = []

        class Loop:
            async def create_connection(self, factory, host=None, port=None, **kw):
                calls.append((host, port, kw))
                return "T", "P"

        async def card_socket(loop, address, timeout=4.0):
            return "SOCK"
        with mock.patch.object(NT, "connect_async", card_socket):
            self.run_(NT.CardLoop(Loop()).create_connection(Proto, TV, 6467, ssl="CTX"))
        self.assertEqual(calls, [(None, None, {"sock": "SOCK", "ssl": "CTX", "server_hostname": TV})])

    def test_a_bind_that_fails_is_the_ordinary_connection(self):
        tv = Listener(self)

        async def go(loop_error=None):
            loop = asyncio.get_running_loop()
            transport, p = await NT.CardLoop(loop).create_connection(Proto, "127.0.0.1", tv.port)
            transport.write(b"hello")
            try:
                return await p.got
            finally:
                transport.close()
        for err in (PermissionError(errno.EPERM, "no"), OSError(errno.ENODEV, "gone"), ValueError("odd card")):
            with mock.patch.object(NT, "detour", lambda ip: HOME), mock.patch.object(NT, "bind_card", side_effect=err):
                self.assertEqual(self.run_(go()), b"hi")
        with mock.patch.object(NT, "detour", side_effect=RuntimeError("no interfaces")):
            self.assertEqual(self.run_(go()), b"hi")
        with mock.patch.object(NT, "connect_async", side_effect=RuntimeError("anything")):
            self.assertEqual(self.run_(go()), b"hi")

    def test_a_card_that_gets_nowhere_is_the_ordinary_connection(self):
        async def never(sock, address):
            await asyncio.sleep(30)

        async def go():
            loop = asyncio.get_running_loop()
            with mock.patch.object(loop, "sock_connect", never):
                return await NT.connect_async(loop, (TV, 6466), 0.2)
        with mock.patch.object(NT, "detour", lambda ip: HOME), mock.patch.object(NT, "bind_card"):
            self.assertIsNone(self.run_(go()))

    def test_the_tvs_own_no_is_a_no(self):
        async def refused(sock, address):
            raise ConnectionRefusedError(errno.ECONNREFUSED, "refused")

        async def go():
            loop = asyncio.get_running_loop()
            with mock.patch.object(loop, "sock_connect", refused), \
                    mock.patch.object(loop, "create_connection", side_effect=AssertionError("asked twice")):
                await NT.CardLoop(loop).create_connection(Proto, TV, 6466)
        with mock.patch.object(NT, "detour", lambda ip: HOME), mock.patch.object(NT, "bind_card"):
            with self.assertRaises(ConnectionRefusedError):
                self.run_(go())

    def test_the_android_tv_remote_gets_this_loop(self):
        seen = {}

        def use_atv(cls, name, host, atv, folder, **kw):
            seen.update(kw, host=host)
            return "REMOTE"
        me = mock.Mock()
        me.loop = object()
        with mock.patch.object(A.KV, "use_atv", use_atv):
            self.assertEqual(A.ATV._make(me, TV, {}), "REMOTE")
        self.assertIsInstance(seen["loop"], NT.CardLoop)
        self.assertIs(seen["loop"]._loop, me.loop)
        self.assertEqual(seen["host"], TV)

    def test_the_library_still_connects_with_its_loop(self):
        """What CardLoop stands on: the library calls loop.create_connection(factory, host, port, ssl=…)."""
        import inspect
        from androidtvremote2 import androidtv_remote
        src = inspect.getsource(androidtv_remote)
        self.assertGreaterEqual(src.count("await self._loop.create_connection("), 2)    # the remote and pairing


class Cast(unittest.TestCase):
    def setUp(self):
        from pychromecast import socket_client
        self.sc = socket_client
        self.addCleanup(setattr, socket_client, "socket", socket_client.socket)
        socket_client.socket = socket

    def test_casts_connection_goes_by_nt_connect(self):
        A.cast_by_card()
        A.cast_by_card()                                         # once is enough: no wrapper around a wrapper
        ns = self.sc.socket
        self.assertIsInstance(ns, A._CastSockets)
        self.assertIs(ns._real, socket)
        with mock.patch.object(NT, "connect", return_value="SOCK") as connect:
            self.assertEqual(ns.create_connection((TV, 8009), 10.0), "SOCK")
        connect.assert_called_once_with((TV, 8009), 10.0)

    def test_the_rest_of_the_module_is_its_own(self):
        A.cast_by_card()
        ns = self.sc.socket
        self.assertIs(ns.socketpair, socket.socketpair)
        self.assertIs(ns.error, socket.error)
        self.assertIs(ns.timeout, socket.timeout)
        with mock.patch.object(socket, "create_connection", return_value="PLAIN") as plain, \
                mock.patch.object(NT, "connect", side_effect=AssertionError("not its call")):
            self.assertEqual(ns.create_connection((TV, 8009), 5, ("192.0.2.5", 0)), "PLAIN")
        plain.assert_called_once_with((TV, 8009), 5, ("192.0.2.5", 0))

    def test_the_library_still_connects_this_way(self):
        import inspect
        self.assertIn("socket.create_connection(", inspect.getsource(self.sc))

    def test_asking_cast_directly_sets_it_up(self):
        from pychromecast import dial
        # The next test may need the library's original HTTP transport.
        with (mock.patch.object(A, "cast_by_card") as by_card,
              mock.patch.object(dial, "_urlopen", dial._urlopen),
              mock.patch.object(dial, "_fling_direct", False, create=True)):
            A.cast_asks_direct()
        by_card.assert_called_once_with()


class Gateway(unittest.TestCase):
    def test_the_gateways_way_to_the_tv(self):
        with mock.patch.object(NT, "connect", return_value="SOCK") as connect:
            self.assertEqual(GW._to_tv((TV, 6466), 4.0), "SOCK")
        connect.assert_called_once_with((TV, 6466), 4.0)

    def test_a_tv_that_is_off_is_still_an_error(self):
        with mock.patch.object(NT, "connect", side_effect=ConnectionRefusedError(errno.ECONNREFUSED, "refused")):
            with self.assertRaises(OSError):
                GW._to_tv((TV, 6466), 4.0)

    def test_anything_odd_is_the_ordinary_connection(self):
        with mock.patch.object(NT, "connect", side_effect=RuntimeError("odd adapter")), \
                mock.patch.object(socket, "create_connection", return_value="PLAIN") as plain, \
                mock.patch("builtins.print"):
            self.assertEqual(GW._to_tv((TV, 6466), 4.0), "PLAIN")
        plain.assert_called_once_with((TV, 6466), timeout=4.0)

    def test_a_tailnet_tv_is_reached_as_before(self):
        with mock.patch.object(NT, "cards", lambda max_age=5.0: [HOME, TAIL]), \
                mock.patch.object(NT, "route_source", lambda ip: TAIL["ip"]), \
                mock.patch.object(NT, "bind_card", side_effect=AssertionError("bound")), \
                mock.patch.object(socket, "create_connection", return_value="PLAIN") as plain:
            self.assertEqual(GW._to_tv(("100.101.102.9", 6466), 4.0), "PLAIN")
        plain.assert_called_once_with(("100.101.102.9", 6466), timeout=4.0)


class Udp:
    """A UDP socket stand-in: what was sent from it, and nothing ever comes back."""
    made = []

    def __init__(self, *a):
        self.sent, self.opts, self.closed = [], [], False
        Udp.made.append(self)

    def setsockopt(self, *a):
        self.opts.append(a)

    def settimeout(self, t):
        pass

    def sendto(self, data, to):
        self.sent.append(to)

    def recvfrom(self, n):
        raise socket.timeout()

    def close(self):
        self.closed = True


class DirectSsdp(unittest.TestCase):
    """The question to a TV's own SSDP port (the TV behind a box, a renderer's description)."""

    def ask(self, detour, bind=None):
        Udp.made = []
        with mock.patch.object(NT.socket, "socket", Udp), mock.patch.object(NT, "detour", detour), \
                mock.patch.object(NT, "bind_card", bind or (lambda s, c: s.opts.append(("card", c["name"])))), \
                mock.patch("select.select", lambda r, w, x, t=None: ([], [], [])), mock.patch("builtins.print"):
            self.assertEqual(NT._ssdp_locations(TV, NT.time.monotonic() + 0.05), [])
        self.assertTrue(all(s.closed for s in Udp.made))
        return Udp.made

    def test_no_vpn_one_socket_as_before(self):
        only, = self.ask(lambda ip: None)
        self.assertIn((TV, 1900), only.sent)
        self.assertNotIn(("card", "Ethernet"), only.opts)

    def test_past_a_vpn_by_the_card_as_well(self):
        usual, by_card = self.ask(lambda ip: HOME)
        self.assertNotIn(("card", "Ethernet"), usual.opts)
        self.assertIn(("card", "Ethernet"), by_card.opts)
        self.assertIn((TV, 1900), usual.sent)
        self.assertIn((TV, 1900), by_card.sent)

    def test_a_bind_that_fails_leaves_the_usual_socket(self):
        def no(s, c):
            raise PermissionError(errno.EPERM, "no")
        usual, refused = self.ask(lambda ip: HOME, no)
        self.assertIn((TV, 1900), usual.sent)
        self.assertEqual(refused.sent, [])

    def test_no_cards_to_ask_about(self):
        def broken(ip):
            raise RuntimeError("no interfaces")
        only, = self.ask(broken)
        self.assertIn((TV, 1900), only.sent)


class KeptAway(Cards):
    """The sign that a VPN keeps adb or Qt's WebSocket from a TV: it talks by the home card."""

    def by_card(self, conn):
        return mock.patch.object(NT, "_by_card", conn)

    def test_no_vpn_no_sign(self):
        self.cards(HOME, TAIL, route=HOME["ip"])
        with mock.patch.object(NT.socket, "socket", side_effect=AssertionError("asked")):
            self.assertFalse(NT.kept_away(TV, (5555,)))
            self.assertFalse(NT.kept_away("100.101.102.9", (5555,)))
            self.assertFalse(NT.kept_away("fe80::1", (5555,)))

    def test_the_tv_talks_by_the_card(self):
        tv = Listener(self)
        self.cards(card("lo", "127.0.0.5", "127.0.0.0/8"), route="198.18.0.1")
        with mock.patch.object(NT, "bind_card") as bind:
            self.assertTrue(NT.kept_away("127.0.0.1", (tv.port,), 2, 2))
        bind.assert_called_once()
        self.assertTrue(tv.got[0].startswith(b"GET / "))

    def test_adbd_gets_adbs_hello(self):
        sent = []
        c = mock.MagicMock()
        c.__enter__.return_value = c
        c.sendall.side_effect = sent.append
        c.recv.return_value = b"A"
        with self.by_card(lambda address, timeout: c):
            self.assertTrue(NT.kept_away(TV, (5555,)))
        self.assertEqual(sent, [NT.adb_hello()])

    def test_a_silent_or_absent_tv_is_no_sign(self):
        silent = Listener(self, say=b"")
        self.cards(card("lo", "127.0.0.5", "127.0.0.0/8"), route="198.18.0.1")
        with mock.patch.object(NT, "bind_card"):
            self.assertFalse(NT.kept_away("127.0.0.1", (silent.port,), 2, 0.3))
        for err in (socket.timeout("timed out"), ConnectionRefusedError(errno.ECONNREFUSED, "refused"),
                    PermissionError(errno.EPERM, "no card"), ValueError("odd")):
            with self.by_card(mock.Mock(side_effect=err)):
                self.assertFalse(NT.kept_away(TV, (8001, 8002)))

    def test_by_the_card_and_no_other_way(self):
        self.cards(HOME, TUN)
        s = mock.Mock()
        s.connect.side_effect = socket.timeout("timed out")
        with mock.patch.object(NT.socket, "socket", return_value=s), mock.patch.object(NT, "bind_card") as bind, \
                mock.patch.object(socket, "create_connection", side_effect=AssertionError("the route")):
            with self.assertRaises(OSError):
                NT._by_card((TV, 5555), 1.0)
            self.assertFalse(NT.kept_away(TV, (5555,)))
        bind.assert_called_with(s, HOME)
        s.close.assert_called()


class SaysVpn(HubCase):
    """Samsung and LG: the session is Qt's WebSocket, which can't be sent by the card."""

    def hub_now(self, device):
        s, h, r = self.hub(device, "off")
        h.bridge.run = lambda work, cb: cb(SV._safe(work))        # at once, on this thread
        h._quiet = False
        return s, h, r

    def test_the_vpn_is_named_when_the_tv_answers_by_the_card(self):
        for device, ports in ((SAMSUNG, (8001, 8002)), (LG, (3000, 3001))):
            asked = []
            s, h, r = self.hub_now(device)
            with mock.patch.object(NT, "kept_away", lambda ip, ports: asked.append((ip, tuple(ports))) or True):
                r.to("error")
            self.assertEqual(asked, [(device["ip"], ports)])
            self.assertEqual(s.last_error, A.tr(SV.VPN_IN_THE_WAY))

    def test_no_sign_no_vpn_in_the_line(self):
        for sign in (False, RuntimeError("odd")):
            s, h, r = self.hub_now(SAMSUNG)
            with mock.patch.object(NT, "kept_away", mock.Mock(side_effect=[sign] if sign is False else sign)):
                r.to("error")
            self.assertEqual(s.last_error, A.tr(SV.NO_ANSWER))

    def test_nobody_pressed_anything_nothing_is_said_or_asked(self):
        s, h, r = self.hub_now(LG)
        h._quiet = True
        with mock.patch.object(NT, "kept_away", side_effect=AssertionError("asked")):
            r.to("error")
        self.assertIsNone(s.last_error)

    def test_a_link_that_came_up_meanwhile_keeps_its_line(self):
        s, h, r = self.hub_now(SAMSUNG)
        later = []
        h.bridge.run = lambda work, cb: later.append(cb)
        r.to("error")
        r.to("ready")
        later[0](True)
        self.assertNotEqual(s.last_error, A.tr(SV.VPN_IN_THE_WAY))

    def test_http_remotes_are_not_asked(self):
        """Roku and the rest speak HTTP through NT.http, which goes by the card itself."""
        s, h, r = self.hub_now(ROKU)
        with mock.patch.object(NT, "kept_away", side_effect=AssertionError("asked")):
            r.to("error")
        self.assertEqual(s.last_error, A.tr(SV.NO_ANSWER))

    def test_the_text_has_its_english(self):
        with mock.patch.object(A, "LANG", "en"):
            self.assertNotRegex(A.tr(SV.VPN_IN_THE_WAY), "[а-яё]")
        self.assertIn(SV.VPN_IN_THE_WAY, A.D.SAID.values())       # the search's own words, not new ones


if __name__ == "__main__":
    unittest.main()
