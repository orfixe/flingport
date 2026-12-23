// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.List;

/** Which addresses are reached over the phone's own Wi‑Fi or cable, past a VPN (Lan does it).
 *  Plain Java: test/TvFinderCheck.java and test/LanCheck.java check it. */
final class LanRule {
    private LanRule() {}

    /** An address with its prefix length: a network of the phone, or a VPN's route. */
    static final class Net {
        final byte[] addr;
        final int bits;
        Net(byte[] addr, int bits) { this.addr = addr; this.bits = bits; }

        boolean has(byte[] ip) {
            if (ip.length != addr.length) return false;
            for (int i = 0; i < bits; i++)
                if (((addr[i / 8] ^ ip[i / 8]) >> (7 - i % 8) & 1) != 0) return false;
            return true;
        }
    }

    /** Where a wake-up packet for the TV at `ip` goes: its network's broadcast address (from the phone's
     *  mask, else as in a /24), then 255.255.255.255, which a VPN may take for itself. */
    static List<byte[]> broadcasts(byte[] ip, List<Net> lan) {
        List<byte[]> out = new ArrayList<>();
        byte[] all = {-1, -1, -1, -1};
        if (ip.length == 4) {
            int bits = 24;
            for (Net n : lan) if (n.addr.length == 4 && n.bits > 0 && n.bits < 31 && n.has(ip)) bits = n.bits;
            for (int b : bits == 24 ? new int[]{24} : new int[]{bits, 24}) {
                byte[] to = ip.clone();
                for (int i = b; i < 32; i++) to[i / 8] |= (byte) (1 << (7 - i % 8));
                out.add(to);
            }
        }
        out.add(all);
        return out;
    }

    /** True when `ip` is a neighbour in the VPN's own network (a ZeroTier or NetBird device): not one of
     *  the phone's Wi‑Fi, and not merely somewhere the VPN has a route to. */
    static boolean neighbour(byte[] ip, List<Net> vpn, List<Net> lan) {
        for (Net n : lan) if (n.has(ip)) return false;
        for (Net n : vpn) if (n.addr.length == 4 && n.bits >= 8 && n.bits <= 30 && n.has(ip)) return true;
        return false;
    }

    /** 100.64.0.0/10: Tailscale, and NetBird too. */
    static boolean tailnet(byte[] ip) { return ip.length == 4 && ip[0] == 100 && (ip[1] & 0xC0) == 64; }

    /** 198.18.0.0/15: a proxy's made-up address, never a device at home. */
    static boolean madeUp(byte[] ip) { return ip.length == 4 && (ip[0] & 0xFF) == 198 && (ip[1] & 0xFE) == 18; }

    /** The four numbers of an address written as a.b.c.d, or null: a name, IPv6, anything else. Nothing is
     *  looked up, so this is safe anywhere. */
    static byte[] v4(String host) {
        if (host == null) return null;
        String[] p = host.split("\\.", -1);
        if (p.length != 4) return null;
        byte[] out = new byte[4];
        for (int i = 0; i < 4; i++) {
            String s = p[i];
            if (s.isEmpty() || s.length() > 3) return null;
            int v = 0;
            for (int k = 0; k < s.length(); k++) {
                char ch = s.charAt(k);
                if (ch < '0' || ch > '9') return null;
                v = v * 10 + (ch - '0');
            }
            if (v > 255) return null;
            out[i] = (byte) v;
        }
        return out;
    }

    /** Why Android refused to put a socket on the Wi‑Fi. EPERM (1 on Linux): a VPN is on that forbids
     *  apps to go past it, or "block connections without VPN" is set. Anything else: the network has
     *  just gone. The ordinary route is tried either way; only the first is worth telling the person. */
    static boolean vpnRefuses(int errno) { return errno == 1; }

    /** The prefix length of the home range this address is in (10/8, 172.16/12, 192.168/16); 0: none. */
    private static int homeBits(byte[] ip) {
        if (ip.length != 4) return 0;
        int a = ip[0] & 0xFF, b = ip[1] & 0xFF;
        return a == 10 ? 8 : a == 172 && b >= 16 && b < 32 ? 12 : a == 192 && b == 168 ? 16 : 0;
    }

    /** True when `ip` is in the phone's own network. Not when a VPN names that home network among
     *  its routes: that is the way home from elsewhere (a Tailscale subnet router, WireGuard). A
     *  VPN that takes everything names none. */
    static boolean own(byte[] ip, List<Net> lan, List<Net> vpnRoutes) {
        if (tailnet(ip) || taken(ip, vpnRoutes)) return false;
        for (Net n : lan) if (n.has(ip)) return true;
        return false;
    }

    /** A VPN names the home network this address is in among its routes: what goes there goes into the VPN. */
    private static boolean taken(byte[] ip, List<Net> vpnRoutes) {
        for (Net r : vpnRoutes) {
            int home = homeBits(r.addr);
            if (home > 0 && r.bits >= home && r.has(ip)) return true;
        }
        return false;
    }

    static final int CANT_TELL = 0, NO_NETWORK = 1, OTHER_NETWORK = 2, VPN_OR_OFF = 3, OFF = 4;

    /** What the phone's own networks say about a TV that doesn't answer (on the PC: fling_nettv.why_silent).
     *  OFF: the same network, and the check went out by the Wi‑Fi itself, so it is up to the TV. VPN_OR_OFF:
     *  the check never got there, a VPN has taken the home network in or lets nothing past it (`blocked`).
     *  The VPN alone is never named: that takes proof that the TV is there, and the phone has none (no
     *  neighbour table since Android 10, and what mDNS says may be remembered from before the TV went off).
     *  CANT_TELL: a name, a tailnet address, or a TV reached from elsewhere through a VPN. */
    static int whySilent(byte[] ip, List<Net> lan, List<Net> vpnRoutes, boolean blocked) {
        if (ip == null || ip.length != 4 || tailnet(ip)) return CANT_TELL;
        boolean home = false, same = false;
        for (Net n : lan) if (n.addr.length == 4) { home = true; same |= n.has(ip); }
        boolean vpn = taken(ip, vpnRoutes);
        if (!same) return vpn ? CANT_TELL : home ? OTHER_NETWORK : NO_NETWORK;
        return vpn || blocked ? VPN_OR_OFF : OFF;
    }
}
