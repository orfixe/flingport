// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Sleep timer: an alarm that turns the paired TV off, even with FlingPort closed and the phone asleep. */
public class SleepTimer extends BroadcastReceiver {
    /** It ran out while the phone was restarting: still turn the TV off, if only this much later. */
    private static final long LATE_MS = 10 * 60_000L;

    private static SharedPreferences prefs(Context c) { return c.getSharedPreferences("fling", Context.MODE_PRIVATE); }

    private static PendingIntent pi(Context c) {
        return PendingIntent.getBroadcast(c, 0, new Intent(c, SleepTimer.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** When the timer fires (System.currentTimeMillis()), or 0 when it is off. */
    static long endsAt(Context c) {
        long t = prefs(c).getLong("sleepAt", 0);
        return t > System.currentTimeMillis() ? t : 0;
    }

    /** id: what a TV with a remote of its own is known by (TvLinks.ids), null for any other: by the
     *  time it runs out the router may have given the address to another TV. */
    static void set(Context c, String host, int minutes, String id) {
        long at = System.currentTimeMillis() + minutes * 60_000L;
        prefs(c).edit().putLong("sleepAt", at).putString("sleepHost", host).putString("sleepId", id).remove("sleepSamsung").apply();
        c.getSystemService(NotificationManager.class).cancel(NOTE);
        arm(c, at);
    }

    /** The app found the TV at another address: the timer follows. */
    static void moved(Context c, String from, String to) {
        if (from.equals(prefs(c).getString("sleepHost", null))) prefs(c).edit().putString("sleepHost", to).apply();
    }

    private static void arm(Context c, long at) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (Build.VERSION.SDK_INT >= 31 && !am.canScheduleExactAlarms())
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi(c));   // may come a few minutes late
        else
            am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi(c));
    }

    static void cancel(Context c) {
        prefs(c).edit().remove("sleepAt").remove("sleepHost").remove("sleepId").remove("sleepSamsung").apply();
        c.getSystemService(AlarmManager.class).cancel(pi(c));
    }

    /** Turns the TV off the way it can be reached: the paired remote, else the TV's own remote (TvLink),
     *  else ADB (KEYCODE_SLEEP) — before, an unpaired TV silently stayed on. */
    @Override public void onReceive(Context c, Intent i) {
        if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) {      // Android forgets every alarm at a restart
            long at = prefs(c).getLong("sleepAt", 0), late = System.currentTimeMillis() - at;
            if (at == 0) return;
            if (late < 0) { arm(c, at); return; }
            if (late > LATE_MS) { cancel(c); return; }                 // long past: somebody may be watching again
        }
        L.init(c);
        final String saved = prefs(c).getString("sleepHost", null), id = prefs(c).getString("sleepId", null);
        final boolean samsung = prefs(c).getBoolean("sleepSamsung", false);        // set by an earlier version
        cancel(c);
        if (saved == null) return;
        final PendingResult pr = goAsync();
        final Context app = c.getApplicationContext();
        new Thread(() -> {
            boolean off = false, unsure = false, stays = false;
            String host = saved;
            try {
                SleepOff[] by = new SleepOff[1];
                TvLinks links = new TvLinks(app, (link, state, msg) -> { if (by[0] != null) by[0].onLink(link, state, msg); });
                host = TvBook.target(saved, id, links.ids());
                if (host == null) Diag.log("sleep", "another TV is at " + saved + " now: not turned off");
                else {
                    TvLink own = links.of(host) != null ? links.of(host) : samsung ? links.samsung : null;
                    if (own != null) {                             // a TV with a remote of its own (Samsung, LG…)
                        by[0] = new SleepOff(host);
                        int r = by[0].run(own, 7000);
                        off = r == TvLink.OFF;
                        unsure = r == TvLink.OFF_UNSURE;
                        Thread.sleep(1500);                        // the command leaves before the link closes
                        links.disconnect();
                    } else {
                        int r = remote(app, host);
                        if (r != TvLink.OFF) { int d = debugging(app, host); if (d != TvLink.OFF_AWAY) r = d; }
                        off = r == TvLink.OFF;
                        stays = r == STAYS;
                    }
                }
            } catch (Exception e) {
                Diag.log("sleep", "off: " + e);
            } finally {
                Diag.log("sleep", saved + (off ? ": told to turn off" : ": NOT turned off" + (unsure ? ", it doesn't say whether it is on" : stays ? ", it is on still" : "")));
                if (!off) failed(app, saved, unsure, stays);
                pr.finish();
            }
        }, "sleep-timer").start();
    }

    /** Told to turn off, and on still by its own word. */
    private static final int STAYS = 2;

    /** The paired remote; OFF only by the TV's word, also when it says it is off already. */
    private static int remote(Context app, String host) throws InterruptedException {
        final Atv atv = new Atv(app, new Atv.Listener() {
            public void onPower(Boolean on) {}
            public void onApp(String pkg) {}
            public void onPairing(String state, String message) {}
            public void onError(String message) {}
        });
        if (!atv.paired(host)) return TvLink.OFF_AWAY;
        final CountDownLatch end = new CountDownLatch(1);
        final boolean[] ok = {false};
        atv.powerOff(host, HEAR_MS, yes -> { ok[0] = yes; end.countDown(); });
        boolean said = end.await(25, TimeUnit.SECONDS), up = atv.up(host);
        atv.disconnect();
        return said && ok[0] ? TvLink.OFF : up ? STAYS : TvLink.OFF_AWAY;
    }

    /** Debugging the TV already allowed (it is never asked at night). SLEEP goes one way only: after the
     *  remote's doubtful answer it can't turn the TV on. Not to another device at the TV's old address. */
    private static int debugging(Context app, String host) {
        try {
            Adb adb = new Adb(app);
            TvMoves.Ident want = TvMoves.Ident.unpack(new org.json.JSONObject(prefs(app).getString("adb_ident", "{}")).optString(host, null));
            if (want != null) {
                TvMoves.Ident there = TvMoves.ident(adb.shellQuiet(host, TvMoves.IDENT));
                if (there != null && !want.same(there)) { Diag.log("sleep", "another device is at " + host + " now"); return TvLink.OFF_AWAY; }
            }
            adb.shellQuiet(host, "input keyevent 223");
            for (long end = android.os.SystemClock.elapsedRealtime() + HEAR_MS; ; ) {
                Thread.sleep(500);
                try { if (!Power.awake(adb.shellQuiet(host, Power.STATE))) return TvLink.OFF; }
                catch (java.io.IOException e) { return TvLink.OFF; }      // it took the key, then left the network
                if (android.os.SystemClock.elapsedRealtime() > end) return STAYS;
            }
        } catch (Exception e) {
            Diag.log("sleep", "adb: " + e);
            return TvLink.OFF_AWAY;
        }
    }

    /** How long a TV told to turn off has to say that it did. */
    private static final int HEAR_MS = 8000;

    private static final int NOTE = 7;

    /** The TV stayed on: said in the shade, without a sound. */
    private static void failed(Context app, String host, boolean unsure, boolean stays) {
        try {
            String name = RemoteWidget.savedTvs(app).get(host);
            NotificationManager nm = app.getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel("sleep", L.t("Таймер сна"), NotificationManager.IMPORTANCE_LOW));
            nm.notify(NOTE, new Notification.Builder(app, "sleep").setSmallIcon(R.drawable.ic_n_moon)
                    .setContentTitle(L.t("Таймер сна")).setContentText(unsure ? L.t("ТВ не говорит, включён ли он. Выключите его кнопкой питания.")
                            : stays ? L.t("ТВ не выключился. Выключите его кнопкой питания.") : L.f("%s не отвечает", name == null ? L.t("ТВ") : name))
                    .setContentIntent(PendingIntent.getActivity(app, 0, new Intent(app, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE))
                    .setAutoCancel(true).build());
        } catch (Exception e) { Diag.log("sleep", "note: " + e); }
    }
}
