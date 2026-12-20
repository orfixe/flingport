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
