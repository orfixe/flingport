// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** JVM self-check of the d-pad ring's quarters (DpadQuarter.java):
 *    cd android && javac -d build/check src/app/fling/DpadQuarter.java test/DpadQuarterCheck.java \
 *      && java -ea -cp build/check app.fling.DpadQuarterCheck */
public final class DpadQuarterCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS DpadQuarterCheck " + DpadQuarterCheck.checks + " " + DpadQuarterCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static int atDeg(double deg, float r, float inner) {
        double t = Math.toRadians(deg);
        return DpadQuarter.at((float) (r * Math.cos(t)), (float) (r * Math.sin(t)), inner);
    }

    public static void main(String[] a) {
        check("straight up", DpadQuarter.at(0, -50, 20) == DpadQuarter.UP);
        check("straight down", DpadQuarter.at(0, 50, 20) == DpadQuarter.DOWN);
        check("straight left", DpadQuarter.at(-50, 0, 20) == DpadQuarter.LEFT);
        check("straight right", DpadQuarter.at(50, 0, 20) == DpadQuarter.RIGHT);
        check("inside OK: none", DpadQuarter.at(0, -19, 20) == -1 && DpadQuarter.at(0, 0, 20) == -1);
        check("OK's edge is the arrow's", DpadQuarter.at(0, -20, 20) == DpadQuarter.UP);
        int[][] cases = {{-80, 0}, {-100, 0}, {-125, 0}, {-55, 0}, {-35, 1}, {35, 1}, {55, 2}, {125, 2}, {145, 3}, {-145, 3}, {170, 3}};
        for (int[] c : cases) check("at " + c[0] + "°", atDeg(c[0], 60, 20) == c[1]);
        int[] n = new int[4];
        for (int i = 0; i < 360; i++) {
            int q = atDeg(i + 0.5, 50, 10);
            if (q >= 0) n[q]++;
        }
        check("each quarter is 90°", n[0] == 90 && n[1] == 90 && n[2] == 90 && n[3] == 90);
        for (int q = 0; q < 4; q++) check("quarter " + q + " holds its own axis", atDeg(DpadQuarter.ANGLE[q], 60, 20) == q);

        check("round: the rim is in", DpadQuarter.inside("round", 0, -70, 70));
        check("round: the corner is out", !DpadQuarter.inside("round", 60, -60, 70));
        check("square: the corner is in", DpadQuarter.inside("square", 68, -68, 70));
        check("squircle: between", DpadQuarter.inside("squircle", 55, -55, 70) && !DpadQuarter.inside("squircle", 68, -68, 70));
        check("past the rim is out", !DpadQuarter.inside("square", 71, 0, 70) && !DpadQuarter.inside("squircle", 0, 71, 70));
        check("no ring, nothing in", !DpadQuarter.inside("round", 0, 0, 0));

        check("square OK: its corner is OK's", DpadQuarter.at("square", 33, 33, 39) == -1 && DpadQuarter.at("square", -33, 33, 39) == -1);
        check("squircle OK: its corner is OK's", DpadQuarter.at("squircle", 31, 31, 39) == -1);
        check("round OK: the same point is an arrow", DpadQuarter.at("round", 33, 34, 39) == DpadQuarter.DOWN);
        check("square OK: past its side is the arrow", DpadQuarter.at("square", 41, 0, 39) == DpadQuarter.RIGHT
                && DpadQuarter.at("square", 0, -41, 39) == DpadQuarter.UP);
        check("rim: round", Math.abs(DpadQuarter.rim("round", 37, 70) - 70) < 1e-4);
        check("rim: square side", Math.abs(DpadQuarter.rim("square", 20, 70) - 70 / Math.cos(Math.toRadians(20))) < 1e-3);
        check("rim: square corner", Math.abs(DpadQuarter.rim("square", 45, 70) - (Math.hypot(50.4, 50.4) + 19.6)) < 1e-3);
        check("rim: squircle axis and diagonal", Math.abs(DpadQuarter.rim("squircle", 90, 70) - 70) < 1e-3
                && Math.abs(DpadQuarter.rim("squircle", 45, 70) - 70 / Math.pow(0.5, 0.25)) < 1e-3);

        System.out.println(failures == 0 ? "DpadQuarterCheck: all " + checks + " checks passed" : "DpadQuarterCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
