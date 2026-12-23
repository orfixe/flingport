// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.drawable.Icon;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.security.SecureRandom;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** The TV as the phone's speaker (issue #4): music and game sound of the phone plays on an Android TV.
 *
 *  Android 10+ lets an app capture what other apps play (AudioPlaybackCaptureConfiguration) once
 *  the person agrees in the system's "start recording / casting" dialog — every session, it can't
 *  be skipped. Only USAGE_MEDIA and USAGE_GAME are taken: calls, ringtones, notifications, alarms
 *  and the system's own sounds stay on the phone. Apps that forbid capture
 *  (android:allowAudioPlaybackCapture="false", most DRM video apps) give nothing.
 *
 *  The sound is encoded on the phone (Opus 20 ms frames, else AAC; plain PCM if neither side has
 *  them) and goes over ADB — the same Wi‑Fi debugging LIVE uses, no open network port — to a small
 *  helper on the TV (tvtool/Speaker.java in tv-icons.dex, run with app_process), which decodes it
 *  with the TV's MediaCodec and plays it as the TV's own media sound. A queue on each side drops the
 *  oldest sound when Wi‑Fi stalls, so the delay stays near the chosen limit instead of growing.
 *  Video watched on the phone will be out of sync with its sound: this is for music and games. */
@android.annotation.TargetApi(29)
public class SpeakerService extends Service {
    static final String A_START = "app.fling.speaker.START", A_STOP = "app.fling.speaker.STOP";
    private static final String CHANNEL = "tv-speaker";
    private static final int ID = 5;
    private static final int RATE = 48000, CHANNELS = 2, CHUNK_FRAMES = 960;   // 20 ms
    /** How far behind the phone the TV may play: games want it short, music wants no gaps. */
    static final int LAG_GAME_MS = 90, LAG_MUSIC_MS = 250;

    static volatile boolean running;
    static volatile String runningHost;

    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile boolean stopping;
    private String host, name, status;
    private int lagMs = LAG_MUSIC_MS;
    private boolean mute;
    private MediaProjection projection;
    private Thread worker;
    private volatile AdbLink link;
    private volatile AudioRecord rec;
    private volatile MediaCodec enc;
    private volatile Thread capturing;
    private SpeakerProto.Queue queue;
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;
    private int mutedFrom = -1;
    private int codec = -1;                                        // what the phone's sound is encoded as; -1: not recording yet
    private byte[][] config;                                       // the encoder's own packet, which every connection starts with
    /** Tries after the connection dropped while it played: the phone keeps recording, the TV gets what comes next. */
    private static final int TRIES = 6;
    private int tries;
    private boolean played;                                        // the TV has taken the sound at least once
    private String lastHelperLine;

    /** After the person agreed in the system dialog: from MainActivity. */
    static void start(Context c, String host, String name, int resultCode, Intent data, boolean game, boolean mute) {
        c.startForegroundService(new Intent(c, SpeakerService.class).setAction(A_START)
                .putExtra("host", host).putExtra("name", name).putExtra("code", resultCode).putExtra("data", data)
                .putExtra("game", game).putExtra("mute", mute));
    }

    static void stop(Context c) {
        if (running) c.startService(new Intent(c, SpeakerService.class).setAction(A_STOP));
    }

    /** The phone can do it at all: Android 10+ (playback capture). */
    static boolean supported() { return Build.VERSION.SDK_INT >= 29; }

    @Override public void onCreate() {
        super.onCreate();
        L.init(this);
        NotificationChannel ch = new NotificationChannel(CHANNEL, L.t("Звук телефона на ТВ"), NotificationManager.IMPORTANCE_LOW);
        ch.setShowBadge(false);
        getSystemService(NotificationManager.class).createNotificationChannel(ch);
    }

    @Override public int onStartCommand(Intent i, int flags, int startId) {
        String a = i == null ? null : i.getAction();
        if (!A_START.equals(a)) {                                  // Stop (the notification, MainActivity)
            finish(null);
            return START_NOT_STICKY;
        }
        if (running) {                                             // already playing: the new consent isn't needed
            foreground();
            return START_NOT_STICKY;
        }
        host = i.getStringExtra("host");
        name = i.getStringExtra("name");
        lagMs = i.getBooleanExtra("game", false) ? LAG_GAME_MS : LAG_MUSIC_MS;
        mute = i.getBooleanExtra("mute", true);
        status = L.t("Подключаюсь к ТВ…");
        if (!foreground() || !supported()) {
            finish(null);
            return START_NOT_STICKY;
        }
        Intent data = i.getParcelableExtra("data");
        int code = i.getIntExtra("code", 0);
        try {
            projection = getSystemService(MediaProjectionManager.class).getMediaProjection(code, data);
        } catch (Exception e) {
            Diag.log("speaker", "projection: " + e);
        }
        if (host == null || projection == null) { finish(L.t("Android не дал записать звук")); return START_NOT_STICKY; }
        projection.registerCallback(new MediaProjection.Callback() {
            @Override public void onStop() { main.post(() -> finish(null)); }   // stopped from the system's chip
        }, main);
        running = true;
        runningHost = host;
        hold(true);
        worker = new Thread(this::run, "speaker");
        worker.start();
        return START_NOT_STICKY;
    }

    /** Must come before getMediaProjection (Android 14). The microphone type keeps the capture
     *  going with the screen off; without it (refused) the media projection type alone. */
    private boolean foreground() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                startForeground(ID, build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION | ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
                return true;
            } catch (Exception e) {
                Diag.log("speaker", "foreground with microphone refused: " + e);
            }
        }
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(ID, build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            else startForeground(ID, build());
            return true;
        } catch (Exception e) {
            Diag.log("speaker", "foreground refused: " + e);
            return false;
        }
    }

    @Override public void onDestroy() {
        finish(null);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent i) { return null; }

    // ------------------------------------------------------------ the pipeline

    private void run() {
        while (!stopping) {
            long from = android.os.SystemClock.elapsedRealtime();
            try {
                play();
                return;
            } catch (Exception e) {
                if (stopping) return;
                Diag.log("speaker", String.valueOf(e));
                if (android.os.SystemClock.elapsedRealtime() - from > 15000) tries = 0;       // it played well in between
                if (!played || tries >= TRIES) {                   // never played, or the TV stays away
                    String why = Scrcpy.message(e, host, 5555, false);
                    main.post(() -> finish(L.f("Звук на ТВ остановлен: %s", why)));
                    return;
                }
                AdbLink l = link;
                link = null;
                if (l != null) l.close();
                status(L.t("Переподключение…"));
                try { Thread.sleep(Math.min(8000, 1000L << tries++)); } catch (InterruptedException i) { return; }
            }
        }
    }

    /** One connection to the TV, until it ends: returns when stopped, throws when the TV is lost. */
    private void play() throws Exception {
        lastHelperLine = null;
        SecureRandom rnd = new SecureRandom();
        byte[] token = new byte[SpeakerProto.TOKEN];
        rnd.nextBytes(token);
        byte[] id = new byte[4];
        rnd.nextBytes(id);
        String sock = "fling-speaker-" + SpeakerProto.hex(id);
        AdbLink l = AdbLink.open(new Adb(this), host, 5555);
        link = l;
        if (stopping) { l.close(); return; }                       // stopped while connecting
        String cmd = TvIcons.helper(this, l, host, "Speaker", sock + " " + SpeakerProto.hex(token));
        AdbLink.Stream shell = l.open("shell:" + cmd, 5000);
        daemon(() -> drainShell(shell), "speaker-log");
        AdbLink.Stream s = connect(l, shell, "localabstract:" + sock);
        String hello = line(s);
        if (codec < 0) {
            boolean opus = encoder("audio/opus"), aac = encoder(MediaFormat.MIMETYPE_AUDIO_AAC);
            Integer pick = SpeakerProto.pick(hello, opus, aac);
            if (pick == null) throw new Scrcpy.Said(L.t("Помощник на ТВ устарел — обновите FlingPort"));
            queue = new SpeakerProto.Queue(Math.max(lagMs, 120) * 1000L);
            final byte[][][] csd = new byte[1][][];
            final CountDownLatch ready = new CountDownLatch(1);
            int used = startCapture(pick, csd, ready);
            if (used != SpeakerProto.RAW && !ready.await(3, TimeUnit.SECONDS)) throw new IOException("encoder gave no config");
            codec = used;
            config = csd[0] == null ? new byte[0][] : csd[0];
        }
        s.write(SpeakerProto.header(token, codec, RATE, CHANNELS, lagMs, codec == SpeakerProto.RAW ? null : config));
        String answer = line(s);
        if (!"OK".equals(answer)) throw new Scrcpy.Said(L.f("ТВ не может играть звук: %s", answer == null ? "?" : answer.replaceFirst("^ERR ", "")));
        played = true;
        if (mute) muteSpeaker(true);
        status(L.f("Играет на ТВ · %s", SpeakerProto.name(codec)));
        Diag.log("speaker", "playing " + SpeakerProto.name(codec) + " lag " + lagMs + " ms");
        while (!stopping) {
            byte[] p = queue.take(2000);
            if (stopping) break;
            if (!s.isOpen()) throw new Scrcpy.Said(L.t("ТВ закрыл соединение"));
            s.write(p != null ? p : SpeakerProto.KEEP_ALIVE);
        }
    }

    /** The helper makes its socket a moment after it starts: ask every 50 ms, for 10 s at most. */
    private AdbLink.Stream connect(AdbLink l, AdbLink.Stream shell, String service) throws Exception {
        IOException last = null;
        for (int i = 0; i < 200 && !stopping; i++) {
            if (!shell.isOpen()) break;
            try { return l.open(service, 3000); } catch (IOException e) { last = e; }
            Thread.sleep(50);
        }
        Thread.sleep(300);
        throw new IOException(lastHelperLine != null ? lastHelperLine : last != null ? last.getMessage() : "helper didn't start");
    }

    private static String line(AdbLink.Stream s) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int c; (c = s.in.read()) >= 0 && c != '\n'; ) { if (b.size() > 400) break; b.write(c); }
        return b.size() == 0 ? null : b.toString("UTF-8").trim();
    }

    private void drainShell(AdbLink.Stream shell) {
        StringBuilder cur = new StringBuilder();
        try {
            for (int c; (c = shell.in.read()) >= 0; ) {
                if (c == '\n' || c == '\r') {
                    String l = cur.toString().trim();
                    if (!l.isEmpty()) { lastHelperLine = l.replaceFirst("^speaker: ", ""); Diag.log("speaker-tv", l); }
                    cur.setLength(0);
                } else if (cur.length() < 500) cur.append((char) c);
            }
        } catch (IOException ignored) {}
    }

    /** An encoder for this type on the phone. */
    private static boolean encoder(String mime) {
        try {
            for (MediaCodecInfo ci : new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()) {
                if (!ci.isEncoder()) continue;
                for (String t : ci.getSupportedTypes()) if (t.equalsIgnoreCase(mime)) return true;
            }
        } catch (Exception ignored) {}
        return false;
    }

    /** Starts recording and encoding; returns the codec really used (PCM when the encoder fails). */
    @android.annotation.SuppressLint("MissingPermission")    // MainActivity asks for RECORD_AUDIO before the dialog
    private int startCapture(int codec, byte[][][] csd, CountDownLatch ready) throws Exception {
        AudioPlaybackCaptureConfiguration cfg = new AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                .build();
        AudioFormat fmt = new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_IN_STEREO).build();
        int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_STEREO, AudioFormat.ENCODING_PCM_16BIT);
        rec = new AudioRecord.Builder().setAudioPlaybackCaptureConfig(cfg).setAudioFormat(fmt)
                .setBufferSizeInBytes(Math.max(min, CHUNK_FRAMES * 4 * 4)).build();
        if (rec.getState() != AudioRecord.STATE_INITIALIZED) throw new Scrcpy.Said(L.t("Android не дал записать звук"));
        int used = codec;
        if (codec != SpeakerProto.RAW) {
            try {
                String mime = codec == SpeakerProto.OPUS ? "audio/opus" : MediaFormat.MIMETYPE_AUDIO_AAC;
                MediaFormat f = MediaFormat.createAudioFormat(mime, RATE, CHANNELS);
                f.setInteger(MediaFormat.KEY_BIT_RATE, codec == SpeakerProto.OPUS ? 128_000 : 192_000);
                if (codec == SpeakerProto.AAC) f.setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC);
                f.setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, CHUNK_FRAMES * 4 * 2);
                enc = MediaCodec.createEncoderByType(mime);
                enc.configure(f, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
                enc.start();
            } catch (Exception e) {
                Diag.log("speaker", "encoder " + codec + ": " + e + " — PCM");
                if (enc != null) try { enc.release(); } catch (Exception ignored) {}
                enc = null;
                used = SpeakerProto.RAW;
            }
        }
        rec.startRecording();
        final int u = used;
        Thread t = new Thread(() -> capture(u, csd, ready), "speaker-capture");
        t.setDaemon(true);
        capturing = t;
        t.start();
        return used;
    }

    private void capture(int codec, byte[][][] csd, CountDownLatch ready) {
        byte[] pcm = new byte[CHUNK_FRAMES * 4];
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        long frames = 0;
        long frameUs = codec == SpeakerProto.AAC ? 1024L * 1_000_000 / RATE : 20_000;
        final AudioRecord rec = this.rec;
        final MediaCodec enc = this.enc;
        try {
            if (rec == null) return;
            while (!stopping) {
                int n = rec.read(pcm, 0, pcm.length);
                if (n < 0) throw new IOException("AudioRecord " + n);
                if (n == 0) continue;
                if (enc == null) {
                    queue.offer(SpeakerProto.packet(pcm, 0, n), n / 4 * 1_000_000L / RATE);
                    continue;
                }
                int ix = enc.dequeueInputBuffer(10_000);
                if (ix >= 0) {
                    ByteBuffer ib = enc.getInputBuffer(ix);
                    ib.clear();
                    int len = Math.min(n, ib.remaining());
                    ib.put(pcm, 0, len);
                    enc.queueInputBuffer(ix, 0, len, frames * 1_000_000L / RATE, 0);
                    frames += len / 4;
                }
                for (int ox; (ox = enc.dequeueOutputBuffer(info, 0)) >= 0 || ox == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED; ) {
                    if (ox < 0) continue;
                    ByteBuffer ob = enc.getOutputBuffer(ox);
                    byte[] b = new byte[info.size];
                    ob.position(info.offset);
                    ob.get(b);
                    enc.releaseOutputBuffer(ox, false);
                    if ((info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) != 0) {
                        if (csd[0] == null) {
                            csd[0] = codec == SpeakerProto.OPUS ? SpeakerProto.opusCsd(b) : new byte[][]{b};
                            if (csd[0] != null) ready.countDown();
                            else Diag.log("speaker", "opus config not understood: " + b.length + " bytes");
                        }
                        continue;
                    }
                    if (b.length > 0 && ready.getCount() == 0) queue.offer(SpeakerProto.packet(b, 0, b.length), frameUs);
                }
            }
        } catch (Exception e) {
            if (!stopping) {
                Diag.log("speaker", "capture: " + e);
                String why = e.getMessage();
                main.post(() -> finish(L.f("Звук на ТВ остановлен: %s", why)));
            }
        } finally {                                                // this thread owns them while it runs
            releaseCapture();
        }
    }

    private synchronized void releaseCapture() {
        AudioRecord r = rec;
        MediaCodec c = enc;
        rec = null;
        enc = null;
        if (r != null) { try { r.stop(); } catch (Exception ignored) {} try { r.release(); } catch (Exception ignored) {} }
        if (c != null) { try { c.stop(); } catch (Exception ignored) {} try { c.release(); } catch (Exception ignored) {} }
    }

    // ------------------------------------------------------------ the phone's own speaker

    /** The captured sound doesn't depend on the phone's volume (Android records it before the
     *  speaker's volume), so the phone's media volume goes to zero while the TV plays, and back after. */
    private synchronized void muteSpeaker(boolean on) {
        if (on && stopping) return;                                // stopped while connecting: finish() has already given the volume back
        AudioManager am = getSystemService(AudioManager.class);
        if (am == null) return;
        try {
            if (on && mutedFrom < 0) {
                mutedFrom = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                prefs().edit().putInt("speaker_muted_from", mutedFrom).apply();
                am.setStreamVolume(AudioManager.STREAM_MUSIC, 0, 0);
            } else if (!on && mutedFrom >= 0) {
                if (am.getStreamVolume(AudioManager.STREAM_MUSIC) == 0) am.setStreamVolume(AudioManager.STREAM_MUSIC, mutedFrom, 0);
                mutedFrom = -1;
                prefs().edit().remove("speaker_muted_from").apply();
            }
        } catch (Exception e) {
            Diag.log("speaker", "volume: " + e);                  // Do Not Disturb can refuse it: the phone stays as it was
        }
    }

    /** FlingPort was killed while the phone was muted for the TV: its volume comes back on the next start. */
    static void restoreVolume(Context c) {
        SharedPreferences p = c.getSharedPreferences("fling", Context.MODE_PRIVATE);
        int v = p.getInt("speaker_muted_from", -1);
        if (v < 0 || running) return;
        p.edit().remove("speaker_muted_from").apply();
        try {
            AudioManager am = c.getSystemService(AudioManager.class);
            if (am != null && am.getStreamVolume(AudioManager.STREAM_MUSIC) == 0) am.setStreamVolume(AudioManager.STREAM_MUSIC, v, 0);
        } catch (Exception ignored) {}
    }

    private SharedPreferences prefs() { return getSharedPreferences("fling", MODE_PRIVATE); }

    // ------------------------------------------------------------ the end, the notification

    private void finish(String error) {
        boolean was = running || projection != null;
        stopping = true;
        running = false;
        runningHost = null;
        if (queue != null) queue.close();
        Thread t = capturing;
        if (t == null || !t.isAlive()) releaseCapture();           // else the capture thread lets them go (stopping)
        Thread w = worker;
        if (w != null && w != Thread.currentThread()) w.interrupt();          // it may be waiting to try again
        AdbLink l = link;
        link = null;
        if (l != null) l.close();                                  // the helper on the TV sees the socket go and exits
        if (projection != null) { try { projection.stop(); } catch (Exception ignored) {} projection = null; }
        muteSpeaker(false);
        hold(false);
        stopForeground(STOP_FOREGROUND_REMOVE);
        if (error != null && was) {
            Diag.log("speaker", error);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.notify(ID + 1000, new Notification.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_tile)
                    .setContentTitle(L.t("Звук телефона на ТВ")).setContentText(error)
                    .setStyle(new Notification.BigTextStyle().bigText(error)).setAutoCancel(true).build());
        }
        stopSelf();
    }

    private void hold(boolean on) {
        try {
            if (on) {
                wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "flingport:speaker");
                wake.acquire(6 * 3600_000L);
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                wifi = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "flingport:speaker");   // no Wi‑Fi power save gaps
                wifi.acquire();
            } else {
                if (wake != null && wake.isHeld()) wake.release();
                if (wifi != null && wifi.isHeld()) wifi.release();
                wake = null; wifi = null;
            }
        } catch (Exception e) {
            Diag.log("speaker", "locks: " + e);
        }
    }

    private void status(String s) {
        main.post(() -> {
            status = s;
            if (!running) return;
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.notify(ID, build());
        });
    }

    private Notification build() {
        String tv = name != null && !name.isEmpty() ? name : host == null ? "FlingPort" : host;
        Intent open = new Intent(this, Flingport.class).setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent stop = PendingIntent.getService(this, 97, new Intent(this, SpeakerService.class).setAction(A_STOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_n_volup)
                .setContentTitle(L.f("Звук телефона на «%s»", tv))
                .setContentText(status)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_SERVICE)
                .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
                .addAction(new Notification.Action.Builder(Icon.createWithResource(this, R.drawable.ic_n_stop), L.t("Остановить"), stop).build())
                .build();
    }

    private static void daemon(Runnable r, String name) {
        Thread t = new Thread(r, name);
        t.setDaemon(true);
        t.start();
    }
}
