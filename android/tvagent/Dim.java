// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.annotation.SuppressLint;
import android.app.AppOpsManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.graphics.PixelFormat;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.View;
import android.view.WindowManager;

import java.util.TimeZone;

/** Dims the TV picture: a black layer over everything, 0–80 % opaque. Works on any TV, a box
 *  behind HDMI too (the box can't reach the TV's backlight: HDMI has no such command). It is not
 *  the backlight: the TV uses the same power, and nothing gets brighter than the TV's own setting.
 *
 *  The level is kept (prefs "dim") and comes back when the agent starts after a reboot.
 *  Needs "draw over other apps" (appops SYSTEM_ALERT_WINDOW, set by FlingPort over ADB), as the
 *  cursor does; taken away, the layer goes and level() says 0; given back, both return. 80 % at most, so the
 *  picture never goes black by mistake. It stays when FlingPort goes away: the person asked for a darker
 *  picture. The agent's notification and page on the TV say so and take it off, for when the computer
 *  or the phone isn't at hand.
 *
 *  By the hour (Hours): the agent does it by itself, with the computer and the phone off. One timer, for the next
 *  edge, and only while the screen is on; looked at again when the screen goes on or the clock is set. */
final class Dim {
    static final int MAX = Hours.MAX;
    /** A change takes this long; at once when the TV's animations are off. */
    private static final int SOFT_MS = 500, FRAME_MS = 16;
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static volatile int level;                              // in force; changed under the class's lock
    private static Hours hours;                                     // the same
    // ui thread
    private static View view;
    private static float shown, start, goal;                        // the layer's opacity now, and the change under way
    private static long began;
    private static Context app;
    private static boolean clockHeard, watching;
    private static final Runnable step = () -> step();
    private static final Runnable look = () -> look(app);

    private Dim() {}

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("dim", Context.MODE_PRIVATE); }

    static int level() { return level; }

    static boolean allowed(Context c) { return Build.VERSION.SDK_INT < 23 || Settings.canDrawOverlays(c); }

    private static Hours hours(Context c) {
        if (hours != null) return hours;
        SharedPreferences p = prefs(c);
        Hours h = new Hours();
        if (Hours.valid(p.getInt("h_level", h.level), p.getInt("h_from", h.from), p.getInt("h_to", h.to))) {
            h.level = p.getInt("h_level", h.level);
            h.from = p.getInt("h_from", h.from);
            h.to = p.getInt("h_to", h.to);
            h.on = p.getBoolean("h_on", false);
            h.mine = p.getBoolean("h_mine", false);
            h.seen = p.getLong("h_seen", -1);
        }
        return hours = h;
    }

    /** Written before the answer goes out: a TV pulled out of the wall a moment later knows it. */
    @SuppressLint("ApplySharedPref")
    private static void keep(Context c, int level) {
        SharedPreferences.Editor e = prefs(c).edit().putInt("level", level);
        Hours h = hours(c);
        e.putBoolean("h_on", h.on).putInt("h_level", h.level).putInt("h_from", h.from).putInt("h_to", h.to)
                .putBoolean("h_mine", h.mine).putLong("h_seen", h.seen);
        if (Looper.myLooper() == Looper.getMainLooper()) e.apply(); else e.commit();
    }

    /** The agent starts, or FlingPort starts it again: what the hours say, else the kept level. */
    static void begin(Context c) {
        final Context ctx = c.getApplicationContext();
        ui.post(() -> { app = ctx; watch(ctx); });
        look(ctx);
        synchronized (Dim.class) {
            int kept = prefs(ctx).getInt("level", 0);
            if (level == 0 && kept > 0 && allowed(ctx)) put(ctx, kept);
        }
    }

    /** The person sets it, 0 removes the layer; it stays until the hours' next edge. Returns the level now in force;
     *  -1 when overlays aren't allowed. */
    static int set(Context c, int want) {
        final Context ctx = c.getApplicationContext();
        final int v = Math.max(0, Math.min(MAX, want));
        if (v > 0 && !allowed(ctx)) return -1;
        synchronized (Dim.class) {
            look(ctx);                                              // an edge just gone by is over, not still to come
            hours(ctx).hand();
            keep(ctx, v);
            put(ctx, v);
        }
        return v;
    }

    /** What the hours are now; a copy. */
    static synchronized Hours hoursNow(Context c) {
        Hours h = hours(c), r = new Hours();
        r.on = h.on; r.level = h.level; r.from = h.from; r.to = h.to;
        return r;
    }

    /** New hours. Null: done; else why not, and nothing is changed. */
    static String setHours(Context c, boolean on, int level, int from, int to) {
        final Context ctx = c.getApplicationContext();
        if (!Hours.valid(level, from, to)) return "bad_args";
        if (on && !allowed(ctx)) return "overlay";
        synchronized (Dim.class) {
            int v = hours(ctx).change(on, level, from, to, System.currentTimeMillis(), TimeZone.getDefault());
            keep(ctx, v == Hours.KEEP ? prefs(ctx).getInt("level", 0) : v);
            if (v != Hours.KEEP) put(ctx, v);
        }
        look(ctx);
        AgentService.dimmed();                                      // the page shows the hours, too
        return null;
    }

    /** An edge may have gone by; and the timer for the next. Any thread. */
    static void look(Context c) {
        if (c == null) return;
        final Context ctx = c.getApplicationContext();
        synchronized (Dim.class) {
            Hours h = hours(ctx);
            TimeZone z = TimeZone.getDefault();
            long now = System.currentTimeMillis();
            int v = h.look(now, z, SystemClock.elapsedRealtime());
            if (v != Hours.KEEP && (v == 0 || allowed(ctx))) {      // not allowed: tried again when it is
                h.done(now, z);
                keep(ctx, v);
                put(ctx, v);
            }
            final boolean on = h.on && ((PowerManager) ctx.getSystemService(Context.POWER_SERVICE)).isInteractive();
            final long wait = on ? Math.max(1000, h.next(now, z) - now) : 0;
            final boolean hear = h.on;
            ui.post(() -> {
                app = ctx;
                ui.removeCallbacks(look);
                if (on) ui.postDelayed(look, wait);
                hearClock(ctx, hear);
            });
        }
    }

    private static final BroadcastReceiver clock = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            String z = i.getStringExtra("time-zone");
            if (z != null) TimeZone.setDefault(TimeZone.getTimeZone(z));       // Android tells the process about it, too, but maybe later
            look(c);
        }
    };

    private static void hearClock(Context c, boolean on) {
        if (on == clockHeard) return;
        clockHeard = on;
        if (!on) { c.unregisterReceiver(clock); return; }
        IntentFilter f = new IntentFilter(Intent.ACTION_TIME_CHANGED);
        f.addAction(Intent.ACTION_TIMEZONE_CHANGED);
        if (Build.VERSION.SDK_INT >= 33) c.registerReceiver(clock, f, Context.RECEIVER_NOT_EXPORTED);
        else c.registerReceiver(clock, f);
    }

    /** "Draw over other apps" given or taken away: Android says so by itself. */
    private static void watch(final Context c) {
        if (watching || Build.VERSION.SDK_INT < 23) return;
        watching = true;
        try {
            ((AppOpsManager) c.getSystemService(Context.APP_OPS_SERVICE)).startWatchingMode(AppOpsManager.OPSTR_SYSTEM_ALERT_WINDOW,
                    c.getPackageName(), (op, pkg) -> ui.post(() -> {
                        if (allowed(c)) begin(c);
                        else synchronized (Dim.class) { if (level > 0) put(c, 0); }     // the kept level stays kept
                    }));
        } catch (Throwable ignored) {}
    }

    /** The level in force from now on; the picture follows. Under the lock. */
    private static void put(final Context ctx, int v) {
        level = v;
        ui.post(() -> apply(ctx));
        AgentService.dimmed();
    }

    // ------------------------------------------------------------ the layer; ui thread

    private static WindowManager wm(Context c) { return (WindowManager) c.getSystemService(Context.WINDOW_SERVICE); }

    /** Towards the level that is in force now, not the one it was asked for with: of two at once the last one counts. */
    private static void apply(Context ctx) {
        app = ctx;
        // black, and the window itself v % opaque: Android 12+ drops the clicks (LIVE's mouse) that go
        // through another app's window more than 80 % opaque, and counts a see-through picture in a
        // solid window as solid
        float to = Math.min(0.795f, level / 100f);
        if (to == goal && (view != null || to == 0)) return;        // there, or on its way
        start = shown;
        goal = to;
        began = SystemClock.uptimeMillis();
        boolean still = Settings.Global.getFloat(ctx.getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1) == 0
                || !((PowerManager) ctx.getSystemService(Context.POWER_SERVICE)).isInteractive();
        if (still) began -= SOFT_MS;
        step();
    }

    private static void step() {
        ui.removeCallbacks(step);
        float t = Math.min(1, (SystemClock.uptimeMillis() - began) / (float) SOFT_MS);
        if (!show(app, start + (goal - start) * t * (2 - t))) return;
        if (t < 1) ui.postDelayed(step, FRAME_MS);
    }

    @SuppressWarnings("deprecation")
    private static boolean show(Context ctx, float alpha) {
        shown = alpha;
        try {
            if (goal == 0 && alpha <= 0.001f) {
                if (view != null) wm(ctx).removeViewImmediate(view);
                view = null;
                shown = 0;
                return true;
            }
            if (view != null) {
                WindowManager.LayoutParams now = (WindowManager.LayoutParams) view.getLayoutParams();
                now.alpha = alpha;
                wm(ctx).updateViewLayout(view, now);
                return true;
            }
            View dim = new View(ctx);
            dim.setBackgroundColor(0xFF000000);
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                    Build.VERSION.SDK_INT >= 26 ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                            : WindowManager.LayoutParams.TYPE_PHONE,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            lp.alpha = alpha;
            wm(ctx).addView(dim, lp);
            view = dim;
            return true;
        } catch (Throwable e) {                             // overlays not allowed on this TV
            if (view != null) try { wm(ctx).removeViewImmediate(view); } catch (Throwable ignored) {}
            view = null;
            shown = goal = 0;
            synchronized (Dim.class) { level = 0; }
            AgentService.dimmed();
            return false;
        }
    }
}
