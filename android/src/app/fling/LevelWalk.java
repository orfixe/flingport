// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** The level a slider asked for last, per TV, and whether a worker is already on its way there.
 *  One worker at a time for a TV; another TV's level neither waits for it nor goes to its TV. */
final class LevelWalk {
    private final Map<String, Integer> want = new HashMap<>();
    private final Set<String> busy = new HashSet<>();

    /** Asks for a level; true: no worker is on it yet, the caller starts one. */
    synchronized boolean start(String tv, int level) {
        want.put(tv, level);
        return busy.add(tv);
    }

    synchronized int want(String tv) {
        Integer v = want.get(tv);
        return v == null ? -1 : v;
    }

    synchronized void done(String tv) { busy.remove(tv); }

    synchronized boolean busy(String tv) { return busy.contains(tv); }
}
