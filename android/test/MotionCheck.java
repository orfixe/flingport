// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of the "Animations" setting (MotionRule.java), no phone needed:
 *    cd android && javac -d build/check src/app/fling/MotionRule.java test/MotionCheck.java \
 *      && java -ea -cp build/check app.fling.MotionCheck */
public final class MotionCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS MotionCheck " + MotionCheck.checks + " " + MotionCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) {
        // the setting against the system's scale
        eq("system, on", MotionRule.scale("system", 1f), 1f);
        eq("system, half", MotionRule.scale("system", 0.5f), 0.5f);
        eq("system, off", MotionRule.scale("system", 0f), 0f);
        eq("always, on", MotionRule.scale("on", 1f), 1f);
        eq("always, slow", MotionRule.scale("on", 5f), 5f);
        eq("always, off", MotionRule.scale("on", 0f), 1f);
        eq("off, on", MotionRule.scale("off", 1f), 0f);
        eq("off, off", MotionRule.scale("off", 0f), 0f);
        eq("nothing saved", MotionRule.scale("", 0f), 0f);
        eq("nothing saved (null)", MotionRule.scale(null, 1f), 1f);
        eq("a broken scale", MotionRule.scale("system", Float.NaN), 0f);
        eq("a broken scale, always", MotionRule.scale("on", -1f), 1f);

        // a run's progress
        eq("off: there at once", MotionRule.at(0, 120, 260, 0f), 1f);
        eq("waits", MotionRule.at(100, 120, 260, 1f), 0f);
        eq("half way", MotionRule.at(250, 120, 260, 1f), 0.5f);
        eq("never past the end", MotionRule.at(9999, 120, 260, 1f), 1f);
        eq("twice as slow, the wait too", MotionRule.at(500, 120, 260, 2f), 0.5f);
        eq("no duration", MotionRule.at(0, 0, 0, 1f), 1f);

        // the still mark goes round
        eq("lit", MotionRule.lit(0), 0);
        eq("lit next", MotionRule.lit(600), 1);
        eq("lit last", MotionRule.lit(1799), 2);
        eq("lit again", MotionRule.lit(1800), 0);
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void eq(String what, float got, float want) {
        checks++;
        if (Math.abs(got - want) > 1e-4) { failures++; System.out.println("FAIL " + what + ": " + got + ", want " + want); }
    }
}
