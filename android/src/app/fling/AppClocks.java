// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.HashMap;
import java.util.Map;

/** Where an app is in its video, from its last report: the position and when that was. YouTube on a box
 *  that has slept dates its reports by a clock of its own, hours behind the TV's: the time since then ran
 *  past the end of every video. How far that clock is behind shows when a new report comes while we are
 *  looking; until then the position isn't known (NaN). As AppClocks in desktop/fling_app.py; no Android in
 *  here: test/AppClocksCheck.java runs it on a plain JVM.
 *  Milliseconds of the TV's elapsedRealtime; `seen` in ours. */
final class AppClocks {
    /** A report is new if the look before it is no older. */
    static final double LOOK = 15000;
    /** The length isn't known: longer than that is no video. */
    static final double LONG = 12 * 3600000.0;

    /** host|package → {report's time, when we last looked, how far behind (NaN: not known)} */
    private final Map<String, double[]> by = new HashMap<>();

    /** `length` 0: not known. */
    synchronized double position(String host, String pkg, double pos, double upd, double speed, double now,
                                 double length, boolean playing, double seen) {
        String key = host + "|" + pkg;
        double[] was = by.get(key);
        double gap = now - upd, behind = was != null ? was[2] : 0;
        if (was != null && upd != was[0]) {
            double since = seen - was[1];
            if (!(gap - behind >= -2000 && gap - behind <= since + 2000))        // not what we knew (or NaN)
                behind = gap >= -2000 && gap <= since + 2000 ? 0 : since <= LOOK ? gap : Double.NaN;
        }
        double at = !playing ? pos : Double.isNaN(behind) ? Double.NaN : pos + Math.max(0, gap - behind) * speed;
        if (playing && at > (length > 0 ? length + 2000 : LONG)) at = behind = Double.NaN;
        by.put(key, new double[]{upd, seen, behind});
        return at;
    }
}
