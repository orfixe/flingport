// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** What the home-screen remote's dot says: the last time the TV was looked for, and how old that is.
 *  No Android here: checked on the JVM (test/WidgetStateCheck.java). */
final class WidgetState {
    private WidgetState() {}

    static final int UNKNOWN = 0, ONLINE = 1, OFFLINE = 2;
    /** An answer older than this says nothing any more, ms. */
    static final long FRESH_MS = 12 * 60_000L;
    /** The next look after an answer, if the phone is awake then, ms. */
    static final long AGAIN_MS = 10 * 60_000L;
    /** The app tells the widget what it sees no more often than this, ms. */
    static final long TELL_MS = 60_000L;
    /** A session a key opened closes after this long without another key, ms. */
    static final long IDLE_MS = 8_000L;

    /** host: the chosen TV; seenHost, on, at: the last look (wall clock, ms). */
    static int dot(String host, String seenHost, boolean on, long at, long now) {
        if (host == null || !host.equals(seenHost)) return UNKNOWN;
        if (now < at || now - at > FRESH_MS) return UNKNOWN;       // the clock was set back: as good as never
        return on ? ONLINE : OFFLINE;
    }

    /** Does what the app sees now change what the widget shows, or renew an answer that is getting old? */
    static boolean worthTelling(String host, boolean on, String seenHost, boolean seenOn, long at, long now) {
        if (host == null) return false;
        if (!host.equals(seenHost) || on != seenOn) return true;
        return now < at || now - at > TELL_MS;
    }

    /** Is the session of the last key still there for the next one? (elapsed clock, ms) */
    static boolean live(String host, String lastHost, long lastAt, long now) {
        return host != null && host.equals(lastHost) && now >= lastAt && now - lastAt < IDLE_MS;
    }
}
