// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** How fast Flingport's animations run, from its own setting and the system's (no Android in here:
 *  test/MotionCheck.java runs it on a plain JVM). 0 = nothing moves. */
final class MotionRule {
    private MotionRule() {}

    /** Settings → Appearance → Animations, as saved ("motion"). */
    static final String[] MODES = {"system", "on", "off"};

    static int index(String mode) {
        for (int i = 0; i < MODES.length; i++) if (MODES[i].equals(mode)) return i;
        return 0;
    }

    /** "Always" keeps the system's speed, but not its "off". */
    static float scale(String mode, float system) {
        float s = system > 0 && !Float.isInfinite(system) ? system : 0;       // NaN, negative: off
        switch (index(mode)) {
            case 1: return s > 0 ? s : 1;
            case 2: return 0;
            default: return s;
        }
    }

    /** 0..1: how far a run is after `ms`; 1 at once with a scale of 0. */
    static float at(long ms, long delay, long duration, float scale) {
        if (scale <= 0 || duration <= 0) return 1;
        float f = (ms - delay * scale) / (duration * scale);
        return f < 0 ? 0 : Math.min(f, 1);
    }

    /** The still "working…" mark: which of its three parts is lit. */
    static int lit(long ms) { return (int) (ms / 600 % 3); }
}
