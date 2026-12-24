// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** The power key's rules, shared by the remote on screen and its notification. POWER is a toggle: a
 *  second press while a box is still switching the TV over HDMI would turn it back on. */
final class Power {
    static final long HOLD_MS = 3000;

    /** Over ADB: SLEEP or WAKEUP by the TV's own state, in one command. They go one way only;
     *  POWER is for a TV that doesn't tell its state. */
    static final String ADB = "case \"$(dumpsys power)\" in "
            + "*mWakefulness=Awake*|*mWakefulness=Dreaming*) input keyevent 223; echo off;; "
            + "*mWakefulness=*) input keyevent 224; echo on;; "
            + "*) input keyevent 26; echo toggle;; esac";

    static final String STATE = "dumpsys power 2>/dev/null | grep -m1 mWakefulness=";
    /** STATE's output: the TV is on. */
    static boolean awake(String out) { return out.contains("=Awake") || out.contains("=Dreaming"); }

    private static String host;
    private static long at;

    private Power() {}

    /** May this press go to the TV? now: a clock that only runs forward, in ms. */
    static synchronized boolean take(String h, long now) {
        if (h.equals(host) && now - at < HOLD_MS) return false;
        host = h;
        at = now;
        return true;
    }
}
