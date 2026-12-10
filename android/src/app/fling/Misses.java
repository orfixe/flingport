// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** Failed checks of one TV in a row. The TV counts as not answering after two: one lost packet on
 *  a weak Wi‑Fi changes nothing on screen, and the first check of a TV is silent. The same rule as
 *  in Flingport for PC. Checked on a plain JVM by test/MissesCheck.java. */
final class Misses {
    static final int ENOUGH = 2;
    private int n;

    /** A check failed: true when the TV is to be shown as not answering. */
    boolean miss() {
        if (n < ENOUGH) n++;
        return n >= ENOUGH;
    }

    /** The TV answered, or another TV is chosen. */
    void clear() { n = 0; }
}
