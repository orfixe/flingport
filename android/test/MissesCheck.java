// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of "two failed checks in a row" (Misses.java):
 *    cd android && javac -d build/check src/app/fling/Misses.java test/MissesCheck.java \
 *      && java -ea -cp build/check app.fling.MissesCheck */
public final class MissesCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS MissesCheck " + MissesCheck.checks + " " + MissesCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        Misses m = new Misses();
        check("the first failed check is silent", !m.miss());
        check("the second in a row shows", m.miss());
        check("and it stays shown", m.miss() && m.miss());
        m.clear();
        check("an answer starts the count again", !m.miss());
        m.clear();
        check("fail, answer, fail: still silent", !m.miss());
        check("then one more shows", m.miss());
        Misses other = new Misses();
        check("each TV has its own count", !other.miss());
        System.out.println(failures == 0 ? "MissesCheck: all " + checks + " checks passed" : "MissesCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
