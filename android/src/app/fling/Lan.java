// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.RouteInfo;
import android.os.Build;
import android.system.ErrnoException;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.Proxy;
import java.net.Socket;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** The phone's own Wi‑Fi or cable, and sockets that go through it even with a VPN on. Only to
 *  addresses in that network (LanRule); everything else, Tailscale included, keeps the ordinary
 *  route. A VPN may forbid going past it: then the ordinary route is used too, and blocked() says so. */
final class Lan {
    private Lan() {}

    private static final Map<Network, NetworkCapabilities> CAPS = new ConcurrentHashMap<>();
    private static final Map<Network, LinkProperties> LINKS = new ConcurrentHashMap<>();
    private static boolean watching;
    private static volatile boolean blocked;

    /** Watches the networks from now on; the ones there are known at once. */
    @SuppressWarnings("deprecation")
    static synchronized void init(Context c) {
        if (watching) return;
        // the application's: Android keeps the first manager that registers a callback for good, and its screen with it
        if (c.getApplicationContext() != null) c = c.getApplicationContext();
        ConnectivityManager cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (cm == null) return;
        try {
            for (Network n : cm.getAllNetworks()) {
                caps(n, cm.getNetworkCapabilities(n));
                links(n, cm.getLinkProperties(n));
            }
            NetworkRequest all = new NetworkRequest.Builder().removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN).build();
            cm.registerNetworkCallback(all, new ConnectivityManager.NetworkCallback() {
                @Override public void onCapabilitiesChanged(Network n, NetworkCapabilities nc) { caps(n, nc); }
                @Override public void onLinkPropertiesChanged(Network n, LinkProperties lp) { links(n, lp); blocked = false; }
                @Override public void onLost(Network n) { CAPS.remove(n); LINKS.remove(n); blocked = false; }
            });
            watching = true;
        } catch (Exception e) { Diag.log("lan", "watch: " + e); }
    }

    private static void caps(Network n, NetworkCapabilities nc) { if (nc != null) CAPS.put(n, nc); }
    private static void links(Network n, LinkProperties lp) { if (lp != null) LINKS.put(n, lp); }

    // ------------------------------------------------------------ what there is

    /** The Wi‑Fi and cable networks (cable first, as Android prefers it), or the VPNs. A VPN carries
     *  the transport it runs over too. */
    private static List<Network> nets(boolean vpn) {
        List<Network> out = new ArrayList<>();
        for (Map.Entry<Network, NetworkCapabilities> e : CAPS.entrySet()) {
            NetworkCapabilities nc = e.getValue();
            if (!LINKS.containsKey(e.getKey()) || nc.hasTransport(NetworkCapabilities.TRANSPORT_VPN) != vpn) continue;
            if (nc.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) out.add(0, e.getKey());
            else if (vpn || nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) out.add(e.getKey());
        }
        return out;
    }

    private static List<LanRule.Net> addresses(Network n) {
        List<LanRule.Net> out = new ArrayList<>();
        LinkProperties lp = LINKS.get(n);
        if (lp != null) for (LinkAddress la : lp.getLinkAddresses()) out.add(new LanRule.Net(la.getAddress().getAddress(), la.getPrefixLength()));
        return out;
    }

    private static List<LanRule.Net> vpnRoutes() {
        List<LanRule.Net> out = new ArrayList<>();
        for (Network n : nets(true)) {
            LinkProperties lp = LINKS.get(n);
            if (lp != null) for (RouteInfo r : lp.getRoutes())
                if (Build.VERSION.SDK_INT < 33 || r.getType() == RouteInfo.RTN_UNICAST)      // not one the VPN leaves out
                    out.add(new LanRule.Net(r.getDestination().getAddress().getAddress(), r.getDestination().getPrefixLength()));
        }
        return out;
    }

    /** The phone's home address on Wi‑Fi or a cable (10/8, 172.16/12, 192.168/16), or null. */
    static String ipv4() {
        for (Network n : nets(false))
            for (LanRule.Net a : addresses(n))
                try {
                    InetAddress ip = InetAddress.getByAddress(a.addr);
                    if (a.addr.length == 4 && ip.isSiteLocalAddress()) return ip.getHostAddress();
                } catch (IOException ignored) {}
        return null;
    }

    /** The phone is on Wi‑Fi or a cable. */
    static boolean here() { return !nets(false).isEmpty(); }

    /** The address is in the network the phone is on. A name is looked up: off the main thread. */
    static boolean near(String host) {
        try { return of(InetAddress.getByName(host).getAddress()) != null; } catch (Exception e) { return false; }
    }

    /** The VPN didn't let the last connection go past it to the home network. The TV may still
     *  answer (many VPNs leave the home network alone): say it only when it doesn't. */
    static boolean blocked() { return blocked && !nets(true).isEmpty(); }

    static final String NO_WIFI = "Телефон не подключён к домашней сети. Включите Wi‑Fi.",
            OTHER_NETWORK = "Похоже, ТВ в другой сети. Подключите телефон и ТВ к одному роутеру.",
            VPN_OR_OFF = "ТВ выключен или его закрывает VPN. Проверьте ТВ, затем разрешите в VPN доступ к локальной сети.",
            TV_OFF = "ТВ не отвечает: выключен или спит.";

    /** Why this TV doesn't answer and what to do, in the interface's language; null: the phone can't tell.
     *  Reads the phone's networks only: nothing is sent, no name is looked up. */
    static String why(String host) {
        if (Tailnet.isTailnetHost(host)) return null;
        List<LanRule.Net> lan = new ArrayList<>();
        for (Network n : nets(false)) lan.addAll(addresses(n));
        switch (LanRule.whySilent(LanRule.v4(host), lan, vpnRoutes(), blocked())) {
            case LanRule.NO_NETWORK: return L.t(NO_WIFI);
            case LanRule.OTHER_NETWORK: return L.t(OTHER_NETWORK);
            case LanRule.VPN_OR_OFF: return L.t(VPN_OR_OFF);
            case LanRule.OFF: return L.t(TV_OFF);
            default: return null;
        }
    }

    /** Tailscale is the VPN that is on: only its own network has a 100.64/10 address. */
    static boolean tailscale() {
        for (Network n : nets(true)) for (LanRule.Net a : addresses(n)) if (LanRule.tailnet(a.addr)) return true;
        return false;
    }

    /** The address is a neighbour in the network of the VPN that is on (LanRule.neighbour). */
    static boolean neighbour(String host) {
        try {
            byte[] ip = InetAddress.getByName(host).getAddress();
            List<LanRule.Net> lan = new ArrayList<>(), vpn = new ArrayList<>();
            for (Network n : nets(false)) lan.addAll(addresses(n));
            for (Network n : nets(true)) vpn.addAll(addresses(n));
            return LanRule.neighbour(ip, vpn, lan);
        } catch (Exception e) { return false; }
    }

    /** Nothing on the way can answer for this address: a connect alone proves the device is there. */
    static boolean sure(String host) {
        try {
            Network n = of(InetAddress.getByName(host).getAddress());
            return n != null && free(n);
        } catch (Exception e) { return false; }
    }

    // ------------------------------------------------------------ the way there

    private static Network of(byte[] ip) {
        List<LanRule.Net> vpn = vpnRoutes();
        for (Network n : nets(false)) if (LanRule.own(ip, addresses(n), vpn)) return n;
        return null;
    }

    /** The VPN lets the app use this network, or there is no VPN. Sends nothing. */
    private static boolean free(Network n) {
        if (nets(true).isEmpty()) return true;
        try (DatagramSocket s = new DatagramSocket()) {
            n.bindSocket(s);
            blocked = false;
            return true;
        } catch (IOException e) {
            if (e.getCause() instanceof ErrnoException && LanRule.vpnRefuses(((ErrnoException) e.getCause()).errno)) {
                if (!blocked) Diag.log("lan", "the VPN lets nothing past it");
                blocked = true;
            }
            return false;
        }
    }

    /** The network to use for this address; null: the ordinary route. `host` null: the home network itself. */
    private static Network way(String host) throws IOException {
        Network n = null;
        if (host != null) n = of(InetAddress.getByName(host).getAddress());
        else for (Network x : nets(false)) if (n == null) n = x;
        return n != null && free(n) ? n : null;
    }

    /** A socket for this TV, not connected yet. */
    static Socket socket(String host) throws IOException {
        Network n = way(host);
        if (n != null) {
            Socket s = new Socket();
            try { n.bindSocket(s); return s; } catch (IOException gone) { s.close(); }       // the network has just gone
        }
        return new Socket();
    }

    /** A TV unplugged under an open connection says no goodbye, and a stream that only listens would wait
     *  on it for hours: the kernel asks it itself after 5 s of silence and gives up after about 20 s. */
    static void watch(Socket s) {
        try {
            s.setKeepAlive(true);
            if (android.os.Build.VERSION.SDK_INT < 29) return;       // before Android 10 the descriptor may be the socket's own: closing it would close the link
            try (android.os.ParcelFileDescriptor fd = android.os.ParcelFileDescriptor.fromSocket(s)) {
                java.io.FileDescriptor f = fd.getFileDescriptor();
                final int tcp = android.system.OsConstants.IPPROTO_TCP;
                android.system.Os.setsockoptInt(f, tcp, 4, 5);       // TCP_KEEPIDLE, s (Linux's own numbers)
                android.system.Os.setsockoptInt(f, tcp, 5, 4);       // TCP_KEEPINTVL, s
                android.system.Os.setsockoptInt(f, tcp, 6, 4);       // TCP_KEEPCNT
            }
        } catch (Exception e) {
            Diag.log("lan", "keep-alive: " + e.getMessage());        // the connection works without it
        }
    }

    /** The same for UDP; null: for the whole home network (a search). */
    static DatagramSocket udp(String host) throws IOException {
        Network n = way(host);
        if (n != null) {
            DatagramSocket s = new DatagramSocket();
            try { n.bindSocket(s); return s; } catch (IOException gone) { s.close(); }
        }
        return new DatagramSocket();
    }

    /** Wake-on-LAN packets for the TV at h; true when at least one has gone. Blocking. */
    static boolean wake(String h, List<byte[]> packets) {
        boolean sent = false;
        try (DatagramSocket s = udp(h)) {
            s.setBroadcast(true);
            List<LanRule.Net> lan = new ArrayList<>();
            for (Network n : nets(false)) lan.addAll(addresses(n));
            List<byte[]> to = LanRule.broadcasts(InetAddress.getByName(h).getAddress(), lan);
            for (int k = 0; k < 3; k++)
                for (byte[] p : packets) for (byte[] t : to) for (int port : new int[]{9, 7})
                    try { s.send(new DatagramPacket(p, p.length, InetAddress.getByAddress(t), port)); sent = true; }
                    catch (IOException refused) {}                 // a VPN may refuse one address: the others still go
        } catch (Exception e) { Diag.log("lan", "wake: " + e.getMessage()); }
        return sent;
    }

    /** An HTTP request to a TV: never through the proxy set for the internet. */
    static HttpURLConnection open(URL u) throws IOException {
        Network n = way(u.getHost());
        return (HttpURLConnection) (n == null ? u.openConnection(Proxy.NO_PROXY) : n.openConnection(u, Proxy.NO_PROXY));
    }

    /** A request to an address the TV named (a cover, a picture): a server in the phone's own network
     *  is asked like a TV, past the VPN; everything else exactly as before. No name is looked up. */
    static HttpURLConnection fetch(URL u) throws IOException {
        byte[] ip = LanRule.v4(u.getHost());
        return ip != null && of(ip) != null ? open(u) : (HttpURLConnection) u.openConnection();
    }
}
