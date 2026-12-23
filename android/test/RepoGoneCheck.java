// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of "the project's page is gone" (RepoGone.java):
 *    cd android && javac -d build/check flavors/github/java/app/fling/RepoGone.java test/RepoGoneCheck.java \
 *      && java -ea -cp build/check app.fling.RepoGoneCheck */
public final class RepoGoneCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS RepoGoneCheck " + RepoGoneCheck.checks + " " + RepoGoneCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        long day = 24L * 60 * 60 * 1000, t = 1000 * day;
        long s = RepoGone.next(0, t, false);
        check("the first time is only remembered", s == t);
        check("still quiet the next day", RepoGone.next(s, t + day, false) == t);
        check("said after three days", RepoGone.next(s, t + 3 * day, false) == RepoGone.SAID);
        check("and never again by itself", RepoGone.next(RepoGone.SAID, t + 90 * day, false) == RepoGone.SAID);
        check("asked by hand: counts as said", RepoGone.next(0, t, true) == RepoGone.SAID);
        check("the clock was set back: counted afresh", RepoGone.next(t, t - day, false) == t - day);
        if (failures != 0) System.exit(1);
    }
}
