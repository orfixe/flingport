// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of the video position (AppClocks.java), no phone needed. The numbers are those of a
 *  Google TV box with YouTube, as in desktop/tests/test_app_clocks.py:
 *    cd android && javac -d build/check src/app/fling/AppClocks.java test/AppClocksCheck.java \
 *      && java -ea -cp build/check app.fling.AppClocksCheck */
public final class AppClocksCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS AppClocksCheck " + AppClocksCheck.checks + " " + AppClocksCheck.failures)));
    }

    private static int failures, checks;
    private static final double LEN = 2079360, NO = Double.NaN;
    private static AppClocks c;

    private static double at(double pos, double upd, double now, double seen, double length, boolean playing) {
        return c.position("192.0.2.10", "com.google.android.youtube.tv", pos, upd, playing ? 1 : 0, now, length, playing, seen);
    }

    private static double at(double pos, double upd, double now, double seen) { return at(pos, upd, now, seen, LEN, true); }

    public static void main(String[] a) {
        c = new AppClocks();
        near("the TV's own clock", at(60000, 100000, 130000, 0), 90000, 0);
        near("moved", at(500000, 133000, 134000, 4000), 501000, 0);
        near("after a long time without a look", at(700000, 1134000, 1234000, 1104000), 800000, 0);

        c = new AppClocks();
        near("hours behind", at(68882, 85818858, 246525190, 0), NO, 0);
        near("the same report", at(68882, 85818858, 246526000, 800), NO, 0);
        near("paused", at(1602425, 87352397, 246526510, 1300, LEN, false), 1602425, 0);
        near("learnt", at(1603224, 87355017, 246528790, 3600), 1603224, 1500);
        near("goes on", at(1603224, 87355017, 246544110, 18900), 1603224 + 15320, 1500);
        near("a report nobody saw come", at(100000, 87955017, 247138790, 613600), 110000, 1500);
        near("the box slept again", at(100000, 87955017, 257138790, 10613600), NO, 0);
        near("new after the sleep, not seen", at(5000, 88000000, 258000000, 11500000), NO, 0);

        c = new AppClocks();
        near("without the length", at(68882, 85818858, 246525190, 0, 0, true), NO, 0);
    }

    private static void near(String what, double got, double want, double by) {
        checks++;
        if (Double.isNaN(want) ? Double.isNaN(got) : Math.abs(got - want) <= by) return;
        failures++;
        System.out.println("FAIL " + what + ": " + got + ", expected " + want);
    }
}
