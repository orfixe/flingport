// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.widget.RemoteViews;

/** The remote on the home screen: the chosen TV's name, power, the arrows (when the widget is tall
 *  enough) and back, home, volume, pause. A key goes the way the app sends it: over debugging when
 *  the TV already allowed this phone, else over the TV's own remote protocol. */
public class RemoteWidget extends AppWidgetProvider {
    static final String A_KEY = "app.fling.widget.KEY";
    /** From this height the arrows fit, dp. */
    static final int TALL = 170;
    private static final int[][] KEYS = {
            {R.id.w_power, Atv.POWER}, {R.id.w_left, Atv.LEFT}, {R.id.w_up, Atv.UP}, {R.id.w_ok, Atv.OK},
            {R.id.w_down, Atv.DOWN}, {R.id.w_right, Atv.RIGHT}, {R.id.w_back, Atv.BACK}, {R.id.w_home, Atv.HOME},
            {R.id.w_voldown, Atv.VOL_DOWN}, {R.id.w_play, Atv.PLAY_PAUSE}, {R.id.w_volup, Atv.VOL_UP}};

    private static Atv atv;          // one session while the process lives: the next press needs no new connection
    private static Adb adb;

    /** Another TV was chosen, or the language changed: every placed widget shows it. */
    static void refresh(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            int[] ids = m.getAppWidgetIds(new ComponentName(c, RemoteWidget.class));
            for (int id : ids) m.updateAppWidget(id, views(c, m.getAppWidgetOptions(id)));
        } catch (Exception e) {
            Diag.log("widget", "refresh: " + e);
        }
    }

    @Override public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        L.init(c);
        for (int id : ids) m.updateAppWidget(id, views(c, m.getAppWidgetOptions(id)));
    }

    @Override public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle o) {
        L.init(c);
        m.updateAppWidget(id, views(c, o));
    }

    private static RemoteViews views(Context c, Bundle o) {
        SharedPreferences p = c.getSharedPreferences("fling", Context.MODE_PRIVATE);
        String host = p.getString("host", null);
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_remote);
        v.setTextViewText(R.id.w_name, host == null ? L.t("Откройте Flingport") : p.getString("name", L.t("ТВ")));
        boolean tall = o != null && o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 0) >= TALL;
        v.setViewVisibility(R.id.w_arrows, tall ? View.VISIBLE : View.GONE);
        PendingIntent open = PendingIntent.getActivity(c, 0,
                new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        v.setOnClickPendingIntent(R.id.w_name, open);
        String[] says = {L.t("Питание"), L.t("Влево"), L.t("Вверх"), "OK", L.t("Вниз"), L.t("Вправо"), L.t("Назад"),
                L.t("Домой"), L.t("Тише"), L.t("Пауза"), L.t("Громче")};
        for (int i = 0; i < KEYS.length; i++) {
            v.setContentDescription(KEYS[i][0], says[i]);
            v.setOnClickPendingIntent(KEYS[i][0], host == null ? open : PendingIntent.getBroadcast(c, KEYS[i][1],
                    new Intent(c, RemoteWidget.class).setAction(A_KEY).putExtra("code", KEYS[i][1]),
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        }
        return v;
    }

    @Override public void onReceive(Context c, Intent i) {
        if (!A_KEY.equals(i.getAction())) { super.onReceive(c, i); return; }
        final Context app = c.getApplicationContext();
        L.init(app);
        final String host = app.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("host", null);
        final int code = i.getIntExtra("code", 0);
        if (host == null || code == 0) return;
        if (code == Atv.POWER && !Power.take(host, SystemClock.elapsedRealtime())) return;   // a double tap is one press
        final PendingResult done = goAsync();                     // the key leaves on another thread
        new Thread(() -> {
            try {
                send(app, host, code);
            } catch (Exception e) {
                Diag.log("widget", "key " + code + ": " + e);
            } finally {
                done.finish();
            }
        }, "widget-key").start();
    }

    private static synchronized void send(Context app, String host, int code) throws Exception {
        Atv fg = TvRemoteService.foregroundAtv;                  // Flingport is open: its own session
        if (fg != null) { fg.key(host, code); return; }
        if (atv == null) {
            atv = new Atv(app, new Atv.Listener() {
                public void onPower(Boolean on) {}
                public void onApp(String pkg) {}
                public void onPairing(String state, String message) {}
                public void onError(String message) { Diag.log("widget", message); }
            });
            atv.links = new TvLinks(app, (link, state, msg) -> {});   // Samsung, LG and the rest: their own remote
        }
        if (atv.links.of(host) == null) {                          // Android TV: debugging first, as the app does
            try {
                if (adb == null) adb = new Adb(app);
                adb.shellQuiet(host, code == Atv.POWER ? Power.ADB : "input keyevent " + code);   // never asks "Allow debugging?"
                return;
            } catch (Exception e) {
                if (!atv.paired(host)) throw e;
            }
        }
        atv.key(host, code);
        Thread.sleep(2500);                                         // the session connects and sends before the process may go
    }
}
