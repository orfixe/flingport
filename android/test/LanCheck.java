// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.net.InetAddress;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** JVM self-check of which connections go to the phone's own Wi-Fi past a VPN and which keep the
 *  ordinary route (LanRule.java; Lan.java does what it says):
 *    cd android && javac -d build/check src/app/fling/LanRule.java test/LanCheck.java \
 *      && java -ea -cp build/check app.fling.LanCheck */
public final class LanCheck {
    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static byte[] ip(String s) throws Exception { return InetAddress.getByName(s).getAddress(); }
    private static LanRule.Net net(String s, int bits) throws Exception { return new LanRule.Net(ip(s), bits); }

    /** What Lan.fetch does with the host of a URL: true = bound to the Wi-Fi. */
    private static boolean bound(String host, List<LanRule.Net> lan, List<LanRule.Net> vpn) {
        byte[] a = LanRule.v4(host);
        return a != null && LanRule.own(a, lan, vpn);
    }

    /** What Lan.why asks about the TV's address. */
    private static int why(String host, List<LanRule.Net> lan, List<LanRule.Net> vpn, boolean blocked) {
        return LanRule.whySilent(LanRule.v4(host), lan, vpn, blocked);
    }

    public static void main(String[] args) throws Exception {
        // ---- an address as text: no lookup, nothing but a.b.c.d
        check("a plain address", Arrays.equals(LanRule.v4("192.168.50.30"), new byte[]{(byte) 192, (byte) 168, 50, 30}));
        check("the edges", Arrays.equals(LanRule.v4("0.0.0.0"), new byte[4])
                && Arrays.equals(LanRule.v4("255.255.255.255"), new byte[]{-1, -1, -1, -1}));
        check("the same bytes as Java's own reading", Arrays.equals(LanRule.v4("10.0.3.77"), ip("10.0.3.77")));
        for (String no : new String[]{null, "", "tv.local", "img.youtube.com", "192.168.50", "192.168.50.1.2", "192.168.50.256",
                "192.168.50.", ".168.50.1", "192.168..1", "192.168.50.1 ", "192.168.50.-1", "192.168.50.+1", "1921.168.50.1",
                "0x7f.0.0.1", "[::1]", "::1", "fe80::1", "192.168.50.1:8080", "１９２.168.50.1"})
            check("not an address: " + no, LanRule.v4(no) == null);

        // ---- the phone at home on 192.168.50.x, with and without a VPN
        List<LanRule.Net> lan = Arrays.asList(net("fe80::1", 64), net("192.168.50.20", 24)), none = Collections.emptyList();
        List<LanRule.Net> full = Arrays.asList(net("0.0.0.0", 0), net("::", 0));
        check("a TV at home, no VPN", bound("192.168.50.30", lan, none));
        check("a TV at home, a VPN that takes everything", bound("192.168.50.30", lan, full));
        check("a home server's cover", bound("192.168.50.50", lan, full));
        check("the phone's own address", bound("192.168.50.30", lan, full));
        check("another home network isn't this one", !bound("192.168.9.113", lan, full));
        check("the internet keeps its route", !bound("142.250.74.110", lan, full) && !bound("img.youtube.com", lan, full));
        check("the phone itself", !bound("127.0.0.1", lan, full) && !bound("localhost", lan, full));
        check("a proxy's made-up address", !bound("198.18.0.5", lan, full));
        check("Tailscale", !bound("100.100.1.2", lan, full) && !bound("100.100.1.2", Arrays.asList(net("100.64.0.3", 10)), none));
        check("a name in the tailnet", !bound("tv.tail1234.ts.net", lan, full));
        check("a ZeroTier or NetBird neighbour", !bound("10.147.17.9", lan, Arrays.asList(net("10.147.17.0", 24))));
        check("a VPN that leads home itself keeps the connection", !bound("192.168.50.30", lan, Arrays.asList(net("192.168.50.0", 24)))
                && !bound("192.168.50.30", lan, Arrays.asList(net("192.168.0.0", 16))));
        check("mobile data only: nothing to bind to", !bound("192.168.50.30", none, none) && !bound("192.168.50.30", none, full));
        check("an IPv6-only Wi-Fi", !bound("192.168.50.30", Arrays.asList(net("fe80::1", 64)), none));
        check("a 10.x home with the wide mask", bound("10.0.0.50", Arrays.asList(net("10.0.0.20", 8)), full));

        // ---- why a TV that doesn't answer is silent
        check("the same network: it is the TV", why("192.168.50.30", lan, none, false) == LanRule.OFF);
        check("a VPN that takes everything but lets the home through", why("192.168.50.30", lan, full, false) == LanRule.OFF);
        check("a VPN that lets nothing past it", why("192.168.50.30", lan, full, true) == LanRule.VPN_OR_OFF);
        check("a VPN that names the home network", why("192.168.50.30", lan, Arrays.asList(net("192.168.0.0", 16)), false) == LanRule.VPN_OR_OFF);
        check("no Wi-Fi", why("192.168.50.30", none, none, false) == LanRule.NO_NETWORK && why("192.168.50.30", none, full, false) == LanRule.NO_NETWORK);
        check("a Wi-Fi without IPv4 is none", why("192.168.50.30", Arrays.asList(net("fe80::1", 64)), none, false) == LanRule.NO_NETWORK);
        check("another network", why("192.168.9.113", lan, none, false) == LanRule.OTHER_NETWORK && why("192.168.9.113", lan, full, true) == LanRule.OTHER_NETWORK);
        check("a TV reached through a VPN from elsewhere: can't tell",
                why("192.168.9.113", lan, Arrays.asList(net("192.168.9.0", 24)), false) == LanRule.CANT_TELL
                && why("192.168.9.113", none, Arrays.asList(net("192.168.9.0", 24)), false) == LanRule.CANT_TELL);
        check("a tailnet address or a name: can't tell", why("100.100.1.2", lan, none, false) == LanRule.CANT_TELL
                && why("tv.local", lan, none, false) == LanRule.CANT_TELL && why(null, lan, none, false) == LanRule.CANT_TELL);
        // 172.16.0.0/12 ends at 172.31: a VPN that names that home keeps it too, and 172.32 is the internet's
        List<LanRule.Net> home172 = Arrays.asList(net("172.31.5.20", 24));
        check("the last network of 172.16/12", bound("172.31.5.7", home172, full)
                && !bound("172.31.5.7", home172, Arrays.asList(net("172.31.5.0", 24))));
        check("one address of a VPN has no neighbours", !LanRule.neighbour(ip("10.9.0.2"), Arrays.asList(net("10.9.0.2", 32)), lan));

        // ---- a refused bind
        check("EPERM is the VPN", LanRule.vpnRefuses(1));
        for (int errno : new int[]{0, 2, 13, 19, 22, 64, 100, 101, 110, 113})          // ENOENT, EACCES, ENODEV, EINVAL, ENONET, ENETDOWN, ENETUNREACH…
            check("errno " + errno + " is not", !LanRule.vpnRefuses(errno));

        System.out.println("CHECKS LanCheck " + checks + " " + failures);
        System.exit(failures == 0 ? 0 : 1);
    }
}
