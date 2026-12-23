// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.PixelFormat;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;

/** Dims the TV picture: a black layer over everything, 0–80 % opaque. Works on any TV, a box
 *  behind HDMI too (the box can't reach the TV's backlight: HDMI has no such command). It is not
 *  the backlight: the TV uses the same power, and nothing gets brighter than the TV's own setting.
 *
 *  The level is kept (prefs "dim") and comes back when the agent starts after a reboot.
 *  Needs "draw over other apps" (appops SYSTEM_ALERT_WINDOW, set by FlingPort over ADB), as the
 *  cursor does. 80 % at most, so the picture never goes black by mistake. It stays when FlingPort
 *  goes away: the person asked for a darker picture. The agent's notification on the TV says so
 *  and takes it off, for when the computer or the phone isn't at hand. */
final class Dim {
    static final int MAX = 80;
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static View view;
    private static volatile int level;

    private Dim() {}

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("dim", Context.MODE_PRIVATE); }

    static int level() { return level; }

    /** Puts back the kept level (AgentService start, and each time FlingPort starts the service:
     *  after a power cut the overlay permission may come back only then). */
    static void restore(Context c) {
        int kept = prefs(c).getInt("level", 0);
        if (kept > 0) set(c, kept);
    }

    /** 0 removes the layer. Returns the level now in force; -1 when overlays aren't allowed. */
    static int set(Context c, int want) {
        final Context ctx = c.getApplicationContext();
        final int v = Math.max(0, Math.min(MAX, want));
        if (v > 0 && Build.VERSION.SDK_INT >= 23 && !android.provider.Settings.canDrawOverlays(ctx)) return -1;
        prefs(ctx).edit().putInt("level", v).apply();
        level = v;
        ui.post(() -> apply(ctx, v));
        AgentService.dimmed();
        return v;
    }

    @SuppressWarnings("deprecation")
    private static void apply(Context ctx, int v) {
        WindowManager wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
        if (v == 0) {
            if (view != null) try { wm.removeView(view); } catch (Throwable ignored) {}
            view = null;
            return;
        }
        // black, and the window itself v % opaque: Android 12+ drops the clicks (LIVE's mouse) that go
        // through another app's window more than 80 % opaque, and counts a see-through picture in a
        // solid window as solid
        float alpha = Math.min(0.795f, v / 100f);
        try {
            if (view != null) {
                WindowManager.LayoutParams now = (WindowManager.LayoutParams) view.getLayoutParams();
                now.alpha = alpha;
                wm.updateViewLayout(view, now);
                return;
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
            wm.addView(dim, lp);
            view = dim;
        } catch (Throwable e) {                             // overlays not allowed on this TV
            view = null;
            level = 0;
            AgentService.dimmed();
        }
    }
}
