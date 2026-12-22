// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of LIVE chip ping labels (LiveChip.java):
 *    cd android && javac -d build/check src/app/fling/LiveChip.java test/LiveChipCheck.java \
 *      && java -ea -cp build/check app.fling.LiveChipCheck */
public final class LiveChipCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println(
                "CHECKS LiveChipCheck " + LiveChipCheck.checks + " " + LiveChipCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        check("unknown", LiveChip.pingRu(-1).equals("пинг —"));
        check("sub-ms", LiveChip.pingRu(0).equals("пинг <1 мс"));
        check("one ms", LiveChip.pingRu(1).equals("пинг 1 мс"));
        check("tens", LiveChip.pingRu(42).equals("пинг 42 мс"));
        if (failures > 0) { System.out.println(failures + " check(s) FAILED"); System.exit(1); }
        System.out.println("LiveChipCheck: all checks passed");
    }
}