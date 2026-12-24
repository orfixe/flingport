// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.media.AudioManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Fling Agent's watch on the TV. Checks when the screen goes off or on, when the network
 *  changes and every 10 minutes (while the TV is awake: it never wakes it): puts back the standby settings that keep the network on (if
 *  FlingPort granted WRITE_SECURE_SETTINGS), keeps the latest state for FlingPort (StateProvider) and
 *  posts a notification on the TV for what a person has to fix (storage, heat, Wi-Fi, ADB) —
 *  each at most once in 12 hours, on a lit screen and not over a film (Tell); a card in the corner
 *  says the same in large letters (Card). A foreground service with a silent notification, so the
 *  TV doesn't stop it. */
public final class AgentService extends Service {
    static final String CH_STATUS = "status", CH_PROBLEMS = "problems";
    private static final long EVERY = 10 * 60 * 1000L;
    /** From the notification: take the dimming off. The service lets in only the shell, the system and itself. */
    private static final String UNDIM = "app.fling.tv.UNDIM";

    static volatile List<String[]> last = Collections.emptyList();
    static volatile List<String> fixedLast = Collections.emptyList();
    static volatile long checkedAt;

    private static volatile AgentService running;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private Handler handler;                       // the checks read files: not on the thread that draws the cursor
    private final Tell tell = new Tell();
    private int shownDim = -1;                     // what the lasting notification says; ui thread
    private CursorOverlay cursor;                  // FlingPort's exact cursor for LIVE (socket fling-cursor)
    private Link link;                             // FlingPort's control link (socket fling-agent)
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            check();
            handler.postDelayed(this, EVERY);
        }
    };
    private final BroadcastReceiver events = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            if (!"android.net.conn.CONNECTIVITY_CHANGE".equals(i.getAction())) Dim.look(c);     // an edge gone by meanwhile
            handler.removeCallbacks(delayed);
            handler.postDelayed(delayed, 3000);     // let the TV settle (Wi-Fi reconnects, standby starts)
        }
    };
    private final Runnable delayed = this::check;

    static void start(Context c) {
        Intent i = new Intent(c, AgentService.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
        else c.startService(i);
    }

    @Override public void onCreate() {
        super.onCreate();
        running = this;
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel(CH_STATUS, getString(R.string.ch_status),
                    NotificationManager.IMPORTANCE_MIN));
            nm.createNotificationChannel(new NotificationChannel(CH_PROBLEMS, getString(R.string.ch_problems),
                    NotificationManager.IMPORTANCE_DEFAULT));
        }
        lasting();
        HandlerThread bg = new HandlerThread("fling-agent-bg");
        bg.start();
        handler = new Handler(bg.getLooper());
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_SCREEN_ON);
        f.addAction("android.net.conn.CONNECTIVITY_CHANGE");
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(events, f, Context.RECEIVER_NOT_EXPORTED);   // system broadcasts only
        else registerReceiver(events, f);
        handler.post(tick);
        cursor = new CursorOverlay(this);
        cursor.start();
        link = new Link(this, handler);
        link.start();
        Dim.begin(this);                            // the picture stays as dim as it was before the reboot, or as the hours say
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && UNDIM.equals(intent.getAction())) {
            Dim.set(this, 0);
            return START_STICKY;
        }
        lasting();                                   // startForegroundService wants startForeground each time
        handler.removeCallbacks(delayed);
        handler.post(delayed);                       // FlingPort asked: check now
        Dim.begin(this);                             // the overlay permission may have come back only now
        return START_STICKY;
    }

    @Override public void onDestroy() {
        if (running == this) running = null;
        try { unregisterReceiver(events); } catch (Throwable ignored) {}
        handler.removeCallbacksAndMessages(null);
        if (cursor != null) cursor.stop();
        if (link != null) link.stop();
        Card.clear();
        handler.getLooper().quitSafely();            // after what link.stop() left to do
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    /** The dimming or its hours changed: the lasting notification, the page and FlingPort say it. Any thread. */
    static void dimmed() {
        AgentService s = running;
        if (s != null) s.ui.post(() -> {
            if (running != s || s.shownDim == Dim.level()) return;
            s.lasting();
            s.link.dimmed();
        });
        AgentPage.refresh();
    }

    /** The lasting notification: what the agent is for, or how dark it made the picture and the way back. */
    private void lasting() {
        int level = Dim.level();
        PendingIntent page = PendingIntent.getActivity(this, 0, new Intent(this, AgentPage.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        Notification n;
        if (level > 0) {
            Intent off = new Intent(this, AgentService.class).setAction(UNDIM);
            PendingIntent p = PendingIntent.getService(this, 0, off,
                    Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
            n = builder(CH_STATUS, getString(R.string.dimmed, level + " %"), true).setContentIntent(page)
                    .addAction(R.drawable.ic_agent_small, getString(R.string.undim), p).build();
        } else {
            n = builder(CH_STATUS, getString(R.string.running), true).setContentIntent(page).build();
        }
        shownDim = level;
        try {
            if (Build.VERSION.SDK_INT >= 34) {           // the type the manifest declares (special use)
                startForeground(1, n, android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            } else {
                startForeground(1, n);
            }
        } catch (RuntimeException e) {
            // Android 12+ may refuse it when the service comes back by itself after the TV ran out of
            // memory. Without this the agent crashes again and again; so it works until the TV
            // stops it, and FlingPort starts it properly.
        }
    }

    /** Checks now, at most every 5 s; the rows. Not on the main thread. */
    static List<String[]> fresh() {
        AgentService s = running;
        if (s != null && Math.abs(System.currentTimeMillis() - checkedAt) > 5000) s.check();
        return last;
    }

    private synchronized void check() {
        List<String[]> rows = Health.collect(this);
        if (trial(this)) {                          // the real one beside it mends and warns
            last = rows;
            checkedAt = System.currentTimeMillis();
            return;
        }
        List<String> fixed = new ArrayList<>();
        for (String[] r : rows) {
            if (!"problem".equals(r[0])) continue;
            String code = r[1].split("\t", 2)[0];
            for (String f : Health.FIXABLE) {
                if (f.equals(code)) {
                    fixed = Health.fix(this);
                    break;
                }
            }
            if (!fixed.isEmpty()) break;
        }
        if (!fixed.isEmpty()) {
            // Android applies some of these a moment later: report the fixed problems as gone now
            List<String[]> kept = new ArrayList<>();
            for (String[] r : Health.collect(this)) {
                boolean gone = false;
                if ("problem".equals(r[0])) {
                    for (String f : Health.FIXABLE) if (r[1].startsWith(f + "\t")) gone = true;
                }
                if (!gone) kept.add(r);
            }
            rows = kept;
            fixedLast = fixed;
        }
        last = rows;
        checkedAt = System.currentTimeMillis();
        tell(rows);
    }

    /** A notification on the TV, and the card, for each problem a person has to fix (Tell says when). */
    private void tell(List<String[]> rows) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        SharedPreferences told = getSharedPreferences("told", MODE_PRIVATE);
        long now = SystemClock.elapsedRealtime(), wall = System.currentTimeMillis();
        List<String> codes = new ArrayList<>();
        for (String[] r : rows) if ("problem".equals(r[0])) codes.add(r[1].split("\t", 2)[0]);
        tell.look(codes, now);
        for (String c : Tell.CODES) if (!codes.contains(c)) nm.cancel(100 + Tell.id(c));   // over: also one from before a restart
        boolean on = ((PowerManager) getSystemService(POWER_SERVICE)).isInteractive();
        boolean plays = ((AudioManager) getSystemService(AUDIO_SERVICE)).isMusicActive();
        StringBuilder card = new StringBuilder();
        for (String[] r : rows) {
            if (!"problem".equals(r[0])) continue;
            String[] p = r[1].split("\t", 2);
            if (!tell.due(p[0], now, wall, told.getLong(p[0], 0), on, plays)) continue;
            String text = words(this, r[1]);
            if (text == null) continue;
            card.append(card.length() > 0 ? "\n" : "").append(text);
            told.edit().putLong(p[0], wall).apply();
            try {
                nm.notify(100 + Tell.id(p[0]), builder(CH_PROBLEMS, text, false).build());
            } catch (Throwable ignored) {}          // notifications not allowed: the card and FlingPort say it
        }
        if (card.length() > 0) Card.show(this, card.toString());
    }

    /** A problem ("<code>\t<detail>") in words; null: not one for a person. */
    static String words(Context c, String problem) {
        String[] p = problem.split("\t", 2);
        int i = Tell.id(p[0]);
        return i < 0 ? null : c.getString(SAID[i], p.length > 1 ? p[1] : "");
    }

    /** As in Tell.CODES. */
    private static final int[] SAID = {R.string.disk_low, R.string.ram_low, R.string.hot, R.string.wifi_weak, R.string.adb_off};

    /** What a name both agents would want ends in: the trial one (build.sh) lives beside the real one. */
    static String own(Context c, String name) { return trial(c) ? name + "-trial" : name; }

    private static boolean trial(Context c) { return c.getPackageName().endsWith(".trial"); }

    @SuppressWarnings("deprecation")
    private Notification.Builder builder(String channel, String text, boolean ongoing) {
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, channel)
                : new Notification.Builder(this).setPriority(ongoing ? Notification.PRIORITY_MIN : Notification.PRIORITY_DEFAULT);
        b.setSmallIcon(R.drawable.ic_agent_small)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setOngoing(ongoing)
                .setShowWhen(!ongoing);
        return b;
    }
}
