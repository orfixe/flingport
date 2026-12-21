// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** Which arrow of the d-pad ring a point is on: each arrow is a 90° quarter of the ring around OK,
 *  as on a TV remote (the desktop's ring_quarter). Plain Java, checked by test/DpadQuarterCheck. */
final class DpadQuarter {
    private DpadQuarter() {}

    /** Quarters clockwise from the top; their angles in degrees (0 = right, y grows down). */
    static final int UP = 0, RIGHT = 1, DOWN = 2, LEFT = 3;
    static final float[] ANGLE = {-90f, 0f, 90f, 180f};
    /** Degrees left blank on each side of a lit quarter (drawing only: the touch areas meet). */
    static final float GAP = 2.5f;

    /** The quarter that holds (dx, dy) from the centre, or -1 inside OK (closer than `inner`). */
    static int at(float dx, float dy, float inner) {
        if (dx * dx + dy * dy < inner * inner) return -1;
        if (Math.abs(dx) > Math.abs(dy)) return dx > 0 ? RIGHT : LEFT;
        return dy > 0 ? DOWN : UP;
    }

    /** The same for an OK key `okHalf` px each way in the keys' `shape`: a square or squircle OK
     *  reaches further on the diagonals than a circle, and a press on its corner is OK's. */
    static int at(String shape, float dx, float dy, float okHalf) {
        float inner = rim(shape, Math.toDegrees(Math.atan2(dy, dx)), okHalf);
        return at(dx, dy, inner);
    }

    /** How far from the centre the edge of a key `half` px each way in `shape` is at `deg` degrees
     *  (Ui.KeyFace's outline: a circle, the |x|⁴ + |y|⁴ squircle, a square with corners rounded
     *  0.14 of its size) — the desktop's rim_radius. */
    static float rim(String shape, double deg, float half) {
        double t = Math.toRadians(deg), c = Math.abs(Math.cos(t)), s = Math.abs(Math.sin(t));
        if ("squircle".equals(shape)) return (float) (half / Math.pow(c * c * c * c + s * s * s * s, 0.25));
        if (!"square".equals(shape)) return half;
        double rad = 0.28 * half, rho = half / Math.max(c, s), k = half - rad;
        if (rho * c > k && rho * s > k) {                   // on the rounded corner
            double b = c * k + s * k;
            rho = b + Math.sqrt(Math.max(0, b * b - 2 * k * k + rad * rad));
        }
        return (float) rho;
    }

    /** Whether (dx, dy) from the centre is on a ring `half` wide each way in the keys' shape: a
     *  circle, a squircle (|x|⁴ + |y|⁴ ≤ 1) or a square (its small corner rounding ignored). */
    static boolean inside(String shape, float dx, float dy, float half) {
        if (half <= 0) return false;
        float x = Math.abs(dx) / half, y = Math.abs(dy) / half;
        switch (shape) {
            case "square": return x <= 1 && y <= 1;
            case "squircle": return x * x * x * x + y * y * y * y <= 1;
            default: return x * x + y * y <= 1;
        }
    }
}
