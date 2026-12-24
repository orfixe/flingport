// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** The sleep timer's "off" over a TV's own remote (Samsung, LG, Roku…): sent once, when the TV has said
 *  "ready"; the TV is asked first whether it is on (TvLink.powerOff). */
final class SleepOff implements TvLink.Listener {
    private static final int ASK_MS = 8000;
    private final String host;
    private boolean sent, answered;
    private int result = TvLink.OFF_AWAY;

    SleepOff(String host) { this.host = host; }

    @Override public void onLink(TvLink link, String state, String message) {
        synchronized (this) {
            if (!"ready".equals(state) || sent) return;
            sent = true;
            notifyAll();
        }
        link.powerOff(host, r -> { synchronized (SleepOff.this) { result = r; answered = true; SleepOff.this.notifyAll(); } });
    }

    /** Connects, turns the TV off, waits at most `ms` for the link and a little for the TV's word. */
    int run(TvLink link, int ms) throws InterruptedException {
        link.connect(host);                                 // only that: "ready" brings the off
        synchronized (this) {
            long end = System.nanoTime() + ms * 1_000_000L;
            for (long left; !sent && (left = (end - System.nanoTime()) / 1_000_000) > 0; ) wait(left);
            end = System.nanoTime() + ASK_MS * 1_000_000L;
            for (long left; sent && !answered && (left = (end - System.nanoTime()) / 1_000_000) > 0; ) wait(left);
            return result;
        }
    }
}
