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
        long first = other.beginProbe(1000);
        long latest = other.beginProbe(1000);
        check("a later check supersedes the first", !other.current(first) && other.current(latest));
        check("a retry on the same network keeps the first miss", other.miss());
        other.resetNetwork();
        check("pause or network change invalidates pending checks", !other.current(latest));
        check("a miss on the new route starts a fresh count", !other.miss());
        check("resume cannot revive a stale result", other.current(other.beginProbe(2000)) && !other.current(latest));
        check("a check under way is left to finish", other.asking(2000) && other.asking(11000));
        check("one that never came back does not block the next", !other.asking(2000 + Misses.PROBE_LIMIT_MS));
        other.ended();
        check("an answered check is over", !other.asking(2001));
        other.beginProbe(3000);
        other.resetNetwork();
        check("a new network does not wait for the old check", !other.asking(3001));
        System.out.println(failures == 0 ? "MissesCheck: all " + checks + " checks passed" : "MissesCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
