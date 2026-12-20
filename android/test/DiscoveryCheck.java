// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.HashSet;
import java.util.Set;

/** JVM self-check of which card each address gets from its Cast services (CastBook.java):
 *    cd android && javac -d build/check src/app/fling/CastBook.java test/DiscoveryCheck.java \
 *      && java -ea -cp build/check app.fling.DiscoveryCheck */
public final class DiscoveryCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS DiscoveryCheck " + DiscoveryCheck.checks + " " + DiscoveryCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static CastBook<String> book() { return new CastBook<>(String::equals); }

    public static void main(String[] a) {
        String ip = "192.0.2.5";
        // a speaker and the group that answers at its address
        CastBook<String> b = book();
        check("the speaker shows", b.found("Kitchen-1", ip, true, "Kitchen speaker"));
        check("its group does not take the card", !b.found("Group-1", ip, false, "Downstairs group"));
        check("the speaker's name stays", "Kitchen speaker".equals(b.at(ip)));
        check("the speaker goes, the group stays: the card changes", b.lost("Kitchen-1"));
        check("… to the group's name", "Downstairs group".equals(b.at(ip)));
        check("the group goes too: no card", b.lost("Group-1") && b.at(ip) == null);
        check("a service never seen: nothing", !b.lost("Nobody"));

        // the group first, then the speaker: the speaker wins; the group ends: the speaker stays
        b = book();
        check("a group alone shows", b.found("Group-1", ip, false, "Downstairs group"));
        check("the speaker takes its own address", b.found("Kitchen-1", ip, true, "Kitchen speaker") && "Kitchen speaker".equals(b.at(ip)));
        check("the group ends: nothing changes", !b.lost("Group-1") && "Kitchen speaker".equals(b.at(ip)));

        // the same answer again changes nothing; a new name does
        check("same answer: no change", !b.found("Kitchen-1", ip, true, "Kitchen speaker"));
        check("renamed: a change", b.found("Kitchen-1", ip, true, "Cook's speaker") && "Cook's speaker".equals(b.at(ip)));

        // a TV that got a new address; a group left behind at the old one gets that card
        b = book();
        b.found("TV-1", "192.0.2.7", true, "TV");
        check("the TV moves", b.found("TV-1", "192.0.2.8", true, "TV"));
        check("the old address is empty", b.at("192.0.2.7") == null && "TV".equals(b.at("192.0.2.8")));
        b.found("TV-1", "192.0.2.7", true, "TV");
        b.found("Group-2", "192.0.2.7", false, "All rooms");
        check("moving away with a group left behind", b.found("TV-1", "192.0.2.9", true, "TV") && "All rooms".equals(b.at("192.0.2.7")));

        // the end of a search: what wasn't seen again goes, the group's card follows
        b = book();
        b.found("Kitchen-1", ip, true, "Kitchen speaker");
        b.found("Group-1", ip, false, "Downstairs group");
        b.found("TV-1", "192.0.2.7", true, "TV");
        Set<String> seen = new HashSet<>();
        seen.add("Group-1"); seen.add("TV-1");
        check("sweep: the speaker went", b.sweep(seen) && "Downstairs group".equals(b.at(ip)));
        check("sweep again: nothing", !b.sweep(seen));
        check("two cards", b.cards().size() == 2);

        System.out.println(failures == 0 ? "DiscoveryCheck: all " + checks + " checks passed" : "DiscoveryCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
