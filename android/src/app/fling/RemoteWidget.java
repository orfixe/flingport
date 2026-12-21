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

    int layout() { return R.layout.widget_remote; }

    private static final Class<?>[] ALL = {RemoteWidget.class, Strip.class, Small.class, Pad.class};
    private static final int[] LAYOUTS = {R.layout.widget_remote, R.layout.widget_strip, R.layout.widget_power, R.layout.widget_pad};

    static final String A_KEY = "app.fling.widget.KEY", A_LOOK = "app.fling.widget.LOOK";
    /** A key that didn't go says why in the name's place for this long, ms. */
    private static final long SAY_MS = 6000;
    /** A press and "on" / "off" show in the status line for this long, ms. */
    private static final long PRESS_MS = 1800, STATE_MS = 3000;
    /** One connect to see whether the TV is there, ms. */
    private static final int LOOK_MS = 1500;
    private static final int[][] KEYS = {
            {R.id.w_power, Atv.POWER}, {R.id.w_left, Atv.LEFT}, {R.id.w_up, Atv.UP}, {R.id.w_ok, Atv.OK},
            {R.id.w_down, Atv.DOWN}, {R.id.w_right, Atv.RIGHT}, {R.id.w_back, Atv.BACK}, {R.id.w_home, Atv.HOME},
            {R.id.w_voldown, Atv.VOL_DOWN}, {R.id.w_play, Atv.PLAY_PAUSE}, {R.id.w_volup, Atv.VOL_UP}};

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
        else if (code == Atv.PLAY_PAUSE) line = L.t("Пауза / пуск");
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

    /** A widget with the TV's name is placed: the reason shows there. The strip and the small one have no text. */
    private static boolean named(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            return m.getAppWidgetIds(new ComponentName(c, RemoteWidget.class)).length > 0
                    || m.getAppWidgetIds(new ComponentName(c, Pad.class)).length > 0;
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

        static Shown of(Context c) {
            SharedPreferences p = prefs(c);
            Shown s = new Shown();
            long now = System.currentTimeMillis();
            s.host = p.getString("host", null);
            s.name = s.host == null ? L.t("Откройте Flingport") : p.getString("name", L.t("ТВ"));
            s.line = now - p.getLong("w_say_at", 0) < p.getLong("w_say_for", SAY_MS) ? p.getString("w_say", null) : null;
            s.dot = WidgetState.dot(s.host, p.getString("w_host", null), p.getBoolean("w_on", false), p.getLong("w_at", 0), now);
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
            switch (WidgetState.line(dot, power, app)) {
                case WidgetState.L_AWAY: return L.t("Не отвечает");
                case WidgetState.L_OFF: return "";                  // "Выключен" was said when it went off; the grey dot stays
                case WidgetState.L_APP: return TvRemoteService.appLabel(c, app);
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
        if (layout != R.layout.widget_power) {
            v.setTextViewText(R.id.w_name, s.name);
            v.setTextViewText(R.id.w_status, s.status(c));
            v.setTextViewText(R.id.w_volnum, s.level());
            final int dot = s.dot == WidgetState.ONLINE && s.power == 0 ? WidgetState.UNKNOWN : s.dot;      // on standby: there, but not lit
            v.setInt(R.id.w_dot, "setColorFilter", c.getColor(dot == WidgetState.ONLINE ? R.color.widget_on
                    : dot == WidgetState.OFFLINE ? R.color.widget_off : R.color.widget_unknown));
        }
        if (layout == R.layout.widget_remote) v.setTextViewText(R.id.w_vollabel, L.t("Громкость"));
        if (layout == R.layout.widget_remote || layout == R.layout.widget_strip)
            v.setViewVisibility(R.id.w_bar, s.silent() ? android.view.View.GONE : android.view.View.VISIBLE);   // no level: no empty bar
        if (layout == R.layout.widget_remote || layout == R.layout.widget_strip)
            v.setProgressBar(R.id.w_bar, 100, s.silent() || s.muted ? 0 : WidgetState.percent(s.vol, s.max), false);
        if (layout == R.layout.widget_strip)
            v.setViewVisibility(R.id.w_play, w > 0 && w < 270 ? android.view.View.GONE : android.view.View.VISIBLE);
        PendingIntent open = PendingIntent.getActivity(c, 0,
                new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent look = host == null ? open : PendingIntent.getBroadcast(c, 1,     // a tap on the status: look now
                new Intent(c, Keys.class).setAction(A_LOOK).putExtra("asked", true).addFlags(Intent.FLAG_RECEIVER_FOREGROUND),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        v.setOnClickPendingIntent(R.id.w_name, open);
        v.setOnClickPendingIntent(R.id.w_status, look);
        v.setOnClickPendingIntent(R.id.w_dot, look);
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
            default: return L.t("Кнопка");
        }
    }

    private static android.widget.Toast sentToast;

    /** Settings → Remote → "Say when a key was sent" (off at first). Any thread; one message at a time. */
    static void sent(Context c, int code) {
        if (!prefs(c).getBoolean("say_sent", false)) return;
        final Context app = c.getApplicationContext();
        main.post(() -> {
            if (sentToast != null) sentToast.cancel();
            sentToast = android.widget.Toast.makeText(app, L.f("Отправлено: %s", says(code)), android.widget.Toast.LENGTH_SHORT);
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
        if (!A_KEY.equals(a) && !A_LOOK.equals(a)) return;
        final Context app = c.getApplicationContext();
        L.init(app);
        final String host = prefs(app).getString("host", null);
        if (host == null) return;
        final int code = i.getIntExtra("code", 0);
        if (A_KEY.equals(a) && (code == 0 || !Guard.genuine(app))) return;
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
        Diag.log("widget", (A_KEY.equals(a) ? "tap, key " + code : "look") + " for " + host);
        if (A_KEY.equals(a)) pressed(app, code);
        final android.content.BroadcastReceiver.PendingResult done = r.goAsync();                         // the network is never touched on the main thread
        final long at = SystemClock.elapsedRealtime();
        new Thread(() -> {
            try {
                if (A_KEY.equals(a)) press(app, host, code, at); else look(app, host);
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
        Atv fg = TvRemoteService.foregroundAtv;                       // Flingport is on screen: it tells by itself (learn)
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
        Atv fg = TvRemoteService.foregroundAtv;                       // Flingport is on screen: its own session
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
