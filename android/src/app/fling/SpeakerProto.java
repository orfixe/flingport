// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;

/** The phone's side of the "TV as a speaker" wire (android/tvtool/SpeakerWire.java has the TV's
 *  side and the layout), with no Android in it — android/test/SpeakerCheck.java checks both. */
final class SpeakerProto {
    private SpeakerProto() {}

    static final int VERSION = 1, RAW = 0, OPUS = 1, AAC = 2, TOKEN = 16;
    /** Opus's own seek pre-roll (RFC 7845): 80 ms, which the decoder wants as csd-2 in ns. */
    static final long OPUS_PREROLL_NS = 80_000_000L;

    /** The codec both sides have, best first: Opus (20 ms frames, the least delay), AAC, plain PCM.
     *  `hello` is the TV's first line; null when it isn't Flingport's helper. */
    static Integer pick(String hello, boolean phoneOpus, boolean phoneAac) {
        if (hello == null) return null;
        String[] f = hello.trim().split(" ");
        if (f.length < 3 || !"FLSP".equals(f[0])) return null;
        try { if (Integer.parseInt(f[1]) != VERSION) return null; } catch (NumberFormatException e) { return null; }
        boolean opus = false, aac = false;
        for (String c : f[2].split(",")) { if ("opus".equals(c)) opus = true; if ("aac".equals(c)) aac = true; }
        if (opus && phoneOpus) return OPUS;
        if (aac && phoneAac) return AAC;
        return RAW;
    }

    static String name(int codec) { return codec == OPUS ? "Opus" : codec == AAC ? "AAC" : "PCM"; }

    static byte[] header(byte[] token, int codec, int rate, int channels, int maxLagMs, byte[][] csd) {
        if (token == null || token.length != TOKEN) throw new IllegalArgumentException("token");
        try {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            DataOutputStream o = new DataOutputStream(b);
            o.write("FLSP".getBytes(StandardCharsets.US_ASCII));
            o.writeByte(VERSION);
            o.write(token);
            o.writeByte(codec);
            o.writeInt(rate);
            o.writeByte(channels);
            o.writeShort(maxLagMs);
            o.writeByte(csd == null ? 0 : csd.length);
            if (csd != null) for (byte[] c : csd) { o.writeInt(c.length); o.write(c); }
            return b.toByteArray();
        } catch (IOException e) { throw new IllegalStateException(e); }
    }

    /** One packet on the wire: its length, then it. */
    static byte[] packet(byte[] data, int off, int len) {
        byte[] p = new byte[4 + len];
        p[0] = (byte) (len >>> 24); p[1] = (byte) (len >>> 16); p[2] = (byte) (len >>> 8); p[3] = (byte) len;
        System.arraycopy(data, off, p, 4, len);
        return p;
    }

    static final byte[] KEEP_ALIVE = {0, 0, 0, 0};

    static String hex(byte[] b) {
        StringBuilder s = new StringBuilder();
        for (byte x : b) s.append(String.format("%02x", x & 0xFF));
        return s.toString();
    }

    /** What Android's Opus encoder gives as its config buffer → csd-0 (OpusHead), csd-1 (codec
     *  delay, ns) and csd-2 (seek pre-roll, ns), as the TV's decoder wants them on any Android.
     *  Android 10+ wraps them: "AOPUSHDR" len64 OpusHead, "AOPUSDLY" len64 ns, "AOPUSPRL" len64 ns
     *  (little-endian lengths); an older or other encoder may give the bare OpusHead. Null when it
     *  is neither. */
    static byte[][] opusCsd(byte[] config) {
        if (config == null) return null;
        byte[] head = null;
        long delay = -1, preroll = -1;
        if (startsWith(config, 0, "AOPUSHDR")) {
            int p = 0;
            while (p + 16 <= config.length) {
                String id = new String(config, p, 8, StandardCharsets.US_ASCII);
                long len = ByteBuffer.wrap(config, p + 8, 8).order(ByteOrder.LITTLE_ENDIAN).getLong();
                if (len < 0 || p + 16 + len > config.length) return null;
                int at = p + 16;
                if (id.equals("AOPUSHDR")) { head = new byte[(int) len]; System.arraycopy(config, at, head, 0, (int) len); }
                else if (id.equals("AOPUSDLY") && len == 8) delay = ByteBuffer.wrap(config, at, 8).order(ByteOrder.LITTLE_ENDIAN).getLong();
                else if (id.equals("AOPUSPRL") && len == 8) preroll = ByteBuffer.wrap(config, at, 8).order(ByteOrder.LITTLE_ENDIAN).getLong();
                p = at + (int) len;
            }
        } else if (startsWith(config, 0, "OpusHead")) {
            head = config.clone();
        }
        if (head == null || head.length < 19 || !startsWith(head, 0, "OpusHead")) return null;
        if (delay < 0) {                                           // from the header's pre-skip (48 kHz samples)
            int preSkip = (head[10] & 0xFF) | (head[11] & 0xFF) << 8;
            delay = preSkip * 1_000_000_000L / 48000;
        }
        if (preroll < 0) preroll = OPUS_PREROLL_NS;
        return new byte[][]{head, le64(delay), le64(preroll)};
    }

    private static byte[] le64(long v) { return ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(v).array(); }

    private static boolean startsWith(byte[] b, int at, String s) {
        if (b.length < at + s.length()) return false;
        for (int i = 0; i < s.length(); i++) if (b[at + i] != (byte) s.charAt(i)) return false;
        return true;
    }

    /** Packets waiting for the network, at most `maxUs` of sound: when Wi‑Fi stalls, the oldest
     *  go, so the TV never plays seconds behind the phone. Thread-safe. */
    static final class Queue {
        private final ArrayDeque<byte[]> q = new ArrayDeque<>();
        private final ArrayDeque<Long> dur = new ArrayDeque<>();
        private final long maxUs;
        private long totalUs, droppedUs;
        private boolean closed;

        Queue(long maxUs) { this.maxUs = maxUs; }

        synchronized void offer(byte[] p, long us) {
            if (closed) return;
            q.add(p); dur.add(us); totalUs += us;
            while (totalUs > maxUs && q.size() > 1) { q.poll(); long d = dur.poll(); totalUs -= d; droppedUs += d; }
            notifyAll();
        }

        /** The next packet, waiting at most `waitMs`; null when none came (or closed). */
        synchronized byte[] take(long waitMs) throws InterruptedException {
            long end = System.currentTimeMillis() + waitMs;
            while (q.isEmpty() && !closed) {
                long left = end - System.currentTimeMillis();
                if (left <= 0) return null;
                wait(left);
            }
            if (q.isEmpty()) return null;
            totalUs -= dur.poll();
            return q.poll();
        }

        synchronized void close() { closed = true; q.clear(); dur.clear(); totalUs = 0; notifyAll(); }
        synchronized long droppedUs() { return droppedUs; }
        synchronized long queuedUs() { return totalUs; }
    }
}
