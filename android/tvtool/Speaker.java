// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.Build;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/** The TV as the phone's speaker (issue #4): app_process as the shell user, from tv-icons.dex.
 *    Speaker <socket name> <token hex>
 *  Listens on the abstract socket (reached only through ADB: `localabstract:<name>`), takes one
 *  phone, decodes its music / game sound (Opus or AAC with the TV's own MediaCodec, or plain PCM)
 *  and plays it through the TV's speakers at the TV's own volume. The wire: SpeakerWire.
 *  Nothing on the TV is changed; it exits when the phone goes, or after 20 s with no phone. */
public final class Speaker {
    private static AudioTrack track;
    private static int trackRate, trackChannels;
    private static long written, dropped;
    private static volatile boolean connected;

    public static void main(String[] args) {
        try {
            android.os.Looper.prepareMainLooper();
        } catch (Throwable ignored) {}
        if (args.length < 2 || SpeakerWire.token(args[1]) == null) { log("usage: Speaker <name> <token>"); System.exit(2); }
        try {
            run(args[0], SpeakerWire.token(args[1]));
        } catch (Throwable t) {
            log("error: " + t);
        }
        if (track != null) try { track.release(); } catch (Throwable ignored) {}
        log("bye, dropped " + dropped + " frames");
        System.exit(0);
    }

    private static void log(String s) {
        System.out.println("speaker: " + s);
        System.out.flush();
    }

    private static void run(String name, byte[] token) throws Exception {
        LocalServerSocket server = new LocalServerSocket(name);
        Thread guard = new Thread(new Runnable() {                // nobody came: don't linger
            @Override public void run() {
                try { Thread.sleep(20000); } catch (InterruptedException ignored) {}
                if (!connected) { log("no phone came"); System.exit(0); }
            }
        });
        guard.setDaemon(true);
        guard.start();
        log("listening");
        LocalSocket s = server.accept();
        connected = true;
        try { server.close(); } catch (IOException ignored) {}    // one phone only
        s.setSoTimeout(10000);                                    // the phone sends at least a keep-alive every 2 s
        DataInputStream in = new DataInputStream(s.getInputStream());
        OutputStream out = s.getOutputStream();
        out.write(SpeakerWire.hello(has("audio/opus"), has("audio/mp4a-latm")).getBytes(StandardCharsets.US_ASCII));
        out.flush();
        SpeakerWire.Header h = SpeakerWire.readHeader(in);
        if (!SpeakerWire.sameToken(token, h.token)) {
            out.write("ERR token\n".getBytes(StandardCharsets.US_ASCII));
            throw new IOException("wrong token");
        }
        MediaCodec dec = null;
        try {
            String mime = SpeakerWire.mime(h.codec);
            if (mime != null) {
                MediaFormat f = MediaFormat.createAudioFormat(mime, h.rate, h.channels);
                for (int i = 0; i < h.csd.length; i++) f.setByteBuffer("csd-" + i, ByteBuffer.wrap(h.csd[i]));
                dec = MediaCodec.createDecoderByType(mime);
                dec.configure(f, null, null, 0);
                dec.start();
            }
            openTrack(h.rate, h.channels);
        } catch (Throwable t) {
            out.write(("ERR " + t.getClass().getSimpleName() + ": " + t.getMessage() + "\n").getBytes(StandardCharsets.UTF_8));
            out.flush();
            throw t;
        }
        out.write("OK\n".getBytes(StandardCharsets.US_ASCII));
        out.flush();
        log("playing " + (mime(h.codec)) + " " + h.rate + " Hz x" + h.channels + ", lag at most " + h.maxLagMs + " ms");

        byte[] buf = new byte[SpeakerWire.MAX_PACKET];
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        long pts = 0;
        for (int len; (len = SpeakerWire.readLength(in)) >= 0; ) {
            if (len == 0) continue;                               // keep-alive
            in.readFully(buf, 0, len);
            if (dec == null) {                                    // PCM 16-bit as it is
                play(buf, 0, len, h.maxLagMs);
                continue;
            }
            int ix = dec.dequeueInputBuffer(20000);
            if (ix >= 0) {
                ByteBuffer ib = input(dec, ix);
                ib.clear();
                ib.put(buf, 0, Math.min(len, ib.remaining()));
                dec.queueInputBuffer(ix, 0, Math.min(len, ib.capacity()), pts, 0);
                pts += 20000;
            }
            for (int ox; (ox = dec.dequeueOutputBuffer(info, 0)) != MediaCodec.INFO_TRY_AGAIN_LATER; ) {
                if (ox == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat of = dec.getOutputFormat();
                    int r = of.getInteger(MediaFormat.KEY_SAMPLE_RATE), c = of.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    if (r != trackRate || c != trackChannels) openTrack(r, c);
                    continue;
                }
                if (ox < 0) continue;
                if (info.size > 0) {
                    ByteBuffer ob = output(dec, ox);
                    byte[] pcm = new byte[info.size];
                    ob.position(info.offset);
                    ob.get(pcm, 0, info.size);
                    play(pcm, 0, pcm.length, h.maxLagMs);
                }
                dec.releaseOutputBuffer(ox, false);
            }
        }
        log("phone stopped");
        if (dec != null) try { dec.stop(); dec.release(); } catch (Throwable ignored) {}
    }

    private static String mime(int codec) { String m = SpeakerWire.mime(codec); return m == null ? "pcm" : m; }

    @SuppressWarnings("deprecation")
    private static ByteBuffer input(MediaCodec c, int i) {
        return Build.VERSION.SDK_INT >= 21 ? c.getInputBuffer(i) : c.getInputBuffers()[i];
    }

    @SuppressWarnings("deprecation")
    private static ByteBuffer output(MediaCodec c, int i) {
        return Build.VERSION.SDK_INT >= 21 ? c.getOutputBuffer(i) : c.getOutputBuffers()[i];
    }

    /** A decoder for this type on the TV. */
    private static boolean has(String mime) {
        try {
            for (MediaCodecInfo ci : new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()) {
                if (ci.isEncoder()) continue;
                for (String t : ci.getSupportedTypes()) if (t.equalsIgnoreCase(mime)) return true;
            }
        } catch (Throwable ignored) {}
        return false;
    }

    /** The TV's media stream: its own volume keys and its own sound system (HDMI ARC, a soundbar). */
    private static void openTrack(int rate, int channels) {
        if (track != null) try { track.release(); } catch (Throwable ignored) {}
        int mask = channels == 1 ? AudioFormat.CHANNEL_OUT_MONO : AudioFormat.CHANNEL_OUT_STEREO;
        int min = AudioTrack.getMinBufferSize(rate, mask, AudioFormat.ENCODING_PCM_16BIT);
        int size = Math.max(min * 2, rate * channels * 2 / 2);          // half a second of room; the lag limit keeps it short
        AudioAttributes attrs = new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build();
        AudioFormat fmt = new AudioFormat.Builder().setSampleRate(rate).setChannelMask(mask)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build();
        AudioTrack t;
        if (Build.VERSION.SDK_INT >= 26) {
            t = new AudioTrack.Builder().setAudioAttributes(attrs).setAudioFormat(fmt).setBufferSizeInBytes(size)
                    .setTransferMode(AudioTrack.MODE_STREAM).setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY).build();
        } else {
            t = new AudioTrack(attrs, fmt, size, AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
        }
        if (t.getState() != AudioTrack.STATE_INITIALIZED) throw new IllegalStateException("AudioTrack not initialized");
        t.play();
        track = t;
        trackRate = rate;
        trackChannels = channels;
        written = 0;
    }

    private static void play(byte[] pcm, int off, int len, int maxLagMs) {
        AudioTrack t = track;
        int frames = len / (2 * trackChannels);
        long played = t.getPlaybackHeadPosition() & 0xFFFFFFFFL;
        if (SpeakerWire.late(written, played, trackRate, maxLagMs)) { dropped += frames; return; }
        int n = t.write(pcm, off, frames * 2 * trackChannels);
        if (n > 0) written += n / (2 * trackChannels);
    }
}
