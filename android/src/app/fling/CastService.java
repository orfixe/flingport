// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.media.MediaMetadata;
import android.media.VolumeProvider;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.widget.Toast;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** While something plays on the TV: a media notification (also on the lock screen) with
 *  pause, ±30 s, next/previous and stop; the phone's volume keys keep controlling the TV
 *  with the screen off; and phone files being cast stay served (MediaServer).
 *  Stops by itself once nothing plays for a while. */
public class CastService extends Service implements Cast.Listener {
    static final String ACTION_SHOW = "app.fling.SHOW", ACTION_LOCAL = "app.fling.LOCAL",
            ACTION_TOGGLE = "app.fling.TOGGLE", ACTION_BACK = "app.fling.BACK", ACTION_FWD = "app.fling.FWD",
            ACTION_PREV = "app.fling.PREV", ACTION_NEXT = "app.fling.NEXT",
            ACTION_STOP = "app.fling.STOP", ACTION_CLOSE = "app.fling.CLOSE", ACTION_DISMISS = "app.fling.DISMISS";
    static final String EXTRA_HOST = "host", EXTRA_URIS = "uris", EXTRA_TYPE = "type";
    private static final String CHANNEL = "playing";
    private static final int ID = 1;
    private static final long GRACE = 30000, IDLE_STOP = 20000, DONE_STOP = 4000;

    /** URLs of the phone files in the current queue, in order (read by MainActivity for prev/next). */
    static volatile List<String> queue = Collections.emptyList();
    static volatile boolean running;
    /** What was playing when the user closed the notification: MainActivity does not bring it back for that. */
    static volatile String dismissed;
    /** The package of the app on the TV's screen, as MainActivity learns it (null: unknown). A Cast
     *  session that tells nothing about itself (YouTube started on the TV) is shown as this app. */
    static volatile String tvApp;
    /** Debug builds only: one made-up status for layout work, no TV
     *  (`am start-foreground-service -n app.fling.debug/app.fling.CastService -a app.fling.DEMO --es title … --es sub … --es app … --ez stuck true`). */
    private static final String ACTION_DEMO = "app.fling.DEMO";
    private boolean demo;
    private volatile boolean over;                     // destroyed: a cover or a title that comes later is dropped

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService bg = Executors.newSingleThreadExecutor();
    private SharedPreferences prefs;
    private Cast cast;
    private Atv atv;
    private String host, tvName;
    private MediaSession session;
    private VolumeProvider volume;
    private boolean relativeVolume;
    private Cast.Status st;
    private long graceUntil, idleSince;
    private int reading;                      // shares whose files are being looked at: with many files this takes its time
    private boolean sending;                  // files went to the TV and nothing of them has played yet
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;
    /** The TV has its own remote and player (Samsung, LG…): no Cast session, the file is only served. */
    private TvLinks links;
    private TvLink link;
    private MediaServer.Item served;          // what it plays; null: nothing yet
    private ServeRule rule;
    private boolean asking;                   // the TV is being asked how it goes
    private Resume book;                      // where films were left
    private String takenUp;                   // the file already set to where it was left
    private long takenAt, bookAt;
    private String artUrl;
    private Bitmap art;
    private String iconOf;                    // the app whose icon `icon` and `iconArt` are
    private Bitmap icon, iconArt;
    private CardLook look = new CardLook();
    private String findOf, found;             // the title whose cover was looked for, and its address
    /** The person changed the card in Settings while it shows. */
    private final SharedPreferences.OnSharedPreferenceChangeListener onPrefs = (p, k) -> {
        if ("card".equals(k)) { look = CardLook.parse(p.getString("card", null)); if (st != null) update(); }
    };
    private String ytId, ytTitle, ytAuthor;   // the YouTube video whose title was looked up, and what came back

    static int queueIndex(String url) { return url == null ? -1 : queue.indexOf(url); }

    /** Starts (or refreshes) the service; quietly does nothing when Android does not allow it now. */
    static void show(Context c, String host) {
        if (host == null) return;
        try {
            c.startForegroundService(new Intent(c, CastService.class).setAction(ACTION_SHOW).putExtra(EXTRA_HOST, host));
        } catch (Exception ignored) {}   // background start not allowed: the app was not on screen
    }

    @Override public void onCreate() {
        super.onCreate();
        L.init(this);
        running = true;
        prefs = getSharedPreferences("fling", MODE_PRIVATE);
        look = CardLook.parse(prefs.getString("card", null));
        prefs.registerOnSharedPreferenceChangeListener(onPrefs);
        book = new Resume(prefs.getString("resume", null));
        cast = new Cast(this, this);
        cast.ui = main::post;                                     // a word of the last TV, on its way when it changed, is dropped there
        atv = new Atv(this, new Atv.Listener() {
            public void onPower(Boolean on) {}
            public void onApp(String pkg) {}
            public void onPairing(String state, String message) {}
            public void onError(String message) { main.post(() -> { if (!over && message != null && !message.isEmpty()) toast(message); }); }
            @Override public void onTrouble(String message) {}         // nobody pressed anything
        });
        NotificationManager nm = getSystemService(NotificationManager.class);
        NotificationChannel ch = new NotificationChannel(CHANNEL, L.t("Сейчас на ТВ"), NotificationManager.IMPORTANCE_LOW);
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
        session = new MediaSession(this, "FlingPort");
        session.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { if (st == null || !st.playing() || st.stuck()) toggle(); }    // headphones say which: not the opposite
            @Override public void onPause() { if (st == null || st.playing()) toggle(); }
            @Override public void onSkipToNext() { skip(1); }
            @Override public void onSkipToPrevious() { skip(-1); }
            /** Headphones' own keys: they work whatever buttons the card has. */
            @Override public boolean onMediaButtonEvent(Intent i) {
                android.view.KeyEvent e = i.getParcelableExtra(Intent.EXTRA_KEY_EVENT);
                int c = e == null ? 0 : e.getKeyCode();
                if (c != android.view.KeyEvent.KEYCODE_MEDIA_NEXT && c != android.view.KeyEvent.KEYCODE_MEDIA_PREVIOUS) return super.onMediaButtonEvent(i);
                if (e.getAction() == android.view.KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) skip(c == android.view.KeyEvent.KEYCODE_MEDIA_NEXT ? 1 : -1);
                return true;
            }
            @Override public void onFastForward() { seek(MainActivity.SEEK); }
            @Override public void onRewind() { seek(-MainActivity.SEEK); }
            @Override public void onSeekTo(long ms) { if (link == null) cast.seekTo(ms / 1000.0); }
            @Override public void onStop() { handle(ACTION_STOP); }
            @Override public void onCustomAction(String a, android.os.Bundle extras) { handle(a); }
        });
        Intent open = new Intent(this, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        session.setSessionActivity(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE));
    }

    @Override public int onStartCommand(Intent i, int flags, int startId) {
        String h = i == null ? null : i.getStringExtra(EXTRA_HOST);
        if (h == null) h = host != null ? host : prefs.getString("host", null);
        // Android requires startForeground() promptly after startForegroundService()
        try { startForeground(); }
        catch (Exception e) {                                      // started from where Android doesn't allow it now
            Diag.log("cast", "foreground refused: " + e);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (h == null) { stopSelf(); return START_NOT_STICKY; }
        if (!h.equals(host)) {
            if (host != null) cast.leave();
            host = h;
            st = null;
            served = null;
            rule = null;
            sending = false;
            link = links().of(h);
            tvName = RemoteWidget.savedTvs(this).get(h);
            if (link == null) cast.connect(h);
            setupVolume();
        }
        String a = i == null ? ACTION_SHOW : i.getAction();
        if (BuildConfig.DEBUG && ACTION_DEMO.equals(a)) {
            demo = true;
            Cast.Status d = new Cast.Status();
            d.state = i.getBooleanExtra("stuck", false) ? "BUFFERING" : "PLAYING";
            d.title = i.getStringExtra("title");
            d.subtitle = i.getStringExtra("sub");
            d.appName = i.getStringExtra("app");
            if (!d.stuck()) { d.duration = 600; d.elapsed = 200; }
            st = d;
            update();
            return START_NOT_STICKY;
        }
        if (ACTION_LOCAL.equals(a)) castLocal(i);
        else if (ACTION_SHOW.equals(a)) { graceUntil = Math.max(graceUntil, SystemClock.elapsedRealtime() + GRACE); if (link == null) cast.refresh(); }
        else if (a != null) handle(a);
        main.removeCallbacks(watchdog);
        main.postDelayed(watchdog, 5000);
        return START_NOT_STICKY;
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onDestroy() {
        running = false;
        over = true;
        prefs.unregisterOnSharedPreferenceChangeListener(onPrefs);
        main.removeCallbacksAndMessages(null);
        keep();
        hold(false);
        queue = Collections.emptyList();
        MediaServer.stop();
        stopForeground(STOP_FOREGROUND_REMOVE);
        getSystemService(NotificationManager.class).cancel(ID);    // one posted after stopSelf() would stay for good
        session.release();
        cast.disconnect();
        atv.disconnect();
        bg.shutdownNow();
        super.onDestroy();
    }

    // ------------------------------------------------------------ phone files

    private void castLocal(Intent i) {
        final ArrayList<Uri> uris = i.getParcelableArrayListExtra(EXTRA_URIS);
        final String type = i.getStringExtra(EXTRA_TYPE);
        final String h = host;
        if (uris == null || uris.isEmpty()) return;
        if (link != null) { serve(uris.get(0), type, h, link); return; }
        reading++;
        update();
        graceUntil = SystemClock.elapsedRealtime() + 60000;   // reading big files and starting the player take a while
        dismissed = null;
        bg.execute(() -> {
            List<Cast.Media> list = new ArrayList<>();
            List<String> urls = new ArrayList<>();
            String err = null;
            for (Uri u : uris) {
                try {
                    MediaServer.Item it = MediaServer.publish(this, u, type, h);
                    Cast.Media m = new Cast.Media(it.url, it.title, it.mime);
                    m.subtitle = it.artist;
                    m.image = it.thumbUrl;
                    list.add(m);
                    urls.add(it.url);
                } catch (Exception e) { err = e.getMessage(); }
            }
            final String error = err;
            main.post(() -> {
                reading--;
                if (over) return;
                if (list.isEmpty()) {
                    toast(error != null ? error : L.t("Не удалось открыть файл."));
                    if (reading == 0 && !sending) { graceUntil = 0; stopIfIdle(true); }   // else another share is on its way
                    return;
                }
                if (!h.equals(host)) return;                       // another TV got a newer share meanwhile
                if (error != null) toast(L.f("Пропущено файлов: %d — %s", uris.size() - list.size(), error));
                queue = Collections.unmodifiableList(urls);
                takenUp = null;
                sending = true;
                cast.load(list);
                graceUntil = SystemClock.elapsedRealtime() + 60000;
            });
        });
    }

    private TvLinks links() {
        if (links == null) atv.links = links = new TvLinks(this, (k, state, message) -> {
            // the TV asks for permission or refuses the file: only this connection hears it
            if (message != null && !message.isEmpty() && !state.equals("offline"))
                main.post(() -> { if (!over && k == link) toast(message); });
        });
        return links;
    }

    /** A Samsung or an LG plays the phone's file by itself; the phone stays up for it as for Cast. */
    private void serve(Uri uri, String type, String h, TvLink k) {
        reading++;
        graceUntil = SystemClock.elapsedRealtime() + 60000;
        update();
        bg.execute(() -> {
            MediaServer.Item it = null;
            String err = null;
            try {
                it = MediaServer.publish(this, uri, type, h);
                if (over) { if (!running) MediaServer.stop(); return; }    // stopped while the file was looked at
                k.play(h, it.url, it.title, it.mime);
            } catch (Exception e) { err = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage(); }
            final MediaServer.Item now = it;
            final String error = err;
            main.post(() -> {
                reading--;
                if (over) return;
                if (error != null) toast(L.f("ТВ не принял файл: %s", error));
                if (!h.equals(host)) return;                       // another TV got a newer one meanwhile
                if (reading == 0) graceUntil = 0;
                if (error == null) {
                    served = now;
                    rule = new ServeRule(SystemClock.elapsedRealtime());
                    queue = Collections.singletonList(now.url);
                    Cast.Status s = new Cast.Status();
                    s.state = "PLAYING";
                    s.contentId = now.url;
                    s.title = now.title;
                    s.subtitle = now.artist;
                    s.imageUrl = now.thumbUrl;
                    s.noTime = true;
                    st = s;
                }
                if (served == null && reading == 0) stopSelf(); else update();
            });
        });
    }

    /** Every few seconds: does the TV still play it? */
    private void ask() {
        if (rule == null || asking) return;
        asking = true;
        final ServeRule r = rule;
        final TvLink k = link;
        final String h = host;
        bg.execute(() -> {
            int s = ServeRule.UNKNOWN;
            boolean there = true;
            try {
                s = k.player(h);
                if (s == ServeRule.UNKNOWN) {
                    there = false;
                    for (int p : k.ports()) if (Tailnet.connectMs(h, p, 2000) >= 0) { there = true; break; }
                }
            } catch (Exception e) { there = false; }
            final int told = s;
            final boolean answers = there;
            main.post(() -> {
                asking = false;
                if (over || r != rule) return;
                r.heard(SystemClock.elapsedRealtime(), told, answers);
                if (st != null && told != ServeRule.UNKNOWN && told != ServeRule.OVER) st.state = r.paused() ? "PAUSED" : "PLAYING";
                update();
            });
        });
    }

    /** The remote's own line for messages while it is on the screen (main thread): a toast has room for two lines only. */
    static java.util.function.Consumer<String> screen;

    private void toast(String s) {
        if (screen != null) screen.accept(s);
        else Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }

    // ------------------------------------------------------------ controls

    private boolean paired() { return atv.paired(host); }
    private boolean inQueue() { return st != null && queue.size() > 1 && queueIndex(st.contentId) >= 0; }

    private void skip(int dir) { if (inQueue()) cast.queueJump(dir); else seek(dir * MainActivity.SEEK); }

    /** A button the person put on the card: a TV key or a TV app, sent the way the widgets send theirs. */
    private void own(int slot) {
        CustomKeys.Key k = slot < 0 || slot >= CardLook.SLOTS ? null : CardLook.key(look.slots[slot]);
        if (k == null || host == null) return;
        Intent i = RemoteWidget.key(this, host, 0);                    // this card's TV, whichever the app shows now
        if (k.kind.equals("k")) i.putExtra("code", Integer.parseInt(k.value));
        else {
            boolean own = SamsungProto.parseLink(k.value) != null;     // a Samsung's own app: a link, not a package
            String link = own ? k.value : "";
            for (String[] t : TvApps.TV_APPS) if (t[2].equals(k.value)) link = t[1];
            i.setAction(RemoteWidget.A_OPEN).putExtra("app", new String[]{k.label, link, own ? "" : k.value});
        }
        sendBroadcast(i);
    }

    private static final String ACTION_OWN = "app.fling.CARD";

    private static String actionOf(String what, int slot) {
        switch (what) {
            case CardLook.PREV: return ACTION_PREV;
            case CardLook.NEXT: return ACTION_NEXT;
            case CardLook.BACK30: return ACTION_BACK;
            case CardLook.FWD30: return ACTION_FWD;
            case CardLook.CLOSE: return ACTION_CLOSE;
            case CardLook.STOP: return ACTION_STOP;
            default: return ACTION_OWN + slot;
        }
    }

    static String slotName(String what) {
        switch (what) {
            case CardLook.AUTO: return L.t("Авто");
            case CardLook.NONE: return L.t("Пусто");
            case CardLook.PREV: return L.t("Предыдущий");
            case CardLook.NEXT: return L.t("Следующий");
            case CardLook.BACK30: return L.t("Назад на 30 с");
            case CardLook.FWD30: return L.t("Вперёд на 30 с");
            case CardLook.CLOSE: return L.t("Закрыть");
            case CardLook.STOP: return L.t("Остановить трансляцию");
            default:
                CustomKeys.Key k = CardLook.key(what);
                return k == null ? "" : k.label;
        }
    }

    static int slotIcon(String what) {
        CustomKeys.Key k = CardLook.key(what);
        return iconRes(k != null ? k.icon : what);
    }

    /** CardLook.ICONS as pictures. */
    static int iconRes(String name) {
        switch (name) {
            case "prev": return R.drawable.ic_n_prev;
            case "next": return R.drawable.ic_n_next;
            case "stop": return R.drawable.ic_n_stop;
            case "back30": return R.drawable.ic_n_back30;
            case "fwd30": return R.drawable.ic_n_fwd30;
            case "heart": return R.drawable.ic_n_heart;
            case "bolt": return R.drawable.ic_n_bolt;
            case "power": return R.drawable.ic_n_power;
            case "home": return R.drawable.ic_n_home;
            case "moon": return R.drawable.ic_n_moon;
            case "search": return R.drawable.ic_n_search;
            case "tv": return R.drawable.ic_n_tv;
            case "back": return R.drawable.ic_w_back;
            case "up": return R.drawable.ic_w_up;
            case "down": return R.drawable.ic_w_down;
            case "left": return R.drawable.ic_w_left;
            case "right": return R.drawable.ic_w_right;
            case "ok": return R.drawable.ic_w_ok;
            case "play": return R.drawable.ic_live_playpause;
            case "keyboard": return R.drawable.ic_live_keyboard;
            case "spk_plus": return R.drawable.ic_n_volup;
            case "spk_minus": return R.drawable.ic_n_voldown;
            case "spk_slash": return R.drawable.ic_n_mute;
            case "more": return R.drawable.ic_n_menu;
            case "close": return R.drawable.ic_n_close;
            default: return R.drawable.ic_n_star;
        }
    }

    private void handle(String a) {
        if (a.startsWith(ACTION_OWN)) { own(a.charAt(a.length() - 1) - '0'); return; }
        switch (a) {
            case ACTION_TOGGLE: toggle(); break;
            case ACTION_BACK: seek(-MainActivity.SEEK); break;
            case ACTION_FWD: seek(MainActivity.SEEK); break;
            case ACTION_PREV: if (link != null) seek(-1); else cast.queueJump(-1); break;
            case ACTION_NEXT: if (link != null) seek(1); else cast.queueJump(1); break;
            case ACTION_STOP: keep(); if (link == null) cast.stop(); else if (served != null) link.stopPlayer(host); queue = Collections.emptyList(); stopSelf(); break;
            case ACTION_DISMISS:   // swiped away: a phone file keeps playing, so its controls come back
                if (st != null && queueIndex(st.contentId) >= 0) { post(); break; }
                dismissed = st == null ? "" : String.valueOf(st.contentId);
                stopSelf();
                break;
            case ACTION_CLOSE:
                if (st != null && queueIndex(st.contentId) >= 0) { handle(ACTION_STOP); break; }   // closing would cut the file off mid-play
                dismissed = st == null ? "" : String.valueOf(st.contentId);
                stopSelf();
                break;
        }
    }

    private void toggle() {
        if (st == null) return;
        if (link != null) {
            atv.key(host, Atv.PLAY_PAUSE);
            st.state = st.playing() ? "PAUSED" : "PLAYING";        // until the TV says it itself
            update();
            return;
        }
        // same rule as the app: the remote key works for every TV app, Cast only for Cast sessions
        if (paired() && (st.stuck() || queueIndex(st.contentId) < 0)) { atv.key(host, Atv.PLAY_PAUSE); return; }
        if (st.playing()) cast.pause(); else cast.play();
        onStatus(cast.status());
    }

    private void seek(int s) {
        if (link != null) { atv.key(host, s > 0 ? Atv.FFWD : Atv.REWIND); return; }
        if (st != null && st.stuck()) {
            if (paired()) for (int i = 0; i < 3; i++) atv.key(host, s > 0 ? Atv.FFWD : Atv.REWIND);
            return;
        }
        cast.seekBy(s);
    }

    // ------------------------------------------------------------ status → notification

    @Override public void onStatus(Cast.Status s) {
        final Cast.Status c = s == null ? null : s.copy();
        main.post(() -> {
            if (demo || link != null) return;                      // the last word of a Cast TV left for a Samsung
            st = c;
            if (sending && c != null && queueIndex(c.contentId) >= 0 && (c.hasMedia() || photo())) { sending = false; graceUntil = 0; }
            takeUp();
            update();
        });
    }

    /** A button that didn't work: nobody else hears of it here. Files on their way go on. */
    @Override public void onError(String message) { main.post(() -> { if (!over) toast(message); }); }

    /** The TV couldn't open the file. */
    @Override public void onLoadFailed(String message) {
        main.post(() -> {
            if (over) return;
            toast(message);
            if (!sending) return;
            sending = false;
            queue = Collections.emptyList();                       // nothing of ours plays: no card for it
            if (reading == 0) stopSelf();
        });
    }

    /** A photo of ours is on the TV: it may report IDLE while it is shown. A film that reports it is over. */
    private boolean photo() {
        if (st == null || !Cast.DEFAULT_RECEIVER.equals(st.appId)) return false;
        MediaServer.Item it = MediaServer.item(st.contentId);
        return it != null && it.kind.equals("image");
    }

    // ------------------------------------------------------------ films go on from where they were left

    private static String key(MediaServer.Item it) {
        if (it == null || !it.kind.equals("video") || it.size <= 0) return null;
        try {
            byte[] d = java.security.MessageDigest.getInstance("SHA-256").digest((it.title + "|" + it.size).getBytes("UTF-8"));
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < 8; i++) b.append(String.format(java.util.Locale.ROOT, "%02x", d[i]));
            return b.toString();
        } catch (Exception e) { return null; }
    }

    private void takeUp() {
        if (st == null || !st.hasMedia() || st.duration <= 0) return;
        MediaServer.Item it = MediaServer.item(st.contentId);
        String k = key(it);
        if (k == null) return;
        long now = SystemClock.elapsedRealtime();
        if (!it.url.equals(takenUp)) {
            takenUp = it.url;
            takenAt = now;
            int at = book.at(k);
            if (at > 0 && st.elapsedNow() < at) {
                cast.seekTo(at);
                Toast.makeText(this, L.f("Продолжаю с %s: %s", Resume.clock(at), it.title), Toast.LENGTH_LONG).show();
            }
            return;
        }
        if (now - takenAt < 10000) return;                         // the TV still tells the place before the jump
        if (book.seen(k, st.elapsedNow(), st.duration) && now - bookAt > 30000) keep();
    }

    private void keep() {
        bookAt = SystemClock.elapsedRealtime();
        if (book != null) prefs.edit().putString("resume", book.toString()).apply();
    }

    /** While the TV reads a film off this phone, the phone may lock its screen but not doze off. */
    private void hold(boolean on) {
        if (on == (wake != null)) return;
        try {
            if (on) {
                wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "flingport:cast");
                wake.acquire(6 * 3600_000L);
                wifi = ((WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE))
                        .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "flingport:cast");
                wifi.acquire();
            } else {
                if (wake.isHeld()) wake.release();
                if (wifi != null && wifi.isHeld()) wifi.release();
                wake = null;
                wifi = null;
            }
        } catch (Exception e) { Diag.log("cast", "locks: " + e); }
    }

    private final Runnable watchdog = new Runnable() {
        @Override public void run() {
            if (link == null) cast.refresh(); else ask();
            stopIfIdle(false);
            main.postDelayed(this, 5000);
        }
    };

    private void stopIfIdle(boolean now) {
        long t = SystemClock.elapsedRealtime();
        if (demo) return;
        if (link != null) {
            MediaServer.Item it = served;
            boolean busy = reading > 0 || t < graceUntil;
            hold(reading > 0 || rule != null && rule.awake(t, it.readAt, it.kind.equals("image")));
            if (!busy && (rule == null || rule.over(t, it.readAt, it.open.get() > 0, it.whole))) {
                Diag.log("cast", "the TV has done with the file");
                stopSelf();
            }
            return;
        }
        int own = st == null ? -1 : queueIndex(st.contentId);
        hold(sending || reading > 0 || own >= 0 && st.playing());
        if (media() || reading > 0 || t < graceUntil) { idleSince = 0; return; }
        if (idleSince == 0) idleSince = t;
        // the last of the phone's files is over: nothing follows; else the next video may be a moment away
        if (now || t - idleSince > (own >= 0 && own == queue.size() - 1 ? DONE_STOP : IDLE_STOP)) stopSelf();
    }

    private boolean levelKnown;               // the Cast device has said how loud it is
    private TvAudio tva;

    /** The sound may be set on the TV this box is plugged into (as in the app and the widgets, which look for it). */
    private boolean behind() {
        if (tva == null) tva = new TvAudio(this, links());
        return tva.mayDrive(host, prefs.getBoolean("tv_behind", true));
    }

    private void setupVolume() {
        levelKnown = false;
        relativeVolume = paired() || link != null || behind();
        // paired: TV volume keys (also drive a soundbar over HDMI-CEC); otherwise Cast volume, 20 steps of 5 %
        volume = relativeVolume
                ? new VolumeProvider(VolumeProvider.VOLUME_CONTROL_RELATIVE, 100, 50) {
                    @Override public void onAdjustVolume(int d) {
                        if (d == 0) return;
                        int code = d > 0 ? Atv.VOL_UP : Atv.VOL_DOWN;
                        if (!behind()) atv.key(host, code);
                        else sendBroadcast(RemoteWidget.key(CastService.this, host, code));     // the sound is set on the TV behind the box: there, as in the app
                    }
                }
                : new VolumeProvider(VolumeProvider.VOLUME_CONTROL_ABSOLUTE, 20, 10) {
                    @Override public void onSetVolumeTo(int v) {
                        if (!levelKnown) { cast.refresh(); return; }      // how loud it is hasn't been said yet: no step from a guess
                        v = Math.max(0, Math.min(20, v));
                        setCurrentVolume(v);
                        cast.setVolume(v * 5);
                    }
                    @Override public void onAdjustVolume(int d) { if (d != 0) onSetVolumeTo(getCurrentVolume() + d); }
                };
        session.setPlaybackToRemote(volume);
    }

    private void update() {
        if (over) return;
        stopIfIdle(false);
        if (st == null || !st.hasMedia()) { if (st != null) session.setActive(false); post(); return; }
        if (st.volume >= 0) levelKnown = true;
        if (!relativeVolume && st.volume >= 0) volume.setCurrentVolume(Math.round(st.volume / 5f));
        boolean q = inQueue(), stuck = st.stuck();
        long actions = PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_STOP
                | PlaybackState.ACTION_FAST_FORWARD | PlaybackState.ACTION_REWIND;
        if (!stuck && st.duration > 0) actions |= PlaybackState.ACTION_SEEK_TO;
        // Android puts its own previous / next beside pause when the session has them, else the first of
        // our buttons, in this order: left, right, the two at the edges. An empty place is asked for.
        String[] slots = look.now(q, false);
        boolean prev = slots[CardLook.LEFT].equals(CardLook.PREV), next = slots[CardLook.RIGHT].equals(CardLook.NEXT);
        if (prev) actions |= PlaybackState.ACTION_SKIP_TO_PREVIOUS;
        if (next) actions |= PlaybackState.ACTION_SKIP_TO_NEXT;
        android.os.Bundle room = new android.os.Bundle();
        room.putBoolean("android.media.playback.ALWAYS_RESERVE_SPACE_FOR.ACTION_SKIP_TO_PREVIOUS", slots[CardLook.LEFT].equals(CardLook.NONE));
        room.putBoolean("android.media.playback.ALWAYS_RESERVE_SPACE_FOR.ACTION_SKIP_TO_NEXT", slots[CardLook.RIGHT].equals(CardLook.NONE));
        session.setExtras(room);
        int state = st.playing() ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED;
        PlaybackState.Builder pb = new PlaybackState.Builder()
                .setActions(actions)
                .setState(state, (long) (st.elapsedNow() * 1000), "PLAYING".equals(st.state) ? (float) (st.rate > 0 ? st.rate : 1) : 0f, SystemClock.elapsedRealtime());
        for (int i = 0; i < CardLook.SLOTS; i++) {
            if (slots[i].equals(CardLook.NONE) || (i == CardLook.LEFT && prev) || (i == CardLook.RIGHT && next)) continue;
            pb.addCustomAction(new PlaybackState.CustomAction.Builder(actionOf(slots[i], i), slotName(slots[i]), slotIcon(slots[i])).build());
        }
        session.setPlaybackState(pb.build());
        lookUp();
        loadIcon();
        MediaMetadata.Builder mb = new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, title())
                .putString(MediaMetadata.METADATA_KEY_ARTIST, text())
                .putLong(MediaMetadata.METADATA_KEY_DURATION, stuck ? 0 : (long) (st.duration * 1000));
        // the video's cover; without one the icon of the app that plays, as the TV itself has it — not FlingPort's
        Integer color = cardColor(this, look.color);
        if (color != null) mb.putBitmap(MediaMetadata.METADATA_KEY_ART, onCard(icon, color));
        else if (art != null) mb.putBitmap(MediaMetadata.METADATA_KEY_ART, art);
        else if (icon != null) mb.putBitmap(MediaMetadata.METADATA_KEY_ART, Build.VERSION.SDK_INT >= 33 ? iconArt : icon);
        session.setMetadata(mb.build());
        session.setActive(true);
        loadArt(stuck || color != null ? null : st.imageUrl != null ? st.imageUrl : coverByTitle());
        post();
    }

    // ------------------------------------------------------------ what plays, in words and in a picture

    private boolean media() { return st != null && (st.hasMedia() || photo()); }

    /** The app that plays, by the name the TV gives it; or null. A session that tells nothing about
     *  itself may be left from long ago: then the app on the TV's screen now, as in MainActivity. */
    private String appName() {
        String onScreen = tvApp == null ? null : TvIcons.appLabel(this, tvApp);
        if (st.stuck() && onScreen != null) return onScreen;
        return st.appName != null ? st.appName : onScreen;
    }

    /** The video's title; unknown: the app's name ("YouTube"), which says more than "Playing". */
    private String title() {
        if (!media()) return sending || reading > 0 ? L.t("Отправляю на ТВ…") : st == null ? L.t("Связываюсь с ТВ…") : L.t("На ТВ сейчас ничего не играет.");
        if (!st.stuck()) {
            if (st.title != null) return st.title;
            if (ytTitle != null && ytId != null && ytId.equals(st.contentId)) return ytTitle;
        }
        String app = appName();
        return app != null ? app : L.t("Воспроизводится");
    }

    /** Under the title: the channel and the app ("Channel · YouTube"); when the title is the app
     *  itself or nothing is known, which TV it is on. */
    private String text() {
        String tv = tvName;                                           // the card's TV, not the one the app shows now
        String where = tv != null ? L.f("На «%s»", tv) : L.t("На телевизоре");
        if (!media()) return where;
        String app = appName();
        String who = st.stuck() ? null : st.subtitle != null ? st.subtitle
                : st.title == null && ytId != null && ytId.equals(st.contentId) ? ytAuthor : null;
        if (app == null || app.equals(title())) return who != null ? who : where;
        return who != null && !who.equalsIgnoreCase(app) ? who + " · " + app : app;
    }

    /** A YouTube video the TV plays without telling its title: the title and the channel from
     *  YouTube's oEmbed, once per video (as MainActivity's card does). */
    private void lookUp() {
        final String id = st.contentId;
        if (demo || st.stuck() || st.title != null || id == null || !id.matches("[\\w-]{11}") || id.equals(ytId)) return;
        ytId = id;
        ytTitle = ytAuthor = null;
        bg.execute(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL("https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=" + id).openConnection();
                c.setConnectTimeout(5000);
                c.setReadTimeout(5000);
                try (InputStream in = c.getInputStream()) {
                    org.json.JSONObject o = new org.json.JSONObject(new String(Cast.readAll(in), "UTF-8"));
                    final String t = o.optString("title", null), a = o.optString("author_name", null);
                    main.post(() -> { if (id.equals(ytId)) { ytTitle = t; ytAuthor = a; update(); } });
                } finally { c.disconnect(); }
            } catch (Exception ignored) {}   // no title: the app's name stays
        });
    }

    /** YouTube started on the TV tells a title but no cover, and Android then colours the card after
     *  the app's own icon: the cover is found by the title, once per video (as MainActivity does). */
    private String coverByTitle() {
        String app = appName();
        if (demo || st.title == null || app == null || !app.toLowerCase(java.util.Locale.ROOT).contains("youtube")) return null;
        final String title = st.title, who = st.subtitle, key = title + "|" + who;
        if (key.equals(findOf)) return found;
        findOf = key;
        found = null;
        bg.execute(() -> {
            String[] r = Adb.lookup(title, who);
            if (r != null) main.post(() -> { if (key.equals(findOf)) { found = "https://img.youtube.com/vi/" + r[0] + "/hqdefault.jpg"; update(); } });
        });
        return null;
    }

    /** The card's own colour, or null: as the cover. */
    static Integer cardColor(android.content.Context c, String id) {
        if (id.startsWith("#")) return android.graphics.Color.parseColor(id);
        if (!java.util.Arrays.asList(Ui.ACCENTS).contains(id) || (id.equals("you") && !Ui.dynamicAvailable())) return null;
        return Ui.tones(c, id, false)[0];
    }

    /** The icon of the app that plays, as read from the TV for the tiles (TvIcons); none known: null,
     *  and Android shows FlingPort's own. Only icons the TV gave — no other company's logo ships here. */
    private void loadIcon() {
        String name = appName();
        String pkg = null;
        if (name != null) {
            for (String[] a : TvApps.TV_APPS) if (a[0].equalsIgnoreCase(name) && TvIcons.icon(this, a[2]) != null) pkg = a[2];
            if (pkg == null) pkg = TvIcons.byLabel(this, name);
        }
        if ((pkg == null || TvIcons.icon(this, pkg) == null) && tvApp != null && (st.stuck() || st.appName == null)) pkg = tvApp;
        if (pkg == null ? iconOf == null : pkg.equals(iconOf)) return;
        iconOf = pkg;
        Bitmap b = pkg == null ? null : TvIcons.icon(this, pkg);
        icon = b == null ? null : rounded(b);
        iconArt = b == null ? null : onCard(icon, 0xFF1F2024);
    }

    /** Corners like a launcher icon's (the tiles round the TV's icons the same way). */
    private static Bitmap rounded(Bitmap b) {
        int s = Math.min(b.getWidth(), b.getHeight());
        Bitmap out = Bitmap.createBitmap(s, s, Bitmap.Config.ARGB_8888);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        p.setShader(new android.graphics.BitmapShader(b, android.graphics.Shader.TileMode.CLAMP, android.graphics.Shader.TileMode.CLAMP));
        new Canvas(out).drawRoundRect(new RectF(0, 0, s, s), s * 0.22f, s * 0.22f, p);
        return out;
    }

    /** Android 13+ stretches the picture over the whole media card and crops it: an icon alone
     *  would show as its blown-up middle. So the icon at its own size on a dark card, right of the
     *  middle: between the title on the left and the play key on the right. */
    private static Bitmap onCard(Bitmap icon, int color) {
        int h = 360, w = 2 * h, s = h * 2 / 5;
        Bitmap out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        c.drawColor(color);
        if (icon == null) return out;
        c.drawBitmap(icon, null, new RectF(w * 0.63f - s / 2f, (h - s) / 2f, w * 0.63f + s / 2f, (h + s) / 2f), new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG));
        return out;
    }

    private void loadArt(String url) {
        if (url == null ? artUrl == null : url.equals(artUrl)) return;
        artUrl = url;
        art = null;
        if (url == null) return;
        bg.execute(() -> {
            Bitmap b = null;
            try {
                HttpURLConnection c = Lan.fetch(new URL(url));          // a cover may live on a server at home
                c.setConnectTimeout(5000);
                c.setReadTimeout(8000);
                try (InputStream in = c.getInputStream()) {
                    byte[] d = Cast.readAll(in);
                    BitmapFactory.Options o = new BitmapFactory.Options();
                    o.inJustDecodeBounds = true;
                    BitmapFactory.decodeByteArray(d, 0, d.length, o);
                    int sample = 1;
                    while (Math.max(o.outWidth, o.outHeight) / (sample * 2) >= 512) sample *= 2;
                    o = new BitmapFactory.Options();
                    o.inSampleSize = sample;
                    b = BitmapFactory.decodeByteArray(d, 0, d.length, o);
                } finally { c.disconnect(); }
            } catch (Exception ignored) {}
            final Bitmap bm = b;
            main.post(() -> { if (url.equals(artUrl) && bm != null) { art = bm; update(); } });
        });
    }

    private void startForeground() {
        Notification n = build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        else startForeground(ID, n);
    }

    private void post() {
        if (!running) return;
        try { getSystemService(NotificationManager.class).notify(ID, build()); } catch (Exception ignored) {}
    }

    private PendingIntent pi(String action, int code) {
        // a foreground-service intent: works even if the notification outlived the service
        return PendingIntent.getForegroundService(this, code, new Intent(this, CastService.class).setAction(action).putExtra(EXTRA_HOST, host),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification.Action action(int icon, String title, String a, int code) {
        return new Notification.Action.Builder(android.graphics.drawable.Icon.createWithResource(this, icon), title, pi(a, code)).build();
    }

    private Notification.Action slot(String[] slots, int i) {
        return action(slotIcon(slots[i]), slotName(slots[i]), actionOf(slots[i], i), 20 + i);
    }

    private Notification build() {
        boolean media = media();
        boolean q = media && inQueue();
        String title = title(), sub = text();
        Intent open = new Intent(this, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        Notification.Builder b = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_tile)
                .setContentTitle(title)
                .setContentText(sub)
                .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
                .setDeleteIntent(pi(ACTION_DISMISS, 9))
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setCategory(Notification.CATEGORY_TRANSPORT);
        Integer color = cardColor(this, look.color);
        if (color != null) b.setColor(color);
        if (color != null && Build.VERSION.SDK_INT < 30) b.setLargeIcon(onCard(icon, color));   // up to Android 10 the card's colour comes from this picture alone
        else if (art != null) b.setLargeIcon(art);
        else if (media && icon != null) b.setLargeIcon(icon);
        boolean playing = media && st.playing();
        String[] slots = look.now(q, true);                            // up to Android 12 these are the card's buttons
        int n = 1;
        if (!slots[CardLook.LEFT].equals(CardLook.NONE)) { b.addAction(slot(slots, CardLook.LEFT)); n++; }
        b.addAction(action(playing ? R.drawable.ic_n_pause : R.drawable.ic_n_play, playing ? L.t("Пауза") : L.t("Воспроизвести"), ACTION_TOGGLE, 3));
        for (int i = CardLook.RIGHT; i < CardLook.SLOTS; i++) if (!slots[i].equals(CardLook.NONE)) { b.addAction(slot(slots, i)); n++; }
        int[] small = n >= 3 ? new int[]{0, 1, 2} : n == 2 ? new int[]{0, 1} : new int[]{0};
        b.setStyle(new Notification.MediaStyle().setMediaSession(session.getSessionToken()).setShowActionsInCompactView(small));
        return b.build();
    }
}
