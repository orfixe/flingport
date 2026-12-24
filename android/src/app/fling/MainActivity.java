// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The FlingPort panel, as a phone app: casting, link sharing and the TV remote. */
public class MainActivity extends Activity implements Atv.Listener, Cast.Listener, Discovery.Listener, TvLink.Listener {

    /** Tiles made by FlingPort from what the TV has (not chosen by hand): at most this many. */
    private static final int AUTO_APPS = 8;
    static final int MAX_APPS = 12;                                   // AppsActivity too
    /** Names of the tiles on screen (renamed ones too), for "Now: …". */
    private static final Map<String, String> tileNames = new java.util.concurrent.ConcurrentHashMap<>();
    static final int SEEK = 30;
    private static final int REQ_MIC = 7, REQ_FILES = 8, REQ_NOTIFY = 9, REQ_SPEAKER = 10, REQ_SPEAKER_MIC = 11;

    private Ui ui;
    /** Set in onDestroy. Cast/Atv/Discovery callbacks keep arriving after that; without
     *  this they reached sync() → net.execute() on a shut-down pool and crashed the app. */
    private volatile boolean destroyed;
    /** Main-thread handler that drops every post once the activity is destroyed. */
    private final Handler main = new Handler(Looper.getMainLooper()) {
        @Override public boolean sendMessageAtTime(android.os.Message msg, long uptimeMillis) {
            return !destroyed && super.sendMessageAtTime(msg, uptimeMillis);
        }
    };
    private final ExecutorService net = Executors.newFixedThreadPool(3);

    /** Run on the network pool; a no-op after onDestroy. */
    private void bg(Runnable r) {
        if (destroyed) return;
        try { net.execute(r); } catch (java.util.concurrent.RejectedExecutionException ignored) {}
    }
    private SharedPreferences prefs;
    private Updater updater;
    private Cast cast;
    private Atv atv;
    private Discovery discovery;

    // state
    private String host, devName;
    private List<Discovery.Device> devices = new ArrayList<>();
    private List<Discovery.Device> lastFound = new ArrayList<>();   // the latest mDNS list (Samsung TVs are merged in)
    private Samsung sam;                                          // Samsung only: mirroring, DLNA keys, the TV behind a box
    private TvLinks links;                                        // TVs with a remote of their own (Samsung, LG webOS)
    private Ui.Slider tvVolSlider;                                // the main volume (AudioChain): the device that sets the loudness
    private TextView tvVolLabel, tvVolNum;
    private View tvVolRow;
    private AudioChain.Hop mainHop;                               // what tvVolRow shows
    // the others (the box, the TV under a receiver), under the main one
    private final View[] volRows = new View[2];
    private final Ui.Slider[] volSliders = new Ui.Slider[2];
    private final TextView[] volLabels = new TextView[2], volNums = new TextView[2];
    private final AudioChain.Hop[] volHops = new AudioChain.Hop[2];
    private AudioChain.Facts chainFacts;                          // what the last chain() was made of
    private TextView boxVolLink;                                       // "Box volume: 15 of 15 ▾" under the main slider: opens the others
    private Boolean boxVolOpen;                                       // the person opened/closed it; null: by AudioChain.autoOpen()
    private int behindWant = -1, behindSteps;                       // walking the TV behind the box to a level
    private TvAudio tva;                                           // the TV behind a box (HDMI-CEC): its own volume
    private FastKeys fast;                                         // keys over one open debugging channel
    private final Runnable agentSays = () -> { adbNext = 0; pollAdb(); };
    private final TvAgent.Talk agent = new TvAgent.Talk(() -> {    // Fling Agent on the TV: something changed there
        main.removeCallbacks(this.agentSays);
        main.postDelayed(this.agentSays, 120);                     // an app that opens says several things at once
    });
    private IrRemote ir;                                           // the phone's IR emitter: TVs "ir:<id>", no network
    private IrUi.Pad irPad;                                        // digits, channels, source: IR TVs only
    private final List<View> irHide = new ArrayList<>();          // what an IR TV can't do (tiles, text, LIVE …)
    private String samState = "";                                  // waiting | ready | denied | error
    private LinearLayout samBox;
    private final List<View> samOnly = new ArrayList<>();          // in samBox: what only a Samsung has
    private final List<View> adbOnly = new ArrayList<>();          // what needs ADB: not on a Samsung, an LG or an IR TV
    private Cast.Status st;
    private Cast.Status adbSt;          // real now-playing read from the TV over ADB
    private Adb adb;
    private volatile boolean adbBusy;

    /** What the screen shows: the TV's real media session when ADB has one, else Cast's. */
    private Cast.Status film;                                        // debug builds, `--ez film true`: something plays, for looking at the card

    private Cast.Status view() {
        if (film != null) return film;
        return adbSt != null && adbSt.hasMedia() ? adbSt : st;
    }
    private String pairState = "idle", pairMsg = "";
    private Boolean tvOn;
    private String tvApp;
    private boolean voice;
    private String link, linkTitle;
    private boolean pendingAutoCast;
    private boolean resumed;
    private int padMode;   // 0 buttons, 1 touchpad, 2 mouse
    private String look;   // theme + accent + language this screen was built with (Settings may change them)
    private ArrayList<Uri> pendingLocal;   // phone files waiting for a TV to be found
    private String pendingLocalType;

    // views
    private LinearLayout root;
    private ScrollView scroll;
    /** The page doesn't scroll: the remote stays where it is (the pin by the remote's header). */
    private boolean pinned, pinApplying, pinTouching;
    private final Runnable pinHold = () -> holdPin(false);
    private final Runnable pinSnap = () -> holdPin(true);
    private Motion.Run pinAnim;

    /** The page eases to `want` (Material standard curve). */
    private void pinScrollTo(int want) {
        if (pinAnim != null) pinAnim.cancel();
        int from = scroll.getScrollY();
        pinAnim = Motion.run(this, Math.max(200, Math.min(380, 180 + Math.abs(want - from) / 3)),
                android.view.animation.AnimationUtils.loadInterpolator(this, android.R.interpolator.fast_out_slow_in), f -> {
            pinApplying = true;
            scroll.scrollTo(0, from + Math.round((want - from) * f));
            pinApplying = false;
        });
    }

    private int remoteTop() {
        android.graphics.Rect r = new android.graphics.Rect(0, 0, tvCard.getWidth(), tvCard.getHeight());
        scroll.offsetDescendantRectToMyCoords(tvCard, r);
        return r.top;
    }

    private boolean keyboardUp() {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsets wi = scroll.getRootWindowInsets();
            return wi != null && wi.isVisible(WindowInsets.Type.ime());
        }
        return typeEdit != null && typeEdit.hasFocus();
    }

    /** Pinned: the remote's top is at the top of the screen. A remote taller than the screen
     *  scrolls inside itself; anything further springs back. */
    private boolean pinActive() {
        return pinned && !editLayout && tvCard != null && tvCard.getHeight() > 0 && tvCard.isShown() && !keyboardUp();
    }

    /** The scroll positions a pinned remote allows: {its top at the top of the screen, its bottom at the bottom}. */
    private int[] pinRange() {
        int max = Math.max(0, scroll.getChildAt(0).getHeight() - scroll.getHeight() + scroll.getPaddingTop() + scroll.getPaddingBottom());
        int top = remoteTop();
        int lo = Math.max(0, Math.min(max, top - scroll.getPaddingTop() - ui.dp(6)));
        int hi = Math.max(lo, Math.min(max, top + tvCard.getHeight() - scroll.getHeight() + scroll.getPaddingBottom() + ui.dp(8)));
        return new int[]{lo, hi};
    }

    private void holdPin(boolean smooth) {
        if (!pinActive()) return;
        if (!smooth && (pinTouching || (pinAnim != null && pinAnim.isRunning()))) return;
        int[] r = pinRange();
        int at = scroll.getScrollY(), want = Math.max(r[0], Math.min(r[1], at));
        if (want == at) return;
        if (smooth) { pinScrollTo(want); return; }
        pinApplying = true;
        scroll.scrollTo(0, want);
        pinApplying = false;
    }

    private void setPinned(boolean on) {
        pinned = on;
        prefs.edit().putBoolean("pin_remote", on).remove("pin_offset").apply();
        if (on) { pinTouching = false; holdPin(true); }
    }
    private View helpView, gearView;
    private View prevKey, nextKey, seekBack, seekFwd, gap1, gap2, hwHint;
    private TextView notice;                            // notice: the message line at the bottom
    private LinearLayout noticeBar, noticeActs;         // the line and its repair buttons on the right
    private LinearLayout nowCard, linkCard, tvCard;
    private Ui.Artwork nowArt, linkArt;
    private Ui.RefreshButton nowRefresh, linkRefresh;
    private View linkArtFrame;
    private TextView nowTitle, nowSub, nowEl, nowRem, nowHint;
    private Ui.Slider nowProg;                    // the progress bar: drag it to seek
    private TextView xLink, xSpeed, xRestart;     // the extra row under the keys
    /** The TV's own volume over ADB ("volume is 8 in range [0..15]"), -1 while unknown. */
    private volatile int tvVol = -1, tvVolMax = -1;
    /** A narrow screen in dp: a small phone or a big display size in the system settings. */
    private boolean narrow() { return getResources().getConfiguration().screenWidthDp < 360; }

    /** The remote's keys: full size when the d-pad row (about 314 dp) fits, smaller when not. */
    private float padScale() {
        int w = getResources().getConfiguration().screenWidthDp;
        return w <= 0 ? 1f : Math.max(0.7f, Math.min(1f, (w - 76) / 314f));
    }

    private boolean adbOk() { return demo || "ok".equals(Adb.lastState); }
    /** Debug builds only: a demo TV for screenshots and layout work, no network
     *  (`adb shell am start -n app.fling/.Flingport --ez demo true`). Keys do nothing. */
    private boolean demo;
    /** ADB works, or nothing is known yet in this run and it worked on this TV last time: the
     *  fast channel starts at once instead of after the first poll. */
    private boolean adbLikely() {
        return adbOk() || "?".equals(Adb.lastState) && host != null && host.equals(prefs.getString("adb_ok", null));
    }
    private YtLounge yt;
    /** YouTube on the TV is what plays (not FlingPort's own cast of something else). */
    private boolean ytOnTv(Cast.Status v) {
        if (v == null) return false;
        // Cast names YouTube by its receiver id (233637DE) and "YouTube"; ADB by the package
        if (v.appId != null && (v.appId.toLowerCase(java.util.Locale.ROOT).contains("youtube") || v.appId.equals("233637DE"))) return true;
        if (v.appName != null && v.appName.toLowerCase(java.util.Locale.ROOT).contains("youtube")) return true;
        return tvApp != null && tvApp.contains("youtube");
    }
    /** Settings → YouTube on the TV: "exact" (Lounge, linked with the TV's code) or keys. */
    private boolean ytExact() { return "lounge".equals(prefs.getString("yt_seek", "keys")) && yt.paired()
            && yt.here(host, prefs.getString("name", null)); }
    private void ytDo(YtCmd c) {
        bg(() -> {
            try { c.run(); } catch (Exception e) { main.post(() -> showError(L.t("YouTube на ТВ не ответил: ") + e.getMessage())); }
        });
        adbNext = 0; main.postDelayed(this::pollAdb, 1500);
    }
    private interface YtCmd { void run() throws Exception; }
    /** Media on the TV that FlingPort controls with keys (an app started on the TV, not FlingPort's cast). */
    private boolean tvMedia() { return adbSt != null && adbSt.hasMedia() && (paired() || adbOk()); }
    private FrameLayout playKey;
    private ImageView playIcon;
    private Ui.Slider castVol;
    private TextView castVolNum;
    private View volRow, volSpk;                 // the now-playing card's slider row; gone while the remote's − / + show
    private TextView linkTitleView, linkHost, linkKind, linkEmpty;
    private Ui.Row linkCastRow;
    private LinearLayout recentBox;
    private LinearLayout setupBox, pinBox, ctlBox, startingBox;
    private TextView setupWhy, setupTitle, setupKey, setupOther;
    private ImageView setupArt;
    private View shotRow, whyRow, fileRow;
    private EditText pinEdit, typeEdit;
    private TextView pinOk, pinFail, tvNow, nowWhy, reconnKey;
    /** Since when the link has been "connecting" (elapsedRealtime), 0: it isn't. */
    private long connectingSince;
    private final List<TextView> chips = new ArrayList<>();
    private View dpadBox, padBox;
    private MouseView mouseBox;
    private FrameLayout micKey;
    private ImageView micIcon;
    private TextView listening;
    private LinearLayout tvRow;
    private TextView liveKey, pathChip;
    private android.graphics.drawable.Drawable chevron;

    // path to the TV (header chip): measured with a TCP connect to the remote port
    private volatile Boolean reachable;     // null until the first probe
    private volatile boolean viaTailnet;
    private volatile long pathMs = -1;
    private long probeDelay = PROBE_OK;
    private static final long PROBE_OK = 10000, PROBE_MIN = 2000, PROBE_MAX = 30000;

    private Dictation dictation;
    private long micDown;
    private boolean micWasOn;
    /** Artwork cache bounded by bytes (1/8 of the heap): a plain map grew with every cover ever shown. */
    private final android.util.LruCache<String, Bitmap> images =
            new android.util.LruCache<String, Bitmap>((int) Math.min(Integer.MAX_VALUE, Runtime.getRuntime().maxMemory() / 8)) {
                @Override protected int sizeOf(String k, Bitmap b) { return b.getAllocationByteCount(); }
            };
    private final Map<String, String> ytTitles = new HashMap<>();
    private int volPending = -1;

    // ================================================================ lifecycle

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    private String lookNow() {   // + Settings → Keys: a reset key rebuilds the screen, its sessions reconnect
        return Ui.theme(this) + "|" + Ui.amoled(this) + "|" + Ui.accentId(this) + "|" + L.lang(this) + "|" + L.code()
                + "|" + getSharedPreferences("fling", MODE_PRIVATE).getInt("keys_epoch", 0)
                + "|" + Ui.keyStyle(this) + "|" + Ui.keyShape(this);       // Settings → the remote keys' look
    }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        AppIcon.watch(getApplication());
        AppIcon.fresh(this);
        AppIcon.syncSplash(this);
        // a phone held sideways only gets a narrow column: the remote stays upright (tablets turn)
        if (getResources().getConfiguration().smallestScreenWidthDp < 600)
            setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        ui = new Ui(this);
        prefs = getSharedPreferences("fling", MODE_PRIVATE);
        look = lookNow();
        if (!Guard.genuine(this)) { blocked = true; Guard.showBlocked(this, ui); return; }   // a repacked APK: no TV
        host = prefs.getString("host", null);
        devName = prefs.getString("name", null);
        SpeakerService.restoreVolume(this);                         // the phone was muted for the TV when FlingPort was killed
        demo = BuildConfig.DEBUG && getIntent() != null && getIntent().getBooleanExtra("demo", false);
        if (demo) { host = "192.0.2.20"; devName = L.t("Гостиная"); reachable = true; tvOn = true; tvApp = "com.google.android.youtube.tv"; }
        if (BuildConfig.DEBUG && getIntent() != null && getIntent().getBooleanExtra("film", false)) {
            film = new Cast.Status();
            film.state = "PLAYING"; film.title = "Film"; film.duration = 3600; film.elapsed = 600; film.updatedAt = SystemClock.elapsedRealtime();
        }
        tilesId = devName;
        padMode = prefs.getInt("padMode", 0);
        lay = RemoteLayout.parse(prefs.getString("remote_layout", null));
        custom = CustomKeys.parse(prefs.getString("custom_keys", null));
        cast = new Cast(this, this);
        adb = new Adb(this);
        yt = new YtLounge(this);
        atv = new Atv(this, this);
        cast.ui = atv.ui = main::post;                                 // events are checked against the chosen TV there
        Adb.choose(host);
        links = new TvLinks(this, this);
        sam = links.samsung.sam;
        tva = new TvAudio(this, links);
        ir = new IrRemote(this);
        fast = new FastKeys(this, ir);
        fast.held = new FastKeys.Held() {
            @Override public void down(int code) { holdDown(code); }
            @Override public void up(int code) { holdUp(code); }
        };
        fast.pressed = this::typeKey;
        Ui.haptics = prefs.getBoolean("haptics", true);
        if (ir.handles(host) && (!ir.available() || ir.set(host) == null)) { host = null; devName = null; }   // gone: pick again
        linkIds = links.ids();
        if (host != null && !demo && !prefs.contains("host_link") && links.ids().containsKey(host))   // chosen by an older version: which TV it is, before a search changes the list
            prefs.edit().putString("host_link", links.ids().get(host)).apply();
        atv.links = links;                               // their addresses: the remote goes over the TV's own
        discovery = new Discovery(this, this);
        updater = new Updater(this, ui, prefs);
        learnTilesTv();
        builtWide = getResources().getConfiguration().screenWidthDp;
        buildUi();
        if (b != null && host == null) {                           // the screen was rebuilt (theme, language) before a TV was chosen
            pendingLocal = b.getParcelableArrayList("pendingLocal");
            pendingLocalType = b.getString("pendingLocalType");
            if (b.getString("pendingLink") != null) {
                setLink(b.getString("pendingLink"), b.getString("pendingLinkTitle"));
                pendingAutoCast = true;
            }
        }
        // not again when Android brings the screen back later (from Recents, after it needed the memory): it was sent then
        if (b == null && (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0) handleIntent(getIntent());
        sync();
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        if (pendingAutoCast && link != null) {
            b.putString("pendingLink", link);
            b.putString("pendingLinkTitle", linkTitle);
        }
        if (pendingLocal == null) return;
        b.putParcelableArrayList("pendingLocal", pendingLocal);
        b.putString("pendingLocalType", pendingLocalType);
    }

    /** A repacked APK (Guard): only the message is on screen, nothing talks to a TV. */
    private boolean blocked;

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (blocked) return;
        setIntent(i);
        handleIntent(i);
        sync();
    }

    @Override protected void onResume() {
        super.onResume();
        if (blocked) return;
        CastService.screen = castSays;
        if (!look.equals(lookNow())) { recreate(); return; }   // back from Settings with a new theme or language
        if (!editLayout) {                                              // Settings → "Вид панели" changed it
            RemoteLayout saved = RemoteLayout.parse(prefs.getString("remote_layout", null));
            if (!saved.toString().equals(lay.toString())) useLayout(saved);
        } else if (layBefore != null) {                                 // editing, and Settings changed it meanwhile:
            RemoteLayout saved = RemoteLayout.parse(prefs.getString("remote_layout", null));
            if (!saved.toString().equals(layBefore.toString())) {       // "Готово" would write the edit over that change
                tilesBefore = null;                                     // only the layout gives way to Settings
                customBefore = null;
                finishEdit(false);
                useLayout(saved);
            }
        }
        if (!editTiles && tilesDrawn != null && !tilesDrawn.equals(nz(prefs.getString(appsKey(), null), ""))) { buildApps(); sync(); }   // changed in "Apps on the TV"
        resumed = true;
        main.removeCallbacks(rest);
        boolean hap = prefs.getBoolean("haptics", true);
        if (dpadBox != null && (analogBuilt != prefs.getBoolean("analog_pad", false) || hap != Ui.haptics)) {
            Ui.haptics = hap;
            rebuildKeys();
            sync();
        }
        { float sv = sensOf(prefs.getInt("pointer_sens", SENS_DEFAULT)); Ui.padSens = sv; MouseGestures.sens = sv; }   // Settings: touchpad and mouse speed
        RemoteWidget.foregroundAtv = atv;                             // the home-screen remote's keys go through this session
        atv.foreground(true);                                         // a dropped remote comes back by itself
        adbAutoAsked = false;                                         // back on screen: a lost debugging permission is asked for once
        maybeSetup();
        getSystemService(android.app.NotificationManager.class).deleteNotificationChannel("tv-remote");   // the remote in the shade, up to 0.13: gone
        RemoteWidget.refresh(this);                                   // the home-screen remote: this TV's name, this language
        if (prefs.getBoolean("keepOn", false)) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (!welcomeShowing && !prefs.getBoolean("welcome_done", false) && !prefs.contains("host")) {   // first launch: the language first
            welcomeShowing = true;
            Welcome.show(this, ui, () -> {
                welcomeShowing = false;
                prefs.edit().putBoolean("welcome_done", true).putBoolean("help_seen", true).apply();
                if (!look.equals(lookNow())) {                            // another language: rebuild, then the tips
                    prefs.edit().putBoolean("tour_after_lang", true).apply();
                    recreate(); return;
                }
                maybeSetup();                                             // first steps (the tour stays on "?")
            });
        } else if (!prefs.getBoolean("help_seen", false)) {           // first launch: first steps, not the tour too
            prefs.edit().putBoolean("help_seen", true).apply();
        }
        if (prefs.getBoolean("welcome_done", false) && prefs.getBoolean("tour_after_lang", false)) {
            prefs.edit().remove("tour_after_lang").apply();
            maybeSetup();
        }
        if (!welcomeShowing && prefs.getBoolean("tour_again", false)) {   // Settings → Help → the tips again
            prefs.edit().remove("tour_again").apply();
            helpView.postDelayed(() -> { if (!isFinishing() && !isDestroyed()) startTour(); }, 400);
        }
        KeysActivity.warn(this, ui);                                  // the TVs' keys don't open: say it, with the repairs
        searchUntil = SystemClock.elapsedRealtime() + SEARCH_MS;
        discovery.start();
        AdbPair.start(this);                                          // Wireless debugging ports (mDNS)
        links.discover(this::relist);                                 // Samsung / LG TVs (SSDP) join the same list
        relist();                                                     // the saved TVs, also when the search finds nothing (away from home)
        connectDevice();
        updater.resumed();                                           // back from "Install unknown apps": offer the update again
        if (BuildConfig.SELF_UPDATE) updater.checkDaily();             // quiet; speaks only if newer (GitHub build)
        main.post(poll);
        main.post(tick);
        probeDelay = PROBE_MIN;
        main.post(probe);
        netWatch.start(this);
    }

    @Override protected void onPause() {
        super.onPause();
        if (blocked) return;
        main.removeCallbacks(wifiSeen);                               // not long enough on the screen: it asks again
        wifiAsking = false;
        wifiAdb = null;                                               // read anew: it may be switched on the TV meanwhile
        if (CastService.screen == castSays) CastService.screen = null;
        resumed = false;
        main.postDelayed(rest, REST_MS);
        if (RemoteWidget.foregroundAtv == atv) RemoteWidget.foregroundAtv = null;
        RemoteWidget.refresh(this);                                   // a TV chosen meanwhile
        atv.foreground(false);
        main.removeCallbacks(poll);
        main.removeCallbacks(tick);
        main.removeCallbacks(probe);
        probeMiss.resetNetwork();
        netWatch.stop();
        discovery.stop();
        links.stopSearch();
        if (dictation != null) dictation.cancel();
        typeLost();
        holdUp(heldKey);
        if (mouseBox != null) mouseBox.show(false, null, adbOk());   // unplug the mouse from the TV
        if (fast != null) fast.show(false, null);
        main.removeCallbacks(agentSays);
        agent.close();
    }

    /** Off screen for a minute: the sessions close, or the TV's ping every 5 s would keep waking the phone
     *  (up to Android 10 nothing freezes the app). onResume connects again; the card has a session of its own. */
    private static final long REST_MS = 60_000;
    private final Runnable rest = () -> { if (!resumed) { cast.disconnect(); atv.disconnect(); } };

    @Override protected void onDestroy() {
        destroyed = true;
        if (blocked) { super.onDestroy(); return; }
        DevicePicker.leave(this);
        if (setupDlg != null) setupDlg.dismiss();  // comes back after the restart
        main.removeCallbacksAndMessages(null);    // pending polls, ticks and result posts
        super.onDestroy();
        cast.disconnect();
        atv.disconnect();
        fast.destroy();
        if (mouseBox != null) mouseBox.destroy();
        net.shutdownNow();
    }

    private final Runnable poll = new Runnable() {
        @Override public void run() {
            if (!resumed) return;
            if (host != null && links.of(host) == null && !ir.handles(host)) cast.refresh();
            pollAdb();
            pollBehind();
            main.postDelayed(this, 1500);
        }
    };

    private int linkVolSeen = -1;
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!resumed) return;
            Cast.Status v = view();
            if (v != null && v.hasMedia()) updateTimes();
            TvLink k = own();
            int lv = k == null ? -1 : k.volume(host);
            if (lv != linkVolSeen) { linkVolSeen = lv; sync(); }
            main.postDelayed(this, 500);
        }
    };

    // ================================================================ path to the TV (home Wi‑Fi or Tailscale)

    /** TCP connect to the remote's port (6466; 8009 for a Cast-only device): reachable or not,
     *  through the tailnet or not, and how long it took. On failure it retries with backoff
     *  (2 → 4 → … → 30 s); when the TV comes back, the remote and Cast reconnect. */
    private final Runnable probe = new Runnable() {
        @Override public void run() {
            main.removeCallbacks(this);
            if (!resumed) return;
            final long ticket = probeMiss.beginProbe(SystemClock.elapsedRealtime());
            final String h = host;
            if (h == null || ir.handles(h)) { probeMiss.ended(); reachable = null; main.postDelayed(this, PROBE_OK); return; }   // IR: no path to measure
            final int n = tvNo;
            bg(() -> {
                if (!probeMiss.current(ticket)) return;               // it waited for a free thread, and the network changed: no 6 s for nothing
                boolean tn = Tailnet.routedViaTailnet(h) || Tailnet.isTailnetHost(h);
                boolean fake = Tailnet.fakesConnects(h);              // a VPN in TUN mode: only the TV's own answer counts
                TvLink k = links.of(h);
                long ms = k == null ? -1 : fake ? anyPort(true, h, k.ports()) : k.pingMs(h, 3000);   // the TV's own remote (LG)
                boolean atvPort = false;
                if (ms < 0 && (k == null || k == links.samsung)) {   // an LG has none of these ports: no 9 s more when it is off
                    ms = fake ? Tailnet.talksBackMs(h, 6466, 3000) : Tailnet.connectMs(h, 6466, 3000);
                    atvPort = ms >= 0;
                    // Cast; a Samsung (Smart View); only ADB (the remote service is off or down)
                    if (ms < 0) ms = fake ? anyPort(true, h, 8009, 8008, 8001) : anyPort(false, h, 8009, 8001, 5555);
                }
                if (!probeMiss.current(ticket)) return;
                final long m = ms;
                if (m >= 0) Tailnet.learn(MainActivity.this, h);
                final boolean remote = atvPort, android = k == null;
                main.post(() -> {
                    if (!resumed || !probeMiss.current(ticket)) return;
                    probeMiss.ended();
                    if (n != tvNo || !h.equals(host)) { main.post(probe); return; }
                    boolean was = Boolean.TRUE.equals(reachable);
                    if (m < 0 && !probeMiss.miss()) {                     // one check without an answer: again at once, nothing shown
                        Diag.log("tv", "no answer once: checking again");
                        main.postDelayed(probe, 500);
                        return;
                    }
                    if (reachable == null || reachable != (m >= 0))
                        Diag.log("tv", (m >= 0 ? "answers in " + m + " ms" : "doesn't answer") + (tn ? " (tailnet)" : ""));
                    reachable = m >= 0;
                    viaTailnet = tn;
                    RemoteWidget.seen(MainActivity.this, h, m >= 0);          // the home-screen remote's dot: what the app sees anyway
                    pathMs = m;
                    if (m >= 0) {
                        probeMiss.clear();
                        followTried.remove(h);
                        if (remote) remoteSeen = true; else if (android && remoteMiss < Misses.ENOUGH) remoteMiss++;
                        probeDelay = PROBE_OK;
                        if (!was) {                                           // back: reconnect now
                            if ("closed".equals(Adb.lastState)) Adb.lastState = "?";   // that was the TV being away
                            connectDevice(); adbNext = 0; adbAutoAsked = false; atv.adopt(h);
                        }
                    } else {
                        probeDelay = Math.min(PROBE_MAX, Math.max(PROBE_MIN, probeDelay == PROBE_OK ? PROBE_MIN : probeDelay * 2));
                        followChosen(h);                              // an ADB-only TV may have a new address (once)
                    }
                    sync();
                    main.postDelayed(probe, probeDelay);
                });
            });
        }
    };

    /** Wi‑Fi ↔ mobile data, Tailscale on or off: probe again at once instead of waiting. */
    private final NetWatch netWatch = new NetWatch(main::post, this::netChanged);

    private void netChanged(boolean routeChanged) {
        if (!resumed) return;
        if (routeChanged) { probeMiss.resetNetwork(); ownMiss.clear(); }     // what failed on the old route says nothing about this one
        else if (probeMiss.asking(SystemClock.elapsedRealtime())) return;
        probeDelay = PROBE_MIN;
        main.removeCallbacks(probe);
        main.postDelayed(probe, 600);
    }

    /** How fast the first of these ports answers (ms), or -1; all asked at once, so a TV that is
     *  off costs one wait, and two checks of it take no longer than one did. */
    private static long anyPort(boolean talk, String h, int... ports) {
        final long[] got = new long[ports.length];
        Thread[] ask = new Thread[ports.length];
        for (int i = 0; i < ports.length; i++) {
            final int j = i;
            got[j] = -1;
            ask[j] = new Thread(() -> got[j] = talk ? Tailnet.talksBackMs(h, ports[j], 3000) : Tailnet.connectMs(h, ports[j], 3000), "probe-" + ports[j]);
            ask[j].setDaemon(true);
            ask[j].start();
        }
        for (Thread t : ask) try { t.join(3500); } catch (InterruptedException e) { break; }
        for (long g : got) if (g >= 0) return g;
        return -1;
    }

    private final Misses probeMiss = new Misses(), ownMiss = new Misses();
    /** The Android TV remote's port (6466) answered on this TV; checks that reached the TV without it. */
    private boolean remoteSeen;
    private int remoteMiss;

    /** The TV answers, but not as an Android TV remote (a Chromecast, a box with only ADB): no pairing to offer. */
    private boolean noRemote() { return !remoteSeen && remoteMiss >= Misses.ENOUGH; }

    /** ADB drives this TV: it works now, or it did and the TV is only away or not asked yet in this run. */
    private boolean adbDrives() {
        if (adbOk()) return true;
        String st = Adb.lastState;
        return host != null && host.equals(prefs.getString("adb_ok", null))
                && ("?".equals(st) || "closed".equals(st) && !Boolean.TRUE.equals(reachable));
    }

    private static final int LINK_UP = 0, LINK_CONNECTING = 1, LINK_OFFLINE = 2;

    /** One state for the dot, the title and the bar: up (a paired Android TV: its remote session
     *  on 6466, not just ADB on 5555), connecting, or offline. */
    private int linkState() {
        if (host == null) return LINK_CONNECTING;
        if (demo || ir.handles(host)) return LINK_UP;
        if (Boolean.FALSE.equals(reachable)) return LINK_OFFLINE;
        TvLink k = own();
        if (k != null) return samState.equals("ready") ? LINK_UP
                : samState.equals("error") || samState.equals("offline") || samState.equals("denied") ? LINK_OFFLINE : LINK_CONNECTING;
        if (atv.paired(host)) return atv.up(host) ? LINK_UP : LINK_CONNECTING;
        return reachable == null ? LINK_CONNECTING : LINK_UP;
    }

    /** A TV that isn't paired yet and doesn't answer: nothing to pair with until it does. */
    private boolean tvAway() { return host != null && !paired() && !adbDrives() && Boolean.FALSE.equals(reachable) && linkState() == LINK_OFFLINE; }

    private boolean setupExtra;

    private void syncSetup() {
        boolean away = tvAway();
        // the remote works already (over ADB): pairing is an extra, small and under it, not a screen of its own over the keys
        boolean extra = host != null && adbDrives();
        if (extra != setupExtra) {
            setupExtra = extra;
            setupArt.setVisibility(extra ? View.GONE : View.VISIBLE);
            setupTitle.setVisibility(extra ? View.GONE : View.VISIBLE);
            setupKey.setTextColor(extra ? ui.onTonal : ui.onAccent);
            setupKey.setBackground(ui.rippleRound(extra ? ui.tonal : ui.accent, 16));
            tvCard.removeView(setupBox);
            tvCard.addView(setupBox, tvCard.indexOfChild(ctlBox) + (extra ? 1 : 0));
        }
        setupArt.setImageDrawable(new Ui.Glyph(host == null ? "devices" : away ? "tv_play" : "tv_plus", away ? ui.redInk : ui.accentInk, 1.6f));
        setupArt.setBackground(ui.oval(away ? Ui.alpha(ui.red, 0.12f) : ui.accA(0.12f)));
        setIfNew(setupTitle, host == null ? L.t("Выберите телевизор") : away ? nz(devName, host) : L.t("Свяжите пульт"));
        String why = away ? offlineCause() : "";
        setIfNew(setupWhy, host == null ? L.t("Телефон и ТВ — в одной сети Wi‑Fi.")
                : away ? (why.equals(L.t("ТВ не отвечает.")) ? L.t("ТВ не отвечает. Он включён и в той же сети?") : why)
                : adbDrives() ? L.t("Связь с ТВ добавит ссылки и текст на любом языке.")
                : L.t("Свяжите телефон с ТВ — заработают пульт, текст и ссылки."));
        setIfNew(setupKey, L.t(host == null ? "Найти" : away ? "Проверить связь" : "Связать"));
        setupOther.setVisibility(away ? View.VISIBLE : View.GONE);
    }

    /** What the header says about an Android TV. */
    private String nowLine() {
        switch (WidgetState.now(linkState() == LINK_OFFLINE, linkState() == LINK_CONNECTING, tvOn, tvApp, tvApp != null && TvApps.HIDDEN.contains(tvApp))) {
            case WidgetState.N_AWAY: return L.t("ТВ не отвечает");      // why: under the header (nowWhy), whole
            case WidgetState.N_CONNECTING: return L.t("Подключаюсь…");
            case WidgetState.N_OFF: return L.t("ТВ выключен");
            case WidgetState.N_APP: return appName(tvApp);
            default: return L.t("Главный экран");
        }
    }

    /** The connection in words, for a tap on the TV's name and for screen readers; on screen it
     *  is only the dot: green — connected, red — the TV doesn't answer, grey — connecting. */
    private String pathLabel() {
        if (ir.handles(host)) return L.t("ИК");
        if (reachable == null) return L.t("Проверяю связь с ТВ…");
        if (!reachable) return offlineCause();
        if (linkState() == LINK_CONNECTING) return L.t("Подключаюсь…");
        if (linkState() == LINK_OFFLINE) return L.t("ТВ не отвечает");
        if (viaTailnet) return pathMs > 0 ? L.f("Связь с ТВ через %s · %d мс", Tailnet.name(host), pathMs) : L.f("Связь с ТВ через %s", Tailnet.name(host));
        return L.t("На связи");
    }

    // ================================================================ LIVE

    /** The TV screen on the phone (LiveActivity, scrcpy over ADB). Needs ADB on the TV. */
    private void openLive() {
        if (host == null) { showError(L.t("Устройство не выбрано")); return; }
        if (noAdbHere()) return;
        if (!demo && !"ok".equals(Adb.lastState)) {
            needAdb(L.t("Для LIVE нужна отладка на ТВ."));                // the person is looking: ask the TV now
            return;
        }
        try {
            startActivity(new Intent().setClassName(this, "app.fling.LiveActivity")
                    .putExtra("host", host).putExtra("port", 5555).putExtra("demo", demo));
        } catch (Exception e) { showError(e.getMessage()); }
    }

    /** The gamepad screen: it needs ADB, like LIVE (the pad is plugged into the TV over it). */
    private void openGamepad() {
        if (host == null) { showError(L.t("Устройство не выбрано")); return; }
        if (noAdbHere()) return;
        if (!demo && !"ok".equals(Adb.lastState)) {
            needAdb(L.t("Геймпад работает через отладку по Wi‑Fi."));
            return;
        }
        try {
            startActivity(new Intent().setClassName(this, "app.fling.GamepadActivity")
                    .putExtra("host", host).putExtra("port", 5555).putExtra("demo", demo));
        } catch (Exception e) { showError(e.getMessage()); }
    }

    // ================================================================ the TV as the phone's speaker

    private String speakerHost;
    private boolean speakerGame;

    /** Music and game sound of the phone on the TV (SpeakerService): what it does, music or games, then
     *  the microphone permission (Android counts the capture as recording) and the system's consent. */
    private void speakerAsk(String h) {
        if (SpeakerService.running) {
            boolean here = h.equals(SpeakerService.runningHost);
            SpeakerService.stop(this);
            if (here) { toast(L.t("Звук вернулся на телефон")); return; }     // another TV: its sound stops, this one is asked
        }
        if (!SpeakerService.supported()) { showError(L.t("Нужен Android 10 или новее на телефоне.")); return; }
        LinearLayout col = ui.col();
        LinearLayout row = ui.row();
        row.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout names = ui.col();
        names.addView(ui.text(L.t("Без звука на телефоне"), 14, ui.fg, false));
        names.addView(ui.text(L.t("Если ТВ молчит — выключите."), 12, ui.mute, false));
        row.addView(names, Ui.lpW(1));
        final Ui.M3Switch mute = ui.new M3Switch(prefs.getBoolean("speaker_mute", true));
        mute.onChange = () -> prefs.edit().putBoolean("speaker_mute", mute.on).apply();
        mute.setContentDescription(L.t("Без звука на телефоне"));
        row.addView(mute, Ui.lp(-2, -2));
        col.addView(row, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        Runnable music = () -> speakerStart(h, false), game = () -> speakerStart(h, true);
        ui.ask(this, L.t("Звук телефона на ТВ"),
                L.t("Музыка и игры с телефона зазвучат из телевизора. Звонки, уведомления и будильники останутся на телефоне. "
                        + "Android спросит разрешение на запись или трансляцию — так он даёт доступ к звуку. "
                        + "Видео на телефоне будет отставать от звука, а приложения, которые запрещают запись звука, на ТВ не слышны."),
                col, new String[]{L.t("Музыка"), L.t("Игры"), L.t("Отмена")}, new Runnable[]{music, game, null});
    }

    /** The choice a system dialog is answering: kept in the settings too, since Android may make the
     *  screen anew while its dialog is up (split screen, the dark theme's hour), and the fields go. */
    private void speakerPending() {
        if (speakerHost != null) return;
        speakerHost = prefs.getString("speaker_ask_host", null);
        speakerGame = prefs.getBoolean("speaker_ask_game", false);
    }

    private void speakerStart(String h, boolean game) {
        speakerHost = h;
        speakerGame = game;
        prefs.edit().putString("speaker_ask_host", h).putBoolean("speaker_ask_game", game).apply();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_SPEAKER_MIC);
            return;
        }
        askNotifications();
        try {
            android.media.projection.MediaProjectionManager mpm = getSystemService(android.media.projection.MediaProjectionManager.class);
            Intent i = Build.VERSION.SDK_INT >= 34
                    ? mpm.createScreenCaptureIntent(android.media.projection.MediaProjectionConfig.createConfigForDefaultDisplay())   // the whole phone, not one app
                    : mpm.createScreenCaptureIntent();
            startActivityForResult(i, REQ_SPEAKER);
        } catch (Exception e) { showError(e.getMessage()); }
    }

    private final Map<String, String> arts = new HashMap<>();

    /** Cast sessions from the YouTube app carry a title but no artwork: find it by title. */
    private String artFor(String title, String artist) {
        if (title == null) return null;
        final String key = title + "|" + artist;
        if (arts.containsKey(key)) return arts.get(key);
        arts.put(key, null);
        bg(() -> {
            String[] r = adb.lookup(title, artist);
            if (r != null) main.post(() -> { arts.put(key, "https://img.youtube.com/vi/" + r[0] + "/hqdefault.jpg"); sync(); });
        });
        return null;
    }

    private long adbNext;

    /** "topResumedActivity=ActivityRecord{… u0 com.netflix.ninja/.MainActivity …}" → the package. */
    private static final Pattern TOP_APP = Pattern.compile("u0 ([A-Za-z][\\w.]*)/");

    // ------------------------------------------------------------ "Wireless debugging" on the TV (WifiAdb)

    private WifiAdb.Facts wifiAdb;                                  // the chosen TV's, asked once while its link is up
    private LinearLayout wifiBox;
    private boolean wifiAsking;                                     // the line is there for this TV
    private boolean helperShown, tvShown;                           // the question about icons; the TV's window with Fling Agent
    private final Runnable wifiSeen = () -> {
        if (resumed && wifiAsking && wifiAdb != null && wifiBox.isShown()) keepWifi(wifiBook().seen(wifiAdb.id));
    };

    private WifiAdb wifiBook() { return new WifiAdb(prefs.getString("adb_wifi", null)); }
    private void keepWifi(String all) { prefs.edit().putString("adb_wifi", all).apply(); }

    /** On the main thread: what the TV said. */
    private void wifiFacts(String h, WifiAdb.Facts f) {
        wifiAdb = f;
        WifiAdb book = wifiBook();
        if (book.owed(f)) wifiSwitch(h, f.id, false);               // allowed, and the TV was away just then
        else if (book.view(f) == WifiAdb.YES) keepWifi(book.done(f.id));
        // not during an error, pairing or a cast: at the next opening
        boolean free = "idle".equals(pairState) && !helperShown && !tvShown && !(noticeBar != null && noticeBar.getVisibility() == View.VISIBLE && noticeUser)
                && (st == null || !st.hasMedia());
        if (!wifiAsking && resumed && !demo && free && book.asks(f)) {
            wifiAsking = true;
        }
        syncWifi();
    }

    private void syncWifi() {
        if (wifiAsking && wifiBook().view(wifiAdb) != WifiAdb.ASK) wifiAsking = false;
        if (wifiBox == null) return;
        if (helperShown && wifiBox.getVisibility() != View.VISIBLE) wifiAsking = false;   // at the next opening, not on the heels of the other question
        boolean show = wifiAsking && adbOk() && !helperShown && !tvShown;       // one question at a time
        if (show && wifiBox.getVisibility() != View.VISIBLE) { main.removeCallbacks(wifiSeen); main.postDelayed(wifiSeen, WifiAdb.SEEN_MS); }
        wifiBox.setVisibility(show ? View.VISIBLE : View.GONE);
    }

    /** The person's answer about this very TV. */
    private void wifiAnswer(boolean yes) {
        final String h = host;
        final WifiAdb.Facts f = wifiAdb;
        if (h == null || f == null) return;
        keepWifi(wifiBook().answer(f.id, yes));
        java.util.Set<String> old = new java.util.HashSet<>(prefs.getStringSet("adb_wifi_checked", java.util.Collections.emptySet()));
        if (old.add(h)) prefs.edit().putStringSet("adb_wifi_checked", old).apply();      // FlingPort 1.0.0 would switch it on by itself
        syncWifi();
        if (yes) wifiSwitch(h, f.id, true);
    }

    private void wifiSwitch(final String h, final String id, final boolean say) {
        final int n = tvNo;
        if (say) say(L.t("Если ТВ спросит — подтвердите на его экране."));
        bg(() -> {
            WifiAdb.Facts got = null;
            try { got = wifiBook().switchOn(id, q -> sh(h, q), 2000); } catch (Exception e) { Diag.log("adb", "wireless debugging: " + e.getClass().getSimpleName()); }
            final WifiAdb.Facts f = got;
            main.post(() -> {
                boolean on = f != null && f.id.equals(id) && Boolean.TRUE.equals(f.on);
                if (f != null && f.id.equals(id)) keepWifi(wifiBook().done(id));     // it had its chance: it isn't asked again at every start
                if (n != tvNo) return;
                if (on) wifiAdb = f;
                if (on) toast(L.t("На ТВ включена «Беспроводная отладка»: с ней ADB работает и после перезагрузки ТВ. Выключить её можно в настройках ТВ «Для разработчиков»."));
                else if (say) toast(L.t("ТВ не дал включить «Беспроводную отладку». По ADB всё работает как раньше."));
                syncWifi();
            });
        });
    }

    /** How it stands, for "Check connection"; null: nothing to say of this TV. */
    private String wifiWords(int v) {
        switch (v) {
            case WifiAdb.ASK: return L.t(WIFI_ASK);
            case WifiAdb.NO: return L.t("FlingPort не включает на этом ТВ «Беспроводную отладку». После перезагрузки ТВ отладку, возможно, придётся включить заново.");
            case WifiAdb.OFF: return L.t("Вы разрешили «Беспроводную отладку», но сейчас на ТВ она выключена.");
            case WifiAdb.YES: case WifiAdb.ON: return L.t("«Беспроводная отладка» на ТВ включена.") + " " + L.t("Выключить её можно на ТВ: «Для разработчиков» → «Беспроводная отладка».");
            default: return null;
        }
    }

    private static final String WIFI_ASK = "Включить на ТВ «Беспроводную отладку»? С ней FlingPort подключится по ADB и после перезагрузки ТВ. Ответ можно изменить в окне «Проверить связь».";

    /** The question, a quiet line on the remote. */
    private View wifiLine() {
        wifiBox = ui.col();                                          // as helperAsk
        wifiBox.setBackground(ui.round(ui.surfVar, 12));
        wifiBox.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(12));
        String all = L.t(WIFI_ASK);
        Matcher m = Pattern.compile("[?؟？]\\s*").matcher(all);       // the question, and what it is for
        int cut = m.find() ? m.end() : all.length();
        wifiBox.addView(ui.text(all.substring(0, cut).trim(), 14, ui.fg, true), Ui.lp(-1, -2));
        if (cut < all.length()) wifiBox.addView(ui.text(all.substring(cut), 12, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 2, 0, 0));
        Ui.Chips keys = ui.new Chips();
        for (final boolean yes : new boolean[]{false, true}) {
            Ui.Fit b = ui.chip(L.t(yes ? "Включить" : "Не включать"), v -> wifiAnswer(yes));
            b.setMinimumHeight(ui.dim(R.dimen.tap));
            b.setFocusable(true);
            keys.add(b);
        }
        wifiBox.addView(keys, ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));
        wifiBox.setVisibility(View.GONE);
        return wifiBox;
    }

    /** A shell command on the TV: over the open fast channel's link when it is up (no new
     *  connection, no new handshake for the TV's weak CPU), else over a new ADB connection. */
    /** The keyboard FlingPort up to 0.13.0 put on the TV is taken off, once per TV while the app
     *  runs (OldTvKeyboard). Blocking: off the main thread. */
    private final java.util.Set<String> oldKeyboardSeen = java.util.concurrent.ConcurrentHashMap.newKeySet();

    private void forgetOldKeyboard(String h) {
        if (h == null || !oldKeyboardSeen.add(h)) return;
        try {
            if (OldTvKeyboard.remove(cmd -> sh(h, cmd))) Diag.log("typing", h + ": FlingPort's old keyboard taken off the TV");
        } catch (Exception e) {
            oldKeyboardSeen.remove(h);
            Diag.log("typing", "old keyboard: " + e.getMessage());
        }
    }

    private String sh(String h, String cmd) throws Exception {
        String r = fast.run(h, cmd, 60000);
        if (r == null) try { r = adb.shell(h, cmd); } catch (Exception e) { agent.adbDown(h); throw e; }
        if (agent.adbBack(h)) main.post(() -> { if (h.equals(host)) adbNext = 0; });      // debugging is back: the agent's link, too, at the next look
        return r;
    }

    /** Polls in a row that changed nothing: the next one comes later (3 → 6 → 10 s). */
    private int adbSame;
    private String adbLast;
    private static final Pattern VOL = Pattern.compile("volume is (\\d+) in range \\[0\\.\\.(\\d+)\\]");

    /** What the TV plays, the app in front and its volume: one shell command, every 3 s while
     *  something changes, up to every 10 s while nothing does; only while the app is on screen. */
    private void pollAdb() {
        final String h = host;
        long now = SystemClock.elapsedRealtime();
        if (h == null || ir.handles(h) || links.of(h) != null || adbBusy || now < adbNext) return;   // Samsung, LG, IR: no ADB there
        // Skip IPv6 hosts — ADB/Cast on the TV are used over IPv4 here
        if (h.indexOf(':') >= 0) return;
        if (adbNext == 0) adbSame = 0;                                // asked for now: something happened
        adbBusy = true;
        // a long quiet period after a refused / closed link (below)
        adbNext = now + (agent.up(h) ? 10000 : adbSame < 3 ? 3000 : adbSame < 8 ? 6000 : 10000);
        final boolean wifiLook = wifiAdb == null;
        final int n = tvNo;
        final int walked = volWalk.seen();                           // the level this look brings is an old one if the slider moves meanwhile
        bg(() -> {
            if (!wifiLook && pollAgent(h, n, walked)) return;
            Cast.Status r = null;
            String top = null, sig = null;
            int lv = -1, mx = -1;
            boolean failed = false;
            try {
                StringBuilder cmd = new StringBuilder();
                cmd.append(Adb.NOW_PLAYING)
                        // the app in front, as the TV's activity manager says: the remote's IME report can be stale
                        .append("; echo __TOP__; dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'")
                        .append("; echo __VOL__; cmd media_session volume --stream 3 --get");
                String out = sh(h, cmd.toString());
                int ti = out.indexOf("__TOP__"), vi = out.indexOf("__VOL__");
                if (ti < 0 || vi < ti) throw new java.io.IOException("no output");
                if (wifiLook) {                                       // only reads; what it says decides whether to ask the person
                    final WifiAdb.Facts f = new WifiAdb.Facts(sh(h, WifiAdb.READ));
                    main.post(() -> { if (n == tvNo) wifiFacts(h, f); });
                }
                r = adb.nowPlayingFrom(h, out.substring(0, ti));
                java.util.regex.Matcher tm = TOP_APP.matcher(out.substring(ti, vi));
                if (tm.find()) top = tm.group(1);
                java.util.regex.Matcher vm = VOL.matcher(out.substring(vi));
                if (vm.find()) {
                    lv = Integer.parseInt(vm.group(1)); mx = Integer.parseInt(vm.group(2));
                    if (lv < mx && volFixed(h)) {           // the level moves after all: a slider again
                        prefs.edit().remove("vol_fixed_" + h).apply();
                        Diag.log("vol", h + ": level moves (" + lv + " of " + mx + "), slider back");
                    }
                }
                sig = r.state + "|" + r.title + "|" + r.appId + "|" + top + "|" + lv;
                forgetOldKeyboard(h);
                agentUpdate(h);
                learnIdent(h);                                   // once: found again after a new address (TvMoves)
            } catch (Exception e) { failed = true; TvAgent.adbDown(h); }
            if (r != null && r.hasMedia()) {
                String app = appName(r.appId);
                r.appName = app;
                r.subtitle = r.subtitle != null ? (app != null ? r.subtitle + " · " + app : r.subtitle) : app;
            }
            final Cast.Status res = r;
            final String front = top, seen = sig;
            final int level = lv, levels = mx;
            final boolean no = failed;
            main.post(() -> {
                if (n != tvNo) return;                                // another TV is chosen: not its answer
                adbBusy = false;
                if (levels >= 0 && volWalk.fresh(h, walked)) { tvVol = level; tvVolMax = levels; }   // an old one put the slider back for seconds
                // ADB off, or waiting for "Allow debugging": do NOT keep re-prompting the TV
                if (no && "unauthorized".equals(Adb.lastState))
                    adbNext = SystemClock.elapsedRealtime() + 300000;   // 5 min
                else if (no && "closed".equals(Adb.lastState))
                    adbNext = SystemClock.elapsedRealtime() + 120000;   // 2 min
                if (seen != null && seen.equals(adbLast)) adbSame++;
                else { adbSame = 0; adbLast = seen; }
                if ("ok".equals(Adb.lastState) && !h.equals(prefs.getString("adb_ok", null)))
                    prefs.edit().putString("adb_ok", h).apply();          // the next start opens the fast channel at once
                // debugging worked on this TV before and now it is refused: ask once by itself
                if ("unauthorized".equals(Adb.lastState) && h.equals(prefs.getString("adb_ok", null))
                        && !adbAutoAsked && resumed && askUntil == 0 && setupDlg == null && !demo) {
                    adbAutoAsked = true;
                    Diag.log("adb", "worked before, refused now: asking the TV again");
                    askTvAccess(L.t("ТВ снова спрашивает разрешение на отладку."));
                }
                if (res != null || !"ok".equals(Adb.lastState)) adbSt = res;
                if (front != null && !front.equals(tvApp)) {
                    tvApp = front;
                    CastService.tvApp = tvApp;
                    ownApp(h, front);
                }
                if ("ok".equals(Adb.lastState)) {
                    fetchTileIcons(apps());                               // ADB is up: the tiles' icons, once
                    if (!tilesChecked.contains(h)) bg(() -> checkTiles(h));   // and only apps the TV has
                }
                sync();
            });
        });
    }

    /** The same from Fling Agent on the TV, once the shell has answered: its link stays open, says when
     *  something changes, and starts nothing on the TV. False: no agent, or it may not see enough. */
    private boolean pollAgent(String h, int n, int walked) {
        if (!"ok".equals(Adb.lastState)) return false;
        AgentProto.Now a = agent.now(adb, h);
        if (a == null) return false;
        final Cast.Status r = adb.nowPlayingOf(h, a.sessions, a.uptime);
        if (r.hasMedia()) {
            r.appName = appName(r.appId);
            r.subtitle = r.subtitle == null ? r.appName : r.appName == null ? r.subtitle : r.subtitle + " · " + r.appName;
        }
        if (a.level >= 0 && a.level < a.max && volFixed(h)) prefs.edit().remove("vol_fixed_" + h).apply();   // the level moves after all
        main.post(() -> {
            if (n != tvNo) return;                                    // another TV is chosen: not its answer
            adbBusy = false;
            if (a.max >= 0 && volWalk.fresh(h, walked)) { tvVol = a.level; tvVolMax = a.max; }
            adbSt = r;
            if (!a.top.equals(tvApp)) CastService.tvApp = tvApp = a.top;
            ownApp(h, a.top);
            fetchTileIcons(apps());
            if (!tilesChecked.contains(h)) bg(() -> checkTiles(h));
            sync();
            agentUpdate(h);
        });
        return true;
    }

    /** An older Fling Agent on this TV is brought up to date by itself (TvAgent.adbUp). Any thread. */
    private void agentUpdate(String h) {
        TvAgent.adbUp(getApplicationContext(), adb, h, agent.code(h), () -> {
            Cast.Status c = st, t = adbSt;
            return CastService.running || SpeakerService.running || c != null && c.playing() || t != null && t.playing();
        }, () -> !resumed || !h.equals(host),
                () -> main.post(() -> toast(L.t("Ставлю Fling Agent. Если ТВ спросит — подтвердите на его экране."))), () -> agent.forget(h));
    }

    private boolean inQueue() {
        Cast.Status v = view();
        return v != null && CastService.queue.size() > 1 && CastService.queueIndex(v.contentId) >= 0;
    }

    private void connectDevice() {
        if (host == null || ir.handles(host)) return;                 // IR: nothing to connect to
        if (links.of(host) == null) cast.connect(host);   // a TV with its own remote has no Cast receiver
        atv.connect(host);
    }

    private boolean isSamsung() { return sam.handles(host); }

    /** The TV's own remote (Samsung, LG webOS) for the chosen TV, or null (Android TV, Cast). */
    private TvLink own() { return host == null ? null : links.of(host); }

    /** A feature that needs ADB on a TV that has none (Samsung, LG): say so, and nothing goes
     *  to its address. */
    private boolean noAdbHere() {
        if (own() == null) return false;
        showError(L.t("Только для Android TV"));
        return true;
    }

    /** What is known about the chosen TV now, for TvCaps. Main thread; asks the network nothing. */
    private TvCaps.Facts facts() {
        final TvCaps.Facts f = new TvCaps.Facts();
        final String h = host;
        f.chosen = h != null;
        if (h == null) return f;
        if (ir.handles(h)) { f.ir = true; f.key = c -> ir.has(h, c); return f; }
        f.reachable = demo ? Boolean.TRUE : reachable;
        Cast.Status v = view();
        f.playing = v != null && v.hasMedia();
        TvLink k = own();
        if (k != null) {
            f.link = k.id();
            f.linkState = samState;
            f.asks = k.asks();
            f.allowed = letIn(k);
            f.key = k::hasKey;
            f.level = k.volume(h) >= 0;
            f.mac = () -> k.wakes(h);
            return f;
        }
        f.paired = paired();
        f.up = demo || atv.up(h);
        f.noRemote = noRemote();
        f.adb = demo ? "ok" : Adb.lastState;
        f.adbBefore = h.equals(prefs.getString("adb_ok", null));
        f.castUp = st != null && st.volume >= 0;                     // the receiver has said how loud it is
        boolean box = tva.cec(h).type == 4 || volFixed(h);           // 4: a player on the HDMI cable, as its maker set it
        for (Discovery.Device d : devices) if (d.host.equals(h)) { if (d.id != null) f.cast = true; box |= TvCaps.box(d.model, d.name); }
        f.level = adbOk() && tvVolMax > 0 && !volFixed(h) || atv.volume(h) != null || f.castUp;
        if (box) f.tuner = false;                                    // a stick or a box: its TV has the inputs and the channels
        return f;
    }

    /** What the chosen TV can do now: an answer of TvCaps for one of its operations. */
    private String cap(String op) { return TvCaps.state(facts(), op); }

    /** For the handler of a button: may this go to the TV now? If not, the person is told why and what to do. */
    private boolean capOk(String op) {
        String s = cap(op);
        if (host == null) { showError(L.t("Устройство не выбрано")); return false; }
        if (TvCaps.tries(s)) return true;
        if (TvCaps.DOWN.equals(s)) showError(offlineCause(), fix(L.t("Проверить связь"), this::showCheck));
        else if (TvCaps.ASK.equals(s)) {
            TvLink k = own();
            if (k != null) showError(k.askText(), fix(L.t("Спросить ещё раз"), this::pairAgain));
            else if (TvCaps.ADB.equals(op) || TvCaps.SETTINGS.equals(op) || noRemote()) needAdb(L.t("Нужна отладка по Wi‑Fi"));
            else showError(L.t("Сначала нажмите «Связать»"), fix(L.t("Связать"), this::pairAgain));
        } else showError(L.t("На этом ТВ такого нет"));
        return false;
    }

    /** "Check connection": which of the TV's doors open now, what works, what to do next. Only connects:
     *  no key, no power, no debugging turned on. */
    void showCheck() {
        final String h = host;
        if (h == null) { showError(L.t("Устройство не выбрано")); return; }
        final int n = tvNo;
        final TvLink k = own();
        final boolean ir1 = ir.handles(h);
        say(L.t("Проверяю…"));
        bg(() -> {
            final java.util.Map<Integer, Boolean> ports = new java.util.LinkedHashMap<>();
            if (!ir1) for (int p : k != null ? k.ports() : new int[]{6466, 8009, 5555}) ports.put(p, Tailnet.connectMs(h, p, 2500) >= 0);
            final String why = Lan.why(h);
            main.post(() -> {
                if (n != tvNo || !resumed) return;                    // another TV is chosen: not its answer
                TvCheck.Facts f = new TvCheck.Facts();
                f.tv = facts();
                f.ports = ports;
                f.why = why;
                f.network = why != null && (why.equals(L.t(Lan.NO_WIFI)) || why.equals(L.t(Lan.OTHER_NETWORK)));
                f.askText = k == null ? null : k.askText();
                final TvCheck c = new TvCheck(f, L::t, "FlingPort " + BuildConfig.VERSION_NAME + ", Android " + android.os.Build.VERSION.SDK_INT);
                hideNotice.run();
                List<String> names = new ArrayList<>();
                List<Runnable> acts = new ArrayList<>();
                switch (c.next) {
                    case TvCheck.NETWORK: names.add("Wi‑Fi"); acts.add(this::openWifi); break;
                    case TvCheck.RETRY: names.add(L.t("Повторить")); acts.add(this::reconnect); break;
                    case TvCheck.PAIR: names.add(L.t("Связать")); acts.add(this::pairAgain); break;
                    case TvCheck.ALLOW: names.add(L.t("Спросить ещё раз")); acts.add(this::pairAgain); break;
                    case TvCheck.DEBUG: names.add(L.t("Нужна отладка по Wi‑Fi")); acts.add(() -> needAdb(L.t("Нужна отладка по Wi‑Fi"))); break;
                    default:
                }
                if (!c.answers) { names.add(L.t("Сменить ТВ")); acts.add(this::openPicker); }     // another TV, or this one by its address
                names.add(L.t("Скопировать отчёт"));
                acts.add(() -> {
                    android.content.ClipboardManager cb = getSystemService(android.content.ClipboardManager.class);
                    if (cb != null) cb.setPrimaryClip(android.content.ClipData.newPlainText("FlingPort", c.report));
                    toast(L.t("Отчёт скопирован. В нём нет имён и адресов."));
                });
                String about = c.text;
                int wifi = adbOk() && !demo ? wifiBook().view(wifiAdb) : WifiAdb.NONE;
                if (wifi != WifiAdb.NONE) {
                    about += "\n\n" + wifiWords(wifi);
                    if (wifi == WifiAdb.ASK || wifi == WifiAdb.NO || wifi == WifiAdb.OFF) { names.add(L.t("Включить")); acts.add(() -> { if (n == tvNo) wifiAnswer(true); }); }
                    if (wifi == WifiAdb.ASK || wifi == WifiAdb.YES || wifi == WifiAdb.OFF) { names.add(L.t("Не включать")); acts.add(() -> { if (n == tvNo) wifiAnswer(false); }); }
                }
                names.add(L.t("Закрыть")); acts.add(null);
                ui.ask(this, L.t("Проверить связь"), about, null, names.toArray(new String[0]), acts.toArray(new Runnable[0]));
            });
        });
    }

    @Override public void onLink(TvLink link, String state, String message) {
        Diag.log(link.id(), state + (message == null || message.isEmpty() ? "" : ": " + message));
        final int n = tvNo;
        main.post(() -> {
            if (n != tvNo) return;                                    // said before another TV was chosen
            if (link != own() && tva.drives(link)) {                  // the TV behind the box: only its volume matters here
                if ("volume".equals(state)) sync();
                else if ("waiting".equals(state) && message != null && !message.isEmpty()) say(message);
                return;
            }
            if (link != own()) return;                                // the last TV's remote: nothing about this one
            if ("apps".equals(state)) { tilesFromTv(link); return; }
            if ("volume".equals(state)) { if (link == own()) sync(); return; }
            if ("typelost".equals(state)) { typeLost(); return; }
            if ("offline".equals(state) || "error".equals(state) || "denied".equals(state)) typeLost();
            if ("offline".equals(state) || "error".equals(state) && (message == null || message.isEmpty())) {   // no answer, a dropped link
                if (!ownMiss.miss()) {                                // one failed try: once more before the TV counts as away
                    final String h = host;
                    main.postDelayed(() -> { if (resumed && n == tvNo && link == own()) link.connect(h); }, 3200);   // off screen: the next onResume connects
                    return;
                }
            } else if (!"info".equals(state)) ownMiss.clear();
            if (!"info".equals(state)) samState = state;
            if (message != null && !message.isEmpty()) {
                final String h = host;
                Object[] again = fix(L.t("Спросить ещё раз"), () -> { if (h == null) return; samState = ""; link.ask(h); sync(); });
                if (message.equals(KeyVault.Unavailable.message())) showError(message);   // with its repair (fixFor)
                else if (state.equals("waiting") || state.equals("info")) say(message);
                else if (state.equals("denied")) showError(message, again);
                else if (state.equals("error"))                          // the TV asked nothing or dropped the link
                    showBgError(message, message.equals(L.t("ТВ не ответил на запрос разрешения.")) ? again
                            : fix(L.t("Переподключить"), () -> { if (h != null) link.connect(h); }));
                // offline: the status line says it
            }
            if (state.equals("ready") && (linkError(lastNotice) || !noticeUser)) hideNotice.run();
            sync();
        });
    }

    private boolean paired() { return demo || atv.paired(host); }

    /** The TV the chosen box is plugged into (its CEC says so), or null. */
    private String behind() { return ir.handles(host) ? null : tva.tv(host, prefs.getBoolean("tv_behind", true)); }

    private long behindNext;

    /** The devices the sound goes through and the one that sets its loudness (AudioChain), from
     *  what is known now: the device's own level, the box's HDMI-CEC (TvAudio), the TV and the
     *  receiver found on the network. Quick: nothing is asked here. */
    private AudioChain chain() {
        final String h = host;
        AudioChain.Facts f = new AudioChain.Facts();
        f.selfName = deviceName(h);
        TvLink k = own();
        if (k != null) {                                             // a network TV itself (LG, Samsung, …)
            f.direct = true;
            f.selfLevel = k.volume(h);
            f.selfMax = 100;
            chainFacts = f;
            return AudioChain.decide(f);
        }
        int[] av = AudioChain.own(adbOk(), tvVol, tvVolMax, atv.volume(h));
        if (av != null) { f.selfLevel = av[0]; f.selfMax = av[1]; }
        TvAudioProto.Cec c = tva.cec(h);
        boolean on = prefs.getBoolean("tv_behind", true);
        f.selfIsTv = c.type == 0;
        // a box that passes its volume keys on over HDMI-CEC keeps its own level at the top; the
        // box says so (desktop's cec_forwarding), else the old sign: keys went out, the level stayed
        f.selfFixed = !f.selfIsTv && (c.forwards != null ? c.forwards : volFixed(h));
        // a box at its top while its TV is still being found: "100" isn't how loud the TV is
        if (!f.selfIsTv && f.selfMax > 0 && f.selfLevel >= f.selfMax && (tva.looking(h, on) || on && adbOk() && tva.neverAsked(h))) {
            f.selfLevel = -1;
            f.asking = true;
        }
        String tv = on ? behind() : null;
        if (tva.awaited(tv)) f.asking = true;
        f.tv = tv != null || c.tv;
        f.tvHost = tv;
        f.tvLevel = tv != null && tva.known(tv) ? tva.level(tv) : -1;
        f.tvName = tvName(tv, c);
        f.avr = c.avr;
        f.avrActive = c.avrActive;
        f.avrName = avrName(c);
        String ar = on ? tva.avr(h) : null;
        f.avrHost = ar;
        f.avrLevel = ar != null && tva.known(ar) ? tva.level(ar) : -1;
        chainFacts = f;
        return AudioChain.decide(f);
    }

    /** The TV's name: its network name, else what it calls itself over HDMI-CEC, else its maker. */
    private String tvName(String tv, TvAudioProto.Cec c) {
        if (tv != null) {
            String n = deviceName(tv);
            if (!n.equals(tv)) return n;
            if (tva.name(tv) != null) return plainName(tva.name(tv));
        }
        if (!TvAudioProto.plainName(c.tvName)) return c.tvName;
        String b = brand(c.tvVendor == null ? null : TvAudioProto.kind(c.tvVendor));
        return b == null ? L.t("Телевизор") : L.f("Телевизор %s", b);
    }

    /** The receiver's / soundbar's name over HDMI-CEC, else its maker. */
    private String avrName(TvAudioProto.Cec c) {
        if (!TvAudioProto.plainName(c.avrName)) return c.avrName;
        String b = brand(TvAudioProto.avrBrand(c.avrVendor));
        return b == null ? L.t("Звуковая система") : L.f("Звуковая система %s", b);
    }

    private static String brand(String w) {
        if (w == null || w.isEmpty()) return null;
        return w.equals("lg") ? "LG" : w.equals("harman") ? "Harman Kardon" : Character.toUpperCase(w.charAt(0)) + w.substring(1);
    }

    /** The main volume's own network remote (the TV, the receiver behind a box), or null: the
     *  keys go to the device on screen (it may pass them on over HDMI-CEC). */
    private String volNet() {
        if (host == null || own() != null || ir.handles(host)) return null;
        AudioChain.Hop m = chain().main;
        return m != null && m.via == AudioChain.VIA_NET ? m.host : null;
    }

    /** `h` is a device of the chain reached over the network: its level may be walked. */
    private boolean netHop(String h) {
        if (h == null || own() != null) return false;
        for (AudioChain.Hop o : chain().hops) if (o.via == AudioChain.VIA_NET && h.equals(o.host)) return true;
        return false;
    }

    /** A slider (0–100) of the chain moved: to that device. */
    private void setLevel(AudioChain.Hop hop, int pct) {
        if (hop.via == AudioChain.VIA_NET) { walkBehind(hop.host, pct); return; }   // at once, else key by key
        volPending = pct;
        main.removeCallbacks(sendVolume);
        main.postDelayed(sendVolume, 180);
    }

    /** A slider of this hop is being moved or walked: not set from an older level. */
    private boolean moving(AudioChain.Hop hop) {
        return hop.via == AudioChain.VIA_NET ? behindSet.busy(hop.host) || behindWant >= 0 : volPending >= 0 || atvWalk.busy(host) || volWalk.busy(host);
    }

    /** Slider 0–100 → 0.5×…2× (50 = 1×). */
    static final int SENS_DEFAULT = 30;

    static float sensOf(int v) { return (float) (0.5 * Math.pow(4, v / 100.0)); }

    /** A device's name as it calls itself (the TV list, Samsung's list), else its address. */
    private String deviceName(String h) {
        if (h == null) return "";
        for (Discovery.Device d : devices) if (d.host.equals(h)) return plainName(d.name);
        for (Discovery.Device d : links.known()) if (d.host.equals(h)) return plainName(d.name);
        return h.equals(host) && devName != null ? plainName(devName) : h;
    }

    /** A Samsung calls itself "[TV] Samsung Q80 (55)": show "Samsung Q80 (55)". */
    static String plainName(String n) {
        return n == null ? "" : n.replaceFirst("^\\[TV\\]\\s*", "").trim();
    }

    /** Only a changed text: setting it again restarts a running (marquee) line. */
    private static void setIfNew(TextView t, String s) { if (!s.contentEquals(t.getText())) t.setText(s); }

    /** One volume block: the device's name over its slider, the number at the end. */
    /** For TalkBack: whose volume it is. */
    private static void nameVolume(View slider, String whose) {
        String s = L.t("Громкость") + (whose == null || whose.isEmpty() ? "" : ": " + whose);
        if (!s.contentEquals(slider.getContentDescription() == null ? "" : slider.getContentDescription())) slider.setContentDescription(s);
    }

    private View volSliderRow(TextView label, Ui.Slider s, TextView num, boolean mute) {
        LinearLayout col = ui.col();
        col.setPadding(ui.dp(6), ui.dp(4), ui.dp(6), 0);
        label.setSingleLine(true);                                  // the device's own name, whole width; too long: "…"
        label.setEllipsize(TextUtils.TruncateAt.END);
        col.addView(label, Ui.lp(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout r = Ui.ltr(ui.row());
        r.setGravity(Gravity.CENTER_VERTICAL);
        col.addView(r, Ui.lp(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
        if (mute) {                                                 // the main line replaces the − 🔇 + keys: it keeps mute
            View m = ui.remoteKey("spk_slash", null, 44, Ui.K_KEY, v -> { v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP); tvKey(Atv.MUTE); });
            m.setContentDescription(L.t("Без звука"));
            volHold(m, Atv.MUTE);
            r.addView(m, ui.margins(Ui.lp(ui.dp(44), ui.dp(44)), 0, 0, 10, 0));
            ui.reach(col, m);
        }
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(0, ui.dp(48), 1f);
        sp.setMargins(0, 0, ui.dp(8), 0);
        r.addView(s, sp);
        num.setFontFeatureSettings("tnum");
        num.setMinWidth(ui.dp(38));
        num.setGravity(Gravity.END);
        r.addView(num);
        return col;
    }

    /** The TV behind the box to `target` (0-100): a key at a time, reading the level back
     *  (the TV drops keys sent faster, and refuses a level set directly while HDMI plays). */
    /** The slider: the Samsung's level set at once over UPnP (the last value wins); only if the TV
     *  refuses that, key by key. A long walk of keys could stop halfway, and stray keys landed
     *  in the TV's menu and opened apps. */
    private final LevelWalk behindSet = new LevelWalk();
    private String behindTv;                                        // the one walked key by key

    private void walkBehind(String tv, int target) {
        if (behindWant >= 0 && tv.equals(behindTv)) { walkKeys(tv, target); return; }   // its keys are on their way: to the new level, not on to the old
        if (!behindSet.start(tv, target)) return;
        final int run = behindSet.run(tv);
        bg(() -> {
            boolean left = false;
            for (int w; !left && (w = behindSet.want(tv, run)) >= 0; ) {
                if (!tva.set(tv, w)) break;
                left = behindSet.finish(tv, run, w);                 // false: the slider moved meanwhile
            }
            main.post(() -> {
                final int last = behindSet.want(tv, run);              // the slider's level now; -1: got there, or another TV is chosen
                behindSet.giveUp(tv, run, last);
                if (last < 0 || !netHop(tv)) { sync(); return; }
                if (!tva.known(tv)) { showError(L.t("На этом ТВ такого нет")); return; }     // − and + only (a Roku): no level to walk to
                walkKeys(tv, last);
            });
        });
    }

    private void walkKeys(String tv, int target) {
        boolean idle = behindWant < 0 || !tv.equals(behindTv);
        behindTv = tv;
        behindWant = target;
        behindSteps = 2 * Math.abs(target - Math.max(0, tva.level(tv))) + 6;
        if (idle) stepBehind(tv, tvNo);
    }

    private void stepBehind(String tv, int no) {
        if (no != tvNo || behindWant < 0 || !tv.equals(behindTv)) return;
        bg(() -> {
            boolean ok = tva.read(tv);
            main.post(() -> {
                if (no != tvNo || behindWant < 0 || !tv.equals(behindTv)) return;
                if (!ok || tva.level(tv) == behindWant || --behindSteps <= 0 || !netHop(tv)) {
                    behindWant = -1;
                    sync();
                    return;
                }
                // a key at a time, only on an open link: keys held while it reopens would all
                // land at once and overshoot
                if (tva.ready(tv)) tva.key(tv, behindWant > tva.level(tv) ? Atv.VOL_UP : Atv.VOL_DOWN);
                else tva.keep(tv);
                main.postDelayed(() -> stepBehind(tv, no), 300);
            });
        });
    }

    /** Every 3 s: the box's HDMI-CEC (read again every minute: a receiver switched on, the box's
     *  forwarding changed), the TV and the receiver found on the network for it and their levels;
     *  keeps the TV's remote open. */
    private void pollBehind() {
        final String box = host;
        long now = SystemClock.elapsedRealtime();
        if (box == null || now < behindNext || links.of(box) != null || ir.handles(box)) return;
        behindNext = now + 3000;
        final boolean probe = adbOk() && tva.wantsProbe(box);
        final boolean on = prefs.getBoolean("tv_behind", true);
        if (!probe && behind() == null && tva.avr(box) == null && !tva.needsFind(box, on) && !(on && tva.needsFindAvr(box))) return;
        bg(() -> {
            if (probe) tva.probe(adb, box);
            if (tva.needsFind(box, on)) tva.find(box);              // another maker's TV: which one, once
            if (on && tva.needsFindAvr(box)) tva.findAvr(box);      // the receiver, when it answers on the network
            String tv = behind(), ar = on ? tva.avr(box) : null;
            boolean up = tv != null && tva.read(tv);
            if (ar != null) tva.read(ar);
            main.post(() -> {
                // the TV's remote stays open while this screen shows: ready for the first key
                if (up && box.equals(host) && resumed) tva.keep(tv);
                sync();
            });
        });
    }

    /** A remote key: the paired remote (or Samsung's own), else `input keyevent` over ADB — so the
     *  buttons keep working while the phone isn't paired, as the notification's do. */
    private void tvKey(int code) {
        final String h = host;
        if (h == null) return;
        typeKey(code);
        if (ir.handles(h)) { ir.key(h, code); return; }            // an IR TV: the phone's emitter
        if (code == Atv.POWER) { power(h); return; }
        if (code == Atv.VOL_UP || code == Atv.VOL_DOWN || code == Atv.MUTE) {
            String to = volNet();                                   // the TV / receiver behind a box: its own volume
            if (to != null) { tva.key(to, code); behindNext = 0; main.postDelayed(this::pollBehind, 450); return; }
        }
        if (adbSame > 0) { adbSame = 0; adbNext = Math.min(adbNext, SystemClock.elapsedRealtime() + 1500); }   // it may change what's on
        if (fast.tap(h, code)) return;                              // the open debugging channel: fastest
        if (atv.paired(h) || !adbDrives()) { atv.key(h, code); return; }
        bg(() -> {
            try { adb.shell(h, "input keyevent " + code); }
            catch (Exception e) { main.post(() -> { if (h.equals(host)) showError(L.t("Нет соединения с ТВ")); }); }
        });
    }

    /** The power key: off or on by the TV's own state where it tells it (Power). */
    private void power(String h) {
        if (!Power.take(h, SystemClock.elapsedRealtime())) { Diag.log("remote", "power pressed again, still switching"); return; }
        final Boolean on = tvOn;
        if (own() != null) atv.key(h, Atv.POWER);                   // Samsung, LG, Roku…: its own remote
        else if (atv.paired(h) && on != null) atv.setPower(h, !on);
        else if (fast.ready(h) || !atv.paired(h) && adbDrives()) bg(() -> {
            try {
                // one way only: asked again after a lost answer, it would find the TV off and turn it on
                String did = fast.ready(h) ? fast.run(h, Power.ADB, 60000) : adb.shell(h, Power.ADB);
                if (did == null) throw new java.io.IOException("the channel closed");
                Diag.log("remote", "power over adb: " + did.trim());
            }
            catch (Exception e) { main.post(() -> { if (h.equals(host)) showError(L.t("Нет соединения с ТВ")); }); }
        });
        else atv.key(h, Atv.POWER);
    }

    /** Text to the TV's focused field: the open channel (plain ASCII), else the paired remote
     *  (any text), else `input text` over ADB (plain ASCII). One way per text. */
    private final TypedText typed = new TypedText();
    private boolean typeClearing, typeWaits;
    private final Runnable typeFlush = () -> {
        typeWaits = false;
        if (typeEdit == null) return;
        if (this.typeEnter) typeEnter(false); else liveType(typeEdit.getText(), false);
    };
    private boolean typeEnter;                                      // Enter was pressed before it was known whose keyboard the TV shows

    /** An app with a keyboard of its own is in front (YouTube, Kinopoisk): OwnTyping types there. */
    private final OwnTyping own = new OwnTyping(new OwnTyping.Door() {
        @Override public long now() { return SystemClock.elapsedRealtime(); }
        @Override public boolean paired() { return atv.paired(host); }
        @Override public boolean up() { return atv.up(host); }
        @Override public boolean adb() { return adbOk(); }
        @Override public void live(TypedText.Edit e) { ownAt = now(); sendTyped(host, e, false); }
        @Override public void link(String url, java.util.function.Consumer<Boolean> done) { atv.launchThen(host, url, done); }
        @Override public String tv() { return host; }
        @Override public String sh(String h, String c) throws Exception {
            if (h == null) throw new java.io.IOException("no TV");
            return MainActivity.this.sh(h, c);
        }
        @Override public void io(Runnable r) { shellIo.execute(r); }
        @Override public void main(Runnable r) { main.post(r); }
        @Override public void changed() {
            if (typeEdit == null) return;
            if (!own.busy() && (typeEnter || typeEdit.length() > 0)) { main.removeCallbacks(typeFlush); typeFlush.run(); }
            syncTypeSays();
        }
        @Override public void say(String... ru) { MainActivity.this.say(said(ru)); }
        @Override public void sent() { setTypeText(""); typed.clear(); }
    });
    private long ownAt;                                             // the last letter that went to such an app
    private boolean ownLine;                                        // the line in the field is one for it

    static String said(String... ru) {
        StringBuilder b = new StringBuilder();
        for (String x : ru) b.append(b.length() == 0 ? "" : " ").append(L.t(x));
        return b.toString();
    }

    private boolean ownNever() { return demo || host == null || own() != null || ir.handles(host); }
    private int ownMode() { return ownNever() ? OwnTyping.ORDINARY : own.mode(); }

    /** The same before a letter or `enter` goes: letters that waited too long stay here until the next Enter (OwnTyping.turn). */
    private int ownTurn(boolean enter) { return ownNever() ? OwnTyping.ORDINARY : own.turn(enter); }

    /** The app in front as ADB sees it, for a TV without the remote, which tells it itself. */
    private void ownApp(String h, String pkg) {
        if (!atv.paired(h) && own.app(pkg, false) && ownLine && typeEdit != null && !voice) setTypeText("");
    }

    /** What Enter will do there, or why the letters wait; null: nothing to say. */
    private void syncTypeSays() {
        if (typeBox == null) return;
        String s = own.waits() != null ? own.waits() : ownMode() != OwnTyping.OWN ? null : own.hint(typeEdit.getText().toString());
        typeBox.note(s != null && !voice && (typeEdit.hasFocus() || typeEdit.length() > 0) ? L.t(s) : null);
    }

    /** Enter in the phone's field; `now`: pressed just now. */
    private void typeEnter(boolean now) {
        main.removeCallbacks(typeFlush);
        typeWaits = typeEnter = false;
        int m = ownTurn(now);
        if (m == OwnTyping.LATE) { syncTypeSays(); return; }
        if (m == OwnTyping.WAIT) { typeEnter = typeWaits = true; main.postDelayed(typeFlush, 100); syncTypeSays(); return; }
        if (m == OwnTyping.OWN) {                                   // the line stays here until it is on the TV
            ownLine = true;
            String line = TypedText.line(typeEdit.getText());
            own.type(line);
            own.enter(line);
            syncTypeSays();
            return;
        }
        syncTypeSays();
        liveType(typeEdit.getText(), true);
        // a TV that tells of its field empties this one when its own closes, or says what it
        // holds next; for any other the TV keeps its text and only the phone's field empties
        if (tvField != null) return;
        setTypeText("");
        typed.clear();
    }

    private void setTypeText(String t) {
        typeClearing = true;
        typeEdit.setText(t);
        typeEdit.setSelection(t.length());
        typeClearing = false;
        if (!t.isEmpty()) return;
        own.clear();
        ownLine = typeEnter = false;
        syncTypeSays();
    }

    /** The TV's own text field, as the paired remote hears of it: what is typed on the TV (with
     *  its remote, its keyboard, another phone or computer) shows in the phone's field, and can be
     *  deleted and gone on from there. A password the TV sends as text is shown like any other;
     *  dots sent in its place are not taken. */
    private TvField tvField;
    private String tvSaid;
    private final Runnable typeAdopt = this::adoptTvText;

    @Override public void onField(TvField f) {
        runOnUiThread(() -> {
            own.field(f != null);
            if (typeEdit == null) return;
            main.post(this::syncType);                              // a password's field: dots
            if (f == null) {
                boolean was = tvField != null;
                tvField = null;
                tvSaid = null;
                main.removeCallbacks(typeAdopt);
                if (was && !voice) { setTypeText(""); typed.clear(); }
                return;
            }
            tvField = f;
            syncTypeSays();
            if (ownLine && (f.password || f.masked())) setTypeText("");      // a search isn't a password
            if (f.masked()) { tvSaid = null; return; }
            tvSaid = f.value;
            if (!ownLine) { adoptTvText(); return; }
            main.removeCallbacks(typeAdopt);                         // once the last letter is in it, too
            main.postDelayed(typeAdopt, Math.max(50, TypedText.QUIET - (SystemClock.elapsedRealtime() - ownAt)));
        });
    }

    /** Only once nothing typed here is still on its way: a late answer to an earlier letter must
     *  not take the later ones out of the field. */
    private void adoptTvText() {
        main.removeCallbacks(typeAdopt);
        final String h = host, said = tvSaid;
        if (h == null || said == null || tvField == null || typeEdit == null || voice || own.late()) return;
        if (typeWaits || !typed.settled(SystemClock.elapsedRealtime())) { main.postDelayed(typeAdopt, TypedText.QUIET + 50); return; }
        if (ownLine) {                                               // typed before the TV told of its field: the rest of it goes there now
            String line = TypedText.line(typeEdit.getText()), all = own.joins() && !line.isEmpty() ? OwnTyping.join(said, line, own.live()) : said;
            setTypeText("");
            setTypeText(all);
            typed.tv(h, said);
            liveType(all, false);
            return;
        }
        if (!said.equals(typeEdit.getText().toString())) setTypeText(said);
        typed.tv(h, said);
    }

    /** The phone's field changed: the TV follows, letter by letter; `enter`: and its Enter after them. */
    private void liveType(CharSequence now, boolean enter) {
        final String h = host;
        if (h == null) return;
        if (!enter) {
            int m = ownTurn(false);
            if (m == OwnTyping.LATE) {
                if (now.length() == 0) { setTypeText(""); typed.clear(); }       // taken out here: a new line
                syncTypeSays();
                return;
            }
            if (m == OwnTyping.WAIT) { typeWaits = true; main.postDelayed(typeFlush, 100); syncTypeSays(); return; }
            syncTypeSays();
            if (m == OwnTyping.OWN) {
                ownLine = true;
                own.type(TypedText.line(now));
                syncTypeSays();
                return;
            }
            if (ownLine && tvField != null) return;                  // adoptTvText puts the two together
            ownLine = false;
        }
        boolean changed = typed.change(h, TypedText.line(now), SystemClock.elapsedRealtime());
        if (!changed && !enter) return;
        if (!sendTyped(h, changed ? typed.edit(enter) : typed.enter(), false) && changed) typed.undo();
    }

    /** A text of its own (speech, a key with a text). */
    private void typeOnTv(String t) {
        final String h = host;
        if (h != null && !t.isEmpty() && typeEdit != null && ownMode() != OwnTyping.ORDINARY) {      // it may take only a part: the line shows here
            setTypeText(typeEdit.getText() + t);
            liveType(typeEdit.getText(), false);
            return;
        }
        if (h != null && !t.isEmpty()) sendTyped(h, TypedText.Edit.all(TypedText.line(t)), true);
    }

    private final ShellTyping shell = new ShellTyping();
    private final ExecutorService shellIo = Atv.serial("adb-type");
    private boolean typeTold;

    /** False: this TV can't be given these letters now (said once a line), and nothing went.
     *  `whole`: a text by itself, not a part of a line. */
    private boolean sendTyped(final String h, TypedText.Edit e, boolean whole) {
        int last = shell.busy() ? TypedText.SHELL : typed.way == TypedText.SHELL ? TypedText.NONE : typed.way;
        int way = TypedText.way(last, e.add, fast.ready(h), own() != null || atv.paired(h) || !adbDrives(), shell.busy() || adbDrives());
        if (way == TypedText.NONE) {
            if (!typeTold) showError(L.t("По ADB печатаются только латиница и цифры. Свяжите пульт, чтобы вводить любой текст."));
            typeTold = !whole;
            return false;
        }
        typeTold = false;
        if (!whole) typed.way = way;
        if (way == TypedText.FAST) fast.type(h, e);
        else if (way == TypedText.REMOTE) { if (whole) atv.text(h, e.add); else atv.type(h, e, ownNever() ? SystemClock.elapsedRealtime() : own.since()); }
        else if (shell.put(h, e)) shellIo.execute(() -> {
            for (String c; (c = shell.take(h)) != null; )
                try { sh(h, c); }
                catch (Exception x) {                               // not again: a part of it may be there
                    shell.drop();
                    main.post(() -> { if (h.equals(host)) { typeLost(); showError(L.t("Нет соединения с ТВ")); } });
                }
        });
        return true;
    }

    /** The link broke, or this screen goes: what was typed and hasn't left is dropped, and the field
     *  empties, or the next letter would send the old ones again. What is on the TV stays there. */
    private void typeLost() {
        main.removeCallbacks(typeFlush);
        typeWaits = false;
        atv.typeDrop();
        shell.drop();
        boolean stays = own.broke();                                 // a line that waits for Enter
        typeEnter = false;
        if (typeEdit != null && !voice && typeEdit.length() > 0 && !stays) setTypeText("");
        typed.clear();
        typeTold = false;
    }

    @Override public void onTypeLost() { if (!demo) runOnUiThread(this::typeLost); }

    /** Another key of the remote after typing: the letters go first; then the line is over, unless the
     *  TV itself tells what its field holds (the key may have left the field). */
    private void typeKey(int code) {
        if (typeEdit == null || voice || code == Atv.VOL_UP || code == Atv.VOL_DOWN || code == Atv.MUTE) return;
        typeDone();
    }

    private void typeDone() {
        if (typeWaits) { main.removeCallbacks(typeFlush); typeFlush.run(); }
        own.reset();
        if (tvField != null || typeEdit.length() == 0 || typeWaits || own.late() || ownLine && (own.held() || own.busy())) return;
        setTypeText("");
        typed.clear();
        typeTold = false;
    }

    /** Escape on a keyboard ends the typing, not the screen. */
    private boolean typeEscape(int code, KeyEvent e) {
        if (code != KeyEvent.KEYCODE_ESCAPE) return false;
        if (e.getAction() == KeyEvent.ACTION_UP) typeLeave();
        return true;
    }

    /** The end of typing: Escape, Back, the key beside the field, the keyboard put away. */
    private void typeLeave() {
        android.view.inputmethod.InputMethodManager imm = getSystemService(android.view.inputmethod.InputMethodManager.class);
        if (imm != null) imm.hideSoftInputFromWindow(typeEdit.getWindowToken(), 0);
        // off the field, and not onto a key of the remote: Space or Enter would press it
        int inside = scroll.getDescendantFocusability();
        scroll.setDescendantFocusability(android.view.ViewGroup.FOCUS_BLOCK_DESCENDANTS);
        typeEdit.clearFocus();
        scroll.setFocusableInTouchMode(true);
        scroll.requestFocus();
        scroll.setDescendantFocusability(inside);
        if (typeEdit.hasFocus()) typeDone();
    }

    private TypeBox typeBox;
    private View typeOff;                                           // beside the field while one types, in the microphone's place
    private boolean typeKeys;                                       // the phone's keyboard is up for it

    /** The field got or lost the focus. */
    private void typeFocus(boolean on) {
        if (!on) typeKeys = false;
        typeBox.typing(on);
        typeOff.setVisibility(on ? View.VISIBLE : View.GONE);
        micKey.setVisibility(on ? View.GONE : View.VISIBLE);
        backWhileEditing(on || editLayout || editTiles);
        syncType();
        syncTypeSays();
    }

    /** Whose field it is and what that TV takes, before the first letter. */
    private void syncType() {
        if (typeBox == null) return;
        final String h = host;
        TvLink k = own();
        int kind = demo || h == null ? TypeBox.ANY : k != null ? k.takesText() ? TypeBox.ANY : TypeBox.NONE
                : atv.paired(h) || !adbDrives() ? TypeBox.ANY : TypeBox.LATIN;
        typeBox.target(kind, h == null ? "" : deviceName(h));
        boolean secret = tvField != null && tvField.password, on = typeEdit.hasFocus() || secret;
        if (kind == TypeBox.NONE && typeEdit.hasFocus()) typeLeave();
        typeBox.secret(secret);
        if (on != covered || secret != coveredAll) TypeBox.cover(this, covered = on, coveredAll = secret);
    }

    private boolean covered, coveredAll;

    // ================================================================ callbacks (background threads)

    @Override public void onStatus(Cast.Status s) {
        final Cast.Status c = s == null ? null : s.copy();
        runOnUiThread(() -> { st = c; sync(); });
    }

    @Override public void onError(String message) {
        if (demo) return;                                           // the demo TV has no network
        runOnUiThread(() -> {
            String m = human(message);
            if (adbOk() && !Boolean.FALSE.equals(reachable) && linkDown(m)) {   // ADB still drives the TV
                Diag.log("tv", "remote link: " + m + " (ADB works)");
                return;
            }
            showError(precise(m));
        });
    }

    /** The remote's own reconnect was refused (no key pressed): shown, but not over a real error. */
    @Override public void onTrouble(String message) {
        if (demo) return;
        runOnUiThread(() -> showBgError(precise(human(message))));
    }

    private static boolean linkDown(String m) {
        return L.t("ТВ не отвечает. Он включён и в той же сети?").equals(m)
                || L.t("ТВ не отвечает.").equals(m);
    }

    /** A socket's own words ("connection closed", "Connection reset", "timeout") say nothing to a
     *  person: the TV dropped the link, and FlingPort connects again by itself. */
    private static String human(String m) {
        if (m == null) return null;
        String l = m.toLowerCase(Locale.ROOT);
        if (l.equals("connection closed") || l.contains("connection reset") || l.contains("broken pipe")
                || l.contains("socket closed") || l.equals("eof")) return L.t("Связь с ТВ прервалась — подключаюсь снова.");
        if (l.contains("timed out") || l.contains("timeout")) return L.t("ТВ не ответил вовремя — подключаюсь снова.");
        if (l.contains("refused")) return L.t("ТВ не принял подключение. Он включён?");
        return m;
    }

    /** Why the TV can't be reached, as far as the phone can tell. */
    private String offlineCause() { return precise(L.t("ТВ не отвечает.")); }

    /** "Couldn't reach the TV" → the actual cause, when the phone can tell. */
    private String precise(String m) {
        if (m == null || host == null) return m;
        if (!m.equals(L.t("ТВ не отвечает. Он включён и в той же сети?"))
                && !m.equals(L.t("ТВ не отвечает."))) return m;
        if (Boolean.TRUE.equals(reachable)) return m;               // the TV answers: the network isn't the cause
        if (Tailnet.isTailnetHost(host)) return L.f("ТВ не отвечает через %s.", Tailnet.name(host));
        String why = Lan.why(host);
        return why != null ? why : m;
    }

    /** The remote or Cast couldn't (re)connect on its own: check the TV at once, the status line shows it. */
    @Override public void onOffline(String message) { Diag.log("tv", "offline: " + message); runOnUiThread(() -> {
        // a check under way answers this too: the remote gives up every few seconds, and each new check
        // would drop the one before it, so a TV that is off would not be shown as off
        if (!resumed || probeMiss.asking(SystemClock.elapsedRealtime())) return;
        main.removeCallbacks(probe);
        main.post(probe);
    }); }

    @Override public void onSent(int code) { RemoteWidget.sent(this, code); }

    @Override public void onPower(Boolean on) { runOnUiThread(() -> { RemoteWidget.learn(this, host, null, on, null); tvOn = on; sync(); CastService.tvApp = tvApp; }); }

    @Override public void onApp(String pkg) {
        runOnUiThread(() -> {
            tvApp = pkg;
            if (own.app(pkg, true) && ownLine && typeEdit != null && !voice) setTypeText("");      // what went to the app before
            syncTypeSays();
            RemoteWidget.learn(this, host, null, null, pkg);
            sawApp(pkg);
            sync();
            CastService.tvApp = tvApp;
            if ("ok".equals(Adb.lastState) && helperAllowed()) TvIcons.learn(this, adb, host, pkg, () -> main.post(this::sync));   // its real name
        });
    }

    @Override public void onPairing(String state, String message) {
        Diag.log("pair", state + (message == null || message.isEmpty() ? "" : ": " + message));
        runOnUiThread(() -> {
            pairState = state;
            pairMsg = message == null ? "" : message;
            if (pairMsg.equals(KeyVault.Unavailable.message())) showError(pairMsg);   // with its repair (fixFor)
            if (state.equals("idle") && paired()) { pinEdit.setText(""); hideNotice.run(); }
            if (state.equals("pin") && !pairMsg.isEmpty() && pinEdit != null) { pinEdit.requestFocus(); pinEdit.selectAll(); }   // a wrong code: typed over at once
            sync();
        });
    }

    @Override public void onDevices(List<Discovery.Device> list) {
        main.post(() -> { lastFound = new ArrayList<>(list); relist(); });
    }

    private final ExecutorService lists = Atv.serial("tv-list");
    private boolean relisting;

    /** What the search found changed: the list is put together again, once for all that comes in 250 ms. Any thread. */
    private void relist() {
        main.post(() -> {
            if (relisting) return;
            relisting = true;
            main.postDelayed(this::readLists, 250);
        });
    }

    /** The saved lists are read off the main thread; the screen is redrawn only when the list is another one. */
    private void readLists() {
        final String saved = savedTvs();
        lists.execute(() -> {
            final List<Discovery.Device> known = links.known(), manual = manualDevices();
            final org.json.JSONObject names = names();
            final java.util.Map<String, String> ids = links.ids();
            main.post(() -> {
                if (!saved.equals(savedTvs())) { readLists(); return; }     // changed here meanwhile
                relisting = false;
                List<Discovery.Device> was = devices;
                devices = merge(lastFound, known, manual, names);          // discovered TVs + the ones the user added by IP
                followSelected(lastFound);
                final java.util.Map<String, String> moves = linkIds == null ? new java.util.HashMap<>() : TvBook.moves(linkIds, ids);
                linkIds = ids;
                for (String[] m : TvBook.steps(moves)) moveSaved(m[0], m[1]);     // every TV's widgets, name and timer, not the chosen one's only
                followLink(ids, moves);
                if (learnTilesTv()) buildApps();
                boolean same = was.size() == devices.size();
                for (int i = 0; same && i < was.size(); i++) same = Discovery.same(was.get(i), devices.get(i));
                if (same) return;
                DevicePicker.changed();
                for (Discovery.Device d : devices) if (d.host.equals(host)) devName = displayName(d);   // refresh shown name
                sync();
            });
        });
    }

    private java.util.Map<String, String> linkIds;                   // where each TV with its own remote was when last read

    private String savedTvs() { return prefs.getString("manual", "[]") + "\n" + prefs.getString(NAMES, "{}") + "\n" + forgotten; }

    /** TVs taken off the list in this run: a list read before that is read again. */
    private int forgotten;

    /** TV screenshot over ADB → Pictures/Fling, then shown full-screen. */
    private void tvScreenshot() {
        final String h = host;
        if (h == null) { showError(L.t("Устройство не выбрано")); return; }
        if (noAdbHere()) return;
        say(L.t("Делаю снимок экрана…"));
        bg(() -> {
            try {
                byte[] png = adb.shellBytes(h, "exec:screencap -p");
                if (png.length < 8 || (png[0] & 0xFF) != 0x89 || png[1] != 'P') throw new java.io.IOException("no image");
                android.graphics.Bitmap bmp = android.graphics.BitmapFactory.decodeByteArray(png, 0, png.length);
                android.graphics.Bitmap small = android.graphics.Bitmap.createScaledBitmap(bmp, 48, 27, true);
                int max = 0;
                for (int x = 0; x < 48; x++) for (int y = 0; y < 27; y++) {
                    int c = small.getPixel(x, y);
                    max = Math.max(max, Math.max(android.graphics.Color.red(c), Math.max(android.graphics.Color.green(c), android.graphics.Color.blue(c))));
                }
                final boolean black = max < 8;
                // shown first; saved only on "Save" (back / a tap outside just closes it)
                main.post(() -> {
                    if (isFinishing() || isDestroyed()) return;   // Back pressed during the capture
                    android.widget.ImageView iv = new android.widget.ImageView(this);
                    iv.setImageBitmap(bmp);
                    iv.setAdjustViewBounds(true);
                    iv.setClipToOutline(true);                     // the picture's corners follow the card's
                    iv.setOutlineProvider(new android.view.ViewOutlineProvider() {
                        @Override public void getOutline(View v, android.graphics.Outline o) {
                            o.setRoundRect(0, 0, v.getWidth(), v.getHeight(), ui.dp(12));
                        }
                    });
                    ui.ask(this, L.t("Снимок экрана"),
                            black ? L.t("Снимок чёрный: это видео защищено.") : null,
                            iv, new String[]{L.t("Сохранить")}, new Runnable[]{() -> saveScreenshot(png)});
                    hideNotice.run();
                });
            } catch (Exception e) {
                String st = Adb.lastState;
                main.post(() -> {
                    if ("unauthorized".equals(st) || "closed".equals(st)) needAdb(L.t("Для снимка нужна отладка на ТВ."));
                    else showError(L.t("Снимок экрана не получился: ") + e.getMessage(), fix(L.t("Повторить"), this::tvScreenshot));
                });
            }
        });
    }

    /** The TV screenshot into the phone's own screenshots folder — where its own screenshots
     *  go: DCIM/Screenshots on Samsung, Pictures/Screenshots elsewhere. */
    private void saveScreenshot(byte[] png) {
        bg(() -> {
            String dir = new java.io.File(android.os.Environment.getExternalStoragePublicDirectory(
                    android.os.Environment.DIRECTORY_DCIM), "Screenshots").isDirectory()
                    ? "DCIM/Screenshots" : "Pictures/Screenshots";
            android.content.ContentValues cv = new android.content.ContentValues();
            cv.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME,
                    new java.text.SimpleDateFormat("'Screenshot_'yyyyMMdd-HHmmss'_TV.png'", java.util.Locale.US).format(new java.util.Date()));
            cv.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/png");
            if (Build.VERSION.SDK_INT >= 29) cv.put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, dir);
            boolean ok = false;
            try {
                android.net.Uri uri = getContentResolver().insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv);
                if (uri != null) try (java.io.OutputStream o = getContentResolver().openOutputStream(uri)) { o.write(png); ok = true; }
            } catch (Exception ignored) {}   // Android 8–9 without the storage permission
            final boolean saved = ok;
            main.post(() -> { if (saved) say(L.t("Снимок сохранён в «Скриншоты»")); else showError(L.t("Не удалось сохранить снимок")); });
        });
    }

    // ---------------------------------------------------------------- messages
    // One line at the bottom of the screen, over the content and above the navigation bar, so it
    // is seen wherever the page is scrolled: say() for progress and confirmations (neutral, short),
    // showError() for a failed action (red, stays longer). Tap to dismiss. The TV being off or away
    // is not a message: the status line under the title shows it (onOffline).

    private void say(String m) { notice(m, false, null, false); }

    private void showError(String m) { showError(m, fixFor(m)); }

    /** The phone's files on their way to the TV (CastService): its errors on this screen's bar. */
    private final java.util.function.Consumer<String> castSays = this::showError;

    /** An error with its repair: the bar's buttons {label, action, label, action…}; null: none. */
    private void showError(String m, Object[] fix) {
        if (m == null || demo) { hideNotice.run(); return; }        // the demo TV: no network, no errors
        if (DevicePicker.error(m)) return;                // the chooser is open: say it there
        notice(m, true, fix, false);
    }

    /** Not from a tap (a link that dropped by itself): never over an error the person caused. */
    private void showBgError(String m) { showBgError(m, fixFor(m)); }

    private void showBgError(String m, Object[] fix) {
        if (m == null || demo) return;
        if (userErrorUp()) { Diag.log("ui", "background error kept quiet: " + m); return; }
        notice(m, true, fix, true);
    }

    private static Object[] fix(String label, Runnable r) { return new Object[]{label, r}; }
    private static Object[] fix(String l1, Runnable r1, String l2, Runnable r2) { return new Object[]{l1, r1, l2, r2}; }

    /** Errors about the link to the TV: "Переподключить" repairs them, and a link that is up again hides them. */
    private static final String[] LINK_ERRORS = {
            "Нет соединения с ТВ", "ТВ не отвечает.", "ТВ не отвечает. Он включён и в той же сети?",
            "Связь с ТВ прервалась — подключаюсь снова.", "ТВ не ответил вовремя — подключаюсь снова.",
            "ТВ не принял подключение. Он включён?", "Соединение с ТВ потеряно.", "ТВ не отвечает", "ТВ не отвечает: выключен или спит.",
            "ТВ не принимает пульт."};

    private static boolean linkError(String m) {
        if (m == null) return false;
        for (String x : LINK_ERRORS) if (L.t(x).equals(m)) return true;
        for (Tailnet.Net n : Tailnet.Net.values()) if (L.f("ТВ не отвечает через %s.", n.title).equals(m)) return true;
        return false;
    }

    /** The repair for an error, by its words: the bar's button. null: there is nothing to press. */
    private Object[] fixFor(String m) {
        if (m == null) return null;
        if (m.equals(L.t("Устройство не выбрано")) || m.equals(L.t("Телевизор ещё не найден.")))
            return fix(L.t("Выбрать"), this::openPicker);
        if (m.equals(KeyVault.Unavailable.message())) return fix(L.t("Исправить"), () -> KeysActivity.open(this));
        if (host == null || demo) return null;
        if (m.equals(L.t("ТВ не принимает пульт.")))
            return fix(L.t("Повторить"), this::reconnect, L.t("Связать заново"), this::pairAgain);
        if (m.equals(L.t("ТВ забыл этот телефон.")))
            return fix(L.t("Связать заново"), this::pairAgain);
        if (m.equals(L.t(Lan.NO_WIFI)) || m.equals(L.t(Lan.OTHER_NETWORK)))
            return fix("Wi‑Fi", this::openWifi);
        if (m.equals(L.t(Lan.TV_OFF)) || host != null && m.equals(L.f("ТВ не отвечает через %s.", Tailnet.name(host))))
            return fix(L.t("Повторить"), this::reconnect, L.t("Проверить связь"), this::showCheck);
        if (m.equals(L.t(Lan.VPN_OR_OFF)))
            return fix(L.t("Проверить связь"), this::showCheck, "VPN", this::openVpn);
        if (linkError(m)) return fix(L.t("Переподключить"), this::reconnect);
        return null;
    }

    /** "Переподключить": the remote and Cast again from the start, the TV checked at once. */
    private void reconnect() {
        if (host == null) { openPicker(); return; }
        if (ir.handles(host)) return;
        TvLink k = own();
        if (k != null && !samState.equals("ready")) { samState = ""; k.ask(host); }      // also when its last try is a moment old
        else atv.reconnect(host);
        if (links.of(host) == null) cast.connect(host);
        adbNext = 0; pollAdb();
        probeDelay = PROBE_MIN; main.removeCallbacks(probe); main.post(probe);
        connectingSince = SystemClock.elapsedRealtime();            // the button comes back only after 5 s more
        sync();
    }

    /** "Связать заново": a new code on the TV, typed here; the old pairing counts until it works. */
    private void pairAgain() {
        if (host == null) { openPicker(); return; }
        TvLink k = own();
        if (k != null) { samState = ""; k.ask(host); sync(); return; }
        atv.startPairing(host);
        if (scroll != null && tvCard != null) scroll.post(() -> Motion.scrollTo(scroll, Math.max(0, tvCard.getTop() - ui.dp(12))));
    }

    /** The phone's Wi‑Fi: the quick panel (Android 10+), else the Wi‑Fi settings. */
    private void openWifi() {
        try {
            startActivity(new Intent(Build.VERSION.SDK_INT >= 29 ? android.provider.Settings.Panel.ACTION_WIFI : android.provider.Settings.ACTION_WIFI_SETTINGS));
        } catch (Exception e) {
            try { startActivity(new Intent(android.provider.Settings.ACTION_WIFI_SETTINGS)); } catch (Exception ignored) {}
        }
    }

    /** Android's list of VPNs: from there to the settings of the one that is on. */
    private void openVpn() {
        try { startActivity(new Intent(android.provider.Settings.ACTION_VPN_SETTINGS)); } catch (Exception ignored) {}
    }

    /** The repair when debugging is missing: ask the TV again, right here. Only when debugging is
     *  off in the TV's own menus (nothing to ask) also the way there, First steps at that step. */
    private Object[] adbFix() {
        String st = Adb.lastState;
        Runnable ask = () -> askTvAccess(null);
        if ("closed".equals(st) || "unpaired".equals(st))
            return fix(L.t("Спросить"), ask, L.t("Как включить"), () -> { if (setupDlg == null) showSetup(SETUP_ADB); });
        return fix(L.t("Спросить"), ask);
    }

    /** A feature needs debugging: ask the TV for it at once (the bar counts down), unless it is
     *  off in the TV's menus — then the error with its buttons. */
    private void needAdb(String why) {
        String st = Adb.lastState;
        if (host == null) { showError(L.t("Устройство не выбрано")); return; }
        if ("closed".equals(st) || "unpaired".equals(st)) showError(why, adbFix());
        else askTvAccess(why);
    }

    private static final long ASK_MS = 90_000;                      // as long as Adb waits for the answer
    private long askUntil;
    private String askWhy;
    private boolean askSawPrompt, adbAutoAsked;

    /** "Allow debugging?" on the TV now; the bar says so with a countdown, and offers the same
     *  button again if nobody answered or it was refused. */
    private void askTvAccess(String why) {
        final String h = host;
        if (h == null || demo) return;
        askWhy = why;
        askUntil = SystemClock.elapsedRealtime() + ASK_MS;
        askSawPrompt = false;
        adb.promptNow(h);
        Adb.lastState = "?";
        adbNext = 0; pollAdb();
        main.removeCallbacks(askTick);
        notice(askLine(ASK_MS), false, fix(L.t("Спросить ещё раз"), () -> askTvAccess(why)), false);
        main.postDelayed(askTick, 1000);
    }

    private String askLine(long left) {
        long sec = Math.max(0, left / 1000);
        String l = L.t("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить».")
                + String.format(Locale.ROOT, "  %d:%02d", sec / 60, sec % 60);
        return askWhy == null ? l : askWhy + "\n" + l;
    }

    private final Runnable askTick = new Runnable() {
        @Override public void run() {
            if (destroyed || askUntil == 0) return;
            long left = askUntil - SystemClock.elapsedRealtime();
            String st = Adb.lastState;
            if ("asking".equals(st)) askSawPrompt = true;
            if (adbOk()) {
                askUntil = 0;
                say(L.t("Отладка разрешена."));
                sync();
                return;
            }
            boolean refused = "unauthorized".equals(st) && !adbBusy           // answered "no", or the window closed
                    && (askSawPrompt || ASK_MS - left > 5000);
            if (left <= 0 || refused || "closed".equals(st) || "unpaired".equals(st)) {
                askUntil = 0;
                showError("closed".equals(st) || "unpaired".equals(st) ? L.t("Отладка на ТВ выключена.")
                        : L.t("ТВ не ответил на запрос отладки."), adbFix());
                return;
            }
            if (!adbBusy && !askSawPrompt) { adbNext = 0; pollAdb(); }   // until the TV shows it; then one poll waits for the answer
            if (noticeBar != null && noticeBar.getVisibility() == View.VISIBLE) {
                notice.setText(askLine(left));
                main.removeCallbacks(hideNotice);
                main.postDelayed(hideNotice, left + 1500);
            }
            main.postDelayed(this, 1000);
        }
    };

    /** The microphone: asked again, or (refused for good) the app's page in the phone's settings. */
    private Object[] micFix() {
        boolean again = shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO);
        return fix(L.t("Разрешить"), () -> {
            if (again) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC); return; }
            try {
                startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            } catch (Exception ignored) {}
        });
    }

    private String lastNotice;
    private long lastNoticeAt;
    /** The bar shows an error from the person's own action (until it hides). */
    private boolean noticeUser;

    private boolean userErrorUp() { return noticeUser && noticeBar != null && noticeBar.getVisibility() == View.VISIBLE; }

    private void notice(String m, boolean err, Object[] acts, boolean bg) {
        // the same words again and again (a TV that keeps dropping the link): once in 15 s
        long now = SystemClock.elapsedRealtime();
        if (err && m != null && m.equals(lastNotice) && now - lastNoticeAt < 15000
                && noticeBar != null && noticeBar.getVisibility() == View.VISIBLE) return;
        if (m != null && !m.isEmpty()) Diag.log("ui", (err ? "error: " : "say: ") + m);
        if (m != null) { lastNotice = m; lastNoticeAt = now; }
        if (notice == null || destroyed || m == null || m.isEmpty()) return;
        main.removeCallbacks(hideNotice);
        noticeUser = err && !bg;
        notice.setText(m);
        // a snackbar that stands out on any page: an error in the theme's error container with
        // "!", anything else the inverse of the theme (dark on a light page, light on a dark one)
        int bgc = err ? (ui.dark ? 0xFF8C1D18 : 0xFFF9DEDC) : (ui.dark ? 0xFFE6E1E5 : 0xFF2F3036);
        int fgc = err ? (ui.dark ? 0xFFF9DEDC : 0xFF410E0B) : (ui.dark ? 0xFF1C1B1F : 0xFFF4F3F8);
        noticeBar.setBackground(ui.round(bgc, 14));
        notice.setTextColor(fgc);
        notice.setTypeface(android.graphics.Typeface.create(android.graphics.Typeface.DEFAULT, err ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL));
        notice.setCompoundDrawablesRelativeWithIntrinsicBounds(err ? alertBadge(fgc, bgc) : null, null, null, null);
        notice.setContentDescription((err ? L.t("Ошибка") + ": " : "") + m);
        // the repair, on the right: a tap hides the bar and does it
        noticeActs.removeAllViews();
        int n = acts == null ? 0 : acts.length / 2;
        for (int i = 0; i < n; i++) {
            final Runnable r = (Runnable) acts[2 * i + 1];
            TextView b = ui.text((String) acts[2 * i], 14, err ? fgc : Ui.inkOn(ui.accent, Ui.blend(bgc, fgc, 0.14f)), true);
            b.setAllCaps(false);
            b.setGravity(Gravity.CENTER);
            b.setMinHeight(ui.dp(48));
            b.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6));
            b.setBackground(ui.rippleRound(Ui.alpha(fgc, 0.14f), 10));
            b.setOnClickListener(v -> { main.removeCallbacks(hideNotice); hideNotice.run(); r.run(); });
            noticeActs.addView(b, ui.margins(Ui.lp(-2, -2), i == 0 ? 6 : 4, 0, 0, 0));
        }
        noticeActs.setVisibility(n > 0 ? View.VISIBLE : View.GONE);
        if (noticeBar.getVisibility() != View.VISIBLE) {
            noticeBar.setVisibility(View.VISIBLE);
            noticeBar.setAlpha(0f);
            noticeBar.setTranslationY(ui.dp(24));
        }
        Motion.of(noticeBar).alpha(1f).translationY(0).ms(180).start();
        notice.announceForAccessibility(notice.getContentDescription());
        // long enough to read: errors longer than confirmations, longer still with a repair to press
        long ms = n > 0 ? 12000 : Math.min(12000, (err ? 5000 : 2500) + 45L * m.length());
        main.postDelayed(hideNotice, ms);
    }

    /** A progress line with a button ("Подключаюсь…" [Переподключить]). */
    private void say(String m, String label, Runnable r) { notice(m, false, fix(label, r), false); }

    /** A round "!" for an error snackbar: the snackbar's text colour, the mark cut in its colour. */
    private android.graphics.drawable.Drawable alertBadge(int ring, int mark) {
        int s = ui.dp(22);
        android.graphics.Bitmap bm = android.graphics.Bitmap.createBitmap(s, s, android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas c = new android.graphics.Canvas(bm);
        android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        p.setColor(ring);
        c.drawCircle(s / 2f, s / 2f, s / 2f, p);
        p.setColor(mark);
        p.setTextAlign(android.graphics.Paint.Align.CENTER);
        p.setTextSize(s * 0.72f);
        p.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        c.drawText("!", s / 2f, s / 2f - (p.descent() + p.ascent()) / 2, p);
        android.graphics.drawable.BitmapDrawable d = new android.graphics.drawable.BitmapDrawable(getResources(), bm);
        d.setBounds(0, 0, s, s);
        return d;
    }

    private final Runnable hideNotice = () -> {
        noticeUser = false;
        if (noticeBar == null || noticeBar.getVisibility() != View.VISIBLE) return;
        Motion.of(noticeBar).alpha(0f).translationY(ui.dp(24)).ms(160)
                .end(() -> noticeBar.setVisibility(View.GONE)).start();
    };

    // ================================================================ intents / links

    private static final Pattern URL_RE = Pattern.compile("https?://\\S+", Pattern.CASE_INSENSITIVE);

    private void handleIntent(Intent i) {
        if (i == null) return;
        if (updater != null && updater.fromIntent(i)) return;        // the "new version" notification
        if (i.getBooleanExtra("howto_adb", false)) {                   // from "Apps on the TV", debugging is off
            i.removeExtra("howto_adb");
            if (setupDlg == null) showSetup(SETUP_ADB);
            return;
        }
        if (i.getBooleanExtra("check_link", false)) {                  // from there too: the TV doesn't answer
            i.removeExtra("check_link");
            main.postDelayed(this::showCheck, 300);                    // once it is on the screen again
            return;
        }
        ArrayList<Uri> files = sharedFiles(i);
        if (files != null) {
            i.setAction(Intent.ACTION_MAIN);   // don't recast on rotation
            castLocal(files, i.getType());
            return;
        }
        String text = null, subject = null;
        if (Intent.ACTION_SEND.equals(i.getAction())) {
            text = i.getStringExtra(Intent.EXTRA_TEXT);
            subject = i.getStringExtra(Intent.EXTRA_SUBJECT);
        } else if (Intent.ACTION_VIEW.equals(i.getAction()) && i.getData() != null) {
            text = i.getDataString();
        }
        if (text == null) {                // a document, or files FlingPort may not read: say so, not nothing
            if (Intent.ACTION_SEND.equals(i.getAction()) || Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())) {
                i.setAction(Intent.ACTION_MAIN);
                showError(L.t("На ТВ уходят только видео, музыка и фото."));
            }
            return;
        }
        String url = extractUrl(text);
        if (url == null) { showError(L.t("В отправленном нет ссылки.")); return; }
        setLink(url, subject);
        i.setAction(Intent.ACTION_MAIN);   // don't recast on rotation
        castLink(url, linkTitle);
    }

    /** Photos, videos or music handed to FlingPort (Share, Share several, Open with); null for links and text. */
    @SuppressWarnings("deprecation")
    private static ArrayList<Uri> sharedFiles(Intent i) {
        String a = i.getAction(), type = i.getType();
        if (type != null && type.startsWith("text/")) return null;
        ArrayList<Uri> out = new ArrayList<>();
        if (Intent.ACTION_SEND.equals(a)) {
            Uri u = i.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u != null) out.add(u);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(a)) {
            ArrayList<Uri> l = i.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (l != null) for (Uri u : l) if (u != null) out.add(u);
        } else if (Intent.ACTION_VIEW.equals(a) && i.getData() != null && "content".equals(i.getData().getScheme())) {
            out.add(i.getData());
        }
        if (out.isEmpty() && i.getClipData() != null && (Intent.ACTION_SEND.equals(a) || Intent.ACTION_SEND_MULTIPLE.equals(a)))
            for (int k = 0; k < i.getClipData().getItemCount(); k++) {
                Uri u = i.getClipData().getItemAt(k).getUri();
                if (u != null) out.add(u);
            }
        // Another app's content only: a file:// URI or one of FlingPort's own provider would be read
        // with FlingPort's rights (its private files, the reports) and served to the network.
        out.removeIf(u -> !"content".equals(u.getScheme()) || u.getAuthority() == null
                || u.getAuthority().equals(BuildConfig.APPLICATION_ID + ".files"));
        return out.isEmpty() ? null : out;
    }

    /** Something to send and no TV chosen: the list opens, and the choice sends it (selectHost). On the
     *  first start the welcome and First steps open the list themselves. */
    private void askTv() {
        say(L.t("Выберите ТВ"));
        main.post(() -> {                                              // from onCreate: the window isn't up yet
            if (host != null || isFinishing() || destroyed || welcomeShowing || setupDlg != null
                    || !prefs.getBoolean("setup_shown", false)) return;
            openPicker();
        });
    }

    /** Phone files to CastService, which serves them over Wi-Fi and plays them on the TV, in order. */
    private void castLocal(ArrayList<Uri> uris, String type) {
        if (host == null) { pendingLocal = uris; pendingLocalType = type; askTv(); return; }
        pendingLocal = null;
        if (ir.handles(host)) { say(L.t("По ИК трансляции нет")); return; }
        if (TvCaps.NO.equals(cap(TvCaps.CAST))) { capOk(TvCaps.CAST); return; }
        askNotifications();
        Intent s = new Intent(this, CastService.class).setAction(CastService.ACTION_LOCAL)
                .putExtra(CastService.EXTRA_HOST, host)
                .putExtra(CastService.EXTRA_TYPE, type)
                .putParcelableArrayListExtra(CastService.EXTRA_URIS, uris);
        // pass on the read access the sharing app gave us, so the service can read the files after we close
        ClipData cd = ClipData.newRawUri("", uris.get(0));
        for (int k = 1; k < uris.size(); k++) cd.addItem(new ClipData.Item(uris.get(k)));
        s.setClipData(cd);
        s.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startForegroundService(s);
            CastService.dismissed = null;
            // a Samsung (DLNA) or LG plays phone files itself, one at a time
            toast(uris.size() == 1 ? L.t("Отправляю на ТВ…") : own() != null ? L.t("На этот ТВ уходит только первый файл") : L.f("Отправляю файлы на ТВ (%d)…", uris.size()));
        } catch (Exception e) { showError(L.t("Не удалось открыть файл.")); }
    }

    private void pickFiles() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*")
                .putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"video/*", "audio/*", "image/*"})
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try { startActivityForResult(i, REQ_FILES); } catch (Exception e) { showError(L.t("На телефоне нет приложения для выбора файлов.")); }
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (!blocked && req == REQ_SPEAKER) {
            speakerPending();
            prefs.edit().remove("speaker_ask_host").remove("speaker_ask_game").apply();
            if (res != RESULT_OK || data == null || speakerHost == null) { toast(L.t("Звук остался на телефоне")); return; }
            try {
                SpeakerService.start(this, speakerHost, speakerHost.equals(host) ? devName : null, res, data, speakerGame, prefs.getBoolean("speaker_mute", true));
                toast(L.t("Подключаю звук к ТВ…"));
            } catch (Exception e) { showError(e.getMessage()); }
            return;
        }
        if (blocked || req != REQ_FILES || res != RESULT_OK || data == null) return;
        ArrayList<Uri> uris = new ArrayList<>();
        if (data.getClipData() != null)
            for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
        else if (data.getData() != null) uris.add(data.getData());
        for (Uri u : uris)   // keep access while the TV plays, even after FlingPort is closed
            try { getContentResolver().takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION); } catch (Exception ignored) {}
        if (!uris.isEmpty()) castLocal(uris, null);
    }

    /** Android 13+: ask once for notifications, so the playback controls can be shown. */
    private void askNotifications() {
        if (Build.VERSION.SDK_INT < 33 || prefs.getBoolean("askedNotify", false)) return;
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return;
        prefs.edit().putBoolean("askedNotify", true).apply();
        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
    }

    static String extractUrl(String text) {
        Matcher m = URL_RE.matcher(text);
        if (!m.find()) return null;
        String u = m.group();
        while (u.endsWith(".") || u.endsWith(",") || u.endsWith(")") || u.endsWith("»")) u = u.substring(0, u.length() - 1);
        return u;
    }

    private void setLink(String url, String title) {
        link = url;
        linkTitle = title;
        String id = youtubeId(url);
        if (id != null) {
            loadImage("https://img.youtube.com/vi/" + id + "/hqdefault.jpg", linkArt);
            fetchYoutubeTitle(id, t -> { if (url.equals(link)) { linkTitle = t; sync(); } });
        } else {
            linkArt.url = null;
            linkArt.setBitmap(null);
        }
    }

    static String youtubeId(String raw) {
        if (raw == null) return null;
        Uri u = Uri.parse(raw);
        String h = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
        if (!(h.equals("youtu.be") || h.equals("youtube.com") || h.endsWith(".youtube.com"))) return null;   // not "notyoutube.com"
        List<String> seg = u.getPathSegments();
        if (h.equals("youtu.be") && !seg.isEmpty()) return seg.get(0);
        if (seg.size() >= 2 && (seg.get(0).equals("shorts") || seg.get(0).equals("embed") || seg.get(0).equals("live"))) return seg.get(1);
        try { return u.getQueryParameter("v"); } catch (Exception e) { return null; }
    }

    static boolean isDirectMedia(String url) {
        String p = Uri.parse(url).getPath();
        if (p == null) return false;
        p = p.toLowerCase(Locale.ROOT);
        for (String ext : new String[]{".mp4", ".m4v", ".webm", ".mkv", ".mov", ".ts", ".m3u8", ".mpd", ".mp3", ".m4a", ".aac", ".ogg", ".oga", ".flac", ".wav"})
            if (p.endsWith(ext)) return true;
        return false;
    }

    static String hostOf(String url) {
        String h = Uri.parse(url).getHost();
        if (h == null) return "—";
        return h.startsWith("www.") ? h.substring(4) : h;
    }

    /** Where a link goes: Cast for streams, the TV's own apps for everything else. */
    private void castLink(String url, String title) {
        if (host == null) { pendingAutoCast = true; askTv(); return; }
        if (ir.handles(host)) { say(L.t("По ИК трансляции нет")); return; }
        String id = youtubeId(url);
        final TvLink k = own();
        if (k != null) {
            final String h = host;
            if (isDirectMedia(url)) {
                bg(() -> {
                    try { k.play(h, url, title == null ? hostOf(url) : title, Samsung.mimeOfUrl(url)); }
                    catch (Exception e) { main.post(() -> { if (h.equals(host)) showError(L.f("ТВ не принял ссылку: %s", e.getMessage())); }); }
                });
            } else {
                atv.launch(host, url);                     // YouTube → its app; other pages → the TV's browser
            }
            addRecent(url, title);
            say(L.t("Отправляю на ТВ…"));
            sync();
            return;
        }
        if (isDirectMedia(url)) {
            cast.load(url, title);
        } else if (id != null) {
            if (!paired()) { showError(L.t("Чтобы открыть YouTube на ТВ, один раз нажмите «Связать» ниже.")); return; }
            atv.launch(host, "https://www.youtube.com/watch?v=" + id);
        } else {
            if (!paired()) { showError(L.t("Эту страницу можно открыть на ТВ после того, как вы нажмёте «Связать» ниже.")); return; }
            atv.launch(host, url);
        }
        addRecent(url, title);
        say(L.t("Отправляю на ТВ…"));
        sync();
    }

    private void toast(String s) { say(s); }          // one place for messages: the line at the bottom

    // recent links (last 5)
    private List<String[]> recents() {
        List<String[]> out = new ArrayList<>();
        List<JSONObject> l = Saved.list(prefs.getString("recents", "[]"), "url");
        if (l != null) for (JSONObject o : l) out.add(new String[]{o.optString("url"), o.optString("title", "")});
        return out;
    }

    private void addRecent(String url, String title) {
        List<String[]> r = recents();
        r.removeIf(x -> x[0].equals(url));
        r.add(0, new String[]{url, title == null ? "" : title});
        JSONArray a = new JSONArray();
        for (int i = 0; i < Math.min(5, r.size()); i++) {
            try { a.put(new JSONObject().put("url", r.get(i)[0]).put("title", r.get(i)[1])); } catch (Exception ignored) {}
        }
        prefs.edit().putString("recents", a.toString()).apply();
    }

    // ================================================================ app tiles

    private LinearLayout appGrid;

    /** Tiles are kept per TV, under its name (a new IP from the router keeps them). */
    /** The name the tiles are kept under: set when a TV is chosen, not on every list refresh. */
    private String tilesId;
    /** Its own id (Cast, MAC, uuid) once the TV has said it: two TVs of one name have tiles of their own, and a new
     *  name or address doesn't lose them. Until then, and for a TV without one, the name as before. */
    private String appsKey() { return tilesKey("apps:"); }

    private String tilesTv;                                          // the id, or null; learnTilesTv()

    private String tilesKey(String kind) {
        String named = kind + nz(tilesId, nz(devName, nz(host, "")));
        return tilesTv == null || demo ? named : kind + "id:" + tilesTv;
    }

    private String tilesOf;                                          // the address tilesTv was learned at
    private boolean tilesLinked;                                     // it is the MAC or uuid of the TV's own remote, not the Cast id

    /** What the chosen TV is known by: what its own remote said (it stays saved), else its Cast id. What was kept
     *  under its name is copied there the first time (and stays, for an older version). true: another key now. */
    private boolean learnTilesTv() {
        String id = null, was = tilesTv;
        boolean link = false;
        if (host != null && !demo && !ir.handles(host)) {
            id = links.ids().get(host);
            link = id != null;
            for (Discovery.Device d : devices) if (id == null && d.host.equals(host)) id = d.id;
            if (id == null) id = prefs.getString("host_id", null);
        }
        if (java.util.Objects.equals(id, was)) { tilesOf = host; return false; }
        // the same TV, known by its remote only now: its tiles go along; another TV at the address gets none of them
        boolean same = was != null && java.util.Objects.equals(host, tilesOf) && link != tilesLinked;
        if (!same) tilesTv = null;
        String[] kinds = {"apps:", "seen:"}, named = new String[2];
        for (int i = 0; i < 2; i++) named[i] = tilesKey(kinds[i]);
        tilesTv = id;
        tilesOf = host;
        tilesLinked = link;
        if (id == null) return true;
        java.util.Set<String> done = prefs.getStringSet("tiles_ids", java.util.Collections.emptySet());
        if (done.contains(id)) return true;
        done = new java.util.HashSet<>(done);
        done.add(id);
        SharedPreferences.Editor e = prefs.edit().putStringSet("tiles_ids", done);
        for (int i = 0; i < 2; i++) {
            String v = prefs.getString(named[i], null);
            if (v != null && !prefs.contains(tilesKey(kinds[i]))) e.putString(tilesKey(kinds[i]), v);
        }
        e.apply();
        return true;
    }

    /** {name, link, package}; a tile without a link opens by package (market://launch?id=…). */
    private List<String[]> apps() {
        List<String[]> out = new ArrayList<>();
        String raw = prefs.getString(appsKey(), null);
        if (demo && raw == null) {                                   // the demo TV: a usual set of tiles
            String[][] d = {{"YouTube", "", "com.google.android.youtube.tv"}, {"Netflix", "", "com.netflix.ninja"},
                    {"Prime Video", "", "com.amazon.amazonvideo.livingroom"}, {"Disney+", "", "com.disney.disneyplus"},
                    {"Spotify", "", "com.spotify.tv.android"}, {"Plex", "", "com.plexapp.android"}};
            for (String[] x : d) out.add(x.clone());
            return out;
        }
        if (raw != null) {
            List<JSONObject> l = Saved.list(raw);
            if (l != null) {
                for (JSONObject o : l) out.add(new String[]{o.optString("name"), o.optString("link"), o.optString("pkg")});
                return once(raw, out);
            }
            prefs.edit().putString("tiles_bad:" + appsKey(), raw).remove(appsKey()).apply();   // it can't be read: kept aside, not written over
        }
        if (isSamsung()) return AppId.unique(Tiles.samsungAuto(sam.tvApps(host)));   // only what the TV listed; nothing until it answers
        TvLink ownK = own();
        List<String[]> mine = ownK == null ? null : ownK.apps(host);
        if (mine != null) {                                          // a TV that lists its own apps (LG)
            for (String[] a : AppId.unique(mine)) { if (out.size() >= AUTO_APPS) break; out.add(a); }
            return out;
        }
        // nothing chosen yet: only apps the TV is known to have (seen in front over the remote)
        for (String p : seenApps()) {
            if (out.size() >= AUTO_APPS) break;
            boolean known = !TvApps.knownLink(p).isEmpty();
            for (String[] k : TvApps.KNOWN_APPS) if (k[0].equals(p)) known = true;
            if (!known) continue;                                    // anything else waits for ADB (it may be a screensaver)
            out.add(new String[]{nz(TvIcons.label(this, p), TvApps.labelFor(p)), TvApps.knownLink(p), p});
        }
        return out;
    }

    /** Tiles saved by an older version may have one app twice: each is left once. The list from before stays in
     *  "tiles_was:…" and comes back when the person wants it; then nothing is merged there any more. */
    private List<String[]> once(String raw, List<String[]> saved) {
        final String key = appsKey();
        if (demo || prefs.getBoolean("tiles_kept:" + key, false)) return saved;
        List<String[]> out = AppId.unique(saved);
        final int gone = saved.size() - out.size();
        if (gone == 0) return saved;
        prefs.edit().putString("tiles_was:" + key, raw).putString(key, tilesJson(out)).apply();
        Diag.log("tiles", gone + " repeated, merged");
        main.post(() -> say(L.f("Одинаковые плитки объединены: %d", gone), L.t("Вернуть"), () -> tilesBack(key)));
        return out;
    }

    private void tilesBack(String key) {
        String was = prefs.getString("tiles_was:" + key, null);
        if (was == null) return;
        prefs.edit().putString(key, was).remove("tiles_was:" + key).putBoolean("tiles_kept:" + key, true).apply();
        buildApps();
        sync();
    }

    static String tilesJson(List<String[]> list) {
        JSONArray a = new JSONArray();
        for (String[] x : list) {
            try { a.put(new JSONObject().put("name", x[0]).put("link", x[1]).put("pkg", x[2])); } catch (Exception ignored) {}
        }
        return a.toString();
    }

    private String seenKey() { return tilesKey("seen:"); }

    /** Apps the remote reported in front on this TV: they are installed there for sure. */
    private List<String> seenApps() {
        List<String> out = new ArrayList<>();
        for (String p : prefs.getString(seenKey(), "").split(",")) if (!p.isEmpty()) out.add(p);
        return out;
    }

    private void sawApp(String pkg) {
        if (pkg == null || !pkg.matches("[A-Za-z][\\w]*(\\.[\\w]+)+") || TvApps.HIDDEN.contains(pkg)) return;
        List<String> s = seenApps();
        if (s.contains(pkg)) return;
        s.add(pkg);
        prefs.edit().putString(seenKey(), String.join(",", s)).apply();
        if (prefs.getString(appsKey(), null) == null) buildApps();      // auto tiles: show it now
    }

    private final java.util.Set<String> tilesChecked = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());

    /** Once per TV and run, over ADB: tiles only for apps the TV really has. "Installed" is the
     *  TV's whole package list (`pm list packages`), never the helper's icons: an icon that didn't
     *  come back (the TV asleep, the helper off) says nothing about the app. A short or failed
     *  answer prunes nothing. Nothing chosen yet: the TV's launcher apps (well-known ones first),
     *  with icons when the helper may run, names only when not. Blocking: off the main thread. */
    private void checkTiles(String h) {
        if (h == null || links.of(h) != null || ir.handles(h) || !tilesChecked.add(h)) return;
        java.util.Set<String> all = null;
        try { all = Tiles.packages(sh(h, "pm list packages")); } catch (Exception ignored) {}
        if (all == null) { tilesChecked.remove(h); return; }       // no whole list: touch nothing
        final java.util.Set<String> installed = all;
        List<String> pkgs = new ArrayList<>();                     // launcher apps: candidates for new tiles
        if (helperAllowed()) {
            try { pkgs = TvIcons.allApps(this, adb, h); }          // the helper: names and icons too
            catch (Exception e) { Diag.log("icons", "tiles from the TV: " + e.getMessage()); }
        }
        try {                                                      // the TV launcher's own list: only those become tiles
            List<String> tvApps = TvApps.launcherPackages(sh(h, "cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LEANBACK_LAUNCHER"));
            if (!tvApps.isEmpty()) {
                pkgs.retainAll(tvApps);
                for (String p : tvApps) if (!pkgs.contains(p)) pkgs.add(p);
            }
        } catch (Exception ignored) {}
        pkgs.retainAll(installed);
        pkgs.removeAll(TvApps.HIDDEN);
        final List<String> have = pkgs;
        main.post(() -> {
            if (!h.equals(host) || isFinishing() || isDestroyed()) return;
            boolean chosen = prefs.getString(appsKey(), null) != null;
            List<String[]> out = new ArrayList<>();
            if (chosen) {
                List<String[]> cur = apps();
                out = Tiles.kept(cur, installed, true);
                if (out.size() != cur.size()) saveApps(out);           // only tiles of apps the TV no longer has go
                return;
            }
            if (have.isEmpty()) return;
            java.util.LinkedHashSet<String> order = new java.util.LinkedHashSet<>();
            for (String p : seenApps()) if (have.contains(p)) order.add(p);   // used on this TV
            for (String[] t : TvApps.TV_APPS) if (have.contains(t[2])) order.add(t[2]);   // well-known
            for (String[] t : TvApps.KNOWN_APPS) if (have.contains(t[0])) order.add(t[0]);
            List<String> rest = new ArrayList<>(have);
            rest.removeAll(order);
            rest.sort((x, y) -> nz(TvIcons.label(this, x), TvApps.labelFor(x)).compareToIgnoreCase(nz(TvIcons.label(this, y), TvApps.labelFor(y))));
            order.addAll(rest);
            for (String p : order) {
                if (out.size() >= AUTO_APPS) break;
                out.add(new String[]{nz(TvIcons.label(this, p), TvApps.labelFor(p)), TvApps.knownLink(p), p});
            }
            saveApps(out);                                          // from now on: the user's to change
        });
    }

    /** A TV with its own list (Samsung, LG, Roku) sent it: saved tiles of apps it no longer lists
     *  go; a Samsung with nothing chosen gets its well-known apps. */
    private void tilesFromTv(TvLink link) {
        final String h = host;
        boolean chosen = prefs.getString(appsKey(), null) != null;
        List<String[]> cur = apps(), out = cur;
        if (link == links.samsung) {
            List<String[]> tv = sam.tvApps(h);
            if (!chosen && !cur.isEmpty()) { saveApps(cur); return; }   // shown at once the next time
            if (chosen && !tv.isEmpty()) out = Tiles.keptSamsung(cur, tv);
        } else if (chosen) {
            List<String[]> tv = link.apps(h);
            java.util.Set<String> ids = new java.util.HashSet<>();
            if (tv != null) for (String[] a : tv) ids.add(a[2]);
            if (!ids.isEmpty()) out = Tiles.kept(cur, ids, false);
        }
        if (out.size() != cur.size()) saveApps(out); else buildApps();
    }

    /** The TV said it has no such package: its tile goes. */
    private void dropTile(String pkg) {
        if (prefs.getString(appsKey(), null) != null) {
            List<String[]> l = apps();
            if (l.removeIf(a -> a[2].equals(pkg))) saveApps(l);
            return;
        }
        List<String> seen = seenApps();
        if (seen.remove(pkg)) prefs.edit().putString(seenKey(), String.join(",", seen)).apply();
        buildApps();
    }

    /** The helper on the TV (names and icons of its apps): "yes" / "no" from First steps; an
     *  older install that was never asked keeps it on. */
    /** One line over the tiles: the TV's real app icons need FlingPort's small helper on the TV —
     *  asked here when the first-steps question was skipped (else the icons never come). */
    private View helperAsk() {
        LinearLayout box = ui.col();
        box.setBackground(ui.round(ui.surfVar, 12));
        box.setPaddingRelative(ui.dp(12), ui.dp(10), ui.dp(8), ui.dp(8));
        box.addView(ui.text(L.t("Показать значки приложений?"), 14, ui.fg, true));
        TextView why = ui.text(L.t("FlingPort поставит на ТВ помощник: он только читает названия и значки."), 12, ui.mute, false);
        why.setPadding(0, ui.dp(2), 0, ui.dp(6));
        box.addView(why);
        LinearLayout row = ui.row();
        row.setGravity(Gravity.END);
        TextView no = ui.chip(L.t("Не нужно"), v -> { prefs.edit().putString("tv_helper", "no").apply(); buildApps(); });
        TextView yes = ui.chip(L.t("Показать"), v -> {
            prefs.edit().putString("tv_helper", "yes").apply();
            buildApps();
            fetchTileIcons(apps());
        });
        row.addView(no, ui.margins(Ui.lp(-2, -2), 0, 0, 8, 0));
        row.addView(yes);
        ui.reach(box, no);
        ui.reach(box, yes);
        box.addView(row);
        return box;
    }

    private final java.util.Set<String> helperChecked = new java.util.HashSet<>();
    private String helperChecking;

    /** The helper question is due: debugging works, nothing was decided, and the TV has neither
     *  no helper file yet; with one it counts as "yes" without asking. Fling Agent there is another answer. */
    private boolean helperAsking() {
        final String h = host;
        if (h == null || !adbOk() || !"ask".equals(prefs.getString("tv_helper", ""))) return false;
        if (helperChecked.contains(h)) return true;
        if (h.equals(helperChecking)) return false;
        helperChecking = h;
        bg(() -> {
            boolean there = false, said = false;
            try {
                String out = sh(h, AgentProto.NAMES_THERE + "; echo " + Tiles.END);
                said = out != null && out.contains(Tiles.END);
                there = said && AgentProto.namesThere(out);
            } catch (Exception ignored) {}
            final boolean found = there, answered = said;
            main.post(() -> {
                helperChecking = null;
                if (!answered) return;                               // a lost answer is not "no helper": no question yet
                if (found) {
                    prefs.edit().putString("tv_helper", "yes").apply();
                    fetchTileIcons(apps());
                } else helperChecked.add(h);
                buildApps();
                sync();
            });
        });
        return false;
    }

    private boolean helperAllowed() { return AgentProto.namesOn(prefs.getString("tv_helper", null)); }

    private void saveApps(List<String[]> list) {
        prefs.edit().putString(appsKey(), tilesJson(list)).apply();
        buildApps();
        sync();
    }

    /** After a change by hand: what was done, and one tap to take it back. */
    private void saveApps(List<String[]> list, String said) {
        final String key = appsKey(), was = prefs.getString(key, null);
        saveApps(list);
        say(said, L.t("Вернуть"), () -> {
            if (was == null) prefs.edit().remove(key).apply(); else prefs.edit().putString(key, was).apply();
            buildApps();
            sync();
        });
    }

    /** Edit mode (a long press on a tile): drag a tile to move it, ✕ removes it, + adds one. */
    private boolean editTiles;
    private final List<View> tileBadges = new ArrayList<>();
    private View tileBar;

    private String tilesDrawn;                                       // the saved tiles the grid shows; "": its own choice

    private void buildApps() {
        if (appGrid == null) return;
        appGrid.removeAllViews();
        helperShown = !demo && helperAsking();
        syncWifi();
        if (helperShown) {
            appGrid.addView(helperAsk(), ui.margins(Ui.lp(-1, -2), 0, 0, 0, 10));
        }
        chips.clear();
        tileNames.clear();
        tileBadges.clear();
        List<String[]> list = apps();
        tilesDrawn = nz(prefs.getString(appsKey(), null), "");
        for (String[] a : list) {                                     // a name made from the package -> the TV's own
            String tvName = TvIcons.label(this, a[2]);
            if (tvName != null && a[0].equals(TvApps.labelFor(a[2]))) a[0] = tvName;
            if (!a[2].isEmpty()) tileNames.put(a[2], a[0]);           // "Now: …" uses the same name
        }
        if (!demo && host != null) RemoteWidget.tell(this, host, list);   // the home-screen tiles
        boolean icons = false;
        for (String[] a : list) if (TvIcons.icon(this, a[2]) != null) { icons = true; break; }
        final int tileH = ui.dp(Math.max(40, 48 * RemoteLayout.SIZE[lay.size]));   // one height for every tile, "+" too
        // with icons: wider tiles, icon + name in a line; a big display size: one column less (at most 3)
        final android.content.res.Configuration cf = getResources().getConfiguration();
        final boolean big = cf.fontScale > 1.15f;                      // large letters: fewer tiles in a row, each with room for its name
        final int cols = lay.cols == 0 ? Math.max(2, (icons ? 3 : 4) - (narrow() || big ? 1 : 0)) : narrow() ? Math.min(3, lay.cols) : lay.cols;
        // two lines at most, the rest behind "Ещё 5", so the keys below stay under the thumb; one line on a
        // low screen; all of them while arranging
        final int lines = cf.screenHeightDp < 600 || cf.fontScale > 1.5f && cf.screenHeightDp < 760 ? 1 : 2;
        final int all = list.size() + (list.size() < MAX_APPS ? 1 : 0);   // + the "+" tile
        final int seen = Tiles.seen(list.size(), all, cols, lines, tilesOpen || editTiles || editLayout);
        tilesShort = seen < list.size();
        final boolean less = tilesOpen && !editTiles && !editLayout && Tiles.seen(list.size(), all, cols, lines, false) < list.size();
        final int n = tilesShort ? seen + 1 : all + (less ? 1 : 0);
        final boolean lessAlone = less && all % cols == 0;               // the rows are full: it takes a line of its own
        tilesLess = null;
        LinearLayout r = null;
        for (int i = 0; i < n; i++) {
            if (i % cols == 0) { r = ui.row(); appGrid.addView(r, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 0 : 6, 0, 0)); }
            View cellView;
            if (i < seen) {
                final int idx = i;
                final String[] app = list.get(i);
                final FrameLayout cell = new FrameLayout(this);
                TextView c = ui.chip(app[0], v -> { if (editTiles) tileMenu(idx); else launchTile(app); });
                c.setTag(app[2]);
                if (cf.fontScale > 1.3f || app[0].trim().indexOf(' ') < 0) c.setSingleLine(true);
                else {                                                // "Prime Video" on two lines, not cut to "Prime V…"
                    c.setMaxLines(2);
                    c.setPadding(ui.dp(4), ui.dp(4), ui.dp(4), ui.dp(4));
                }
                c.setEllipsize(android.text.TextUtils.TruncateAt.END);
                withIcon(c, app[2], 24);
                c.setMinHeight(tileH);
                c.setOnLongClickListener(v -> { startTileDrag(cell, idx); return true; });
                // dragging needs sight and a steady finger: TalkBack gets the same as actions
                final boolean rtl = cf.getLayoutDirection() == View.LAYOUT_DIRECTION_RTL;   // the first tile is on the right there
                if (i > 0) androidx.core.view.ViewCompat.addAccessibilityAction(c, L.t(rtl ? "Вправо" : "Влево"), (v, a) -> moveTile(idx, idx - 1));
                if (i + 1 < list.size()) androidx.core.view.ViewCompat.addAccessibilityAction(c, L.t(rtl ? "Влево" : "Вправо"), (v, a) -> moveTile(idx, idx + 1));
                androidx.core.view.ViewCompat.addAccessibilityAction(c, L.f("Убрать %s", app[0]), (v, a) -> { removeTile(idx); return true; });
                chips.add(c);
                cell.addView(c, new FrameLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
                TextView x = ui.text("✕", 10, 0xFFFFFFFF, true);   // remove: a small round badge in the corner
                x.setGravity(Gravity.CENTER);
                x.setBackground(ui.oval(ui.red));
                FrameLayout.LayoutParams xp = new FrameLayout.LayoutParams(ui.dp(18), ui.dp(18), Gravity.TOP | Gravity.END);
                xp.setMargins(0, ui.dp(3), 0, 0);
                xp.setMarginEnd(ui.dp(3));
                FrameLayout hit = new FrameLayout(this);            // the place to tap: the tile's corner, 48 dp
                hit.addView(x, xp);
                hit.setContentDescription(L.f("Убрать %s", app[0]));
                hit.setOnClickListener(v -> removeTile(idx));
                hit.setOnLongClickListener(v -> { startTileDrag(cell, idx); return true; });
                hit.setVisibility(editTiles ? View.VISIBLE : View.GONE);
                tileBadges.add(hit);
                cell.addView(hit, new FrameLayout.LayoutParams(ui.dp(48), Math.min(ui.dp(48), tileH), Gravity.TOP | Gravity.END));
                cell.setOnDragListener((v, ev) -> onTileDrag(v, ev, idx));
                cellView = cell;
            } else if (tilesShort || i == all) {                      // the rest of them; back to two lines
                final boolean more = tilesShort;
                Ui.Fit c = ui.chip(more ? L.f("Ещё %d", list.size() - seen) : L.t("Свернуть"), v -> { tilesOpen = more; buildApps(); sync(); });
                c.setTextColor(ui.accentInk);
                c.setBackground(ui.rippleRound(0, ui.dimDp(R.dimen.chip_radius)));
                c.setMinHeight(tileH);
                if (!more) tilesLess = c;
                cellView = c;
            } else {
                TextView c = ui.chip(list.isEmpty() ? "+  " + L.t("Выбрать приложения") : "+", v -> pickTvApp(-1));
                c.setTextColor(ui.mute);
                c.setTextSize(android.util.TypedValue.COMPLEX_UNIT_DIP, 20);      // a sign, not a word: with large letters it made this tile higher than the others
                if (list.isEmpty()) { c.setTextColor(ui.onTonal); c.setTextSize(15); }
                c.setMinHeight(tileH);
                c.setContentDescription(L.t(list.isEmpty() ? "Выбрать приложения" : "Добавить приложение"));
                cellView = c;
            }
            LinearLayout.LayoutParams p = Ui.lpW(1);
            p.setMarginStart(i % cols == 0 ? 0 : ui.dp(3));
            p.setMarginEnd(i % cols == cols - 1 ? 0 : ui.dp(3));
            r.addView(cellView, p);
        }
        for (int k = lessAlone || list.isEmpty() ? 0 : n % cols; k != 0 && k < cols; k++) {       // keep the last row's tiles the same width
            LinearLayout.LayoutParams p = Ui.lpW(1);
            p.setMarginStart(ui.dp(3));
            p.setMarginEnd(k == cols - 1 ? 0 : ui.dp(3));
            r.addView(new android.widget.Space(this), p);       // not a bare View: on a page shorter than the screen it takes all the height, and the keys below are gone
        }
        // under the tiles while editing: what to do, back to the defaults, done
        LinearLayout bar = ui.col(), keys = ui.row();
        bar.addView(ui.text(L.t("Перетащите плитку или нажмите на неё"), 13, ui.mute, false), Ui.lp(-1, -2));
        bar.addView(keys, Ui.lp(-1, -2));
        TextView reset = ui.text(L.t("По умолчанию"), 14, ui.fgA(0.7f), false);
        reset.setPaddingRelative(0, ui.dp(8), ui.dp(10), ui.dp(8));
        reset.setGravity(Gravity.CENTER_VERTICAL | ui.start());
        reset.setMinHeight(ui.dp(48));
        reset.setOnClickListener(v -> {
            final String key = appsKey(), was = prefs.getString(key, null);
            if (was == null) return;
            prefs.edit().remove(key).apply(); buildApps(); sync();
            if (host != null) tilesChecked.remove(host);                // the TV is asked for its apps again: the set it had at first
            adbNext = 0; pollAdb();
            say(L.t("Плитки сброшены"), L.t("Вернуть"), () -> { prefs.edit().putString(key, was).apply(); buildApps(); sync(); });
        });
        keys.addView(reset, Ui.lpW(1));
        TextView done = ui.text(L.t("Готово"), 14, ui.accentInk, true);
        done.setGravity(Gravity.CENTER);
        done.setMinHeight(ui.dp(48));
        done.setPadding(ui.dp(14), ui.dp(8), ui.dp(14), ui.dp(8));
        done.setBackground(ui.rippleRound(ui.accA(ui.dark ? 0.22f : 0.14f), 14));
        done.setOnClickListener(v -> setEditTiles(false));
        keys.addView(done);
        final String tilesNow = appsKey();
        if (prefs.contains("tiles_was:" + tilesNow)) {                  // repeated tiles were merged: as it was before that
            TextView was = ui.text(L.t("Вернуть прежние плитки"), 14, ui.accentInk, false);
            was.setGravity(Gravity.CENTER_VERTICAL | ui.start());
            was.setMinHeight(ui.dp(48));
            was.setOnClickListener(v -> tilesBack(tilesNow));
            bar.addView(was, Ui.lp(-1, -2));
        }
        bar.setVisibility(editTiles && !editLayout ? View.VISIBLE : View.GONE);   // arranging: the remote's own "Готово"
        tileBar = bar;
        appGrid.addView(bar, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        fetchTileIcons(list);
    }

    /** Some tiles are behind "Ещё 5" now; the person opened them (until the app is closed). */
    private boolean tilesShort, tilesOpen;
    private View tilesLess;                                         // "Свернуть", while it is there

    /** Badges and the bar appear / go without redrawing, so a long press can go straight into a drag. */
    private void setEditTiles(boolean on) {
        editTiles = on;
        backWhileEditing(on || editLayout);
        if (!on || editLayout) { buildApps(); sync(); return; }         // all of them; back to two lines
        for (View b : tileBadges) b.setVisibility(View.VISIBLE);
        if (tileBar != null) tileBar.setVisibility(View.VISIBLE);
        if (tilesLess != null) tilesLess.setVisibility(View.INVISIBLE);   // folding them now would end the arranging
    }

    private boolean moveTile(int from, int to) {
        List<String[]> l = apps();
        if (from >= l.size() || to >= l.size()) return false;
        l.add(to, l.remove(from));
        saveApps(l, L.t("Порядок изменён"));
        return true;
    }

    private void removeTile(int idx) {
        List<String[]> l = apps();
        if (idx < l.size()) saveApps(l, L.f("Убрано: %s", l.remove(idx)[0]));
    }

    /** A tap on a tile while they are arranged: the same as dragging it, for a finger that can't, a keyboard or a switch. */
    private void tileMenu(int idx) {
        List<String[]> l = apps();
        if (idx >= l.size()) return;
        final boolean rtl = getResources().getConfiguration().getLayoutDirection() == View.LAYOUT_DIRECTION_RTL;
        List<String> names = new ArrayList<>();
        List<Runnable> acts = new ArrayList<>();
        if (idx > 0) { names.add(L.t(rtl ? "Сдвинуть правее" : "Сдвинуть левее")); acts.add(() -> moveTile(idx, idx - 1)); }
        if (idx < l.size() - 1) { names.add(L.t(rtl ? "Сдвинуть левее" : "Сдвинуть правее")); acts.add(() -> moveTile(idx, idx + 1)); }
        names.add(L.t("Убрать с пульта")); acts.add(() -> removeTile(idx));   // it can be taken back: not a dangerous one
        names.add(L.t("Отмена")); acts.add(null);
        ui.ask(this, l.get(idx)[0], null, null, names.toArray(new String[0]), acts.toArray(new Runnable[0]));
    }

    private void startTileDrag(View cell, int idx) {
        if (!editTiles) setEditTiles(true);
        cell.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
        android.content.ClipData data = android.content.ClipData.newPlainText("fling-tile", String.valueOf(idx));
        View tile = ((FrameLayout) cell).getChildAt(0);              // the tile itself: no ✕ in the shadow
        if (cell.startDragAndDrop(data, new View.DragShadowBuilder(tile), idx, 0)) cell.setAlpha(0.3f);
    }

    /** Another tile under the finger lights up; dropping there puts the dragged tile in its place. */
    private boolean onTileDrag(View v, android.view.DragEvent ev, int idx) {
        switch (ev.getAction()) {
            case android.view.DragEvent.ACTION_DRAG_STARTED:
                return ev.getLocalState() instanceof Integer;
            case android.view.DragEvent.ACTION_DRAG_ENTERED:
                if (!Integer.valueOf(idx).equals(ev.getLocalState())) Motion.of(v).scale(1.08f).ms(120).start();
                return true;
            case android.view.DragEvent.ACTION_DRAG_EXITED:
                Motion.of(v).scale(1f).ms(120).start();
                return true;
            case android.view.DragEvent.ACTION_DROP: {
                int from = (Integer) ev.getLocalState();
                if (from != idx) {
                    main.post(() -> moveTile(from, idx));
                }
                return true;
            }
            case android.view.DragEvent.ACTION_DRAG_ENDED:
                v.setScaleX(1f); v.setScaleY(1f); v.setAlpha(1f);
                if (tilesShort) { tilesShort = false; main.post(() -> { buildApps(); sync(); }); }   // the drag is over: the hidden tiles too
                return true;
        }
        return true;
    }

    /** The app's icon from the TV (TvIcons) above the name; nothing when it isn't known yet. */
    /** The TV's icon at the start of the tile, rounded like a launcher icon; the name beside it. */
    private void withIcon(TextView t, String pkg, int dp) {
        android.graphics.Bitmap b = TvIcons.icon(this, pkg);
        if (b == null) return;
        androidx.core.graphics.drawable.RoundedBitmapDrawable d =
                androidx.core.graphics.drawable.RoundedBitmapDrawableFactory.create(getResources(), b);
        d.setCornerRadius(Math.min(b.getWidth(), b.getHeight()) * 0.22f);
        d.setAntiAlias(true);
        d.setBounds(0, 0, ui.dp(dp), ui.dp(dp));
        t.setCompoundDrawablesRelative(d, null, null, null);
        t.setCompoundDrawablePadding(ui.dp(6));
        t.setGravity(Gravity.CENTER_VERTICAL | ui.start());
        t.setPaddingRelative(ui.dp(8), 0, ui.dp(4), 0);                        // "YouTube" whole beside its picture, three in a row on 360 dp
    }

    /** Hosts whose tile icons were asked for in this run: once each, not on every redraw. */
    private final java.util.Set<String> iconsAsked = new java.util.HashSet<>();

    private void fetchTileIcons(List<String[]> list) {
        final String h = host;
        if (h == null || !"ok".equals(Adb.lastState) || !helperAllowed()) return;
        List<String> pkgs = new ArrayList<>();
        for (String[] a : list) pkgs.add(a[2]);
        final List<String> need = TvIcons.missing(this, pkgs);
        if (need.isEmpty() || !iconsAsked.add(h + need)) return;        // once per set of missing icons
        bg(() -> {
            try {
                if (TvIcons.fetch(this, adb, h, need) > 0) main.post(() -> { if (h.equals(host)) buildApps(); });
                else iconsAsked.remove(h + need);
            } catch (Exception e) {
                iconsAsked.remove(h + need);                            // the TV was asleep: try again later
                Diag.log("icons", "from the TV: " + e.getMessage());
            }
        });
    }

    /** ADB first: it opens any installed app by its package. Over the remote protocol many TVs
     *  (Google TV on Xiaomi, for one) refuse market://launch?id=… and https:// links; only an
     *  app's own link (vnd.youtube.launch://, netflix://) opens there. */
    private void launchTile(String[] app) {
        final String h = host;
        if (h == null) { showError(L.t("Устройство не выбрано")); return; }
        final String link = app[1], pkg = app[2], name = app[0];
        if (links.of(h) != null) { atv.launch(h, !link.isEmpty() ? link : pkg); return; }   // the TV's own apps (Samsung, LG)
        final boolean ownLink = link.contains("://") && !link.startsWith("http://") && !link.startsWith("https://")
                && !link.startsWith("market://");
        // always try ADB first: a stale "unauthorized" / "closed" may be over (the TV allowed it since)
        if (pkg.matches("[A-Za-z][\\w]*(\\.[\\w]+)+")) {
            bg(() -> {
                boolean opened = agent.launch(h, pkg) || fast.startApp(h, pkg), none = false;   // an open channel: no shell at all
                if (!opened) try {                                 // its launcher activity, then am start: ~0.2 s (monkey took 1–2 s)
                    String out = sh(h, TvApps.launchCommand(pkg));
                    opened = out != null && out.contains("Starting:") && !out.contains("Error");
                    if (!opened) none = Tiles.missing(sh(h, Tiles.missingCommand(pkg)));   // a lost answer is not "no such app"
                } catch (Exception ignored) {}
                final boolean ok = opened, gone = none;
                main.post(() -> {
                    if (!h.equals(host)) return;                           // another TV is chosen meanwhile
                    if (ok) { adbNext = 0; main.postDelayed(this::pollAdb, 1500); return; }   // the tile lights up when it's in front
                    if (gone) { dropTile(pkg); showError(L.f("%s не установлено на ТВ. Плитка убрана.", name)); }
                    else if (paired() && ownLink) atv.launch(h, link);     // ADB couldn't: the remote may still
                    else if ("ok".equals(Adb.lastState)) showError(L.f("ТВ не открыл %s.", name), fix(L.t("Повторить"), () -> launchTile(app)));
                    else needAdb(L.f("Чтобы открыть %s, нужна отладка на ТВ.", name));
                });
            });
            return;
        }
        if (paired() && ownLink) { atv.launch(h, link); return; }
        needAdb(L.f("Чтобы открыть %s, нужна отладка на ТВ.", name));
    }

    /** The apps installed on the TV (over ADB), to add (idx -1) or to put in place of tile idx. */
    private void pickTvApp(int idx) {
        final String h = host;
        if (h == null) { showError(L.t("Устройство не выбрано")); return; }
        if (isSamsung()) { samsungChoices(idx, h); return; }
        TvLink k = own();
        List<String[]> mine = k == null ? null : k.apps(h);
        if (mine != null) {                                          // the TV lists its own apps (LG): no ADB
            List<String> ids = new ArrayList<>();
            for (String[] a : mine) ids.add(a[2]);
            if (ids.isEmpty()) { showError(L.t("Не удалось получить список приложений с ТВ."), fix(L.t("Повторить"), () -> pickTvApp(idx))); k.connect(h); return; }
            appChoices(idx, ids);
            return;
        }
        if (!demo && !"ok".equals(Adb.lastState)) {
            needAdb(L.t("Для списка приложений нужна отладка на ТВ."));
            return;
        }
        final int asked = ++pickNo;
        say(L.t("Загружаю приложения с ТВ…"), L.t("Отмена"), () -> pickNo++);
        bg(() -> {
            List<String> pkgs = new ArrayList<>();
            try {
                pkgs = TvIcons.allApps(this, adb, h);             // the helper: every launcher app, named, with icons
                pkgs.removeAll(TvApps.HIDDEN);
            } catch (Exception e) {
                Diag.log("icons", "apps from the TV: " + e.getMessage());
            }
            if (pkgs.isEmpty()) try {                              // the older way: names from packages
                String out = sh(h, "cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LEANBACK_LAUNCHER");
                pkgs = TvApps.launcherPackages(out);
                if (pkgs.isEmpty()) pkgs = TvApps.launcherPackages(sh(h, "pm list packages -3"));
            } catch (Exception ignored) {}
            final List<String> found = pkgs;
            main.post(() -> {
                if (isFinishing() || isDestroyed() || !h.equals(host) || asked != pickNo) return;   // another TV's tiles by now
                hideNotice.run();
                if (found.isEmpty()) { showError(L.t("Не удалось получить список приложений с ТВ."), fix(L.t("Повторить"), () -> pickTvApp(idx))); return; }
                appChoices(idx, found);
            });
        });
    }

    private int pickNo;                                              // the last asking for the TV's apps: an older answer opens nothing

    /** A Samsung: the apps it says it has; nothing from it yet: the usual ones. */
    private void samsungChoices(int idx, String h) {
        List<String[]> own = sam.tvApps(h), choices = new ArrayList<>();
        for (String[] a : own) choices.add(new String[]{a[0], a[1], ""});
        if (own.isEmpty()) for (String[] a : TvApps.TV_APPS)             // only those a Samsung opens as an app
            if (SamsungProto.knownId(a[1]) != null) choices.add(a.clone());
        showChoices(idx, choices, own.isEmpty() ? L.t("ТВ ещё не прислал свои приложения") : null);
    }

    /** The TV's apps, to choose the tiles from (idx -1) or one to put in place of tile idx. Main thread. */
    private void appChoices(int idx, List<String> found) {
        List<String[]> choices = new ArrayList<>();
        for (String p : found) choices.add(new String[]{nz(TvIcons.label(this, p), TvApps.labelFor(p)), TvApps.knownLink(p), p});
        showChoices(idx, choices, null);
    }

    /** All the apps in one list: ticked those on the remote (first, in their order), the others by name. Several at once. */
    private void showChoices(int idx, List<String[]> all, String note) {
        final boolean many = idx < 0;
        final List<String[]> now = apps(), choices = new ArrayList<>();
        final java.util.Comparator<String> byName = Tiles.names(L.code());
        for (String[] a : AppId.unique(all)) if (AppId.find(now, a) < 0) choices.add(a);
        choices.sort((a, b) -> byName.compare(a[0], b[0]));
        if (many) choices.addAll(0, now);
        if (choices.isEmpty()) { say(nz(note, L.t("Все приложения с ТВ уже на плитках."))); return; }
        final java.util.Set<Integer> on = new java.util.LinkedHashSet<>();
        if (many) for (int i = 0; i < now.size(); i++) on.add(i);
        LinearLayout col = ui.col();
        final android.app.Dialog[] dlg = new android.app.Dialog[1];
        for (int at = 0; at < choices.size(); at++) {
            final int nth = at;
            final String[] c = choices.get(at);
            LinearLayout row = ui.row();
            final Ui.Tick tick = ui.new Tick();
            tick.set(on.contains(nth));
            row.setPaddingRelative(ui.dp(8), ui.dp(8), ui.dp(12), ui.dp(8));
            row.setBackground(ui.rippleRound(0x00000000, 12));
            android.widget.ImageView ic = new android.widget.ImageView(this);
            android.graphics.Bitmap bm = TvIcons.icon(this, c[2]);
            if (bm != null) ic.setImageBitmap(bm);
            row.addView(ic, ui.margins(Ui.lp(ui.dp(36), ui.dp(36)), 0, 0, 12, 0));
            LinearLayout names = ui.col();
            names.addView(ui.text(c[0], 16, ui.fg, false));
            if (!c[2].isEmpty() && !isSamsung()) {
                TextView pk = ui.text(c[2], 12, ui.mute, false);
                pk.setPadding(0, ui.dp(3), 0, 0);
                names.addView(pk);
            }
            row.addView(names, Ui.lpW(1));
            if (many) {
                row.addView(tick, ui.margins(Ui.lp(ui.dp(24), ui.dp(24)), 8, 0, 0, 0));
                row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
                    @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                        super.onInitializeAccessibilityNodeInfo(v, i);
                        i.setClassName("android.widget.CheckBox");
                        i.setCheckable(true);
                        i.setChecked(tick.on);
                    }
                });
            }
            row.setMinimumHeight(ui.dp(52));
            row.setFocusable(true);
            row.setOnClickListener(v -> {
                if (many) {
                    if (!on.remove(nth)) {
                        if (on.size() >= MAX_APPS) {
                            android.widget.Toast.makeText(this, L.f("На пульте помещается приложений: %d", MAX_APPS), android.widget.Toast.LENGTH_SHORT).show();
                            return;
                        }
                        on.add(nth);
                    }
                    tick.set(on.contains(nth));
                    v.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED);
                    return;
                }
                if (dlg[0] != null) dlg[0].dismiss();
                List<String[]> l = apps();
                if (idx < l.size()) { l.set(idx, c); saveApps(l); }
            });
            col.addView(row, Ui.lp(-1, -2));
        }
        android.widget.ScrollView sv = new android.widget.ScrollView(this) {
            @Override protected void onMeasure(int w, int hs) {
                super.onMeasure(w, Ui.listHeight(this, 0.55f, hs));
            }
        };
        sv.addView(col);
        if (!many) { dlg[0] = ui.ask(this, L.t("Заменить на…"), note, sv, new String[]{L.t("Отмена")}, new Runnable[]{null}); return; }
        final String h = host;
        dlg[0] = ui.ask(this, L.t("Приложения на пульте"), note, sv, new String[]{L.t("Готово"), L.t("Отмена")}, new Runnable[]{() -> {
            if (!java.util.Objects.equals(h, host)) return;            // another TV meanwhile: not its tiles
            List<String[]> l = new ArrayList<>();
            for (int i = 0; i < now.size(); i++) if (on.contains(i)) l.add(now.get(i));      // their order stays
            for (int i : on) if (i >= now.size()) l.add(choices.get(i));                    // the new ones after them, as they were ticked
            if (l.size() == now.size() && on.stream().allMatch(i -> i < now.size())) return;
            saveApps(l);
        }, null});
    }

    // ================================================================ device

    private void selectDevice(Discovery.Device d) {
        selectHost(d.host, displayName(d));
        if (!d.host.equals(host)) return;
        prefs.edit().putString("host_id", d.id).putString("host_link", links.ids().get(d.host)).apply();   // followed when the address changes; null: removed
        keepChosen();
    }

    private String kept;

    /** The chosen TV, found by the search, is saved with the added ones: switched off, it stays in the
     *  list as offline and can be taken off it there. TVs never chosen (a neighbour's) aren't kept. */
    private void keepChosen() {
        if (host == null || demo) return;
        for (Discovery.Device d : lastFound) {
            if (!d.host.equals(host) || d.id == null) continue;
            String key = d.host + " " + d.id + " " + d.name;
            if (key.equals(kept)) return;
            kept = key;
            List<Discovery.Device> manual = manualDevices();
            for (Discovery.Device m : manual)
                if (m.host.equals(d.host) && d.id.equals(m.id) && m.name.equals(d.name)) return;
            manual.removeIf(m -> m.host.equals(d.host) || d.id.equals(m.id));
            manual.add(new Discovery.Device(d.name, d.host, "manual", d.id));
            saveManual(manual);
            return;
        }
    }

    /** The chosen TV got a new address from the router (DHCP): discovery finds its Cast id at
     *  another address, and nothing (or another TV) at the old one. The choice follows it. */
    private void followSelected(List<Discovery.Device> found) {
        if (host == null || demo || Tailnet.isTailnetHost(host)) return;
        String id = prefs.getString("host_id", null);
        Discovery.Device here = null, moved = null;
        for (Discovery.Device d : found) {
            if (d.host.equals(host)) here = d;
            else if (id != null && id.equals(d.id)) moved = d;
        }
        if (here != null && (id == null || here.id == null || id.equals(here.id))) {   // still where it was
            if (id == null && here.id != null) {                       // chosen before ids were kept
                prefs.edit().putString("host_id", here.id).apply();
                learnTilesTv();
                buildApps();
            }
            keepChosen();
            return;
        }
        if (moved == null) return;
        Diag.log("scan", "chosen TV moved: " + host + " → " + moved.host);
        selectDevice(moved);
    }

    /** The same for a TV with a remote of its own (Samsung, LG): `ids` says at which address each one is
     *  saved now. Only its MAC or uuid counts, never its name or model (TvBook.follow). */
    private void followLink(java.util.Map<String, String> ids, java.util.Map<String, String> moved) {
        if (host == null || demo || ir.handles(host)) return;
        final String from = host, want = prefs.getString("host_link", null);
        if (want == null) {                                          // the TV said who it is only now
            if (ids.get(from) != null) prefs.edit().putString("host_link", ids.get(from)).apply();
            return;
        }
        String to = TvBook.follow(from, want, ids);
        if (to == null) return;
        Diag.log("scan", "chosen TV moved: " + from + " → " + to);
        if (!moved.containsKey(from)) moveSaved(from, to);
        devices = withManual(lastFound);
        for (Discovery.Device d : devices) if (d.host.equals(to)) {
            moveTiles(tilesId, displayName(d));
            selectDevice(d);
            break;
        }
    }

    /** Counts the chosen TVs: an answer asked for before the last change is dropped. */
    private volatile int tvNo;

    /** Before another TV is chosen: what is under way on this one ends here, so that none of it
     *  (a held key, a level still to be sent, letters, speech, a question) goes on to the next. */
    private void leaveTv() {
        holdUp(heldKey);                                             // while the key still goes to its TV
        boxVolOpen = null;                                           // the next TV has its own
        main.removeCallbacks(sendVolume);
        main.removeCallbacks(typeFlush);
        main.removeCallbacks(seekNow);
        main.removeCallbacks(askTick);
        volPending = -1;
        behindWant = -1;
        behindTv = null;
        behindSet.forget();
        volWalk.forget();
        atvWalk.forget();
        for (Ui.Slider s : new Ui.Slider[]{tvVolSlider, volSliders[0], volSliders[1], castVol, nowProg}) if (s != null) s.drop();   // a finger still on one
        if (dictation != null) dictation.cancel();
        main.removeCallbacks(typeAdopt);
        typeWaits = false;
        tvField = null;
        tvSaid = null;
        own.drop();
        ownLine = typeEnter = false;
        if (typeEdit != null) {
            typeClearing = true;
            typeEdit.setText("");
            typeClearing = false;
        }
        typed.clear();
        typeTold = false;
        atv.typeDrop();
        shell.drop();
        if (pinEdit != null) pinEdit.setText("");
        if (askUntil != 0) { askUntil = 0; hideNotice.run(); }       // "Allow debugging?" was about this TV
        tvNo++;
        cast.leave();
        atv.leave();
        adb.dropAsk();
        wifiAdb = null; wifiAsking = false; main.removeCallbacks(wifiSeen); syncWifi();
        adbBusy = false; adbNext = 0; adbSame = 0; adbLast = null; adbAutoAsked = false;
        st = null; tvOn = null; tvApp = null; CastService.tvApp = null; pairState = "idle"; samState = "";
        adbSt = null;                                                // now-playing came from this TV
        tvVol = -1; tvVolMax = -1;                                   // and the volume
        reachable = null; pathMs = -1;
        probeMiss.clear(); ownMiss.clear(); remoteSeen = false; remoteMiss = 0;
    }

    private void selectHost(String h, String name) {
        if (h.equals(host)) return;
        leaveTv();
        host = h;
        devName = name;
        tilesId = name;
        Adb.choose(h);
        prefs.edit().putString("host", h).putString("name", name).remove("host_id").apply();   // selectDevice sets the id
        learnTilesTv();
        buildApps();                                                   // this TV's own tiles
        maybeSetup();
        // (the remote no longer lives in the shade)
        connectDevice();
        if (!ir.handles(h)) atv.adopt(h);                              // paired at home → paired here too
        probeDelay = PROBE_MIN; main.removeCallbacks(probe); main.post(probe);
        if (pendingAutoCast && link != null) { pendingAutoCast = false; castLink(link, linkTitle); }
        if (pendingLocal != null) castLocal(pendingLocal, pendingLocalType);
        sync();
    }

    // ================================================================ several TVs

    /** TVs added by IP, and the chosen ones the search found (keepChosen), are stored as a JSON array [{name, host, id?}] in prefs "manual" (id: the Cast id). */
    private List<Discovery.Device> manualDevices() {
        List<Discovery.Device> out = new ArrayList<>();
        List<JSONObject> l = Saved.list(prefs.getString("manual", "[]"), "host");
        if (l != null) for (JSONObject o : l)
            out.add(new Discovery.Device(o.optString("name", o.optString("host")), o.optString("host"), "manual",   // model "manual" marks them
                    Discovery.castId(o.optString("id", null))));
        return out;
    }

    private void saveManual(List<Discovery.Device> list) {
        org.json.JSONArray a = new org.json.JSONArray();
        java.util.Set<String> hosts = new java.util.HashSet<>();
        for (Discovery.Device d : list) {
            if (!hosts.add(d.host)) continue;                           // one entry per address
            try {
                org.json.JSONObject o = new org.json.JSONObject().put("name", d.name).put("host", d.host);
                if (d.id != null) o.put("id", d.id);
                a.put(o);
            } catch (Exception ignored) {}
        }
        prefs.edit().putString("manual", a.toString()).apply();   // survives app restarts
    }

    /** A TV added by IP whose Cast id discovery now finds at another address (the router gave it
     *  a new one): its saved address follows, so it isn't listed twice, once offline. */
    private List<Discovery.Device> followMoved(List<Discovery.Device> manual, List<Discovery.Device> found) {
        boolean moved = false;
        for (int k = 0; k < manual.size(); k++) {
            Discovery.Device m = manual.get(k);
            if (m.id == null || Tailnet.isTailnetHost(m.host)) continue;   // a tailnet address is for away from home
            for (Discovery.Device d : found)
                if (m.id.equals(d.id) && !m.host.equals(d.host)) {
                    Diag.log("scan", "added TV moved: " + m.host + " → " + d.host);
                    RemoteWidget.moved(this, m.host, d.host);              // a widget set up for it follows
                    manual.set(k, new Discovery.Device(m.name, d.host, m.model, m.id));
                    moved = true;
                    break;
                }
        }
        if (moved) saveManual(manual);
        return manual;
    }

    /** Discovered TVs first, then manual ones that discovery didn't see (no duplicates by address). */
    private List<Discovery.Device> withManual(List<Discovery.Device> found) { return merge(found, links.known(), manualDevices(), names()); }

    private List<Discovery.Device> merge(List<Discovery.Device> found, List<Discovery.Device> known, List<Discovery.Device> manual, org.json.JSONObject names) {
        List<Discovery.Device> out = new ArrayList<>(found);
        List<Discovery.Device> extra = new ArrayList<>(known);           // Samsung / LG TVs seen before
        extra.addAll(followMoved(manual, found));
        extra.addAll(ir.devices());                                    // IR TVs (phones with an emitter)
        final java.util.Map<String, String> cast = new java.util.HashMap<>();
        for (Discovery.Device d : found) if (d.id != null) cast.put(d.host, d.id);
        extra.removeIf(m -> TvBook.twice(m.host, m.id, host, cast));   // at home: not its Tailscale address too
        for (Discovery.Device m : extra) {
            boolean seen = false;
            for (Discovery.Device d : out) if (d.host.equals(m.host)) seen = true;
            if (!seen) out.add(m);
        }
        return withNames(out, names);
    }

    // ---------------------------------------------------------------- names given in the chooser

    /** Names the person gave TVs in the chooser (prefs "tv_names", {key: name}), over what the TV
     *  calls itself. Key: the Cast id when there is one (it survives a new address), else the
     *  address. IR TVs keep their name in IrRemote. */
    private static final String NAMES = "tv_names";

    private static String nameKey(Discovery.Device d) { return d.id != null ? "id:" + d.id : "host:" + d.host; }

    private org.json.JSONObject names() {
        try { return new org.json.JSONObject(prefs.getString(NAMES, "{}")); } catch (Exception e) { return new org.json.JSONObject(); }
    }

    /** The given name: under the Cast id, else under the address — a TV renamed while the network
     *  showed it with its id is later listed from the saved ones without it. */
    private static String givenName(org.json.JSONObject n, Discovery.Device d) {
        String s = d.id != null ? n.optString("id:" + d.id, "") : "";
        return s.isEmpty() ? n.optString("host:" + d.host, "") : s;
    }

    private List<Discovery.Device> withNames(List<Discovery.Device> list, org.json.JSONObject n) {
        if (n.length() == 0) return list;
        List<Discovery.Device> out = new ArrayList<>(list.size());
        for (Discovery.Device d : list) {
            String given = ir.handles(d.host) ? "" : givenName(n, d);
            out.add(given.isEmpty() || given.equals(d.name) ? d : new Discovery.Device(given, d.host, d.model, d.id));
        }
        return out;
    }

    /** The TV has a name given in the chooser (one that "Reset" takes back). */
    private boolean renamed(Discovery.Device d) { return !ir.handles(d.host) && !givenName(names(), d).isEmpty(); }

    /** A TV renamed in the chooser (empty: back to its own name). Its tiles move with the name,
     *  and the header shows the new one at once. */
    private void renameTv(Discovery.Device d, String name) {
        String was = d.host.equals(host) && tilesId != null ? tilesId : displayName(d);   // the name its tiles are under
        name = name == null ? "" : name.trim();
        if (name.length() > 60) name = name.substring(0, 60);
        if (ir.handles(d.host)) {
            if (name.isEmpty()) return;                                  // an IR TV has no other name to go back to
            ir.rename(d.host, name);
        } else {
            org.json.JSONObject n = names();
            try {                                                    // under both keys, so either listing finds it
                n.remove("host:" + d.host);
                if (d.id != null) n.remove("id:" + d.id);
                if (!name.isEmpty()) { n.put(nameKey(d), name); n.put("host:" + d.host, name); }
            } catch (Exception ignored) {}
            prefs.edit().putString(NAMES, n.toString()).apply();
        }
        Diag.log("scan", "renamed " + d.host);
        devices = withManual(lastFound);
        for (Discovery.Device x : devices) if (x.host.equals(d.host)) {
            String now = displayName(x);
            moveTiles(was, now);
            if (x.host.equals(host)) {
                devName = now;
                tilesId = now;
                prefs.edit().putString("name", now).apply();
            }
        }
        DevicePicker.changed();
        sync();
    }

    /** The TV's own tiles and "seen" apps are kept under its name: they follow a rename. */
    private void moveTiles(String from, String to) {
        if (from == null || to == null || from.equals(to)) return;
        SharedPreferences.Editor e = prefs.edit();
        for (String k : new String[]{"apps:", "seen:"}) {
            String v = prefs.getString(k + from, null);
            if (v != null && !prefs.contains(k + to)) e.putString(k + to, v).remove(k + from);
        }
        e.apply();
    }

    // ---------------------------------------------------------------- TVs without a Cast id at a new address

    /** What ADB-only TVs (and TVs added by address without a Cast id) said about themselves:
     *  prefs "adb_ident", {host: "serial|mac,mac"} (TvMoves.Ident). */
    private static final String IDENTS = "adb_ident";
    private final java.util.Set<String> identAsked = java.util.concurrent.ConcurrentHashMap.newKeySet();
    private final java.util.Set<String> followTried = java.util.concurrent.ConcurrentHashMap.newKeySet();
    private final Map<String, TvMoves.Ident> identOf = new java.util.concurrent.ConcurrentHashMap<>();   // addresses asked in this run

    private synchronized org.json.JSONObject idents() {
        try { return new org.json.JSONObject(prefs.getString(IDENTS, "{}")); } catch (Exception e) { return new org.json.JSONObject(); }
    }

    private TvMoves.Ident savedIdent(String h) { return TvMoves.Ident.unpack(idents().optString(h, null)); }

    /** A TV saved by its address with nothing else to find it by (no Cast id, not IR, not Tailscale). */
    private boolean followable(String h) {
        if (h == null || ir.handles(h) || Tailnet.isTailnetHost(h)) return false;
        for (Discovery.Device d : manualDevices()) if (d.host.equals(h)) return d.id == null;
        return false;
    }

    /** Off the main thread, after an ADB command to h worked: learn once what h is. */
    private void learnIdent(String h) {
        if (!followable(h) || !identAsked.add(h)) return;
        try {
            TvMoves.Ident id = TvMoves.ident(sh(h, TvMoves.IDENT));
            if (id == null) return;
            synchronized (this) {
                org.json.JSONObject o = idents();
                if (id.pack().equals(o.optString(h, null))) return;
                o.put(h, id.pack());
                prefs.edit().putString(IDENTS, o.toString()).apply();
            }
            Diag.log("scan", h + ": known by " + (id.serial != null ? "serial" : "") + (id.serial != null && !id.macs.isEmpty() ? " + " : "") + (id.macs.isEmpty() ? "" : "MAC"));
        } catch (Exception e) { identAsked.remove(h); }
    }

    /** What the device at h says over ADB, never asking it "Allow debugging?"; null: nothing. */
    /** Off the main thread. What the device at `ip` says it is, asked without a prompt on its
     *  screen; null when it doesn't know this phone or says nothing. */
    private AdbWho adbWho(String ip) {
        if (demo) return null;
        try { return AdbWho.parse(adb.shellQuiet(ip, AdbWho.ASK)); } catch (Exception e) { return null; }
    }

    private TvMoves.Ident identAt(String h) {
        TvMoves.Ident c = identOf.get(h);
        if (c != null) return c;
        try {
            TvMoves.Ident id = TvMoves.ident(adb.shellQuiet(h, TvMoves.IDENT));
            if (id != null) identOf.put(h, id);
            return id;
        } catch (Exception e) { return null; }
    }

    /** The phone's neighbour table (address → MAC): Android up to 9 lets an app read it; newer ones
     *  give nothing, and then only ADB can tell. */
    private static Map<String, String> neighbours() {
        Map<String, String> out = new java.util.HashMap<>();
        try (java.io.InputStream in = new java.io.FileInputStream("/proc/net/arp")) {
            out.putAll(TvMoves.arp(new String(Cast.readAll(in), java.nio.charset.StandardCharsets.UTF_8)));
        } catch (Exception ignored) {}
        if (!out.isEmpty()) return out;
        try {
            Process p = new ProcessBuilder("ip", "neigh", "show").redirectErrorStream(true).start();
            try (java.io.InputStream in = p.getInputStream()) {
                out.putAll(TvMoves.neigh(new String(Cast.readAll(in), java.nio.charset.StandardCharsets.UTF_8)));
            }
            p.waitFor();
        } catch (Exception ignored) {}
        return out;
    }

    /** Off the main thread: the new address of the TV saved at h, or null. First the neighbour
     *  table, then the devices on this Wi‑Fi with network debugging on (`candidates`, or a sweep). */
    private String findMoved(String h, List<String> candidates) {
        TvMoves.Ident want = savedIdent(h);
        if (want == null) return null;
        String byMac = TvMoves.byMac(neighbours(), want, h);
        if (byMac != null) return byMac;
        if (candidates == null) candidates = adbSweep();
        java.util.Set<String> listed = new java.util.HashSet<>();
        for (Discovery.Device d : manualDevices()) listed.add(d.host);
        for (String c : candidates) {
            if (c.equals(h) || listed.contains(c)) continue;          // another saved TV is itself
            if (want.same(identAt(c))) return c;
        }
        return null;
    }

    /** The addresses of this Wi‑Fi (/24 around the phone) with port 5555 open, as the chooser finds
     *  them; not through a VPN or proxy that accepts every connection. */
    private List<String> adbSweep() {
        List<String> out = java.util.Collections.synchronizedList(new ArrayList<>());
        String own = Lan.ipv4();
        if (own == null || !Tailnet.honest(own)) return out;
        java.util.concurrent.ExecutorService pool = java.util.concurrent.Executors.newFixedThreadPool(TvFinder.AT_ONCE);
        for (String ip : TvFinder.around(own)) pool.execute(() -> { if (Tailnet.connectMs(ip, 5555, TvFinder.SWEEP_MS) >= 0) out.add(ip); });
        pool.shutdown();
        try { pool.awaitTermination(20, java.util.concurrent.TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
        pool.shutdownNow();
        return new ArrayList<>(out);
    }

    /** The chosen TV stopped answering: if it is one of these, look for it once at a new address. */
    private void followChosen(String h) {
        if (demo || !followable(h) || savedIdent(h) == null) return;
        String own = Lan.ipv4();
        // only in the TV's own network: on someone else's Wi-Fi (an office, a cafe) nothing is swept
        if (own == null || h.lastIndexOf('.') < 0 || !own.startsWith(h.substring(0, h.lastIndexOf('.') + 1))) return;
        if (!followTried.add(h)) return;
        bg(() -> {
            String to = findMoved(h, null);
            if (to != null) main.post(() -> moveTv(h, to));
        });
    }

    /** The chooser found network debugging at an address no card has: one of the saved TVs moved there? */
    private void adbFound(String ip) {
        if (demo) return;
        List<String> saved = new ArrayList<>();
        for (Discovery.Device d : manualDevices()) if (followable(d.host) && savedIdent(d.host) != null && !d.host.equals(ip)) saved.add(d.host);
        if (saved.isEmpty()) return;
        bg(() -> {
            TvMoves.Ident there = identAt(ip);
            if (there == null) return;
            for (String h : saved) {
                TvMoves.Ident want = savedIdent(h);
                if (want == null || !want.same(there)) continue;
                if (Tailnet.connectMs(h, 5555, 800) >= 0) return;         // still answers where it was: two of a kind
                main.post(() -> moveTv(h, ip));
                return;
            }
        });
    }

    private synchronized void forgetIdent(String h) {
        org.json.JSONObject o = idents();
        if (o.remove(h) != null) prefs.edit().putString(IDENTS, o.toString()).apply();
        identAsked.remove(h);
    }

    /** The saved TV at `from` is at `to` now: its entry, given name, what it said and settings move;
     *  if it was the chosen one, the choice follows. */
    private void moveTv(String from, String to) {
        List<Discovery.Device> manual = manualDevices();
        Discovery.Device moved = null;
        for (int k = 0; k < manual.size(); k++) {
            Discovery.Device m = manual.get(k);
            if (!m.host.equals(from)) continue;
            moved = new Discovery.Device(m.name, to, m.model, m.id);
            manual.set(k, moved);
        }
        if (moved == null) return;
        final Discovery.Device kept = moved;
        manual.removeIf(x -> x != kept && x.host.equals(to));        // added again at the new address meanwhile: one card
        Diag.log("scan", "added TV moved: " + from + " → " + to + " (ADB)");
        saveManual(manual);
        moveSaved(from, to);
        devices = withManual(lastFound);
        if (from.equals(host)) for (Discovery.Device d : devices) if (d.host.equals(to)) { selectDevice(d); break; }
        DevicePicker.changed();
        sync();
    }

    /** What is kept under a TV's address (its given name, what it said about itself, its fixed volume) goes to the new one. */
    private void moveSaved(String from, String to) {
        SharedPreferences.Editor e = prefs.edit();
        org.json.JSONObject n = names();
        if (n.has("host:" + from)) {
            try { n.put("host:" + to, n.optString("host:" + from)); n.remove("host:" + from); } catch (Exception ignored) {}
            e.putString(NAMES, n.toString());
        }
        synchronized (this) {
            org.json.JSONObject o = idents();
            if (o.has(from)) {
                try { o.put(to, o.optString(from)); o.remove(from); } catch (Exception ignored) {}
                e.putString(IDENTS, o.toString());
            }
        }
        if (prefs.getBoolean("vol_fixed_" + from, false)) e.putBoolean("vol_fixed_" + to, true).remove("vol_fixed_" + from);
        e.apply();
        followTried.remove(from);
        RemoteWidget.moved(this, from, to);                         // a widget set up for it follows
    }

    private boolean isManual(Discovery.Device d) { return "manual".equals(d.model) || IrRemote.MODEL.equals(d.model); }

    /** True when another TV in the list has exactly the same name. */
    private boolean nameClash(Discovery.Device d) {
        int n = 0;
        for (Discovery.Device x : devices) if (x.name.equals(d.name)) n++;
        return n > 1;
    }

    /** Name shown in the header/footer: adds the address when two TVs share a name. */
    private String displayName(Discovery.Device d) {
        return !nameClash(d) ? d.name : ir.handles(d.host) ? d.name + " (" + L.t("ИК") + ")" : d.name + " (" + d.host + ")";
    }

    /** The TV chooser (DevicePicker): a small window under the TV's name, searching at once. */
    private View setupAt;                                            // first steps, "Choose the TV": the list opens under these words, not over them

    private void openPicker() {
        DevicePicker.show(this, ui, setupDlg != null && setupAt != null ? setupAt : tvRow, new DevicePicker.Host() {
            public List<Discovery.Device> devices() { return devices; }
            public String current() { return host; }
            public boolean paired(String h) { return atv.paired(h); }
            public TvLinks links() { return links; }
            public boolean manual(Discovery.Device d) { return isManual(d); }
            public void select(Discovery.Device d) { tvPicked = true; selectDevice(d); }
            public void addByAddress(String text) { addByIp(text); }
            public void addAdbOnly(String h, String name) {
                Discovery.Device d = new Discovery.Device(name, h, "manual");
                List<Discovery.Device> manual = manualDevices();
                manual.removeIf(x -> x.host.equals(h));
                manual.add(d);
                saveManual(manual);
                devices = withManual(devices);
                tvPicked = true;
                selectDevice(d);
            }
            public void forget(Discovery.Device d) { forgetManual(d); }
            public boolean renamed(Discovery.Device d) { return MainActivity.this.renamed(d); }
            public void rename(Discovery.Device d, String name) { renameTv(d, name); }
            public void adbFound(String ip) { MainActivity.this.adbFound(ip); }
            public AdbWho adbWho(String ip) { return MainActivity.this.adbWho(ip); }
            public void rescan() {
                searchUntil = SystemClock.elapsedRealtime() + SEARCH_MS;
                discovery.stop(); discovery.start();
                links.discover(MainActivity.this::relist);
            }
            public void closed() { links.stopSearch(); }
            public void tailscaleHelp() { remoteAccess(); }
            public IrRemote ir() { return ir; }
            public void irChanged(Discovery.Device d) {
                devices = withManual(lastFound);
                if (d != null) { tvPicked = true; selectDevice(d); return; }
                for (Discovery.Device x : devices) if (x.host.equals(host)) {   // renamed: the header too
                    devName = displayName(x);
                    prefs.edit().putString("name", devName).apply();
                }
                sync();
            }
        });
    }

    /** Checks there is a Cast device or a Google TV remote at the address, asks the TV its
     *  name, saves and selects it. Takes LAN and tailnet addresses and MagicDNS names. */
    private void addByIp(String input) {
        HostInput.Result in = HostInput.parse(input);   // "192,168,1,50", spaces, leading zeros; never 127.x
        if (!in.ok()) { showError(L.t(in.error)); return; }
        final String ip = in.host;
        for (Discovery.Device d : devices)
            if (d.host.equals(ip) && !ir.handles(ip)) {            // already a card: that one, not a second copy
                Diag.log("scan", "add by address: " + ip + " is already listed as " + d.name);
                tvPicked = true;
                selectDevice(d);
                DevicePicker.close();
                return;
            }
        bg(() -> {
            try { addAt(ip); } catch (RuntimeException e) {         // never leave "Проверяю…" up for good
                Diag.log("scan", "add " + ip + ": " + e);
                main.post(() -> showError(L.f("Не удалось проверить %s. Попробуйте ещё раз.", ip)));
            }
        });
    }

    private static final int ADD_MS = 4000;

    /** addByIp's checks, off the main thread: everything is asked at once, and only an answer in the
     *  TV's own protocol counts (a VPN or a proxy may accept a connect to anything). */
    private void addAt(final String ip) {
        long end = SystemClock.elapsedRealtime() + ADD_MS;
        java.util.concurrent.FutureTask<String[]> said = new java.util.concurrent.FutureTask<>(() -> description(ip));
        new Thread(said, "tv-name").start();
        // 8009 = Google Cast; 6466 = the Android TV remote (a tailnet may reach only some ports)
        int who = TvFinder.first(ADD_MS, java.util.Arrays.asList(
                () -> links.probe(ip, ADD_MS - 300),
                () -> Tailnet.talksBackMs(ip, 8009, 3000) >= 0,
                () -> Tailnet.talksBackMs(ip, 6466, 3000) >= 0,
                () -> Tailnet.talksBackMs(ip, 5555, 3000) >= 0));
        if (who == 0) {                                // a Samsung or LG: its own remote, remembered there
            main.post(() -> {
                devices = withManual(lastFound);
                for (Discovery.Device d : devices) if (d.host.equals(ip)) { tvPicked = true; selectDevice(d); break; }
                DevicePicker.close();
                sync();
            });
            return;
        }
        if (who < 0) {
            String net = Lan.why(ip);                      // off: any address without a TV looks like that, so not said here
            final String why = net != null && !net.equals(L.t(Lan.TV_OFF)) ? net : L.f("По адресу %s нет ТВ, которым FlingPort умеет управлять.", ip);
            main.post(() -> showError(why));
            return;
        }
        String name = ip, id = null;
        // only network debugging answers (a box with its remote service off, a Fire TV): LIVE and
        // the ADB tools work with it, as with the ones the search finds
        boolean adbOnly = who == 3;
        if (adbOnly) {                                               // its own name, if it already knows this phone
            AdbWho w = adbWho(ip);
            name = w != null ? w.name : L.t("Устройство Android") + " " + ip;
        }
        else try {
            String[] d = said.get(Math.max(300, end - SystemClock.elapsedRealtime()), java.util.concurrent.TimeUnit.MILLISECONDS);
            if (d[0] != null) name = d[0];
            id = d[1];
        } catch (Exception ignored) {}   // keep the IP as the name
        final Discovery.Device d = new Discovery.Device(name, ip, "manual", id);
        main.post(() -> {
            List<Discovery.Device> manual = manualDevices();
            manual.removeIf(x -> x.host.equals(ip)                      // replace an older entry for the same address
                    || (d.id != null && d.id.equals(x.id)));            // or for the same TV at its old one
            manual.add(d);
            saveManual(manual);
            devices = withManual(devices);              // show it in the list right away
            tvPicked = true;
            selectDevice(d);
            DevicePicker.close();
        });
    }

    /** The TV's own name and Cast id (= mDNS "id": found again after a new address) from its DIAL device description. */
    private static String[] description(String ip) throws Exception {
        HttpURLConnection c = Lan.open(new URL("http://" + ip + ":8008/ssdp/device-desc.xml"));
        c.setConnectTimeout(3000); c.setReadTimeout(3000);
        String xml;
        try (Limit all = new Limit(c::disconnect, 9000); InputStream in = c.getInputStream()) {
            xml = new String(Cast.readAll(in), java.nio.charset.StandardCharsets.UTF_8);
        } finally { c.disconnect(); }
        Matcher name = Pattern.compile("<friendlyName>([^<]+)</friendlyName>").matcher(xml), id = Pattern.compile("<UDN>([^<]+)</UDN>").matcher(xml);
        return new String[]{name.find() ? name.group(1).trim() : null, id.find() ? Discovery.castId(id.group(1)) : null};
    }

    private void forgetManual(Discovery.Device d) {
        final boolean chosen = d.host.equals(host);
        if (chosen) leaveTv();                                     // while it is still known whose remote it is
        links.forget(d.host);                                      // a Samsung, LG, Roku…: back only when a search finds it
        forgotten++;
        if (ir.handles(d.host)) ir.forget(d.host);
        forgetIdent(d.host);                                       // what it said about itself goes too
        org.json.JSONObject given = names();                       // and its given name: the next TV at this address isn't it
        if (given.has("host:" + d.host)) {
            given.remove("host:" + d.host);
            prefs.edit().putString(NAMES, given.toString()).apply();
        }
        List<Discovery.Device> manual = manualDevices();
        manual.removeIf(x -> x.host.equals(d.host));
        saveManual(manual);
        kept = null;
        devices = withManual(lastFound);                           // discovered copies stay
        if (chosen) {
            List<String> left = new ArrayList<>();
            for (Discovery.Device x : devices) left.add(x.host);
            String next = TvBook.chosenAfter(d.host, d.host, left);
            host = null; devName = null;
            if (next == null) {                                    // no other TV is chosen for the person: the header asks
                Adb.choose(null);
                prefs.edit().remove("host").remove("name").remove("host_id").remove("host_link").apply();
            } else for (Discovery.Device x : devices) if (x.host.equals(next)) { selectDevice(x); break; }   // the device still found there
        }
        sync();
    }

    /** FlingPort has no VPN of its own: the app of Tailscale, ZeroTier or NetBird puts the phone on that network. */
    private void remoteAccess() {
        String title = L.t("Удалённый доступ");
        Tailnet.Net net = Tailnet.installed(this);
        if (net == null) {
            Tailnet.Net[] all = Tailnet.Net.values();
            String[] names = new String[all.length + 1];
            Runnable[] go = new Runnable[all.length + 1];
            for (int i = 0; i < all.length; i++) {
                final Tailnet.Net n = all[i];
                names[i] = L.f("Установить %s", n.title);
                go[i] = () -> n.openStore(this);
            }
            names[all.length] = L.t("Отмена");
            ui.ask(this, title,
                    L.t("Чтобы управлять ТВ вне дома, выберите сеть и установите её на телефон и на домашний компьютер. Все три бесплатны для дома."),
                    null, names, go);
        } else if (net != Tailnet.Net.TAILSCALE) {
            ui.ask(this, title, L.f("Включите %s и добавьте ТВ по его адресу в этой сети.", net.title),
                    null, new String[]{L.t("Добавить по адресу…"), L.f("Открыть %s", net.title), L.t("Отмена")},
                    new Runnable[]{DevicePicker::add, () -> net.open(this), null});
        } else {
            ui.ask(this, title,
                    Lan.tailscale()
                            ? L.t("Tailscale включён. Добавьте ТВ по адресу из Tailscale.")
                            : L.t("Tailscale выключен. Включите его, чтобы управлять телевизором вне дома."),
                    null, new String[]{L.t("Добавить по адресу…"), L.f("Открыть %s", net.title), L.t("Отмена")},
                    new Runnable[]{DevicePicker::add, () -> net.open(this), null});
        }
    }

    // ================================================================ playback actions

    private void togglePlay() {
        if (tvMedia()) {
            tvKey(Atv.PLAY_PAUSE);
            adbSt.elapsed = adbSt.elapsedNow(); adbSt.updatedAt = SystemClock.elapsedRealtime();
            adbSt.state = adbSt.playing() ? "PAUSED" : "PLAYING";
            adbNext = 0; main.postDelayed(this::pollAdb, 1200);
            sync(); return;
        }
        if (st == null) return;
        if (paired() || (st.stuck() && adbOk())) { tvKey(Atv.PLAY_PAUSE); return; }
        if (st.stuck()) { showError(L.t("Для паузы нажмите «Связать» ниже.")); return; }
        if (st.playing()) cast.pause(); else cast.play();
        st = cast.status();   // Cast updates its status optimistically without onStatus
        sync();
    }

    private void seek(int s) {
        Cast.Status v = view();
        if (v == null) return;
        if (v.noTime) {                                              // from where isn't known: presses, not a second
            if (!paired() && !adbOk()) { showError(L.t("Для перемотки нажмите «Связать» ниже.")); return; }
            seekKeys(Math.round(s / 10f), v.playing());
            return;
        }
        double target = Math.max(0, v.elapsedNow() + s);
        if (v.duration > 0) target = Math.min(target, v.duration);
        seekTo(target);
    }

    /** A Cast session playing the same thing seeks to the exact second. Its own position can be
     *  wrong (YouTube started from a phone reports ~0 s), so the target comes from the TV (view()),
     *  else seeking "+30 s" jumped back to the start. */
    private boolean castSeeks(Cast.Status v) {
        // Only FlingPort's own cast: YouTube's Cast session on these TVs jumps to 0:00 and pauses on SEEK
        return st != null && v == st && st.hasMedia() && !st.stuck() && !ytOnTv(st);
    }

    /** n presses of fast-forward (n > 0) or rewind, then Play: YouTube on the TV treats them as
     *  scrubbing (paused) and jumps only on Play. One ADB command for all. */
    private void seekKeys(int n, boolean resume) {
        if (n == 0) return;
        final int code = n > 0 ? Atv.FFWD : Atv.REWIND, k = Math.min(Math.abs(n), 60);
        final String h = host;
        if (!fast.ready(h) && !paired() && adbOk() && h != null) {
            StringBuilder cmd = new StringBuilder("input keyevent");
            for (int i = 0; i < k; i++) cmd.append(' ').append(code);
            bg(() -> {
                try {
                    adb.shell(h, cmd.toString());
                    if (resume) { Thread.sleep(900); adb.shell(h, "input keyevent 126"); }   // Play applies the jump
                } catch (Exception ignored) {}
            });
        } else if (fast.ready(h)) {                                    // the open channel: the presses at once
            for (int i = 0; i < k; i++) tvKey(code);
            if (resume) main.postDelayed(() -> { if (h.equals(host)) tvKey(126); }, 900);      // Play applies the jump
        } else {
            for (int i = 0; i < k; i++) tvKey(code);
            if (resume) tvKey(126);
        }
        adbNext = 0; main.postDelayed(this::pollAdb, 1500);
    }

    /** Seek to a second: exactly over Cast when it plays this; else by presses on the TV. */
    private void seekTo(double target) {
        Cast.Status v = view();
        if (v == null) return;
        if (ytOnTv(v) && ytExact()) { ytDo(() -> yt.seekTo(target)); return; }   // to the second
        if (castSeeks(v)) {
            cast.seekTo(target);
            adbNext = 0; main.postDelayed(this::pollAdb, 1500);
            return;
        }
        if (tvMedia() || v.stuck()) {
            if (!paired() && !adbOk()) { showError(L.t("Для перемотки нажмите «Связать» ниже.")); return; }
            seekKeys((int) Math.round((target - v.elapsedNow()) / 10.0), v.playing());
            return;
        }
        cast.seekTo(target);
    }

    private final Runnable seekNow = () -> {
        Cast.Status v = view();
        if (v != null && v.duration > 0) seekTo(v.duration * nowProg.value / 100.0);
    };

    private void copyLink() {
        Cast.Status v = view();
        if (v == null || v.contentId == null) return;
        String url = "https://youtu.be/" + v.contentId + (v.noTime ? "" : "?t=" + (int) v.elapsedNow());
        android.content.ClipboardManager cb = getSystemService(android.content.ClipboardManager.class);
        if (cb != null) cb.setPrimaryClip(android.content.ClipData.newPlainText("YouTube", url));
        say(L.t(v.noTime ? "Ссылка скопирована." : "Ссылка с текущим моментом скопирована."));
    }

    private static String speedLabel(double r) {
        String n = r == Math.rint(r) ? String.valueOf((int) r) : String.valueOf(r).replace('.', ',');
        return n + "×";
    }

    private void askSpeed() {
        final double[] rates = {0.5, 0.75, 1, 1.25, 1.5, 2};
        String[] labels = new String[rates.length + 1];
        Runnable[] acts = new Runnable[rates.length + 1];
        for (int i = 0; i < rates.length; i++) {
            final double r = rates[i];
            labels[i] = speedLabel(r);
            acts[i] = () -> {
                if (ytOnTv(view()) && ytExact()) { ytDo(() -> yt.speed(r)); xSpeed.setText(speedLabel(r)); }
                else { cast.setRate(r); st = cast.status(); sync(); }
            };
        }
        labels[rates.length] = L.t("Отмена");
        ui.ask(this, L.t("Скорость"), null, null, labels, acts);
    }

    static final java.util.regex.Pattern VOL_GET = java.util.regex.Pattern.compile("volume is (\\d+) in range \\[0\\.\\.(\\d+)\\]");
    private final LevelWalk volWalk = new LevelWalk();            // the slider's latest value, 0..100

    /** HDMI-CEC "fixed volume": the box's own level stays at its top and its volume keys go to the
     *  TV over CEC. The keys work; a level to show on a slider doesn't exist. */
    private boolean volFixed(String h) { return h != null && prefs.getBoolean("vol_fixed_" + h, false); }
    private final java.util.Set<String> volSetRefused = java.util.Collections.synchronizedSet(new java.util.HashSet<>());   // hosts whose shell may not --set (Android 14+)

    /** The TV's own volume (0..100 on the slider) over ADB: absolute, works for any app.
     *  One worker at a time walks to the latest value: it reads the TV's level before every
     *  step, so the direction always comes from the TV, never from an older reading, and
     *  overlapping walks can't add up. */
    private void setTvVolume(int pct) {
        final String h = host;
        if (h == null) return;
        if (!volWalk.start(h, pct)) return;
        final int no = tvNo, run = volWalk.run(h);
        bg(() -> {
            int cur = -1, max = -1, stuck = 0, tried = pct;
            boolean left = false;                                  // there, and no longer busy
            try {
                for (int w; !left && !volFixed(h) && (w = volWalk.want(h, run)) >= 0; ) {   // Fling Agent sets it in one go
                    final int[] at = agent.volume(h, tried = w);
                    if (at == null) break;
                    cur = at[0]; max = at[1];
                    main.post(() -> { if (no == tvNo) { tvVol = at[0]; tvVolMax = at[1]; } });
                    left = volWalk.finish(h, run, w);                // false: the slider moved meanwhile
                }
                for (int round = 0; !left && round < 60 && stuck < 3; round++) {
                    java.util.regex.Matcher m = VOL_GET.matcher(sh(h, "cmd media_session volume --stream 3 --get"));
                    if (!m.find()) { Diag.log("vol", "no level from " + h); break; }
                    int was = cur;
                    cur = Integer.parseInt(m.group(1));
                    max = Integer.parseInt(m.group(2));
                    final int lv = cur, mx = max;
                    main.post(() -> { if (no == tvNo) { tvVol = lv; tvVolMax = mx; } });
                    int want = volWalk.want(h, run);
                    if (want < 0) break;                             // another TV is chosen
                    tried = want;
                    int level = AudioChain.raw(want, max);
                    if (level == cur) { left = volWalk.finish(h, run, want); continue; }
                    stuck = was == cur ? stuck + 1 : 0;              // keys that change nothing: stop, don't keep pressing
                    if (!volSetRefused.contains(h)) {
                        m = VOL_GET.matcher(sh(h, "cmd media_session volume --stream 3 --set " + level
                                + "; cmd media_session volume --stream 3 --get"));
                        if (m.find() && Integer.parseInt(m.group(1)) != cur) { stuck = 0; continue; }
                        volSetRefused.add(h);                         // Android 14 refuses --set from the shell (AUDIO_MEDIA_VOLUME)
                        Diag.log("vol", h + ": --set refused, volume keys");
                        cur = -1;
                        continue;                                     // that took a while: the slider may be lower by now
                    }
                    int n = Math.min(Math.abs(level - cur), 3);        // a few keys, then look again: the TV drops keys sent too fast
                    StringBuilder k = new StringBuilder("input keyevent");
                    for (int i = 0; i < n; i++) k.append(level > cur ? " 24" : " 25");
                    sh(h, k.toString());
                    Thread.sleep(120);
                }
            } catch (Exception e) {
                Diag.log("vol", "set: " + e);
            }
            final int now = cur, top = max, asked = tried;
            final boolean dead = stuck >= 3;
            main.post(() -> {
                int next = volWalk.giveUp(h, run, asked);              // -1 also for one that got there
                if (no != tvNo) return;                                // another TV is chosen
                if (dead && top > 0 && now == top && !volFixed(h)) {   // keys go out, the box's level stays at the top
                    prefs.edit().putBoolean("vol_fixed_" + h, true).apply();
                    Diag.log("vol", h + ": fixed volume (HDMI-CEC), slider hidden; volume keys go to the TV");
                }
                Diag.log("vol", "want " + asked + "%: " + now + " of " + top + (dead ? " (keys change nothing)" : ""));
                if (!dead && next >= 0) setTvVolume(next);             // the slider moved while the last steps went
                else sync();
            });
        });
    }

    private final Runnable sendVolume = () -> {
        if (volPending < 0) return;
        TvLink k = own();
        if (k != null && k.volume(host) >= 0) k.setVolume(host, volPending);   // the TV's own remote knows its volume (LG)
        else if (k != null && (st == null || st.volume < 0)) {}                // its link has just dropped: not to anything else
        else if (adbOk() && !isSamsung()) setTvVolume(volPending);             // the TV's volume, whatever plays
        else if (atv.volume(host) != null) walkAtv(volPending);               // no ADB: the remote session tells the level
        else { cast.setVolume(volPending); st = cast.status(); }
        volPending = -1;
    };

    private final LevelWalk atvWalk = new LevelWalk();

    /** The device's own level (0–100 of its scale) with no ADB: its volume keys over the remote
     *  session, a few at a time, reading back the level it tells (RemoteSetVolumeLevel). */
    private void walkAtv(int pct) {
        final String h = host;
        if (h == null || !atvWalk.start(h, pct)) return;
        final int run = atvWalk.run(h);
        bg(() -> {
            int last = -1, stuck = 0, tried = pct;
            try {
                for (int round = 0, w; round < 80 && stuck < 4 && (w = atvWalk.want(h, run)) >= 0; round++) {
                    int[] v = atv.volume(h);
                    if (v == null) break;
                    tried = w;
                    int want = AudioChain.raw(w, v[1]);
                    if (v[0] == want) {
                        if (atvWalk.finish(h, run, w)) break;
                        continue;                                    // the slider moved meanwhile
                    }
                    stuck = v[0] == last ? stuck + 1 : 0;          // keys that change nothing: stop
                    last = v[0];
                    atv.key(h, want > v[0] ? Atv.VOL_UP : Atv.VOL_DOWN);
                    // the TV drops keys sent faster; one that tells its level late gets no key too many
                    for (int ms = 0; ms < 900; ms += 50) {
                        int[] n = atv.volume(h);
                        if (ms >= 300 && (n == null || n[0] != v[0])) break;
                        Thread.sleep(50);
                    }
                }
            } catch (InterruptedException ignored) {}
            final int asked = tried;
            final boolean dead = stuck >= 4;
            main.post(() -> {
                int next = atvWalk.giveUp(h, run, asked);
                if (!dead && next >= 0 && atv.volume(h) != null) walkAtv(next);
                else sync();
            });
        });
    }

    @Override public void onVolume() { main.post(() -> { sync(); }); }

    @Override public boolean onKeyDown(int code, KeyEvent e) {
        if (blocked) return super.onKeyDown(code, e);
        if ((code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) && ir.handles(host) && volKeys()) {
            if (e.getRepeatCount() == 0) ir.down(host, code == KeyEvent.KEYCODE_VOLUME_UP ? Atv.VOL_UP : Atv.VOL_DOWN);   // held: IR repeats
            return true;
        }
        if ((code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) && host != null && volKeys()) {
            boolean up = code == KeyEvent.KEYCODE_VOLUME_UP;
            if (paired() || adbOk() || volNet() != null) tvKey(up ? Atv.VOL_UP : Atv.VOL_DOWN);
            else if (st != null && st.volume >= 0) {
                int v = Math.max(0, Math.min(100, (volPending >= 0 ? volPending : st.volume) + (up ? 5 : -5)));
                volPending = v;
                castVol.set(v);
                castVolNum.setText(v + "%");
                main.removeCallbacks(sendVolume);
                main.postDelayed(sendVolume, 150);
            } else return super.onKeyDown(code, e);
            return true;
        }
        return super.onKeyDown(code, e);
    }

    @Override public boolean onKeyUp(int code, KeyEvent e) {
        if (blocked) return super.onKeyUp(code, e);
        if ((code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) && ir.handles(host) && volKeys()) { ir.up(); return true; }
        if ((code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) && host != null && volKeys()
                && (paired() || adbOk() || volNet() != null || (st != null && st.volume >= 0))) return true;
        return super.onKeyUp(code, e);
    }

    private boolean volKeys() { return prefs.getBoolean("volKeys", true); }

    // ================================================================ voice

    @Override public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        if (blocked || req == REQ_NOTIFY) return;   // without it the playback controls just stay hidden
        if (req == REQ_SPEAKER_MIC) {
            speakerPending();
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED && speakerHost != null) speakerStart(speakerHost, speakerGame);
            else showError(L.t("Без доступа к записи звука Android не отдаёт звук музыки и игр."), micFix());
            return;
        }
        if (req == REQ_MIC && res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) dictation().start();
        else if (req == REQ_MIC) showError(L.t("Без доступа к микрофону голосовой ввод не работает."), micFix());
    }

    private Dictation dictation() {
        if (dictation == null) dictation = new Dictation(this, new Dictation.Listener() {
            @Override public void onState(boolean on) { voice = on; sync(); }
            @Override public void onPartial(String text) {          // shown on the phone only: the TV gets the final text
                typeClearing = true;
                typeEdit.setText(text);
                typeEdit.setSelection(text.length());
                typeClearing = false;
            }
            @Override public void onText(String text) {
                typeClearing = true;
                typeEdit.setText("");
                typeClearing = false;
                typed.clear();
                typeOnTv(text);
            }
            @Override public void onError(String message) {
                typeClearing = true;
                typeEdit.setText("");
                typeClearing = false;
                showError(message);
            }
        });
        return dictation;
    }

    /** Starts listening, or stops it. Also a click without a touch: TalkBack's double tap, a keyboard. */
    private void micPress() {
        if (voice) dictation().stop();
        else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
        else dictation().start();
    }

    /** Hold to talk; a short tap starts it and the recognizer stops at a pause. */
    private boolean micTouch(View v, MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                v.setPressed(true);
                v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
                micDown = SystemClock.uptimeMillis();
                micWasOn = voice;
                micPress();
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                v.setPressed(false);
                if (!micWasOn && voice && SystemClock.uptimeMillis() - micDown > 400) dictation().stop();
                return true;
        }
        return true;
    }

    // ================================================================ images / oEmbed

    interface StrCb { void on(String s); }

    private void fetchYoutubeTitle(String id, StrCb cb) {
        if (ytTitles.containsKey(id)) { cb.on(ytTitles.get(id)); return; }
        bg(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL("https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=" + id).openConnection();
                c.setConnectTimeout(5000);
                c.setReadTimeout(5000);
                try (InputStream in = c.getInputStream()) {
                    JSONObject o = new JSONObject(new String(Cast.readAll(in), "UTF-8"));
                    String t = o.optString("title", null);
                    String a = o.optString("author_name", null);
                    main.post(() -> {
                        ytTitles.put(id, t);
                        if (a != null) ytTitles.put(id + "#author", a);
                        cb.on(t);
                    });
                }
            } catch (Exception ignored) {}
        });
    }

    private void loadImage(String url, Ui.Artwork into) {
        if (url == null) { into.url = null; into.setBitmap(null); return; }
        if (url.equals(into.url)) return;
        into.url = url;
        Bitmap cached = images.get(url);
        into.setBitmap(cached);
        if (cached != null) return;
        bg(() -> {
            try {
                HttpURLConnection c = Lan.fetch(new URL(url));          // a cover may live on a server at home
                c.setConnectTimeout(6000);
                c.setReadTimeout(8000);
                try (InputStream in = c.getInputStream()) {
                    Bitmap b = BitmapFactory.decodeStream(in);
                    if (b != null) main.post(() -> {
                        images.put(url, b);
                        if (url.equals(into.url)) into.setBitmap(b);
                    });
                }
            } catch (Exception ignored) {}
        });
    }

    // ================================================================ UI construction

    // ================================================================ arranging the remote

    // ================================================================ the person's own keys

    private CustomKeys custom = new CustomKeys();
    private LinearLayout customGrid;

    private void saveCustom() {
        prefs.edit().putString("custom_keys", custom.toString()).apply();
        buildCustom();
    }

    /** The grid: each key a round button with its name under it, then "+". Empty: one line that
     *  says what it is, and "+". Tap: run it; long press: rename / move / remove. */
    private void buildCustom() {
        if (customGrid == null) return;
        customGrid.removeAllViews();
        final int cols = lay.cols == 0 ? (narrow() ? 3 : 4) : narrow() ? Math.min(3, lay.cols) : lay.cols;
        final int ks = Math.round(52 * RemoteLayout.SIZE[lay.size]);
        if (custom.keys.isEmpty() && !editLayout) return;
        if (custom.keys.isEmpty()) {
            TextView hint = ui.text(L.t("Добавьте кнопку — «+»"),
                    13, ui.mute, false);
            customGrid.addView(hint, ui.margins(Ui.lp(-1, -2), 2, 0, 2, 10));
        }
        int n = custom.keys.size() + (editLayout && custom.keys.size() < CustomKeys.MAX ? 1 : 0);
        LinearLayout r = null;
        for (int i = 0; i < n; i++) {
            if (i % cols == 0) {
                r = ui.row();
                r.setGravity(Gravity.TOP);
                customGrid.addView(r, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 0 : 10, 0, 0));
            }
            LinearLayout cell = ui.col();
            cell.setGravity(Gravity.CENTER_HORIZONTAL);
            View key;
            TextView name;
            if (i < custom.keys.size()) {
                final int idx = i;
                final CustomKeys.Key k = custom.keys.get(i);
                String word = k.icon.isEmpty() ? shortWord(k) : null;
                key = ui.remoteKey(k.icon.isEmpty() ? null : k.icon, word, ks, Ui.K_KEY, v -> { if (editLayout) customMenu(idx); else runCustom(k); });
                key.setOnLongClickListener(v -> { customMenu(idx); return true; });
                key.setContentDescription(k.label);
                name = ui.text(k.label, 12, ui.fgA(0.7f), false);
            } else {
                key = ui.remoteKey(null, "+", ks, Ui.K_KEY, v -> addCustom());
                ((TextView) ((FrameLayout) key).getChildAt(0)).setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, ks * 0.42f);
                key.setContentDescription(L.t("Добавить кнопку"));
                name = ui.text(L.t("Добавить"), 12, ui.mute, false);
            }
            cell.addView(key, Ui.lp(ui.dp(ks), ui.dp(ks)));
            name.setSingleLine(true);
            name.setEllipsize(TextUtils.TruncateAt.END);
            name.setGravity(Gravity.CENTER);
            cell.addView(name, ui.margins(Ui.lp(-1, -2), 0, 5, 0, 0));
            r.addView(cell, Ui.lpW(1));
        }
        for (int i = n % cols == 0 ? cols : n % cols; i < cols; i++) r.addView(new android.widget.Space(this), Ui.lpW(1));   // the last row keeps the columns
    }

    /** A key without a glyph shows a short word: "OK", "5", "CH+", the first letters of its name. */
    private static String shortWord(CustomKeys.Key k) {
        String l = k.label.trim();
        if ("k".equals(k.kind)) {
            switch (k.value) {
                case "166": return "CH+";
                case "167": return "CH−";
                case "183": return "●";
                case "184": return "●";
                case "185": return "●";
                case "186": return "●";
            }
        }
        if (l.length() <= 3) return l;
        return "v".equals(k.kind) ? k.value + "%" : l.substring(0, 2);
    }

    private void runCustom(CustomKeys.Key k) {
        if (host == null) { showError(L.t("Устройство не выбрано")); return; }
        switch (k.kind) {
            case "k": tvKey(Integer.parseInt(k.value)); break;
            case "a":
                if (SamsungProto.parseLink(k.value) != null) launchTile(new String[]{k.label, k.value, ""});
                else launchTile(new String[]{k.label, "", k.value});
                break;
            case "t": typeOnTv(k.value); break;
            case "v": {
                int v = Integer.parseInt(k.value);
                AudioChain.Hop m = host == null ? null : chain().main;
                if (m != null && m.via == AudioChain.VIA_NET) walkBehind(m.host, v);   // the TV / receiver behind the box: there at once
                else { volPending = v; main.removeCallbacks(sendVolume); main.post(sendVolume); }
                break;
            }
            default:
        }
    }

    private void customMenu(int idx) {
        List<String> names = new ArrayList<>();
        List<Runnable> acts = new ArrayList<>();
        names.add(L.t("Удалить")); acts.add(() -> { custom.keys.remove(idx); saveCustom(); });      // first: drawn apart, in red
        names.add(L.t("Переименовать")); acts.add(() -> renameCustom(idx));
        if (idx > 0) { names.add(L.t("Сдвинуть левее")); acts.add(() -> { custom.move(idx, -1); saveCustom(); }); }
        if (idx < custom.keys.size() - 1) { names.add(L.t("Сдвинуть правее")); acts.add(() -> { custom.move(idx, 1); saveCustom(); }); }
        names.add(L.t("Отмена")); acts.add(null);
        ui.askRisky(this, custom.keys.get(idx).label, null, null, names.toArray(new String[0]), acts.toArray(new Runnable[0]));
    }

    private void renameCustom(int idx) {
        final CustomKeys.Key k = custom.keys.get(idx);
        final EditText e = ui.field(L.t("Название"), false);
        e.setText(k.label);
        e.setSelection(e.length());
        ui.ask(this, L.t("Название кнопки"), null, e, new String[]{L.t("Сохранить"), L.t("Отмена")}, new Runnable[]{() -> {
            String t = e.getText().toString().trim();
            if (!t.isEmpty()) { k.label = t.length() > 24 ? t.substring(0, 24) : t; saveCustom(); }
        }, null});
    }

    /** "+": the catalogue by group, then apps from the TV, text and a volume level. */
    private void addCustom() {
        LinearLayout col = ui.col();
        final android.app.Dialog[] dlg = new android.app.Dialog[1];
        for (CustomKeys.Choice[] g : CustomKeys.GROUPS) {
            col.addView(pickerHeader(L.t(g[0].label)));
            LinearLayout grid = null;
            for (int i = 1; i < g.length; i++) {
                if ((i - 1) % 3 == 0) { grid = ui.row(); col.addView(grid, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6)); }
                final CustomKeys.Choice c = g[i];
                TextView chip = ui.chip(L.t(c.label), v -> {
                    if (dlg[0] != null) dlg[0].dismiss();
                    custom.add(new CustomKeys.Key("k", String.valueOf(c.code), L.t(c.label), c.icon));
                    saveCustom();
                });
                chip.setSingleLine(true);
                chip.setEllipsize(TextUtils.TruncateAt.END);
                chip.setGravity(Gravity.CENTER);
                ui.reach(col, chip);
                grid.addView(chip, ui.margins(Ui.lpW(1), 3, 0, 3, 0));
            }
            for (int i = (g.length - 1) % 3; i != 0 && i < 3; i++) grid.addView(new android.widget.Space(this), ui.margins(Ui.lpW(1), 3, 0, 3, 0));
        }
        col.addView(pickerHeader(L.t("Другое")));
        col.addView(ui.row(L.t("Приложение"), "tv_play", null, false, v -> { dlg[0].dismiss(); addCustomApp(); }));
        col.addView(ui.row(L.t("Свой текст"), "send", null, false, v -> { dlg[0].dismiss(); addCustomText("", null); }));
        col.addView(ui.row(L.t("Громкость на уровень"), "spk_wave", null, false, v -> { dlg[0].dismiss(); addCustomVolume("", null); }));
        android.widget.ScrollView sv = new android.widget.ScrollView(this) {
            @Override protected void onMeasure(int w, int hs) {
                super.onMeasure(w, Ui.listHeight(this, 0.6f, hs));
            }
        };
        sv.addView(col);
        dlg[0] = ui.ask(this, L.t("Добавить кнопку"), null, sv, new String[]{L.t("Отмена")}, new Runnable[]{null});
    }

    private TextView pickerHeader(String t) {
        TextView h = ui.label(t);
        h.setPaddingRelative(ui.dp(4), ui.dp(12), 0, ui.dp(6));
        return h;
    }

    private void addCustomApp() {
        List<String[]> list = apps();
        if (list.isEmpty()) { say(L.t("Сначала добавьте приложение на плитки.")); return; }
        LinearLayout col = ui.col();
        final android.app.Dialog[] dlg = new android.app.Dialog[1];
        for (String[] a : list) {
            final String what = !a[2].isEmpty() ? a[2] : SamsungProto.parseLink(a[1]) != null ? a[1] : null;
            if (what == null) continue;
            col.addView(ui.row(a[0], "tv_play", null, false, v -> {
                dlg[0].dismiss();
                for (CustomKeys.Key k : custom.keys)
                    if (k.kind.equals("a") && k.value.equals(what)) { say(L.f("Уже на пульте: %s", k.label)); return; }
                custom.add(new CustomKeys.Key("a", what, a[0], ""));
                saveCustom();
            }));
        }
        dlg[0] = ui.ask(this, L.t("Приложение"), null, col, new String[]{L.t("Отмена")}, new Runnable[]{null});
    }

    /** named, wrong: asked again, with the name typed before and what was missing. */
    private void addCustomText(String named, String wrong) {
        final EditText text = ui.field(L.t("Введите текст"), false);
        final EditText name = ui.field(L.t("Название кнопки"), false);
        name.setText(named);
        LinearLayout col = ui.col();
        col.addView(text);
        col.addView(name, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        ui.ask(this, L.t("Свой текст"), wrong != null ? wrong : L.t("Кнопка напечатает его на ТВ."), col,
                new String[]{L.t("Добавить"), L.t("Отмена")}, new Runnable[]{() -> {
                    String t = text.getText().toString();
                    String n = name.getText().toString().trim();
                    if (t.isEmpty()) { addCustomText(n, L.t("Введите текст, который напечатает кнопка.")); return; }
                    custom.add(new CustomKeys.Key("t", t, n.isEmpty() ? (t.length() > 12 ? t.substring(0, 12) + "…" : t) : n, "send"));
                    saveCustom();
                }, null});
    }

    private void addCustomVolume(String typed, String wrong) {
        final EditText lvl = ui.field("20", false);
        lvl.setText(typed);
        lvl.setSelection(lvl.length());
        lvl.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        ui.ask(this, L.t("Громкость на уровень"), wrong != null ? wrong : L.t("От 0 до 100."), lvl,
                new String[]{L.t("Добавить"), L.t("Отмена")}, new Runnable[]{() -> {
                    String v = lvl.getText().toString().trim();
                    if (!CustomKeys.valid("v", v)) { addCustomVolume(v, L.t("Нужно число от 0 до 100.")); return; }
                    custom.add(new CustomKeys.Key("v", v, L.f("Громкость %s", v), "spk_wave"));
                    saveCustom();
                }, null});
    }

    /** The remote as the person arranged it (prefs "remote_layout"); RemoteLayout validates it. */
    private RemoteLayout lay = new RemoteLayout();
    /** Arranging now (the pencil): PanelBoard, the remote as a picture, stands in the place of the blocks. */
    private boolean editLayout;
    /** The block opened on the board (the tiles or the own keys), or null. */
    private String openBlock;
    /** The layout before arranging began: Back puts it back. */
    private RemoteLayout layBefore;
    /** With it: the tiles ({their pref, its value or null}) and the person's own keys. */
    private String[] tilesBefore;
    private String customBefore;
    private LinearLayout editPanel, blocksBox, volKeysRow;
    private final Map<String, Block> blocks = new java.util.HashMap<>();
    private Object backCb;
    private View editKey, ctlHdr;

    /** One block of the remote: its views, moved and hidden together. */
    private final class Block extends LinearLayout {
        final String id;
        final LinearLayout body;

        Block(String id) {
            super(MainActivity.this);
            setOrientation(VERTICAL);
            this.id = id;
            body = ui.col();
            addView(body, Ui.lp(-1, -2));
        }
    }

    private Block block(String id) {
        Block b = new Block(id);
        blocks.put(id, b);
        blocksBox.addView(b, Ui.lp(-1, -2));
        return b;
    }

    /** The d-pad and volume keys: the screen's scale (padScale) times the chosen size, never wider than the card. */
    private float keyScale() {
        int w = columnDp();
        float base = padScale(), fit = w <= 0 ? 1f : (w - 76) / 314f;
        return Math.max(0.6f, Math.min(base * RemoteLayout.SIZE[lay.size], Math.max(base, fit)));
    }

    private boolean analogBuilt;
    private int heldKey = -1;
    private boolean heldByTv;
    private final Runnable heldRepeat = new Runnable() {
        @Override public void run() {
            if (heldKey < 0) return;
            tvKey(heldKey);
            main.postDelayed(this, 110);
        }
    };

    /** A paired Android TV gets the key down and repeats it itself; any other TV gets presses on a timer. */
    private void holdDown(int code) {
        typeKey(code);
        holdUp(heldKey);
        final String h = host;
        if (h == null) return;
        boolean vol = code == Atv.VOL_UP || code == Atv.VOL_DOWN || code == Atv.MUTE;
        heldKey = code;
        heldByTv = own() == null && atv.paired(h) && !(vol && volNet() != null);
        if (heldByTv) { atv.hold(h, code, true); return; }
        tvKey(code);
        if (code != Atv.OK && code != Atv.HOME && code != Atv.BACK && code != Atv.MUTE) main.postDelayed(heldRepeat, 420);
    }

    private void holdUp(int code) {
        if (heldKey < 0 || code != heldKey) return;
        main.removeCallbacks(heldRepeat);
        if (heldByTv && host != null) atv.hold(host, heldKey, false);
        heldKey = -1;
    }

    private View volHold(View k, int code) {
        k.setOnTouchListener((v, e) -> {
            if (ir.handles(host)) {
                if (e.getActionMasked() == MotionEvent.ACTION_DOWN) { v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY); ir.down(host, code); }
                else if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL) ir.up();
                return false;
            }
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    v.getParent().requestDisallowInterceptTouchEvent(true);
                    v.setPressed(true);
                    v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
                    holdDown(code);
                    break;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    v.setPressed(false);
                    holdUp(code);
                    break;
            }
            return true;
        });
        return k;
    }

    private LinearLayout buildAnalog(float kf) {
        LinearLayout dp = ui.col();
        dp.setGravity(Gravity.CENTER_HORIZONTAL);
        dp.setPadding(0, ui.dp(8), 0, ui.dp(6));
        AnalogPad pad = new AnalogPad(this, ui, new AnalogPad.Listener() {
            @Override public void key(int code) { tvKey(code); }
        });
        int size = ui.dp(Math.min(256 * kf, 300));
        dp.addView(pad, Ui.lp(size, size));
        LinearLayout row = ui.row();
        row.setGravity(Gravity.CENTER);
        row.setPadding(0, ui.dp(10), 0, 0);
        View back = fast.hold(ui.remoteKey("back", null, 50 * kf, Ui.K_KEY, v -> tvKey(Atv.BACK)), Atv.BACK, () -> host);
        back.setContentDescription(L.t("Назад"));
        View home = fast.hold(ui.remoteKey("home", null, 50 * kf, Ui.K_KEY, v -> tvKey(Atv.HOME)), Atv.HOME, () -> host);
        home.setContentDescription(L.t("Домой"));
        ui.reach(dp, back);
        ui.reach(dp, home);
        row.addView(back);
        row.addView(new View(this), Ui.lp(ui.dp(96 * kf), 1));
        row.addView(home);
        dp.addView(row);
        TextView hint = ui.text(L.t("Край — стрелки · центр — OK · удержание — «Назад»"), 12, ui.mute, false);
        hint.setGravity(Gravity.CENTER);
        dp.addView(hint, ui.margins(Ui.lp(-1, -2), 10, 8, 10, 14));
        return dp;
    }

    /** A small phone upright: tighter gaps, so the volume under the arrows is there without a scroll. */
    private boolean lowScreen() {
        android.content.res.Configuration c = getResources().getConfiguration();
        return c.screenHeightDp < 600 && c.screenHeightDp > c.screenWidthDp;
    }

    private LinearLayout buildDpad(float kf) {
        analogBuilt = prefs.getBoolean("analog_pad", false);
        if (analogBuilt) return buildAnalog(kf);
        // one ring for the thumb: arrows on its edge, OK in the middle. Back and Home are wide keys
        // under it, away from the arrows; the volume is a rocker on the right when its block
        // follows this one (volSide), else its own row of keys.
        final boolean side = builtSide = volSide();
        final int ring = ui.dp(208 * kf), arrow = ui.dp(54 * kf), ok = ui.dp(78 * kf), in = ui.dp(6 * kf);
        final int rockW = ui.dp(58 * kf), gap = ui.dp(12 * kf), keyH = ui.dp(48 * kf);
        LinearLayout dp = ui.col();
        dp.setGravity(Gravity.CENTER_HORIZONTAL);
        final int air = lowScreen() ? 4 : 8;
        dp.setPadding(0, ui.dp(air), 0, ui.dp(air));
        LinearLayout top = ui.row();
        top.setGravity(Gravity.CENTER);
        // one piece, as on a TV remote: the arrows are chevrons on the ring and its whole quarter is the key
        DpadRing r = new DpadRing(this, ui, kf);
        String[] says = {L.t("Вверх"), L.t("Вправо"), L.t("Вниз"), L.t("Влево")};
        int[] codes = {Atv.UP, Atv.RIGHT, Atv.DOWN, Atv.LEFT};
        for (int q = 0; q < 4; q++) {
            final int code = codes[q];
            fast.hold(r.arrow(q, arrow, in, says[q], v -> tvKey(code)), code, () -> host);
        }
        r.ok(fast.hold(ui.remoteKey(null, "OK", 78 * kf, Ui.K_MAIN, v -> tvKey(Atv.OK)), Atv.OK, () -> host), ok);
        top.addView(r, Ui.lp(ring, ring));
        if (side) {
            LinearLayout rock = ui.col();
            rock.setBackground(ui.keyFace(Ui.K_KEY));
            rock.setClipToOutline(true);
            rock.addView(rockKey("spk_plus", "Громче", Atv.VOL_UP, kf), new LinearLayout.LayoutParams(-1, 0, 1));
            View line = new View(this);
            line.setBackgroundColor(ui.fgA(0.1f));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(rockW / 2, Math.max(1, ui.dp(1)));
            lp.gravity = Gravity.CENTER_HORIZONTAL;
            rock.addView(line, lp);
            rock.addView(rockKey("spk_minus", "Тише", Atv.VOL_DOWN, kf), new LinearLayout.LayoutParams(-1, 0, 1));
            LinearLayout.LayoutParams rp = Ui.lp(rockW, ring);
            rp.setMargins(gap, 0, 0, 0);
            top.addView(rock, rp);
        }
        dp.addView(top);
        LinearLayout low = ui.row();
        low.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        View bk = wideKey("back", "Назад", Atv.BACK, kf), hm = wideKey("home", "Домой", Atv.HOME, kf);
        ui.reach(dp, bk);                                             // 37 dp high on a narrow phone, the gaps around it are free
        ui.reach(dp, hm);
        low.addView(bk, bp);
        // pause without a scroll to the now-playing card (it is under the remote, and not there at all while the TV hasn't said what plays)
        final int pw = side ? 0 : ui.dp(Math.max(48, 52 * kf));
        padPlay = side ? null : (FrameLayout) ui.remoteKey("playpause", null, Math.max(48, 48 * kf), Ui.K_KEY, v -> playKeyPressed());
        if (padPlay != null) {
            padPlay.setContentDescription(L.t("Пауза / пуск"));
            low.addView(padPlay, ui.margins(Ui.lp(pw, ui.dp(Math.max(48, 48 * kf))), Math.round(8 * kf), 0, 0, 0));
        }
        LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        hp.setMargins(ui.dp(8 * kf), 0, 0, 0);
        low.addView(hm, hp);
        if (side) {
            View mute = ui.remoteKey("spk_slash", null, 48 * kf, Ui.K_KEY, v -> { v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP); tvKey(Atv.MUTE); });
            mute.setContentDescription(L.t("Без звука"));
            volHold(mute, Atv.MUTE);
            FrameLayout box = new FrameLayout(this);                  // under the rocker, on its axis
            box.addView(mute, new FrameLayout.LayoutParams(keyH, keyH, Gravity.CENTER));
            LinearLayout.LayoutParams mp = Ui.lp(rockW, keyH);
            mp.setMargins(gap, 0, 0, 0);
            low.addView(box, mp);
        }
        dp.addView(low, ui.margins(Ui.lp(ring + (side ? gap + rockW : pw + ui.dp(8 * kf)), -2), 0, 4 + air, 0, 0));
        return dp;
    }

    private FrameLayout padPlay;                                     // play / pause between Back and Home

    /** Play / pause under the d-pad: what the now-playing card's key does, and the TV's own key while nothing is known to play. */
    private void playKeyPressed() {
        Cast.Status v = view();
        if (v != null && v.hasMedia()) togglePlay(); else tvKey(Atv.PLAY_PAUSE);
    }

    private boolean builtSide;                                      // the d-pad was built with the rocker

    /** The volume keys sit beside the d-pad when the volume block comes right after the pad block
     *  and both are shown; moved elsewhere, the volume is a row of its own again. */
    private boolean volSide() {
        // The rocker beside the ring pushed the arrows off centre and made a third volume control next to
        // the sliders: the ring stays in the middle, the volume is one line under it (keys or one slider).
        return false;
    }

    /** Half of the volume rocker. */
    private View rockKey(String glyph, String name, int code, float kf) {
        FrameLayout f = new FrameLayout(this);
        f.setBackground(ui.rippleRound(0x00000000, 0));
        ImageView i = new ImageView(this);
        i.setImageDrawable(new Ui.Glyph(glyph, ui.keyInk(Ui.K_KEY), 1.3f));
        int is = ui.dp(26 * kf);
        f.addView(i, new FrameLayout.LayoutParams(is, is, Gravity.CENTER));
        f.setClickable(true);
        f.setContentDescription(L.t(name));
        f.setOnClickListener(v -> { v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP); tvKey(code); });
        volHold(f, code);
        return f;
    }

    /** Back / Home: a wide key with its name, an easy target away from the arrows. */
    private View wideKey(String glyph, String name, int code, float kf) {
        LinearLayout k = ui.row();
        k.setGravity(Gravity.CENTER);
        k.setBackground(ui.keyFace(Ui.K_KEY));
        k.setPadding(ui.dp(8), 0, ui.dp(8), 0);                        // large letters: not up to the round ends
        ImageView i = new ImageView(this);
        i.setImageDrawable(new Ui.Glyph(glyph, ui.keyInk(Ui.K_KEY), glyph.equals("back") ? 2.0f : 1.3f));
        int is = ui.dp(20 * kf);
        k.addView(i, Ui.lp(is, is));
        TextView t = ui.new Fit(L.t(name), 14 * Math.min(1f, kf), ui.keyInk(Ui.K_KEY), true, 2);
        t.setPaddingRelative(ui.dp(7 * kf), 0, 0, 0);
        k.addView(t);
        k.setClickable(true);
        k.setFocusable(true);
        k.setMinimumHeight(ui.dp(Math.max(48, 48 * kf)));
        k.setContentDescription(L.t(name));
        k.setOnClickListener(v -> tvKey(code));
        k.setHapticFeedbackEnabled(true);
        return fast.hold(k, code, () -> host);
    }

    private LinearLayout buildVolKeys(float kf) {
        LinearLayout vk = ui.row();
        vk.setGravity(Gravity.CENTER);
        vk.setPadding(ui.dp(6), ui.dp(12), ui.dp(6), ui.dp(4));
        String[][] vol = {{"spk_minus", "Тише"}, {"spk_slash", "Без звука"}, {"spk_plus", "Громче"}};
        int[] codes = {Atv.VOL_DOWN, Atv.MUTE, Atv.VOL_UP};
        for (int i = 0; i < 3; i++) {
            final int code = codes[i];
            View k = ui.remoteKey(vol[i][0], null, 56 * kf, Ui.K_KEY, v -> { v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP); tvKey(code); });
            k.setContentDescription(L.t(vol[i][1]));
            volHold(k, code);
            LinearLayout.LayoutParams kp = Ui.lp(ui.dp(56 * kf), ui.dp(56 * kf));
            kp.setMargins(ui.dp(i == 0 ? 0 : 14), 0, ui.dp(i == 2 ? 0 : 14), 0);
            vk.addView(k, kp);
        }
        return vk;
    }

    /** A new key size: the d-pad and the volume keys are made again in their places. */
    private void rebuildKeys() {
        if (dpadBox == null || volKeysRow == null) return;
        float kf = keyScale();
        LinearLayout p = (LinearLayout) dpadBox.getParent();
        int i = p.indexOfChild(dpadBox);
        p.removeView(dpadBox);
        dpadBox = Ui.ltr(buildDpad(kf));
        p.addView(dpadBox, i);
        p = (LinearLayout) volKeysRow.getParent();
        i = p.indexOfChild(volKeysRow);
        p.removeView(volKeysRow);
        volKeysRow = Ui.ltr(buildVolKeys(kf));
        p.addView(volKeysRow, i);
    }

    /** Puts the blocks and the link card where the layout says; while arranging, the board instead of them. */
    private void applyLayout() {
        if (blocksBox == null) return;
        if (dpadBox != null && !analogBuilt && builtSide != volSide()) rebuildKeys();
        blocksBox.removeAllViews();
        for (String id : lay.order) {
            Block b = blocks.get(id);
            if (b == null) continue;
            blocksBox.addView(b);
            b.setVisibility(lay.hides(id) || (id.equals("custom") && custom.keys.isEmpty()) ? View.GONE : View.VISIBLE);
        }
        arrange();
        blocksBox.setVisibility(editLayout ? View.GONE : View.VISIBLE);
        editPanel.setVisibility(editLayout ? View.VISIBLE : View.GONE);
        ctlHdr.setVisibility(editLayout ? View.GONE : View.VISIBLE);       // its keys (power…) wait until "Готово"
        sync();
    }

    /** The whole page in two columns, dp. */
    private static final int WIDE = 960;
    private static final int GAP = 14;                               // between the columns; the page's sides are as wide
    private LinearLayout panes;                                      // the two columns, only with room for them

    /** The cards under the header: one column (the remote first), or with room for two the remote on the
     *  left, what plays and the link beside it. Their margins stay with them. */
    private void arrange() {
        if (root == null || linkCard == null || tvCard == null || nowCard == null) return;
        boolean wide = Ui.wide(this);
        List<View> want = new ArrayList<>(java.util.Arrays.asList(tvCard, nowCard));
        want.add(lay.linkAbove ? wide ? 1 : 0 : 2, linkCard);
        List<View> now = new ArrayList<>();
        if (panes != null) for (int i = 0; i < 2; i++) for (int j = 0; j < ((ViewGroup) panes.getChildAt(i)).getChildCount(); j++) now.add(((ViewGroup) panes.getChildAt(i)).getChildAt(j));
        else for (int i = 1; i < root.getChildCount(); i++) now.add(root.getChildAt(i));
        if (wide == (panes != null) && now.equals(want)) return;     // as it is: a field being typed in keeps its focus
        for (View v : want) if (v.getParent() != null) ((ViewGroup) v.getParent()).removeView(v);
        if (panes != null) root.removeView(panes);
        panes = null;
        if (!wide) { for (View v : want) root.addView(v); return; }
        panes = ui.row();
        panes.setGravity(Gravity.TOP);
        LinearLayout left = ui.col(), right = ui.col();
        for (View v : want) (v == tvCard ? left : right).addView(v);
        panes.addView(left, Ui.lpW(1));
        panes.addView(right, ui.margins(Ui.lpW(1), GAP, 0, 0, 0));
        root.addView(panes, Ui.lp(-1, -2));
    }

    /** How wide a phone would be with a card as wide as the remote's is here, dp: keys and tiles are measured by it. */
    private int columnDp() {
        int w = getResources().getConfiguration().screenWidthDp;
        return Ui.wide(this) ? (Math.min(w, WIDE) - 3 * GAP) / 2 + 2 * GAP : Math.min(w, 508);      // tablets: the 480 dp column
    }

    /** A tablet turned, a window made wider: one column or two (the activity isn't restarted for that). */
    private int builtWide;                                           // the width in dp the screen was made for

    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        if (ui == null || root == null) return;
        if (Ui.wide(this) == (panes != null)) {
            if (c.screenWidthDp != builtWide && !editLayout) recreate();  // half of a split screen, a folded phone: the keys were made for the other width
            return;
        }
        builtWide = c.screenWidthDp;
        arrange();
        if (dpadBox != null && !analogBuilt) rebuildKeys();
        buildApps();
        if (editLayout) fillEditPanel();
        sync();
    }

    private void setEditLayout(boolean on) {
        if (on == editLayout) return;
        if (on) {
            layBefore = lay.copy();
            tilesBefore = new String[]{appsKey(), prefs.getString(appsKey(), null)};
            customBefore = custom.toString();
        }
        openBlock = on && custom.keys.isEmpty() ? "custom" : null;     // no own keys yet: here is where they are made
        editLayout = on;
        setEditTiles(on);                                              // the tiles drag and lose ✕ as before
        buildCustom();
        if (on) {
            fillEditPanel();
            ctlBox.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
        } else {
            editPanel.removeAllViews();
            homeAgain(appGrid, "apps");
            homeAgain(customGrid, "custom");
        }
        applyLayout();
        if (on && !Ui.wide(this)) main.post(() -> { if (editLayout) scroll.scrollTo(0, Math.max(0, remoteTop() - ui.dp(6))); });
    }

    /** The tiles or the own keys go back from the board into their block. */
    private void homeAgain(View v, String id) {
        LinearLayout body = blocks.get(id).body;
        if (v.getParent() == body) return;
        if (v.getParent() != null) ((ViewGroup) v.getParent()).removeView(v);
        body.addView(v, 0);
    }

    /** "Готово" keeps it; Back puts the layout from before back, and says so when something was changed. */
    private void finishEdit(boolean save) {
        final String now = lay.toString(), keysNow = custom.toString(), tilesKey = tilesBefore == null ? null : tilesBefore[0];
        final String tilesNow = tilesKey == null ? null : prefs.getString(tilesKey, null);
        final boolean lost = !save && layBefore != null && !(now.equals(layBefore.toString()) && keysNow.equals(customBefore)
                && java.util.Objects.equals(tilesNow, tilesBefore[1]));
        if (save) prefs.edit().putString("remote_layout", lay.toString()).apply();
        else if (layBefore != null) {
            lay = layBefore;
            if (tilesBefore != null) prefs.edit().putString(tilesBefore[0], tilesBefore[1]).apply();   // null: the TV's own again
            if (customBefore != null) { custom = CustomKeys.parse(customBefore); prefs.edit().putString("custom_keys", custom.toString()).apply(); }
            rebuildKeys(); buildApps(); buildCustom();
        }
        layBefore = null;
        tilesBefore = null;
        customBefore = null;
        setEditLayout(false);
        if (save) toast(L.t("Пульт сохранён"));
        if (lost) say(L.t("Изменения не сохранены"), L.t("Вернуть"), () -> {
            if (editLayout) return;
            prefs.edit().putString("remote_layout", now).putString("custom_keys", keysNow).putString(tilesKey, tilesNow).apply();
            custom = CustomKeys.parse(keysNow);
            useLayout(RemoteLayout.parse(now));
        });
    }

    /** Another preset, or back to the default: keys, tiles and the panel follow. */
    private void useLayout(RemoteLayout l) {
        lay = l;
        rebuildKeys();
        buildApps();
        buildCustom();
        if (editLayout) fillEditPanel();
        applyLayout();
    }

    /** A block's name, as the board shows it. */
    static String blockName(String id) {
        switch (id) {
            case "apps": return L.t("Приложения");
            case "modes": return L.t("Кнопки · Тачпад · Мышь");
            case "pad": return L.t("Стрелки");
            case "volume": return L.t("Громкость");
            case "custom": return L.t("Свои кнопки");
            case "sliders": return L.t("Ползунки громкости");
            case "sleep": return L.t("Действия");
            case "type": return L.t("Ввод текста");
            case "link": return L.t("Трансляция");
            default: return id;
        }
    }

    static String presetName(String id) {
        switch (id) {
            case "compact": return L.t("Компактный");
            case "large": return L.t("Крупные кнопки");
            default: return L.t("Классический");
        }
    }

    private String panelFocus;                                         // the block just moved or added keeps TalkBack's focus

    /** What Settings → "Вид панели" has, in the remote's own place: a preset, the board, the keys' size, tiles per row. */
    private void fillEditPanel() {
        editPanel.removeAllViews();
        TextView title = ui.text(L.t("Вид панели"), 17, ui.fg, true);
        TextView done = editDone();
        editPanel.addView(ui.new Beside(title, new TextView[]{title}, 8, done, 0.5f, true), ui.margins(Ui.lp(-1, -2), 10, 0, 6, 8));

        final String[] presets = {"compact", "classic", "large"};      // in Settings' order
        String[] names = new String[presets.length];
        for (int i = 0; i < presets.length; i++) names[i] = presetName(presets[i]);
        editPanel.addView(PanelBoard.choice(ui, L.t("Шаблон"), names, java.util.Arrays.asList(presets).indexOf(lay.preset),
                i -> new PanelBoard.Thumb(this, ui, RemoteLayout.preset(presets[i])),
                i -> takePreset(names[i], RemoteLayout.preset(presets[i]))), ui.margins(Ui.lp(-1, -2), 6, 0, 6, 10));

        Map<String, View> inside = new java.util.HashMap<>();
        if (!ir.handles(host) && !(own() != null && own().noApps())) inside.put("apps", appGrid);
        inside.put("custom", customGrid);
        PanelBoard board = new PanelBoard(this, ui, lay, this::boardChanged, inside, openBlock, id -> {
            openBlock = id.equals(openBlock) ? null : id;
            panelFocus = id;
            fillEditPanel();
        });
        editPanel.addView(board, ui.margins(Ui.lp(-1, -2), 4, 0, 4, 0));
        if (panelFocus != null) { board.focus(panelFocus); panelFocus = null; }
        View absent = PanelBoard.absent(ui, lay, this::boardChanged);
        if (absent != null) editPanel.addView(absent, ui.margins(Ui.lp(-1, -2), 10, 10, 10, 0));

        editPanel.addView(ui.text(L.t("Размер кнопок"), 16, ui.fg, false), ui.margins(Ui.lp(-1, -2), 10, 18, 10, 6));
        editPanel.addView(PanelBoard.choice(ui, L.t("Размер кнопок"), new String[]{"S", "M", "L"}, lay.size, i -> {
            View k = ui.remoteKey("spk_plus", null, 44 * RemoteLayout.SIZE[i], Ui.K_KEY, null);
            k.setClickable(false);
            k.setFocusable(false);
            int size = ui.dp(44 * RemoteLayout.SIZE[i]);
            k.setLayoutParams(Ui.lp(size, size));
            return k;
        }, i -> { lay.setSize(i); useLayout(lay); }), ui.margins(Ui.lp(-1, -2), 6, 0, 6, 0));
        int cols = lay.cols == 0 ? 0 : lay.cols - 2;
        editPanel.addView(ui.text(L.t("Плиток в ряд"), 16, ui.fg, false), ui.margins(Ui.lp(-1, -2), 10, 14, 10, 8));
        editPanel.addView(ui.segmented(new String[]{L.t("Авто"), "3", "4", "5"}, cols,
                i -> { lay.setCols(RemoteLayout.COLS[i]); useLayout(lay); }), ui.margins(Ui.lp(-1, -2), 10, 0, 10, 6));
        editPanel.addView(editDone(), ui.margins(Ui.lp(-1, -2), 10, 14, 10, 4));      // the one at the top is a long way up from here
    }

    private TextView editDone() {
        TextView done = ui.text(L.t("Готово"), 14, ui.accentInk, true);
        done.setPadding(ui.dp(16), ui.dp(9), ui.dp(16), ui.dp(9));
        done.setMinHeight(ui.dp(48));
        done.setGravity(Gravity.CENTER);
        done.setBackground(ui.rippleRound(ui.accA(ui.dark ? 0.22f : 0.14f), 14));
        done.setOnClickListener(v -> finishEdit(true));
        return done;
    }

    /** A block was moved, taken off or put back on the board. */
    private void boardChanged(String id) {
        panelFocus = id;
        fillEditPanel();
        applyLayout();
    }

    /** Another preset: asked first when the person arranged this one by hand, as Settings does. */
    private void takePreset(String name, RemoteLayout l) {
        if (!lay.byHand()) { useLayout(l); return; }
        ui.askRisky(this, L.f("Заменить на «%s»?", name), L.t("Ваш порядок блоков, скрытые блоки и размер кнопок не сохранятся."), null,
                new String[]{L.t("Заменить"), L.t("Отмена")}, new Runnable[]{() -> useLayout(l), null});
    }

    /** Back while arranging the remote: as it was before; the tiles alone: done. Not leaving the app. */
    private void backFromEdit() {
        if (typeEdit != null && typeEdit.hasFocus()) typeLeave();
        else if (editLayout) finishEdit(false);
        else setEditTiles(false);
    }

    private void backWhileEditing(boolean on) {
        if (Build.VERSION.SDK_INT < 33) return;                        // onBackPressed below
        android.window.OnBackInvokedDispatcher d = getOnBackInvokedDispatcher();
        if (on && backCb == null) {
            android.window.OnBackInvokedCallback cb = this::backFromEdit;
            backCb = cb;
            d.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb);
        } else if (!on && backCb != null) {
            d.unregisterOnBackInvokedCallback((android.window.OnBackInvokedCallback) backCb);
            backCb = null;
        }
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (Tour.back(this)) return;
        if (editLayout || editTiles || typeEdit != null && typeEdit.hasFocus()) { backFromEdit(); return; }
        super.onBackPressed();
    }

    private void buildUi() {
        getWindow().setStatusBarColor(0);
        getWindow().setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().getDecorView();   // the insets controller needs the decor to exist
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView();                  // creates the decor: no controller before it (Android 17 crashed)
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
            }
        } else {
            View d = getWindow().getDecorView();
            int f = View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (!ui.dark) f |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            d.setSystemUiVisibility(f);
        }

        getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(ui.page));
        scroll = new ScrollView(this) {
            @Override public boolean dispatchTouchEvent(MotionEvent e) {
                int a = e.getActionMasked();
                if (a == MotionEvent.ACTION_DOWN) {
                    pinTouching = true;
                    main.removeCallbacks(pinSnap);
                    if (pinAnim != null) pinAnim.cancel();
                } else if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) {
                    pinTouching = false;
                    main.removeCallbacks(pinSnap);
                    main.post(pinSnap);
                }
                return super.dispatchTouchEvent(e);
            }
            @Override protected boolean overScrollBy(int dx, int dy, int sx, int sy, int rx, int ry, int mx, int my, boolean touch) {
                if (touch && pinActive()) {
                    int[] r = pinRange();
                    int to = sy + dy;
                    if (to < r[0] || to > r[1]) dy = dy / 4;        // outside the remote: the page resists
                }
                return super.overScrollBy(dx, dy, sx, sy, rx, ry, mx, my, touch);
            }
            @Override public void fling(int velocityY) {
                if (pinActive()) return;                            // released: it goes back, it doesn't coast
                super.fling(velocityY);
            }
            @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
                super.onLayout(changed, l, t, r, b);
                main.removeCallbacks(pinHold);
                main.post(pinHold);
            }
        };
        scroll.setBackgroundColor(ui.page);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(true);                              // nothing under the status bar while scrolling
        root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), ui.dp(20));
        // phones get the full width, tablets a centered column like the panel
        FrameLayout center = new FrameLayout(this);
        FrameLayout.LayoutParams cp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL);
        center.addView(root, cp);
        scroll.addView(center);
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            int max = ui.dp(Ui.wide(this) ? WIDE : 480), want = center.getWidth() > max ? max : ViewGroup.LayoutParams.MATCH_PARENT;
            if (v.getLayoutParams().width == want) return;
            v.getLayoutParams().width = want;                       // both ways: a tablet turned back has less room again
            v.post(v::requestLayout);
        });
        FrameLayout frame = new FrameLayout(this);
        frame.addView(scroll, new FrameLayout.LayoutParams(-1, -1));
        notice = ui.text("", 14, ui.fg, false);
        noticeActs = ui.new Ends();
        // the repairs beside the words; two of them, or a large font, leave no room for the words: under them
        noticeBar = ui.new Beside(notice, new TextView[]{notice}, 32, noticeActs, 0.4f, true);
        noticeBar.setPaddingRelative(ui.dp(14), ui.dp(6), ui.dp(8), ui.dp(6));
        noticeBar.setMinimumHeight(ui.dp(48));
        noticeBar.setElevation(ui.dp(10));                          // a clear shadow: it floats above the page
        noticeBar.setVisibility(View.GONE);
        noticeBar.setOnClickListener(v -> hideNotice.run());
        notice.setLineSpacing(0, 1.15f);
        notice.setCompoundDrawablePadding(ui.dp(10));
        notice.setGravity(Gravity.CENTER_VERTICAL);
        notice.setPadding(0, ui.dp(6), 0, ui.dp(6));
        FrameLayout.LayoutParams np = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        frame.addView(noticeBar, np);
        setContentView(frame);
        frame.setOnApplyWindowInsetsListener((v, ins) -> {
            int top, bottom, left, right;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                top = i.top; bottom = i.bottom; left = i.left; right = i.right;
            } else {
                top = ins.getSystemWindowInsetTop(); bottom = ins.getSystemWindowInsetBottom();
                left = ins.getSystemWindowInsetLeft(); right = ins.getSystemWindowInsetRight();
            }
            // on the frame, not the list inside: over the keyboard the list must really get shorter, only then
            // does it bring the field being typed in into view (padding of its own it doesn't count)
            v.setPadding(left, top, right, bottom);
            if (Build.VERSION.SDK_INT >= 30) {                        // the keyboard put away (Back, its own key): that ends the typing
                boolean up = ins.isVisible(WindowInsets.Type.ime());
                if (typeKeys && !up && typeEdit != null && typeEdit.hasFocus()) main.post(this::typeLeave);
                typeKeys = up && typeEdit != null && typeEdit.hasFocus();
            }
            int side = ui.dp(14);
            np.setMargins(side, 0, side, side);
            np.width = getResources().getConfiguration().screenWidthDp > 520 ? ui.dp(480) : -1;   // tablets: the column's width
            noticeBar.setLayoutParams(np);
            return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : ins.consumeSystemWindowInsets();
        });

        // header: one row, as on the PC panel: the TV (its dot and name, a tap chooses another) on
        // the left, LIVE, ? and Settings on the right. The app's name is only the launcher's.
        LinearLayout headerBox = ui.row();
        headerBox.setGravity(Gravity.CENTER_VERTICAL | Gravity.END);
        // large letters on a small phone: beside the keys only the first letters of the TV's name would be left
        final android.content.res.Configuration cf = getResources().getConfiguration();
        final boolean tall = cf.screenWidthDp / cf.fontScale < 250;
        final boolean tight = !tall && cf.screenWidthDp < 340;           // the TV's name needs the place of "?": Settings → Help has the same
        headerBox.setPadding(0, ui.dp(lowScreen() ? 0 : 4), 0, ui.dp(lowScreen() ? 2 : 12));
        tvRow = ui.row();
        tvRow.setGravity(Gravity.CENTER_VERTICAL);
        tvRow.setMinimumHeight(ui.dp(48));
        tvRow.setPaddingRelative(ui.dp(6), 0, ui.dp(8), 0);
        tvRow.setBackground(ui.rippleRound(0, 14));
        tvRow.setOnClickListener(v -> openPicker());
        tvRow.setOnLongClickListener(v -> {                             // the dot in words, and a fresh check
            if (host == null) return false;
            say(pathLabel());
            main.removeCallbacks(probe); main.post(probe);
            return true;
        });
        pathChip = ui.text("", 16, ui.fg, true);                        // ● TV name ⌄: green / red / grey
        pathChip.setSingleLine(true);
        pathChip.setEllipsize(TextUtils.TruncateAt.END);
        pathChip.setGravity(Gravity.CENTER_VERTICAL);
        pathChip.setCompoundDrawablePadding(ui.dp(8));
        pathChip.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        tvRow.addView(pathChip, Ui.lp(-2, -2));
        if (tall) root.addView(tvRow, Ui.lp(-1, -2));
        else headerBox.addView(tvRow, ui.margins(new LinearLayout.LayoutParams(0, -2, 1f), 0, 0, 8, 0));
        liveKey = ui.text("● LIVE", 13, ui.redInk, true);                // same name as the desktop's LIVE
        liveKey.setGravity(Gravity.CENTER);
        liveKey.setSingleLine(true);
        liveKey.setMinWidth(ui.dp(48));
        liveKey.setMinHeight(ui.dp(48));
        liveKey.setBackground(new android.graphics.drawable.InsetDrawable(ui.rippleRound(Ui.alpha(ui.red, 0.12f), 18), 0, ui.dp(6), 0, ui.dp(6)));
        liveKey.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));     // after the background: an inset one brings its own
        liveKey.setContentDescription(L.t("Экран на телефоне"));
        liveKey.setClickable(true);
        liveKey.setFocusable(true);
        liveKey.setOnClickListener(v -> openLive());
        headerBox.addView(liveKey, ui.margins(Ui.lp(-2, -2), 0, 0, 2, 0));
        irHide.add(liveKey);
        adbOnly.add(liveKey);
        final int in6 = ui.dp(6);                                       // 36 dp to see, 48 dp to touch
        TextView help = ui.text("?", 20, ui.onTonal, true);          // opens the "How to use" guide
        help.setTextSize(android.util.TypedValue.COMPLEX_UNIT_DIP, 20);           // an icon: the font size doesn't grow it out of its circle
        help.setGravity(Gravity.CENTER);
        help.setBackground(new android.graphics.drawable.InsetDrawable(ui.rippleOval(ui.tonal), in6));
        help.setContentDescription(L.t("Как пользоваться"));
        help.setOnClickListener(v -> startTour());
        helpView = help;
        help.setVisibility(tight ? View.GONE : View.VISIBLE);
        headerBox.addView(help, Ui.lp(ui.dp(48), ui.dp(48)));
        View gear = ui.key("gear", null, 48, false, v -> startActivity(new Intent(this, SettingsActivity.class)));
        View gi = ((FrameLayout) gear).getChildAt(0);
        gi.getLayoutParams().width = gi.getLayoutParams().height = ui.dp(17);
        gear.setBackground(new android.graphics.drawable.InsetDrawable(ui.rippleOval(ui.tonal), in6));
        gear.setContentDescription(L.t("Настройки"));
        gearView = gear;
        headerBox.addView(gear, Ui.lp(ui.dp(48), ui.dp(48)));
        root.addView(headerBox, Ui.lp(-1, -2));

        buildNowCard();
        buildLinkCard();
        buildTvCard();
        applyLayout();
        bg(this::dropWidgetFiles);
    }

    /** Widgets are gone from the phone app: what they kept goes too — their files and the Home
     *  Assistant address and token of the Climate widget. */
    private void dropWidgetFiles() {
        try {
            java.io.File dir = new java.io.File(getFilesDir(), "widgets");
            java.io.File[] all = dir.listFiles();
            if (all != null) for (java.io.File f : all) f.delete();
            dir.delete();
            new java.io.File(getFilesDir(), "climate.vault").delete();
            if (android.os.Build.VERSION.SDK_INT >= 24) deleteSharedPreferences("climate");
        } catch (Exception ignored) {}
    }

    private void addCard(LinearLayout c) { root.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 14)); }

    private void buildNowCard() {
        nowCard = ui.card();
        nowCard.setPadding(ui.dp(12), ui.dp(12), ui.dp(12), ui.dp(8));
        nowArt = ui.new Artwork();
        nowRefresh = ui.new RefreshButton(() -> {
            if (host != null) cast.refresh();
            adbNext = 0; pollAdb();
            nowArt.url = null;   // reload artwork on next sync
            main.postDelayed(() -> { sync(); nowRefresh.done(); }, 700);
        });
        nowCard.addView(ui.artFrame(nowArt, nowRefresh), Ui.lp(-1, -2));
        nowTitle = ui.text("", 17, ui.fg, true);
        nowTitle.setSingleLine(true);                                  // one running line, not two cut ones
        Motion.marquee(nowTitle);
        nowCard.addView(nowTitle, ui.margins(Ui.lp(-1, -2), 4, 12, 4, 0));
        nowSub = ui.text("", 14, ui.mute, false);
        nowCard.addView(nowSub, ui.margins(Ui.lp(-1, -2), 4, 4, 4, 0));
        nowProg = ui.new Slider();
        nowProg.setContentDescription(L.t("Перемотка"));
        nowProg.listener = (v, user) -> {
            if (!user) return;
            Cast.Status cs = view();
            if (cs != null && cs.duration > 0) nowEl.setText(clock(cs.duration * v / 100.0));   // where it will go
            main.removeCallbacks(seekNow);
            main.postDelayed(seekNow, 450);                              // after the finger rests
        };
        nowCard.addView(nowProg, ui.margins(Ui.lp(-1, ui.dp(28)), 0, 8, 0, 0));
        LinearLayout times = ui.row();
        nowEl = ui.text("0:00", 12, ui.mute, false);
        nowEl.setFontFeatureSettings("tnum");
        nowRem = ui.text("", 12, ui.mute, false);
        nowRem.setFontFeatureSettings("tnum");
        times.addView(nowEl);
        times.addView(ui.spacer());
        times.addView(nowRem);
        nowCard.addView(times, ui.margins(Ui.lp(-1, -2), 4, 6, 4, 0));

        LinearLayout ctl = Ui.ltr(ui.row());
        ctl.setGravity(Gravity.CENTER);
        ctl.setPadding(0, ui.dp(10), 0, ui.dp(6));
        View back = seekBack = ui.remoteKey("back30", null, 50, Ui.K_KEY, v -> seek(-SEEK));
        playKey = (FrameLayout) ui.remoteKey("pause", null, 64, Ui.K_MAIN, v -> togglePlay());
        playIcon = (ImageView) playKey.getChildAt(0);
        View fwd = seekFwd = ui.remoteKey("fwd30", null, 50, Ui.K_KEY, v -> seek(SEEK));
        // previous / next: only for a queue of phone files
        prevKey = ui.remoteKey("prev", null, 42, Ui.K_KEY, v -> {
            if (inQueue()) cast.queueJump(-1);
            else if (ytOnTv(view()) && ytExact()) ytDo(() -> yt.previous());
            else tvKey(Atv.PREV);
        });
        prevKey.setContentDescription(L.t("Предыдущий"));
        nextKey = ui.remoteKey("next", null, 42, Ui.K_KEY, v -> {
            if (inQueue()) cast.queueJump(1);
            else if (ytOnTv(view()) && ytExact()) ytDo(() -> yt.next());
            else tvKey(Atv.NEXT);
        });
        nextKey.setContentDescription(L.t("Следующий"));
        ctl.addView(prevKey, ui.margins(Ui.lp(ui.dp(42), ui.dp(42)), 0, 0, 12, 0));
        ctl.addView(back);
        gap1 = new View(this); ctl.addView(gap1, Ui.lp(ui.dp(28), 1));
        ctl.addView(playKey);
        gap2 = new View(this); ctl.addView(gap2, Ui.lp(ui.dp(28), 1));
        ctl.addView(fwd);
        ctl.addView(nextKey, ui.margins(Ui.lp(ui.dp(42), ui.dp(42)), 12, 0, 0, 0));
        nowCard.addView(ctl);

        // more: the link, speed, from the start
        Ui.Chips extra = ui.new Chips();
        xLink = ui.chip(L.t("Ссылка"), v -> copyLink());
        xSpeed = ui.chip("1×", v -> askSpeed());
        xRestart = ui.chip(L.t("С начала"), v -> { cast.seekTo(0); st = cast.status(); sync(); });
        for (TextView t : new TextView[]{xLink, xSpeed, xRestart}) {
            t.setMinHeight(ui.dp(40));
            extra.add((Ui.Fit) t);
            ui.reach(nowCard, t);
        }
        nowCard.addView(extra, ui.margins(Ui.lp(-1, -2), 0, 2, 0, 8));

        nowHint = ui.text("", 13, ui.mute, false);
        nowHint.setLineSpacing(0, 1.15f);
        nowCard.addView(nowHint, ui.margins(Ui.lp(-1, -2), 4, 2, 4, 6));

        LinearLayout vol = ui.row();
        vol.setPadding(ui.dp(4), 0, ui.dp(4), 0);
        volSpk = ui.icon("spk_wave", ui.fgA(0.5f), 18);
        vol.addView(volSpk);
        castVol = ui.new Slider();
        castVol.setContentDescription(L.t("Громкость"));
        castVol.listener = (v, user) -> {
            castVolNum.setText(v + "%");
            volPending = v;
            main.removeCallbacks(sendVolume);
            main.postDelayed(sendVolume, 180);
        };
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(0, ui.dp(48), 1f);
        sp.setMargins(ui.dp(10), 0, ui.dp(10), 0);
        vol.addView(castVol, sp);
        castVolNum = ui.text("", 12, ui.mute, false);
        castVolNum.setFontFeatureSettings("tnum");
        castVolNum.setMinWidth(ui.dp(38));
        castVolNum.setGravity(Gravity.END);
        vol.addView(castVolNum);
        volRow = Ui.ltr(vol);
        nowCard.addView(vol);

        nowCard.addView(ui.separator());
        nowCard.addView(ui.row(L.t("Остановить трансляцию"), "stop", null, false, v -> cast.stop()));
        addCard(nowCard);
    }

    private void buildLinkCard() {
        linkCard = ui.card();
        linkCard.setPadding(ui.dp(6), ui.dp(12), ui.dp(6), ui.dp(6));
        TextView lbl = ui.label(L.t("Трансляция"));
        linkCard.addView(lbl, ui.margins(Ui.lp(-1, -2), 10, 0, 10, 10));
        linkArt = ui.new Artwork();
        linkRefresh = ui.new RefreshButton(this::refreshLink);
        linkArtFrame = ui.artFrame(linkArt, linkRefresh);
        linkCard.addView(linkArtFrame, ui.margins(Ui.lp(-1, -2), 6, 0, 6, 10));
        linkTitleView = ui.text("", 16, ui.fg, true);
        linkTitleView.setMaxLines(2);
        linkTitleView.setEllipsize(TextUtils.TruncateAt.END);
        linkCard.addView(linkTitleView, ui.margins(Ui.lp(-1, -2), 10, 0, 10, 0));
        LinearLayout hk = ui.row();
        linkHost = ui.text("", 13, ui.mute, false);
        TextView dot = ui.text("  ·  ", 13, ui.mute, false);
        linkKind = ui.text("", 13, ui.greenInk, false);
        hk.addView(linkHost); hk.addView(dot); hk.addView(linkKind);
        linkCard.addView(hk, ui.margins(Ui.lp(-1, -2), 10, 4, 10, 4));
        linkEmpty = ui.text(L.t("В YouTube или браузере: «Поделиться» → «На телевизор»."),
                14, ui.mute, false);
        linkEmpty.setLineSpacing(0, 1.2f);
        linkCard.addView(linkEmpty, ui.margins(Ui.lp(-1, -2), 10, 0, 10, 6));
        linkCard.addView(ui.separator());
        linkCastRow = ui.row(L.t("Отправить"), "tv_play", null, true, v -> { if (link != null) castLink(link, linkTitle); });
        linkCard.addView(linkCastRow);
        linkCard.addView(ui.row(L.t("Вставить ссылку из буфера"), "clipboard", null, false, v -> pasteLink()));
        fileRow = ui.row(L.t("Файл на ТВ"), "phone", null, false, v -> pickFiles());
        linkCard.addView(fileRow);
        View shot = ui.row(L.t("Сделать снимок"), "camera", null, false, v -> tvScreenshot());
        linkCard.addView(shot);
        shotRow = shot;
        recentBox = ui.col();
        linkCard.addView(recentBox);
        addCard(linkCard);
    }

    /** Re-fetch the link's oEmbed title and thumbnail (and the TV status). */
    private void refreshLink() {
        if (host != null) cast.refresh();
        String id = youtubeId(link);
        if (id == null) { main.postDelayed(linkRefresh::done, 600); return; }
        ytTitles.remove(id);
        ytTitles.remove(id + "#author");
        String img = "https://img.youtube.com/vi/" + id + "/hqdefault.jpg";
        images.remove(img);
        linkArt.url = null;
        loadImage(img, linkArt);
        final String url = link;
        fetchYoutubeTitle(id, t -> { if (url.equals(link)) { linkTitle = t; sync(); } linkRefresh.done(); });
        main.postDelayed(linkRefresh::done, 6000);   // safety: stop spinning if offline
    }

    private void pasteLink() {
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        ClipData cd = cm == null ? null : cm.getPrimaryClip();
        CharSequence t = cd != null && cd.getItemCount() > 0 ? cd.getItemAt(0).coerceToText(this) : null;
        String url = t == null ? null : extractUrl(t.toString());
        if (url == null) { showError(L.t("В буфере обмена нет ссылки.")); return; }
        setLink(url, null);
        sync();
    }

    private void buildTvCard() {
        tvCard = ui.card();
        tvCard.setPadding(ui.dp(6), ui.dp(12), ui.dp(6), ui.dp(10));

        // starting
        startingBox = ui.row();
        startingBox.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(6));
        startingBox.addView(new Motion.Spinner(this, ui.accent), Ui.lp(ui.dp(20), ui.dp(20)));
        TextView st1 = ui.text(L.t("Связываюсь с ТВ…"), 15, ui.mute, false);
        st1.setPaddingRelative(ui.dp(10), 0, 0, 0);
        startingBox.addView(st1, Ui.lpW(1));
        TextView stop = ui.text(L.t("Отмена"), 15, ui.accentInk, true);  // a TV that is slow to answer: not wait for it
        stop.setGravity(Gravity.CENTER);
        stop.setMinHeight(ui.dim(R.dimen.tap));
        stop.setPadding(ui.dp(12), 0, ui.dp(12), 0);
        stop.setBackground(ui.rippleRound(0, 10));
        stop.setFocusable(true);
        stop.setOnClickListener(v -> { atv.cancelPairing(); pairState = "idle"; sync(); });      // at once, whatever the TV is doing
        startingBox.addView(stop);
        tvCard.addView(startingBox);

        // pin entry
        pinBox = ui.col();
        pinBox.setPadding(ui.dp(10), ui.dp(4), ui.dp(10), ui.dp(4));
        pinBox.addView(ui.text(L.t("Введите код с экрана телевизора"), 15, ui.mute, false));
        LinearLayout pr = ui.row();
        pr.setPadding(0, ui.dp(10), 0, 0);
        pinEdit = ui.field("A1B2C3", true);
        pinEdit.setFilters(new InputFilter[]{PIN_CHARS, new InputFilter.LengthFilter(6)});
        pinEdit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        pinEdit.setLetterSpacing(0.3f);
        pinEdit.setTextSize(20);
        pinEdit.setImeOptions(EditorInfo.IME_ACTION_DONE);
        pinEdit.setOnEditorActionListener((v, a, e) -> { submitPin(); return true; });
        pinEdit.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            public void onTextChanged(CharSequence s, int a, int b, int c) {}
            public void afterTextChanged(android.text.Editable s) {
                if (pairState.equals("pin")) pairMsg = "";                    // typing again: the old "doesn't match" goes
                if (s.length() == 6 && pairState.equals("pin")) submitPin();
                sync();
            }
        });
        pr.addView(pinEdit, Ui.lpW(1));
        pinOk = ui.text(L.t("Связать"), 15, ui.accentInk, true);
        pinOk.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        pinOk.setMinHeight(ui.dp(48));
        pinOk.setGravity(Gravity.CENTER);
        pinOk.setBackground(ui.rippleRound(ui.accA(0.12f), 10));
        pinOk.setClickable(true);
        pinOk.setFocusable(true);
        pinOk.setOnClickListener(v -> submitPin());
        ui.reach(pinBox, pinOk);
        pr.addView(pinOk, ui.margins(Ui.lp(-2, -2), 8, 0, 0, 0));
        pinBox.addView(pr);
        pinBox.addView(ui.row(L.t("Отмена"), null, null, false, v -> atv.cancelPairing()), ui.margins(Ui.lp(-1, -2), -12, 6, -12, 0));
        tvCard.addView(pinBox);

        // setup (unpaired)
        setupBox = ui.col();
        // a picture, what is missing, and the one thing to do about it (sync): no TV yet, one that isn't paired, one that is away
        setupBox.setGravity(Gravity.CENTER_HORIZONTAL);
        setupBox.setPadding(ui.dp(10), ui.dp(10), ui.dp(10), ui.dp(6));
        setupArt = new ImageView(this);
        setupArt.setPadding(ui.dp(18), ui.dp(18), ui.dp(18), ui.dp(18));
        setupBox.addView(setupArt, Ui.lp(ui.dp(76), ui.dp(76)));
        setupTitle = ui.text("", 20, ui.fg, true);
        setupTitle.setGravity(Gravity.CENTER);
        setupBox.addView(setupTitle, ui.margins(Ui.lp(-1, -2), 0, 14, 0, 0));
        TextView sx = setupWhy = ui.text("", 14, ui.mute, false);
        sx.setGravity(Gravity.CENTER);
        sx.setLineSpacing(0, 1.2f);
        setupBox.addView(sx, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        setupKey = ui.text("", 16, ui.onAccent, true);
        setupKey.setGravity(Gravity.CENTER);
        setupKey.setMinHeight(ui.dp(52));
        setupKey.setPadding(ui.dp(16), ui.dp(8), ui.dp(16), ui.dp(8));
        setupKey.setBackground(ui.rippleRound(ui.accent, 16));
        setupKey.setOnClickListener(v -> {
            if (host == null) openPicker();
            else if (tvAway()) showCheck();
            else atv.startPairing(host);
        });
        setupBox.addView(setupKey, ui.margins(Ui.lp(-1, -2), 0, 16, 0, 4));
        setupOther = ui.text(L.t("Сменить ТВ"), 15, ui.accentInk, true);
        setupOther.setGravity(Gravity.CENTER);
        setupOther.setMinHeight(ui.dim(R.dimen.tap));
        setupOther.setPadding(ui.dp(16), ui.dp(8), ui.dp(16), ui.dp(8));
        setupOther.setBackground(ui.rippleRound(0, 16));
        setupOther.setFocusable(true);
        setupOther.setOnClickListener(v -> openPicker());
        setupBox.addView(setupOther, Ui.lp(-1, -2));
        tvCard.addView(setupBox);
        tvCard.addView(wifiLine(), ui.margins(Ui.lp(-1, -2), 10, 6, 10, 6));

        pinFail = ui.text("", 14, ui.redInk, false);
        tvCard.addView(pinFail, ui.margins(Ui.lp(-1, -2), 10, 4, 10, 4));

        // paired controls (RemoteView.swift)
        ctlBox = ui.col();
        LinearLayout hv = ui.col();
        TextView hl = ui.label(L.t("Сейчас"));
        hv.addView(hl);
        tvNow = ui.new Fit("", 17, ui.fg, true, 2);                   // "Подключаюсь…" whole beside the keys of a 360 dp phone
        tvNow.setPadding(0, ui.dp(4), 0, 0);
        hv.addView(tvNow);
        reconnKey = ui.text(L.t("Переподключить"), 14, ui.accentInk, true);    // "Подключаюсь…" for over 5 s
        reconnKey.setPadding(ui.dp(10), ui.dp(8), ui.dp(10), ui.dp(8));
        reconnKey.setMinHeight(ui.dp(48));
        reconnKey.setGravity(Gravity.CENTER);
        reconnKey.setBackground(ui.rippleRound(ui.accA(0.12f), 10));
        reconnKey.setClickable(true);
        reconnKey.setFocusable(true);
        reconnKey.setVisibility(View.GONE);
        reconnKey.setOnClickListener(v -> { if (WidgetState.recheckIsCheck(linkState() == LINK_OFFLINE)) showCheck(); else reconnect(); });
        hv.setOnLongClickListener(v -> { setEditLayout(true); return true; });   // a long press: arrange the remote
        LinearLayout keys = ui.row();
        final int hk = narrow() ? 36 : 40;                           // four keys beside the name on a small screen
        View edit = editKey = ui.key("edit", null, hk, false, v -> setEditLayout(true));
        edit.setContentDescription(L.t("Вид панели"));
        // a narrow screen: the status beside the keys, not over them (the volume stays on the screen); a long press on it, and Settings, do the same
        if (!narrow()) keys.addView(edit, ui.margins(Ui.lp(ui.dp(hk), ui.dp(hk)), 0, 0, 8, 0));
        pinned = prefs.getBoolean("pin_remote", false);
        final FrameLayout pin = (FrameLayout) ui.key(pinned ? "pin_fill" : "pin", null, hk, false, null);
        pin.setContentDescription(L.t(pinned ? "Открепить пульт" : "Закрепить пульт"));
        pin.setOnClickListener(v -> {
            setPinned(!pinned);
            pin.setContentDescription(L.t(pinned ? "Открепить пульт" : "Закрепить пульт"));
            v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP);
            Motion.of(pin).scale(Motion.on(this) ? 0.8f : 1f).ms(90).end(() -> {
                ((ImageView) pin.getChildAt(0)).setImageDrawable(new Ui.Glyph(pinned ? "pin_fill" : "pin", ui.onTonal, 1.3f));
                Motion.of(pin).scale(1f).ms(240)
                        .ease(new android.view.animation.OvershootInterpolator(2.2f)).start();
            }).start();
            toast(pinned ? L.t("Пульт закреплён") : L.t("Пульт откреплён"));
        });
        keys.addView(pin, ui.margins(Ui.lp(ui.dp(hk), ui.dp(hk)), 0, 0, 8, 0));
        View more = ui.key("more", null, hk, false, v -> showTvInfo());
        more.setContentDescription(L.t("Сведения"));
        keys.addView(more, ui.margins(Ui.lp(ui.dp(hk), ui.dp(hk)), 0, 0, 8, 0));
        // power: a gap from the other keys and its own colour, so a thumb after "⋯" doesn't turn the TV off
        FrameLayout power = (FrameLayout) ui.key("power", null, hk, false, v -> tvKey(Atv.POWER));
        ui.styleKey(power, "power", Ui.K_POWER);                     // red in every look
        power.setContentDescription(L.t("Питание"));
        keys.addView(ir.hold(power, Atv.POWER, () -> host), ui.margins(Ui.lp(ui.dp(hk), ui.dp(hk)), narrow() ? 4 : 10, 0, 0, 0));
        // a narrow screen with a large font has no room for "НА ТЕЛЕВИЗОРЕ" beside four keys: they go under it.
        // The longest status counts too (never shown itself, only measured), so the keys don't jump as the status changes
        TextView longest = ui.text(L.t("Подключаюсь…"), 17 * 0.8f, ui.fg, true);
        LinearLayout hdr = ui.new Beside(hv, new TextView[]{hl, longest}, 0, keys, 0, true);
        hdr.setPaddingRelative(ui.dp(10), 0, ui.dp(6), ui.dp(10));
        irHide.add(more);
        adbOnly.add(more);
        ctlHdr = hdr;
        ctlBox.addView(hdr);
        for (View k : new View[]{edit, pin, more, power}) ui.reach(tvCard, k);   // 40 dp high, the header has the room around them
        nowWhy = ui.text("", 14, ui.redInk, false);
        nowWhy.setVisibility(View.GONE);
        nowWhy.setLineSpacing(0, 1.15f);
        // what is wrong and its repair, in one strip under the title: the title and its keys stay where they are
        whyRow = ui.new Beside(nowWhy, new TextView[]{nowWhy}, 10, reconnKey, 0.45f, true);
        whyRow.setBackground(ui.round(ui.surfVar, 14));
        whyRow.setPaddingRelative(ui.dp(12), ui.dp(6), ui.dp(6), ui.dp(6));
        ctlBox.addView(whyRow, ui.margins(Ui.lp(-1, -2), 10, 0, 10, 10));
        // arranging the remote (the pencil or a long press on the header)
        editPanel = ui.col();
        editPanel.setVisibility(View.GONE);
        ctlBox.addView(editPanel, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        // the blocks below, in the order the person chose (RemoteLayout)
        blocksBox = ui.col();
        ctlBox.addView(blocksBox);

        // app grid, 4 per row: the user's own per TV (long press a tile, "+" adds one)
        appGrid = ui.col();
        appGrid.setPadding(ui.dp(10), 0, ui.dp(10), ui.dp(12));
        buildApps();
        block("apps").body.addView(appGrid);
        irHide.add(appGrid);

        LinearLayout segRow = ui.row();
        segRow.setGravity(Gravity.CENTER);
        segRow.addView(ui.segmented(new String[]{L.t("Кнопки"), L.t("Тачпад"), L.t("Мышь")}, padMode, idx -> {
            padMode = idx;
            prefs.edit().putInt("padMode", idx).apply();
            if (idx == 2 && host != null && !adbOk() && !noAdbHere()) {
                needAdb(L.t("Мышь работает через отладку по Wi‑Fi."));
            }
            sync();
        }), Ui.lp(ui.dp(Math.min(300, getResources().getConfiguration().screenWidthDp - 92)), -2));
        ImageView pad = new ImageView(this);                           // the remote's other mode: a gamepad for TV games
        pad.setImageResource(R.drawable.ic_live_gamepad);
        pad.setImageTintList(android.content.res.ColorStateList.valueOf(ui.onTonal));
        pad.setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(8));
        pad.setBackground(ui.rippleOval(ui.tonal));
        pad.setContentDescription(L.t("Геймпад"));
        pad.setOnClickListener(v -> openGamepad());
        segRow.addView(pad, ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 10, 0, 4, 0));
        ui.reach(block("modes").body, pad);
        ui.reach(blocks.get("modes").body, segRow.getChildAt(0));
        adbOnly.add(pad);
        blocks.get("modes").body.addView(segRow, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 8));
        irHide.add(segRow);

        // d-pad: the full size from about 390 dp wide; narrower (a big display size) scales down
        final float kf = padScale();
        Block padB = block("pad");
        dpadBox = Ui.ltr(buildDpad(keyScale()));
        padB.body.addView(dpadBox);
        padBox = ui.new Touchpad(code -> tvKey(code));
        padB.body.addView(padBox);
        mouseBox = new MouseView(ui, kf, this::showError);
        padB.body.addView(mouseBox);

        // volume: round keys with just the symbol, like a remote's
        Block vb = block("volume");
        volKeysRow = Ui.ltr(buildVolKeys(keyScale()));
        vb.body.addView(volKeysRow);
        irPad = new IrUi.Pad(this, ui, ir, kf, () -> host);         // IR TVs: digits, channels, source
        irPad.setVisibility(View.GONE);
        vb.body.addView(irPad);
        // the person's own keys: any TV key, an app, text or a volume level, in their order (CustomKeys)
        customGrid = ui.col();
        customGrid.setPadding(ui.dp(10), ui.dp(14), ui.dp(10), ui.dp(10));
        block("custom").body.addView(customGrid);
        buildCustom();
        Block sb = block("sliders");
        // the volume as sliders (like the PC panel): the device that sets the loudness (AudioChain),
        // and under it the others (the box, the TV under a receiver) a tap away
        tvVolLabel = ui.text("", 13, ui.mute, false);
        tvVolSlider = ui.new Slider();
        tvVolNum = ui.text("", 12, ui.mute, false);
        tvVolRow = volSliderRow(tvVolLabel, tvVolSlider, tvVolNum, true);
        tvVolSlider.listener = (v, user) -> {
            AudioChain.Hop hp = mainHop;
            if (!user || hp == null) return;
            tvVolNum.setText(v + "%");
            setLevel(hp, v);
        };
        sb.body.addView(tvVolRow, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        for (int i = 0; i < volRows.length; i++) {
            final int n = i;
            volLabels[i] = ui.text("", 13, ui.mute, false);
            volSliders[i] = ui.new Slider();
            volNums[i] = ui.text("", 12, ui.mute, false);
            volRows[i] = volSliderRow(volLabels[i], volSliders[i], volNums[i], false);
            volSliders[i].listener = (v, user) -> {
                AudioChain.Hop hp = volHops[n];
                if (!user || hp == null) return;
                volNums[n].setText(v + "%");
                setLevel(hp, v);
            };
            volRows[i].setVisibility(View.GONE);
            sb.body.addView(volRows[i]);
        }
        boxVolLink = ui.text("", 13, ui.accentInk, false);              // the others' levels, a tap away
        boxVolLink.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        boxVolLink.setMinHeight(ui.dp(48));
        boxVolLink.setGravity(Gravity.CENTER_VERTICAL);
        boxVolLink.setBackground(ui.rippleRound(0, 10));
        boxVolLink.setClickable(true);
        boxVolLink.setFocusable(true);
        boxVolLink.setOnClickListener(v -> {
            boxVolOpen = volRows[0].getVisibility() != View.VISIBLE;
            if (!demo) prefs.edit().putBoolean(tilesKey("vol_more:"), boxVolOpen).apply();   // for this TV, the next time too
            sync();
        });
        boxVolLink.setVisibility(View.GONE);
        sb.body.addView(boxVolLink, Ui.lp(-1, -2));
        ui.reach(sb.body, boxVolLink);
        TextView hw = ui.text(L.t("Работают и кнопки телефона"), 12, ui.mute, false);
        hw.setGravity(Gravity.CENTER);
        hwHint = hw;
        sb.body.addView(hwHint, ui.margins(Ui.lp(-1, -2), 0, 2, 0, 6));
        // what is done now and then, in one line: what the TV shows, a file, the sleep timer, the TV's settings
        actions = ui.col();
        actions.setPadding(ui.dp(6), ui.dp(8), ui.dp(6), 0);
        block("sleep").body.addView(actions);
        irHide.add(actions);

        // type + mic
        LinearLayout ty = ui.row();
        ty.setPadding(ui.dp(10), ui.dp(8), ui.dp(10), ui.dp(4));
        typeBox = new TypeBox(ui, ui.surfVar, ui.fg);
        // typing goes to the TV letter by letter as it happens; the keyboard's action key is the TV's Enter
        typeEdit = typeBox.edit;
        typeEdit.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(android.text.Editable s) {
                if (typeClearing) return;
                if (typeWaits) return;                                // counted from the first change: a held Del is seen on the TV as it goes
                typeWaits = true;
                main.postDelayed(typeFlush, 90);                      // a burst (Gboard rewriting a word) goes as one change
            }
        });
        typeEdit.setOnKeyListener((v, code, e) -> typeEscape(code, e));
        typeEdit.setOnFocusChangeListener((v, on) -> { if (!on && !voice) typeDone(); typeFocus(on); });
        typeEdit.setOnEditorActionListener((v, a, e) -> {
            // a keyboard's Enter comes here for the press and for the release, and again while it is held
            if (e != null && (e.getAction() != KeyEvent.ACTION_DOWN || e.getRepeatCount() > 0)) return true;
            typeEnter(true);
            return true;
        });
        ty.addView(typeBox, Ui.lpW(1));
        scroll.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (b - t < ob - ot && typeEdit.hasFocus()) typeBox.whole(); });
        micKey = (FrameLayout) ui.key("mic", null, 44, false, v -> micPress());   // touches go to micTouch, which keeps them
        micKey.setOnTouchListener(this::micTouch);
        micKey.setContentDescription(L.t("Голосовой ввод"));
        micIcon = (ImageView) micKey.getChildAt(0);
        ty.addView(micKey, ui.margins(Ui.lp(ui.dp(44), ui.dp(44)), 8, 0, 0, 0));
        typeOff = ui.key("down", null, 44, false, v -> typeLeave());
        typeOff.setContentDescription(L.t("Готово"));
        typeOff.setVisibility(View.GONE);
        ty.addView(typeOff, ui.margins(Ui.lp(ui.dp(44), ui.dp(44)), 8, 0, 0, 0));
        Block tb = block("type");
        tb.body.addView(ty);
        irHide.add(ty);

        listening = ui.text(L.t("Говорите — текст напечатается."), 13, ui.redInk, false);
        tb.body.addView(listening, ui.margins(Ui.lp(-1, -2), 10, 8, 10, 0));
        tvCard.addView(ctlBox);

        // Samsung (Smart View): mirror the phone's screen, turn the TV on, play/pause/stop over DLNA
        samBox = ui.col();
        samBox.setPadding(0, ui.dp(4), 0, ui.dp(4));
        Ui.Row mirror = ui.row(L.t("Повтор экрана"), "tv_play", null, true, v -> {
            if (!Samsung.openMirroring(this)) showError(L.t("Откройте Smart View в шторке телефона."));
            else toast(L.t("Выберите телевизор в списке «Smart View»"));
        });
        samBox.addView(mirror);
        samOnly.add(mirror);
        samBox.addView(ui.row(L.t("Включить по сети"), "power", null, false, v -> { TvLink k = own(); if (k != null) k.wake(host); }));
        LinearLayout tr = ui.row();
        samOnly.add(tr);
        tr.setGravity(Gravity.CENTER);
        tr.setPadding(ui.dp(10), ui.dp(6), ui.dp(10), ui.dp(8));
        String[][] dl = {{"play", "Play", "Воспроизвести"}, {"pause", "Pause", "Пауза"}, {"stop", "Stop", "Стоп"}};
        for (String[] d : dl) {
            View k = ui.remoteKey(d[0], null, 48, Ui.K_KEY, v -> sam.transport(host, d[1]));
            k.setContentDescription(L.t(d[2]));
            tr.addView(k, ui.margins(Ui.lp(ui.dp(48), ui.dp(48)), 12, 0, 12, 0));
        }
        samBox.addView(tr);
        tvCard.addView(samBox);
        addCard(tvCard);
    }

    private LinearLayout actions;
    private String actionsNow;                                       // what stands there: made anew only when that changes

    /** The TV has inputs to choose from: a box or a stick has none of its own. */
    private boolean castsFiles() { return host == null || !TvCaps.NO.equals(cap(TvCaps.CAST)); }

    /** "Действия" under the volume: only what this TV can do. */
    private void syncActions() {
        final long at = SleepTimer.endsAt(this);
        List<String> ids = new ArrayList<>();
        final TvCaps.Facts can = facts();
        if (TvCaps.has(can, TvCaps.INPUTS) && behind() == null) ids.add("input");
        if (TvCaps.has(can, TvCaps.CAST)) ids.add("file");
        if (at > 0 || TvCaps.has(can, TvCaps.SLEEP)) ids.add("sleep");
        if (TvCaps.has(can, TvCaps.SETTINGS)) ids.add("settings");
        String now = ids + "|" + at + "|" + columnDp();
        if (now.equals(actionsNow)) return;
        actionsNow = now;
        actions.removeAllViews();
        float room = (columnDp() - 56) / (72 * getResources().getConfiguration().fontScale);
        int across = Math.max(1, Math.min(ids.size(), (int) room));
        if (across == 3 && ids.size() == 4) across = 2;
        List<View> cells = new ArrayList<>();
        for (String id : ids) switch (id) {
            case "input": cells.add(action("input", L.t("Источник"), false, () -> { if (capOk(TvCaps.INPUTS)) tvKey(Atv.INPUT); })); break;
            case "file": cells.add(action("phone", L.t("Файл на ТВ"), false, this::pickFiles)); break;
            case "settings": cells.add(action("gear", L.t("Настройки ТВ"), false, this::tvSettings)); break;
            default: {
                View c = action("moon", at > 0 ? L.f("в %s", hhmm(at)) : L.t("Таймер сна"), at > 0, this::showSleepMenu);
                if (at > 0) c.setContentDescription(L.t("Таймер сна") + ", " + L.f("в %s", hhmm(at)));
                cells.add(c);
            }
        }
        ui.grid(actions, cells, across, 0);
    }

    private View action(String glyph, String name, boolean on, Runnable go) {
        LinearLayout c = ui.col();
        c.setGravity(Gravity.TOP | Gravity.CENTER_HORIZONTAL);        // the pictures in one line, whether a name takes one line or two
        c.setMinimumHeight(ui.dp(60));
        c.setPadding(ui.dp(4), ui.dp(8), ui.dp(4), ui.dp(8));
        c.setBackground(ui.rippleRound(on ? ui.accA(0.12f) : 0, 14));
        c.addView(ui.icon(glyph, on ? ui.accentInk : ui.onSurfVar, 22), Ui.lp(ui.dp(22), ui.dp(22)));
        TextView t = ui.new Fit(name, 12, on ? ui.accentInk : ui.fg, on, 2);
        t.setGravity(Gravity.CENTER);
        c.addView(t, ui.margins(Ui.lp(-1, -2), 0, 5, 0, 0));
        c.setFocusable(true);
        c.setContentDescription(name);
        c.setOnClickListener(v -> go.run());
        return c;
    }

    private void tvSettings() {
        final String h = host;
        if (!capOk(TvCaps.SETTINGS)) return;
        if (own() == null && adbOk() && !demo) tvShell(h, "am start -a android.settings.SETTINGS", null);
        else tvKey(176);
    }

    private void showSleepMenu() {
        final boolean on = SleepTimer.endsAt(this) > 0;
        List<String> names = new ArrayList<>();
        List<Runnable> acts = new ArrayList<>();
        if (on) { names.add(L.t("Выключить таймер")); acts.add(() -> { SleepTimer.cancel(this); toast(L.t("Таймер сна выключен")); sync(); }); }
        for (int m : new int[]{15, 30, 45, 60, 90, 120}) {
            names.add(sleepLabel(m));
            acts.add(() -> {
                if (host == null) showError(L.t("Устройство не выбрано"));
                else if (capOk(TvCaps.SLEEP)) { SleepTimer.set(this, host, m, links.ids().get(host)); toast(L.f("ТВ выключится в %s", hhmm(SleepTimer.endsAt(this)))); }
                sync();
            });
        }
        names.add(L.t("Отмена")); acts.add(null);
        String[] n = names.toArray(new String[0]);
        Runnable[] a = acts.toArray(new Runnable[0]);
        String of = on ? sleepTv() + " · " + L.f("в %s", hhmm(SleepTimer.endsAt(this))) : null;       // one timer: which TV it turns off
        if (on) ui.askRisky(this, L.t("Таймер сна"), of, null, n, a); else ui.ask(this, L.t("Таймер сна"), null, null, n, a);
    }

    /** The TV the timer was set on: not always the one chosen now. */
    private String sleepTv() {
        String h = prefs.getString("sleepHost", host);
        if (h == null || h.equals(host)) return nz(devName, L.t("Телевизор"));
        for (Discovery.Device d : withManual(lastFound)) if (h.equals(d.host)) return displayName(d);
        return h;
    }

    private static String sleepLabel(int m) {
        if (m < 60) return L.f("Через %d мин", m);
        if (m == 60) return L.t("Через 1 час");
        if (m == 90) return L.t("Через 1,5 часа");
        return L.f("Через %d часа", m / 60);
    }

    private String hhmm(long t) { return android.text.format.DateFormat.getTimeFormat(this).format(new java.util.Date(t)); }

    /** The pairing code: 0–9 and A–F, upper case; an O is a 0 (they look alike on the TV). */
    static final InputFilter PIN_CHARS = (src, start, end, dst, dStart, dEnd) -> {
        StringBuilder b = new StringBuilder();
        boolean same = true;
        for (int i = start; i < end; i++) {
            char c = Character.toUpperCase(src.charAt(i));
            if (c == 'O') c = '0';
            if (c >= '0' && c <= '9' || c >= 'A' && c <= 'F') b.append(c);
            if (c != src.charAt(i) || !(c >= '0' && c <= '9' || c >= 'A' && c <= 'F')) same = false;
        }
        return same ? null : b.toString();
    };

    private void submitPin() {
        String code = pinEdit.getText().toString().trim().toUpperCase(Locale.ROOT);
        if (code.length() == 6 && pairState.equals("pin")) atv.finishPairing(code);
    }

    // ================================================================ first steps

    private android.app.Dialog setupDlg;
    private boolean welcomeShowing;
    /** The person chose the TV in the list (First steps waits for this, not for auto-discovery). */
    private boolean tvPicked;
    /** First steps, debugging: the last pairing-code result (null: none yet / it worked). */
    private String adbPairMsg;
    private Runnable setupTick;

    /** "First steps": on the first start, and again from Settings. */
    private void maybeSetup() {
        if (ir.handles(host)) return;                                 // IR: nothing to set up on the TV
        if (prefs.getBoolean("setup_shown", false) || setupDlg != null || welcomeShowing) return;
        main.postDelayed(() -> {                                      // re-checked when it fires: the welcome may be up
            if (isFinishing() || isDestroyed() || welcomeShowing || setupDlg != null || prefs.getBoolean("setup_shown", false)) return;
            showSetup(-1);
        }, 900);
    }

    private static final int SETUP_TV = 0, SETUP_PAIR = 1, SETUP_ADB = 2, SETUP_DONE = 3;

    /** Where First steps start: the first step this TV hasn't done; no TV yet, or all done, the TV list. */
    private int firstUnfinished() {
        if (host == null || ir.handles(host)) return SETUP_TV;
        TvLink k = own();
        if (k != null) return k.asks() && !letIn(k) ? SETUP_PAIR : SETUP_TV;
        if (!paired()) return SETUP_PAIR;
        if (!adbOk()) return SETUP_ADB;
        return SETUP_TV;
    }

    /** The TV has allowed this phone. Some Samsungs let it in without asking and give no token: "ready" tells. */
    private boolean letIn(TvLink k) { return k.allowed(host) || isSamsung() && samState.equals("ready"); }

    /** The helper ran on the TV: there are app icons from it. */
    private boolean helperReady() {
        for (String[] a : apps()) if (TvIcons.icon(this, a[2]) != null) return true;
        return false;
    }

    /** The TV's menus on the way to debugging, animated on Android 9+: in Russian, for everyone else in English.
     *  tv_adb_howto.webp (the PC and the Mac show it) cut to the line to press: whole, its letters were 5 dp high on a phone. */
    static android.graphics.drawable.Drawable howtoAnim(Context c) {
        int pic = L.english() ? R.raw.tv_adb_steps_en : R.raw.tv_adb_steps;
        try {
            if (Build.VERSION.SDK_INT >= 28) {
                return android.graphics.ImageDecoder.decodeDrawable(           // started by Motion.picture
                        android.graphics.ImageDecoder.createSource(c.getResources(), pic));
            }
            try (InputStream in = c.getResources().openRawResource(pic)) {
                Bitmap b = BitmapFactory.decodeStream(in);                   // older: the first picture
                return b == null ? null : new android.graphics.drawable.BitmapDrawable(c.getResources(), b);
            }
        } catch (Exception e) { return null; }
    }

    /** First steps, done: the chosen TV as a card like in the TV list, with what works marked ✓. */
    private View setupTvCard() {
        Discovery.Device dev = null;
        for (Discovery.Device x : devices) if (x.host.equals(host)) { dev = x; break; }
        String name = dev != null ? dev.name : devName != null ? devName : host;
        String model = dev == null || dev.model == null || "manual".equals(dev.model) || "adb".equals(dev.model) ? null : dev.model;
        LinearLayout c = ui.card();
        c.setBackground(ui.round(ui.accA(0.14f), 14));
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        r.addView(ui.icon("tv_play", ui.accent, 24), Ui.lp(ui.dp(26), ui.dp(26)));
        LinearLayout t = ui.col();
        t.setPaddingRelative(ui.dp(12), 0, ui.dp(8), 0);
        TextView n = ui.text(name, 16, ui.fg, true);
        n.setSingleLine(true);
        n.setEllipsize(TextUtils.TruncateAt.END);
        t.addView(n);
        TextView sub = ui.text(model != null && !model.equals(name) ? model + " · " + host : host, 12, ui.mute, false);
        sub.setSingleLine(true);
        sub.setEllipsize(TextUtils.TruncateAt.END);
        sub.setPadding(0, ui.dp(2), 0, 0);
        t.addView(sub);
        List<String> tags = new ArrayList<>();
        TvLink ownK = own();
        if (isSamsung()) tags.add("Samsung Remote");
        else if (ownK != null) tags.add(ownK.tag() + (ownK.allowed(host) ? " ✓" : ""));
        else {
            if (model != null) tags.add("Cast");
            tags.add(paired() ? "Android TV Remote ✓" : "Android TV Remote");
            tags.add(adbOk() ? "ADB ✓" : "ADB");
        }
        TextView tg = ui.text(String.join("  ·  ", tags), 12, ui.accentInk, false);
        tg.setPadding(0, ui.dp(4), 0, 0);
        t.addView(tg);
        r.addView(t, Ui.lpW(1));
        TextView mark = ui.text("✓", 18, ui.accentInk, true);
        mark.setPaddingRelative(ui.dp(6), 0, 0, 0);
        r.addView(mark);
        c.addView(r);
        return c;
    }

    /** The remote step's picture: a TV with a 6-character code on its screen. */
    private static final class CodeTv extends android.graphics.drawable.Drawable {
        private final Ui ui;
        private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        CodeTv(Ui ui) { this.ui = ui; }
        @Override public void draw(android.graphics.Canvas c) {
            android.graphics.Rect b = getBounds();
            float w = b.width(), h = b.height(), sw = ui.dp(3);
            android.graphics.RectF scr = new android.graphics.RectF(b.left + sw, b.top + sw, b.right - sw, b.top + h * 0.82f);
            float r = ui.dp(14);
            p.setStyle(android.graphics.Paint.Style.FILL);
            p.setColor(ui.accA(0.10f));
            c.drawRoundRect(scr, r, r, p);
            p.setStyle(android.graphics.Paint.Style.STROKE);
            p.setStrokeWidth(sw);
            p.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            p.setColor(ui.accent);
            c.drawRoundRect(scr, r, r, p);
            float cx = b.exactCenterX(), sy = scr.bottom + h * 0.1f;             // the stand
            c.drawLine(cx - w * 0.16f, sy, cx + w * 0.16f, sy, p);
            p.setStyle(android.graphics.Paint.Style.FILL);
            p.setTypeface(android.graphics.Typeface.create(android.graphics.Typeface.MONOSPACE, android.graphics.Typeface.BOLD));
            p.setTextAlign(android.graphics.Paint.Align.CENTER);
            p.setTextSize(scr.height() * 0.30f);
            p.setLetterSpacing(0.12f);
            p.setColor(ui.fg);
            android.graphics.Paint.FontMetrics fm = p.getFontMetrics();
            c.drawText("A1B2C3", scr.centerX(), scr.centerY() - (fm.ascent + fm.descent) / 2, p);
        }
        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(android.graphics.ColorFilter f) {}
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }

    /** "First steps", full screen: the TV → the remote (a code on the TV) → debugging (the TV's
     *  menus shown as a short animation; then the 3 KB helper installs itself) → done. Each step
     *  moves on by itself once done; while waiting, a spinner and one line say for what. */
    /** start: the step to open at (SETUP_*), -1: the first one this TV hasn't done. */
    private void showSetup(int start) {
        final int TV = SETUP_TV, PAIR = SETUP_PAIR, ADB = SETUP_ADB, DONE = SETUP_DONE;
        final int[] step = {start >= 0 ? start : firstUnfinished()};
        if (host == null) step[0] = TV;
        final int[] shown = {-1};                                   // the step the field was last set up for
        final long[] askedAt = {0};                                 // "Check" pressed (elapsedRealtime), 0: not waiting
        final long[] helperAt = {0};                                // debugging works: the helper was asked for then
        adbPairMsg = null;
        if (!"yes".equals(prefs.getString("tv_helper", ""))) prefs.edit().putString("tv_helper", "ask").apply();   // asked in the debugging step
        AdbPair.start(this);                                        // the TV's pairing window, seen over mDNS
        final android.app.Dialog d = new android.app.Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar);
        d.requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);

        LinearLayout box = ui.col();
        final int side = narrow() ? 14 : 24;
        box.setPadding(ui.dp(side), ui.dp(12), ui.dp(side), ui.dp(20));
        LinearLayout top = ui.row();                                // the steps as pictures: done, now, ahead; close on the right
        LinearLayout dots = ui.row();
        final String[] marks = {"tv_play", "tv_plus", "gear"};
        ImageView[] dot = new ImageView[3];
        View[] way = new View[3];                                   // the line that leads to each
        for (int i = 0; i < 3; i++) {
            way[i] = new View(this);
            if (i > 0) dots.addView(way[i], ui.margins(Ui.lp(ui.dp(18), ui.dp(2)), 5, 0, 5, 0));
            dot[i] = new ImageView(this);
            dot[i].setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(8));
            dot[i].setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);      // the title says which step it is
            dots.addView(dot[i], Ui.lp(ui.dp(34), ui.dp(34)));
        }
        top.addView(dots, Ui.lpW(1));
        TextView close = ui.text("✕", 20, ui.mute, false);
        close.setPaddingRelative(ui.dp(14), ui.dp(10), ui.dp(4), ui.dp(10));
        close.setMinWidth(ui.dp(48));
        close.setMinHeight(ui.dp(48));
        close.setGravity(Gravity.CENTER);
        close.setContentDescription(L.t("Закрыть"));
        close.setBackground(ui.rippleOval(0x00000000));
        close.setClickable(true);
        close.setFocusable(true);
        close.setDefaultFocusHighlightEnabled(false);
        close.setOnClickListener(v -> d.dismiss());
        top.addView(close);
        box.addView(top);
        box.addView(new View(this), new LinearLayout.LayoutParams(-1, 0, 1f));   // the step in the middle

        FrameLayout art = new FrameLayout(this);                    // a picture of the step
        ImageView artIcon = new ImageView(this);
        artIcon.setPadding(ui.dp(28), ui.dp(28), ui.dp(28), ui.dp(28));
        artIcon.setBackground(ui.oval(ui.accA(0.12f)));
        art.addView(artIcon, new FrameLayout.LayoutParams(ui.dp(128), ui.dp(128), Gravity.CENTER));
        ImageView howto = new ImageView(this);
        howto.setAdjustViewBounds(true);
        howto.setScaleType(ImageView.ScaleType.FIT_CENTER);
        howto.setBackground(ui.round(0xFF202430, 18));
        howto.setClipToOutline(true);
        art.addView(howto, new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER));
        ImageView codeTv = new ImageView(this);                     // the remote step: a TV showing a code
        codeTv.setImageDrawable(new CodeTv(ui));
        art.addView(codeTv, new FrameLayout.LayoutParams(ui.dp(220), ui.dp(150), Gravity.CENTER));
        art.setMinimumHeight(ui.dp(150));
        box.addView(art, ui.margins(Ui.lp(-1, -2), 0, 20, 0, 24));

        TextView title = ui.text("", 24, ui.fg, true);
        box.addView(title);
        TextView body = ui.text("", 15, ui.fgA(0.7f), false);
        body.setLineSpacing(ui.dp(3), 1f);
        box.addView(body, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        body.setPadding(0, 0, 0, ui.dp(10));                        // the TV list opens right under it: not against the words
        setupAt = body;
        FrameLayout tvCard = new FrameLayout(this);                 // done: the TV as in the TV list, with its marks
        box.addView(tvCard, ui.margins(Ui.lp(-1, -2), 0, 16, 0, 0));
        EditText code = ui.field("", true);
        code.setTextSize(20);
        code.setGravity(Gravity.CENTER);
        code.setLetterSpacing(0.2f);
        box.addView(code, ui.margins(Ui.lp(-1, -2), 0, 18, 0, 0));

        LinearLayout status = ui.row();                             // what we wait for (spinner) or what went wrong
        View spin = new Motion.Spinner(this, ui.accent);
        status.addView(spin, ui.margins(Ui.lp(ui.dp(18), ui.dp(18)), 0, 0, 10, 0));
        TextView statusText = ui.text("", 14, ui.fgA(0.75f), false);
        statusText.setLineSpacing(ui.dp(2), 1f);
        status.addView(statusText, Ui.lpW(1));
        box.addView(status, ui.margins(Ui.lp(-1, -2), 0, 16, 0, 0));

        box.addView(new View(this), new LinearLayout.LayoutParams(-1, 0, 1.4f)); // the buttons at the bottom
        TextView main1 = ui.text("", 16, ui.onAccent, true);
        main1.setGravity(Gravity.CENTER);
        main1.setMinHeight(ui.dp(54));
        main1.setBackground(ui.rippleRound(ui.accent, 16));
        box.addView(main1, ui.margins(Ui.lp(-1, -2), 0, 24, 0, 0));
        TextView skip = ui.text(L.t("Пропустить"), 15, ui.mute, false);
        skip.setGravity(Gravity.CENTER);
        skip.setMinHeight(ui.dp(48));
        skip.setBackground(ui.rippleRound(0, 14));
        skip.setClickable(true);
        skip.setFocusable(true);
        box.addView(skip, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setOnApplyWindowInsetsListener((v, ins) -> {        // edge to edge: keep clear of the bars
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets b = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });
        scroll.addView(box, new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER_HORIZONTAL));
        ui.column(box, 480);                                        // tablets: the picture and the keys not across the whole screen
        d.setContentView(scroll);
        android.view.Window w = d.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(ui.page));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.setStatusBarColor(ui.page);
            w.setNavigationBarColor(ui.page);
            w.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
            if (Build.VERSION.SDK_INT >= 30) {
                WindowInsetsController c = w.getInsetsController();
                if (c != null) {
                    int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                    c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
                }
            }
        }

        final Runnable[] render = new Runnable[1];
        // the code is sent by itself once it is whole
        code.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            public void onTextChanged(CharSequence s, int a, int b, int c) {}
            public void afterTextChanged(android.text.Editable s) {
                String c = s.toString().replaceAll("\\s", "");
                if (step[0] == PAIR && pairState.equals("pin") && !pairMsg.isEmpty()) { pairMsg = ""; render[0].run(); }
                if (c.length() != 6) return;
                if (step[0] == PAIR && pairState.equals("pin")) atv.finishPairing(c);
                else if (step[0] == ADB && adbPairMsg == null) main1.performClick();
            }
        });
        render[0] = () -> {
            int s = step[0];
            if (shown[0] != s) {                                    // a new step: an empty field, its own keyboard
                shown[0] = s;
                askedAt[0] = 0;
                code.setText("");
                code.setInputType(s == ADB ? InputType.TYPE_CLASS_NUMBER
                        : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
                code.setFilters(s == ADB ? new InputFilter[]{new InputFilter.LengthFilter(6)}
                        : new InputFilter[]{PIN_CHARS, new InputFilter.LengthFilter(6)});
                if (s == ADB && howto.getDrawable() == null) Motion.picture(howto, howtoAnim(this));
                scroll.scrollTo(0, 0);
            }
            if (!Integer.valueOf(s).equals(dots.getTag())) {
                dots.setTag(s);
                for (int i = 0; i < 3; i++) {
                    dot[i].setBackground(ui.oval(i == s ? ui.accent : i < s ? ui.accA(0.2f) : ui.fgA(0.08f)));
                    dot[i].setImageDrawable(new Ui.Glyph(marks[i], i == s ? ui.onAccent : i < s ? ui.accentInk : ui.fgA(0.45f), 1.6f));
                    way[i].setBackground(ui.round(i <= s ? ui.accA(0.45f) : ui.fgA(0.15f), 1));
                }
            }
            dots.setVisibility(s == DONE ? View.INVISIBLE : View.VISIBLE);
            boolean anim = s == ADB && howto.getDrawable() != null
                    && !(helperAsking());
            howto.setVisibility(anim ? View.VISIBLE : View.GONE);
            codeTv.setVisibility(s == PAIR ? View.VISIBLE : View.GONE);
            artIcon.setVisibility(anim || s == PAIR ? View.GONE : View.VISIBLE);
            tvCard.setVisibility(s == DONE ? View.VISIBLE : View.GONE);
            skip.setVisibility(s == TV || s == DONE ? View.GONE : View.VISIBLE);
            boolean showCode = false, busy = false;
            String wait = null, err = null;                         // the status line
            switch (s) {
                case TV:
                    artIcon.setImageDrawable(new Ui.Glyph("tv_play", ui.accent, 1.6f));
                    title.setText(L.t("Выберите телевизор"));
                    body.setText(L.t("Телефон и ТВ — в одной сети Wi‑Fi."));
                    main1.setText(L.t(devices.isEmpty() ? "Найти" : "Выбрать"));
                    main1.setOnClickListener(v -> openPicker());
                    if (tvPicked && host != null) wait = L.t("Подключаюсь…");
                    break;
                case PAIR: {
                    TvLink k = own();
                    if (k != null && k.asks()) {                     // a TV that asks on its own screen (LG, Samsung): no code
                        codeTv.setVisibility(View.GONE);
                        artIcon.setVisibility(View.VISIBLE);
                        artIcon.setImageDrawable(new Ui.Glyph("tv_play", ui.accent, 1.6f));
                        title.setText(L.t("Разрешите на ТВ"));
                        body.setText(L.t("Телевизор спросит разрешение на своём экране."));
                        if (samState.equals("denied") || samState.equals("error") || samState.equals("offline"))
                            err = samState.equals("denied") ? L.t("ТВ не разрешил подключение") : offlineCause();
                        else wait = samState.equals("waiting") ? k.askText() : L.t("Подключаюсь…");
                        main1.setText(L.t("Спросить ещё раз"));
                        main1.setOnClickListener(v -> {
                            if (host == null) { step[0] = TV; render[0].run(); return; }
                            samState = "";
                            k.ask(host);
                            render[0].run();
                        });
                        break;
                    }
                    title.setText(L.t("Свяжите пульт"));
                    boolean pin = pairState.equals("pin") || pairState.equals("verifying");
                    body.setText(pin ? L.t("Введите код с экрана ТВ.") : L.t("На ТВ появится код из 6 символов."));
                    showCode = pin;
                    code.setHint("A1B2C3");
                    if (pairState.equals("starting")) { wait = L.t("Жду код на ТВ…"); busy = true; }
                    else if (pairState.equals("verifying")) { wait = L.t("Проверяю код…"); busy = true; }
                    else if (pairState.equals("failed")) err = pairMsg.isEmpty() ? L.t("Не получилось. Попробуйте ещё раз.") : pairMsg;
                    else if (pin && !pairMsg.isEmpty()) {           // a wrong code: the same code on the TV still holds
                        err = pairMsg;
                        if (!pairMsg.equals(code.getTag())) { code.setTag(pairMsg); code.requestFocus(); code.selectAll(); }
                    }
                    if (pin && pairMsg.isEmpty()) code.setTag(null);
                    main1.setText(pin ? L.t("Связать") : pairState.equals("failed") ? L.t("Ещё раз") : L.t("Показать код"));
                    main1.setOnClickListener(v -> {
                        if (host == null) { step[0] = TV; render[0].run(); return; }
                        if (pin) atv.finishPairing(code.getText().toString().replaceAll("\\s", ""));
                        else atv.startPairing(host);
                        render[0].run();
                    });
                    break;
                }
                case ADB: {
                    artIcon.setImageDrawable(new Ui.Glyph("gear", ui.accent, 1.6f));
                    title.setText(L.t("Включите отладку на ТВ"));
                    Integer pp = host == null ? null : AdbPair.pairPorts.get(host);
                    String st = Adb.lastState;
                    if (helperAsking()) {   // nothing goes onto the TV unasked
                        title.setText(L.t("Названия и значки приложений ТВ"));
                        body.setText(L.t("FlingPort поставит на ТВ помощник: он только читает названия и значки."));
                        main1.setText(L.t("Поставить"));
                        main1.setOnClickListener(v -> {
                            prefs.edit().putString("tv_helper", "yes").apply();
                            fetchTileIcons(apps());
                            render[0].run();
                        });
                    } else if (adbOk()) {
                        body.setText(L.t("Отладка работает."));
                        wait = L.t("Ставлю помощник на ТВ…");
                        busy = true;
                        main1.setText(L.t("Проверить"));
                    } else if (pp != null) {                         // the TV's "pairing code" window is open
                        body.setText(L.t("Введите 6 цифр из окна на ТВ."));
                        showCode = true;
                        code.setHint("123456");
                        if (L.t("Связываю…").equals(adbPairMsg)) { wait = adbPairMsg; busy = true; }
                        else err = adbPairMsg;
                        main1.setText(L.t("Связать"));
                        main1.setOnClickListener(v -> {
                            String c = code.getText().toString().replaceAll("[^0-9]", "");
                            if (c.length() != 6) { adbPairMsg = L.t("Код — 6 цифр с экрана ТВ."); render[0].run(); return; }
                            adbPairMsg = L.t("Связываю…");
                            render[0].run();
                            final String h = host;
                            bg(() -> {
                                String msg = null;
                                try { adb.pair(h, pp, c); }
                                catch (Exception e) { msg = e.getMessage() == null ? L.t("Не получилось.") : Cast.message(e); }
                                final String m = msg;
                                main.post(() -> {
                                    adbPairMsg = m;
                                    if (m == null) { AdbPair.pairPorts.remove(h); adbNext = 0; pollAdb(); }
                                    render[0].run();
                                });
                            });
                        });
                    } else {
                        body.setText(L.t("Как на картинке: 7 раз «Сборка», затем «Отладка по USB» или «Отладка по Wi‑Fi» → «Подключить по коду»."));
                        if ("asking".equals(st)) {                   // the TV shows "Allow debugging?"
                            long left = askedAt[0] == 0 ? 0 : 90 - (SystemClock.elapsedRealtime() - askedAt[0]) / 1000;
                            wait = L.t("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить».")
                                    + (left > 0 ? String.format(Locale.ROOT, "  %d:%02d", left / 60, left % 60) : "");
                        } else if (askedAt[0] != 0) {
                            if ("?".equals(st)) { wait = L.t("Проверяю…"); busy = true; }
                            else if ("unauthorized".equals(st)) err = L.t("Окна на ТВ нет? Выключите и включите «Отладка по USB», затем «Проверить».");
                            else if ("closed".equals(st)) err = L.t("ТВ не ответил: отладка выключена.");
                            else if ("unpaired".equals(st)) err = L.t("На ТВ: «Отладка по Wi‑Fi» → «Подключить устройство с помощью кода».");
                            else err = L.t("Не получилось: ") + st;
                        }
                        main1.setText("asking".equals(st) ? L.t("Спросить ещё раз") : L.t("Проверить"));
                        main1.setOnClickListener(v -> {
                            if (host == null) { step[0] = TV; render[0].run(); return; }
                            main.postDelayed(() -> { adbNext = 0; pollAdb(); }, 600);   // after a dropped ask ends
                            askedAt[0] = SystemClock.elapsedRealtime();
                            adbPairMsg = null;
                            AdbPair.start(this);
                            adb.promptNow(host);
                            Adb.lastState = "?";
                            adbNext = 0; pollAdb();
                            render[0].run();
                        });
                    }
                    break;
                }
                default: {
                    artIcon.setImageResource(AppIcon.now(MainActivity.this).icon);
                    title.setText(L.t("Всё готово"));
                    TvLink ownK = own();
                    boolean all = host != null && (ownK != null ? letIn(ownK) : paired() && adbOk());
                    body.setText(all ? "" : L.t("Остальное — потом: Настройки → «Первые шаги»."));
                    String key = host + "|" + paired() + "|" + adbOk();
                    if (!key.equals(tvCard.getTag())) {             // the TV card, as in the TV list
                        tvCard.setTag(key);
                        tvCard.removeAllViews();
                        if (host != null) tvCard.addView(setupTvCard());
                    }
                    main1.setText(L.t("Начать"));
                    main1.setOnClickListener(v -> d.dismiss());
                }
            }
            body.setVisibility(body.length() == 0 ? View.GONE : View.VISIBLE);
            if (code.getVisibility() != (showCode ? View.VISIBLE : View.GONE)) {
                code.setVisibility(showCode ? View.VISIBLE : View.GONE);    // only on change: keeps the focus
                if (!showCode) {                                    // the code is in: the keyboard goes too
                    android.view.inputmethod.InputMethodManager im = getSystemService(android.view.inputmethod.InputMethodManager.class);
                    if (im != null) im.hideSoftInputFromWindow(code.getWindowToken(), 0);
                }
            }
            boolean asking = s == ADB && helperAsking();
            main1.setVisibility(s == ADB && adbOk() && !asking ? View.GONE : View.VISIBLE);
            skip.setText(asking ? L.t("Без помощника") : L.t("Пропустить"));
            main1.setEnabled(!busy);
            main1.setAlpha(busy ? 0.45f : 1f);
            String line = err != null ? err : wait;
            status.setVisibility(line == null || line.isEmpty() ? View.INVISIBLE : View.VISIBLE);
            spin.setVisibility(err == null ? View.VISIBLE : View.GONE);
            statusText.setText(line);
            statusText.setTextColor(err != null ? ui.redInk : ui.fgA(0.75f));
        };
        skip.setOnClickListener(v -> {
            if (step[0] == ADB && helperAsking())
                prefs.edit().putString("tv_helper", "no").apply();   // tiles by name, no icons
            TvLink k = own();
            if (step[0] == PAIR && k != null && k.asks()) step[0] = DONE;   // no ADB steps there
            else step[0]++;
            render[0].run();
        });
        setupTick = new Runnable() {
            @Override public void run() {
                int s = step[0];
                long now = SystemClock.elapsedRealtime();
                String helper = prefs.getString("tv_helper", "");
                if (s == ADB && adbOk() && helper.equals("yes") && helperAt[0] == 0) { helperAt[0] = now; fetchTileIcons(apps()); }
                TvLink k = own();
                boolean asks = k != null && k.asks();
                boolean done = s == TV ? tvPicked && host != null
                        : s == PAIR && asks ? letIn(k) && samState.equals("ready")
                        : s == PAIR ? paired()
                        : s == ADB && adbOk() && (helper.equals("no")
                            || helper.equals("yes") && (helperReady() || helperAt[0] > 0 && now - helperAt[0] > 15000));
                if (done) step[0] = s == TV && k != null && (!asks || isSamsung() && k.allowed(host)) ? DONE   // nothing to allow, or allowed before
                        : s == PAIR && asks ? DONE : s + 1;                         // allowed on the TV, no ADB
                render[0].run();                                    // every second: the countdown, the TV's answers
                main.postDelayed(this, 1000);
            }
        };
        render[0].run();                                            // the TV list, or straight at the unfinished step
        d.setCancelable(false);                                     // a Back swipe must not lose the steps: ✕ closes
        d.setOnDismissListener(x -> {
            main.removeCallbacks(setupTick);
            setupDlg = null;
            setupAt = null;
            if (!destroyed) prefs.edit().putBoolean("setup_shown", true).apply();   // closed by the person, not by a restart
        });
        setupDlg = d;
        d.show();
        setupTick.run();
        if (step[0] == TV) {
            tvPicked = false;
            openPicker();                                           // the TVs first, on top; then the steps
        }
    }

    // ================================================================ the TV itself (the helper's "info")

    /** Fling Agent on the TV in a few words (it answers the shell over ADB): "работает ✓", "мало
     *  места (348 MB)", or "не установлен — ставит FlingPort для ПК". Background thread. */
    private String agentStatus(String h) {
        String out;
        try {
            out = agent.health(h);
            if (out == null) out = sh(h, "content query --uri content://app.fling.tv.state/health");
        }
        catch (Exception e) { return L.t("нет ответа"); }
        if (out == null || !out.contains("Row:")) return L.t("не установлен");
        List<String> probs = new ArrayList<>();
        Matcher m = Pattern.compile("key=problem, value=(\\w+)\\s+([^\\n]*)").matcher(out);
        while (m.find()) {
            String code = m.group(1), d = m.group(2).trim();
            if (code.equals("net_standby_off") || code.equals("vendor_suspend") || code.equals("wifi_sleeps")) continue;
            String w = code.equals("disk_low") ? L.t("мало места") : code.equals("ram_low") ? L.t("мало памяти")
                    : code.equals("hot") ? L.t("перегрев") : code.equals("wifi_weak") ? L.t("слабый Wi‑Fi")
                    : code.equals("adb_off") ? L.t("отладка выключена") : code;
            probs.add(d.isEmpty() ? w : w + " (" + d + ")");
        }
        return probs.isEmpty() ? L.t("работает ✓") : String.join(", ", probs);
    }

    /** Model, Android, screen, memory and storage of the TV, read by the helper; and what can be
     *  done to it: close the app on screen, clear the apps' cache, its settings, restart. */
    private void showTvInfo() {
        final String h = host;
        if (h == null) { showError(L.t("Устройство не выбрано")); return; }
        if (noAdbHere()) return;
        if (!adbOk()) {
            needAdb(L.t("Сведения о ТВ и действия с ним работают через отладку по Wi‑Fi."));
            return;
        }
        say(L.t("Спрашиваю ТВ…"));
        bg(() -> {
            Map<String, String> m;
            try { m = agent.info(h); if (m == null) m = TvIcons.info(this, adb, h); }
            catch (Exception e) { main.post(() -> { hideNotice.run(); showError(L.t("ТВ не ответил: ") + e.getMessage(), fix(L.t("Повторить"), this::showTvInfo)); }); return; }
            final Map<String, String> info = m;
            String says = agentStatus(h), version = "";
            int code = this.agent.code(h);
            try {
                if (code == 0) code = TvAgent.installed(adb, h);
                if (code > 0) version = TvAgent.version(adb, h);
            } catch (Exception e) { if (code == 0) code = -1; }           // not known: neither put on nor taken off
            if (code != 0 && says.equals(L.t("не установлен"))) says = L.t("нет ответа");
            final String agent = version.isEmpty() ? says : version + " · " + says;
            final int agentCode = code;
            main.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                hideNotice.run();
                tvInfo(h, info, agent, agentCode);
            });
        });
    }

    private void tvInfo(String h, Map<String, String> info, String agent, int agentCode) {
        final android.app.Dialog[] d = new android.app.Dialog[1];
        LinearLayout col = ui.col();
        LinearLayout head = ui.row();
        LinearLayout who = ui.col();
        who.addView(ui.text(nz(devName, L.t("Телевизор")), 20, ui.fg, true));
        String model = (nz(info.get("manufacturer"), "") + " " + nz(info.get("model"), "")).trim();
        who.addView(ui.text((model.isEmpty() ? "" : model + " · ") + "Android " + nz(info.get("android"), "?")
                + (info.get("security") != null ? " · " + L.f("патч %s", info.get("security")) : ""), 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 4, 8, 0));
        head.addView(who, Ui.lpW(1));
        View x = ui.key("close", null, 40, false, v -> d[0].dismiss());
        x.setContentDescription(L.t("Закрыть"));
        head.addView(x, Ui.lp(ui.dp(48), ui.dp(48)));
        col.addView(head);

        android.content.res.Configuration f = getResources().getConfiguration();
        final int across = f.fontScale > 1.3f || f.screenWidthDp / f.fontScale < 270 ? 1 : 2;
        List<View> cells = new ArrayList<>();
        cells.add(tvRoom(L.t("Память"), info.get("ram_free"), info.get("ram_total")));
        cells.add(tvRoom(L.t("Хранилище"), info.get("disk_free"), info.get("disk_total")));
        cells.add(ui.fact(L.t("Экран"), nz(info.get("screen"), "?").replace("x", " × ") + (info.get("refresh") != null ? " · " + unit(L.f("%s Гц", info.get("refresh"))) : "")));
        cells.add(ui.fact(L.t("Работает"), uptime(info.get("uptime"))));
        cells.add(ui.fact(L.t("Приложений"), nz(info.get("apps"), "?")));
        ui.grid(col, cells, across, 16);
        col.addView(agentCard(d, h, agent, agentCode), ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));

        cells.clear();
        final String app = tvApp != null && !TvApps.HIDDEN.contains(tvApp) ? tvApp : null;
        if (app != null) cells.add(tvAct(d, "close", L.f("Закрыть «%s»", appName(app)),
                () -> tvShell(h, "am force-stop " + app, L.f("«%s» закрыто", appName(app)))));

        if (SpeakerService.supported()) cells.add(tvAct(d, "waves",         // the phone's music and games through the TV (#4)
                h.equals(SpeakerService.runningHost) ? L.t("Вернуть звук на телефон") : L.t("Звук телефона на ТВ"), () -> speakerAsk(h)));
        cells.add(tvAct(d, "broom", L.t("Очистить кэш приложений"), () -> clearTvCache(h, info.get("disk_free"))));
        cells.add(tvAct(d, "apps", L.t("Приложения"), () -> {
            try {
                Intent go = new Intent().setClassName(this, "app.fling.AppsActivity").putExtra("host", h).putExtra("port", 5555);
                if (h.equals(host) && !demo) go.putExtra("tiles", appsKey()).putExtra("tiles_now", tilesJson(apps()));
                startActivity(go);
            }
            catch (Exception e) { showError(e.getMessage()); }
        }));
        cells.add(tvAct(d, "gear", L.t("Настройки ТВ"), () -> tvShell(h, "am start -a android.settings.SETTINGS", null)));
        if (h.equals(host)) cells.add(tvAct(d, "refresh", L.t("Проверить связь"), this::showCheck));      // also where the answer about Wireless debugging is
        ui.grid(col, cells, across, 14);

        TextView again = ui.text(L.t("Перезагрузить"), 15, ui.redInk, true);
        again.setGravity(Gravity.CENTER);
        again.setMinHeight(ui.dim(R.dimen.tap));
        again.setPadding(ui.dp(16), ui.dp(10), ui.dp(16), ui.dp(10));
        again.setBackground(ui.rippleRound(0, 16));
        again.setFocusable(true);
        again.setOnClickListener(v -> {
            d[0].dismiss();
            ui.askRisky(this, L.t("Перезагрузить ТВ?"), L.t("Телевизор выключится и включится снова — около минуты."), null,
                    new String[]{L.t("Перезагрузить"), L.t("Отмена")},
                    new Runnable[]{() -> tvShell(h, "reboot", L.t("ТВ перезагружается…")), null});
        });
        col.addView(again, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        d[0] = ui.ask(this, null, null, col, new String[0], new Runnable[0]);
        d[0].setTitle(nz(devName, L.t("Телевизор")));                     // not drawn: TalkBack says it as the window opens
        tvShown = true;
        syncWifi();
        col.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View v) {}
            @Override public void onViewDetachedFromWindow(View v) { tvShown = false; syncWifi(); }
        });
    }

    /** A number stays on the line of its unit. */
    private static String unit(String s) { return s.replace(' ', '\u00a0'); }

    /** Memory or storage: the same with a bar of what is taken, red when hardly a tenth is left. */
    private View tvRoom(String name, String free, String total) {
        LinearLayout c = ui.fact(name, L.f("свободно %s из %s", unit(gb(free)), unit(gb(total))));
        final float all = parseLong(total), used = all <= 0 ? 0 : Math.max(0, Math.min(1, 1 - parseLong(free) / all));
        View bar = new View(this) {
            private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(android.graphics.Canvas k) {
                float w = getWidth(), h = getHeight(), to = Math.max(h, w * used);
                boolean rtl = getLayoutDirection() == LAYOUT_DIRECTION_RTL;
                p.setColor(ui.fgA(0.16f));
                k.drawRoundRect(0, 0, w, h, h / 2, h / 2, p);
                p.setColor(used > 0.9f ? ui.redInk : ui.accent);
                if (used > 0) k.drawRoundRect(rtl ? w - to : 0, 0, rtl ? w : to, h, h / 2, h / 2, p);
            }
        };
        c.addView(bar, 1, ui.margins(Ui.lp(-1, ui.dp(6)), 0, 8, 0, 4));
        return c;
    }

    /** Something to do with the TV: its picture over its name. */
    private View tvAct(android.app.Dialog[] d, String glyph, String name, Runnable act) {
        return ui.tile(glyph, name, false, v -> { d[0].dismiss(); act.run(); });
    }

    /** Fling Agent: what it is, its state on this TV, and putting it on or taking it off. `code`: 0 not there, -1 not known. */
    private View agentCard(android.app.Dialog[] d, String h, String state, int code) {
        LinearLayout c = ui.fact("Fling Agent", state);
        String what = L.t("Держит ТВ на связи во сне и предупреждает о неполадках."),        // the phone has no dimming to offer
                rest = L.t("Пульт работает и без него. Меньше 110 КБ, без интернета, можно удалить.");
        c.addView(ui.text(what, 13, ui.fg, false), ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        c.addView(ui.text(rest, 12, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        c.setContentDescription("Fling Agent: " + state + ". " + what + " " + rest);
        Ui.Chips keys = ui.new Chips();
        if (code >= 0 && code < TvAgent.VERSION_CODE) {
            Ui.Fit put = ui.chip(code == 0 ? L.t("Установить") : L.t("Обновить"), v -> { d[0].dismiss(); installAgent(h); });
            put.setContentDescription(code == 0 ? L.t("Поставить Fling Agent") : L.t("Обновить Fling Agent"));
            keys.add(put);
        }
        if (code > 0) {
            Ui.Fit off = ui.chip(L.t("Удалить"), v -> { d[0].dismiss(); removeAgent(h); });
            off.setContentDescription(L.t("Удалить") + " Fling Agent");
            keys.add(off);
        }
        for (int i = 0; i < keys.getChildCount(); i++) { keys.getChildAt(i).setMinimumHeight(ui.dim(R.dimen.tap)); keys.getChildAt(i).setFocusable(true); }
        if (keys.getChildCount() > 0) c.addView(keys, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        return c;
    }

    private void removeAgent(String h) {
        ui.askRisky(this, L.f("Удалить Fling Agent с ТВ «%s»?", nz(devName, L.t("Телевизор"))),
                L.t("ТВ может пропадать из сети во сне, а предупреждений о месте и нагреве не будет. Затемнение, включённое с компьютера, снимется. Пульт и трансляция останутся."), null,
                new String[]{L.t("Удалить"), L.t("Отмена")},
                new Runnable[]{() -> bg(() -> {
                    try {
                        agent.undim(h);
                        TvAgent.remove(adb, h);
                        agent.forget(h);
                        main.post(() -> toast(L.t("Fling Agent удалён")));
                    } catch (Exception e) {
                        Diag.log("agent", String.valueOf(e));
                        main.post(() -> showError(L.t("Fling Agent не удалился: ") + e.getMessage(), fix(L.t("Повторить"), () -> removeAgent(h))));
                    }
                }), null});
    }

    private void installAgent(String h) {
        say(L.t("Ставлю Fling Agent. Если ТВ спросит — подтвердите на его экране."));
        bg(() -> {
            try {
                TvAgent.install(this, adb, h, true);
                agent.forget(h);
                main.post(() -> { hideNotice.run(); toast(L.t("Fling Agent работает")); });
            } catch (Exception e) {
                Diag.log("agent", String.valueOf(e));
                main.post(() -> { hideNotice.run(); showError(L.t("Fling Agent не установился: ") + e.getMessage()); });
            }
        });
    }

    private void tvShell(String h, String cmd, String done) {
        bg(() -> {
            try {
                sh(h, cmd);
                if (done != null) main.post(() -> toast(done));
            } catch (Exception e) { main.post(() -> showError(L.t("ТВ не ответил: ") + e.getMessage(), fix(L.t("Повторить"), () -> tvShell(h, cmd, done)))); }
        });
    }

    /** `pm trim-caches` asks Android to free that much from every app's cache; then how much it freed. */
    private void clearTvCache(String h, String freeBefore) {
        say(L.t("Очищаю кэш…"));
        bg(() -> {
            String msg;
            try {
                sh(h, "pm trim-caches 999G");
                Map<String, String> after = TvIcons.info(this, adb, h);
                long freed = parseLong(after.get("disk_free")) - parseLong(freeBefore);
                msg = freed > 1 << 20 ? L.f("Освобождено %s", gb(String.valueOf(freed))) : L.t("Кэш уже был пуст");
            } catch (Exception e) { msg = L.t("ТВ не ответил: ") + e.getMessage(); }
            final String m = msg;
            main.post(() -> { hideNotice.run(); toast(m); });
        });
    }

    private static long parseLong(String s) { try { return Long.parseLong(s); } catch (Exception e) { return 0; } }

    private static String gb(String bytes) {
        long b = parseLong(bytes);
        if (b <= 0) return "?";
        String g = String.format(java.util.Locale.ROOT, "%.1f", b / (double) (1L << 30));
        if (!L.english()) g = g.replace('.', ',');                   // 1,9 ГБ in Russian
        return b >= 1L << 30 ? g + " " + L.t("ГБ")
                : (b >> 20) + " " + L.t("МБ");
    }

    private static String uptime(String secs) {
        long s = parseLong(secs);
        long d = s / 86400, hh = s % 86400 / 3600, mm = s % 3600 / 60;
        return d > 0 ? L.f("%d д %d ч", d, hh) : hh > 0 ? L.f("%d ч %d мин", hh, mm) : L.f("%d мин", mm);
    }

    /** Short tips, one at a time, over the real screen (Tour); the long guide stays one tap away. */
    private void startTour() {
        List<Tour.Step> steps = new ArrayList<>();
        steps.add(new Tour.Step(tvRow, L.t("Ваш телевизор"),
                L.t("FlingPort находит ТВ в той же сети Wi‑Fi. Нажмите на имя ТВ — другой ТВ или добавить по IP.")));
        steps.add(new Tour.Step(setupBox, L.t("Связать"),
                L.t("Нажмите, и на ТВ появится код из 6 символов. После этого работают пауза, приложения и стрелки.")));
        steps.add(new Tour.Step(blocks.get("apps"), L.t("Приложения"),
                L.t("Плитки приложений ТВ. Удерживайте плитку и тяните, чтобы переставить.")));
        steps.add(new Tour.Step(blocks.get("modes"), L.t("Кнопки · Тачпад · Мышь"),
                L.t("Тачпад: свайп — стрелки, касание — OK. Мышь: курсор на ТВ, нужна отладка.")));
        if (analogBuilt) steps.add(new Tour.Step(blocks.get("pad"), L.t("Аналоговый пульт"),
                L.t("Край круга — стрелки, центр — OK, удержание — «Назад». Кнопки возвращаются в Настройках → «Пульт».")));
        steps.add(new Tour.Step(blocks.get("volume"), L.t("Громкость"),
                L.t("Кнопки громкости телефона тоже работают.")));
        steps.add(new Tour.Step(blocks.get("type"), L.t("Ввод текста"),
                L.t("Текст уходит в поле, открытое на ТВ. Микрофон: удерживайте и говорите.")));
        steps.add(new Tour.Step(blocks.get("custom"), L.t("Свои кнопки"),
                L.t("Клавиша пульта, приложение, текст или уровень громкости. Добавляются в настройке пульта — карандаш.")));
        steps.add(new Tour.Step(editKey, L.t("Вид панели"),
                L.t("Порядок блоков, размер и свои кнопки.")));
        steps.add(new Tour.Step(linkCard, L.t("Отправить видео"),
                L.t("В YouTube или браузере: «Поделиться» → «На телевизор». Или скопируйте ссылку и вставьте её здесь.")));
        steps.add(new Tour.Step(nowCard, L.t("Что играет"),
                L.t("Пауза, ±30 секунд и громкость того, что идёт на ТВ.")));
        steps.add(new Tour.Step(liveKey, "LIVE",
                L.t("Экран ТВ на телефоне: смотрите и управляйте — дома и через Tailscale.")));
        steps.add(new Tour.Step(gearView, L.t("Настройки"),
                L.t("Тема, язык и поведение пульта.")));
        steps.add(new Tour.Step(helpView, L.t("Подсказки"),
                L.t("Подсказки повторяет кнопка «?».")));
        Tour.start(this, ui, scroll, steps, () -> Help.show(this, ui));
    }

    // ================================================================ state → views

    static String clock(double t) {
        if (Double.isNaN(t) || t < 0) t = 0;
        long s = Math.round(t);
        long h = s / 3600, m = s % 3600 / 60, x = s % 60;
        return h > 0 ? String.format(Locale.ROOT, "%d:%02d:%02d", h, m, x) : String.format(Locale.ROOT, "%d:%02d", m, x);
    }

    private void updateTimes() {
        final Cast.Status st = view();
        if (st == null) return;
        if (st.noTime) { nowEl.setText(""); nowRem.setText(""); nowProg.set(0); return; }      // no dead 0:00
        double el = st.elapsedNow(), d = st.duration;
        nowEl.setText(clock(el));
        nowRem.setText(d > 0 && d > el ? "−" + clock(d - el) : "");
        nowProg.set(d > 0 ? (int) Math.round(el * 100 / d) : 0);
    }

    private static String appName(String pkg) {
        if (pkg == null) return null;
        String tile = tileNames.get(pkg);
        if (tile != null) return tile;
        String tv = TvIcons.peek(pkg);                              // as the TV itself calls it
        if (tv != null) return tv;
        String known = TvApps.knownName(pkg);
        if (known != null) return known;
        String tail = pkg.substring(pkg.lastIndexOf('.') + 1);
        return tail.isEmpty() ? pkg : Character.toUpperCase(tail.charAt(0)) + tail.substring(1);
    }

    private boolean adbWasOk;

    /** Offline: durable "Проверить связь". "Подключаюсь…" over 5 s: "Переподключить". Neither replays keys. */
    private void syncConnecting() {
        int ls = linkState();
        long now = SystemClock.elapsedRealtime();
        boolean networkTv = host != null && !ir.handles(host);
        boolean remote = networkTv && (atv.paired(host) || own() != null);
        if (ls == LINK_CONNECTING && remote && resumed) {
            if (connectingSince == 0) connectingSince = now;
            long left = connectingSince + WidgetState.RECHECK_CONNECTING_MS - now;
            if (left > 0) { main.removeCallbacks(syncLater); main.postDelayed(syncLater, left + 50); }
        } else if (ls != LINK_OFFLINE) {
            connectingSince = 0;
        }
        boolean offline = ls == LINK_OFFLINE && networkTv && resumed;
        boolean connecting = ls == LINK_CONNECTING && remote && resumed;
        long forMs = connectingSince > 0 ? now - connectingSince : 0;
        boolean show = WidgetState.offerRecheck(host != null, host != null && ir.handles(host),
                offline, connecting, forMs);
        if (show) {
            boolean check = WidgetState.recheckIsCheck(offline);
            reconnKey.setText(L.t(check ? "Проверить связь" : "Переподключить"));
            reconnKey.setContentDescription(L.t(check ? "Проверить связь" : "Переподключить"));
            reconnKey.setVisibility(View.VISIBLE);
        } else {
            reconnKey.setVisibility(View.GONE);
        }
        if (show && nowWhy.getVisibility() == View.GONE) {             // the key alone would hang in an empty strip
            nowWhy.setText(offline ? L.t("ТВ не отвечает. Он включён и в той же сети?") : L.t("Подключаюсь…"));
            nowWhy.setTextColor(offline ? ui.redInk : ui.mute);
            nowWhy.setVisibility(View.VISIBLE);
        }
        whyRow.setVisibility(editLayout || !show && nowWhy.getVisibility() == View.GONE ? View.GONE : View.VISIBLE);
        if (ls == LINK_UP && linkError(lastNotice) && noticeBar != null && noticeBar.getVisibility() == View.VISIBLE) hideNotice.run();
    }

    private final Runnable syncLater = this::sync;

    /** With no TV chosen the header says "Looking for devices…" this long after a search starts. */
    private static final int SEARCH_MS = 10_000;
    private long searchUntil;

    private void sync() {
        if (root == null || destroyed) return;
        syncWifi();
        if (adbOk() != adbWasOk) {                                  // ADB came (or went): the tiles may ask about icons
            adbWasOk = adbOk();
            buildApps();
        }
        final Cast.Status st = view();
        boolean paired = paired();

        if (chevron == null) {
            chevron = new Ui.Glyph("down", ui.fgA(0.55f), 1.6f);
            chevron.setBounds(0, 0, ui.dp(14), ui.dp(14));
        }
        if (host == null) {
            long left = searchUntil - SystemClock.elapsedRealtime();
            String none = left > 0 ? L.t("Ищу устройства…") : L.t("Выберите ТВ");
            if (left > 0) { main.removeCallbacks(syncLater); main.postDelayed(syncLater, left + 50); }
            pathChip.setSingleLine(false);                              // the app's own words: whole; a TV's name may end with "…"
            pathChip.setMaxLines(2);
            pathChip.setText(none);
            pathChip.setCompoundDrawablesRelative(null, null, chevron, null);
            tvRow.setContentDescription(none + ". " + L.t("Сменить"));
        } else {
            pathChip.setSingleLine(true);
            pathChip.setText(nz(devName, host));
            int ls = linkState();
            int dot = ls == LINK_UP ? ui.green : ls == LINK_OFFLINE ? ui.red : ui.fgA(0.3f);
            android.graphics.drawable.GradientDrawable d = ui.oval(dot);
            d.setBounds(0, 0, ui.dp(10), ui.dp(10));
            pathChip.setCompoundDrawablesRelative(d, null, chevron, null);
            tvRow.setContentDescription(nz(devName, host) + ". " + pathLabel().replaceAll("[.。।։]$", "") + ". " + L.t("Сменить"));
        }
        liveKey.setAlpha(host != null && adbOk() ? 1f : 0.45f);

        // now playing
        boolean media = st != null && st.hasMedia();
        nowCard.setVisibility(media ? View.VISIBLE : View.GONE);
        if (media) {
            String cid = st.contentId == null ? "" : st.contentId;
            boolean yt = cid.matches("[\\w-]{11}");
            String img = st.imageUrl != null ? st.imageUrl : yt ? "https://img.youtube.com/vi/" + cid + "/hqdefault.jpg" : artFor(st.title, st.subtitle);
            loadImage(img, nowArt);
            String title = st.title;
            String sub = st.subtitle != null ? st.subtitle : st.appName;
            if (title == null && yt) {
                if (ytTitles.containsKey(cid)) {
                    title = ytTitles.get(cid);
                    String a = ytTitles.get(cid + "#author");
                    if (a != null) sub = a + " · YouTube";
                } else fetchYoutubeTitle(cid, t -> sync());
            }
            if (st.stuck()) {
                // frozen Cast session: its cover/title are from long ago — don't show them
                loadImage(null, nowArt);
                String app = tvApp != null ? appName(tvApp) : (st.appName != null ? st.appName : "YouTube");
                title = app;
                sub = L.t("Название недоступно");
            }
            Motion.marquee(nowTitle);
            nowTitle.setText(title != null ? title : L.t("Воспроизводится"));
            nowSub.setText(sub == null ? "" : sub);
            nowSub.setVisibility(sub == null ? View.GONE : View.VISIBLE);
            updateTimes();
            boolean stuck = st.stuck();
            String icon = stuck ? (paired ? "pause" : "pause") : st.playing() ? "pause" : "play";
            playIcon.setImageDrawable(new Ui.Glyph(icon, "tonal".equals(ui.keyStyle) ? ui.accent : ui.keyInk(Ui.K_MAIN), 2.0f));
            nowHint.setText(stuck && !paired ? L.t("Для паузы и перемотки нажмите «Связать» ниже.") : "");
            nowHint.setVisibility(stuck && !paired ? View.VISIBLE : View.GONE);
            if (volPending < 0) {
                int[] av = AudioChain.own(adbOk() && !isSamsung(), tvVol, tvVolMax, atv.volume(host));
                if (av != null) {                                           // the TV's own volume: what the slider sets then (sendVolume)
                    castVol.set(Math.round(av[0] * 100f / av[1]));
                    castVolNum.setText(Math.round(av[0] * 100f / av[1]) + "%");
                } else if (st.volume >= 0) { castVol.set(st.volume); castVolNum.setText(st.volume + "%"); }
            }
            boolean queue = inQueue();
            boolean tvKeys = !queue && (tvMedia() || st.stuck()) && (paired() || adbOk());
            prevKey.setVisibility(queue || tvKeys ? View.VISIBLE : View.GONE);
            nextKey.setVisibility(queue || tvKeys ? View.VISIBLE : View.GONE);
            boolean ytId = st.contentId != null && st.contentId.matches("[\\w-]{11}");
            boolean ytApp = ytId || (tvApp != null && tvApp.contains("youtube")) || "YouTube".equals(st.appName);
            boolean ours = !tvMedia() && !st.stuck();                          // FlingPort's own cast session
            xLink.setVisibility(ytId ? View.VISIBLE : View.GONE);
            boolean ytLinked = ytOnTv(st) && ytExact();
            xSpeed.setVisibility((ours && !ytApp) || ytLinked ? View.VISIBLE : View.GONE);   // a media receiver, or YouTube over Lounge
            nowProg.setEnabled(st.duration > 0 && (ytLinked || !ytOnTv(st) && !st.noTime));   // YouTube without its code: ±30 s keys only
            xSpeed.setText(speedLabel(st.rate));
            xRestart.setVisibility(ours && st.duration > 0 ? View.VISIBLE : View.GONE);

            // five keys need 300 dp: on narrower phones a queue shows previous / play / next only
            boolean seekKeys = !(queue || tvKeys) || getResources().getConfiguration().screenWidthDp >= 360;
            seekBack.setVisibility(seekKeys ? View.VISIBLE : View.GONE);
            seekFwd.setVisibility(seekKeys ? View.VISIBLE : View.GONE);
            int gap = ui.dp(queue || tvKeys ? (seekKeys ? 14 : 24) : 28);
            if (gap1.getLayoutParams().width != gap) { gap1.getLayoutParams().width = gap; gap2.getLayoutParams().width = gap; gap1.requestLayout(); gap2.requestLayout(); }
        }
        // media notification + lock-screen controls (CastService) while the TV plays a Cast session
        Cast.Status cs = this.st;
        if (resumed && host != null && cs != null && cs.hasMedia() && !CastService.running && prefs.getBoolean("notify", true)
                && !String.valueOf(cs.contentId).equals(CastService.dismissed)) {
            askNotifications();
            CastService.show(this, host);
        }

        // link
        boolean hasLink = link != null;
        linkArtFrame.setVisibility(hasLink && youtubeId(link) != null ? View.VISIBLE : View.GONE);
        linkTitleView.setVisibility(hasLink ? View.VISIBLE : View.GONE);
        ((View) linkHost.getParent()).setVisibility(hasLink ? View.VISIBLE : View.GONE);
        linkEmpty.setVisibility(hasLink ? View.GONE : View.VISIBLE);
        linkCastRow.setVisibility(hasLink ? View.VISIBLE : View.GONE);
        if (hasLink) {
            linkTitleView.setText(nz(linkTitle, link));
            linkHost.setText(hostOf(link));
            boolean direct = isDirectMedia(link), yt = youtubeId(link) != null;
            if (direct) { linkKind.setText(own() != null ? L.t("видеофайл") : L.t("видеофайл · Chromecast")); linkKind.setTextColor(ui.greenInk); }
            else if (yt) { linkKind.setText(paired ? L.t("откроется в YouTube") : L.t("сначала «Связать»")); linkKind.setTextColor(paired ? ui.greenInk : ui.mute); }
            else { linkKind.setText(paired ? L.t("откроется на ТВ") : L.t("сначала «Связать»")); linkKind.setTextColor(ui.mute); }
            linkCastRow.setEnabled(host != null && (direct || paired));
            linkCastRow.title.setText(media ? L.t("Отправить вместо текущего") : L.t("Отправить"));
        }
        recentBox.removeAllViews();
        List<String[]> rec = recents();
        if (!rec.isEmpty()) {
            recentBox.addView(ui.separator());
            TextView l = ui.label(L.t("Недавние"));
            recentBox.addView(l, ui.margins(Ui.lp(-1, -2), 10, 4, 10, 4));
            for (String[] x : rec) {
                String t = x[1].isEmpty() ? x[0] : x[1];
                Ui.Row row = ui.row(t, "clock", hostOf(x[0]), false, v -> { setLink(x[0], x[1].isEmpty() ? null : x[1]); castLink(x[0], x[1].isEmpty() ? null : x[1]); });
                row.title.setTextSize(15);
                row.title.setMaxLines(1);                            // a page's title: one line
                row.trailing.setTextSize(12);
                recentBox.addView(row);
            }
        }

        // tv
        boolean starting = pairState.equals("starting");
        boolean pin = pairState.equals("pin") || pairState.equals("verifying");
        boolean idleLike = pairState.equals("idle") || pairState.equals("failed");
        startingBox.setVisibility(starting ? View.VISIBLE : View.GONE);
        pinBox.setVisibility(pin ? View.VISIBLE : View.GONE);
        pinEdit.setEnabled(!pairState.equals("verifying"));
        pinOk.setText(pairState.equals("verifying") ? "…" : L.t("Связать"));
        pinOk.setAlpha(pinEdit.getText().length() == 6 ? 1f : 0.4f);
        setupBox.setVisibility(idleLike && !paired && !noRemote() && !(editLayout || adbDrives() && linkState() == LINK_OFFLINE) ? View.VISIBLE : View.GONE);
        ctlBox.setVisibility(idleLike && (paired || (adbDrives() && !isSamsung())) ? View.VISIBLE : View.GONE);
        syncSetup();
        // one volume control: with the remote's − / + or its slider on screen the now-playing card shows none
        AudioChain slides = lay.hides("volume") && !lay.hides("sliders") && ctlBox.getVisibility() == View.VISIBLE ? chain() : null;
        boolean remoteVol = ctlBox.getVisibility() == View.VISIBLE && !lay.hides("volume") || slides != null && (slides.main.known() || slides.waiting);
        volSpk.setVisibility(remoteVol ? View.GONE : View.VISIBLE);
        castVol.setVisibility(remoteVol ? View.GONE : View.VISIBLE);
        castVolNum.setVisibility(remoteVol ? View.GONE : View.VISIBLE);
        volRow.setVisibility(remoteVol ? View.GONE : View.VISIBLE);
        samBox.setVisibility(own() != null ? View.VISIBLE : View.GONE);
        for (View v : samOnly) v.setVisibility(isSamsung() ? View.VISIBLE : View.GONE);
        String trouble = (pairState.equals("failed") || pin) && !pairMsg.isEmpty() ? pairMsg : "";     // a TV that is away: syncSetup says it
        pinFail.setText(trouble);
        pinFail.setVisibility(trouble.isEmpty() ? View.GONE : View.VISIBLE);
        if (paired || adbDrives()) {                              // ADB alone shows the remote too: same state
            TvLink ownK = own();
            String now = ownK != null
                    ? (samState.equals("ready") ? ownK.label()
                       : samState.equals("waiting") ? ownK.askText()
                       : samState.equals("denied") ? L.t("ТВ не разрешил подключение")
                       : samState.equals("error") || samState.equals("offline") ? L.t("ТВ не отвечает") : L.t("Подключаюсь…"))
                    : nowLine();
            tvNow.setText(now);
            // beside the keys there is room for two or three words: why and what to do stand under them
            String why = linkState() == LINK_OFFLINE && !samState.equals("denied") ? offlineCause() : "";
            if (why.equals(L.t("ТВ не отвечает."))) why = "";          // the phone can't tell why
            nowWhy.setText(why);
            nowWhy.setTextColor(ui.redInk);
            nowWhy.setVisibility(why.isEmpty() ? View.GONE : View.VISIBLE);
            syncConnecting();
            for (TextView c : chips) ui.setChipActive(c, c.getTag().equals(tvApp));
            int pm = lay.hides("modes") ? 0 : padMode;   // no mode switch on screen: the keys
            dpadBox.setVisibility(pm == 0 ? View.VISIBLE : View.GONE);
            volKeysRow.setVisibility(builtSide && pm == 0 ? View.GONE : View.VISIBLE);   // the rocker beside the ring has them
            padBox.setVisibility(pm == 1 ? View.VISIBLE : View.GONE);
            mouseBox.setVisibility(pm == 2 ? View.VISIBLE : View.GONE);
            mouseBox.show(pm == 2 && resumed && !lay.hides("pad") && !demo, host, adbOk());
            syncType();
            micIcon.setImageDrawable(new Ui.Glyph(voice ? "mic_fill" : "mic", voice ? ui.red : ui.onTonal, 1.3f));
            micKey.setBackground(ui.rippleOval(voice ? Ui.alpha(ui.red, 0.15f) : ui.tonal));
            syncTypeSays();
            listening.setVisibility(voice ? View.VISIBLE : View.GONE);
            // one main volume: the device that sets the loudness (AudioChain) — a slider when its
            // level is known (it has its own mute), else the − 🔇 + keys
            AudioChain ch = chain();
            AudioChain.Hop m = mainHop = ch.main;
            setIfNew(tvVolLabel, m.name);
            nameVolume(tvVolSlider, m.name);
            tvVolRow.setVisibility(m.known() || ch.waiting ? View.VISIBLE : View.GONE);
            tvVolSlider.setEnabled(!ch.waiting);
            if (ch.waiting) { tvVolSlider.set(0); tvVolNum.setText("…"); }
            if (m.known() && !moving(m))                                  // the home-screen remote: the same level
                RemoteWidget.learn(this, host, new int[]{m.level, m.max, m.via == AudioChain.VIA_NET
                        ? tva.muted(m.host) ? 1 : 0 : atv.volume(host) != null ? atv.volume(host)[2] : 0}, null, null);
            if (m.known() && !moving(m)) { tvVolSlider.set(m.pct()); tvVolNum.setText(m.pct() + "%"); }
            // the others a tap away; they open by themselves only when a box below its top holds the
            // sound down, and the person's open / close wins
            List<AudioChain.Hop> more = ch.others();
            if (boxVolOpen == null && !demo && prefs.contains(tilesKey("vol_more:"))) boxVolOpen = prefs.getBoolean(tilesKey("vol_more:"), false);
            boolean open = !more.isEmpty() && (boxVolOpen != null ? boxVolOpen : ch.autoOpen() || volPending >= 0);
            StringBuilder line = new StringBuilder(), whose = new StringBuilder();
            for (int i = 0; i < volRows.length; i++) {
                AudioChain.Hop o = i < more.size() ? more.get(i) : null;
                volHops[i] = o;
                volRows[i].setVisibility(o != null && open ? View.VISIBLE : View.GONE);
                if (o == null) continue;
                setIfNew(volLabels[i], o.name);
                nameVolume(volSliders[i], o.name);
                if (!moving(o)) { volSliders[i].set(o.pct()); volNums[i].setText(o.pct() + "%"); }
                whose.append(whose.length() == 0 ? "" : ", ").append(o.name);
                line.append(line.length() == 0 ? "" : " · ").append(L.f("Громкость %s: %s из %s", o.name, String.valueOf(o.level), String.valueOf(o.max)));
            }
            boxVolLink.setVisibility(more.isEmpty() ? View.GONE : View.VISIBLE);
            if (!more.isEmpty()) {
                setIfNew(boxVolLink, open ? (more.size() == 1 && more.get(0).kind == AudioChain.BOX ? L.t("Скрыть громкость приставки")
                        : L.t("Скрыть громкость других устройств")) + " ▴" : L.t("Другие выходы") + ": " + whose + " ▾");
                boxVolLink.setContentDescription(open ? null : L.t("Другие выходы") + ". " + line);
            }
            boolean slid = !lay.hides("sliders") && tvVolRow.getVisibility() == View.VISIBLE;
            if (slid) volKeysRow.setVisibility(View.GONE);
            // what the phone's keys (and − / +) drive, when it isn't the device on screen itself
            boolean itself = m.kind == AudioChain.SELF || own() != null;
            AudioChain.Facts cf = chainFacts;
            boolean avrAway = cf != null && cf.avr && cf.avrActive && m.kind != AudioChain.AVR;   // over HDMI-CEC only, and the box doesn't pass keys on
            String hint;
            if (avrAway) hint = L.f("Звук идёт через «%s». Его громкость FlingPort меняет, когда приставка передаёт громкость по HDMI-CEC.", cf.avrName);
            else if (itself) hint = "";
            else hint = (volKeys() ? L.f("Кнопки телефона: %s", m.name) : L.f("Громкость: %s", m.name))
                    + (m.via == AudioChain.VIA_NET && tva.fresh(m.host) && tva.muted(m.host) ? " · " + L.t("без звука") : "");
            ((TextView) hwHint).setText(hint);
            ((TextView) hwHint).setTextColor(itself && !avrAway ? ui.mute : ui.accentInk);
            hwHint.setVisibility(!itself || avrAway ? View.VISIBLE : View.GONE);
            syncActions();
            Cast.Status pv = view();
            String pg = pv == null || !pv.hasMedia() || pv.stuck() ? "playpause" : pv.playing() ? "pause" : "play";
            if (padPlay != null && !pg.equals(padPlay.getTag())) {
                padPlay.setTag(pg);
                ((ImageView) padPlay.getChildAt(0)).setImageDrawable(new Ui.Glyph(pg, ui.keyInk(Ui.K_KEY), 1.6f));
                padPlay.setContentDescription(L.t(pg.equals("pause") ? "Пауза" : pg.equals("play") ? "Воспроизвести" : "Пауза / пуск"));
            }
        }

        // the fast channel: also before the remote shows (it may take a second to start on the TV)
        fast.show(resumed && adbLikely() && prefs.getBoolean("fast_keys", true)
                && host != null && links.of(host) == null && !ir.handles(host), host);

        irSync();
        boolean any = false;                                         // a Chromecast: nothing to pair, no remote, no empty card
        for (View v : new View[]{startingBox, pinBox, setupBox, pinFail, ctlBox, samBox}) any |= v.getVisibility() == View.VISIBLE;
        tvCard.setVisibility(any ? View.VISIBLE : View.GONE);
    }

    /** An IR TV: the remote's keys, digits and channels; nothing that needs the network. */
    private void irSync() {
        boolean on = ir.handles(host);
        for (View v : irHide) v.setVisibility(on ? View.GONE : View.VISIBLE);
        boolean alone = editLayout && panes == null;                  // arranging on a phone: only the board, nothing under or over it
        linkCard.setVisibility(on || alone || lay.hides("link") ? View.GONE : View.VISIBLE);
        if (alone) nowCard.setVisibility(View.GONE);
        final boolean noAdb = on || own() != null;
        for (View v : adbOnly) v.setVisibility(noAdb ? View.GONE : View.VISIBLE);
        // a picture of the TV's screen: only where debugging works or can be asked for
        shotRow.setVisibility(noAdb || host == null || !adbDrives() && !paired() || Boolean.FALSE.equals(reachable) ? View.GONE : View.VISIBLE);
        fileRow.setVisibility(!castsFiles() || !on && ctlBox.getVisibility() == View.VISIBLE && !lay.hides("sleep") ? View.GONE : View.VISIBLE);   // the remote has it
        if (!on && padPlay != null) padPlay.setVisibility(View.VISIBLE);
        if (host != null && noRemote() && "closed".equals(Adb.lastState) && !adbDrives()) liveKey.setVisibility(View.GONE);   // a Chromecast: no debugging, no LIVE
        if (own() != null && own().noApps()) appGrid.setVisibility(View.GONE);   // no apps to open on this TV: no "+" that can only fail
        irPad.setVisibility(on ? View.VISIBLE : View.GONE);
        if (!on) return;
        irPad.bind(host);
        for (View v : new View[]{startingBox, pinBox, setupBox, pinFail, samBox, nowCard, whyRow, padBox, mouseBox, tvVolRow, volRows[0], volRows[1], boxVolLink, listening})
            v.setVisibility(View.GONE);
        ctlBox.setVisibility(View.VISIBLE);
        dpadBox.setVisibility(View.VISIBLE);
        volKeysRow.setVisibility(builtSide ? View.GONE : View.VISIBLE);
        mouseBox.show(false, null, false);
        fast.show(false, null);
        tvNow.setText(L.t("ИК") + " · " + ir.label(host));
        hwHint.setVisibility(View.GONE);
        if (padPlay != null) padPlay.setVisibility(ir.has(host, Atv.PLAY_PAUSE) ? View.VISIBLE : View.GONE);
    }

    private static String nz(String a, String b) { return a == null || a.isEmpty() ? b : a; }
}
