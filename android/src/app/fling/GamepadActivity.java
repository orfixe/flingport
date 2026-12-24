// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;

/** The phone as a gamepad for games on the TV. Over ADB, scrcpy-server runs on the TV with
 *  control only (no video, no audio: the TV captures and encodes nothing) and plugs in a wired
 *  gamepad through /dev/uhid; GamepadView's reports go to it. Leaving the screen unplugs it. */
public class GamepadActivity extends Activity {
    private static final int PAD_ID = 1;

    private ControlSession cs;
    private boolean held;
    private String host;
    private int port;
    private LinkCard status;
    private GamepadView pad;
    private final Handler h = new Handler(Looper.getMainLooper());
    private final Runnable again = () -> { if (held) cs.retry(); };
    /** Tries of its own after a drop in the middle of a game, then the person is asked. */
    private static final int TRIES = 5;
    private boolean was;
    private int tries;

    @Override protected void attachBaseContext(android.content.Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        super.onCreate(b);
        host = getIntent().getStringExtra("host");
        port = getIntent().getIntExtra("port", 5555);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout root = new FrameLayout(this);
        Ui ui = new Ui(this);
        root.setBackgroundColor(ui.page);
        pad = new GamepadView(this, ui, new GamepadView.Listener() {
            @Override public void report(byte[] r) { send(ScrcpyProto.uhidInput(PAD_ID, r)); }
            @Override public void close() { finish(); }
            @Override public void haptic(boolean hold) { buzz(hold ? 45 : 18, hold ? 255 : 150); }
            @Override public void settings() { startActivity(new android.content.Intent(GamepadActivity.this, SettingsActivity.class)); }
        });
        root.addView(pad, new FrameLayout.LayoutParams(-1, -1));
        status = new LinkCard(ui, R.drawable.ic_live_gamepad);
        FrameLayout.LayoutParams sp = new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER);
        sp.setMargins(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(56));       // the pad's own ✕ and gear stay free below
        root.addView(status, sp);
        root.setOnApplyWindowInsetsListener((v, ins) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(android.view.WindowInsets.Type.systemBars()
                        | android.view.WindowInsets.Type.displayCutout());
                pad.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                pad.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(),
                        ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });
        setContentView(Ui.ltr(root));
        immersive();
    }

    @Override protected void onResume() { super.onResume(); immersive(); was = false; connect(); }

    @Override protected void onPause() { disconnect(); super.onPause(); }

    /** The bars that a dialog or the notification shade brought back go again. */
    @Override public void onWindowFocusChanged(boolean focus) { super.onWindowFocusChanged(focus); if (focus) immersive(); }

    /** The phone's volume keys are the TV's here, as in LIVE: the phone itself is silent. */
    @Override public boolean onKeyDown(int code, KeyEvent e) {
        if (code != KeyEvent.KEYCODE_VOLUME_UP && code != KeyEvent.KEYCODE_VOLUME_DOWN) return super.onKeyDown(code, e);
        send(ScrcpyProto.key(ScrcpyProto.KEY_DOWN, code, 0, 0));
        send(ScrcpyProto.key(ScrcpyProto.KEY_UP, code, 0, 0));
        return true;
    }

    @Override public boolean onKeyUp(int code, KeyEvent e) {
        return code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN || super.onKeyUp(code, e);
    }

    @Override protected void onDestroy() { disconnect(); if (cs != null) cs.unlisten(csl); super.onDestroy(); }

    private void immersive() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    /** Plugs the gamepad into the TV over the app's one control channel (already up when the
     *  remote had it: no new server, the pad is there at once). */
    private void connect() {
        if (host == null) return;
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("demo", false)) { status.setVisibility(View.GONE); return; }   // the keys only, no TV
        if (cs == null) { cs = ControlSession.shared(this); cs.listen(csl); }
        held = true;
        cs.hold(this, host, port);
        cs.plug(this, new byte[][]{ScrcpyProto.uhidCreate(PAD_ID, 0x045E, 0x028E, "FlingPort Gamepad", ScrcpyProto.HID_GAMEPAD),
                        ScrcpyProto.uhidInput(PAD_ID, GamepadView.neutral())},
                new byte[][]{ScrcpyProto.uhidInput(PAD_ID, GamepadView.neutral()),   // nothing stays held
                        ScrcpyProto.uhidDestroy(PAD_ID)});
        if (!cs.ready(host) && cs.error() != null) cs.retry();
        state(cs.ready(host), cs.error());
    }

    private void state(boolean ready, String err) {
        h.removeCallbacks(again);
        pad.setAlpha(ready ? 1f : 0.35f);
        if (ready) {
            was = true;
            tries = 0;
            status.setVisibility(View.GONE);
            pad.resend();
            watch();
        } else if (err != null && was && tries < TRIES) {
            h.postDelayed(again, Math.min(8000, 1000L << tries++));
            status.busy(L.t("Переподключение…"));
        } else if (err != null) status.failed(err, L.t("Повторить"), () -> { was = false; tries = 0; cs.retryAsking(); });
        else {
            status.busy(was ? L.t("Переподключение…") : L.t("Подключаю геймпад…"));
            h.removeCallbacks(asking);
            h.postDelayed(asking, 700);
        }
    }

    /** The TV shows "Allow debugging?" and the pad waits for the answer: say so. */
    private final Runnable asking = new Runnable() {
        @Override public void run() {
            if (!held || cs.ready(host) || cs.error() != null) return;
            if ("asking".equals(Adb.lastState)) status.busy(L.t("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить»."));
            h.postDelayed(this, 700);
        }
    };

    /** A TV that lost its plug or its Wi‑Fi says no goodbye, and a press into nowhere tells nothing for
     *  minutes: a ping every 3 s while the pad is up, three without an answer mean it is gone. */
    private void watch() {
        final int g = ++watching;
        Thread t = new Thread(() -> {
            int missed = 0;
            boolean answered = false;
            while (watching == g) {
                if (Tailnet.connectMs(host, port, 2000) >= 0) { answered = true; missed = 0; }
                else if (answered && ++missed >= 3) {
                    h.post(() -> { if (watching == g && held && cs.ready(host)) cs.silent(); });
                    return;
                }
                android.os.SystemClock.sleep(3000);
            }
        }, "pad-watch");
        t.setDaemon(true);
        t.start();
    }
    private volatile int watching;

    private final ControlSession.Listener csl = (ready, err) -> { if (held) state(ready, err); };

    private void disconnect() {
        held = false;
        watching++;
        h.removeCallbacks(again);
        pad.reset();                                           // back here, a finger that was down counts anew
        if (cs != null) cs.release(this);                      // the pad is unplugged; the channel stays a moment
    }

    private android.os.Vibrator vibrator;

    /** A short buzz (Settings → "Vibration" turns it off). */
    private void buzz(long ms, int amplitude) {
        if (!getSharedPreferences("fling", MODE_PRIVATE).getBoolean("haptics", true)) return;
        if (vibrator == null) {
            if (android.os.Build.VERSION.SDK_INT >= 31) {
                android.os.VibratorManager vm = getSystemService(android.os.VibratorManager.class);
                vibrator = vm == null ? null : vm.getDefaultVibrator();
            } else vibrator = getSystemService(android.os.Vibrator.class);
        }
        if (vibrator == null || !vibrator.hasVibrator()) return;
        vibrator.vibrate(android.os.VibrationEffect.createOneShot(ms,
                vibrator.hasAmplitudeControl() ? amplitude : android.os.VibrationEffect.DEFAULT_AMPLITUDE));
    }

    private void send(byte[] msg) { if (cs != null && held) cs.send(msg); }
}
