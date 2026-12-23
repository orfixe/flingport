// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.widget.FrameLayout;

import java.io.File;
import java.io.FileOutputStream;

/** Debug builds only: draws the home-screen widgets with made-up TVs into files/shots, no screen needed.
 *  adb shell am broadcast -n app.fling.debug/app.fling.WidgetShots
 *  adb exec-out run-as app.fling.debug cat files/shots/strip-app-day.png */
public class WidgetShots extends BroadcastReceiver {
    private static String NAME = "Living room TV";

    @Override public void onReceive(Context c, Intent i) {
        if (i.hasExtra("lang")) { L.setLang(c, i.getStringExtra("lang")); L.init(c); }
        if (i.hasExtra("tv")) NAME = i.getStringExtra("tv");
        File dir = new File(c.getFilesDir(), "shots");
        dir.mkdirs();
        String done = "ok";
        for (boolean night : new boolean[]{false, true}) {
            Configuration f = new Configuration(c.getResources().getConfiguration());
            f.uiMode = f.uiMode & ~Configuration.UI_MODE_NIGHT_MASK | (night ? Configuration.UI_MODE_NIGHT_YES : Configuration.UI_MODE_NIGHT_NO);
            Context t = c.createConfigurationContext(f);
            t.setTheme(android.R.style.Theme_DeviceDefault_DayNight);
            String end = night ? "-night" : "-day";
            try {
                for (int vol : new int[]{10, 11, 12, 13, 14}) {
                    String to = "-" + vol + end + ".png", yt = "com.google.android.youtube.tv";
                    draw(t, R.layout.widget_remote, 342, 160, tv(yt, vol, 1, null), new File(dir, "remote" + to));
                    draw(t, R.layout.widget_strip, 342, 80, tv(yt, vol, 1, null), new File(dir, "strip" + to));
                    draw(t, R.layout.widget_pad, 342, 260, tv(yt, vol, 1, null), new File(dir, "pad" + to));
                    draw(t, R.layout.widget_volume, 163, 74, tv(yt, vol, 1, null), new File(dir, "volume" + to));
                    draw(t, R.layout.widget_square, 163, 160, tv(yt, vol, 1, null), new File(dir, "square" + to));
                    draw(t, R.layout.widget_media, 342, 160, tv(yt, vol, 1, null), new File(dir, "media" + to));
                }
                RemoteWidget.Shown a = tv(null, 12, 1, null);
                for (String[] one : new String[][]{{"YouTube", "com.google.android.youtube.tv"}, {"Netflix", "com.netflix.ninja"}, {"YouTube Music", "com.google.android.youtube.tvmusic"}, {"VLC", "org.videolan.vlc"}}) a.tiles.add(new String[]{one[0], "", one[1]});
                draw(t, R.layout.widget_apps, 342, 90, a, new File(dir, "apps" + end + ".png"));
                draw(t, R.layout.widget_one, 74, 74, tv(null, 12, 1, null), new File(dir, "one" + end + ".png"));
                draw(t, R.layout.widget_power, 163, 74, tv(null, -1, 1, null), new File(dir, "power" + end + ".png"));
            } catch (Exception e) { done = String.valueOf(e); }
        }
        Diag.log("widget", "pictures: " + done);
        setResultData(done);
    }

    private static RemoteWidget.Shown tv(String app, int vol, int power, String line) {
        RemoteWidget.Shown s = new RemoteWidget.Shown();
        s.host = "192.0.2.10";
        s.name = NAME;
        s.dot = WidgetState.ONLINE;
        s.app = app;
        s.vol = vol;
        s.max = 25;
        s.power = power;
        s.line = line;
        return s;
    }

    private static WidgetPrefs looks(File to) {
        WidgetPrefs p = new WidgetPrefs();
        p.theme = to.getName().contains("night") ? "dark" : "light";
        p.accent = to.getName().contains("night") ? "teal" : "blue";
        return p;
    }

    private static void draw(Context c, int layout, int w, int h, RemoteWidget.Shown s, File to) throws Exception {
        float d = c.getResources().getDisplayMetrics().density;
        FrameLayout box = new FrameLayout(c);
        View v = RemoteWidget.views(c, layout, w, h, s, looks(to), -1).apply(c, box);
        int pw = Math.round(w * d), ph = Math.round(h * d);
        box.addView(v, new FrameLayout.LayoutParams(pw, ph));
        box.measure(View.MeasureSpec.makeMeasureSpec(pw, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(ph, View.MeasureSpec.EXACTLY));
        box.layout(0, 0, pw, ph);
        Bitmap b = Bitmap.createBitmap(pw, ph, Bitmap.Config.ARGB_8888);
        box.draw(new Canvas(b));
        try (FileOutputStream o = new FileOutputStream(to)) { b.compress(Bitmap.CompressFormat.PNG, 100, o); }
    }
}
