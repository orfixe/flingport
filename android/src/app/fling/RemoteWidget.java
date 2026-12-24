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
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.os.Build;
import android.view.View;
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
 *  its own, no service, no wake lock: asleep, the phone does nothing for the widget.
 *
 *  Each placed widget may be set up by itself (WidgetPrefs, WidgetConfigActivity): another TV than
 *  the one chosen in the app, other keys, its own look. One never set up is the widget as it always
 *  was. What a TV said is kept per TV (WidgetPrefs.key): a widget shows only its own TV's words. */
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

    /** A widget kind's name in the app's own language (the launcher's list has it in the phone's). */
    static String kindName(Context c, android.appwidget.AppWidgetProviderInfo info) {
        try {
            int res = info == null ? R.string.widget_label : c.getPackageManager().getReceiverInfo(info.provider, 0).labelRes;
            Configuration conf = new Configuration(c.getResources().getConfiguration());
            conf.setLocale(java.util.Locale.forLanguageTag(L.code().replace('_', '-')));
            return c.createConfigurationContext(conf).getString(res == 0 ? R.string.widget_label : res);
        } catch (Exception e) {
            return info == null ? c.getString(R.string.widget_label) : info.loadLabel(c.getPackageManager());
        }
    }

    // in WidgetPrefs' order: REMOTE, STRIP, SMALL, PAD, VOLUME, SQUARE, MEDIA, APPS, ONE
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
    /** The app's whole list of a TV's tiles is kept for the widgets up to this many. */
    private static final int APPS_KEPT = 24;
    private static final int[][] KEYS = {                       // the view, its key, its icon
            {R.id.w_power, Atv.POWER, R.drawable.ic_w_power}, {R.id.w_left, Atv.LEFT, R.drawable.ic_w_left},
            {R.id.w_up, Atv.UP, R.drawable.ic_w_up}, {R.id.w_ok, Atv.OK, R.drawable.ic_w_ok},
            {R.id.w_down, Atv.DOWN, R.drawable.ic_w_down}, {R.id.w_right, Atv.RIGHT, R.drawable.ic_w_right},
            {R.id.w_back, Atv.BACK, R.drawable.ic_w_back}, {R.id.w_home, Atv.HOME, R.drawable.ic_w_home},
            {R.id.w_voldown, Atv.VOL_DOWN, R.drawable.ic_w_voldown}, {R.id.w_play, Atv.PLAY_PAUSE, R.drawable.ic_w_play},
            {R.id.w_volup, Atv.VOL_UP, R.drawable.ic_w_volup}, {R.id.w_rew, Atv.REWIND, R.drawable.ic_w_rew},
            {R.id.w_fwd, Atv.FFWD, R.drawable.ic_w_fwd}};

    /** FlingPort is on screen: it holds the remote session, so the keys of the widgets for its TV go through it. */
    static volatile Atv foregroundAtv;

    // a session per TV while keys keep coming, all closed IDLE_MS after the last key. Each TV has
    // its own, so what a session hears is about that TV and no other.
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static final java.util.Map<String, Atv> sessions = new java.util.HashMap<>();
    private static final java.util.Map<String, Long> keyAt = new java.util.HashMap<>();    // when each TV's last key left
    private static final Object CLOSE = new Object();
    private static Context appCtx;
    private static final Runnable close = () -> {
        List<Atv> all;
        synchronized (CLOSE) { all = new ArrayList<>(sessions.values()); sessions.clear(); keyAt.clear(); }   // a lock of its own: never waits for a key on the main thread
        for (Atv a : all) a.disconnect();                             // the TV's own remotes (Samsung, LG) with it
        if (appCtx != null) refresh(appCtx);                          // the name is back in place of "didn't go"
    };

    /** A key that didn't go shows "!" in its place for this long, ms, on a widget with no line of text. */
    private static final long FAIL_MS = 2000;
    /** {widget, key} of the tap this thread is at work for; key 0: a tile or the status. */
    private static final ThreadLocal<int[]> tapOf = new ThreadLocal<>();
    private static final int ELSEWHERE = -1;                          // no widget: the playback card, the Quick Settings tile

    /** A key pressed outside the widgets (the card, the tile) for the TV shown there: goes the widgets' way,
     *  and a refusal is said by a message, there being no widget to show it. */
    static Intent key(Context c, String host, int code) {
        return new Intent(c, Keys.class).addFlags(Intent.FLAG_RECEIVER_FOREGROUND).setAction(A_KEY)
                .putExtra("code", code).putExtra("host", host).putExtra("aloud", true);
    }

    private static final List<android.widget.Toast> told = new ArrayList<>();      // main thread

    /** The key didn't go: say why where the name is, and in the log. */
    private static void say(Context app, String host, String why) { say(app, host, why, null); }

    /** whole: more than the status line has room for, said by a message whichever widget it was; null:
     *  a message only when the widget tapped has no such line. */
    private static void say(Context app, String host, String why, String whole) {
        Diag.log("widget", "not sent: " + why);
        SharedPreferences.Editor e = prefs(app).edit();
        passing(app, e, host, why, SAY_MS);
        final int[] tap = tapOf.get();
        final boolean line = tap == null || tap[0] == 0 || tap[0] != ELSEWHERE && line(app, tap[0]);
        if (!line && tap[0] != ELSEWHERE && tap[1] != 0) {
            e.putString("w_fail", WidgetState.fail(tap[0], tap[1], System.currentTimeMillis()));
            main.postDelayed(() -> refresh(app), FAIL_MS + 100);
        }
        e.apply();
        refresh(app);
        if (tap != null && tap[0] == ELSEWHERE) PauseTile.refused(host, why);
        final String text = whole != null ? whole : line ? null : why;      // Android 13+: seen only with notifications allowed, the "!" always
        if (text != null) main.post(() -> {
            for (android.widget.Toast t : told) t.cancel();            // the next tap's message, not a queue of the same
            told.clear();
            for (String part : WidgetState.toasts(text)) {
                android.widget.Toast t = android.widget.Toast.makeText(app, part,
                        part.length() > 30 ? android.widget.Toast.LENGTH_LONG : android.widget.Toast.LENGTH_SHORT);
                told.add(t);
                t.show();
            }
        });
        main.removeCallbacks(close);
        main.postDelayed(close, SAY_MS + 500);
    }

    /** The TV doesn't answer: "Не отвечает" where the name is. When it is the phone's network, a message
     *  says so and what to do; else one names the TV, if the widget itself has no line for it. */
    private static void away(Context app, String host) {
        String why = Lan.why(host), name = savedTvs(app).get(host);
        boolean net = why != null && !why.equals(L.t(Lan.TV_OFF));
        int[] tap = tapOf.get();
        boolean line = tap == null || tap[0] == 0 || tap[0] != ELSEWHERE && line(app, tap[0]);
        say(app, host, L.t("Не отвечает"), net ? why : line ? null : L.f("%s не отвечает", name == null ? L.t("ТВ") : name));
    }

    /** The press shows at once, in the status line; the TV's own answer (on, off, the level) comes after it. */
    private static void pressed(Context app, String host, int code) {
        final String line;
        final Shown s = Shown.at(app, host);
        if (code == Atv.POWER) line = s.power == 1 ? L.t("Выключаю…") : s.power == 0 ? L.t("Включаю…") : L.t("Питание…");
        else if (code == Atv.PLAY_PAUSE || code == Atv.REWIND || code == Atv.FFWD) line = says(code);
        else if ((code == Atv.VOL_UP || code == Atv.VOL_DOWN) && s.vol < 0) line = says(code);   // else the level itself moves
        else return;                                                  // arrows: the TV's screen shows it
        SharedPreferences.Editor e = prefs(app).edit();
        passing(app, e, host, line, PRESS_MS);
        e.apply();
        refresh(app);
    }

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("fling", Context.MODE_PRIVATE); }

    /** Where `name` is kept for the TV at `host`: as ever for the app's TV, with the address for another. */
    private static String k(SharedPreferences p, String name, String host) {
        return WidgetPrefs.key(name, host, p.getString("host", null));
    }

    private static boolean ofApp(Context c, String host) { return host != null && host.equals(prefs(c).getString("host", null)); }

    // ---------------------------------------------------------------- each widget's own setup

    static WidgetPrefs cfg(Context c, int id) {
        return WidgetPrefs.parse(id == 0 ? null : prefs(c).getString(WidgetPrefs.cfgKey(id), null));
    }

    /** Saved from the setup screen: kept, shown, and a TV of its own is looked for at once. */
    static void save(Context c, int id, WidgetPrefs w) {
        final Context app = c.getApplicationContext();
        SharedPreferences.Editor e = prefs(app).edit();
        if (w.plain()) e.remove(WidgetPrefs.cfgKey(id)); else e.putString(WidgetPrefs.cfgKey(id), w.toString());
        e.apply();
        sweep(app);
        refresh(app);
        if (!w.pinned() || ofApp(app, w.host)) return;
        later(app, WidgetState.AGAIN_MS);
        app.sendBroadcast(tap(app, A_LOOK, id, w.host).putExtra("asked", true));
    }

    /** The placed widgets: {id, kind (WidgetPrefs.REMOTE…)}. */
    static List<int[]> placedIds(Context c) {
        List<int[]> out = new ArrayList<>();
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            for (int k = 0; k < ALL.length; k++)
                for (int id : m.getAppWidgetIds(new ComponentName(c, ALL[k]))) out.add(new int[]{id, k});
        } catch (Exception ignored) {}
        return out;
    }

    /** Which of the widgets this receiver is, or -1. */
    static int kindOf(ComponentName who) {
        for (int k = 0; k < ALL.length; k++) if (ALL[k].getName().equals(who.getClassName())) return k;
        return -1;
    }

    /** Which of the widgets this one is, or -1: not ours, or not placed. */
    static int kindOf(Context c, int id) {
        try {
            android.appwidget.AppWidgetProviderInfo i = AppWidgetManager.getInstance(c).getAppWidgetInfo(id);
            if (i != null && i.provider != null)
                for (int k = 0; k < ALL.length; k++) if (ALL[k].getName().equals(i.provider.getClassName())) return k;
        } catch (Exception ignored) {}
        return -1;
    }

    static int layoutOf(int kind) { return LAYOUTS[kind]; }
    static boolean has(int kind) { return kind >= 0 && kind < LAYOUTS.length; }

    private static int kind(int layout) {
        for (int k = 0; k < LAYOUTS.length; k++) if (LAYOUTS[k] == layout) return k;
        return WidgetPrefs.REMOTE;
    }

    /** The TVs placed widgets are set up for (not "the one chosen in the app"). */
    private static java.util.Set<String> pinned(Context c) {
        java.util.Set<String> out = new java.util.LinkedHashSet<>();
        for (int[] w : placedIds(c)) {
            WidgetPrefs f = cfg(c, w[0]);
            if (f.pinned()) out.add(f.host);
        }
        return out;
    }

    /** Is a widget showing this TV? Nothing is kept about any other. */
    private static boolean wanted(Context c, String host) {
        return host != null && (ofApp(c, host) || pinned(c).contains(host));
    }

    /** Every TV the widgets are for: the app's first, then the ones set up that the app still has. */
    private static List<String> hosts(Context c) {
        List<String> out = new ArrayList<>();
        String chosen = prefs(c).getString("host", null);
        if (chosen != null) out.add(chosen);
        java.util.Set<String> own = pinned(c);
        own.remove(chosen);
        if (own.isEmpty()) return out;
        java.util.Map<String, String> saved = savedTvs(c);
        for (String h : own) if (saved.containsKey(h)) out.add(h);
        return out;
    }

    /** The TVs the app has: the chosen one, the ones added or kept (prefs "manual"), the ones with a
     *  remote of their own and the infrared ones. Address → name, as the app's list calls them. */
    static java.util.LinkedHashMap<String, String> savedTvs(Context c) { return savedTvs(c, true); }

    /** chosen: with the TV chosen in the app, which may be on none of its lists. */
    static java.util.LinkedHashMap<String, String> savedTvs(Context c, boolean withChosen) {
        final Context app = c.getApplicationContext();
        SharedPreferences p = prefs(app);
        java.util.LinkedHashMap<String, String> out = new java.util.LinkedHashMap<>();
        JSONObject given;
        try { given = new JSONObject(p.getString("tv_names", "{}")); } catch (Exception e) { given = new JSONObject(); }
        String chosen = p.getString("host", null);
        if (chosen != null && withChosen) out.put(chosen, named(p.getString("name", null), chosen));
        List<JSONObject> manual = Saved.list(p.getString("manual", "[]"), "host");
        if (manual != null) for (JSONObject o : manual) {
            String h = o.optString("host"), id = Discovery.castId(o.optString("id", null));
            String n = id != null ? given.optString("id:" + id, "") : "";
            if (n.isEmpty()) n = given.optString("host:" + h, "");
            if (!out.containsKey(h)) out.put(h, named(n.isEmpty() ? o.optString("name") : n, h));
        }
        try {
            for (Discovery.Device d : links(app).known())
                if (!out.containsKey(d.host)) out.put(d.host, named(given.optString("host:" + d.host, d.name), d.host));
            for (Discovery.Device d : new IrRemote(app).devices()) if (!out.containsKey(d.host)) out.put(d.host, named(d.name, d.host));
        } catch (Exception e) {
            Diag.log("widget", "saved TVs: " + e);
        }
        return out;
    }

    /** A widget is set up for the app's TV by name. A TV the search found and the app remembers only
     *  as the chosen one would be "gone" for the widget the day another is chosen: it is kept with the
     *  added ones (prefs "manual"), as the app itself keeps the chosen TVs it can tell apart. */
    static void keep(Context c, String host, String name) {
        SharedPreferences p = prefs(c);
        if (!host.equals(p.getString("host", null)) || savedTvs(c, false).containsKey(host)) return;
        try {
            JSONArray a = new JSONArray(p.getString("manual", "[]"));
            JSONObject o = new JSONObject().put("name", name.isEmpty() ? host : name).put("host", host);
            if (p.getString("host_id", null) != null) o.put("id", p.getString("host_id", null));
            p.edit().putString("manual", a.put(o).toString()).apply();
        } catch (org.json.JSONException ignored) {}
    }

    private static String named(String name, String host) {
        String n = MainActivity.plainName(name);
        return n.isEmpty() ? host : n;
    }

    /** The app found a saved TV at another address: the widgets set up for it follow. */
    static void moved(Context c, String from, String to) {
        if (from == null || to == null || from.equals(to)) return;
        SleepTimer.moved(c, from, to);
        SharedPreferences p = prefs(c);
        SharedPreferences.Editor e = null;
        for (int[] w : placedIds(c)) {
            WidgetPrefs f = cfg(c, w[0]);
            if (!from.equals(f.host)) continue;
            f.host = to;
            if (e == null) e = p.edit();
            e.putString(WidgetPrefs.cfgKey(w[0]), f.toString());
        }
        if (e == null) return;
        e.apply();
        sweep(c);
        refresh(c);
    }

    /** What was kept about a TV no widget is for any more. */
    private static void sweep(Context c) {
        SharedPreferences p = prefs(c);
        java.util.Set<String> keep = pinned(c);
        keep.remove(p.getString("host", null));                       // the app's TV is kept under the plain names
        SharedPreferences.Editor e = null;
        for (String key : p.getAll().keySet()) {
            String h = WidgetPrefs.keyHost(key);
            if (h == null || keep.contains(h)) continue;
            if (e == null) e = p.edit();
            e.remove(key);
        }
        if (e != null) e.apply();
    }

    // ---------------------------------------------------------------- what the widgets show

    /** Another TV, another language, a new answer: every placed widget shows it. No network. */
    static void refresh(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            for (int k = 0; k < ALL.length; k++)
                for (int id : m.getAppWidgetIds(new ComponentName(c, ALL[k])))
                    m.updateAppWidget(id, views(c, LAYOUTS[k], m.getAppWidgetOptions(id), id));
        } catch (Exception e) {
            Diag.log("widget", "refresh: " + e);
        }
    }

    /** Does this widget, at the size it has, show the status line (where the reason is said)? */
    private static boolean line(Context c, int id) {
        int kind = kindOf(c, id);
        if (kind < 0) return true;
        Bundle o = AppWidgetManager.getInstance(c).getAppWidgetOptions(id);
        boolean flat = c.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE;   // as views() has the two
        int w = o == null ? 0 : o.getInt(flat ? AppWidgetManager.OPTION_APPWIDGET_MAX_WIDTH : AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH);
        int h = o == null ? 0 : o.getInt(flat ? AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT : AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT);
        return statusFits(shape(LAYOUTS[kind], w, h), w, h, c.getResources().getConfiguration().fontScale);
    }

    /** The layout a widget takes in the room it has. */
    private static int shape(int layout, int w, int h) {
        if (layout != R.layout.widget_remote && layout != R.layout.widget_strip) return layout;
        if (WidgetState.strip(layout == R.layout.widget_strip, h)) return R.layout.widget_strip;
        return WidgetState.narrow(w) ? R.layout.widget_square : R.layout.widget_remote;
    }

    /** Is there room for the status line? Four layouts have one at all. */
    private static boolean statusFits(int layout, int w, int h, float font) {
        if (layout == R.layout.widget_strip) return !(h > 0 && h < 60 * font) && !(w > 0 && w < 220);
        if (layout == R.layout.widget_pad) return !(h > 0 && h < 200);
        if (layout == R.layout.widget_media) return !(h > 0 && h < 112);
        return layout == R.layout.widget_remote;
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
        for (int id : ids) m.updateAppWidget(id, views(c, layout(), m.getAppWidgetOptions(id), id));
        if (prefs(c).getString("host", null) != null || !pinned(c).isEmpty()) later(c, WidgetState.AGAIN_MS);   // just placed, or a restart took the alarm
    }

    @Override public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle o) {
        L.init(c);
        m.updateAppWidget(id, views(c, layout(), o, id));
    }

    /** Taken off the home screen: its setup goes with it. */
    @Override public void onDeleted(Context c, int[] ids) {
        SharedPreferences.Editor e = prefs(c).edit();
        for (int id : ids) e.remove(WidgetPrefs.cfgKey(id));
        e.apply();
        sweep(c);
    }

    /** Back from a backup under new numbers: each setup follows its widget. Every kind of widget hears
     *  this for its own, one after another, and one's new number may be another's old one: what was
     *  written a moment ago ("wcfg_restored") is not taken for an old setup. */
    @Override public void onRestored(Context c, int[] was, int[] now) {
        SharedPreferences p = prefs(c);
        java.util.Set<String> fresh = new java.util.HashSet<>();
        String[] mark = p.getString("wcfg_restored", "").split(":", 2);
        try {
            if (mark.length == 2 && Math.abs(System.currentTimeMillis() - Long.parseLong(mark[0])) < 10 * 60_000L)
                fresh.addAll(java.util.Arrays.asList(mark[1].split(",")));
        } catch (NumberFormatException ignored) {}
        String[] kept = new String[was.length];
        for (int i = 0; i < was.length; i++)
            kept[i] = fresh.contains(String.valueOf(was[i])) ? null : p.getString(WidgetPrefs.cfgKey(was[i]), null);
        SharedPreferences.Editor e = p.edit();
        for (int i = 0; i < was.length; i++) if (kept[i] != null) e.remove(WidgetPrefs.cfgKey(was[i]));
        for (int i = 0; i < was.length && i < now.length; i++) {
            if (kept[i] == null) continue;
            e.putString(WidgetPrefs.cfgKey(now[i]), kept[i]);
            fresh.add(String.valueOf(now[i]));
        }
        e.putString("wcfg_restored", System.currentTimeMillis() + ":" + String.join(",", fresh)).apply();
    }

    /** The last widget is gone: nothing is left to look for. */
    @Override public void onDisabled(Context c) {
        if (!placed(c)) c.getSystemService(AlarmManager.class).cancel(lookLater(c));
    }

    /** What a widget shows: read from the settings, or made up for a picture of it (debug/java, the setup screen). */
    static final class Shown {
        String host, name, line;                    // the TV; the passing line: a press, "on", "off", why a key didn't go
        int dot, power = -1, vol = -1, max = 100;   // power: 1 on, 0 off, -1 the TV didn't say; vol -1: it didn't say
        boolean muted;
        boolean gone;                               // set up for a TV the app no longer has: nothing is shown or sent
        String app;
        List<String[]> tiles = new ArrayList<>();                   // {name, link, package}: the app's first tiles

        static Shown of(Context c) { return of(c, new WidgetPrefs()); }

        /** For a widget set up as `w`. */
        static Shown of(Context c, WidgetPrefs w) {
            String chosen = prefs(c).getString("host", null);
            if (w.pinned() && !w.host.equals(chosen)) {
                String saved = savedTvs(c).get(w.host);
                if (saved == null) {                                // taken off the app's list: said plainly, no old data
                    Shown s = new Shown();
                    s.host = w.host;
                    s.name = w.name.isEmpty() ? L.t("ТВ") : w.name;
                    s.line = L.t("Этого ТВ больше нет в приложении");
                    s.gone = true;
                    return s;
                }
                Shown s = at(c, w.host);
                s.name = saved;
                if (!w.apps.isEmpty()) s.tiles = new ArrayList<>(w.apps);
                return s;
            }
            Shown s = at(c, w.host(chosen));
            if (!w.apps.isEmpty() && s.host != null) s.tiles = new ArrayList<>(w.apps);
            return s;
        }

        /** What is known about the TV at `host`. */
        static Shown at(Context c, String host) {
            SharedPreferences p = prefs(c);
            Shown s = new Shown();
            long now = System.currentTimeMillis();
            boolean chosen = host != null && host.equals(p.getString("host", null));
            s.host = host;
            s.name = host == null ? L.t("Откройте FlingPort") : chosen ? p.getString("name", L.t("ТВ")) : host;
            s.line = now - p.getLong(k(p, "w_say_at", host), 0) < p.getLong(k(p, "w_say_for", host), SAY_MS) ? p.getString(k(p, "w_say", host), null) : null;
            String seen = p.getString(k(p, "w_host", host), null);
            s.dot = WidgetState.dot(host, seen, p.getBoolean(k(p, "w_on", host), false), p.getLong(k(p, "w_at", host), 0), now);
            s.tiles = tiles(p, host);
            // the app's TV is renewed by the app itself; another one only by a look or a key, so
            // what it said goes with the dot: an old answer says nothing about now
            if (host != null && host.equals(seen) && (chosen || s.dot != WidgetState.UNKNOWN)) {
                s.power = p.getInt(k(p, "w_power", host), -1);
                s.app = p.getString(k(p, "w_app", host), null);
                s.vol = p.getInt(k(p, "w_vol", host), -1);
                s.max = p.getInt(k(p, "w_max", host), 100);
                s.muted = p.getBoolean(k(p, "w_muted", host), false);
            }
            return s;
        }

        String status(Context c) { return status(c, true, true); }

        /** link: say how the connection is; what: say which app is open. */
        String status(Context c, boolean link, boolean what) {
            if (line != null) return line;
            if (host == null) return "";
            // the dot is of this TV's own last look: another TV's never keeps "В сети" here
            switch (WidgetState.line(dot, power, app)) {
                case WidgetState.L_AWAY: return link ? L.t("Не отвечает") : "";
                case WidgetState.L_OFF: return "";                  // "Выключен" was said when it went off; the grey dot stays
                case WidgetState.L_APP: return what ? TvIcons.appLabel(c, app) : link ? L.t("В сети") : "";
                case WidgetState.L_ONLINE: return link ? L.t("В сети") : "";
                default: return link ? L.t("Обновить") : "";
            }
        }

        boolean silent() { return vol < 0 || power == 0; }          // off: its level says nothing

        String level() { return silent() ? "" : muted ? L.t("Без звука") : WidgetState.percent(vol, max) + " %"; }
    }

    private static Ui paletteFor(Context c, boolean dark, String accent) {
        Configuration delta = new Configuration();
        delta.uiMode = (c.getResources().getConfiguration().uiMode & ~Configuration.UI_MODE_NIGHT_MASK)
                | (dark ? Configuration.UI_MODE_NIGHT_YES : Configuration.UI_MODE_NIGHT_NO);
        Context t = c.createConfigurationContext(delta);
        return "app".equals(accent) ? new Ui(t) : new Ui(t, accent);
    }

    @android.annotation.TargetApi(31)
    private static void tint(RemoteViews v, int id, String method, int light, int dark) {
        v.setColorStateList(id, method, ColorStateList.valueOf(light), ColorStateList.valueOf(dark));
    }

    // The launcher picks day/night at inflation time. An explicit theme (the app's, or this widget's
    // own) pins both variants. Before Android 12 a widget can't be given colours: it keeps the
    // resources' own, whatever was set up.
    @android.annotation.TargetApi(31)
    private static void palette(Context c, RemoteViews v, int layout, WidgetPrefs f) {
        if (layout == R.layout.widget_one) return;
        String theme = f.theme.equals("app") ? Ui.theme(c) : f.theme;
        Ui day = paletteFor(c, "dark".equals(theme), f.accent);
        Ui night = "system".equals(theme) ? paletteFor(c, true, f.accent) : day;
        float solid = f.opacity / 100f;                               // the wallpaper shows through the two backgrounds only
        String bg = "setBackgroundTintList";
        tint(v, android.R.id.background, bg, Ui.alpha(day.page, solid), Ui.alpha(night.page, solid));
        tint(v, android.R.id.content, bg, Ui.alpha(day.black ? day.surfVar : day.card, solid), Ui.alpha(night.black ? night.surfVar : night.card, solid));
        for (int id : new int[]{R.id.w_play, R.id.w_ok})
            tint(v, id, bg, day.primC, night.primC);
        for (int[] key : KEYS) {
            if (key[0] == R.id.w_power) continue;
            boolean primary = key[0] == R.id.w_play || key[0] == R.id.w_ok;
            v.setColorInt(key[0], "setColorFilter", primary ? day.onPrimC : day.fg, primary ? night.onPrimC : night.fg);
        }
        for (int id : new int[]{R.id.w_name, R.id.w_volnum})
            v.setColorInt(id, "setTextColor", day.fg, night.fg);
        for (int id : new int[]{R.id.w_vollabel, R.id.w_status, R.id.w_empty,
                R.id.w_app0_name, R.id.w_app1_name, R.id.w_app2_name, R.id.w_app3_name})
            v.setColorInt(id, "setTextColor", day.onSurfVar, night.onSurfVar);
        tint(v, R.id.w_bar, "setProgressTintList", day.accent, night.accent);
        tint(v, R.id.w_bar, "setProgressBackgroundTintList", day.surfVar, night.black ? night.tonal : night.surfVar);
    }

    private static RemoteViews views(Context c, int layout, Bundle o, int id) {
        int w = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH);
        int h = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT);
        WidgetPrefs f = cfg(c, id);
        Shown state = Shown.of(c, f);
        int wide = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_WIDTH);
        int low = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT);
        RemoteViews portrait = views(c, layout, w, h, state, f, id);
        if (wide <= 0 || low <= 0 || (wide == w && low == h)) return portrait;
        return new RemoteViews(views(c, layout, wide, low, state, f, id), portrait);
    }

    /** A widget nobody set up (the pictures in debug/java). */
    static RemoteViews views(Context c, int layout, int w, int h, Shown s) { return views(c, layout, w, h, s, new WidgetPrefs(), 0); }

    /** A tap of the widget `id`, for the receiver below. Each widget has taps of its own (the data: two
     *  intents that differ only in what they carry are one to Android); `pin`: the TV it is set up for,
     *  null: whichever is chosen in the app when the tap comes. */
    private static Intent tap(Context c, String action, int id, String pin) {
        Intent i = new Intent(c, Keys.class).setAction(action).addFlags(Intent.FLAG_RECEIVER_FOREGROUND);      // a tap: delivered at once
        if (id != 0) i.setData(android.net.Uri.parse("fling-widget:" + id));
        if (pin != null) i.putExtra("host", pin);
        return i;
    }

    /** The widget a tap came from, or 0. */
    private static int widgetOf(Intent i) {
        try { return i.getData() == null ? 0 : Integer.parseInt(i.getData().getSchemeSpecificPart()); }
        catch (NumberFormatException e) { return 0; }
    }

    private static final int PI = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;

    /** w, h: the room the launcher gives, dp (0: unknown). A tall widget squeezed into one row becomes
     *  the strip, a strip pulled down becomes the tall one: keys never get too thin to hit.
     *  f: how this widget is set up; id: its number (0: a picture, -1: the setup screen's own). */
    static RemoteViews views(Context c, int layout, int w, int h, Shown s, WidgetPrefs f, int id) {
        final int kind = kind(layout);                                // what was placed, whatever shape it takes below
        layout = shape(layout, w, h);
        final String host = s.gone ? null : s.host;
        final String pin = f.pinned() ? s.host : null;
        final String st = s.status(c, f.showLink, f.showApp);
        RemoteViews v = new RemoteViews(c.getPackageName(), layout);
        if (Build.VERSION.SDK_INT >= 31) palette(c, v, layout, f);
        {                                                             // a view this layout doesn't have is skipped
            v.setTextViewText(R.id.w_name, s.name);
            v.setTextViewText(R.id.w_status, st);
            v.setTextViewText(R.id.w_volnum, number(s, layout, w));
            final int dot = s.dot == WidgetState.ONLINE && s.power == 0 ? WidgetState.UNKNOWN : s.dot;      // on standby: there, but not lit
            v.setInt(R.id.w_dot, "setColorFilter", c.getColor(dot == WidgetState.ONLINE ? R.color.widget_on
                    : dot == WidgetState.OFFLINE ? R.color.widget_off : R.color.widget_unknown));
        }
        v.setTextViewText(R.id.w_vollabel, L.t("Громкость"));
        boolean strip = layout == R.layout.widget_strip;
        boolean low = strip && h > 0 && h < 60 * c.getResources().getConfiguration().fontScale;
        boolean tight = strip && w > 0 && w < 220;
        if (layout == R.layout.widget_volume || layout == R.layout.widget_square) {
            boolean compact = w > 0 && w < 150;
            int sp = compact ? 12 : layout == R.layout.widget_square ? 14 : 16;
            v.setTextViewTextSize(R.id.w_volnum, android.util.TypedValue.COMPLEX_UNIT_SP, sp);
        }
        if (layout == R.layout.widget_apps)
            for (int[] tile : TILES) v.setViewVisibility(tile[2], f.compact || h > 0 && h < 62 ? View.GONE : View.VISIBLE);
        boolean hideStatus = st.isEmpty() || !statusFits(layout, w, h, c.getResources().getConfiguration().fontScale);
        boolean level = f.showVol || !WidgetPrefs.has(kind, WidgetPrefs.O_VOL);     // the volume widgets are their level
        v.setViewVisibility(R.id.w_status, hideStatus ? View.GONE : View.VISIBLE);
        v.setViewVisibility(R.id.w_dot, hideStatus || !f.showLink && !s.gone ? View.GONE : View.VISIBLE);
        v.setViewVisibility(R.id.w_vollabel, !level || f.compact || w > 0 && w < 268 && !s.silent() ? View.GONE : View.VISIBLE);
        v.setViewVisibility(R.id.w_bar, !level || s.silent() || tight ? View.GONE : View.VISIBLE);
        if (strip) {
            v.setViewVisibility(R.id.w_volnum, low || tight || !level ? View.GONE : View.VISIBLE);
            v.setViewVisibility(R.id.w_name, tight || !f.showName ? View.GONE : View.VISIBLE);
        } else {
            v.setViewVisibility(R.id.w_volnum, level ? View.VISIBLE : View.GONE);
            v.setViewVisibility(R.id.w_name, f.showName ? View.VISIBLE : View.GONE);
        }
        if (f.compact) {                                              // denser: no labels (above), smaller words
            v.setTextViewTextSize(R.id.w_name, android.util.TypedValue.COMPLEX_UNIT_SP, strip ? 12 : 15);
            v.setTextViewTextSize(R.id.w_status, android.util.TypedValue.COMPLEX_UNIT_SP, strip ? 11 : 12);
        }
        v.setProgressBar(R.id.w_bar, 100, s.silent() || s.muted ? 0 : WidgetState.percent(s.vol, s.max), false);
        if (layout == R.layout.widget_strip)
            v.setViewVisibility(R.id.w_play, WidgetState.stripPlay(w) ? View.VISIBLE : View.GONE);
        // the key in the accent slot: pause as ever, or mute, or home. The TV doesn't say whether
        // it plays, so the icon is the one for both.
        final int slot = !WidgetPrefs.has(kind, WidgetPrefs.O_SLOT) || f.slot.equals("play") ? Atv.PLAY_PAUSE
                : f.slot.equals("mute") ? Atv.MUTE : Atv.HOME;
        // the launcher puts these views over the last ones: what an earlier state changed must be said again
        final boolean power = f.power || !WidgetPrefs.has(kind, WidgetPrefs.O_POWER);
        v.setViewVisibility(R.id.w_power, power ? View.VISIBLE : View.GONE);
        if (Build.VERSION.SDK_INT >= 31 && layout == R.layout.widget_remote)           // without it the key beside it ends the row
            v.setViewLayoutMargin(R.id.w_play, RemoteViews.MARGIN_END, power ? 8 : 0, android.util.TypedValue.COMPLEX_UNIT_DIP);
        if (kind == WidgetPrefs.MEDIA) {
            v.setViewVisibility(R.id.w_rew, f.seek ? View.VISIBLE : View.GONE);
            v.setViewVisibility(R.id.w_fwd, f.seek ? View.VISIBLE : View.GONE);
        }
        if (kind == WidgetPrefs.PAD) {                                // hidden, their places stay: the cross keeps its shape
            v.setViewVisibility(R.id.w_back, f.nav ? View.VISIBLE : View.INVISIBLE);
            v.setViewVisibility(R.id.w_home, f.nav ? View.VISIBLE : View.INVISIBLE);
        }
        if (w > 0 && h > 0) words(c, v, layout, w, h, s, f, !hideStatus, level && !(strip && (low || tight)), strip && WidgetState.stripPlay(w));
        PendingIntent open = s.gone ? PendingIntent.getActivity(c, 3,                    // its TV is gone: a tap asks which one now
                new Intent(c, WidgetConfigActivity.class).setData(android.net.Uri.parse("fling-widget:" + id))
                        .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PI)
                : PendingIntent.getActivity(c, 0,
                new Intent(c, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent look = host == null ? open : PendingIntent.getBroadcast(c, 1,     // a tap on the status: look now
                tap(c, A_LOOK, id, pin).putExtra("asked", true), PI);
        if (layout == R.layout.widget_volume || layout == R.layout.widget_square) {     // the number is the only text there
            String loud = number(s, layout, w);
            v.setContentDescription(R.id.w_volnum, host == null ? s.name : !s.silent() ? L.t("Громкость") + ": " + loud
                    : L.f("%s. Нажмите, чтобы проверить связь с этим ТВ.", st.isEmpty() ? s.name : st));
            v.setOnClickPendingIntent(R.id.w_volnum, look);
        }
        if (layout == R.layout.widget_apps) tiles(c, v, s, open, f, id, pin, w, h);
        v.setOnClickPendingIntent(android.R.id.background, open);
        v.setOnClickPendingIntent(R.id.w_name, open);
        v.setOnClickPendingIntent(R.id.w_status, look);
        v.setOnClickPendingIntent(R.id.w_dot, look);
        {                                                             // TalkBack: status/dot follow the current look
            if (s.host == null || st.isEmpty()) {
                v.setContentDescription(R.id.w_name, s.name);
                v.setContentDescription(R.id.w_status, s.name);
                v.setContentDescription(R.id.w_dot, s.name);
            } else {
                String a11y = !s.gone && WidgetState.inviteRecheck(s.dot)
                        ? L.f("%s. Нажмите, чтобы проверить связь с этим ТВ.", st) : st;
                v.setContentDescription(R.id.w_status, a11y);
                v.setContentDescription(R.id.w_dot, a11y);
                v.setContentDescription(R.id.w_name, s.name);
            }
        }
        final int failed = id > 0 ? WidgetState.failed(prefs(c).getString("w_fail", null), id, System.currentTimeMillis(), FAIL_MS) : 0;
        boolean ours = Guard.genuine(c);                              // a repacked copy sends nothing, as in the app
        for (int[] key : KEYS) {
            final int code = key[0] == R.id.w_play ? slot : key[1];
            v.setContentDescription(key[0], says(code));
            v.setImageViewResource(key[0], code == failed ? R.drawable.ic_w_fail : code == key[1] ? key[2]
                    : code == Atv.MUTE ? R.drawable.ic_w_mute : R.drawable.ic_w_home);
            v.setOnClickPendingIntent(key[0], host == null || !ours ? open : PendingIntent.getBroadcast(c, 100 + code,
                    tap(c, A_KEY, id, pin).putExtra("code", code), PI));
        }
        return v;
    }

    /** The level in words. The volume widgets have no other text: there "?" says it isn't known (not a dash:
     *  between "−" and "+" it would be one more sign); a TV that is off has none to tell. */
    private static String number(Shown s, int layout, int w) {
        if (layout != R.layout.widget_volume && layout != R.layout.widget_square) return s.level();
        if (s.silent()) return s.power == 0 && s.dot == WidgetState.ONLINE ? "" : "?";
        return s.muted || w <= 0 || w >= 150 ? s.level() : WidgetState.percent(s.vol, s.max) + "%";
    }

    private static void size(RemoteViews v, int id, float dp, int lines) {
        v.setTextViewTextSize(id, android.util.TypedValue.COMPLEX_UNIT_DIP, dp);
        v.setInt(id, "setMaxLines", lines);
    }

    /** Every word whole in the room it has at this size: smaller letters, a second line, and last what can be
     *  spared goes. The rooms are the layouts' own numbers (res/layout/widget_*.xml), dp. */
    private static void words(Context c, RemoteViews v, int layout, int w, int h, Shown s, WidgetPrefs f, boolean status, boolean num, boolean play) {
        final float font = c.getResources().getConfiguration().fontScale;
        final String level = number(s, layout, w);
        String st = status ? s.status(c, f.showLink, f.showApp) : "";
        final boolean bar = !s.silent();
        if (layout == R.layout.widget_volume || layout == R.layout.widget_square) {
            boolean square = layout == R.layout.widget_square;
            float room = (w - (square ? 16 : 14)) * 1.25f / 3.25f - 1, tall = (square ? (h - 24) / 2f : h - 14) - (bar ? 12 : 1);
            int lines = s.muted ? 2 : 1;
            size(v, R.id.w_volnum, WidgetText.size(c, level, true, lines, room, tall, (w < 150 ? 12 : square ? 14 : 16) * font), lines);
            return;
        }
        float col, row, gap = 5, most = f.compact ? 15 : 18, second = f.compact ? 12 : 14, beside = 14;      // beside: the dot
        if (layout == R.layout.widget_strip) {
            col = w - 14 - 48 - 8 - 96 - (play ? 48 : 0);
            row = h - 14;
            gap = bar ? 12 : 1;
            most = f.compact ? 12 : 14;
            second = f.compact ? 11 : 12;
            beside = 11;
        } else if (layout == R.layout.widget_remote) {
            col = w - 16 - 116 - 18;
            row = (h - 24) / 2f;
            float mid = w - 16 - 104, high = row - (bar ? 15 : 1);
            float n = WidgetText.size(c, level, true, 1, mid * 0.6f, high, 16 * font);
            size(v, R.id.w_volnum, n, 1);
            String label = L.t("Громкость");
            float left = mid - WidgetText.width(c, level, true, n) - 6;
            if (WidgetText.fits(c, label, false, 1, left, high, 9)) size(v, R.id.w_vollabel, WidgetText.size(c, label, false, 1, left, high, 13 * font), 1);
            else v.setViewVisibility(R.id.w_vollabel, View.GONE);
            num = false;                                              // it isn't in the row with the name
        } else if (layout == R.layout.widget_media) {
            col = w - 16 - 18;
            row = (h - 22) * 0.8f / 1.8f;
            if (num && !level.isEmpty()) {
                float n = WidgetText.size(c, level, true, 2, col * 0.4f, row, 16 * font);
                size(v, R.id.w_volnum, n, 2);
                v.setInt(R.id.w_volnum, "setMaxWidth", Math.round(col * 0.4f * c.getResources().getDisplayMetrics().density));
                col -= Math.min(col * 0.4f, WidgetText.width(c, level, true, n)) + 10;
            }
            num = false;
        } else if (layout == R.layout.widget_pad) {
            col = w - 16 - 64 - 18;
            row = (h - 24) * 0.9f / 3.9f;
        } else return;
        if (level.isEmpty()) v.setViewVisibility(R.id.w_volnum, View.GONE);         // its margins with it
        num &= !level.isEmpty();
        if (num && row - gap < 28) {                                 // no room for a second line of letters one can read
            num = false;
            v.setViewVisibility(R.id.w_volnum, View.GONE);
        }
        final boolean outside = s.line == null && s.dot == WidgetState.ONLINE;      // an app's name: may end with "…"
        boolean name = f.showName;
        boolean two = num || !st.isEmpty();
        float top = two ? (row - gap) * 0.56f : row - gap;            // the empty second row keeps its margin
        final float free = col - beside - (num ? WidgetText.width(c, level, true, 9) + 6 : 0);
        if (!st.isEmpty() && (outside ? free < 48 && !WidgetText.fits(c, st, false, 1, free, 99, 10)
                : !WidgetText.fits(c, st, false, 2, free, row - gap - (name ? top : 0), 9))) {
            if (s.line != null) name = false;                         // what to do about the TV matters more than its name
            else st = "";                                             // the dot says it
            v.setViewVisibility(R.id.w_name, name ? View.VISIBLE : View.GONE);
            v.setViewVisibility(R.id.w_status, st.isEmpty() ? View.GONE : View.VISIBLE);
            two = num || !st.isEmpty();
            if (!two) top = row - gap - 8;                            // the dot stays under the name
        }
        if (name) {
            // a TV's own name may end with "…"; FlingPort's own words may not
            final boolean own = s.host == null || s.name.equals(L.t("ТВ"));
            final int lines = own ? 2 : 1;
            float n = WidgetText.size(c, s.name, true, lines, own ? col : 1000, top, most * font);
            if (!own) n = Math.max(Math.min(n, 13), WidgetText.size(c, s.name, true, 1, col, top, n));
            size(v, R.id.w_name, n, lines);
        } else top = 0;
        if (!two) return;
        float under = row - gap - top, across = col - (st.isEmpty() ? 0 : beside);
        if (num) {
            float n = WidgetText.size(c, level, true, 1, st.isEmpty() ? col - beside - 6 : across * 0.45f, under, second * font);
            size(v, R.id.w_volnum, n, 1);
            across -= WidgetText.width(c, level, true, n) + 6;
        }
        if (!st.isEmpty()) {
            float n = WidgetText.size(c, st, false, outside ? 1 : 2, across, under, second * font);
            size(v, R.id.w_status, outside ? Math.max(n, Math.min(second * font, 10)) : n, outside ? 1 : 2);
        }
    }

    /** The tiles of a TV as the app last showed them (MainActivity.buildApps): the app's own TV's
     *  first four as ever; another TV's from the list kept when the app last drew it. */
    static List<String[]> tiles(SharedPreferences p, String host) {
        List<String[]> out = new ArrayList<>();
        if (host == null) return out;
        try {
            JSONObject o = new JSONObject(p.getString("w_tiles", "{}"));
            JSONArray a = o.optJSONArray("apps");
            if (a == null || !host.equals(o.optString("host"))) {
                if (host.equals(p.getString("host", null))) return out;
                List<String[]> all = apps(p, host);
                return all.size() > TILES.length ? new ArrayList<>(all.subList(0, TILES.length)) : all;
            }
            for (int i = 0; i < a.length() && i < TILES.length; i++) {
                JSONArray t = a.getJSONArray(i);
                out.add(new String[]{t.getString(0), t.getString(1), t.getString(2)});
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** Every tile the app last drew for this TV (the first APPS_KEPT): what a widget's own apps are chosen from. */
    static List<String[]> apps(SharedPreferences p, String host) {
        List<String[]> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(p.getString("wapps_" + host, "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONArray t = a.getJSONArray(i);
                out.add(new String[]{t.getString(0), t.getString(1), t.getString(2)});
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** The app's tiles changed or were drawn: the widget has the same first four. */
    static void tell(Context c, String host, List<String[]> tiles) {
        JSONArray a = new JSONArray(), every = new JSONArray();
        for (int i = 0; i < tiles.size() && i < TILES.length; i++) a.put(new JSONArray(java.util.Arrays.asList(tiles.get(i))));
        for (int i = 0; i < tiles.size() && i < APPS_KEPT; i++) every.put(new JSONArray(java.util.Arrays.asList(tiles.get(i))));
        try {
            String now = new JSONObject().put("host", host).put("apps", a).toString();
            SharedPreferences p = prefs(c);
            StringBuilder icons = new StringBuilder();                // an icon read since: drawn too
            for (int i = 0; i < tiles.size() && i < TILES.length; i++) icons.append(TvIcons.icon(c, tiles.get(i)[2]) == null ? '0' : '1');
            boolean same = now.equals(p.getString("w_tiles", null)) && icons.toString().equals(p.getString("w_tiles_icons", null));
            boolean sameAll = every.toString().equals(p.getString("wapps_" + host, null));
            if (same && sameAll) return;
            p.edit().putString("w_tiles", now).putString("w_tiles_icons", icons.toString()).putString("wapps_" + host, every.toString()).apply();
            if (!same) refresh(c);
        } catch (org.json.JSONException ignored) {}
    }

    private static void tiles(Context c, RemoteViews v, Shown s, PendingIntent open, WidgetPrefs f, int id, String pin, int w, int h) {
        // a small widget has no room for the sentence: the shortest that says what to do
        String wait = L.t("Список приложений появится после связи с ТВ.");
        String[] say = s.gone ? new String[]{s.line} : s.host == null ? new String[]{L.t("Выберите ТВ")}
                : s.dot == WidgetState.OFFLINE ? new String[]{L.t("ТВ не отвечает.") + " " + wait, L.t("ТВ не отвечает")}
                : new String[]{wait, L.t("Откройте FlingPort")};
        float ew = w <= 0 ? 236 : w - 30, eh = h <= 0 ? 34 : h - 20, scale = c.getResources().getConfiguration().fontScale;
        String line = say[say.length - 1];
        for (int i = say.length - 1; i >= 0; i--) if (WidgetText.fits(c, say[i], false, 4, ew, eh, 10)) line = say[i];
        v.setTextViewText(R.id.w_empty, line);
        size(v, R.id.w_empty, WidgetText.size(c, line, false, 4, ew, eh, 14 * scale), 4);
        v.setViewVisibility(R.id.w_empty, s.tiles.isEmpty() ? android.view.View.VISIBLE : android.view.View.GONE);
        v.setOnClickPendingIntent(R.id.w_empty, open);
        String mode = f.theme.equals("app") ? Ui.theme(c) : f.theme;
        boolean dark = "dark".equals(mode) || ("system".equals(mode) &&
                (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES);
        Ui colors = paletteFor(c, dark, f.accent);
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
            v.setImageViewBitmap(TILES[i][1], b != null ? b : letter(colors, t[0]));
            v.setTextViewText(TILES[i][2], t[0]);
            if (w > 0) size(v, TILES[i][2], Math.max(8, WidgetText.size(c, t[0], false, 1, (w - 16f) / Math.min(TILES.length, s.tiles.size()) - 9, 40, 11 * scale)), 1);
            v.setContentDescription(TILES[i][0], t[0]);
            // the app's tiles: by their place, as ever; this widget's own apps: the app itself goes with the tap
            Intent go = f.apps.isEmpty() ? tap(c, A_APP, id, pin).putExtra("tile", i) : tap(c, A_OPEN, id, pin).putExtra("app", t);
            v.setOnClickPendingIntent(TILES[i][0], !Guard.genuine(c) ? open : PendingIntent.getBroadcast(c, 400 + i, go, PI));
        }
    }

    /** No icon was read from the TV: the name's first letter on a tile. */
    private static android.graphics.Bitmap letter(Ui colors, String name) {
        final int px = 144;
        android.graphics.Bitmap b = android.graphics.Bitmap.createBitmap(px, px, android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas k = new android.graphics.Canvas(b);
        android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        p.setColor(colors.primC);
        k.drawRoundRect(0, 0, px, px, px * 0.3f, px * 0.3f, p);
        p.setColor(colors.onPrimC);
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

    /** What the TV at `host` itself says (its session: a widget's or the app's). Null: nothing new about that.
     *  Kept for the app's TV and for the TVs widgets are set up for; said about any other, it is dropped. */
    static void learn(Context c, String host, int[] vol, Boolean on, String app) {
        SharedPreferences p = prefs(c);
        if (!wanted(c, host)) return;
        SharedPreferences.Editor e = p.edit();
        boolean same = host.equals(p.getString(k(p, "w_host", host), null)), news = !same;
        if (!same) forget(p, e, host).putString(k(p, "w_host", host), host).putBoolean(k(p, "w_on", host), true).putLong(k(p, "w_at", host), System.currentTimeMillis());
        if (vol != null && (!same || vol[0] != p.getInt(k(p, "w_vol", host), -1) || vol[1] != p.getInt(k(p, "w_max", host), 100)
                || (vol[2] != 0) != p.getBoolean(k(p, "w_muted", host), false))) {
            e.putInt(k(p, "w_vol", host), vol[0]).putInt(k(p, "w_max", host), vol[1]).putBoolean(k(p, "w_muted", host), vol[2] != 0);
            news = true;
        }
        if (on != null && (!same || (on ? 1 : 0) != p.getInt(k(p, "w_power", host), -1))) {
            e.putInt(k(p, "w_power", host), on ? 1 : 0);
            if (same && p.getInt(k(p, "w_power", host), -1) >= 0) passing(c, e, host, on ? L.t("Включён") : L.t("Выключен"), STATE_MS);   // it changed: said, then gone
            news = true;
        }
        if (app != null && !app.isEmpty() && (!same || !app.equals(p.getString(k(p, "w_app", host), null)))) { e.putString(k(p, "w_app", host), app); news = true; }
        if (!news) return;
        e.apply();
        refresh(c);
    }

    /** A line in place of the status of the widgets for `host` for `ms`, then the status again. The caller applies and refreshes. */
    private static void passing(Context c, SharedPreferences.Editor e, String host, String line, long ms) {
        SharedPreferences p = prefs(c);
        e.putString(k(p, "w_say", host), line).putLong(k(p, "w_say_at", host), System.currentTimeMillis()).putLong(k(p, "w_say_for", host), ms);
        final Context app = c.getApplicationContext();
        main.postDelayed(() -> refresh(app), ms + 100);
    }

    /** Another TV: the last one's level and app aren't this one's. */
    private static SharedPreferences.Editor forget(SharedPreferences p, SharedPreferences.Editor e, String host) {
        return e.remove(k(p, "w_vol", host)).remove(k(p, "w_max", host)).remove(k(p, "w_muted", host)).remove(k(p, "w_power", host)).remove(k(p, "w_app", host));
    }

    // ---------------------------------------------------------------- is the TV there

    /** The app, while it is open, tells what it sees (it checks anyway): the dot costs nothing then. */
    static void seen(Context c, String host, boolean on) {
        SharedPreferences p = prefs(c);
        if (!WidgetState.worthTelling(host, on, p.getString(k(p, "w_host", host), null), p.getBoolean(k(p, "w_on", host), false),
                p.getLong(k(p, "w_at", host), 0), System.currentTimeMillis())) return;
        if (!placed(c)) return;
        mark(c, host, on);
    }

    private static void mark(Context c, String host, boolean on) {
        SharedPreferences p = prefs(c);
        if (!wanted(c, host)) return;                                 // a tap of a widget whose TV changed meanwhile
        SharedPreferences.Editor e = p.edit();
        if (!host.equals(p.getString(k(p, "w_host", host), null))) forget(p, e, host);
        e.putString(k(p, "w_host", host), host).putBoolean(k(p, "w_on", host), on).putLong(k(p, "w_at", host), System.currentTimeMillis()).apply();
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

    private static int turn;                                          // which of the widgets' own TVs the alarm looks for first

    private static void tapped(android.content.BroadcastReceiver r, Context c, Intent i) {
        final String a = i.getAction();
        if (!A_KEY.equals(a) && !A_LOOK.equals(a) && !A_APP.equals(a) && !A_OPEN.equals(a)) return;
        final Context app = c.getApplicationContext();
        L.init(app);
        final boolean alarm = A_LOOK.equals(a) && !i.getBooleanExtra("asked", false);
        final String pin = i.getStringExtra("host");                  // a widget set up for one TV says which; else the app's
        final String host = pin != null ? pin : prefs(app).getString("host", null);
        if (host == null && !alarm) return;
        final int code = i.getIntExtra("code", 0);
        if (A_KEY.equals(a) && (code == 0 || !Guard.genuine(app))) return;
        final List<String[]> tiles = A_APP.equals(a) ? tiles(prefs(app), host) : null;
        final int tile = i.getIntExtra("tile", -1);
        final String[] open = A_OPEN.equals(a) ? i.getStringArrayExtra("app") : null;    // {name, link, package}
        if (A_OPEN.equals(a) && (open == null || open.length != 3 || !Guard.genuine(app))) return;
        if (tiles != null && (tile < 0 || tile >= tiles.size() || !Guard.genuine(app))) return;
        final List<String> all = new ArrayList<>();
        if (alarm) {                                                  // the alarm: only with the screen on, only with a widget
            PowerManager pm = app.getSystemService(PowerManager.class);
            if (!placed(app)) return;
            all.addAll(hosts(app));
            if (all.isEmpty()) return;
            if ((pm != null && !pm.isInteractive()) || !lan(app)) {        // the old answer fades to grey, no network; asked again later
                refresh(app);
                later(app, WidgetState.ASLEEP_MS);
                return;
            }
            int own = all.size() - (all.get(0).equals(prefs(app).getString("host", null)) ? 1 : 0);
            if (own > 1) java.util.Collections.rotate(all.subList(all.size() - own, all.size()), -(turn++ % own));   // each in its turn
        }
        if (code == Atv.POWER && !Power.take(host, SystemClock.elapsedRealtime())) return;   // a double tap is one press
        Diag.log("widget", (A_KEY.equals(a) ? "tap, key " + code : tiles != null ? "tap, " + tiles.get(tile)[2] : open != null ? "tap, " + open[2] : "look")
                + " for " + (alarm ? String.join(", ", all) : host));
        if (A_KEY.equals(a)) pressed(app, host, code);
        final android.content.BroadcastReceiver.PendingResult done = r.goAsync();                         // the network is never touched on the main thread
        final long at = SystemClock.elapsedRealtime();
        final int[] tap = {i.getBooleanExtra("aloud", false) ? ELSEWHERE : widgetOf(i), code};
        new Thread(() -> {
            tapOf.set(tap);
            try {
                if (A_KEY.equals(a)) press(app, host, code, at);
                else if (tiles != null) start(app, host, tiles.get(tile), at);
                else if (open != null) start(app, host, open, at);
                else if (alarm) lookAll(app, all, at);
                else look(app, host, true, true);
            } catch (Exception e) {
                Diag.log("widget", a + ": " + e);
            } finally {
                done.finish();
            }
        }, "widget").start();
    }

    /** The alarm's round: the app's TV as ever, then the TVs widgets are set up for while the
     *  broadcast's 10 s last. One there was no time for fades to grey and comes first the next time. */
    private static void lookAll(Context app, List<String> hosts, long from) throws InterruptedException {
        for (String h : hosts) {
            long spent = SystemClock.elapsedRealtime() - from;
            if (spent > 6500) { Diag.log("widget", "no time left to look for " + h); break; }
            look(app, h, spent < 2500, false);
        }
    }

    /** whole: also ask it what is on and how loud (up to 5 s more); else only whether it is there.
     *  asked: the person tapped for it and is told why there is no answer. */
    private static synchronized void look(Context app, String host, boolean whole, boolean asked) throws InterruptedException {
        if (new IrRemote(app).handles(host)) return;                  // IR: no network, nothing to look for
        if (!lan(app)) {
            if (asked) say(app, host, L.t("Нет Wi-Fi"), L.t(Lan.NO_WIFI)); else refresh(app);
            return;
        }
        Atv fg = foregroundAtv;                       // FlingPort is on screen with this TV: it tells by itself (learn)
        if (fg != null && ofApp(app, host)) { mark(app, host, there(fg.links, host)); return; }
        final Atv s = session(app, host);
        boolean on = there(s.links, host);
        mark(app, host, on);
        if (!on && asked) away(app, host);
        if (!on || !whole) return;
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

    /** Samsung, LG and the rest: their own remote. One set for every widget session. */
    private static TvLinks links(Context app) {
        synchronized (CLOSE) {
            if (links == null) {
                links = new TvLinks(app, (link, state, msg) -> { if (state.equals("volume") || state.equals("ready")) learnLink(app, link); });
                tva = new TvAudio(app, links);
            }
            return links;
        }
    }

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
        session(app, host);
        String tv = behind(app, host, true);
        if (tv == null) return false;
        long now = SystemClock.elapsedRealtime();
        boolean ok = tva.step(tv, code);
        Diag.log("widget", "key " + code + " to the TV behind it" + (ok ? "" : ": no answer") + ", " + (SystemClock.elapsedRealtime() - now) + " ms");
        if (!ok) { away(app, host); return true; }
        learnBehind(app, host, tv);
        sent(app, code);
        return true;
    }

    /** A volume key left and the TV says nothing about its level: the one known before is no longer true. */
    private static void levelUnknown(Context app, String host) {
        main.postDelayed(() -> {
            Atv a = open(host);
            SharedPreferences p = prefs(app);
            if (a == null || a.volume(host) != null || !host.equals(p.getString(k(p, "w_host", host), null)) || !p.contains(k(p, "w_vol", host))) return;
            p.edit().remove(k(p, "w_vol", host)).remove(k(p, "w_max", host)).remove(k(p, "w_muted", host)).apply();
            refresh(app);
        }, 1500);
    }

    /** A TV with a remote of its own said its level: whichever of the widgets' TVs it is linked to. */
    private static void learnLink(Context app, TvLink k) {
        TvLinks all = links;
        if (all == null) return;
        java.util.Set<String> hosts = pinned(app);
        String chosen = prefs(app).getString("host", null);
        if (chosen != null) hosts.add(chosen);
        for (String host : hosts) {
            if (all.of(host) != k) continue;
            int v = k.volume(host);
            if (v >= 0) learn(app, host, new int[]{v, 100, 0}, null, null);
        }
    }

    /** The session to this TV, if one is open. */
    private static Atv open(String host) {
        synchronized (CLOSE) { return sessions.get(host); }
    }

    private static Atv session(Context app, String host) {
        appCtx = app;
        synchronized (CLOSE) { return sessionLocked(app, host); }
    }

    private static Atv sessionLocked(Context app, String host) {
        Atv atv = sessions.get(host);
        if (atv == null) {
            atv = new Atv(app, new Atv.Listener() {                   // it only ever talks to `host`: its words are that TV's
                public void onPower(Boolean on) {
                    Diag.log("widget", "the TV says: " + (on == null ? "?" : on ? "on" : "off"));
                    learn(app, host, null, on, null);
                }
                public void onApp(String pkg) { learn(app, host, null, null, pkg); }
                @Override public void onVolume() {
                    Atv a = open(host);
                    int[] v = a == null ? null : a.volume(host);
                    if (v != null) Diag.log("widget", "the TV says: volume " + v[0] + " of " + v[1] + (v[2] != 0 ? ", muted" : ""));
                    if (behind(app, host, false) == null) learn(app, host, v, null, null);    // else the box's own: always its top
                }
                public void onPairing(String state, String message) {}
                public void onError(String message) { Diag.log("widget", message); }
            });
            atv.links = links(app);
            sessions.put(host, atv);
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
            if (!ir.has(host, c)) { say(app, host, L.t("У ТВ нет такой кнопки")); return; }
            ir.key(host, c);
            sent(app, code);
            Thread.sleep(400);
            return;
        }
        Atv fg = foregroundAtv;                       // FlingPort is on screen with this TV: its own session
        if (fg != null && ofApp(app, host)) { fg.key(host, code); return; }   // the app says "sent" itself; another TV: the widget's own session
        if (!lan(app)) { say(app, host, L.t("Нет Wi-Fi"), L.t(Lan.NO_WIFI)); return; }  // mobile data only: the TV can't be there
        if (volumeBehind(app, host, code)) return;
        final long now = SystemClock.elapsedRealtime();
        final Long last;
        synchronized (CLOSE) { last = keyAt.get(host); }
        final boolean live = last != null && WidgetState.live(host, host, last, now);
        final Atv s = session(app, host);
        if (!live) {                                                  // the first key looks first: an absent TV costs 3 s, not 20
            boolean on = there(s.links, host);
            mark(app, host, on);
            if (!on) {
                TvLink off = s.links.of(host);
                if (code == Atv.POWER && off != null) {               // asleep with its ports closed: only Wake-on-LAN reaches it
                    off.wake(host);
                    say(app, host, L.t("Включаю…"));
                    Thread.sleep(1000);
                } else away(app, host);
                return;
            }
        }
        boolean left;
        String how;
        if (s.links.of(host) != null) {                               // the TV's own remote: it connects and sends by itself
            how = "link";
            s.key(host, code);
            TvLink k = s.links.of(host);
            left = k != null && k.linked(host);                       // never a link: it went nowhere. POWER may end one
            for (int i = 0; k != null && i < (live ? 15 : 35) && !(left && (live || i >= 20)); i++) {      // the first key: until it has left
                Thread.sleep(100);
                left |= k.linked(host);
            }
        } else if (s.paired(host)) {
            how = "remote";
            final CountDownLatch gone = new CountDownLatch(1);
            final boolean[] ok = {false};
            final AtomicInteger way = new AtomicInteger();            // who has the key: 0 nobody yet, 1 the remote, 2 given up on it
            // shown as on, the press says "Turning off…": then only off, also when the TV has gone to sleep since
            final boolean off = code == Atv.POWER && Shown.at(app, host).power == 1;
            if (off) s.powerOff(host, v -> { ok[0] = v; gone.countDown(); });
            else s.keyThen(host, code, () -> way.compareAndSet(0, 1), v -> { ok[0] = v; gone.countDown(); });
            boolean said = gone.await(live ? 2500 : 4500, TimeUnit.MILLISECONDS);
            left = said ? ok[0] : !way.compareAndSet(0, 2);           // no answer yet, but the key is on its way: not twice
            if (!left && way.get() != 1 && SystemClock.elapsedRealtime() - at < 6000) {   // it may have got there: mute or pause twice is none. A broadcast has 10 s in all
                left = adbKey(app, host, off ? 223 : code);                       // the remote didn't take it: debugging, if allowed
                if (left) how = "adb";
            }
        } else {                                                      // not paired: debugging, if this TV already allowed the phone
            how = "adb";
            left = adbKey(app, host, code);
            if (!left) { say(app, host, L.t("Свяжите ТВ в приложении")); return; }
        }
        Diag.log("widget", "key " + code + " over " + how + (left ? "" : ": didn't leave") + ", " + (SystemClock.elapsedRealtime() - now) + " ms");
        if (!left) { say(app, host, L.t("Не отправлено")); return; }
        sent(app, code);
        if ((code == Atv.VOL_UP || code == Atv.VOL_DOWN) && how.equals("remote")) levelUnknown(app, host);
        synchronized (CLOSE) { keyAt.put(host, SystemClock.elapsedRealtime()); }
        main.removeCallbacks(close);
        main.postDelayed(close, WidgetState.IDLE_MS);
    }

    /** Opens a tile's app on the TV, the way the app does (MainActivity.launchTile): the TV's own remote;
     *  debugging if this TV already allowed the phone; an app's own link over the paired remote. */
    private static synchronized void start(Context app, String host, String[] tile, long at) throws Exception {
        if (WidgetState.late(at, SystemClock.elapsedRealtime())) return;
        if (!lan(app)) { say(app, host, L.t("Нет Wi-Fi"), L.t(Lan.NO_WIFI)); return; }
        final Atv s = session(app, host);
        boolean on = there(s.links, host);
        mark(app, host, on);
        if (!on) { away(app, host); return; }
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
                String out = adb.shellQuiet(host, TvApps.launchCommand(pkg));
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
        if (!left) { say(app, host, L.f("Чтобы открыть %s, нужна отладка на ТВ.", tile[0])); return; }
        sent(app, tile[0]);
    }

    private static Adb adb;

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
            if (code != Atv.VOL_UP && code != Atv.VOL_DOWN) {
                adb.shellQuiet(host, code == Atv.POWER ? Power.ADB : "input keyevent " + code);
                return true;
            }
            // nobody else tells the level here: it is asked for with the key
            String out = adb.shellQuiet(host, "input keyevent " + code + "; cmd media_session volume --stream 3 --get");
            java.util.regex.Matcher m = MainActivity.VOL_GET.matcher(out == null ? "" : out);
            // still at its top after "quieter": a box whose sound is set on the TV behind it, its own level says nothing
            if (m.find() && !(code == Atv.VOL_DOWN && m.group(1).equals(m.group(2)))) learn(app, host, new int[]{Integer.parseInt(m.group(1)), Integer.parseInt(m.group(2)), 0}, null, null);
            else levelUnknown(app, host);
            return true;
        } catch (Exception e) {
            Diag.log("widget", "adb: " + e);
            return false;
        }
    }
}
