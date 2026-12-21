// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Arrays;

/** JVM self-check of the player card's look (CardLook.java), no phone needed; see run-checks.sh. */
public final class CardLookCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS CardLookCheck " + CardLookCheck.checks + " " + CardLookCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) {
        CardLook l = new CardLook();
        check("untouched", l.plain() && CardLook.parse(null).plain() && CardLook.parse(l.toString()).plain());
        check("one video", Arrays.equals(l.now(false, false), new String[]{"back30", "fwd30", "close", "none"}));
        check("a queue", Arrays.equals(l.now(true, false), new String[]{"prev", "next", "back30", "fwd30"}));
        check("the older notification ends the casting", Arrays.equals(l.now(true, true), new String[]{"prev", "next", "stop", "none"}));

        l.color = "#12ab9f";
        l.slots[CardLook.LEFT] = CardLook.slot("k", "26", "Вкл; или: выкл 100%", "power");
        l.slots[CardLook.D] = CardLook.slot("a", "com.netflix.ninja", "Netflix", "tv");
        l.slots[CardLook.RIGHT] = CardLook.NONE;
        CardLook r = CardLook.parse(l.toString());
        check("round trip", r.toString().equals(l.toString()) && !r.plain());
        check("a name with ; and :", CardLook.key(r.slots[0]).label.equals("Вкл; или: выкл 100%"));
        check("the app", CardLook.key(r.slots[3]).value.equals("com.netflix.ninja"));
        check("own buttons stay in a queue", r.now(true, false)[0].equals(l.slots[0]) && r.now(true, false)[1].equals("none")
                && r.now(true, false)[2].equals("close"));

        for (String bad : new String[]{"", "v1", "v1;;;;;", "v1;c=<x>;k:0:x:star;k:26:x:nope;t:a:b:star;zzz", "v9;c=#12;a:..:x:star", "junk"})
            check("junk " + bad, CardLook.parse(bad).plain());
        for (CustomKeys.Choice[] g : CustomKeys.GROUPS)
            for (int i = 1; i < g.length; i++)
                check("catalogue " + g[i].label, CardLook.valid(CardLook.slot("k", "" + g[i].code, g[i].label, CardLook.iconFor(g[i].code))));
        if (failures > 0) System.exit(1);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }
}
