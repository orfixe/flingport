// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of LIVE host safety after pause (LiveSelection.java):
 *    cd android && javac -d build/check src/app/fling/LiveSelection.java test/LiveSelectionCheck.java \\
 *      && java -ea -cp build/check app.fling.LiveSelectionCheck */
public final class LiveSelectionCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println(
                "CHECKS LiveSelectionCheck " + LiveSelectionCheck.checks + " " + LiveSelectionCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        check("same host: keep", LiveSelection.afterPause("10.0.0.5", "10.0.0.5", false) == LiveSelection.KEEP);
        check("cleared: stop", LiveSelection.afterPause("10.0.0.5", null, false) == LiveSelection.CLEARED);
        check("empty chosen: stop", LiveSelection.afterPause("10.0.0.5", "", false) == LiveSelection.CLEARED);
        check("other TV: stop", LiveSelection.afterPause("10.0.0.5", "10.0.0.6", false) == LiveSelection.CHANGED);
        check("switched to IR: stop", LiveSelection.afterPause("10.0.0.5", "ir:1", false) == LiveSelection.CHANGED);
        check("demo keeps even if prefs cleared", LiveSelection.afterPause("192.0.2.20", null, true) == LiveSelection.KEEP);
        check("demo keeps even if prefs other TV", LiveSelection.afterPause("192.0.2.20", "10.0.0.5", true) == LiveSelection.KEEP);
        check("first launch match: keep", LiveSelection.afterPause("10.0.0.5", "10.0.0.5", false) == LiveSelection.KEEP);
        check("IR unsuitable", LiveSelection.unsuitableForLive("ir:abc"));
        check("empty unsuitable", LiveSelection.unsuitableForLive(null) && LiveSelection.unsuitableForLive(""));
        check("network TV suitable", !LiveSelection.unsuitableForLive("10.0.0.5"));
    }
}
