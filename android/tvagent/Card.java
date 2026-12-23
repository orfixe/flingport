// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.content.Context;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/** A problem in words that are read from the sofa: Android TV keeps other apps' notifications in a
 *  panel few people open, so the text also stands in the corner of the picture for a while. Takes
 *  no focus and no keys; goes by itself. Needs "draw over other apps", as the cursor does. */
final class Card {
    private static final long STAYS = 15000;
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static View view;
    private static final Runnable hide = () -> drop();

    private Card() {}

    static void show(Context c, String text) {
        final Context ctx = c.getApplicationContext();
        ui.post(() -> put(ctx, text));
    }

    static void clear() { ui.post(hide); }

    private static void drop() {
        ui.removeCallbacks(hide);
        View v = view;
        view = null;
        if (v != null) try { wm(v.getContext()).removeView(v); } catch (Throwable ignored) {}
    }

    private static WindowManager wm(Context c) { return (WindowManager) c.getSystemService(Context.WINDOW_SERVICE); }

    @SuppressWarnings("deprecation")
    private static void put(Context c, String text) {
        drop();
        if (Build.VERSION.SDK_INT >= 23 && !android.provider.Settings.canDrawOverlays(c)) return;
        try {
            DisplayMetrics m = new DisplayMetrics();
            wm(c).getDefaultDisplay().getRealMetrics(m);
            int px = Math.min(m.widthPixels, m.heightPixels) / 30;       // 36 px of 1080: about 24 sp on a TV
            LinearLayout box = new LinearLayout(c);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(px, px * 3 / 4, px, px * 3 / 4);
            GradientDrawable back = new GradientDrawable();
            back.setColor(0xF21B1C20);
            back.setCornerRadius(px * 0.7f);
            box.setBackground(back);
            box.addView(line(c, c.getString(R.string.app_name), px * 0.75f, 0xFFB9C3D6));
            TextView said = line(c, text, px, 0xFFFFFFFF);
            said.setPadding(0, px / 4, 0, 0);
            box.addView(said);
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    Math.min(px * 17, m.widthPixels - 2 * px), WindowManager.LayoutParams.WRAP_CONTENT,
                    Build.VERSION.SDK_INT >= 26 ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                            : WindowManager.LayoutParams.TYPE_PHONE,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
                    PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.END;
            lp.x = m.widthPixels / 24;                                  // clear of the edge some TVs cut off
            lp.y = m.heightPixels / 18;
            wm(c).addView(box, lp);
            view = box;
            ui.postDelayed(hide, STAYS);
        } catch (Throwable ignored) {}                                  // not allowed: the notification stays
    }

    private static TextView line(Context c, String s, float px, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_PX, px);
        t.setTextColor(color);
        return t;
    }
}
