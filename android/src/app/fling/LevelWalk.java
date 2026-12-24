// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.HashMap;
import java.util.Map;

/** The level a slider asked for last, per TV, and whether a worker is already on its way there.
 *  One worker at a time for a TV; another TV's level neither waits for it nor goes to its TV.
 *  A worker that got there leaves with finish(): a level asked for at that very moment is either
 *  its next one or starts a new worker, never neither.
 *  The TV's level is also read by the screen's own look at the TV, which can take seconds to come back: one
 *  that began before a level was asked for, or before its worker left, says where the TV was (fresh()). */
final class LevelWalk {
    private final Map<String, Integer> want = new HashMap<>();
    private final Map<String, Integer> busy = new HashMap<>();       // the worker's number
    private int last;
    private int moves;                                               // levels asked for and workers gone, counted

    /** Asks for a level; true: no worker is on it yet, the caller starts one (its number: run). */
    synchronized boolean start(String tv, int level) {
        want.put(tv, level);
        moves++;
        if (busy.containsKey(tv)) return false;
        busy.put(tv, ++last);
        return true;
    }

    synchronized int run(String tv) {
        Integer n = busy.get(tv);
        return n == null ? 0 : n;
    }

    synchronized int want(String tv) {
        Integer v = want.get(tv);
        return v == null ? -1 : v;
    }

    /** What worker `run` is to bring the TV to; -1: it is no longer its work, it leaves. */
    synchronized int want(String tv, int run) { return run(tv) == run ? want(tv) : -1; }

    /** The TV is at `reached`: true, the worker leaves (and is no longer busy); false: another level
     *  was asked for meanwhile, it goes on. */
    synchronized boolean finish(String tv, int run, int reached) {
        if (run(tv) != run) return true;
        if (want(tv) != reached) return false;
        busy.remove(tv);
        moves++;
        return true;
    }

    /** Worker `run` gives up (the keys change nothing, the link is gone). The level asked for since
     *  `tried`, for the caller to start on; -1: none, or not its work any more. */
    synchronized int giveUp(String tv, int run, int tried) {
        if (run(tv) != run) return -1;
        busy.remove(tv);
        moves++;
        return want(tv) != tried ? want(tv) : -1;
    }

    /** Another TV is chosen: no worker goes on, also not when its TV is chosen again. */
    synchronized void forget() { want.clear(); busy.clear(); moves++; }

    synchronized void done(String tv) { busy.remove(tv); moves++; }

    synchronized boolean busy(String tv) { return busy.containsKey(tv); }

    /** Taken before the TV's level is read some other way than by a worker. */
    synchronized int seen() { return moves; }

    /** A level read since seen() is where the TV is now: no level was asked for meanwhile, no worker is on its
     *  way and none has left. Else it may be the level of before a drag, and the slider would go back to it. */
    synchronized boolean fresh(String tv, int seen) { return seen == moves && !busy.containsKey(tv); }
}
