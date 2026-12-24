// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.provider.Settings;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Smart View for Samsung TVs (Tizen, 2016 and later) — the Android side of desktop/fling_samsung.py.
 *
 *  Remote: the TV's WebSocket channel (wss://TV:8002, older sets ws://TV:8001). The first time
 *  the TV asks "Allow?"; then it hands out a token, kept in prefs "samsung", so it never asks
 *  again. Keys, typing and app launches go over it. Media: phone files and links go to the TV's
 *  DLNA renderer (UPnP AVTransport). Mirroring: Android has no public API to start Miracast, so
 *  FlingPort opens the system Cast / Smart View screen. Atv routes every remote call for a Samsung
 *  address here, so the app's normal remote UI drives the TV unchanged. */
final class Samsung {

    interface Listener { void onSamsung(String state, String message); }   // waiting | ready | denied | error

    static final String MODEL_PREFIX = "Samsung";
    private static final int WS_TLS = 8002, WS = 8001, DLNA = 9197;
    private static final String CHANNEL = "/api/v2/channels/samsung.remote.control";
    private static final String AVT = "urn:schemas-upnp-org:service:AVTransport:1";
    private static final String DLNA_FEATURES = "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000";

    private final Context ctx;
    private final Listener l;
    private final SharedPreferences prefs;
    private final java.util.concurrent.ScheduledExecutorService io = Atv.timed("samsung");
    private final ExecutorService bgPool = Executors.newCachedThreadPool();

    private volatile Ws ws;
    private volatile String host;
    private volatile boolean ready;

    Samsung(Context ctx, Listener l) {
        this.ctx = ctx.getApplicationContext();
        this.l = l;
        Tls.init(this.ctx);                                // TV certificate pins
        this.prefs = ctx.getSharedPreferences("samsung", Context.MODE_PRIVATE);
    }

    // ------------------------------------------------------------ the TVs FlingPort knows

    /** Samsung TVs seen before: [{name, host, model, mac}]. */
    List<Discovery.Device> known() {
        List<Discovery.Device> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                out.add(new Discovery.Device(o.getString("name"), o.getString("host"),
                        (MODEL_PREFIX + " " + o.optString("model", "")).trim()));
            }
        } catch (Exception ignored) {}
        return out;
    }

    private final TvBook.Hosts hosts = new TvBook.Hosts();

    boolean handles(String h) { return h != null && hosts.has(prefs.getString("tvs", "[]"), h); }

    /** Address → MAC of the TVs seen before. */
    java.util.Map<String, String> ids() { return TvBook.ids(prefs.getString("tvs", "[]"), "mac"); }

    private JSONObject entry(String h) {
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) if (a.getJSONObject(i).optString("host").equals(h)) return a.getJSONObject(i);
        } catch (Exception ignored) {}
        return null;
    }

    synchronized void remember(JSONObject info) {
        try {
            prefs.edit().putString("tvs", TvBook.put(prefs.getString("tvs", "[]"), info, "mac")).apply();
            KeyVault.observe(ctx, info.optString("host"), info.optString("name"), "mac", info.optString("mac"));   // its permission comes along
        } catch (Exception ignored) {}
    }

    /** What a session learned about its TV; a TV taken off the list meanwhile stays off it. */
    private synchronized void renew(JSONObject info) { if (handles(info.optString("host"))) remember(info); }

    /** The search heard this TV at a second address (cable and Wi‑Fi at once) while it still answers
     *  at the saved one: that one stays, or the list and the choice would jump between the two. */
    boolean stillElsewhere(JSONObject info) {
        String id = TvBook.id(info.optString("mac")), at = TvBook.elsewhere(ids(), info.optString("host"), id);
        JSONObject there = at == null ? null : info(at, 1000);
        return there != null && id.equals(TvBook.id(there.optString("mac")));
    }

    /** Settings → Keys shows "Forget TV permissions" only when some TV gave one. */
    static boolean hasTokens(Context ctx) {
        return KeyVault.read(ctx, false, b -> {
            for (KeyBook.Tv t : b.tvs) if (!t.samsung.isEmpty()) return true;
            return false;
        });
    }

    /** Settings → Keys: forget every TV's permission token; each TV asks "Allow?" again. */
    static void forgetTokens(Context ctx) throws IOException {
        KeyVault.edit(ctx, b -> { for (KeyBook.Tv t : b.tvs) t.samsung = ""; });
        KeyVault.dropOld(ctx, "samsung", "token_", k -> true);
    }

    void forget(String h) {
        Tls.forget(h);
        if (h == null) return;
        appsOf.remove(h);
        if (h.equals(host)) disconnect();
        synchronized (this) {
            try { prefs.edit().putString("tvs", TvBook.without(prefs.getString("tvs", "[]"), h)).apply(); } catch (Exception ignored) {}
        }
    }

    /** http://TV:8001/api/v2/ — the TV's own description; null if it isn't a Tizen TV. Slow: off the main thread. */
    static JSONObject info(String h, int timeoutMs) {
        try {
            HttpURLConnection c = Lan.open(new URL("http://" + h + ":" + WS + "/api/v2/"));
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            try (Limit all = new Limit(c::disconnect, 3L * timeoutMs); InputStream in = c.getInputStream()) {
                JSONObject d = new JSONObject(new String(readAll(in, 64 * 1024), StandardCharsets.UTF_8));
                JSONObject dev = d.optJSONObject("device");
                if (dev == null) return null;
                String name = android.text.Html.fromHtml(dev.optString("name", d.optString("name", "Samsung TV")),
                        android.text.Html.FROM_HTML_MODE_LEGACY).toString();
                return new JSONObject().put("host", h).put("name", name)
                        .put("model", dev.optString("modelName", dev.optString("model", "")))
                        .put("mac", dev.optString("wifiMac", "").toLowerCase(Locale.ROOT))
                        .put("power", dev.optString("PowerState", ""));
            } finally { c.disconnect(); }
        } catch (Exception | StackOverflowError e) {       // the second: brackets in brackets without end (org.json)
            return null;
        }
    }

    // ------------------------------------------------------------ the remote
    //
    // One link per TV, opened once and kept: the TV answers a WebSocket ping in a few ms, so a
    // ping every 5 s finds a dead link in 12 s (a TV that dropped off Wi-Fi), and the link opens
    // again by itself, with a growing wait (1 → 30 s) when the TV is away. Keys pressed meanwhile
    // wait in a queue and go once the TV says "ready". Only a token holder is reconnected on its
    // own: each new link without one shows "Allow?" on the TV.

    private static final long PING_MS = 5000, DEAD_MS = 12000, KEEP_MS = 15000, IDLE_MS = 10 * 60_000,
            TYPED_MS = 8000, HELD_MS = 15000, NO_ANSWER_MS = 8000, ASK_AGAIN_MS = 5 * 60_000;

    private long openedAt, connectedAt, lastTry = -60_000, nextTry, keptAt = -60_000, usedAt, askedAt = -ASK_AGAIN_MS;
    private int fails;
    private boolean refused;                     // "Allow?" denied or unanswered: no new link until a key asks
    private java.util.concurrent.ScheduledFuture<?> retry, pinger;
    private final java.util.ArrayDeque<Object[]> held = new java.util.ArrayDeque<>();   // {message, elapsedRealtime, TV}
    /** Bumped by disconnect() (another TV is chosen): what was begun before says nothing any more. */
    private volatile int gen;

    private static long now() { return android.os.SystemClock.elapsedRealtime(); }

    /** Open the link to `h` now (a key, the remote screen); a link already up or opening stays. */
    void connect(String h) {
        final int n = gen;
        io.execute(() -> {
            if (n != gen) return;                        // another TV is chosen: it doesn't wait for this one
            usedAt = now();
            refused = false;
            openIfNeeded(h, true);
        });
    }

    /** "Ask again": a link still waiting for "Allow?" makes way for a new one, so that the TV asks anew. */
    void ask(String h) {
        final int n = gen;
        io.execute(() -> {
            if (n != gen) return;
            usedAt = now();
            refused = false;
            if (ready(h)) { l.onSamsung("ready", ""); return; }
            if (linked(h)) closeNow();
            nextTry = 0;
            openIfNeeded(h, true);
        });
    }

    /** The screen showing this TV's volume wants the link up: called every few seconds. Opens it
     *  if it's down (a TV without a token: at most once per 5 min, each try is an "Allow?"). */
    void keep(String h) {
        if (h == null) return;
        io.execute(() -> {
            keptAt = now();
            if (refused && h.equals(host)) return;
            if (token(h) == null && (now() - askedAt < ASK_AGAIN_MS || linked(h))) return;
            openIfNeeded(h, false);
        });
    }

    void disconnect() {
        gen++;
        io.execute(() -> {
            closeNow();
            host = null;
            synchronized (held) { held.clear(); }
        });
    }

    /** A connection to this TV is up or being set up (it may be showing "Allow?"): leave it be. */
    boolean linked(String h) { return h != null && h.equals(host) && ws != null; }

    /** The TV has said "ready" on the open link: a key sent now goes at once. */
    boolean ready(String h) { return linked(h) && ready; }

    private void closeNow() {
        ready = false;
        Ws w = ws;
        ws = null;
        if (w != null) w.close();
    }

    /** FlingPort has this TV's permission token (it was allowed once). */
    boolean hasToken(String h) { return token(h) != null; }

    /** This TV was allowed once; at a new address it asks again all the same (KeyBook.sendable). */
    boolean knows(String h) { return h != null && KeyVault.read(ctx, false, b -> b.knows("samsung", h)); }

    /** The token, if it may go to this address: a MAC is easily copied, so the TV that names one at a
     *  new address has to ask on its screen again. */
    private String token(String h) {
        if (h == null) return null;
        String t = KeyVault.read(ctx, "", b -> b.sendable("samsung", h));
        return t.isEmpty() ? null : t;
    }

    private void saveToken(String h, String tok) {
        if (h == null || tok == null || tok.isEmpty() || tok.equals(token(h))) return;
        KeyVault.keep(ctx, b -> b.letIn("samsung", h, tok));
        Diag.log("samsung", "token saved");
    }

    /** On `io`. `asked`: a key or the screen asked for it now (a short wait is enough). */
    private void openIfNeeded(String h, boolean asked) {
        long t = now();
        final int n = gen;
        if (KeyVault.broken(ctx)) {                      // without its token the TV would ask about a new device
            closeNow();
            host = h;
            refused = true;
            l.onSamsung("denied", KeyVault.Unavailable.message());
            return;
        }
        if (h.equals(host) && ws != null) {
            // up, or the TV is still answering: leave it. With a token the answer comes in a
            // fraction of a second; a link silent for 8 s is dead. Without one the TV shows
            // "Allow?" and closes the link itself when nobody answers.
            if (ready || t - openedAt < (token(h) == null ? 60_000 : NO_ANSWER_MS)) return;
            closeNow();
            failed(h, new IOException("no answer on the open link"));
        }
        if (!h.equals(host)) { closeNow(); host = h; fails = 0; nextTry = 0; refused = false; }
        if (t < nextTry && !(asked && t - lastTry > 2000)) { scheduleRetry(); return; }
        lastTry = t;
        if (retry != null) { retry.cancel(false); retry = null; }
        String tok = token(h);
        if (tok == null) askedAt = t;
        try {
            try {
                openNow(h, true, 4000);
            } catch (Exception tls) {
                // The plain port carries no token: going there makes the TV ask "Allow?" again
                // (a 2018 set even answers "unauthorized" at once). So only a set without the TLS
                // port (refused at once: 2016 models) goes there; a TV that is just slow (a video
                // playing) gets a second, longer try on the TLS port.
                if (tls instanceof java.net.ConnectException && tok == null) openNow(h, false, 4000);
                else openNow(h, true, 12000);
            }
        } catch (Exception e) {
            if (String.valueOf(e.getMessage()).contains("certificate changed")) {   // another TV at this address? Then it starts afresh
                JSONObject i = info(h, 1500);
                if (i != null) renew(i);
                if (token(h) != null) {                    // the same TV after an update, or one that says so: the key
                    KeyVault.keep(ctx, b -> b.doubt(h));   // stays here and the TV asks, instead of "it is off" for ever
                    Tls.forget(h);
                    askedAt = lastTry = now();
                    try { openNow(h, true, 4000); return; } catch (Exception again) { e = again; }
                }
            }
            silent(h);
            failed(h, e);
            if (n == gen) l.onSamsung("offline", L.t("ТВ не отвечает — он выключен или в другой сети."));
        }
    }

    private void failed(String h, Exception e) {
        fails++;
        nextTry = now() + Math.min(30_000L, 1000L << Math.min(5, fails - 1));
        Diag.log("samsung", "link failed (" + (e == null ? "closed" : e.getClass().getSimpleName() + ": " + e.getMessage())
                + "), next try in " + (nextTry - now()) / 1000 + " s");
        scheduleRetry();
    }

    /** Try again at `nextTry` while the screen still wants the link or keys wait (token holders only). */
    private void scheduleRetry() {
        final String h = host;
        if (h == null || refused || token(h) == null) return;
        boolean wanted = now() - keptAt < KEEP_MS;
        synchronized (held) { wanted |= !held.isEmpty(); }
        if (!wanted || (retry != null && !retry.isDone())) return;
        retry = io.schedule(() -> { retry = null; if (h.equals(host)) openIfNeeded(h, false); },
                Math.max(0, nextTry - now()), java.util.concurrent.TimeUnit.MILLISECONDS);
    }

    private void openNow(String h, boolean tls, int timeoutMs) throws Exception {
        String name = Base64.encodeToString("Fling (Android)".getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP);
        String q = "name=" + java.net.URLEncoder.encode(name, "UTF-8");
        String tok = token(h);
        // no certificate known at this address, or no token: whose TV is it? (one with a token may have moved here:
        // its record comes along, its token doesn't)
        if (tok == null ? hasTokens(ctx) : !Tls.pinned(h, WS_TLS)) {
            JSONObject i = info(h, 1500);
            if (i != null) { renew(i); tok = token(h); }
        }
        if (tok != null) q += "&token=" + java.net.URLEncoder.encode(tok, "UTF-8");
        Socket sock;
        if (tls) {
            sock = Tls.connect(h, WS_TLS, null, timeoutMs);           // the TV's certificate is self-signed
        } else {
            sock = Lan.socket(h);
            sock.connect(new InetSocketAddress(h, WS), timeoutMs);
        }
        Ws[] self = new Ws[1];
        Ws w = new Ws(sock, h + ":" + (tls ? WS_TLS : WS), CHANNEL + "?" + q, m -> onMessage(self[0], m),
                () -> io.execute(() -> onClosed(h, self[0])));
        self[0] = w;
        w.deadMs = (int) DEAD_MS;
        try {
            w.start(timeoutMs);
        } catch (Exception e) {                          // no half-open link left behind: it would block every key
            w.close();
            throw e;
        }
        ws = w;
        ready = false;
        openedAt = now();
        if (pinger == null) pinger = io.scheduleWithFixedDelay(this::tick, PING_MS, PING_MS, java.util.concurrent.TimeUnit.MILLISECONDS);
        if (tok != null) {                               // with a token the TV answers at once: check it did
            io.schedule(() -> { if (ws == w && !ready) openIfNeeded(h, false); }, NO_ANSWER_MS + 100,
                    java.util.concurrent.TimeUnit.MILLISECONDS);
        } else bgPool.execute(() -> {                    // no answer: the TV is showing "Allow?"
            try { Thread.sleep(3000); } catch (InterruptedException ignored) {}
            if (ws == w && !ready) l.onSamsung("waiting", L.t("Нажмите «Разрешить» на экране ТВ"));
        });
    }

    /** On `io`, every 5 s while a link is open: a ping keeps it checked; nobody needs it for 10 min: closed. */
    private void tick() {
        Ws w = ws;
        long t = now();
        if (w == null) {                                 // nothing open, nobody asking: stop ticking
            if (t - keptAt > KEEP_MS && pinger != null) { pinger.cancel(false); pinger = null; }
            return;
        }
        if (t - keptAt > KEEP_MS && t - usedAt > IDLE_MS) { Diag.log("samsung", "idle: link closed"); closeNow(); return; }
        // a link closed here is not reported by its read loop: say it, so the link opens again
        try { w.ping(); } catch (Exception e) { w.close(); onClosed(host, w); }
    }

    /** On `io`: the TV closed the link, or it went silent. */
    private void onClosed(String h, Ws w) {
        if (ws != w) return;                             // an old link FlingPort closed itself
        boolean was = ready;
        ws = null;
        ready = false;
        if (was) l.onSamsung("error", "");
        else if (token(h) == null) {                          // closed while the TV was asking: nobody would hear the end of it
            refused = true;
            l.onSamsung("error", L.t("ТВ не ответил на запрос разрешения."));
        } else l.onSamsung("error", "");
        if (was && now() - connectedAt > 20_000) {             // it worked a while: straight back
            fails = 0;
            nextTry = now();
            Diag.log("samsung", "link closed, opening again");
            scheduleRetry();
        } else failed(h, null);                               // closed at once: wait longer each time
    }

    private void onMessage(Ws w, String text) {
        try {
            JSONObject m = new JSONObject(text);
            String ev = m.optString("event");
            Object data = m.opt("data");
            if (ev.equals("ms.channel.connect")) {
                // a new "Allow" hands out the token here; a link opened with a token gets nothing
                // here (it is only echoed in data.clients[].attributes): the saved one stays
                String tok = data instanceof JSONObject ? ((JSONObject) data).optString("token", "") : "";
                final String h = host;
                io.execute(() -> {
                    if (ws != w) return;                     // a link already closed or replaced
                    saveToken(h, tok);
                    ready = true;
                    connectedAt = now();
                    fails = 0;
                    nextTry = 0;
                    refused = false;
                    heard(h);
                    flushHeld();
                    l.onSamsung("ready", "");
                    askApps(h);
                });
            } else if (ev.equals("ms.channel.unauthorized")) {
                io.execute(() -> { if (ws == w) { refused = true; closeNow(); } });
                l.onSamsung("denied", L.t("ТВ не разрешил подключение. На ТВ: Общие → Диспетчер внешних устройств → Диспетчер подключения устройств — разрешите Fling."));
            } else if (ev.equals("ms.channel.timeOut")) {               // "Allow?" went unanswered: this link is dead
                io.execute(() -> { if (ws == w) { refused = true; closeNow(); } });
                l.onSamsung("error", L.t("ТВ не ответил на запрос разрешения."));
            } else if (ev.equals(SamsungProto.APPS_EVENT)) {
                List<String[]> got = SamsungProto.apps(text);
                final String h = host;
                if (got == null || got.isEmpty() || h == null || ws != w) return;
                appsOf.put(h, got);
                Diag.log("samsung", "apps: " + got.size());
                l.onSamsung("apps", "");
            }
        } catch (Exception ignored) {}
    }

    private final java.util.Map<String, List<String[]>> appsOf = new java.util.concurrent.ConcurrentHashMap<>();
    private long appsAskedAt = -60_000;

    /** On `io`, the link ready: the TV answers with its installed apps (onMessage). */
    private void askApps(String h) {
        Ws w = ws;
        if (w == null || !ready || !h.equals(host)) return;
        appsAskedAt = now();
        try { w.send(SamsungProto.appsRequest()); } catch (Exception e) { w.close(); onClosed(h, w); }
    }

    /** The apps the TV says it has, by name: {name, tile link}; empty until it answers. Any thread. */
    List<String[]> tvApps(String h) {
        List<String[]> out = new ArrayList<>();
        List<String[]> got = h == null ? null : appsOf.get(h);
        if (got == null) {                               // asked once at connect; some sets answer late
            if (ready(h)) io.execute(() -> { if (now() - appsAskedAt > 3000) askApps(h); });
            return out;
        }
        for (String[] a : got) out.add(new String[]{a[0], SamsungProto.link(a[1], Integer.parseInt(a[2]))});
        out.sort((a, b) -> a[0].compareToIgnoreCase(b[0]));
        return out;
    }

    private void send(String h, JSONObject msg) { send(h, msg.toString()); }

    private void send(String h, final String text) {
        final int n = gen;
        io.execute(() -> {
            usedAt = now();
            Ws w = ws;
            boolean lost = false;
            if (h.equals(host) && w != null && ready) {
                if (text.contains("\"KEY_POWER\"")) mark("power_at_", h);
                try { w.send(text); return; }
                catch (Exception e) { closeNow(); lost = true; }   // the TV dropped the link: open it again, the key follows
            }
            if (n != gen) return;                             // pressed before another TV was chosen: too late for it
            if (lost && SamsungProto.switches(text)) l.onSamsung("info", L.t("Связь с ТВ прервалась."));   // it may have got there
            else hold(h, text);
            refused = false;                                  // a key: the person wants this TV, ask again if need be
            openIfNeeded(h, true);
        });
    }

    /** A key pressed while the link (re)opens: queued, sent in order once the TV says ready (if still fresh). */
    private void hold(String h, String m) {
        synchronized (held) {
            if (SamsungProto.switches(m)) for (Object[] e : held)
                if (e[0].equals(m) && e[2].equals(h) && now() - (Long) e[1] <= HELD_MS) return;      // pressed again while waiting: on and off again
            held.addLast(new Object[]{m, now(), h});
            while (held.size() > 40) held.removeFirst();
        }
    }

    /** On `io`, once ready. */
    private void flushHeld() {
        Ws w = ws;
        while (w != null) {
            Object[] e;
            synchronized (held) { e = held.pollFirst(); }
            if (e == null) {
                java.util.List<TypedText.Edit> typed = typedWait.take(host, now(), TYPED_MS);
                if (typed == null) typeLost(gen);
                else for (TypedText.Edit x : typed)
                    try { typeNow(w, x); }
                    catch (Exception err) { typeLost(gen); w.close(); onClosed(host, w); return; }
                return;
            }
            if (now() - (Long) e[1] > HELD_MS || !e[2].equals(host)) continue;
            if (((String) e[0]).contains("\"KEY_POWER\"")) mark("power_at_", host);
            try { w.send((String) e[0]); }
            catch (Exception x) {
                if (!SamsungProto.switches((String) e[0])) hold(host, (String) e[0]);
                w.close();
                onClosed(host, w);
                return;
            }
        }
    }

    /** Android key code (Atv constants) → Samsung KEY_*; null when the TV has no such key. */
    static String keyName(int code) {
        switch (code) {
            case Atv.UP: return "KEY_UP";
            case Atv.DOWN: return "KEY_DOWN";
            case Atv.LEFT: return "KEY_LEFT";
            case Atv.RIGHT: return "KEY_RIGHT";
            case Atv.OK: case Atv.ENTER: return "KEY_ENTER";
            case Atv.BACK: return "KEY_RETURN";
            case Atv.HOME: return "KEY_HOME";
            case Atv.POWER: return "KEY_POWER";
            case Atv.VOL_UP: return "KEY_VOLUP";
            case Atv.VOL_DOWN: return "KEY_VOLDOWN";
            case Atv.MUTE: return "KEY_MUTE";
            case Atv.PLAY_PAUSE: case 126: return "KEY_PLAY";
            case 127: return "KEY_PAUSE";
            case 82: case 176: return "KEY_MENU";
            case Atv.STOP: return "KEY_STOP";
            case Atv.REWIND: return "KEY_REWIND";
            case Atv.FFWD: return "KEY_FF";
            case Atv.NEXT: return "KEY_FF";
            case Atv.PREV: return "KEY_REWIND";
            case Atv.CH_UP: return "KEY_CHUP";
            case Atv.CH_DOWN: return "KEY_CHDOWN";
            case Atv.INPUT: return "KEY_SOURCE";
            case Atv.INFO: return "KEY_INFO";
            case Atv.GUIDE: return "KEY_GUIDE";
            case Atv.CAPTIONS: return "KEY_CAPTION";
            case Atv.RED: return "KEY_RED";
            case Atv.GREEN: return "KEY_GREEN";
            case Atv.YELLOW: return "KEY_YELLOW";
            case Atv.BLUE: return "KEY_CYAN";
            case Atv.SEARCH: return "KEY_SEARCH";
            default:
                if (code >= 7 && code <= 16) return "KEY_" + (code - 7);   // digits
                return null;
        }
    }

    // ------------------------------------------------------------ off

    private static final long GLOW_MS = 3 * 60_000L;

    /** Marks for afterglow(), by the wall clock: the sleep timer may run in a new process. */
    private void mark(String what, String h) { prefs.edit().putLong(what + h, System.currentTimeMillis()).apply(); }
    private boolean marked(String what, String h) { return Math.abs(System.currentTimeMillis() - prefs.getLong(what + h, 0)) < GLOW_MS; }

    /** A TV that tells no PowerState goes on answering from its standby for a minute or two: FlingPort sent
     *  its power key, or it was silent and came back, less than 3 minutes ago. What can't be seen: that
     *  somebody has just turned it off with its own remote. */
    private boolean afterglow(String h) { return marked("power_at_", h) || marked("back_at_", h); }

    private void silent(String h) { prefs.edit().putBoolean("silent_" + h, true).apply(); }
    private void heard(String h) {
        if (h == null || !prefs.getBoolean("silent_" + h, false)) return;
        prefs.edit().remove("silent_" + h).apply();
        mark("back_at_", h);
    }

    private String offHost;
    private long offAt;

    /** Off and never on: KEY_POWER is a toggle, so the TV says first that it is on. Not queued and never
     *  sent twice. */
    void powerOff(String h, java.util.function.IntConsumer done) {
        final int n = gen;
        io.execute(() -> {
            int r = TvLink.OFF_AWAY;
            try {
                if (h == null || n != gen) return;
                if (h.equals(offHost) && now() - offAt < 15_000) { r = TvLink.OFF; return; }      // told already: it may not say so yet
                JSONObject i = info(h, 1500);
                Ws w = ws;
                if (i == null || n != gen || !ready(h) || w == null) return;
                String p = i.optString("power").trim().toLowerCase(Locale.ROOT);
                if (p.isEmpty() ? afterglow(h) : !p.equals("on")) {
                    Diag.log("samsung", "off not sent: " + (p.isEmpty() ? "the TV may be answering from its standby" : p));
                    r = p.isEmpty() ? TvLink.OFF_UNSURE : TvLink.OFF;
                    return;
                }
                w.send(SamsungProto.POWER_CLICK);                  // only then: one that didn't go must not count as told
                offHost = h;
                offAt = now();
                mark("power_at_", h);
                r = TvLink.OFF;
            } catch (Exception e) {
                Diag.log("samsung", "off: " + e.getClass().getSimpleName());
            } finally { done.accept(r); }
        });
    }

    void key(String h, int code) {
        String k = keyName(code == Atv.PLAY_PAUSE ? PauseTurn.next(prefs, h) : code);
        if (k == null) { l.onSamsung("info", L.t("На этом ТВ нет такой кнопки")); return; }
        try {
            send(h, new JSONObject().put("method", "ms.remote.control").put("params", new JSONObject()
                    .put("Cmd", "Click").put("DataOfCmd", k).put("Option", "false").put("TypeOfRemote", "SendRemoteKey")));
        } catch (Exception ignored) {}
    }

    private final TypedText.Wait typedWait = new TypedText.Wait();
    private volatile int typeNo;                            // typed before this changed: not sent any more

    void typeDrop() { typeNo++; typedWait.drop(); }

    /** The TV takes only the whole line ("SendInputString" replaces what its field holds), and its
     *  "SendInputEnd" is the keyboard's Done: it goes once, for the person's Enter. */
    void type(String h, TypedText.Edit e) {
        if (h == null) return;
        final int n = gen, t = typeNo;
        io.execute(() -> {
            if (n != gen || t != typeNo) return;
            usedAt = now();
            Ws w = ws;
            if (h.equals(host) && w != null && ready) {
                try { typeNow(w, e); return; }
                catch (Exception x) { closeNow(); typeLost(n); }    // not sent again
            } else typedWait.put(h, e, now());
            refused = false;
            openIfNeeded(h, true);
        });
    }

    private void typeNow(Ws w, TypedText.Edit e) throws Exception {
        if (!e.cut.isEmpty() || !e.add.isEmpty()) w.send(remote(new JSONObject()
                .put("Cmd", Base64.encodeToString(e.whole.getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP))
                .put("DataOfCmd", "base64").put("TypeOfRemote", "SendInputString")));
        if (e.enter) w.send(remote(e.whole.isEmpty() ? new JSONObject().put("Cmd", "Click").put("DataOfCmd", "KEY_ENTER")
                .put("Option", "false").put("TypeOfRemote", "SendRemoteKey") : new JSONObject().put("TypeOfRemote", "SendInputEnd")));
    }

    private void typeLost(int n) {
        typeDrop();
        if (n == gen) l.onSamsung("typelost", "");
    }

    /** A whole text at once (a key of the person's own, speech), and Done. */
    void text(String h, String s) {
        if (s != null && !s.isEmpty()) type(h, new TypedText.Edit("", s, s, true));
    }

    private static String remote(JSONObject params) throws org.json.JSONException {
        return new JSONObject().put("method", "ms.remote.control").put("params", params).toString();
    }

    void launchApp(String h, String appId, boolean nativeLaunch, String meta) {
        PauseTurn.reset(prefs);
        send(h, SamsungProto.launch(appId, nativeLaunch ? 4 : 2, meta));
    }

    /** What Atv.launch gets (an Android app link or package): the matching Tizen app, or the TV's browser for a web page. */
    void launch(String h, String link) {
        if (link == null) return;
        String[] own = SamsungProto.parseLink(link);
        if (own != null) { PauseTurn.reset(prefs); send(h, SamsungProto.launch(own[0], Integer.parseInt(own[1]), "")); return; }   // a tile of the TV's own app
        String s = link.toLowerCase(Locale.ROOT);
        Matcher yt = Pattern.compile("(?:v=|youtu\\.be/|shorts/|embed/)([A-Za-z0-9_-]{6,})").matcher(link);
        String known = SamsungProto.knownId(link);
        if (known != null) launchApp(h, known, false, known.equals(SamsungProto.KNOWN[0][0]) && yt.find() ? "v=" + yt.group(1) : "");
        else if (s.startsWith("http://") || s.startsWith("https://")) launchApp(h, "org.tizen.browser", true, link);
        else l.onSamsung("info", L.t("Этого приложения нет на Samsung или FlingPort не знает, как его открыть."));
    }

    // ------------------------------------------------------------ turning the TV on

    boolean wakes(String h) {
        JSONObject e = entry(h);
        return e != null && WebOsProto.magic(e.optString("mac")) != null;
    }

    /** Wake-on-LAN to the TV's Wi-Fi MAC (works when "Power On with Mobile" is on in the TV's settings). */
    void wake(String h) {
        JSONObject e = entry(h);
        String mac = e == null ? "" : e.optString("mac").replaceAll("[^0-9a-fA-F]", "");
        if (mac.length() != 12) {
            l.onSamsung("info", L.t("Не знаю MAC-адрес ТВ — включите его один раз пультом, чтобы FlingPort его запомнил."));
            return;
        }
        bgPool.execute(() -> {
            byte[] p = new byte[6 + 16 * 6];
            for (int i = 0; i < 6; i++) p[i] = (byte) 0xff;
            for (int r = 0; r < 16; r++)
                for (int i = 0; i < 6; i++) p[6 + r * 6 + i] = (byte) Integer.parseInt(mac.substring(i * 2, i * 2 + 2), 16);
            if (Lan.wake(h, java.util.Collections.singletonList(p))) l.onSamsung("info", L.t("Включаю ТВ…"));
        });
    }

    // ------------------------------------------------------------ mirroring

    /** Opens the system screen that starts Smart View / Cast: Samsung's Smart View, then Cast settings, then wireless display. */
    static boolean openMirroring(Activity a) {
        Intent[] tries = {
                new Intent().setComponent(new ComponentName("com.samsung.android.smartmirroring",
                        "com.samsung.android.smartmirroring.CaptureActivity")),
                new Intent(Settings.ACTION_CAST_SETTINGS),
                new Intent("android.settings.WIFI_DISPLAY_SETTINGS"),
        };
        for (Intent i : tries) {
            try {
                if (i.resolveActivity(a.getPackageManager()) == null) continue;
                a.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                return true;
            } catch (Exception ignored) {}
        }
        return false;
    }

    // ------------------------------------------------------------ DLNA (files and links)

    private static String avTransport(String h) {
        for (String loc : new String[]{"http://" + h + ":" + DLNA + "/dmr"}) {
            try {
                HttpURLConnection c = Lan.open(new URL(loc));
                c.setConnectTimeout(3000);
                c.setReadTimeout(3000);
                String xml;
                try (Limit all = new Limit(c::disconnect, 9000); InputStream in = c.getInputStream()) { xml = new String(readAll(in, 256 * 1024), StandardCharsets.UTF_8); }
                finally { c.disconnect(); }
                Matcher m = Pattern.compile("<service>(.*?)</service>", Pattern.DOTALL).matcher(xml);
                while (m.find()) {
                    String svc = m.group(1);
                    if (!svc.contains("AVTransport")) continue;
                    Matcher u = Pattern.compile("<controlURL>\\s*(.*?)\\s*</controlURL>").matcher(svc);
                    if (u.find()) {
                        URL ctl = new URL(new URL(loc), u.group(1));
                        // elsewhere: not this TV's (it would be sent the address of the phone's file)
                        return ctl.getProtocol().startsWith("http") && ctl.getHost().equals(h) ? ctl.toString() : null;
                    }
                }
            } catch (Exception ignored) {}
        }
        return null;
    }

    private static String soap(String control, String action, String args) throws IOException {
        String body = "<?xml version=\"1.0\" encoding=\"utf-8\"?>"
                + "<s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" "
                + "s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body>"
                + "<u:" + action + " xmlns:u=\"" + AVT + "\"><InstanceID>0</InstanceID>" + args + "</u:" + action + ">"
                + "</s:Body></s:Envelope>";
        HttpURLConnection c = Lan.open(new URL(control));
        c.setConnectTimeout(4000);
        c.setReadTimeout(8000);
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "text/xml; charset=\"utf-8\"");
        c.setRequestProperty("SOAPAction", "\"" + AVT + "#" + action + "\"");
        int code;
        try (Limit all = new Limit(c::disconnect, 20_000)) {
            try (OutputStream o = c.getOutputStream()) { o.write(body.getBytes(StandardCharsets.UTF_8)); }
            code = c.getResponseCode();
            if (code < 300) try (InputStream in = c.getInputStream()) { return new String(readAll(in, 64 * 1024), StandardCharsets.UTF_8); }
        } finally { c.disconnect(); }
        throw new IOException("DLNA " + action + ": HTTP " + code);
    }

    static String esc(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }

    private static String didl(String url, String title, String mime) {
        String cls = mime.startsWith("image/") ? "object.item.imageItem.photo"
                : mime.startsWith("audio/") ? "object.item.audioItem.musicTrack" : "object.item.videoItem";
        return "<DIDL-Lite xmlns=\"urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/\" "
                + "xmlns:dc=\"http://purl.org/dc/elements/1.1/\" xmlns:upnp=\"urn:schemas-upnp-org:metadata-1-0/upnp/\">"
                + "<item id=\"0\" parentID=\"-1\" restricted=\"1\"><dc:title>" + esc(title) + "</dc:title>"
                + "<upnp:class>" + cls + "</upnp:class>"
                + "<res protocolInfo=\"http-get:*:" + mime + ":" + DLNA_FEATURES + "\">" + esc(url) + "</res>"
                + "</item></DIDL-Lite>";
    }

    /** Plays a URL on the TV over DLNA. Slow: off the main thread. */
    void play(String h, String url, String title, String mime) throws IOException {
        String control = avTransport(h);
        if (control == null) throw new IOException(L.t("ТВ не поддерживает DLNA или он выключен."));
        try { soap(control, "Stop", ""); } catch (IOException ignored) {}
        soap(control, "SetAVTransportURI", "<CurrentURI>" + esc(url) + "</CurrentURI>"
                + "<CurrentURIMetaData>" + esc(didl(url, title == null ? "FlingPort" : title, mime)) + "</CurrentURIMetaData>");
        soap(control, "Play", "<Speed>1</Speed>");
        PauseTurn.reset(prefs);
    }

    private volatile String[] player;                       // {TV, its player's address}: asked every few seconds

    /** What the TV's player does now, see TvLink.player. */
    int player(String h) throws IOException {
        String[] p = player;
        if (p == null || !p[0].equals(h)) {
            String control = avTransport(h);
            if (control == null) throw new IOException("no player");
            player = p = new String[]{h, control};
        }
        try { return ServeRule.upnp(soap(p[1], "GetTransportInfo", "")); }
        catch (IOException e) { player = null; throw e; }    // after a restart it may be elsewhere
    }

    void transport(String h, String action) {
        bgPool.execute(() -> {
            String control = avTransport(h);
            try {
                if (control != null) soap(control, action, action.equals("Play") ? "<Speed>1</Speed>" : "");
            } catch (IOException ignored) {}
        });
    }

    static String mimeOfUrl(String url) {
        String p = url.toLowerCase(Locale.ROOT);
        int q = p.indexOf('?');
        if (q > 0) p = p.substring(0, q);
        if (p.endsWith(".mp3")) return "audio/mpeg";
        if (p.endsWith(".m4a") || p.endsWith(".aac")) return "audio/mp4";
        if (p.endsWith(".flac")) return "audio/flac";
        if (p.endsWith(".ogg") || p.endsWith(".oga")) return "audio/ogg";
        if (p.endsWith(".wav")) return "audio/wav";
        if (p.endsWith(".webm")) return "video/webm";
        if (p.endsWith(".mkv")) return "video/x-matroska";
        if (p.endsWith(".mov")) return "video/quicktime";
        if (p.endsWith(".ts")) return "video/mp2t";
        if (p.endsWith(".m3u8")) return "application/vnd.apple.mpegurl";
        if (p.endsWith(".jpg") || p.endsWith(".jpeg")) return "image/jpeg";
        if (p.endsWith(".png")) return "image/png";
        return "video/mp4";
    }

    // ------------------------------------------------------------ helpers

    static byte[] readAll(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        for (int n; (n = in.read(buf)) > 0; ) {
            b.write(buf, 0, n);
            if (b.size() > limit) throw new IOException("too large");
        }
        return b.toByteArray();
    }
}
