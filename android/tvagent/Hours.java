// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import java.util.TimeZone;

/** Dimming by the hour: when, how dark, and whether the clock or the person had the last word. Times are the TV's
 *  own local ones. What matters is the last edge (from or to) the clock went over: one that isn't dealt with yet
 *  sets the picture, whenever that is noticed (at once, when the TV goes on, after a reboot); after it a hand's
 *  change stays until the next one. No Android in here: test/AgentHours.java. */
final class Hours {
    /** The darkest there is. */
    static final int MAX = 80;
    private static final int DAY = 24 * 60;
    /** An edge dealt with isn't dealt with again when the clock is put back by less: a correction, the end of summer time. */
    private static final int BACK = 2 * 60;
    /** Further back than any time zone: a TV without a battery starts in the past until the network tells it the time. */
    private static final int UNSET = 27 * 60;
    static final long SETTLES = 15 * 60 * 1000L;                     // after this long since the start it is the TV's time all the same

    static final int KEEP = -1;                                     // look(): the picture stays as it is

    boolean on;
    int level = 40, from = 21 * 60, to = 7 * 60;
    boolean mine;                                                   // the dimming there is now is the hours' own
    long seen = -1;                                                 // the last edge dealt with, in local minutes

    static boolean valid(int level, int from, int to) {
        return level >= 1 && level <= MAX && from >= 0 && from < DAY && to >= 0 && to < DAY && from != to;
    }

    private static long local(long ms, TimeZone z) { return (ms + z.getOffset(ms)) / 60000; }
    static int clock(long ms, TimeZone z) { return (int) (local(ms, z) % DAY); }

    /** The last edge at or before this local minute. */
    private long edge(long local) {
        long day = local - local % DAY, a = day + from, b = day + to;
        return Math.max(a > local ? a - DAY : a, b > local ? b - DAY : b);
    }

    private boolean inside(long local) { return edge(local) % DAY == from; }

    /** What the picture should be set to now, or KEEP. The caller says done() once it is. `up`: ms since the TV started. */
    int look(long ms, TimeZone z, long up) {
        if (!on) return KEEP;
        long local = local(ms, z), e = edge(local);
        if (e == seen) return KEEP;
        if (e < seen && seen - local <= BACK) return KEEP;
        if (local < seen - UNSET && up < SETTLES) return KEEP;
        return e % DAY == from ? level : 0;
    }

    /** The edge look() spoke of is dealt with. */
    void done(long ms, TimeZone z) {
        long local = local(ms, z);
        seen = edge(local);
        mine = inside(local);
    }

    /** The person set the level: theirs until the next edge. */
    void hand() { mine = false; }

    /** New hours (valid ones). What the picture should be set to now, or KEEP. */
    int change(boolean on, int level, int from, int to, long ms, TimeZone z) {
        if (on == this.on && level == this.level && from == this.from && to == this.to) return KEEP;
        boolean was = mine;
        this.on = on; this.level = level; this.from = from; this.to = to;
        mine = false;
        if (on) {
            done(ms, z);
            if (mine) return level;
        }
        return was ? 0 : KEEP;
    }

    /** When to look again: the ms in which the next edge comes. */
    long next(long ms, TimeZone z) {
        long local = local(ms, z), day = local - local % DAY, a = day + from, b = day + to;
        long want = Math.min(a > local ? a : a + DAY, b > local ? b : b + DAY);
        long one = want * 60000 - z.getOffset(ms), two = want * 60000 - z.getOffset(one);
        if (local(one, z) == want) return one;
        if (local(two, z) == want && two > ms) return two;
        long lo = Math.max(ms, Math.min(one, two)), hi = Math.max(one, two);     // the hour summer time leaves out: when it begins
        while (hi - lo > 1000) {
            long mid = (lo + hi) / 2;
            if (local(mid, z) >= want) hi = mid; else lo = mid;
        }
        return hi;
    }
}
