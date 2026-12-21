// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import java.io.DataInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** The wire of "the TV as the phone's speaker" (Speaker.java on the TV, SpeakerService on the phone),
 *  with no Android in it: android/test/SpeakerCheck.java checks it against the phone's writer
 *  (src/app/fling/SpeakerProto.java) on a plain JVM.
 *
 *  Over one ADB stream to localabstract:<name> (never a network port):
 *    TV → phone   "FLSP 1 raw,opus,aac\n" — the decoders the TV has (raw PCM always)
 *    phone → TV   "FLSP" · version u8 · token[16] · codec u8 · rate u32 · channels u8 · max lag ms u16 ·
 *                 csd count u8 · (len u32 · bytes)… — big-endian; csd as MediaCodec wants csd-0, -1, -2
 *    TV → phone   "OK\n" or "ERR <why>\n"
 *    phone → TV   packets: len u32 · bytes (one encoded frame, or PCM 16-bit LE); len 0 = keep-alive
 *  The token comes on the helper's command line, so only the phone that started it can play. */
public final class SpeakerWire {
    private SpeakerWire() {}

    public static final int VERSION = 1;
    public static final int RAW = 0, OPUS = 1, AAC = 2;
    public static final int TOKEN = 16, MAX_CSD = 4096, MAX_PACKET = 256 * 1024;
    public static final String MAGIC = "FLSP";

    public static final class Header {
        public int codec, rate, channels, maxLagMs;
        public byte[] token;
        public byte[][] csd;
    }

    /** The TV's first line: which decoders it has. */
    public static String hello(boolean opus, boolean aac) {
        return MAGIC + " " + VERSION + " raw" + (opus ? ",opus" : "") + (aac ? ",aac" : "") + "\n";
    }

    public static String mime(int codec) {
        return codec == OPUS ? "audio/opus" : codec == AAC ? "audio/mp4a-latm" : null;
    }

    public static Header readHeader(DataInputStream in) throws IOException {
        byte[] m = new byte[4];
        in.readFully(m);
        if (!MAGIC.equals(new String(m, StandardCharsets.US_ASCII))) throw new IOException("not FlingPort");
        int v = in.readUnsignedByte();
        if (v != VERSION) throw new IOException("version " + v);
        Header h = new Header();
        h.token = new byte[TOKEN];
        in.readFully(h.token);
        h.codec = in.readUnsignedByte();
        if (h.codec > AAC) throw new IOException("codec " + h.codec);
        h.rate = in.readInt();
        if (h.rate < 8000 || h.rate > 96000) throw new IOException("rate " + h.rate);
        h.channels = in.readUnsignedByte();
        if (h.channels < 1 || h.channels > 2) throw new IOException("channels " + h.channels);
        h.maxLagMs = in.readUnsignedShort();
        int n = in.readUnsignedByte();
        if (n > 3) throw new IOException("csd " + n);
        h.csd = new byte[n][];
        for (int i = 0; i < n; i++) {
            int len = in.readInt();
            if (len < 0 || len > MAX_CSD) throw new IOException("csd length " + len);
            h.csd[i] = new byte[len];
            in.readFully(h.csd[i]);
        }
        return h;
    }

    /** One packet's length; -1 at a clean end of the stream. */
    public static int readLength(DataInputStream in) throws IOException {
        int b0 = in.read();
        if (b0 < 0) return -1;
        int len = (b0 << 24) | (in.readUnsignedByte() << 16) | (in.readUnsignedByte() << 8) | in.readUnsignedByte();
        if (len < 0 || len > MAX_PACKET) throw new IOException("packet length " + len);
        return len;
    }

    public static boolean sameToken(byte[] a, byte[] b) {
        if (a == null || b == null || a.length != b.length) return false;
        int d = 0;
        for (int i = 0; i < a.length; i++) d |= a[i] ^ b[i];
        return d == 0;
    }

    /** The token from the command line (32 hex digits), or null. */
    public static byte[] token(String hex) {
        if (hex == null || hex.length() != TOKEN * 2) return null;
        byte[] t = new byte[TOKEN];
        for (int i = 0; i < TOKEN; i++) {
            int hi = Character.digit(hex.charAt(2 * i), 16), lo = Character.digit(hex.charAt(2 * i + 1), 16);
            if (hi < 0 || lo < 0) return null;
            t[i] = (byte) (hi << 4 | lo);
        }
        return t;
    }

    /** Sound waiting in the TV's player longer than the limit: this piece is skipped, so the
     *  delay never grows (the phone's and the TV's clocks drift apart; Wi‑Fi comes in bursts). */
    public static boolean late(long writtenFrames, long playedFrames, int rate, int maxLagMs) {
        return writtenFrames - playedFrames > (long) rate * maxLagMs / 1000;
    }
}
