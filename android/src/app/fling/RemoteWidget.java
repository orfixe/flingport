// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.widget.RemoteViews;
import org.json.JSONObject;
import org.json.JSONArray;
import java.util.List;
import java.util.ArrayList;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** The remotes on the home screen. Four of them in the launcher's list, one code:
 *    RemoteWidget  the TV's name, power; volume and pause
 *    Strip         one row: power, volume, pause
 *    Small         power and pause
 *    Pad           the arrows as a cross, back and home
 *  Few keys, large ones: a key a finger can't miss is the point of a widget.
 *  Power is red; a dot says whether the TV was there the last time it was looked for.
 *
 *  Nothing here runs by itself. A key is one short piece of work inside its broadcast: is the TV
 *  there (one connect, 1.5 s at most), the key, and the session closes IDLE_MS after the last key.
 *  What it shows (the app, how loud, on or off) is what the TV said last. It is renewed by a key, by the app while it is open, and by one alarm that never wakes the
 *  phone (it waits until the phone is awake anyway) and looks only with the screen on. No timer of
 *  its own, no service, no wake lock: asleep, the phone does nothing for the widget. */
public class RemoteWidget extends AppWidgetProvider {
    public static class Strip extends RemoteWidget { @Override int layout() { return R.layout.widget_strip; } }
    public static class Small extends RemoteWidget { @Override int layout() { return R.layout.widget_power; } }
    public static class Pad extends RemoteWidget { @Override int layout() { return R.layout.widget_pad; } }

    public static class Volume extends RemoteWidget { @Override int layout() { return R.layout.widget_volume; } }
    public static class Square extends RemoteWidget { @Override int layout() { return R.layout.widget_square; } }
    public static class Media extends RemoteWidget { @Override int layout() { return R.layout.widget_media; } }
    public static class Apps extends RemoteWidget { @Override int layout() { return R.layout.widget_apps; } }
    public static class One extends RemoteWidget { @Override int layout() { return R.layout.widget_one; } }

    int layout() { return R.layout.widget_remote; }

    private static final Class<?>[] ALL = {RemoteWidget.class, Strip.class, Small.class, Pad.class,
            Volume.class, Square.class, Media.class, Apps.class, One.class};
    private static final int[] LAYOUTS = {R.layout.widget_remote, R.layout.widget_strip, R.layout.widget_power, R.layout.widget_pad,
            R.layout.widget_volume, R.layout.widget_square, R.layout.widget_media, R.layout.widget_apps, R.layout.widget_one};
    private static final int[][] TILES = {{R.id.w_app0, R.id.w_app0_icon, R.id.w_app0_name}, {R.id.w_app1, R.id.w_app1_icon, R.id.w_app1_name},
            {R.id.w_app2, R.id.w_app2_icon, R.id.w_app2_name}, {R.id.w_app3, R.id.w_app3_icon, R.id.w_app3_name}};

    static final String A_KEY = "app.fling.widget.KEY", A_LOOK = "app.fling.widget.LOOK", A_APP = "app.fling.widget.APP", A_OPEN = "app.fling.widget.OPEN";
    /** A key that didn't go says why in the name's place for this long, ms. */
    private static final long SAY_MS = 6000;
    /** A press and "on" / "off" show in the status line for this long, ms. */
    private static final long PRESS_MS = 1800, STATE_MS = 3000;
    /** One connect to see whether the TV is there, ms. */
    private static final int LOOK_MS = 1500;
    private static final int[][] KEYS = {
            {R.id.w_power, Atv.POWER}, {R.id.w_left, Atv.LEFT}, {R.id.w_up, Atv.UP}, {R.id.w_ok, Atv.OK},
            {R.id.w_down, Atv.DOWN}, {R.id.w_right, Atv.RIGHT}, {R.id.w_back, Atv.BACK}, {R.id.w_home, Atv.HOME},
            {R.id.w_voldown, Atv.VOL_DOWN}, {R.id.w_play, Atv.PLAY_PAUSE}, {R.id.w_volup, Atv.VOL_UP},
            {R.id.w_rew, Atv.REWIND}, {R.id.w_fwd, Atv.FFWD}};

    /** FlingPort is on screen: it holds the remote session, so the widget's keys go through it. */
    static volatile Atv foregroundAtv;

    // one session while keys keep coming; closed IDLE_MS after the last one
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static Atv atv;
    private static Adb adb;
    private static String lastHost;
    private static long lastAt;
    private static final Object CLOSE = new Object();
    private static Context appCtx;
    private static final Runnable close = () -> {
        Atv a;
        synchronized (CLOSE) { a = atv; atv = null; lastHost = null; }   // a lock of its own: never waits for a key on the main thread
        if (a != null) a.disconnect();                                // the TV's own remotes (Samsung, LG) with it
        if (appCtx != null) refresh(appCtx);                          // the name is back in place of "didn't go"
    };

    /** The key didn't go: say why where the name is, and in the log. */
    private static void say(Context app, String why) {
        Diag.log("widget", "not sent: " + why);
        SharedPreferences.Editor e = prefs(app).edit();
        passing(app, e, why, SAY_MS);
        e.apply();
        refresh(app);
        if (!named(app)) main.post(() -> android.widget.Toast.makeText(app, why, android.widget.Toast.LENGTH_SHORT).show());
        main.removeCallbacks(close);
        main.postDelayed(close, SAY_MS + 500);
    }

    /** The press shows at once, in the status line; the TV's own answer (on, off, the level) comes after it. */
    private static void pressed(Context app, int code) {
        final String line;
        final Shown s = Shown.of(app);
        if (code == Atv.POWER) line = s.power == 1 ? L.t("Выключаю…") : s.power == 0 ? L.t("Включаю…") : L.t("Питание…");
        else if (code == Atv.PLAY_PAUSE || code == Atv.REWIND || code == Atv.FFWD) line = says(code);
        else if ((code == Atv.VOL_UP || code == Atv.VOL_DOWN) && s.vol < 0) line = says(code);   // else the level itself moves
        else return;                                                  // arrows: the TV's screen shows it
        SharedPreferences.Editor e = prefs(app).edit();
        passing(app, e, line, PRESS_MS);
        e.apply();
        refresh(app);
    }

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("fling", Context.MODE_PRIVATE); }

    // ---------------------------------------------------------------- what the widgets show

    /** Another TV, another language, a new answer: every placed widget shows it. No network. */
    static void refresh(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            for (int k = 0; k < ALL.length; k++)
                for (int id : m.getAppWidgetIds(new ComponentName(c, ALL[k])))
                    m.updateAppWidget(id, views(c, LAYOUTS[k], m.getAppWidgetOptions(id)));
        } catch (Exception e) {
            Diag.log("widget", "refresh: " + e);
        }
    }

    /** A widget with the TV's name is placed: the reason shows there. The others have no line of text. */
    private static boolean named(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            for (Class<?> k : new Class<?>[]{RemoteWidget.class, Strip.class, Pad.class, Media.class})
                if (m.getAppWidgetIds(new ComponentName(c, k)).length > 0) return true;
            return false;
        } catch (Exception e) { return true; }
    }

    private static boolean placed(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            for (Class<?> k : ALL) if (m.getAppWidgetIds(new ComponentName(c, k)).length > 0) return true;
        } catch (Exception ignored) {}
        return false;
    }

    @Override public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        L.init(c);
        for (int id : ids) m.updateAppWidget(id, views(c, layout(), m.getAppWidgetOptions(id)));
        if (prefs(c).getString("host", null) != null) later(c, WidgetState.AGAIN_MS);   // just placed, or a restart took the alarm
    }

    @Override public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle o) {
        L.init(c);
        m.updateAppWidget(id, views(c, layout(), o));
    }

    /** The last widget is gone: nothing is left to look for. */
    @Override public void onDisabled(Context c) {
        if (!placed(c)) c.getSystemService(AlarmManager.class).cancel(lookLater(c));
    }

    /** What a widget shows: read from the settings, or made up for a picture of it (debug/java). */
    static final class Shown {
        String host, name, line;                    // the TV; the passing line: a press, "on", "off", why a key didn't go
        int dot, power = -1, vol = -1, max = 100;   // power: 1 on, 0 off, -1 the TV didn't say; vol -1: it didn't say
        boolean muted;
        String app;
        List<String[]> tiles = new ArrayList<>();                   // {name, link, package}: the app's first tiles

        static Shown of(Context c) {
            SharedPreferences p = prefs(c);
            Shown s = new Shown();
            long now = System.currentTimeMillis();
            s.host = p.getString("host", null);
            s.name = s.host == null ? L.t("Откройте FlingPort") : p.getString("name", L.t("ТВ"));
            s.line = now - p.getLong("w_say_at", 0) < p.getLong("w_say_for", SAY_MS) ? p.getString("w_say", null) : null;
            s.dot = WidgetState.dot(s.host, p.getString("w_host", null), p.getBoolean("w_on", false), p.getLong("w_at", 0), now);
            s.tiles = tiles(p, s.host);
            if (s.host != null && s.host.equals(p.getString("w_host", null))) {
                s.power = p.getInt("w_power", -1);
                s.app = p.getString("w_app", null);
                s.vol = p.getInt("w_vol", -1);
                s.max = p.getInt("w_max", 100);
                s.muted = p.getBoolean("w_muted", false);
            }
            return s;
        }

        String status(Context c) {
            if (line != null) return line;
            if (host == null) return "";
            // lineFor: another TV's last look must not keep "В сети" on this host
            switch (WidgetState.lineFor(host, prefs(c).getString("w_host", null),
                    prefs(c).getBoolean("w_on", false), prefs(c).getLong("w_at", 0),
                    System.currentTimeMillis(), power, app)) {
                case WidgetState.L_AWAY: return L.t("Не отвечает");
                case WidgetState.L_OFF: return "";                  // "Выключен" was said when it went off; the grey dot stays
                case WidgetState.L_APP: return TvIcons.appLabel(c, app);
                case WidgetState.L_ONLINE: return L.t("В сети");
                default: return L.t("Обновить");
            }
        }

        boolean silent() { return vol < 0 || power == 0; }          // off: its level says nothing

        String level() { return silent() ? "" : muted ? L.t("Без звука") : WidgetState.percent(vol, max) + " %"; }
    }

    private static RemoteViews views(Context c, int layout, Bundle o) {
        int w = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH);
        int h = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT);
        return views(c, layout, w, h, Shown.of(c));
    }

    /** w, h: the room the launcher gives, dp (0: unknown). A tall widget squeezed into one row becomes
     *  the strip, a strip pulled down becomes the tall one: keys never get too thin to hit. */
    static RemoteViews views(Context c, int layout, int w, int h, Shown s) {
        if (layout == R.layout.widget_remote && h > 0 && h < 124) layout = R.layout.widget_strip;
        else if (layout == R.layout.widget_strip && h >= 140) layout = R.layout.widget_remote;
        final String host = s.host;
        RemoteViews v = new RemoteViews(c.getPackageName(), layout);
        {                                                             // a view this layout doesn't have is skipped
            v.setTextViewText(R.id.w_name, s.name);
            v.setTextViewText(R.id.w_status, s.status(c));
            v.setTextViewText(R.id.w_volnum, s.level());
            final int dot = s.dot == WidgetState.ONLINE && s.power == 0 ? WidgetState.UNKNOWN : s.dot;      // on standby: there, but not lit
            v.setInt(R.id.w_dot, "setColorFilter", c.getColor(dot == WidgetState.ONLINE ? R.color.widget_on
                    : dot == WidgetState.OFFLINE ? R.color.widget_off : R.color.widget_unknown));
        }
        v.setTextViewText(R.id.w_vollabel, L.t("Громкость"));
            v.setViewVisibility(R.id.w_bar, s.silent() ? android.view.View.GONE : android.view.View.VISIBLE);   // no level: no empty bar
        v.setProgressBar(R.id.w_bar, 100, s.silent() || s.muted ? 0 : WidgetState.percent(s.vol, s.max), false);
        if (layout == R.layout.widget_strip)
            v.setViewVisibility(R.id.w_play, w > 0 && w < 270 ? android.view.View.GONE : android.view.View.VISIBLE);
        PendingIntent open = PendingIntent.getActivity(c, 0,
                new Intent(c, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent look = host == null ? open : PendingIntent.getBroadcast(c, 1,     // a tap on the status: look now
                new Intent(c, Keys.class).setAction(A_LOOK).putExtra("asked", true).addFlags(Intent.FLAG_RECEIVER_FOREGROUND),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (layout == R.layout.widget_volume || layout == R.layout.widget_square) {     // the number is the only text there
            if (s.silent()) v.setTextViewText(R.id.w_volnum, "—");
            v.setOnClickPendingIntent(R.id.w_volnum, look);
        }
        if (layout == R.layout.widget_apps) tiles(c, v, s, open);
        v.setOnClickPendingIntent(R.id.w_name, open);
        v.setOnClickPendingIntent(R.id.w_status, look);
        v.setOnClickPendingIntent(R.id.w_dot, look);
        {                                                             // TalkBack: status/dot follow the current look
            String st = s.status(c);
            if (host == null) {
                v.setContentDescription(R.id.w_name, s.name);
                v.setContentDescription(R.id.w_status, s.name);
                v.setContentDescription(R.id.w_dot, s.name);
            } else if (!st.isEmpty()) {
                String a11y = WidgetState.inviteRecheck(s.dot)
                        ? L.f("%s. Нажмите, чтобы проверить связь с этим ТВ.", st) : st;
                v.setContentDescription(R.id.w_status, a11y);
                v.setContentDescription(R.id.w_dot, a11y);
                v.setContentDescription(R.id.w_name, s.name);
            } else {
                v.setContentDescription(R.id.w_name, s.name);
                v.setContentDescription(R.id.w_status, s.name);
                v.setContentDescription(R.id.w_dot, s.name);
            }
        }
        boolean ours = Guard.genuine(c);                              // a repacked copy sends nothing, as in the app
        for (int[] key : KEYS) {
            v.setContentDescription(key[0], says(key[1]));
            v.setOnClickPendingIntent(key[0], host == null || !ours ? open : PendingIntent.getBroadcast(c, 100 + key[1],
                    new Intent(c, Keys.class).setAction(A_KEY).putExtra("code", key[1])
                            .addFlags(Intent.FLAG_RECEIVER_FOREGROUND),      // a tap: delivered at once
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        }
        return v;
    }

    /** The tiles of the chosen TV as the app last showed them (MainActivity.buildApps). */
    static List<String[]> tiles(SharedPreferences p, String host) {
        List<String[]> out = new ArrayList<>();
        try {
            JSONObject o = new JSONObject(p.getString("w_tiles", "{}"));
            JSONArray a = o.optJSONArray("apps");
            if (host == null || a == null || !host.equals(o.optString("host"))) return out;
            for (int i = 0; i < a.length() && i < TILES.length; i++) {
                JSONArray t = a.getJSONArray(i);
                out.add(new String[]{t.getString(0), t.getString(1), t.getString(2)});
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** The app's tiles changed or were drawn: the widget has the same first four. */
    static void tell(Context c, String host, List<String[]> tiles) {
        JSONArray a = new JSONArray();
        for (int i = 0; i < tiles.size() && i < TILES.length; i++) a.put(new JSONArray(java.util.Arrays.asList(tiles.get(i))));
        try {
            String now = new JSONObject().put("host", host).put("apps", a).toString();
            SharedPreferences p = prefs(c);
            StringBuilder icons = new StringBuilder();                // an icon read since: drawn too
            for (int i = 0; i < tiles.size() && i < TILES.length; i++) icons.append(TvIcons.icon(c, tiles.get(i)[2]) == null ? '0' : '1');
            if (now.equals(p.getString("w_tiles", null)) && icons.toString().equals(p.getString("w_tiles_icons", null))) return;
            p.edit().putString("w_tiles", now).putString("w_tiles_icons", icons.toString()).apply();
            refresh(c);
        } catch (org.json.JSONException ignored) {}
    }

    private static void tiles(Context c, RemoteViews v, Shown s, PendingIntent open) {
        v.setTextViewText(R.id.w_empty, L.t("Приложения появятся, когда вы откроете FlingPort"));
        v.setViewVisibility(R.id.w_empty, s.tiles.isEmpty() ? android.view.View.VISIBLE : android.view.View.GONE);
        v.setOnClickPendingIntent(R.id.w_empty, open);
        for (int i = 0; i < TILES.length; i++) {
            boolean there = i < s.tiles.size();
            v.setViewVisibility(TILES[i][0], there ? android.view.View.VISIBLE : android.view.View.GONE);
            if (!there) continue;
            String[] t = s.tiles.get(i);
            android.graphics.Bitmap b = TvIcons.icon(c, t[2]);
            if (b != null) {
                int side = Math.max(b.getWidth(), b.getHeight());     // four of them cross to the launcher in one message
                if (side > 192) b = android.graphics.Bitmap.createScaledBitmap(b, Math.max(1, b.getWidth() * 192 / side), Math.max(1, b.getHeight() * 192 / side), true);
            }
            v.setImageViewBitmap(TILES[i][1], b != null ? b : letter(c, t[0]));
            v.setTextViewText(TILES[i][2], t[0]);
            v.setContentDescription(TILES[i][0], t[0]);
            v.setOnClickPendingIntent(TILES[i][0], !Guard.genuine(c) ? open : PendingIntent.getBroadcast(c, 400 + i,
                    new Intent(c, Keys.class).setAction(A_APP).putExtra("tile", i).addFlags(Intent.FLAG_RECEIVER_FOREGROUND),
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        }
    }

    /** No icon was read from the TV: the name's first letter on a tile. */
    private static android.graphics.Bitmap letter(Context c, String name) {
        final int px = 144;
        android.graphics.Bitmap b = android.graphics.Bitmap.createBitmap(px, px, android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas k = new android.graphics.Canvas(b);
        android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        p.setColor(c.getColor(R.color.widget_key));
        k.drawRoundRect(0, 0, px, px, px * 0.3f, px * 0.3f, p);
        p.setColor(c.getColor(R.color.widget_fg));
        p.setTextSize(px * 0.5f);
        p.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        p.setTextAlign(android.graphics.Paint.Align.CENTER);
        String l = name == null || name.trim().isEmpty() ? "?" : name.trim().substring(0, name.trim().offsetByCodePoints(0, 1)).toUpperCase(java.util.Locale.ROOT);
        k.drawText(l, px / 2f, px / 2f - (p.ascent() + p.descent()) / 2, p);
        return b;
    }

    /** A key's name, for TalkBack and "sent". */
    static String says(int code) {
        switch (code) {
            case Atv.POWER: return L.t("Питание");
            case Atv.LEFT: return L.t("Влево");
            case Atv.RIGHT: return L.t("Вправо");
            case Atv.UP: return L.t("Вверх");
            case Atv.DOWN: return L.t("Вниз");
            case Atv.OK: return "OK";
            case Atv.BACK: return L.t("Назад");
            case Atv.HOME: return L.t("Домой");
            case Atv.VOL_DOWN: return L.t("Тише");
            case Atv.VOL_UP: return L.t("Громче");
            case Atv.MUTE: return L.t("Без звука");
            case Atv.PLAY_PAUSE: return L.t("Пауза / пуск");
            case Atv.REWIND: return L.t("Перемотка назад");
            case Atv.FFWD: return L.t("Перемотка вперёд");
            default: return L.t("Кнопка");
        }
    }

    private static android.widget.Toast sentToast;

    /** Settings → Remote → "Say when a key was sent" (off at first). Any thread; one message at a time. */
    static void sent(Context c, int code) { sent(c, says(code)); }

    private static void sent(Context c, String what) {
        if (!prefs(c).getBoolean("say_sent", false)) return;
        final Context app = c.getApplicationContext();
        main.post(() -> {
            if (sentToast != null) sentToast.cancel();
            sentToast = android.widget.Toast.makeText(app, L.f("Отправлено: %s", what), android.widget.Toast.LENGTH_SHORT);
            sentToast.show();
        });
    }

    /** What the TV itself says (its session: the widget's or the app's). Null: nothing new about that. */
    static void learn(Context c, String host, int[] vol, Boolean on, String app) {
        SharedPreferences p = prefs(c);
        if (host == null || !host.equals(p.getString("host", null))) return;
        SharedPreferences.Editor e = p.edit();
        boolean same = host.equals(p.getString("w_host", null)), news = !same;
        if (!same) forget(e).putString("w_host", host).putBoolean("w_on", true).putLong("w_at", System.currentTimeMillis());
        if (vol != null && (!same || vol[0] != p.getInt("w_vol", -1) || vol[1] != p.getInt("w_max", 100)
                || (vol[2] != 0) != p.getBoolean("w_muted", false))) {
            e.putInt("w_vol", vol[0]).putInt("w_max", vol[1]).putBoolean("w_muted", vol[2] != 0);
            news = true;
        }
        if (on != null && (!same || (on ? 1 : 0) != p.getInt("w_power", -1))) {
            e.putInt("w_power", on ? 1 : 0);
            if (same && p.getInt("w_power", -1) >= 0) passing(c, e, on ? L.t("Включён") : L.t("Выключен"), STATE_MS);   // it changed: said, then gone
            news = true;
        }
        if (app != null && !app.isEmpty() && (!same || !app.equals(p.getString("w_app", null)))) { e.putString("w_app", app); news = true; }
        if (!news) return;
        e.apply();
        refresh(c);
    }

    /** A line in place of the status for `ms`, then the status again. The caller applies and refreshes. */
    private static void passing(Context c, SharedPreferences.Editor e, String line, long ms) {
        e.putString("w_say", line).putLong("w_say_at", System.currentTimeMillis()).putLong("w_say_for", ms);
        final Context app = c.getApplicationContext();
        main.postDelayed(() -> refresh(app), ms + 100);
    }

    /** Another TV: the last one's level and app aren't this one's. */
    private static SharedPreferences.Editor forget(SharedPreferences.Editor e) {
        return e.remove("w_vol").remove("w_max").remove("w_muted").remove("w_power").remove("w_app");
    }

    // ---------------------------------------------------------------- is the TV there

    /** The app, while it is open, tells what it sees (it checks anyway): the dot costs nothing then. */
    static void seen(Context c, String host, boolean on) {
        SharedPreferences p = prefs(c);
        if (!WidgetState.worthTelling(host, on, p.getString("w_host", null), p.getBoolean("w_on", false), p.getLong("w_at", 0),
                System.currentTimeMillis())) return;
        if (!placed(c)) return;
        mark(c, host, on);
    }

    private static void mark(Context c, String host, boolean on) {
        SharedPreferences p = prefs(c);
        SharedPreferences.Editor e = p.edit();
        if (!host.equals(p.getString("w_host", null))) forget(e);
        e.putString("w_host", host).putBoolean("w_on", on).putLong("w_at", System.currentTimeMillis()).apply();
        refresh(c);
        later(c, WidgetState.AGAIN_MS);
    }

    private static void later(Context c, long ms) {
        try {                                                         // ELAPSED_REALTIME without _WAKEUP: waits for the phone to be awake
            c.getSystemService(AlarmManager.class).set(AlarmManager.ELAPSED_REALTIME,
                    SystemClock.elapsedRealtime() + ms, lookLater(c));
        } catch (Exception e) {
            Diag.log("widget", "alarm: " + e);
        }
    }

    private static PendingIntent lookLater(Context c) {
        return PendingIntent.getBroadcast(c, 2, new Intent(c, Keys.class).setAction(A_LOOK),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** Wi-Fi, a cable or a VPN (Tailscale): a TV can be there. Mobile data alone: it can't, nothing is sent. */
    private static boolean lan(Context c) {
        try {
            Lan.init(c);
            if (Lan.here()) return true;                              // Wi-Fi without internet: Android's main network is the mobile one then
            ConnectivityManager cm = c.getSystemService(ConnectivityManager.class);
            NetworkCapabilities n = cm.getNetworkCapabilities(cm.getActiveNetwork());
            return n != null && (n.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || n.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)
                    || n.hasTransport(NetworkCapabilities.TRANSPORT_VPN));
        } catch (Exception e) {
            return true;                                              // can't tell: let the connect say
        }
    }

    /** One short connect to the port this TV's remote lives on. Blocking, 2 × LOOK_MS at most. */
    private static boolean there(TvLinks links, String host) {
        boolean fake = Tailnet.fakesConnects(host);                   // a VPN that accepts everything: only the TV's own answer counts
        TvLink k = links.of(host);
        if (k != null) {
            if (!fake && k.pingMs(host, LOOK_MS) >= 0) return true;
            int[] ports = k.ports();
            return ports.length > 0 && (fake ? Tailnet.talksBackMs(host, ports[0], LOOK_MS) : Tailnet.connectMs(host, ports[0], LOOK_MS)) >= 0;
        }
        for (int port : new int[]{6466, 5555})                        // the remote; debugging when the remote is off
            if ((fake ? Tailnet.talksBackMs(host, port, LOOK_MS) : Tailnet.connectMs(host, port, LOOK_MS)) >= 0) return true;
        return false;
    }

    // ---------------------------------------------------------------- a key, a look

    /** The taps and the alarm. Not exported: a widget provider must be open to the launcher, and a key
     *  for the TV must not be something any other app on the phone can send through it. */
    public static class Keys extends android.content.BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) { RemoteWidget.tapped(this, c, i); }
    }

    private static void tapped(android.content.BroadcastReceiver r, Context c, Intent i) {
        final String a = i.getAction();
        if (!A_KEY.equals(a) && !A_LOOK.equals(a) && !A_APP.equals(a) && !A_OPEN.equals(a)) return;
        final Context app = c.getApplicationContext();
        L.init(app);
        final String host = prefs(app).getString("host", null);
        if (host == null) return;
        final int code = i.getIntExtra("code", 0);
        if (A_KEY.equals(a) && (code == 0 || !Guard.genuine(app))) return;
        final List<String[]> tiles = A_APP.equals(a) ? tiles(prefs(app), host) : null;
        final int tile = i.getIntExtra("tile", -1);
        final String[] open = A_OPEN.equals(a) ? i.getStringArrayExtra("app") : null;    // {name, link, package}
        if (A_OPEN.equals(a) && (open == null || open.length != 3 || !Guard.genuine(app))) return;
        if (tiles != null && (tile < 0 || tile >= tiles.size() || !Guard.genuine(app))) return;
        if (A_LOOK.equals(a) && !i.getBooleanExtra("asked", false)) {  // the alarm: only with the screen on, only with a widget
            PowerManager pm = app.getSystemService(PowerManager.class);
            if (!placed(app)) return;
            if ((pm != null && !pm.isInteractive()) || !lan(app)) {        // the old answer fades to grey, no network; asked again later
                refresh(app);
                later(app, WidgetState.ASLEEP_MS);
                return;
            }
        }
        if (code == Atv.POWER && !Power.take(host, SystemClock.elapsedRealtime())) return;   // a double tap is one press
        Diag.log("widget", (A_KEY.equals(a) ? "tap, key " + code : tiles != null ? "tap, " + tiles.get(tile)[2] : open != null ? "tap, " + open[2] : "look") + " for " + host);
        if (A_KEY.equals(a)) pressed(app, code);
        final android.content.BroadcastReceiver.PendingResult done = r.goAsync();                         // the network is never touched on the main thread
        final long at = SystemClock.elapsedRealtime();
        new Thread(() -> {
            try {
                if (A_KEY.equals(a)) press(app, host, code, at);
                else if (tiles != null) start(app, host, tiles.get(tile), at);
                else if (open != null) start(app, host, open, at);
                else look(app, host);
            } catch (Exception e) {
                Diag.log("widget", a + ": " + e);
            } finally {
                done.finish();
            }
        }, "widget").start();
    }

    private static synchronized void look(Context app, String host) throws InterruptedException {
        if (new IrRemote(app).handles(host)) return;                  // IR: no network, nothing to look for
        if (!lan(app)) { refresh(app); return; }
        Atv fg = foregroundAtv;                       // FlingPort is on screen: it tells by itself (learn)
        if (fg != null) { mark(app, host, there(fg.links, host)); return; }
        final Atv s = session(app);
        boolean on = there(s.links, host);
        mark(app, host, on);
        if (!on) return;
        final long from = SystemClock.elapsedRealtime();
        String tv = behind(app, host, true);
        if (tv != null && tva.read(tv)) learnBehind(app, host, tv);
        TvLink k = s.links.of(host);
        if (k != null) {                                              // only a TV that said yes to this phone: no question on its screen
            if (k.allowed(host)) { k.connect(host); Thread.sleep(2500); learnLink(app, k); }
        } else if (s.paired(host)) {                                  // a session with no key: the TV tells what is on it, and how loud
            final CountDownLatch told = new CountDownLatch(1);
            s.keyThen(host, 0, () -> false, v -> told.countDown());
            long left = Math.max(500, 5000 - (SystemClock.elapsedRealtime() - from));      // a broadcast has 10 s in all
            if (told.await(left, TimeUnit.MILLISECONDS)) Thread.sleep(700);
        }
    }

    private static volatile TvAudio tva;                              // kept between keys: which TV it is and its last level
    private static TvLinks links;

    /** The TV a box is plugged into, when the volume is set there (as in the app: TvAudio), or null.
     *  `find`: may look for it on the network (slow). */
    private static String behind(Context app, String host, boolean find) {
        TvAudio a = tva;
        if (a == null || !prefs(app).getBoolean("tv_behind", true)) return null;
        if (find && a.needsFind(host, true)) a.find(host);
        return a.tv(host, true);
    }

    private static void learnBehind(Context app, String host, String tv) {
        int v = tva.level(tv);
        Diag.log("widget", "the TV behind it says: volume " + v);
        if (v >= 0) learn(app, host, new int[]{v, 100, tva.muted(tv) ? 1 : 0}, null, null);
    }

    /** A volume key when the sound is set on the TV behind the box: there, not on the box (it stays at
     *  its top). False: no such TV, the key goes to the device itself. */
    private static boolean volumeBehind(Context app, String host, int code) {
        if (code != Atv.VOL_UP && code != Atv.VOL_DOWN) return false;
        session(app);
        String tv = behind(app, host, true);
        if (tv == null) return false;
        long now = SystemClock.elapsedRealtime();
        boolean ok = tva.step(tv, code);
        Diag.log("widget", "key " + code + " to the TV behind it" + (ok ? "" : ": no answer") + ", " + (SystemClock.elapsedRealtime() - now) + " ms");
        if (!ok) { say(app, L.t("Не отвечает")); return true; }
        learnBehind(app, host, tv);
        sent(app, code);
        return true;
    }

    /** A volume key left and the TV says nothing about its level: the one known before is no longer true. */
    private static void levelUnknown(Context app, String host) {
        main.postDelayed(() -> {
            Atv a = atv;
            SharedPreferences p = prefs(app);
            if (a == null || a.volume(host) != null || !host.equals(p.getString("w_host", null)) || !p.contains("w_vol")) return;
            p.edit().remove("w_vol").remove("w_max").remove("w_muted").apply();
            refresh(app);
        }, 1500);
    }

    private static void learnLink(Context app, TvLink k) {
        String host = prefs(app).getString("host", null);
        int v = host == null ? -1 : k.volume(host);
        if (v >= 0) learn(app, host, new int[]{v, 100, 0}, null, null);
    }

    private static Atv session(Context app) {
        appCtx = app;
        synchronized (CLOSE) { return sessionLocked(app); }
    }

    private static Atv sessionLocked(Context app) {
        if (atv == null) {
            atv = new Atv(app, new Atv.Listener() {
                private String host() { return prefs(app).getString("host", null); }
                public void onPower(Boolean on) {
                    Diag.log("widget", "the TV says: " + (on == null ? "?" : on ? "on" : "off"));
                    learn(app, host(), null, on, null);
                }
                public void onApp(String pkg) { learn(app, host(), null, null, pkg); }
                @Override public void onVolume() {
                    Atv a = atv;
                    int[] v = a == null ? null : a.volume(host());
                    if (v != null) Diag.log("widget", "the TV says: volume " + v[0] + " of " + v[1] + (v[2] != 0 ? ", muted" : ""));
                    if (behind(app, host(), false) == null) learn(app, host(), v, null, null);    // else the box's own: always its top
                }
                public void onPairing(String state, String message) {}
                public void onError(String message) { Diag.log("widget", message); }
            });
            if (links == null) {                                      // Samsung, LG and the rest: their own remote
                links = new TvLinks(app, (link, state, msg) -> { if (state.equals("volume") || state.equals("ready")) learnLink(app, link); });
                tva = new TvAudio(app, links);
            }
            atv.links = links;
        }
        main.removeCallbacks(close);
        main.postDelayed(close, WidgetState.IDLE_MS);                 // nothing stays open after the last key
        return atv;
    }

    /** `at`: when it was tapped. Taps wait for each other here; one that waited too long is dropped,
     *  as in the app: volume must not go on moving after the finger has stopped. */
    private static synchronized void press(Context app, String host, int code, long at) throws Exception {
        appCtx = app;
        if (WidgetState.late(at, SystemClock.elapsedRealtime())) { Diag.log("widget", "key " + code + " dropped: tapped over 2 s ago"); return; }
        IrRemote ir = new IrRemote(app);
        if (ir.handles(host)) {                                     // the phone's emitter; the burst leaves first
            int c = code == Atv.PLAY_PAUSE ? playOrPause(app, ir, host) : code;
            if (!ir.has(host, c)) { say(app, L.t("У ТВ нет такой кнопки")); return; }
            ir.key(host, c);
            sent(app, code);
            Thread.sleep(400);
            return;
        }
        Atv fg = foregroundAtv;                       // FlingPort is on screen: its own session
        if (fg != null) { fg.key(host, code); return; }               // the app says "sent" itself
        if (!lan(app)) { say(app, L.t("Нет Wi-Fi")); return; }        // mobile data only: the TV can't be there
        if (volumeBehind(app, host, code)) return;
        final long now = SystemClock.elapsedRealtime();
        final boolean live = WidgetState.live(host, lastHost, lastAt, now);
        final Atv s = session(app);
        if (!live) {                                                  // the first key looks first: an absent TV costs 3 s, not 20
            boolean on = there(s.links, host);
            mark(app, host, on);
            if (!on) {
                TvLink off = s.links.of(host);
                if (code == Atv.POWER && off != null) {               // asleep with its ports closed: only Wake-on-LAN reaches it
                    off.wake(host);
                    say(app, L.t("Включаю…"));
                    Thread.sleep(1000);
                } else say(app, L.t("Не отвечает"));
                return;
            }
        }
        boolean left;
        String how;
        if (s.links.of(host) != null) {                               // the TV's own remote: it connects and sends by itself
            how = "link";
            s.key(host, code);
            if (!live) Thread.sleep(2000);                            // the first key: until it has left
            left = true;
        } else if (s.paired(host)) {
            how = "remote";
            final CountDownLatch gone = new CountDownLatch(1);
            final boolean[] ok = {false};
            final AtomicInteger way = new AtomicInteger();            // who has the key: 0 nobody yet, 1 the remote, 2 given up on it
            s.keyThen(host, code, () -> way.compareAndSet(0, 1), v -> { ok[0] = v; gone.countDown(); });
            boolean said = gone.await(live ? 2500 : 4500, TimeUnit.MILLISECONDS);
            left = said ? ok[0] : !way.compareAndSet(0, 2);           // no answer yet, but the key is on its way: not twice
            if (!left && SystemClock.elapsedRealtime() - at < 6000)   // a broadcast has 10 s in all
                left = adbKey(app, host, code);                       // the remote didn't take it: debugging, if allowed
        } else {                                                      // not paired: debugging, if this TV already allowed the phone
            how = "adb";
            left = adbKey(app, host, code);
            if (!left) { say(app, L.t("Свяжите ТВ в приложении")); return; }
        }
        Diag.log("widget", "key " + code + " over " + how + (left ? "" : ": didn't leave") + ", " + (SystemClock.elapsedRealtime() - now) + " ms");
        if (!left) { say(app, L.t("Не отправлено")); return; }
        sent(app, code);
        if ((code == Atv.VOL_UP || code == Atv.VOL_DOWN) && s.links.of(host) == null) levelUnknown(app, host);
        lastHost = host;
        lastAt = SystemClock.elapsedRealtime();
        main.removeCallbacks(close);
        main.postDelayed(close, WidgetState.IDLE_MS);
    }

    /** Opens a tile's app on the TV, the way the app does (MainActivity.launchTile): the TV's own remote;
     *  debugging if this TV already allowed the phone; an app's own link over the paired remote. */
    private static synchronized void start(Context app, String host, String[] tile, long at) throws Exception {
        if (WidgetState.late(at, SystemClock.elapsedRealtime())) return;
        if (!lan(app)) { say(app, L.t("Нет Wi-Fi")); return; }
        final Atv s = session(app);
        boolean on = there(s.links, host);
        mark(app, host, on);
        if (!on) { say(app, L.t("Не отвечает")); return; }
        final String link = tile[1], pkg = tile[2];
        boolean left = false;
        String how = "link";
        if (s.links.of(host) != null) {
            s.launch(host, link.isEmpty() ? pkg : link);
            Thread.sleep(2000);
            left = true;
        } else {
            if (pkg.matches("[A-Za-z][\\w]*(\\.[\\w]+)+")) try {
                how = "adb";
                if (adb == null) adb = new Adb(app);
                String out = adb.shellQuiet(host, MainActivity.launchCommand(pkg));
                left = out != null && out.contains("Starting:") && !out.contains("Error");
            } catch (Exception e) { Diag.log("widget", "adb: " + e); }
            if (!left && s.paired(host) && WidgetState.ownLink(link)) {
                how = "remote";
                final CountDownLatch gone = new CountDownLatch(1);
                final boolean[] ok = {false};
                s.launchThen(host, link, v -> { ok[0] = v; gone.countDown(); });
                left = gone.await(4500, TimeUnit.MILLISECONDS) && ok[0];
            }
        }
        Diag.log("widget", pkg + " over " + how + (left ? "" : ": didn't open"));
        if (!left) { say(app, L.f("Чтобы открыть %s, нужна отладка на ТВ.", tile[0])); return; }
        sent(app, tile[0]);
    }

    /** An IR TV has two keys and says nothing back: pause and play take turns. */
    private static int playOrPause(Context app, IrRemote ir, String host) {
        int play = android.view.KeyEvent.KEYCODE_MEDIA_PLAY, pause = android.view.KeyEvent.KEYCODE_MEDIA_PAUSE;
        if (!ir.has(host, pause)) return play;
        if (!ir.has(host, play)) return pause;
        boolean paused = host.equals(prefs(app).getString("w_ir_paused", null));
        prefs(app).edit().putString("w_ir_paused", paused ? null : host).apply();
        return paused ? play : pause;
    }

    /** Over debugging, with a key the TV already allowed: never asks "Allow debugging?". */
    private static boolean adbKey(Context app, String host, int code) {
        try {
            if (adb == null) adb = new Adb(app);
            adb.shellQuiet(host, code == Atv.POWER ? Power.ADB : "input keyevent " + code);
            return true;
        } catch (Exception e) {
            Diag.log("widget", "adb: " + e);
            return false;
        }
    }
}
