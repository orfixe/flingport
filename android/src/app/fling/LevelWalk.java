// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.HashMap;
import java.util.Map;

/** The level a slider asked for last, per TV, and whether a worker is already on its way there.
 *  One worker at a time for a TV; another TV's level neither waits for it nor goes to its TV.
 *  A worker that got there leaves with finish(): a level asked for at that very moment is either
 *  its next one or starts a new worker, never neither. */
final class LevelWalk {
    private final Map<String, Integer> want = new HashMap<>();
    private final Map<String, Integer> busy = new HashMap<>();       // the worker's number
    private int last;

    /** Asks for a level; true: no worker is on it yet, the caller starts one (its number: run). */
    synchronized boolean start(String tv, int level) {
        want.put(tv, level);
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
        return true;
    }

    /** Worker `run` gives up (the keys change nothing, the link is gone). The level asked for since
     *  `tried`, for the caller to start on; -1: none, or not its work any more. */
    synchronized int giveUp(String tv, int run, int tried) {
        if (run(tv) != run) return -1;
        busy.remove(tv);
        return want(tv) != tried ? want(tv) : -1;
    }

    /** Another TV is chosen: no worker goes on, also not when its TV is chosen again. */
    synchronized void forget() { want.clear(); busy.clear(); }

    synchronized void done(String tv) { busy.remove(tv); }

    synchronized boolean busy(String tv) { return busy.containsKey(tv); }
}
