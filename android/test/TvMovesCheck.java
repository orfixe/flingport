// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.Map;

/** JVM self-check of following an ADB-only TV to a new address (TvMoves.java):
 *    cd android && javac -d build/check src/app/fling/TvMoves.java test/TvMovesCheck.java \
 *      && java -ea -cp build/check app.fling.TvMovesCheck */
public final class TvMovesCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TvMovesCheck " + TvMovesCheck.checks + " " + TvMovesCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        // what the TV says over ADB
        TvMoves.Ident tv = TvMoves.ident("R58N1234ABC\n__MAC__\nA4:30:7A:11:22:33\n");
        check("serial read", tv != null && "R58N1234ABC".equals(tv.serial));
        check("MAC read in lower case", tv != null && tv.macs.contains("a4:30:7a:11:22:33") && tv.macs.size() == 1);
        TvMoves.Ident both = TvMoves.ident("\r\n__MAC__\r\na4:30:7a:11:22:33\r\n00:e0:4c:68:00:01\r\n");
        check("no serial, two MACs", both != null && both.serial == null && both.macs.size() == 2);
        check("a shared junk serial is no serial", TvMoves.ident("0123456789ABCDEF\n__MAC__\n") == null);
        String one = "R58N1234ABC\n__MAC__\na4:30:7a:11:22:33\n", other = "R58N9999XYZ\n__MAC__\na4:30:7a:44:55:66\n", macs = "\n__MAC__\na4:30:7a:44:55:66\na4:30:7a:11:22:33\n";
        check("another TV at the same address is another", !TvMoves.who(one, "192.0.2.5").equals(TvMoves.who(other, "192.0.2.5")));
        check("the same TV at another address is the same", TvMoves.who(one, "192.0.2.5").equals(TvMoves.who(one, "192.0.2.6")));
        check("by its network card, in any order", TvMoves.who(macs, "192.0.2.5").equals("a4:30:7a:11:22:33"));
        check("one that says nothing: its address", TvMoves.who("", "192.0.2.5").equals("192.0.2.5") && TvMoves.who(null, "192.0.2.5").equals("192.0.2.5"));
        check("unknown is no serial", TvMoves.ident("unknown\n__MAC__\n02:00:00:00:00:00\n") == null);
        check("the placeholder MAC is not a MAC", TvMoves.mac("02:00:00:00:00:00") == null);
        check("zeros are not a MAC", TvMoves.mac("00:00:00:00:00:00") == null);
        check("dashes are taken", "aa:bb:cc:dd:ee:ff".equals(TvMoves.mac("AA-BB-CC-DD-EE-FF")));
        check("nothing at all", TvMoves.ident("") == null && TvMoves.ident(null) == null);
        check("a shell error is not a serial", TvMoves.serial("/system/bin/sh: getprop: not found") == null);

        // the same TV
        check("same serial", tv.same(TvMoves.ident("R58N1234ABC\n__MAC__\n")));
        check("a MAC in common", both.same(tv));
        check("another TV", !tv.same(TvMoves.ident("OTHER999\n__MAC__\n11:22:33:44:55:66\n")));
        check("nothing known is never the same", !tv.same(null));

        // kept in the settings
        TvMoves.Ident back = TvMoves.Ident.unpack(tv.pack());
        check("pack and unpack", back != null && tv.serial.equals(back.serial) && back.macs.equals(tv.macs));
        check("unpack of nothing", TvMoves.Ident.unpack(null) == null && TvMoves.Ident.unpack("|") == null && TvMoves.Ident.unpack("x") == null);

        // the neighbour tables
        String arp = "IP address       HW type     Flags       HW address            Mask     Device\n"
                + "192.168.1.1      0x1         0x2         10:20:30:40:50:60     *        wlan0\n"
                + "192.168.1.77     0x1         0x2         a4:30:7a:11:22:33     *        wlan0\n"
                + "192.168.1.50     0x1         0x0         00:00:00:00:00:00     *        wlan0\n";
        Map<String, String> t = TvMoves.arp(arp);
        check("arp: complete entries", t.size() == 2 && "a4:30:7a:11:22:33".equals(t.get("192.168.1.77")));
        check("moved: found at the new address", "192.168.1.77".equals(TvMoves.byMac(t, tv, "192.168.1.50")));
        check("still at its address: nothing to do", TvMoves.byMac(t, tv, "192.168.1.77") == null);
        check("not in the table", TvMoves.byMac(t, TvMoves.ident("X1\n__MAC__\n11:22:33:44:55:66\n"), "192.168.1.50") == null);
        check("no MAC known", TvMoves.byMac(t, TvMoves.ident("R58N1234ABC\n__MAC__\n"), "192.168.1.50") == null);

        String neigh = "192.168.1.77 dev wlan0 lladdr a4:30:7a:11:22:33 REACHABLE\n"
                + "192.168.1.9 dev wlan0  FAILED\n"
                + "192.168.1.8 dev wlan0 lladdr 11:22:33:44:55:66 FAILED\n"      // where the TV was: it answers there no more
                + "fe80::1 dev wlan0 lladdr 10:20:30:40:50:60 router STALE\n"
                + "192.168.1.1 dev wlan0 lladdr 10:20:30:40:50:60 router STALE\n";
        Map<String, String> n = TvMoves.neigh(neigh);
        check("ip neigh: IPv4 with an address", n.size() == 2 && n.containsKey("192.168.1.77") && n.containsKey("192.168.1.1"));
        check("ipv4", TvMoves.ipv4("10.0.0.1") && !TvMoves.ipv4("256.1.1.1") && !TvMoves.ipv4("1.2.3") && !TvMoves.ipv4("ir:3"));

        System.out.println(failures == 0 ? "TvMovesCheck: all " + checks + " checks passed" : "TvMovesCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
