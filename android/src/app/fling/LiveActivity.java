// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.TextWatcher;
import android.text.style.ForegroundColorSpan;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayDeque;
import java.util.List;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** LIVE: the TV screen on the phone (scrcpy over FlingPort's ADB, see Scrcpy) and a remote on top.
 *
 *  Touch rule on the video — one gesture, one TV key, always the same, overlay shown or not:
 *    tap = OK, swipe = arrow in that direction (held after the swipe = auto-repeat),
 *    press and hold = Back.
 *  The mini remote (Back, Home, arrows, volume, play/pause, keyboard, close) opens with the
 *  remote handle in the bottom corner. The phone's volume keys change the TV volume.
 *
 *  Extras: "host" (String), "port" (int, ADB port of the TV). */
public final class LiveActivity extends Activity implements SurfaceHolder.Callback {
    static final String EXTRA_HOST = "host", EXTRA_PORT = "port";

    private static final int REPEAT_FIRST_MS = 400, REPEAT_EVERY_MS = 110;
    private static final int MAX_RETRIES = 6;
    private static final int MAX_LOWER = 2;                     // adaptive quality: at most two steps down
    private static final int STALL_WINDOW_MS = 20_000, STALLS_TO_LOWER = 3, SETTLE_MS = 5000;
    // the dark-theme colours of Ui: LIVE is always on black, whatever the app theme
    private static final int GREEN = 0xFF30D158, ORANGE = 0xFFFF9F0A, RED = 0xFFFF453A;
    private static final int WHITE = 0xFFFFFFFF;
    /** Panels over the video: the theme's own (Monet) surface, see-through. */
    private int PANEL = 0xB3101012;

    private final Handler h = new Handler(Looper.getMainLooper());
    /** Control messages go out in order on one thread (socket writes never run on the main thread). */
    private final ExecutorService ctl = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "live-ctl");
        t.setDaemon(true);
        return t;
    });

    private Ui ui;
    private String host;
    private int port;

    // views
    private FrameLayout root, overlay;
    /** The three groups of keys: moved under the video when upright, to its sides when sideways. */
    private LinearLayout leftKeys, bottomKeys, below;
    private View dpadView;
    private boolean portrait;
    private AspectFrame frame;
    private SurfaceView video;
    private LinearLayout chipRow;
    /** Connecting, reconnecting, failed: over the picture while there is none. */
    private LinkCard card;
    private TextView chip, badge, hint;
    private ImageView handle, mouseKey;
    private View closeKey;
    private EditText kb;
    /** Mouse mode: the video is a touchpad for a HID mouse plugged into the TV (MouseGestures). */
    private boolean mouseOn;
    private MouseGestures mouse;

    // connection state (main thread only)
    private boolean resumed, surfaceReady;
    /** Selection changed/cleared while paused: no reconnect, no keys to another TV. */
    private boolean selectionClosed;
    private volatile int gen;                // bumps on every connect/disconnect; stale results are dropped
    private volatile Scrcpy.Session session;
    private VideoDecoder dec;
    private boolean tailscale;
    private int lower;                       // adaptive quality steps taken (0..MAX_LOWER)
    private int retries;
    private String lastError;
    private long connectedAt, lastReset;
    private int lastStalls, slowSeconds;
    private final ArrayDeque<Long> stallTimes = new ArrayDeque<>();

    // network changes
    private ConnectivityManager cm;
    private ConnectivityManager.NetworkCallback netCb;
    private Network currentNet;
    private boolean netKnown;

    // ------------------------------------------------------------ lifecycle

    /** Always dark: everything here lies on black, whatever theme the app and the phone have. */
    @Override protected void attachBaseContext(Context base) {
        super.attachBaseContext(base);
        android.content.res.Configuration c = new android.content.res.Configuration();
        c.uiMode = (base.getResources().getConfiguration().uiMode & ~android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                | android.content.res.Configuration.UI_MODE_NIGHT_YES;
        applyOverrideConfiguration(c);
    }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        super.onCreate(b);
        host = getIntent().getStringExtra(EXTRA_HOST);
        port = getIntent().getIntExtra(EXTRA_PORT, 5555);
        if (host == null || host.isEmpty()) { finish(); return; }
        ui = new Ui(this);
        PANEL = Ui.alpha(Ui.blend(ui.card, ui.tonal, 0.35f), 0.82f);
        Window w = getWindow();
        w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING
                | WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
        w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.BLACK));
        w.setStatusBarColor(Color.BLACK);
        w.setNavigationBarColor(Color.BLACK);
        setContentView(Ui.ltr(build()));
        arrange();
        cm = (ConnectivityManager) getApplicationContext().getSystemService(Context.CONNECTIVITY_SERVICE);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        immersive();
        registerNetwork();
        retries = 0;
        if (selectionClosed) return;                                // already stopped for a selection change
        boolean demo = BuildConfig.DEBUG && getIntent().getBooleanExtra("demo", false);
        String chosen = getSharedPreferences("fling", MODE_PRIVATE).getString("host", null);
        int act = LiveSelection.afterPause(host, chosen, demo);
        if (act != LiveSelection.KEEP) {
            stopForSelectionChange(act);
            return;
        }
        if (surfaceReady && session == null) connect(false);
    }

    /** Close LIVE for a cleared/changed TV: message + Close, no connect and no keys to the new one. */
    private void stopForSelectionChange(int why) {
        selectionClosed = true;
        Diag.log("live", why == LiveSelection.CLEARED ? "selection cleared" : "selection changed");
        releaseKey();
        hideKeyboard();
        if (kb != null) clearField();
        disconnect();
        if (atv != null) { atv.disconnect(); atv = null; }
        h.removeCallbacksAndMessages(null);                         // deferred reconnect / quality for the old TV
        String msg = why == LiveSelection.CLEARED
                ? L.t("ТВ больше не выбран. Закройте LIVE и откройте снова из пульта.")
                : L.t("Выбран другой ТВ. Закройте LIVE и откройте снова из пульта.");
        showError(msg, L.t("Закрыть"), this::finish);
    }

    @Override protected void onPause() {
        resumed = false;
        unregisterNetwork();
        hideKeyboard();
        disconnect();
        super.onPause();
    }

    @Override protected void onDestroy() {
        disconnect();
        if (atv != null) atv.disconnect();
        h.removeCallbacksAndMessages(null);
        ctl.shutdown();
        super.onDestroy();
    }

    /** Rotation without a restart (configChanges): the stream keeps going, the keys move. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        arrange();
    }

    /** Upright: video on top, the remote under it — always there, under the thumb.
     *  Sideways: the video fills the screen, the keys on its sides, shown / hidden by the remote button. */
    private void arrange() {
        android.content.res.Configuration cf = getResources().getConfiguration();
        float w = cf.screenWidthDp, high = cf.screenHeightDp, picture = w * 9 / 16;
        // upright only when the keys fit under the picture; a low window (split screen) has them over it
        portrait = high > w && high >= TOP_DP + picture + KEYS_DP + PAD_MIN_DP;
        for (View v : new View[]{leftKeys, dpadView, bottomKeys}) {
            if (v.getParent() != null) ((ViewGroup) v.getParent()).removeView(v);
        }
        FrameLayout.LayoutParams fl = (FrameLayout.LayoutParams) frame.getLayoutParams();
        if (portrait) {
            fl.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
            float room = high - picture - KEYS_DP - TOP_DP - insetTop / getResources().getDisplayMetrics().density;
            fl.topMargin = ui.dp(TOP_DP) + insetTop;                 // under the ✕ and the line with the delay
            leftKeys.setOrientation(LinearLayout.HORIZONTAL);
            below.addView(leftKeys, new LinearLayout.LayoutParams(-2, -2));
            int d = ui.dp(Math.max(PAD_MIN_DP, Math.min(232, room)));
            LinearLayout.LayoutParams dp = new LinearLayout.LayoutParams(d, d);
            dp.topMargin = dp.bottomMargin = ui.dp(room > 276 ? 22 : 8);
            below.addView(dpadView, dp);
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-2, -2);
            bp.bottomMargin = ui.dp(room > 276 ? 28 : 12);
            below.addView(bottomKeys, bp);
            below.setVisibility(View.VISIBLE);
            overlay.setVisibility(View.GONE);
            if (handle != null) handle.setVisibility(View.GONE);
        } else {
            fl.gravity = Gravity.CENTER;
            fl.topMargin = 0;
            leftKeys.setOrientation(LinearLayout.VERTICAL);
            FrameLayout.LayoutParams lpL = new FrameLayout.LayoutParams(-2, -2, Gravity.START | Gravity.CENTER_VERTICAL);
            lpL.leftMargin = ui.dp(16);
            overlay.addView(leftKeys, lpL);
            FrameLayout.LayoutParams lpD = dpadLp();
            if ((w - 292) / 2 < 168 + 40 + 6 && high / 2 + 84 > high - 82 - 6) {   // a small phone: above the row of keys, not over its end
                lpD.gravity = Gravity.END | Gravity.BOTTOM;
                lpD.bottomMargin = ui.dp(82 + 6);
                lpD.rightMargin = ui.dp(14);
            }
            overlay.addView(dpadView, lpD);
            FrameLayout.LayoutParams lpB = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            lpB.bottomMargin = ui.dp(14);
            overlay.addView(bottomKeys, lpB);
            below.setVisibility(View.GONE);
            if (handle != null && (session != null || (BuildConfig.DEBUG && getIntent().getBooleanExtra("demo", false)))) handle.setVisibility(View.VISIBLE);
        }
        frame.setLayoutParams(fl);
        float k = portrait ? 1 : Math.min(1, Math.min(high / 300, w / 480));   // a window lower than any phone: all of it smaller
        for (View v : new View[]{leftKeys, dpadView, bottomKeys}) { v.setScaleX(k); v.setScaleY(k); }
        for (View v : new View[]{leftKeys, dpadView, bottomKeys}) v.addOnLayoutChangeListener(edge);
    }

    /** Made smaller, each group stays at its own edge. */
    private final View.OnLayoutChangeListener edge = (v, l, t, r, b, ol, ot, or, ob) -> {
        v.setPivotX(v == leftKeys ? 0 : v == dpadView ? r - l : (r - l) / 2f);
        v.setPivotY(v == bottomKeys || v == dpadView && low(v) ? b - t : (b - t) / 2f);
    };

    private static boolean low(View v) {
        ViewGroup.LayoutParams p = v.getLayoutParams();
        return p instanceof FrameLayout.LayoutParams && (((FrameLayout.LayoutParams) p).gravity & Gravity.BOTTOM) == Gravity.BOTTOM;
    }

    /** The picture's top, both rows of keys with their gaps, and the smallest ring of arrows (dp). */
    private static final int TOP_DP = 64, KEYS_DP = 164, PAD_MIN_DP = 156;
    private int insetTop;

    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) immersive();
    }

    @Override public void surfaceCreated(SurfaceHolder sh) {
        surfaceReady = true;
        if (resumed && session == null) connect(false);
    }

    @Override public void surfaceChanged(SurfaceHolder sh, int format, int width, int height) {}

    /** The codec renders into this Surface: it must be released before this returns. */
    @Override public void surfaceDestroyed(SurfaceHolder sh) {
        surfaceReady = false;
        disconnect();
    }

    private void immersive() {
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 30) {
            w.setDecorFitsSystemWindows(false);
            w.getDecorView();                            // creates the decor: no controller before it
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            w.getDecorView().setSystemUiVisibility(legacyImmersiveFlags());
        }
    }

    @SuppressWarnings("deprecation")
    private static int legacyImmersiveFlags() {
        return View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN;
    }

    // ------------------------------------------------------------ connection

    private void connect(boolean again) {
        if (selectionClosed) return;
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("demo", false)) {   // debug builds: the keys only, no TV
            card.setVisibility(View.GONE);
            return;
        }
        if (!resumed || !surfaceReady) return;
        if (LiveSelection.unsuitableForLive(host)) {                // IR / empty: never open scrcpy
            stopForSelectionChange(LiveSelection.CHANGED);
            return;
        }
        disconnect();
        final int g = gen;
        showProgress(again ? L.t("Переподключение…") : L.t("Подключение…"));
        h.postDelayed(asking, 700);
        final int steps = lower;
        final boolean asked = ask;
        ask = false;
        Thread t = new Thread(() -> {
            try {
                boolean ts = Tailnet.isTailnetHost(host) || Tailnet.routedViaTailnet(host);
                Scrcpy.Options o = Scrcpy.Options.forNetwork(ts);
                // Many boxes encode H.264 in software only (8-19 frames/s, all cores busy) but H.265
                // in hardware (40-57 frames/s, half the delay): use the TV's hardware codec
                String codec = hwCodec(host);
                if (codec != null) o.codec = codec;
                pointerW = pointerWidth(host);                          // the mouse: counts per picture dp
                h.post(this::rescaleMouse);
                boolean soft = codec == null;                          // unknown or software: keep it small
                if (soft && !getSharedPreferences("fling", MODE_PRIVATE).getBoolean("live_sharp", false))
                    o.maxSize = Math.min(o.maxSize == 0 ? 800 : o.maxSize, 800);
                for (int i = 0; i < steps; i++) {
                    Scrcpy.Options l = o.lower();
                    if (l != null) o = l;
                }
                o.ask = asked;
                if (g != gen) return;                                  // a later try has its own question to the TV
                opening = o;
                Scrcpy.Session s = Scrcpy.open(this, host, port, o);
                h.post(() -> {
                    if (g != gen || !resumed || !surfaceReady) { closeQuietly(s); return; }
                    started(s, ts);
                });
            } catch (Exception e) {
                h.post(() -> { if (g == gen) failed(e, again); });
            }
        }, "live-connect");
        t.setDaemon(true);
        t.start();
    }

    /** "h264" or "h265": the codec this TV encodes in hardware (H.264 first: any phone decodes it),
     *  or null (only software ones, or unknown). Asked once per TV, then remembered; a failed
     *  H.265 start keeps that TV on small H.264 from then on (see failed()). */
    private String hwCodec(String tv) {
        android.content.SharedPreferences p = getSharedPreferences("fling", MODE_PRIVATE);
        String key = "live_hw:" + tv;
        if (p.contains(key)) { String v = p.getString(key, ""); return v.isEmpty() ? null : v; }
        String found = "";
        try {
            String out = new Adb(this).shell(tv, "dumpsys media.player");
            int i = out.indexOf("Encoder infos");
            boolean avcHw = false, hevcHw = false;
            if (i >= 0) {
                java.util.regex.Matcher m = java.util.regex.Pattern.compile("Encoder \"([^\"]+)\"").matcher(out.substring(i));
                while (m.find()) {
                    String n = m.group(1).toLowerCase(java.util.Locale.ROOT);
                    boolean soft = n.startsWith("c2.android.") || n.startsWith("omx.google.");
                    if (soft) continue;
                    if (n.contains("avc") || n.contains("h264")) avcHw = true;
                    if (n.contains("hevc") || n.contains("h265")) hevcHw = true;
                }
            }
            found = avcHw ? "h264" : hevcHw && phoneDecodes("video/hevc") ? "h265" : "";
            Diag.log("live", "TV encoders: h264 hw " + avcHw + ", h265 hw " + hevcHw + " -> " + (found.isEmpty() ? "h264 small" : found));
        } catch (Exception e) { return null; }                       // ask again next time
        p.edit().putString(key, found).apply();
        return found.isEmpty() ? null : found;
    }

    /** The width the TV's mouse pointer moves in: its display's physical pixels (`wm size`), not
     *  the UI's 1920 — on a 4K box one HID count is half a UI pixel. Asked once per TV. */
    private int pointerWidth(String tv) {
        android.content.SharedPreferences p = getSharedPreferences("fling", MODE_PRIVATE);
        String key = "live_pw:" + tv;
        int known = p.getInt(key, 0);
        if (known > 0) return known;
        try {
            String out = new Adb(this).shell(tv, "wm size");
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("Physical size: (\\d+)x(\\d+)").matcher(out);
            if (m.find()) {
                int w = Math.max(Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)));   // a TV is landscape
                if (w >= 640 && w <= 8192) {
                    p.edit().putInt(key, w).apply();
                    Diag.log("live", "TV pointer moves in " + w + " px across");
                    return w;
                }
            }
        } catch (Exception ignored) {}
        return 1920;
    }

    private volatile int pointerW = 1920;
    /** The next connection was asked for by the person after a refusal; what is being opened now. */
    private boolean ask;
    private volatile Scrcpy.Options opening;

    private void rescaleMouse() {
        if (frame == null || mouse == null) return;
        float wDp = frame.getWidth() / getResources().getDisplayMetrics().density;
        if (wDp > 50) mouse.scale = pointerW / wDp;
    }

    private static boolean phoneDecodes(String mime) {
        try {
            for (android.media.MediaCodecInfo ci : new android.media.MediaCodecList(android.media.MediaCodecList.REGULAR_CODECS).getCodecInfos())
                if (!ci.isEncoder()) for (String t : ci.getSupportedTypes()) if (t.equalsIgnoreCase(mime)) return true;
        } catch (Exception ignored) {}
        return false;
    }

    /** The TV shows "Allow debugging?" and LIVE waits for the answer: say so. */
    private final Runnable asking = new Runnable() {
        @Override public void run() {
            if (session != null || !resumed) return;
            if ("asking".equals(Adb.lastState)) card.busy(L.t("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить»."));
            h.postDelayed(this, 700);
        }
    };

    private void started(Scrcpy.Session s, boolean ts) {
        session = s;
        h.removeCallbacks(asking);
        dim(false);
        tailscale = ts;
        retries = 0;
        lastError = null;
        connectedAt = System.currentTimeMillis();
        lastStalls = 0;
        slowSeconds = 0;
        stallTimes.clear();
        if (mouseOn) plugMouse(s);                                 // a new server: plug the mouse in again
        Scrcpy.Header hd = s.header();
        frame.setAspect(hd.width, hd.height);
        dec = new VideoDecoder(s.video(), s.mime(), hd.width, hd.height,
                video.getHolder().getSurface(), new Events(gen, s));
        dec.start();
        card.setVisibility(View.GONE);
        handle.setVisibility(portrait ? View.GONE : View.VISIBLE);   // upright the keys are always under the video
        if (!portrait) showOverlay();                              // sideways: the keys shown from the start
        chipRow.setVisibility(View.VISIBLE);
        badge.setVisibility(ts ? View.VISIBLE : View.GONE);
        updateChip(null);
        h.removeCallbacks(tick);
        h.postDelayed(tick, 1000);
    }

    private void failed(Exception e, boolean auto) {
        disconnect();
        // only a refusal of the video itself: a TV that is off says nothing about its encoder
        boolean video = e instanceof VideoDecoder.CodecError || e instanceof Scrcpy.VideoError;
        boolean other = video && smallFromNow(String.valueOf(e.getMessage()));   // the next try takes H.264
        lastError = e instanceof VideoDecoder.CodecError
                ? L.t("Телефон не может показать видео с этого ТВ.") : Scrcpy.message(e, host, port, true);
        String st = Adb.lastState;
        boolean waits = "asking".equals(st) || "unauthorized".equals(st) || "unpaired".equals(st);   // the person's turn: asking on won't help
        if (other || auto && !waits && !(e instanceof VideoDecoder.CodecError)) scheduleReconnect(false);
        else showError(lastError);
    }

    /** A TV whose H.265 encoder or stream doesn't work: small H.264 for it from now on. False: it had H.264 already. */
    private boolean smallFromNow(String why) {
        SharedPreferences p = getSharedPreferences("fling", MODE_PRIVATE);
        if (!"h265".equals(p.getString("live_hw:" + host, null))) return false;
        p.edit().putString("live_hw:" + host, "").apply();
        Diag.log("live", "h265 failed: " + why);
        return true;
    }

    /** The control channel gave an error, or the TV went silent: connect again. */
    private void lost(Scrcpy.Session s) {
        h.post(() -> {
            if (session != s) return;
            Diag.log("live", "the TV went silent");
            lastError = L.t("Видео с ТВ прервалось.");
            scheduleReconnect(false);
        });
    }

    /** Closes the session and stops the decoder; the Surface is free when this returns. */
    private void disconnect() {
        releaseKey();                                              // while the channel is there: a key left down goes on repeating on the TV
        releaseVolume();
        if (atv != null) atv.typeDrop();
        own.broke();
        if (kb != null) clearField();                              // typed before the break: not sent over the next link
        h.removeCallbacks(longPress);
        h.removeCallbacks(asking);
        gen++;
        h.removeCallbacks(reconnect);
        h.removeCallbacks(tick);
        Scrcpy.Options wait = opening;
        opening = null;
        if (wait != null && session == null) wait.dropAsk();        // the TV's question, if it still shows, is for nobody now
        VideoDecoder d = dec;
        Scrcpy.Session s = session;
        dec = null;
        session = null;
        if (mouse != null) mouse.reset();                          // the mouse goes with the server
        if (s != null) closeAfterKeys(s);   // unblocks the decoder's read
        if (d != null) d.stop();
    }

    /** Lets the last messages (keys going up) out first, but doesn't wait for a TV that is gone. */
    private void closeAfterKeys(Scrcpy.Session s) {
        final java.util.concurrent.CountDownLatch sent = new java.util.concurrent.CountDownLatch(1);
        try { ctl.execute(sent::countDown); } catch (java.util.concurrent.RejectedExecutionException e) { sent.countDown(); }
        Thread t = new Thread(() -> {
            try { sent.await(400, java.util.concurrent.TimeUnit.MILLISECONDS); } catch (InterruptedException ignored) {}
            s.close();
        }, "live-close");
        t.setDaemon(true);
        t.start();
    }

    private static void closeQuietly(Scrcpy.Session s) {
        Thread t = new Thread(() -> { try { s.close(); } catch (Exception ignored) {} }, "live-close");
        t.setDaemon(true);
        t.start();
    }

    private final Runnable reconnect = () -> connect(true);

    /** Lost the stream: try again with backoff (1, 2, 4, 8 s …), then show the error. */
    private void scheduleReconnect(boolean soon) {
        disconnect();
        if (!resumed || selectionClosed) return;
        if (retries >= MAX_RETRIES) {
            showError(lastError != null ? lastError : L.t("Видео с ТВ прервалось."));
            return;
        }
        long delay = soon ? 500 : Math.min(8000, 1000L << retries);
        retries++;
        showProgress(L.t("Переподключение…"));
        h.postDelayed(reconnect, delay);
    }

    /** Decoder events, bound to one connection: events of an older one are ignored. */
    private final class Events implements VideoDecoder.Listener {
        private final int g;
        private final Scrcpy.Session s;

        Events(int g, Scrcpy.Session s) { this.g = g; this.s = s; }

        @Override public void onSize(int w, int hh) { h.post(() -> { if (g == gen) frame.setAspect(w, hh); }); }

        @Override public void onEnded(Exception cause) {
            h.post(() -> {
                if (g != gen) return;
                if (cause instanceof VideoDecoder.CodecError) failed(cause, false);
                else if (dec != null && !dec.showed() && System.currentTimeMillis() - connectedAt < 5000 && s.mime().endsWith("hevc")
                        && smallFromNow("the stream ended before its first picture")) scheduleReconnect(true);
                else { lastError = L.t("Видео с ТВ прервалось."); scheduleReconnect(false); }
            });
        }

        @Override public void onKeyFrameNeeded() {
            long now = System.currentTimeMillis();
            if (now - lastReset < 1000) return;
            lastReset = now;
            ctl.execute(() -> { try { s.resetVideo(); } catch (Exception ignored) {} });
        }
    }

    // ------------------------------------------------------------ network changes

    private void registerNetwork() {
        if (cm == null || netCb != null) return;
        netKnown = false;
        currentNet = null;
        netCb = new ConnectivityManager.NetworkCallback() {
            @Override public void onAvailable(Network n) { h.post(() -> netAvailable(n)); }
            @Override public void onLost(Network n) { h.post(() -> { if (n.equals(currentNet)) currentNet = null; }); }
        };
        try { cm.registerDefaultNetworkCallback(netCb); } catch (Exception e) { netCb = null; }
    }

    private void unregisterNetwork() {
        if (cm != null && netCb != null) try { cm.unregisterNetworkCallback(netCb); } catch (Exception ignored) {}
        netCb = null;
    }

    /** The first callback only reports the network we started on; a different one later
     *  (Wi‑Fi ↔ mobile, Tailscale up) means the old sockets are dead or on the wrong path. */
    private void netAvailable(Network n) {
        Network prev = currentNet;
        currentNet = n;
        if (!netKnown) { netKnown = true; return; }
        if (!resumed || selectionClosed || n.equals(prev)) return;
        retries = 0;
        scheduleReconnect(true);
    }

    // ------------------------------------------------------------ statistics, adaptive quality

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            VideoDecoder d = dec;
            if (d == null) return;
            VideoDecoder.Stats st = d.sample();
            updateChip(st);
            Scrcpy.Session s = session;
            // a TV unplugged says no goodbye, and a still picture sends no frames either: the pings tell them apart
            if (s != null && st.inFps == 0 && s.missed() >= 3) { lost(s); return; }
            if (adapt(st)) return;
            h.postDelayed(this, 1000);
        }
    };

    /** Repeated stalls, or a decoder that can't keep up with what arrives: one step lower
     *  (Scrcpy.Options.lower: bitrate first, then size), at most MAX_LOWER times. */
    private boolean adapt(VideoDecoder.Stats st) {
        long now = System.currentTimeMillis();
        int fresh = st.stalls - lastStalls;
        lastStalls = st.stalls;
        if (now - connectedAt < SETTLE_MS) return false;   // the first key frame and warm-up lag
        for (int i = 0; i < fresh; i++) stallTimes.addLast(now);
        if (st.inFps >= 20 && st.fps < st.inFps * 0.6f) {
            if (++slowSeconds >= 4) { stallTimes.addLast(now); slowSeconds = 0; }
        } else slowSeconds = 0;
        while (!stallTimes.isEmpty() && now - stallTimes.peekFirst() > STALL_WINDOW_MS) stallTimes.removeFirst();
        if (stallTimes.size() < STALLS_TO_LOWER || lower >= MAX_LOWER) return false;
        lower++;
        retries = 0;
        disconnect();
        showProgress(L.t("Снижаю качество…"));
        h.postDelayed(reconnect, 300);
        return true;
    }

    private void updateChip(VideoDecoder.Stats st) {
        Scrcpy.Session s = session;
        int rtt = s != null ? s.rttMillis() : -1;
        StringBuilder b = new StringBuilder("●  ");
        // Network RTT to adbd only — not video latency. connectMs truncates to int; 0 is valid sub-ms → "<1".
        if (rtt > 0) b.append(L.f("пинг %d мс", rtt));
        else b.append(L.t(LiveChip.pingRu(rtt)));
        if (st != null && st.width > 0) b.append(" · ").append(Math.min(st.width, st.height)).append('p');
        if (st != null && st.fps > 0) b.append(" · ").append(Math.round(st.fps)).append(" fps");
        else if (st != null) b.append(" · ").append(L.t("кадры —"));
        for (int i = 0; i < lower; i++) b.append(i == 0 ? " · ↓" : "↓");
        int c = rtt < 0 ? 0x99FFFFFF : rtt < 60 ? GREEN : rtt < 150 ? ORANGE : RED;   // 0 ms still green
        SpannableString sp = new SpannableString(b);
        sp.setSpan(new ForegroundColorSpan(c), 0, 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        chip.setText(sp);
        chip.setContentDescription(b.toString());
    }

    // ------------------------------------------------------------ status line

    private void showProgress(String text) {
        card.busy(text);
        chipRow.setVisibility(View.GONE);
        dim(true);
    }

    private void showError(String text) { showError(text, L.t("Повторить"), () -> { retries = 0; ask = true; connect(false); }); }

    private void showError(String text, String button, Runnable on) {
        Diag.log("live", "error: " + text);
        card.failed(text, button, on);
        chipRow.setVisibility(View.GONE);
        dim(true);
        hideOverlay.run();
    }

    /** Keys that reach nobody now, and the last picture under the card. */
    private void dim(boolean on) {
        for (View v : new View[]{leftKeys, dpadView, bottomKeys}) v.setAlpha(on ? 0.35f : 1f);
        shade.setVisibility(on ? View.VISIBLE : View.GONE);
    }

    private View shade;

    /** The first time the mouse goes on: how it works and where its settings are. */
    private void mouseHint() {
        SharedPreferences p = getSharedPreferences("fling", Context.MODE_PRIVATE);
        if (p.getBoolean("live_mouse_hint", false)) return;
        p.edit().putBoolean("live_mouse_hint", true).apply();
        hint.setText(L.t("Мышь: касание — щелчок, два пальца — прокрутка. Удерживайте значок мыши — скорость."));
        hint.setVisibility(View.VISIBLE);
        hint.setAlpha(1f);
        h.postDelayed(() -> Motion.of(hint).alpha(0f).ms(400)
                .end(() -> hint.setVisibility(View.GONE)).start(), 6000);
    }

    // ------------------------------------------------------------ keys

    private void sendKey(int action, int code, int repeat) {
        if (selectionClosed) return;
        Scrcpy.Session s = session;
        if (s == null) return;
        ctl.execute(() -> { try { s.key(action, code, repeat, 0); } catch (Exception e) { lost(s); } });
    }

    private void press(int code) {
        moved(code);
        key(code);
    }

    /** A key of the remote may move the TV's focus: nothing typed before it is deleted after it. */
    private void moved(int code) {
        if (code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN || code == KeyEvent.KEYCODE_VOLUME_MUTE) return;
        own.reset();
        if (ownLine && kb != null && !own.held() && !own.busy()) clearField();
    }

    private void key(int code) {
        sendKey(ScrcpyProto.KEY_DOWN, code, 0);
        sendKey(ScrcpyProto.KEY_UP, code, 0);
    }

    private void sendText(String t) {
        if (selectionClosed) return;
        Scrcpy.Session s = session;
        if (s == null || t.isEmpty()) return;
        ctl.execute(() -> {
            try {   // in pieces: one message carries at most ScrcpyProto.TEXT_MAX bytes
                for (int i = 0; i < t.length(); ) {
                    int end = Math.min(t.length(), i + 90);
                    if (end < t.length() && Character.isHighSurrogate(t.charAt(end - 1))) end--;
                    s.text(t.substring(i, end));
                    i = end;
                }
            } catch (Exception e) { lost(s); }
        });
    }

    /** One key held down with auto-repeat (a swipe that stays on the glass, a held arrow button). */
    private int heldKey = -1, heldRepeat;
    private final Runnable repeatKey = new Runnable() {
        @Override public void run() {
            if (heldKey < 0) return;
            sendKey(ScrcpyProto.KEY_DOWN, heldKey, ++heldRepeat);
            h.postDelayed(this, REPEAT_EVERY_MS);
        }
    };

    private void holdKey(int code) {
        releaseKey();
        heldKey = code;
        heldRepeat = 0;
        moved(code);
        sendKey(ScrcpyProto.KEY_DOWN, code, 0);
        h.postDelayed(repeatKey, REPEAT_FIRST_MS);
    }

    private void releaseKey() {
        h.removeCallbacks(repeatKey);
        if (heldKey >= 0) sendKey(ScrcpyProto.KEY_UP, heldKey, 0);
        heldKey = -1;
    }

    /** The phone's volume keys change the TV volume while LIVE is open. */
    @Override public boolean onKeyDown(int code, KeyEvent e) {
        if (code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (volumeKey != code) releaseVolume();
            volumeKey = code;
            sendKey(ScrcpyProto.KEY_DOWN, code, e.getRepeatCount());
            return true;
        }
        return super.onKeyDown(code, e);
    }

    @Override public boolean onKeyUp(int code, KeyEvent e) {
        if (code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) {
            if (volumeKey == code) releaseVolume();
            return true;
        }
        return super.onKeyUp(code, e);
    }

    private int volumeKey = -1;

    private void releaseVolume() {
        if (volumeKey >= 0) sendKey(ScrcpyProto.KEY_UP, volumeKey, 0);
        volumeKey = -1;
    }

    // ------------------------------------------------------------ gestures on the video

    private float downX, downY;
    private long downAt;
    private boolean longDone, multi;
    private int swipeKey = -1;

    private final Runnable longPress = () -> {
        longDone = true;
        root.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        press(KeyEvent.KEYCODE_BACK);
    };

    private boolean onVideoTouch(MotionEvent e) {
        if (session == null) return true;
        if (portrait && e.getActionMasked() == MotionEvent.ACTION_DOWN && e.getY() > frame.getBottom()) return false;
        if (mouseOn) return mouse.onTouch(e);                      // a touchpad, not the TV keys
        int slop = ui.dp(28);
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                downX = e.getX(); downY = e.getY(); downAt = e.getEventTime();
                longDone = false; multi = false; swipeKey = -1;
                h.postDelayed(longPress, ViewConfiguration.getLongPressTimeout());
                bumpOverlay();
                break;
            case MotionEvent.ACTION_POINTER_DOWN:   // two fingers: not a gesture of ours
                multi = true;
                h.removeCallbacks(longPress);
                if (swipeKey >= 0) { releaseKey(); swipeKey = -1; }
                break;
            case MotionEvent.ACTION_MOVE: {
                if (multi || longDone || swipeKey >= 0) break;
                float dx = e.getX() - downX, dy = e.getY() - downY;
                if (Math.hypot(dx, dy) < slop) break;
                h.removeCallbacks(longPress);
                swipeKey = Math.abs(dx) > Math.abs(dy)
                        ? (dx > 0 ? KeyEvent.KEYCODE_DPAD_RIGHT : KeyEvent.KEYCODE_DPAD_LEFT)
                        : (dy > 0 ? KeyEvent.KEYCODE_DPAD_DOWN : KeyEvent.KEYCODE_DPAD_UP);
                root.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                holdKey(swipeKey);
                break;
            }
            case MotionEvent.ACTION_UP:
                h.removeCallbacks(longPress);
                if (swipeKey >= 0) { releaseKey(); swipeKey = -1; }
                else if (!longDone && !multi && e.getEventTime() - downAt < ViewConfiguration.getLongPressTimeout()) {
                    root.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                    press(KeyEvent.KEYCODE_DPAD_CENTER);
                }
                break;
            case MotionEvent.ACTION_CANCEL:
                h.removeCallbacks(longPress);
                if (swipeKey >= 0) { releaseKey(); swipeKey = -1; }
                break;
        }
        return true;
    }

    // ------------------------------------------------------------ mouse

    /** Long press on the mouse key: speed (0.5–2.5×) and FlingPort's own acceleration, saved. */
    private void mouseSettings() {
        final android.content.SharedPreferences p = getSharedPreferences("fling", MODE_PRIVATE);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        final TextView speedName = ui.text("", 14, ui.fg, false);
        col.addView(speedName);
        final Ui.Slider sp = ui.new Slider();
        sp.setContentDescription(L.t("Скорость курсора"));
        sp.set(Math.round((mouse.speed - 0.5f) / 2f * 100));
        sp.format = v -> String.format(java.util.Locale.ROOT, "%.1f×", 0.5f + v * 2f / 100);
        Runnable say = () -> speedName.setText(L.f("Скорость курсора: %s×", String.format(java.util.Locale.ROOT, "%.1f", 0.5f + sp.value * 2f / 100)));
        say.run();
        sp.listener = (v, user) -> {
            mouse.speed = 0.5f + v * 2f / 100;
            p.edit().putFloat("live_mouse_speed", mouse.speed).apply();
            say.run();
        };
        col.addView(sp, new LinearLayout.LayoutParams(-1, ui.dp(48)));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout names = new LinearLayout(this);
        names.setOrientation(LinearLayout.VERTICAL);
        names.addView(ui.text(L.t("Ускорение"), 14, ui.fg, false));
        names.addView(ui.text(L.t("Быстрый жест уводит курсор дальше, медленный — точно."), 12, ui.mute, false));
        row.addView(names, new LinearLayout.LayoutParams(0, -2, 1f));
        final Ui.M3Switch acc = ui.new M3Switch(mouse.accel);
        acc.setContentDescription(L.t("Ускорение"));
        acc.onChange = () -> { mouse.accel = acc.on; p.edit().putBoolean("live_mouse_accel", acc.on).apply(); };
        row.addView(acc, new LinearLayout.LayoutParams(-2, -2));
        LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(-1, -2);
        rl.topMargin = ui.dp(14);
        col.addView(row, rl);
        ui.ask(this, L.t("Мышь"), L.t("При медленном движении пальца курсор идёт точно за ним."), col,
                new String[]{L.t("Готово"), L.t("Сбросить")}, new Runnable[]{null, () -> {
                    mouse.speed = 1.3f; mouse.accel = true;
                    p.edit().remove("live_mouse_speed").remove("live_mouse_accel").apply();
                }});
    }

    private void toggleMouse() {
        mouseOn = !mouseOn;
        styleMouseKey();
        if (mouseOn) mouseHint();
        Scrcpy.Session s = session;
        if (s == null) return;
        if (mouseOn) plugMouse(s);
        else {
            mouse.reset();
            control(s, ScrcpyProto.uhidInput(MouseGestures.UHID_ID, MouseGestures.released()));   // nothing stays held
            control(s, ScrcpyProto.uhidDestroy(MouseGestures.UHID_ID));
        }
    }

    private void plugMouse(Scrcpy.Session s) {
        control(s, ScrcpyProto.uhidCreate(MouseGestures.UHID_ID, 0, 0, "FlingPort Mouse", ScrcpyProto.HID_MOUSE));
        control(s, ScrcpyProto.uhidInput(MouseGestures.UHID_ID, MouseGestures.released()));
    }

    private void sendMouse(byte[] report) {
        Scrcpy.Session s = session;
        if (s != null) control(s, ScrcpyProto.uhidInput(MouseGestures.UHID_ID, report));
    }

    private void control(Scrcpy.Session s, byte[] msg) {
        ctl.execute(() -> { try { s.control(msg); } catch (Exception e) { lost(s); } });
    }

    /** The mouse key stays lit while mouse mode is on. */
    private void styleMouseKey() {
        mouseKey.setBackground(mouseOn ? Motion.ripple(this, ui.accA(0.55f), circle(ui.accent), circle(WHITE))
                : keyBg(false));
        mouseKey.setImageTintList(ColorStateList.valueOf(mouseOn ? ui.onAccent : ui.onTonal));
        mouseKey.setSelected(mouseOn);
        root.setContentDescription(mouseOn ? L.t("Мышь")
                : L.t("Касание — OK, свайп — стрелки, удержание — «Назад»"));
    }

    // ------------------------------------------------------------ overlay

    private final Runnable hideOverlay = () -> {
        if (overlay.getVisibility() != View.VISIBLE) return;
        Motion.of(overlay).alpha(0f).ms(200).end(() -> overlay.setVisibility(View.GONE)).start();
        Motion.of(chipRow).alpha(0.55f).ms(200).start();
    };

    private void showOverlay() {
        Motion.cancel(overlay);
        if (overlay.getVisibility() != View.VISIBLE) { overlay.setAlpha(0f); overlay.setVisibility(View.VISIBLE); }
        Motion.of(overlay).alpha(1f).ms(150).start();
        Motion.of(chipRow).alpha(1f).ms(150).start();
        bumpOverlay();
    }

    /** Restarts the 3 s auto-hide while the overlay is up. */
    private void bumpOverlay() {
        h.removeCallbacks(hideOverlay);                       // it stays until the remote button hides it
    }

    private void toggleOverlay() {
        if (overlay.getVisibility() == View.VISIBLE && overlay.getAlpha() > 0.5f) {
            h.removeCallbacks(hideOverlay);
            hideOverlay.run();
        } else showOverlay();
    }

    // ------------------------------------------------------------ keyboard (phone IME → TV text)

    private final TypedText typed = new TypedText();
    private boolean muteWatcher;

    private void enterKey() { key(KeyEvent.KEYCODE_ENTER); }
    /** Text goes through the Android TV Remote protocol when the phone is paired with this TV:
     *  scrcpy's text injection maps characters to key events and drops what the TV's key map
     *  lacks (Cyrillic, emoji). Created on first use, closed in onDestroy. */
    private Atv atv;

    private Atv pairedRemote() {
        if (atv == null) atv = new Atv(this, new Atv.Listener() {   // events of the remote are not shown here
            @Override public void onPower(Boolean on) {}
            @Override public void onApp(String pkg) { h.post(() -> { if (own.app(pkg, true) && ownLine && kb != null) clearField(); syncOwn(); }); }
            @Override public void onField(TvField f) {
                h.post(() -> {
                    ownField(f);
                    tvSecret = f != null && f.password;             // a password on the TV: dots here, and no screenshot
                    if (!typing()) return;
                    typeBox.secret(tvSecret);
                    TypeBox.cover(LiveActivity.this, true, tvSecret);
                });
            }
            @Override public void onPairing(String state, String message) {}
            @Override public void onError(String message) {}
            @Override public void onTypeLost() {
                boolean had = typing() && kb.length() > 0;
                if (!own.broke() && kb != null) clearField();
                if (had) say(L.t("Нет соединения с ТВ"));
            }
        });
        atv.ui = h::post;                                    // as the remote's: a loss is heard before the next letter
        return atv.paired(host) ? atv : null;
    }

    /** An app with a keyboard of its own is in front (YouTube, Kinopoisk): the same rule as the remote's. */
    private final OwnTyping own = new OwnTyping(new OwnTyping.Door() {
        @Override public long now() { return SystemClock.elapsedRealtime(); }
        @Override public boolean paired() { return pairedRemote() != null; }
        @Override public boolean up() { return atv != null && atv.up(host); }
        @Override public boolean adb() { return session != null; }
        @Override public void live(TypedText.Edit e) {
            ownAt = now();
            Atv remote = pairedRemote();
            if (remote != null) remote.type(host, e, own.since()); else keys(e);
        }
        @Override public void link(String url, java.util.function.Consumer<Boolean> done) { atv.launchThen(host, url, done); }
        @Override public String tv() { return host; }
        @Override public String sh(String tv, String c) throws Exception { return new Adb(LiveActivity.this).shell(tv, c); }
        @Override public void io(Runnable r) { new Thread(r, "live-type").start(); }
        @Override public void main(Runnable r) { h.post(r); }
        @Override public void changed() {
            if (kb != null && !own.busy() && (ownEnter || kb.length() > 0)) { h.removeCallbacks(retype); retype.run(); }
            syncOwn();
        }
        @Override public void say(String... ru) { LiveActivity.this.say(MainActivity.said(ru)); }
        @Override public void sent() { if (kb != null) clearField(); }
    });
    private long ownAt;
    private boolean ownLine, ownEnter;                               // the line in the field is for such an app; Enter came before it was known
    private TvField tvField;
    private String ownSays;
    private final Runnable retype = () -> { if (ownEnter()) enterLine(false); else fieldChanged(kb.getText(), false); };
    private boolean ownEnter() { return ownEnter; }

    /** What Enter will do there, before it is pressed. */
    private void syncOwn() {
        String s = own.waits() != null ? own.waits() : kb == null || !kb.hasFocus() || own.busy() ? null : own.mode() == OwnTyping.OWN ? own.hint(kb.getText().toString()) : null;
        ownSays = s;
        syncNote();
    }

    private String told;                                             // what was said while one types, for a moment
    private boolean typing() { return typeRow != null && typeRow.getVisibility() == View.VISIBLE; }

    /** The line in the field's box: what was just said, else what Enter will do. */
    private void syncNote() { if (typeBox != null) typeBox.note(!typing() ? null : told != null ? told : ownSays == null ? null : L.t(ownSays)); }

    /** Letters wait for the TV's word. Off the main screen nobody else brings the remote's broken link back. */
    private void await() {
        if (!awaits) { awaits = true; Atv remote = pairedRemote(); if (remote != null && !remote.up(host)) remote.connect(host); }
        h.removeCallbacks(retype);
        h.postDelayed(retype, 100);
        syncOwn();
    }
    private boolean awaits;

    /** Enter in the phone's field (`now`: pressed just now); true: the line went the ordinary way and the typing is over. */
    private boolean enterLine(boolean now) {
        h.removeCallbacks(retype);
        ownEnter = false;
        int m = session == null ? OwnTyping.ORDINARY : own.turn(now);
        if (m == OwnTyping.WAIT) { ownEnter = true; await(); return false; }
        awaits = false;
        syncOwn();
        if (m == OwnTyping.LATE) return false;
        if (m == OwnTyping.OWN) {
            ownLine = true;
            String line = TypedText.line(kb.getText());
            own.type(line);
            own.enter(line);
            return false;
        }
        fieldChanged(kb.getText(), true);
        clearField();
        return true;
    }

    /** The TV told of its field only now: a line begun without it goes on there, nothing twice. */
    private void ownField(TvField f) {
        own.field(f != null);
        tvField = f;
        h.removeCallbacks(join);
        if (f == null || kb == null || !ownLine) return;
        if (f.password || f.masked()) { clearField(); return; }
        h.postDelayed(join, Math.max(50, TypedText.QUIET - (SystemClock.elapsedRealtime() - ownAt)));
    }

    private final Runnable join = this::joinField;

    private void joinField() {
        if (tvField == null || !ownLine || kb == null || own.late()) return;
        String line = TypedText.line(kb.getText()), said = tvField.value;
        boolean on = own.joins() && !line.isEmpty();
        String all = on ? OwnTyping.join(said, line, own.live()) : "";
        clearField();
        if (!on) return;
        muteWatcher = true;
        kb.setText(all);
        kb.setSelection(all.length());
        muteWatcher = false;
        typed.tv(host, said);
        fieldChanged(all, false);
    }

    private void showKeyboard() {
        clearField();
        syncType();
        typeRow.setVisibility(View.VISIBLE);
        typeBox.typing(true);                                        // the TV's name stays with letters there
        chipRow.setVisibility(View.GONE);                            // its place
        TypeBox.cover(this, true, false);
        backEndsTyping(true);
        Motion.cancel(hint);
        hint.setVisibility(View.GONE);                               // the field takes its place
        Atv remote = pairedRemote();
        if (remote != null) remote.connect(host);                    // it tells the app in front and its field
        kb.requestFocus();
        syncOwn();
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.showSoftInput(kb, 0);
        h.removeCallbacks(hideOverlay);
        hideOverlay.run();
    }

    private void hideKeyboard() {
        if (kb == null) return;
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(kb.getWindowToken(), 0);
        if (typeRow.getVisibility() != View.VISIBLE) return;
        clearField();
        keysUp = false;
        tvSecret = false;
        root.requestFocus();                                        // not onto a key: Space or Enter would press it
        typeRow.setVisibility(View.GONE);
        told = ownSays = null;
        syncNote();
        chipRow.setVisibility(session != null ? View.VISIBLE : View.GONE);
        TypeBox.cover(this, false, false);
        backEndsTyping(false);
    }

    private Object backCb;

    /** Back with a keyboard of its own plugged in (none of the phone's to put away): the typing ends, not LIVE. */
    private void backEndsTyping(boolean on) {
        if (Build.VERSION.SDK_INT < 33) return;                       // onBackPressed below
        android.window.OnBackInvokedDispatcher d = getOnBackInvokedDispatcher();
        if (on && backCb == null) {
            android.window.OnBackInvokedCallback cb = this::hideKeyboard;
            backCb = cb;
            d.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb);
        } else if (!on && backCb != null) {
            d.unregisterOnBackInvokedCallback((android.window.OnBackInvokedCallback) backCb);
            backCb = null;
        }
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (typeRow != null && typeRow.getVisibility() == View.VISIBLE) { hideKeyboard(); return; }
        super.onBackPressed();
    }

    private TypeBox typeBox;
    private LinearLayout typeRow;                                    // over the picture while one types
    private boolean keysUp, tvSecret;

    /** Whose field it is and what the TV takes, before the first letter. */
    private void syncType() {
        typeBox.target(pairedRemote() != null ? TypeBox.ANY : TypeBox.LATIN,
                getSharedPreferences("fling", MODE_PRIVATE).getString("name", host));
        typeBox.secret(tvSecret);
    }

    private void clearField() {
        muteWatcher = true;
        kb.setText("");
        muteWatcher = false;
        typed.clear();
        own.clear();
        ownLine = ownEnter = awaits = false;
        h.removeCallbacks(retype);
        if (OwnTyping.WAITS.equals(ownSays) || OwnTyping.LATE_SAID.equals(ownSays)) { ownSays = null; syncNote(); }
    }

    /** What the phone's keyboard changed since last time goes to the TV's own field: Del for each
     *  removed character, then the new text. Works with composing keyboards (Gboard rewrites the
     *  word as you type). Latin, digits and signs go as keys over LIVE's own channel; any other
     *  text needs the paired remote (scrcpy's keys drop what the TV's key map lacks), and the
     *  whole change then goes through it, so that Del and letters stay in order. */
    private void fieldChanged(CharSequence now, boolean enter) {
        if (session == null) { if (kb.length() > 0) clearField(); return; }      // no picture: nothing waits for the next one
        if (!enter) {
            int m = own.turn(false);
            if (m == OwnTyping.WAIT) { await(); return; }
            awaits = false;
            syncOwn();
            if (m == OwnTyping.LATE) { if (now.length() == 0) clearField(); return; }      // taken out here: a new line
            if (m == OwnTyping.OWN) { ownLine = true; own.type(TypedText.line(now)); syncOwn(); return; }
            if (ownLine && tvField != null) return;                  // joinField puts the two together
            ownLine = false;
        }
        boolean changed = typed.change(host, TypedText.line(now));
        if (!changed && !enter) return;
        TypedText.Edit e = changed ? typed.edit(enter) : typed.enter();
        boolean plain = TypedText.plain(e.add);
        Atv remote = typed.way == TypedText.REMOTE || !plain ? pairedRemote() : null;
        if (remote == null && !plain) {
            typed.undo();
            say(L.t("По ADB печатаются только латиница и цифры. Свяжите пульт, чтобы вводить любой текст."));
            return;
        }
        typed.way = remote != null ? TypedText.REMOTE : TypedText.FAST;
        if (remote != null) { remote.type(host, e, own.since()); return; }
        keys(e);
    }

    /** Over LIVE's own channel. */
    private void keys(TypedText.Edit e) {
        for (int i = 0; i < e.del; i++) key(KeyEvent.KEYCODE_DEL);
        sendText(e.add);
        if (e.enter) enterKey();
    }

    /** A line over the picture for a moment. */
    private void say(String text) {
        if (typing()) {                                              // under the letters, not over the picture
            told = text;
            syncNote();
            h.removeCallbacks(unsay);
            h.postDelayed(unsay, 6000);
            return;
        }
        Motion.cancel(hint);
        hint.setText(text);
        hint.setVisibility(View.VISIBLE);
        hint.setAlpha(1f);
        h.removeCallbacks(unsay);
        h.postDelayed(unsay, 6000);
    }

    private final Runnable unsay = () -> {
        told = null;
        syncNote();
        Motion.of(hint).alpha(0f).ms(400).end(() -> hint.setVisibility(View.GONE)).start();
    };

    // ------------------------------------------------------------ views

    private View build() {
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        root.setOnTouchListener((v, e) -> onVideoTouch(e));
        root.setContentDescription(L.t("Касание — OK, свайп — стрелки, удержание — «Назад»"));

        frame = new AspectFrame(this);
        video = new SurfaceView(this);
        video.getHolder().addCallback(this);
        frame.addView(video, new FrameLayout.LayoutParams(-1, -1));
        root.addView(frame, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        shade = new View(this);                                     // the last picture, while there is no new one
        shade.setBackgroundColor(0xB3000000);
        shade.setVisibility(View.GONE);
        root.addView(shade, new FrameLayout.LayoutParams(-1, -1));

        // the field for the phone's keyboard: at the top, clear of it, only while one types
        typeBox = new TypeBox(ui, Ui.blend(ui.card, ui.tonal, 0.35f), ui.fg);
        typeBox.plain();
        kb = typeBox.edit;
        typeRow = new LinearLayout(this);
        typeRow.setGravity(Gravity.CENTER_VERTICAL);
        typeRow.setVisibility(View.GONE);
        typeRow.addView(typeBox, Ui.lpW(1));
        View off = ui.key("down", null, 48, false, v -> hideKeyboard());
        off.setContentDescription(L.t("Готово"));
        typeRow.addView(off, ui.margins(Ui.lp(ui.dp(48), ui.dp(48)), 8, 0, 0, 0));
        kb.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) { if (!muteWatcher) fieldChanged(s, false); }
        });
        kb.setOnEditorActionListener((v, id, ev) -> {
            if (enterLine(true)) hideKeyboard();
            return true;
        });
        kb.setOnKeyListener((v, code, ev) -> {
            boolean enter = code == KeyEvent.KEYCODE_ENTER || code == KeyEvent.KEYCODE_NUMPAD_ENTER, esc = code == KeyEvent.KEYCODE_ESCAPE;
            // the release, too: left to the field, Enter's moves the focus on, and the next letters press keys
            if (ev.getAction() != KeyEvent.ACTION_DOWN) { if (esc) hideKeyboard(); return enter || esc; }
            if (code == KeyEvent.KEYCODE_DEL && kb.length() == 0) {   // on the empty line of an app with its own keyboard it is Back
                if (own.mode() == OwnTyping.ORDINARY) press(KeyEvent.KEYCODE_DEL);
                return true;
            }
            if (enter && ev.getRepeatCount() == 0) enterLine(true);
            return enter || esc;
        });
        root.setFocusableInTouchMode(true);                          // where the focus rests when the typing ends
        root.setDefaultFocusHighlightEnabled(false);

        // mini remote (non-clickable containers: touches between buttons reach the video)
        overlay = new FrameLayout(this);
        overlay.setVisibility(View.GONE);
        root.addView(overlay, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout left = leftKeys = panel(true);
        left.addView(button("back", 0, L.t("Назад"), v -> press(KeyEvent.KEYCODE_BACK)));
        left.addView(button("home", 0, L.t("Домой"), v -> press(KeyEvent.KEYCODE_HOME)));
        dpadView = dpad();

        LinearLayout bottom = bottomKeys = panel(false);
        bottom.addView(holdButton("spk_minus", 0, L.t("Тише"), KeyEvent.KEYCODE_VOLUME_DOWN));
        bottom.addView(button(null, R.drawable.ic_live_playpause, L.t("Пауза / воспроизведение"),
                v -> press(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE)));
        bottom.addView(holdButton("spk_plus", 0, L.t("Громче"), KeyEvent.KEYCODE_VOLUME_UP));
        bottom.addView(button(null, R.drawable.ic_live_keyboard, L.t("Клавиатура"), v -> showKeyboard()));
        mouseKey = button(null, R.drawable.ic_live_mouse, L.t("Мышь"), v -> toggleMouse());
        mouseKey.setOnLongClickListener(v -> { mouseSettings(); return true; });   // speed, acceleration
        bottom.addView(mouseKey);
        mouse = new MouseGestures(root, this::sendMouse);
        android.content.SharedPreferences mp = getSharedPreferences("fling", MODE_PRIVATE);
        mouse.speed = mp.getFloat("live_mouse_speed", 1.3f);
        mouse.accel = mp.getBoolean("live_mouse_accel", true);
        // a slow finger moves the pointer as far as it moves over the picture (the TV: 1920 logical px)
        frame.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            float wDp = (r - l) / getResources().getDisplayMetrics().density;
            if (wDp > 50 && Math.abs(mouse.scale - pointerW / wDp) > 0.01f) {
                mouse.scale = pointerW / wDp;
                Diag.log("live", "mouse: picture " + Math.round(wDp) + " dp wide, " + mouse.scale + " counts per dp");
            }
        });
        // upright: the keys live in a column under the video (filled by arrange())
        below = new LinearLayout(this);
        below.setOrientation(LinearLayout.VERTICAL);
        below.setGravity(Gravity.CENTER_HORIZONTAL);
        root.addView(below, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));

        // chip: latency · size · fps, and the Tailscale badge
        chipRow = new LinearLayout(this);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);
        chipRow.setGravity(Gravity.CENTER_VERTICAL);
        chipRow.setVisibility(View.GONE);
        badge = pill(Tailnet.name(host));
        badge.setVisibility(View.GONE);
        chipRow.addView(badge);
        chip = pill("");
        LinearLayout.LayoutParams lpc = new LinearLayout.LayoutParams(-2, -2);
        lpc.leftMargin = ui.dp(6);
        chipRow.addView(chip, lpc);
        FrameLayout.LayoutParams lpChip = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END);
        lpChip.topMargin = ui.dp(12);
        lpChip.rightMargin = ui.dp(12);
        lpChip.leftMargin = ui.dp(70);                              // clear of the ✕: large letters take a second line
        root.addView(chipRow, lpChip);

        // close: always in the top corner, away from the other keys
        closeKey = button(null, R.drawable.ic_n_close, L.t("Закрыть"), v -> finish());
        closeKey.setBackground(Motion.ripple(this, ui.accA(0.55f), circle(ui.tonal), circle(WHITE)));
        FrameLayout.LayoutParams lpX = new FrameLayout.LayoutParams(ui.dp(48), ui.dp(48), Gravity.TOP | Gravity.START);
        lpX.leftMargin = ui.dp(14);
        lpX.topMargin = ui.dp(12);
        root.addView(closeKey, lpX);

        // the handle that opens the mini remote
        handle = button(null, R.drawable.ic_live_remote, L.t("Пульт"), v -> toggleOverlay());
        handle.setBackground(Motion.ripple(this, ui.accA(0.55f), circle(ui.tonal), circle(WHITE)));
        handle.setVisibility(View.GONE);
        FrameLayout.LayoutParams lpH = new FrameLayout.LayoutParams(ui.dp(48), ui.dp(48), Gravity.BOTTOM | Gravity.END);
        lpH.rightMargin = ui.dp(14);
        lpH.bottomMargin = ui.dp(14);
        root.addView(handle, lpH);

        // a line for a moment: how the mouse works
        hint = pill("");
        hint.setVisibility(View.GONE);
        FrameLayout.LayoutParams lpHint = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        lpHint.topMargin = ui.dp(68);
        lpHint.leftMargin = lpHint.rightMargin = ui.dp(14);
        root.addView(hint, lpHint);

        card = new LinkCard(ui, R.drawable.ic_n_tv);
        card.setVisibility(View.GONE);
        FrameLayout.LayoutParams lpCard = new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER);
        lpCard.setMargins(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
        root.addView(card, lpCard);
        root.addView(typeRow, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP | Gravity.START));
        closeKey.bringToFront();                                    // there is always a way out
        root.setOnApplyWindowInsetsListener((v, ins) -> {
            int l, t, r, b;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                l = i.left; t = i.top; r = i.right; b = i.bottom;
            } else {
                l = ins.getSystemWindowInsetLeft(); t = ins.getSystemWindowInsetTop();
                r = ins.getSystemWindowInsetRight(); b = ins.getSystemWindowInsetBottom();
            }
            FrameLayout.LayoutParams x = (FrameLayout.LayoutParams) closeKey.getLayoutParams();
            x.leftMargin = ui.dp(14) + l; x.topMargin = ui.dp(12) + t;
            closeKey.setLayoutParams(x);
            FrameLayout.LayoutParams tl = (FrameLayout.LayoutParams) typeRow.getLayoutParams();
            tl.leftMargin = ui.dp(74) + l; tl.topMargin = ui.dp(8) + t; tl.rightMargin = ui.dp(12) + r;
            typeRow.setLayoutParams(tl);
            if (Build.VERSION.SDK_INT >= 30) {                        // the keyboard put away (Back): that ends the typing
                boolean up = ins.isVisible(WindowInsets.Type.ime());
                if (keysUp && !up) h.post(this::hideKeyboard);
                keysUp = up && typeRow.getVisibility() == View.VISIBLE;
            }
            FrameLayout.LayoutParams hlp = (FrameLayout.LayoutParams) handle.getLayoutParams();
            hlp.rightMargin = ui.dp(14) + r; hlp.bottomMargin = ui.dp(14) + b;
            handle.setLayoutParams(hlp);
            FrameLayout.LayoutParams clp = (FrameLayout.LayoutParams) chipRow.getLayoutParams();
            clp.topMargin = ui.dp(12) + t; clp.rightMargin = ui.dp(12) + r;
            chipRow.setLayoutParams(clp);
            below.setPadding(l, 0, r, b);
            if (t != insetTop) { insetTop = t; arrange(); }
            overlay.setPadding(l, t, r, b);
            return ins;
        });
        return root;
    }

    private FrameLayout.LayoutParams dpadLp() {
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(ui.dp(168), ui.dp(168), Gravity.END | Gravity.CENTER_VERTICAL);
        p.rightMargin = ui.dp(40);                                   // clear of the rounded corner / gesture edge
        return p;
    }

    /** Arrows around OK on a dark disc; the arrows repeat while held. */
    private View dpad() {
        FrameLayout d = new FrameLayout(this);
        d.setBackground(circle(PANEL));
        int s = ui.dp(52);
        d.addView(holdButton("up", 0, L.t("Вверх"), KeyEvent.KEYCODE_DPAD_UP), new FrameLayout.LayoutParams(s, s, Gravity.TOP | Gravity.CENTER_HORIZONTAL));
        d.addView(holdButton("down", 0, L.t("Вниз"), KeyEvent.KEYCODE_DPAD_DOWN), new FrameLayout.LayoutParams(s, s, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        d.addView(holdButton("left", 0, L.t("Влево"), KeyEvent.KEYCODE_DPAD_LEFT), new FrameLayout.LayoutParams(s, s, Gravity.START | Gravity.CENTER_VERTICAL));
        d.addView(holdButton("right", 0, L.t("Вправо"), KeyEvent.KEYCODE_DPAD_RIGHT), new FrameLayout.LayoutParams(s, s, Gravity.END | Gravity.CENTER_VERTICAL));
        ImageView ok = button(null, 0, "OK", v -> press(KeyEvent.KEYCODE_DPAD_CENTER));
        ok.setImageDrawable(new android.graphics.drawable.BitmapDrawable(getResources(), okLabel()));
        ok.setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(8));
        ok.setBackground(keyBg(true));
        d.addView(ok, new FrameLayout.LayoutParams(s, s, Gravity.CENTER));
        return d;
    }

    private LinearLayout panel(boolean vertical) {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        p.setGravity(Gravity.CENTER);
        p.setBackground(rounded(PANEL, 26));
        p.setPadding(ui.dp(6), ui.dp(6), ui.dp(6), ui.dp(6));
        return p;
    }

    /** A 48 dp icon button: a Ui glyph by name, or a drawable resource. */
    private ImageView button(String glyph, int res, String desc, View.OnClickListener on) {
        ImageView b = new ImageView(this);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ui.dp(48), ui.dp(48));
        blp.setMargins(ui.dp(4), ui.dp(4), ui.dp(4), ui.dp(4));        // discs apart: they ran into one strip
        b.setLayoutParams(blp);
        b.setScaleType(ImageView.ScaleType.FIT_CENTER);
        int pad = ui.dp(12);
        b.setPadding(pad, pad, pad, pad);
        if (glyph != null) {                                        // the remote's own glyphs and weights
            boolean bold = glyph.equals("up") || glyph.equals("down") || glyph.equals("left") || glyph.equals("right") || glyph.equals("back");
            b.setImageDrawable(new Ui.Glyph(glyph, ui.onTonal, bold ? 2.0f : 1.3f));
        } else if (res != 0) {
            b.setImageResource(res);
            b.setImageTintList(ColorStateList.valueOf(ui.onTonal));
        }
        b.setContentDescription(desc);
        b.setBackground(keyBg(false));
        b.setClickable(true);
        b.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
            bumpOverlay();
            on.onClick(v);
        });
        return b;
    }

    /** A button that holds its TV key while pressed (auto-repeat), like a real remote. */
    private ImageView holdButton(String glyph, int res, String desc, int code) {
        ImageView b = button(glyph, res, desc, v -> {});
        b.setOnClickListener(v -> press(code));   // accessibility (TalkBack double tap) and keyboards
        b.setOnTouchListener((v, e) -> {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    v.setPressed(true);
                    v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
                    h.removeCallbacks(hideOverlay);
                    holdKey(code);
                    return true;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    v.setPressed(false);
                    releaseKey();
                    bumpOverlay();
                    return true;
            }
            return true;
        });
        return b;
    }

    /** A key's disc in the remote's colours; the accent shows while it is held. */
    private Drawable keyBg(boolean accented) {
        return Motion.ripple(this, ui.accA(0.55f), circle(accented ? ui.primC : ui.tonal), circle(WHITE));
    }

    /** "OK" drawn in the accent's text colour (as on the remote). */
    private android.graphics.Bitmap okLabel() {
        int s = ui.dp(32);
        android.graphics.Bitmap bm = android.graphics.Bitmap.createBitmap(s, s, android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas c = new android.graphics.Canvas(bm);
        android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        p.setColor(ui.onPrimC);
        p.setTextAlign(android.graphics.Paint.Align.CENTER);
        p.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        p.setTextSize(s * 0.5f);
        android.graphics.Paint.FontMetrics fm = p.getFontMetrics();
        c.drawText("OK", s / 2f, s / 2f - (fm.ascent + fm.descent) / 2, p);
        return bm;
    }

    private TextView pill(String s) {
        TextView t = ui.text(s, 12, WHITE, true);
        t.setBackground(rounded(PANEL, 14));
        t.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6));
        t.setGravity(Gravity.CENTER_VERTICAL);
        return t;
    }

    private GradientDrawable rounded(int color, float r) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(ui.dp(r));
        return g;
    }

    private static Drawable circle(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(color);
        return g;
    }

    /** Keeps the TV's aspect ratio inside whatever space it gets; black bars around it. */
    static final class AspectFrame extends FrameLayout {
        private int vw = 16, vh = 9;

        AspectFrame(Context c) { super(c); }

        void setAspect(int w, int h) {
            if (w <= 0 || h <= 0 || (w == vw && h == vh)) return;
            vw = w;
            vh = h;
            requestLayout();
        }

        @Override protected void onMeasure(int wSpec, int hSpec) {
            int W = MeasureSpec.getSize(wSpec), H = MeasureSpec.getSize(hSpec);
            int w = W, hh = (int) ((long) W * vh / vw);
            if (hh > H) { hh = H; w = (int) ((long) H * vw / vh); }
            super.onMeasure(MeasureSpec.makeMeasureSpec(w, MeasureSpec.EXACTLY),
                    MeasureSpec.makeMeasureSpec(hh, MeasureSpec.EXACTLY));
        }
    }
}
