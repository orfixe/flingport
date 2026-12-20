// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import app.fling.tv.SpeakerWire;

import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;

/** JVM self-check of "the TV as the phone's speaker" wire, no phone or TV needed:
 *    cd android && javac -d build/check src/app/fling/SpeakerProto.java tvtool/SpeakerWire.java \
 *      test/SpeakerCheck.java && java -ea -cp build/check app.fling.SpeakerCheck
 *  The phone's header read back by the TV's parser, the codec choice, Opus config → csd, the
 *  phone's drop-oldest queue and the TV's lag limit. Real capture / playback is not checked here. */
public final class SpeakerCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS SpeakerCheck " + SpeakerCheck.checks + " " + SpeakerCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) throws Exception {
        pick();
        header();
        packets();
        opus();
        queue();
        lag();
        System.out.println(failures == 0 ? "SpeakerCheck: all " + checks + " checks passed" : "SpeakerCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static void eq(String what, Object got, Object want) {
        check(what + " — got " + got + ", want " + want, want == null ? got == null : want.equals(got));
    }

    private static void pick() {
        String all = SpeakerWire.hello(true, true), aacOnly = SpeakerWire.hello(false, true), none = SpeakerWire.hello(false, false);
        eq("hello", all, "FLSP 1 raw,opus,aac\n");
        eq("opus both", SpeakerProto.pick(all, true, true), SpeakerProto.OPUS);
        eq("phone no opus", SpeakerProto.pick(all, false, true), SpeakerProto.AAC);
        eq("tv no opus", SpeakerProto.pick(aacOnly, true, true), SpeakerProto.AAC);
        eq("nothing common", SpeakerProto.pick(none, true, true), SpeakerProto.RAW);
        eq("phone nothing", SpeakerProto.pick(all, false, false), SpeakerProto.RAW);
        eq("not the helper", SpeakerProto.pick("/system/bin/sh: app_process: not found", true, true), null);
        eq("other version", SpeakerProto.pick("FLSP 2 raw,opus", true, true), null);
        eq("null", SpeakerProto.pick(null, true, true), null);
        eq("same numbers", SpeakerWire.OPUS + "," + SpeakerWire.AAC + "," + SpeakerWire.RAW + "," + SpeakerWire.VERSION + "," + SpeakerWire.TOKEN,
                SpeakerProto.OPUS + "," + SpeakerProto.AAC + "," + SpeakerProto.RAW + "," + SpeakerProto.VERSION + "," + SpeakerProto.TOKEN);
    }

    private static byte[] token() {
        byte[] t = new byte[16];
        for (int i = 0; i < 16; i++) t[i] = (byte) (i * 17 + 3);
        return t;
    }

    private static void header() throws Exception {
        byte[] t = token();
        byte[][] csd = {"OpusHead-ish".getBytes(StandardCharsets.US_ASCII), new byte[8], new byte[]{1, 2, 3, 4, 5, 6, 7, 8}};
        byte[] h = SpeakerProto.header(t, SpeakerProto.OPUS, 48000, 2, 90, csd);
        SpeakerWire.Header r = SpeakerWire.readHeader(new DataInputStream(new ByteArrayInputStream(h)));
        eq("codec", r.codec, SpeakerWire.OPUS);
        eq("rate", r.rate, 48000);
        eq("channels", r.channels, 2);
        eq("lag", r.maxLagMs, 90);
        eq("csd count", r.csd.length, 3);
        eq("csd 0", new String(r.csd[0], StandardCharsets.US_ASCII), "OpusHead-ish");
        eq("csd 2", r.csd[2][7], (byte) 8);
        check("token", SpeakerWire.sameToken(r.token, t));
        eq("token from hex", SpeakerWire.sameToken(SpeakerWire.token(SpeakerProto.hex(t)), t), true);
        eq("bad hex", SpeakerWire.token("zz"), null);
        check("other token", !SpeakerWire.sameToken(r.token, new byte[16]));
        SpeakerWire.Header raw = SpeakerWire.readHeader(new DataInputStream(new ByteArrayInputStream(
                SpeakerProto.header(t, SpeakerProto.RAW, 44100, 1, 250, null))));
        eq("raw no csd", raw.csd.length, 0);
        eq("raw mime", SpeakerWire.mime(raw.codec), null);
        eq("aac mime", SpeakerWire.mime(SpeakerWire.AAC), "audio/mp4a-latm");
        byte[] bad = h.clone();
        bad[0] = 'X';
        check("bad magic refused", throwsIo(bad));
        byte[] badRate = SpeakerProto.header(t, SpeakerProto.AAC, 1, 2, 90, null);
        check("bad rate refused", throwsIo(badRate));
        check("truncated refused", throwsIo(java.util.Arrays.copyOf(h, 20)));
    }

    private static boolean throwsIo(byte[] b) {
        try { SpeakerWire.readHeader(new DataInputStream(new ByteArrayInputStream(b))); return false; }
        catch (IOException e) { return true; }
    }

    private static void packets() throws Exception {
        byte[] d = {9, 8, 7};
        java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
        o.write(SpeakerProto.packet(d, 0, 3));
        o.write(SpeakerProto.KEEP_ALIVE);
        o.write(SpeakerProto.packet(new byte[300], 0, 300));
        DataInputStream in = new DataInputStream(new ByteArrayInputStream(o.toByteArray()));
        eq("len 3", SpeakerWire.readLength(in), 3);
        in.skipBytes(3);
        eq("keep-alive", SpeakerWire.readLength(in), 0);
        eq("len 300", SpeakerWire.readLength(in), 300);
        in.skipBytes(300);
        eq("end", SpeakerWire.readLength(in), -1);
        byte[] huge = {0x7f, 0, 0, 0};
        boolean refused = false;
        try { SpeakerWire.readLength(new DataInputStream(new ByteArrayInputStream(huge))); } catch (IOException e) { refused = true; }
        check("huge packet refused", refused);
    }

    private static byte[] opusHead(int preSkip) {
        ByteBuffer b = ByteBuffer.allocate(19).order(ByteOrder.LITTLE_ENDIAN);
        b.put("OpusHead".getBytes(StandardCharsets.US_ASCII)).put((byte) 1).put((byte) 2).putShort((short) preSkip)
                .putInt(48000).putShort((short) 0).put((byte) 0);
        return b.array();
    }

    private static byte[] block(String id, byte[] body) {
        ByteBuffer b = ByteBuffer.allocate(16 + body.length).order(ByteOrder.LITTLE_ENDIAN);
        b.put(id.getBytes(StandardCharsets.US_ASCII)).putLong(body.length).put(body);
        return b.array();
    }

    private static long le(byte[] b) { return ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN).getLong(); }

    private static void opus() throws Exception {
        // Android 10+: the three blocks
        byte[] head = opusHead(312);
        java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
        o.write(block("AOPUSHDR", head));
        o.write(block("AOPUSDLY", ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(6_500_000L).array()));
        o.write(block("AOPUSPRL", ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(80_000_000L).array()));
        byte[][] c = SpeakerProto.opusCsd(o.toByteArray());
        check("wrapped parsed", c != null && c.length == 3);
        if (c != null) {
            check("csd-0 is OpusHead", java.util.Arrays.equals(c[0], head));
            eq("csd-1 delay", le(c[1]), 6_500_000L);
            eq("csd-2 preroll", le(c[2]), 80_000_000L);
        }
        // only the header block: delay from pre-skip
        byte[][] c2 = SpeakerProto.opusCsd(block("AOPUSHDR", head));
        check("header block only", c2 != null);
        if (c2 != null) {
            eq("delay from pre-skip", le(c2[1]), 312 * 1_000_000_000L / 48000);
            eq("default preroll", le(c2[2]), SpeakerProto.OPUS_PREROLL_NS);
        }
        // a bare OpusHead
        byte[][] c3 = SpeakerProto.opusCsd(head);
        check("bare OpusHead", c3 != null && java.util.Arrays.equals(c3[0], head));
        eq("garbage", SpeakerProto.opusCsd(new byte[]{1, 2, 3}), null);
        eq("null", SpeakerProto.opusCsd(null), null);
        byte[] cut = java.util.Arrays.copyOf(block("AOPUSHDR", head), 20);
        eq("cut short", SpeakerProto.opusCsd(cut), null);
    }

    private static void queue() throws Exception {
        SpeakerProto.Queue q = new SpeakerProto.Queue(100_000);       // 100 ms
        for (int i = 0; i < 10; i++) q.offer(new byte[]{(byte) i}, 20_000);
        eq("kept 100 ms", q.queuedUs(), 100_000L);
        eq("dropped the oldest", q.droppedUs(), 100_000L);
        eq("oldest left is #5", q.take(0)[0], (byte) 5);
        eq("now 80 ms", q.queuedUs(), 80_000L);
        SpeakerProto.Queue big = new SpeakerProto.Queue(10_000);
        big.offer(new byte[]{42}, 50_000);                            // longer than the limit alone: still kept
        eq("one long packet kept", big.take(0)[0], (byte) 42);
        eq("empty: null", big.take(10), null);
        big.close();
        big.offer(new byte[]{1}, 1);
        eq("closed: nothing", big.take(0), null);
    }

    private static void lag() {
        eq("in time", SpeakerWire.late(4800, 0, 48000, 150), false);       // 100 ms waiting
        eq("too late", SpeakerWire.late(9600, 0, 48000, 150), true);        // 200 ms waiting
        eq("caught up", SpeakerWire.late(96000, 91200, 48000, 150), false);
    }
}
