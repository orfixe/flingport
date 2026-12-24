// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** How long Fling Agent's link to a TV is left alone after a miss, and when that is forgotten: debugging that was
 *  away and is back is news, and the miss was about before. No Android here: test/AgentCheck.java. */
final class AgentRest {
    private final Map<String, Long> until = new HashMap<>();
    private final Map<String, Integer> turn = new HashMap<>();
    private final Set<String> down = new HashSet<>();

    /** A try begins: its ticket, or -1: not yet. No second one before `ms` have passed. */
    synchronized int begin(String host, long now, long ms) {
        Long t = until.get(host);
        if (t != null && now < t) return -1;
        until.put(host, now + ms);
        return turn(host);
    }

    private int turn(String host) { Integer n = turn.get(host); return n == null ? 0 : n; }

    /** This try missed: left alone for `ms`, unless debugging came back meanwhile. */
    synchronized void missed(String host, int ticket, long now, long ms) {
        if (ticket == turn(host)) until.put(host, now + ms);
    }

    /** Nothing is held against this TV. */
    synchronized void clear(String host) { until.remove(host); }

    /** Debugging doesn't answer. */
    synchronized void down(String host) { down.add(host); }

    /** Debugging answers. True: it was away, what missed before then is forgotten and one try may go now. */
    synchronized boolean back(String host) {
        if (!down.remove(host)) return false;
        until.remove(host);
        turn.put(host, turn(host) + 1);
        return true;
    }
}
