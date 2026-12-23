// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of where films are left and taken up again (Resume.java), no phone needed; see run-checks.sh. */
public final class ResumeCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS ResumeCheck " + ResumeCheck.checks + " " + ResumeCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) {
        Resume r = new Resume(null);
        check("nothing kept", r.at("a") == 0 && r.at(null) == 0 && r.toString().isEmpty());
        check("a film", r.seen("a", 2530.7, 7200) && r.at("a") == 2530);
        check("the same second again", !r.seen("a", 2530.9, 7200));
        check("a clip is not kept", !r.seen("b", 100, 599) && r.at("b") == 0);
        check("round trip", new Resume(r.toString()).at("a") == 2530);
        check("just started: forgotten", r.seen("a", 5, 7200) && r.at("a") == 0);
        r.seen("a", 7000, 7200);
        check("to the end: forgotten", r.seen("a", 7175, 7200) && r.at("a") == 0 && r.toString().isEmpty());
        check("a stream without a length", !r.seen("a", 50, 0) && !r.seen("a", 50, Double.NaN) && !r.seen("a", Double.NaN, 7200) && !r.seen("a", 50, Double.POSITIVE_INFINITY));
        check("no key", !r.seen(null, 100, 7200));
        for (int i = 0; i < Resume.KEEP; i++) r.seen("k" + i, 100 + i, 7200);
        r.seen("k0", 500, 7200);                                   // watched again: the newest now
        r.seen("new", 900, 7200);
        check("the oldest goes", r.at("k1") == 0 && r.at("k0") == 500 && r.at("k2") == 102 && r.at("new") == 900);
        Resume d = new Resume("a,100,7200;broken;b,x,1;,1,2;c,200,7200");
        check("a damaged line", d.at("a") == 100 && d.at("c") == 200 && d.at("b") == 0);
        check("a clock", Resume.clock(2530).equals("42:10") && Resume.clock(3723).equals("1:02:03") && Resume.clock(65).equals("1:05"));
        if (failures > 0) { System.out.println(failures + " check(s) FAILED"); System.exit(1); }
        System.out.println("ResumeCheck: all checks passed");
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }
}
