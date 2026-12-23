// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** The rules of the agent's sockets: who may talk, how long a line may be, how many clients and
 *  requests. No Android in here: test/AgentCheck.java runs it on a plain JVM. */
final class Wire {
    private Wire() {}

    /** The longest request line in bytes: a link to open fits, a flood doesn't fill the TV's memory. */
    static final int MAX_LINE = 16 * 1024;
    /** Clients at once on one socket; one more takes the place of the oldest (often a computer
     *  that left the network without a goodbye). */
    static final int MAX_CLIENTS = 8;
    /** Messages waiting for a client that doesn't read; one more and it is dropped. */
    static final int MAX_WAITING = 32;
    /** The longest title or artist sent on. */
    static final int MAX_TEXT = 300;

    /** Only ADB (the shell, root), the system and the agent itself. */
    static boolean trusted(int uid, int self) {
        return uid == 2000 || uid == 0 || uid == 1000 || uid == self;
    }

    static String clip(String s) {
        if (s == null || s.length() <= MAX_TEXT) return s;
        int n = Character.isHighSurrogate(s.charAt(MAX_TEXT - 1)) ? MAX_TEXT - 1 : MAX_TEXT;
        return s.substring(0, n);
    }

    /** Lines from a client, never longer than `max` bytes. */
    static final class Lines {
        private final InputStream in;
        private final int max;
        private final byte[] buf = new byte[1024];
        private int at, end;

        Lines(InputStream in, int max) { this.in = in; this.max = max; }

        /** The next line without its end, null when the client is gone; IOException for one too long. */
        String next() throws IOException {
            ByteArrayOutputStream line = new ByteArrayOutputStream();
            while (true) {
                if (at == end) {
                    at = 0;
                    end = Math.max(0, in.read(buf, 0, buf.length));
                    if (end == 0) return null;                  // half a line is no request
                }
                int from = at;
                while (at < end && buf[at] != '\n') at++;
                if (line.size() + at - from > max) throw new IOException("line too long");
                line.write(buf, from, at - from);
                if (at < end) {
                    at++;
                    String s = line.toString("UTF-8");
                    return s.endsWith("\r") ? s.substring(0, s.length() - 1) : s;
                }
            }
        }
    }

    /** A client's pace: `burst` requests at once, then `perSecond`. The rest wait their turn and none is lost. */
    static final class Pace {
        private final double burst, perMs;
        private double left;
        private long last;

        Pace(int burst, int perSecond, long now) {
            this.burst = left = burst;
            perMs = perSecond / 1000.0;
            last = now;
        }

        /** Takes one; how many ms to wait before doing it. */
        long take(long now) {
            left = Math.min(burst, left + Math.max(0, now - last) * perMs);
            last = now;
            left -= 1;
            return left >= 0 ? 0 : (long) Math.ceil(-left / perMs);
        }
    }
}
