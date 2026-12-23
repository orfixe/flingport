// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.app.ActivityManager;
import android.content.Context;
import android.hardware.display.DisplayManager;
import android.os.Build;
import android.os.StatFs;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.Display;

import java.util.ArrayList;
import java.util.List;

/** The TV in a few rows, under the names tvtool/Icons "info" gives them: from the running agent at
 *  once, instead of a new process on the TV each time. */
final class Info {
    private Info() {}

    @SuppressWarnings("deprecation")
    static List<String[]> rows(Context c) {
        List<String[]> out = new ArrayList<>();
        kv(out, "manufacturer", Build.MANUFACTURER);
        kv(out, "model", Build.MODEL);
        kv(out, "android", Build.VERSION.RELEASE);
        if (Build.VERSION.SDK_INT >= 23) kv(out, "security", Build.VERSION.SECURITY_PATCH);
        try {
            DisplayMetrics m = new DisplayMetrics();
            Display d = ((DisplayManager) c.getSystemService(Context.DISPLAY_SERVICE)).getDisplay(0);
            d.getRealMetrics(m);
            kv(out, "screen", m.widthPixels + "x" + m.heightPixels);
            kv(out, "refresh", String.valueOf(Math.round(d.getRefreshRate())));
        } catch (Throwable ignored) {}
        try {
            ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
            ((ActivityManager) c.getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(mi);
            kv(out, "ram_total", String.valueOf(mi.totalMem));
            kv(out, "ram_free", String.valueOf(mi.availMem));
        } catch (Throwable ignored) {}
        try {
            StatFs s = new StatFs("/data");
            kv(out, "disk_total", String.valueOf(s.getTotalBytes()));
            kv(out, "disk_free", String.valueOf(s.getAvailableBytes()));
        } catch (Throwable ignored) {}
        kv(out, "uptime", String.valueOf(SystemClock.elapsedRealtime() / 1000));
        try {
            kv(out, "apps", String.valueOf(c.getPackageManager().getInstalledApplications(0).size()));
        } catch (Throwable ignored) {}
        return out;
    }

    private static void kv(List<String[]> out, String k, String v) {
        if (v != null) out.add(new String[]{k, v});
    }
}
