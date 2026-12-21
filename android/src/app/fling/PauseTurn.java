// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.SharedPreferences;

/** One play / pause key here, two on the TV (Samsung, Panasonic): pause and play in turn. Kept in
 *  prefs, so the home-screen remote, the tile and the app take turns together. */
final class PauseTurn {
    private PauseTurn() {}

    /** The key code to send now (127 pause, 126 play); the next call gives the other one. */
    static synchronized int next(SharedPreferences p, String host) {
        long now = System.currentTimeMillis();
        boolean play = WebOsProto.stillPaused(host, p.getString("paused", null), p.getLong("paused_at", 0), now);
        p.edit().putString("paused", play ? null : host).putLong("paused_at", now).apply();
        return play ? 126 : 127;
    }

    /** Something new plays: the next press pauses. */
    static synchronized void reset(SharedPreferences p) { p.edit().remove("paused").apply(); }
}
