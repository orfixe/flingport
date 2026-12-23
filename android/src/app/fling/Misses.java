// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** Failed checks of one TV in a row. The TV counts as not answering after two: one lost packet on
 *  a weak Wi‑Fi changes nothing on screen, and the first check of a TV is silent. The same rule as
 *  in FlingPort for PC. Checked on a plain JVM by test/MissesCheck.java. */
final class Misses {
    static final int ENOUGH = 2;
    private int n;
    private volatile long generation;

    /** The longest a check of a TV that is off takes, with room to spare: one that has not come back by then never will. */
    static final long PROBE_LIMIT_MS = 15000;
    private boolean asking;
    private long askedAt;

    /** Started and invalidated on the main thread. A slow reply must not overwrite a newer check. */
    long beginProbe(long now) { asking = true; askedAt = now; return ++generation; }
    boolean current(long ticket) { return ticket == generation; }
    /** This check has said its word. */
    void ended() { asking = false; }
    /** A check of the current network is still waiting for its answer. News that is not a change of
     *  network (signal strength, every few seconds on some phones) leaves it alone: starting over
     *  each time, a TV that is off would never be shown as off. */
    boolean asking(long now) { return asking && now - askedAt < PROBE_LIMIT_MS; }
    void resetNetwork() { generation++; asking = false; clear(); }

    /** A check failed: true when the TV is to be shown as not answering. */
    boolean miss() {
        if (n < ENOUGH) n++;
        return n >= ENOUGH;
    }

    /** The TV answered, or another TV is chosen. */
    void clear() { n = 0; }
}
