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
 *  The dot is renewed by a key, by the app while it is open, and by one alarm that never wakes the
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
        prefs(app).edit().putString("w_say", why).putLong("w_say_at", System.currentTimeMillis()).apply();
        refresh(app);
        if (!named(app)) main.post(() -> android.widget.Toast.makeText(app, why, android.widget.Toast.LENGTH_SHORT).show());
        main.removeCallbacks(close);
        main.postDelayed(close, SAY_MS + 500);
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

    private static RemoteViews views(Context c, int layout, Bundle o) {
        SharedPreferences p = prefs(c);
        String host = p.getString("host", null);
        RemoteViews v = new RemoteViews(c.getPackageName(), layout);
        String say = System.currentTimeMillis() - p.getLong("w_say_at", 0) < SAY_MS ? p.getString("w_say", null) : null;   // why the key didn't go
        v.setTextViewText(R.id.w_name, host == null ? L.t("Откройте Flingport") : say != null ? say : p.getString("name", L.t("ТВ")));
        int dot = WidgetState.dot(host, p.getString("w_host", null), p.getBoolean("w_on", false), p.getLong("w_at", 0),
                System.currentTimeMillis());
        v.setInt(R.id.w_dot, "setColorFilter", c.getColor(dot == WidgetState.ONLINE ? R.color.widget_on
                : dot == WidgetState.OFFLINE ? R.color.widget_off : R.color.widget_unknown));
        v.setContentDescription(R.id.w_dot, dot == WidgetState.ONLINE ? L.t("В сети")
                : dot == WidgetState.OFFLINE ? L.t("Не отвечает") : L.t("Неизвестно"));
        PendingIntent open = PendingIntent.getActivity(c, 0,
                new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE);
        v.setOnClickPendingIntent(R.id.w_name, open);
        v.setOnClickPendingIntent(R.id.w_dot, host == null ? open : PendingIntent.getBroadcast(c, 1,     // a tap on the dot: look now
                new Intent(c, Keys.class).setAction(A_LOOK).putExtra("asked", true).addFlags(Intent.FLAG_RECEIVER_FOREGROUND),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        boolean ours = Guard.genuine(c);                              // a repacked copy sends nothing, as in the app
        String[] says = {L.t("Питание"), L.t("Влево"), L.t("Вверх"), "OK", L.t("Вниз"), L.t("Вправо"), L.t("Назад"),
                L.t("Домой"), L.t("Тише"), L.t("Пауза"), L.t("Громче")};
        for (int i = 0; i < KEYS.length; i++) {
            v.setContentDescription(KEYS[i][0], says[i]);
            v.setOnClickPendingIntent(KEYS[i][0], host == null || !ours ? open : PendingIntent.getBroadcast(c, 100 + KEYS[i][1],
                    new Intent(c, Keys.class).setAction(A_KEY).putExtra("code", KEYS[i][1])
                            .addFlags(Intent.FLAG_RECEIVER_FOREGROUND),      // a tap: delivered at once
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        }
        return v;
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
        prefs(c).edit().putString("w_host", host).putBoolean("w_on", on).putLong("w_at", System.currentTimeMillis()).apply();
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

    private static synchronized void look(Context app, String host) {
        if (new IrRemote(app).handles(host)) return;                  // IR: no network, nothing to look for
        if (!lan(app)) { refresh(app); return; }
        mark(app, host, there(session(app).links, host));
    }

    private static Atv session(Context app) {
        appCtx = app;
        synchronized (CLOSE) { return sessionLocked(app); }
    }

    private static Atv sessionLocked(Context app) {
        if (atv == null) {
            atv = new Atv(app, new Atv.Listener() {
                public void onPower(Boolean on) {}
                public void onApp(String pkg) {}
                public void onPairing(String state, String message) {}
                public void onError(String message) { Diag.log("widget", message); }
            });
            atv.links = new TvLinks(app, (link, state, msg) -> {});   // Samsung, LG and the rest: their own remote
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
            Thread.sleep(400);
            return;
        }
        Atv fg = TvRemoteService.foregroundAtv;                       // Flingport is on screen: its own session
        if (fg != null) { fg.key(host, code); return; }
        if (!lan(app)) { say(app, L.t("Нет Wi-Fi")); return; }        // mobile data only: the TV can't be there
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
                    say(app, L.t("Включаю ТВ"));
                    Thread.sleep(1000);
                } else say(app, L.t("Не отвечает"));
                return;
            }
        }
        boolean sent;
        String how;
        if (s.links.of(host) != null) {                               // the TV's own remote: it connects and sends by itself
            how = "link";
            s.key(host, code);
            if (!live) Thread.sleep(2000);                            // the first key: until it has left
            sent = true;
        } else if (s.paired(host)) {
            how = "remote";
            final CountDownLatch gone = new CountDownLatch(1);
            final boolean[] ok = {false};
            final AtomicInteger way = new AtomicInteger();            // who has the key: 0 nobody yet, 1 the remote, 2 given up on it
            s.keyThen(host, code, () -> way.compareAndSet(0, 1), v -> { ok[0] = v; gone.countDown(); });
            boolean said = gone.await(live ? 2500 : 4500, TimeUnit.MILLISECONDS);
            sent = said ? ok[0] : !way.compareAndSet(0, 2);           // no answer yet, but the key is on its way: not twice
            if (!sent && SystemClock.elapsedRealtime() - at < 6000)   // a broadcast has 10 s in all
                sent = adbKey(app, host, code);                       // the remote didn't take it: debugging, if allowed
        } else {                                                      // not paired: debugging, if this TV already allowed the phone
            how = "adb";
            sent = adbKey(app, host, code);
            if (!sent) { say(app, L.t("Свяжите ТВ в приложении")); return; }
        }
        Diag.log("widget", "key " + code + " over " + how + (sent ? "" : ": didn't leave") + ", " + (SystemClock.elapsedRealtime() - now) + " ms");
        if (!sent) { say(app, L.t("Не отправлено")); return; }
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
