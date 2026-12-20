// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of the "add by address" field (HostInput.java):
 *    cd android && javac -d build/check src/app/fling/HostInput.java test/HostInputCheck.java \
 *      && java -ea -cp build/check app.fling.HostInputCheck */
public final class HostInputCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS HostInputCheck " + HostInputCheck.checks + " " + HostInputCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static void host(String in, String want) {
        HostInput.Result r = HostInput.parse(in);
        check("'" + in + "' → " + want + " (got " + r.host + " / " + r.error + ")", r.ok() && want.equals(r.host));
    }

    private static void error(String in, String want) {
        HostInput.Result r = HostInput.parse(in);
        check("'" + in + "' refused: " + want + " (got " + r.host + " / " + r.error + ")", !r.ok() && want.equals(r.error));
    }

    public static void main(String[] a) {
        host("192.168.1.50", "192.168.1.50");
        host("  192.168.1.50  ", "192.168.1.50");
        host("192,168,1,50", "192.168.1.50");                    // a numeric keypad's comma
        host("192. 168 .1 .50", "192.168.1.50");
        host("192.168.001.050", "192.168.1.50");                 // decimal, the same as discovery's
        host("10.0.0.0", "10.0.0.0");
        host("192.168.1.50.", "192.168.1.50");
        host("http://192.168.1.50:8008/ssdp/device-desc.xml", "192.168.1.50");
        host("192.168.1.50:5555", "192.168.1.50");
        host("100.101.102.103", "100.101.102.103");              // tailnet
        host("TV.tail1234.ts.net", "tv.tail1234.ts.net");
        host("tv.tail1234.ts.net.", "tv.tail1234.ts.net");
        host("living-room", "living-room");

        error("", HostInput.NOT_ADDRESS);
        error("   ", HostInput.NOT_ADDRESS);
        error(null, HostInput.NOT_ADDRESS);
        error("192.168.1", HostInput.BAD_IPV4);
        error("192.168.1.50.7", HostInput.BAD_IPV4);
        error("192.168.1.256", HostInput.BAD_IPV4);
        error("192.168..50", HostInput.BAD_IPV4);
        error("192.168.1.2550", HostInput.BAD_IPV4);
        error("0.0.0.0", HostInput.ZERO);
        error("127.0.0.1", HostInput.LOOPBACK);
        error("127.1.2.3", HostInput.LOOPBACK);
        error("224.0.0.251", HostInput.MULTICAST);
        error("239.255.255.250", HostInput.MULTICAST);
        error("255.255.255.255", HostInput.RESERVED);
        error("240.1.1.1", HostInput.RESERVED);
        error("тв.дом", HostInput.NOT_ADDRESS);
        error("-tv", HostInput.NOT_ADDRESS);
        error("a_b", HostInput.NOT_ADDRESS);

        System.out.println(failures == 0 ? "HostInputCheck: all " + checks + " checks passed" : "HostInputCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
