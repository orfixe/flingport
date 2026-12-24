// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import static app.fling.AgentCheck.check;
import static app.fling.AgentCheck.eq;

import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.TimeZone;

/** AgentCheck's part about dimming by the hour (tvagent/Hours.java): a TV with a clock of our own. */
public final class AgentHours {
    private static final int MIN = 60000, UP = 24 * 60 * MIN;
    private static final TimeZone MSK = TimeZone.getTimeZone("Europe/Moscow"), BER = TimeZone.getTimeZone("Europe/Berlin");
    private Hours h = new Hours();
    private TimeZone z = MSK;
    private long now;
    private int level;

    private AgentHours() {}

    private static long at(TimeZone z, int month, int day, int hour, int minute) {
        Calendar c = new GregorianCalendar(z);
        c.clear();
        c.set(2027, month - 1, day, hour, minute);
        return c.getTimeInMillis();
    }

    /** What the agent does when it looks. */
    private int look(long up) {
        int v = h.look(now, z, up);
        if (v != Hours.KEEP) { h.done(now, z); level = v; }
        return level;
    }

    private int to(int month, int day, int hour, int minute) { now = at(z, month, day, hour, minute); return look(UP); }
    private void hand(int v) { look(UP); h.hand(); level = v; }
    private void set(boolean on, int lv, int from, int till) {
        int v = h.change(on, lv, from, till, now, z);
        if (v != Hours.KEEP) level = v;
    }

    private static AgentHours tv(TimeZone z, int hour, int minute) {
        AgentHours t = new AgentHours();
        t.z = z;
        t.now = at(z, 1, 15, hour, minute);
        return t;
    }

    static void run() {
        AgentHours t = tv(MSK, 12, 0);
        eq("off by default", t.to(1, 15, 22, 0), 0);

        t = tv(MSK, 12, 0);
        t.set(true, 40, 21 * 60, 7 * 60);
        eq("day", t.level, 0);
        eq("a minute before", t.to(1, 15, 20, 59), 0);
        eq("from", t.to(1, 15, 21, 0), 40);
        eq("over midnight", t.to(1, 16, 0, 1), 40);
        eq("a minute before the end", t.to(1, 16, 6, 59), 40);
        eq("to", t.to(1, 16, 7, 0), 0);
        eq("the next evening", t.to(1, 16, 21, 0), 40);
        t.hand(0);
        eq("the hand wins", t.to(1, 16, 23, 0), 0);
        eq("over midnight, too", t.to(1, 17, 3, 0), 0);
        eq("the morning changes nothing", t.to(1, 17, 7, 0), 0);
        eq("until the next edge", t.to(1, 17, 21, 0), 40);
        t.to(1, 18, 12, 0);
        t.hand(60);
        eq("the hand by day", t.to(1, 18, 20, 59), 60);
        eq("until the evening", t.to(1, 18, 21, 0), 40);
        t.hand(70);
        eq("and the morning is bright whoever dimmed", t.to(1, 19, 7, 0), 0);
        eq("off for three days, on in the evening", t.to(1, 22, 23, 0), 40);
        t.hand(10);
        eq("off for a day, on inside the next span", t.to(1, 23, 23, 0), 40);

        // within a day
        t = tv(MSK, 12, 0);
        t.set(true, 30, 13 * 60, 15 * 60);
        eq("13–15: from", t.to(1, 15, 13, 0), 30);
        eq("13–15: to", t.to(1, 15, 15, 0), 0);
        eq("13–15: evening", t.to(1, 15, 23, 0), 0);

        // changing the hours
        t = tv(MSK, 22, 0);
        t.set(true, 40, 21 * 60, 7 * 60);
        eq("inside: at once", t.level, 40);
        t.set(true, 60, 21 * 60, 7 * 60);
        eq("another level: at once", t.level, 60);
        t.set(true, 60, 23 * 60, 7 * 60);
        eq("no longer inside: its own dimming goes", t.level, 0);
        eq("and comes at the new hour", t.to(1, 15, 23, 0), 60);
        t.set(false, 60, 23 * 60, 7 * 60);
        eq("switched off: its own goes", t.level, 0);
        eq("and nothing comes", t.to(1, 16, 23, 0), 0);
        t.set(true, 60, 23 * 60, 7 * 60);
        t.hand(20);
        t.set(false, 60, 23 * 60, 7 * 60);
        eq("switched off: the hand's stays", t.level, 20);
        t.set(false, 50, 23 * 60, 7 * 60);
        eq("still off, another level: nothing", t.level, 20);
        t.set(true, 50, 23 * 60, 7 * 60);
        t.hand(0);
        t.set(true, 50, 23 * 60, 7 * 60);
        eq("the same again is no change: the hand still wins", t.level, 0);

        // the clock
        t = tv(MSK, 21, 5);
        t.set(true, 40, 21 * 60, 7 * 60);
        t.hand(0);
        eq("put back over the edge a little", t.to(1, 15, 20, 50), 0);
        eq("the same edge again: the hand still wins", t.to(1, 15, 21, 0), 0);
        eq("put back a day", t.to(1, 14, 21, 30), 40);
        t = tv(MSK, 22, 0);
        t.set(true, 40, 21 * 60, 7 * 60);
        t.hand(15);
        t.now = 5 * MIN;
        eq("1970 after the start: wait for the time", t.look(20000), 15);
        eq("the time came: still the hand's", t.to(1, 15, 22, 1), 15);
        t.now = at(MSK, 1, 1, 22, 0) - 300L * UP;
        eq("a clock far back that stays is the TV's time", t.look(Hours.SETTLES), 40);
        t = tv(MSK, 22, 0);
        t.set(true, 40, 21 * 60, 7 * 60);
        t.z = TimeZone.getTimeZone("America/New_York");
        eq("another zone: its own day there", t.look(UP), 0);
        t.z = MSK;
        eq("and back", t.look(UP), 40);

        // summer time in Berlin: 28.03. 2:00 → 3:00, 31.10. 3:00 → 2:00
        t = tv(BER, 12, 0);
        t.set(true, 40, 150, 6 * 60);
        t.now = at(BER, 3, 28, 1, 0);
        t.look(UP);
        long n = t.h.next(t.now, BER);
        eq("2:30 isn't there: 3:00", (n + 999) / MIN, (at(BER, 3, 28, 3, 0) + 999) / MIN);
        t.now = n;
        eq("and it is dimmed then", t.look(UP), 40);
        t.to(10, 30, 12, 0);
        t.now = t.h.next(t.now, BER);
        eq("autumn, 2:30", t.look(UP), 40);
        t.hand(5);
        t.now += 60 * MIN;
        eq("2:30 a second time: no edge again", t.look(UP), 5);
        eq("6:00 comes", t.to(10, 31, 6, 0), 0);

        // the timer: over a year in both zones it always comes, forward, onto an edge, never more than a day and an hour off
        for (TimeZone zone : new TimeZone[]{MSK, BER}) for (int from : new int[]{0, 150, 21 * 60, 1439}) {
            Hours h = new Hours();
            h.on = true;
            h.from = from;
            h.to = 420;
            long ms = at(zone, 1, 1, 0, 0) + 17000;
            boolean good = true;
            int edges = 0;
            for (; ms < at(zone, 12, 31, 0, 0); edges++) {
                h.done(ms, zone);
                long next = h.next(ms, zone);
                good &= next > ms && next - ms <= 25 * 60L * MIN && h.look(next + 1000, zone, UP) != Hours.KEEP;
                good &= h.look(next - 2000, zone, UP) == Hours.KEEP;
                ms = next + 1000;
            }
            check(zone.getID() + " from " + from + ": every edge of a year (" + edges + ")", good && edges >= 726 && edges <= 730);
        }
        for (int[] b : new int[][]{{0, 1, 2}, {81, 1, 2}, {40, 5, 5}, {40, -1, 5}, {40, 5, 1440}}) check("not valid", !Hours.valid(b[0], b[1], b[2]));
        eq("the TV's clock", Hours.clock(at(MSK, 1, 15, 21, 7), MSK), 21 * 60 + 7);
    }
}
