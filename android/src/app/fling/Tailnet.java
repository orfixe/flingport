// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.util.Locale;

/** Remote access over Tailscale, ZeroTier or NetBird. Flingport embeds no VPN code: that network's
 *  official app puts the phone on it, and Flingport talks to the TV by its address there (Tailscale:
 *  100.x.y.z or a MagicDNS name) like to any other address. */
final class Tailnet {
    private Tailnet() {}

    /** The networks: name, the app on the phone, its download page. All three are free at home. */
    enum Net {
        TAILSCALE("Tailscale", "com.tailscale.ipn", "https://tailscale.com/download/android"),
        ZEROTIER("ZeroTier", "com.zerotier.one", "https://www.zerotier.com/download/"),
        NETBIRD("NetBird", "io.netbird.client", "https://docs.netbird.io/get-started/install/android");
        final String title, pkg, web;
        Net(String title, String pkg, String web) { this.title = title; this.pkg = pkg; this.web = web; }

        boolean installed(Context c) {
            try { c.getPackageManager().getPackageInfo(pkg, 0); return true; }   // needs <queries> on Android 11+
            catch (Exception e) { return false; }
        }

        /** Play Store page of the official app, or the download page when there is no store. */
        void openStore(Activity a) {
            try {
                a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + pkg)).setPackage("com.android.vending"));
            } catch (Exception e) {
                try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(web))); } catch (Exception ignored) {}
            }
        }

        /** Opens the app (to sign in or switch it on); the store page if it is gone. */
        void open(Activity a) {
            Intent i = a.getPackageManager().getLaunchIntentForPackage(pkg);
            if (i == null) { openStore(a); return; }
            try { a.startActivity(i); } catch (Exception e) { openStore(a); }
        }
    }

    /** The first of them on this phone, or null. */
    static Net installed(Context c) {
        for (Net n : Net.values()) if (n.installed(c)) return n;
        return null;
    }

    /** TVs seen in a ZeroTier or NetBird network: address → its name. Their addresses look like any
     *  home one, so they are remembered: with that app off, too, such a TV isn't looked for at home. */
    private static final java.util.Map<String, String> SEEN = new java.util.concurrent.ConcurrentHashMap<>();
    private static final String PREFS = "networks";

    static void init(Context c) {
        if (!SEEN.isEmpty()) return;
        for (java.util.Map.Entry<String, ?> e : c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getAll().entrySet())
            SEEN.put(e.getKey(), String.valueOf(e.getValue()));
    }

    /** The TV has answered: which network was that? Blocking. */
    static void learn(Context c, String host) {
        if (host == null || !Lan.neighbour(host)) return;
        boolean cgnat = tailnetAddress(host);
        Net n = cgnat ? Net.TAILSCALE.installed(c) || !Net.NETBIRD.installed(c) ? null : Net.NETBIRD    // both use 100.64/10
                : Net.ZEROTIER.installed(c) ? Net.ZEROTIER : Net.NETBIRD.installed(c) ? Net.NETBIRD : null;
        if (n == null || n.title.equals(SEEN.put(host, n.title))) return;
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(host, n.title).apply();
    }

    /** The network this TV is reached through. */
    static String name(String host) {
        String s = host == null ? null : SEEN.get(host);
        return s == null ? Net.TAILSCALE.title : s;
    }

    /** Reached through one of these networks, not at home. No lookup. */
    static boolean isTailnetHost(String h) { return h != null && SEEN.containsKey(h) || tailnetAddress(h); }

    /** 100.64.0.0/10 (Tailscale's CGNAT range) or a MagicDNS name. Pure string check, no lookup. */
    private static boolean tailnetAddress(String h) {
        if (h == null) return false;
        String s = h.toLowerCase(Locale.ROOT);
        if (s.endsWith(".ts.net")) return true;
        String[] p = s.split("\\.", -1);
        if (p.length != 4) return false;
        try {
            int a = Integer.parseInt(p[0]), b = Integer.parseInt(p[1]);
            return a == 100 && b >= 64 && b <= 127;
        } catch (NumberFormatException e) { return false; }
    }

    /** True when packets to the host leave through the tailnet (the phone's source address is a
     *  100.64/10 one). Also true for a home TV reached through a subnet router. Blocking. */
    static boolean routedViaTailnet(String host) {
        try (DatagramSocket d = Lan.udp(host)) {   // UDP "connect" sends nothing; it only picks the route
            d.connect(InetAddress.getByName(host), 6466);
            InetAddress a = d.getLocalAddress();
            return a instanceof Inet4Address && tailnetAddress(a.getHostAddress());
        } catch (Exception e) { return false; }
    }

    /** Milliseconds a TCP connect to host:port takes, or -1 when it fails. Blocking. */
    static long connectMs(String host, int port, int timeoutMs) {
        try { return TalkBack.connectMs(Lan.socket(host), host, port, timeoutMs); }
        catch (java.io.IOException e) { return -1; }
    }

    /** A port no real device listens on: when it "answers", something on the way (a VPN in TUN
     *  mode, a proxy) accepts every connection itself. Blocking. */
    static boolean fakesConnects(String host) {
        return !isTailnetHost(host) && !Lan.sure(host) && connectMs(host, 1, 600) >= 0;
    }

    /** No VPN on the way answers for the addresses of this network: a neighbour's port 1 says so. Blocking. */
    static boolean honest(String own) {
        return !fakesConnects(own.substring(0, own.lastIndexOf('.') + 1) + (own.endsWith(".1") ? 2 : 1));
    }

    /** Like connectMs, but counts only when the device itself answers in the port's own protocol
     *  within 2 s (TalkBack). Behind a VPN that accepts every connection, a connect alone proves
     *  nothing: an off TV says nothing. */
    static long talksBackMs(String host, int port, int timeoutMs) {
        try { return TalkBack.ms(Lan.socket(host), host, port, timeoutMs, 2000); }
        catch (java.io.IOException e) { return -1; }
    }
}
