// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** How long the phone goes on serving a file to a TV that plays it by its own means (Samsung, LG, Roku,
 *  Panasonic: no Cast session tells what happens). Asked every few seconds by CastService with what the
 *  TV says, where it says anything, and with what the TV has read from MediaServer.
 *  No Android here: checked on the JVM (test/ServeRuleCheck.java). */
final class ServeRule {
    static final int PLAYING = 1, PAUSED = 2, OVER = 3, UNKNOWN = 0;
    /** In ms: the TV has just read something; it doesn't answer: gone; the first play; a player that stopped
     *  says so twice; nothing read at all (a long pause of a TV that tells nothing); the same after the file's end or a photo. */
    static final long FRESH = 30_000, GONE = 60_000, START = 60_000, SURE = 8_000, QUIET = 600_000, DONE = 180_000;

    private final long from;
    private long answeredAt, busyAt, overAt = -1;               // busyAt: the TV last said it plays or stands on pause
    private boolean answered, played;
    private int told = UNKNOWN;

    ServeRule(long now) { from = answeredAt = busyAt = now; }

    /** What the TV said just now (PLAYING…, UNKNOWN: this system tells nothing); answers: it is there at all. */
    void heard(long now, int state, boolean answers) {
        if (answers) { answered = true; answeredAt = now; }
        told = answers ? state : UNKNOWN;
        if (told == PLAYING || told == PAUSED) { played = true; busyAt = now; }
        if (told != OVER) overAt = -1;
        else if (overAt < 0) overAt = now;
    }

    /** Paused, as far as the TV tells. */
    boolean paused() { return told == PAUSED; }

    /** Nothing more to serve. readAt: when the TV last got a byte of it (0: never); open: it holds a
     *  connection to the file; whole: it has read up to the end of the file. */
    boolean over(long now, long readAt, boolean open, boolean whole) {
        long quiet = now - Math.max(readAt, busyAt);                        // one lost answer after a long pause ends nothing
        if (readAt > 0 && now - readAt < SURE) return false;                       // it is being read: whatever the TV says
        if (answered && now - answeredAt >= GONE && quiet >= GONE) return true;
        if (told == OVER) return now - overAt >= SURE && (played || now - from >= START);
        if (told != UNKNOWN) return readAt == 0 && now - from >= QUIET;     // it plays something, but not this
        if (readAt == 0) return quiet >= START;
        if (open && answered && now - answeredAt < GONE) return false;      // paused with the connection held
        return quiet >= (whole ? DONE : QUIET);
    }

    /** The phone must stay awake: the TV reads, or is about to. A photo it has got needs nothing more. */
    boolean awake(long now, long readAt, boolean photo) {
        return told == PLAYING && !photo || now - Math.max(readAt, from) < FRESH;
    }

    // ------------------------------------------------------------ the TVs' words

    /** The state in a UPnP GetTransportInfo answer. */
    static int upnp(String xml) {
        String s = in(xml, "<(?:\\w+:)?CurrentTransportState>\\s*(\\w+)");
        switch (s) {
            case "PLAYING": case "TRANSITIONING": return PLAYING;
            case "PAUSED_PLAYBACK": return PAUSED;
            case "STOPPED": case "NO_MEDIA_PRESENT": return OVER;
            default: return UNKNOWN;
        }
    }

    /** The state in a Roku's /query/media-player. */
    static int roku(String xml) {
        String s = in(xml, "<player\\b[^>]*\\bstate=\"(\\w+)\"");
        switch (s) {
            case "play": case "buffer": case "startup": case "open": return PLAYING;
            case "pause": return PAUSED;
            case "stop": case "close": case "finished": return OVER;
            default: return UNKNOWN;
        }
    }

    private static String in(String xml, String what) {
        Matcher m = xml == null ? null : Pattern.compile(what).matcher(xml);
        return m != null && m.find() ? m.group(1) : "";
    }
}
