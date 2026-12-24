// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.net.LocalSocket;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;

import java.util.concurrent.atomic.AtomicLong;

/** FlingPort's cursor on the TV, exactly where the computer's mouse points in LIVE.
 *
 *  The TV's own mouse cursor (a relative HID mouse) drifts from the picture: Android accelerates
 *  fast moves up to 3x and the LIVE window is smaller than the TV. Here FlingPort sends absolute
 *  positions instead and the clicks go to the same spot (scrcpy's absolute mouse), so the cursor
 *  never drifts.
 *
 *  Protocol on the abstract socket "fling-cursor" (FlingPort: adb forward tcp:N localabstract:fling-cursor),
 *  one line each:  M <x> <y>   x, y in 0..65535 of the screen   ·   H  hide   ·   P  ping → "ok"
 *  Hidden after QUIET_MS without a word (a computer that lost the network says no goodbye; the next
 *  move shows it again), taken off the screen when the last client is gone.
 *  Needs "draw over other apps" (appops SYSTEM_ALERT_WINDOW, set by FlingPort over ADB). */
final class CursorOverlay {
    private static final String SOCKET = "fling-cursor";
    private static final int MAX_LINE = 64;
    private static final long QUIET_MS = 20000;
    private final Context ctx;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WindowManager wm;
    private View view;
    private WindowManager.LayoutParams lp;
    private Door door;
    private int clients;                                            // ui thread
    private volatile Object mover;                                  // whose moves the cursor follows
    private final Runnable quiet = this::hideNow;
    private static final long NONE = -1, HIDE = -2;
    private final AtomicLong next = new AtomicLong(NONE);           // the latest word not drawn yet

    CursorOverlay(Context ctx) { this.ctx = ctx.getApplicationContext(); }

    void start() { if (door == null) door = new Door(AgentService.own(ctx, SOCKET), this::client); }

    private void client(LocalSocket s) throws Exception {
        ui.post(() -> clients++);
        try {
            Wire.Lines in = new Wire.Lines(s.getInputStream(), MAX_LINE);
            String line;
            while ((line = in.next()) != null) {
                if (line.startsWith("M ")) {
                    String[] f = line.split(" ");
                    if (f.length == 3) move(s, Integer.parseInt(f[1]), Integer.parseInt(f[2]));
                } else if (line.equals("H")) {
                    hide(s);
                } else if (line.equals("P")) {
                    s.getOutputStream().write("ok\n".getBytes("UTF-8"));
                }
            }
        } finally {
            ui.post(() -> {
                boolean mine = mover == s;
                if (mine) mover = null;
                if (--clients <= 0) remove();                       // no window left behind
                else if (mine) hideNow();                           // the other one's cursor stays
            });
        }
    }

    /** A mouse says more places than the TV shows frames: only the latest word counts, a place or "hide". */
    private void move(Object who, int nx, int ny) {
        mover = who;
        say((long) Math.max(0, Math.min(65535, nx)) << 16 | Math.max(0, Math.min(65535, ny)));
    }

    private void hide(Object who) {
        if (mover == null || mover == who) say(HIDE);               // another client's cursor stays
    }

    private void say(long what) { if (next.getAndSet(what) == NONE) ui.post(this::draw); }

    private void draw() {
        long at = next.getAndSet(NONE);
        if (at == HIDE) hideNow();
        if (at < 0 || !ensure()) return;
        DisplayMetrics m = new DisplayMetrics();
        wm.getDefaultDisplay().getRealMetrics(m);
        // one pixel beside the place itself: Android 12+ drops a click that lands on another app's window
        lp.x = (int) ((at >> 16) * m.widthPixels / 65536) + 1;
        lp.y = (int) ((at & 0xFFFF) * m.heightPixels / 65536) + 1;
        if (view.getVisibility() != View.VISIBLE) view.setVisibility(View.VISIBLE);
        try { wm.updateViewLayout(view, lp); } catch (Throwable ignored) {}
        ui.removeCallbacks(quiet);
        ui.postDelayed(quiet, QUIET_MS);
    }

    private void hideNow() {
        ui.removeCallbacks(quiet);
        if (view != null) view.setVisibility(View.GONE);
    }

    private void remove() {
        hideNow();
        if (view != null) try { wm.removeView(view); } catch (Throwable ignored) {}
        view = null;
    }

    @SuppressWarnings("deprecation")
    private boolean ensure() {
        if (view != null) return true;
        try {
            wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
            DisplayMetrics m = new DisplayMetrics();
            wm.getDefaultDisplay().getRealMetrics(m);
            int size = Math.max(24, m.heightPixels / 36);          // ~30 px on 1080p
            view = new Arrow(ctx, size);
            lp = new WindowManager.LayoutParams(size, size,
                    Build.VERSION.SDK_INT >= 26 ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                            : WindowManager.LayoutParams.TYPE_PHONE,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.START;
            view.setVisibility(View.GONE);
            wm.addView(view, lp);
            return true;
        } catch (Throwable e) {                                  // overlays not allowed on this TV
            view = null;
            return false;
        }
    }

    void stop() {
        if (door != null) door.stop();
        ui.post(this::remove);
    }

    /** A plain arrow pointer: white with a dark outline, the tip at the view's top-left. */
    private static final class Arrow extends View {
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), edge = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();

        Arrow(Context c, int size) {
            super(c);
            float s = size / 24f;
            path.moveTo(1 * s, 1 * s);
            path.lineTo(1 * s, 19 * s);
            path.lineTo(6 * s, 14.5f * s);
            path.lineTo(9.5f * s, 22 * s);
            path.lineTo(12.5f * s, 20.6f * s);
            path.lineTo(9.2f * s, 13.4f * s);
            path.lineTo(15.5f * s, 13.4f * s);
            path.close();
            fill.setColor(0xFFFFFFFF);
            fill.setStyle(Paint.Style.FILL);
            edge.setColor(0xE6000000);
            edge.setStyle(Paint.Style.STROKE);
            edge.setStrokeWidth(1.6f * s);
            edge.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override protected void onDraw(Canvas c) {
            c.drawPath(path, fill);
            c.drawPath(path, edge);
        }
    }
}
