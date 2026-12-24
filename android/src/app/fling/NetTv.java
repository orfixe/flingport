// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;

/** What the TV systems driven by plain HTTP requests share (Roku, Philips JointSpace, Panasonic
 *  Viera): the TVs seen before (prefs "tv_<id>": [{name, host, model, mac, …}]), finding them
 *  (SSDP), one command thread, Wake-on-LAN. There is no lasting connection and nothing to allow
 *  on the TV: "connected" means the TV answered the last request.
 *
 *  An address where an Android TV remote answers (port 6466) is never taken: such a TV keeps
 *  FlingPort's normal remote, even when it also speaks one of these protocols. */
abstract class NetTv implements TvLink {
    protected final Context ctx;
    protected final Listener l;
    private final Consumer<String> claim;
    protected final SharedPreferences prefs;
    protected final ExecutorService io = Atv.serial("nettv");
    protected static final ExecutorService bg = Executors.newCachedThreadPool();

    private final TvBook.Hosts hosts = new TvBook.Hosts();
    private volatile String host;                           // the TV in use
    private volatile boolean up;
    private String failedHost;                              // the last TV that didn't answer, and when:
    private long failedAt;                                  // keys pressed right after don't each wait for it again
    protected volatile int vol = -1;
    /** Bumped by disconnect() (another TV is chosen): what was begun before says nothing any more. */
    private volatile int gen;

    /** The TV answered with an HTTP error: it is there, it refused. */
    static final class Refused extends IOException {
        final int code;
        Refused(int code) { super("HTTP " + code); this.code = code; }
    }

    NetTv(Context ctx, Listener l, Consumer<String> claim) {
        this.ctx = ctx.getApplicationContext();
        this.l = l;
        this.claim = claim;
        this.prefs = ctx.getSharedPreferences("tv_" + id(), Context.MODE_PRIVATE);
    }

    // ------------------------------------------------------------ what each system says

    /** What to remember about the TV at this address ({name, model, …}; "host" is added here);
     *  null when it isn't one of this system. Blocking. */
    abstract JSONObject identify(String h) throws Exception;
    /** After the TV answered on connect: read what the remote shows (volume, apps). Blocking. */
    void opened(String h) {}
    /** Its volume as it said it. An answer that comes when another TV is in use is not that one's. */
    protected void level(String h, int v) {
        if (v < 0 || !linked(h) || vol == v) return;
        vol = v;
        l.onLink(this, "volume", "");
    }

    @Override public String askText() { return ""; }
    @Override public boolean allowed(String h) { return handles(h); }      // nothing to allow on these TVs
    @Override public boolean linked(String h) { return h != null && h.equals(host) && up; }
    @Override public long pingMs(String h, int timeoutMs) { return Tailnet.connectMs(h, ports()[0], timeoutMs); }
    @Override public int volume(String h) { return linked(h) ? vol : -1; }
    @Override public boolean takesText() { return false; }
    @Override public void text(String h, String s) { say(L.t("Этот ТВ не принимает текст")); }
    @Override public void launch(String h, String link) { say(L.t("Этот ТВ не открывает ссылки")); }
    @Override public void play(String h, String url, String title, String mime) throws Exception {
        throw new IOException(L.t("Этот ТВ не принимает файлы"));
    }
    @Override public boolean wakes(String h) {
        JSONObject e = entry(h);
        return e != null && WebOsProto.magic(e.optString("mac")) != null;
    }
    @Override public void wake(String h) {
        if (!wol(h, () -> say(L.t("Включаю ТВ…")))) say(L.t("Не знаю MAC-адрес ТВ — включите его один раз пультом, чтобы FlingPort его запомнил."));
    }

    /** What a TV says of its power: true on, false off, null: nobody knows. Throws when it doesn't answer. */
    protected interface Asked { Boolean on() throws Exception; }

    /** powerOff for a TV whose off key is also its on key: sent only to one that says it is on. */
    protected void offIfOn(String h, java.util.function.IntConsumer done, Asked asked, Call off) {
        if (h == null) { done.accept(OFF_AWAY); return; }
        if (!offOnce(h)) { done.accept(OFF); return; }
        final int n = gen;
        final int[] r = {OFF_AWAY};
        io.execute(() -> {
            try {
                Boolean on = asked.on();
                if (n != gen) return;                               // another TV is chosen
                if (Boolean.TRUE.equals(on)) off.run();
                else Diag.log(id(), on == null ? "off not sent: the TV doesn't say whether it is on" : "off not sent: it is off");
                r[0] = on == null ? OFF_UNSURE : OFF;
            } catch (Refused e) {
                Diag.log(id(), "off refused: " + e.getMessage());
                r[0] = OFF_UNSURE;
            } catch (Exception e) {
                down(h, n, e);
            } finally {
                if (r[0] != OFF) offAt = SystemClock.elapsedRealtime() - 60_000;     // nothing went: it may be asked again
                done.accept(r[0]);
            }
        });
    }

    /** powerOff for a TV with an off key that is only that. */
    protected void offKey(String h, java.util.function.IntConsumer done, Call off) {
        offIfOn(h, done, () -> true, off);
    }

    protected void say(String message) { l.onLink(this, "info", message); }

    private volatile long offAt = -60_000;
    private volatile String offHost;

    /** Power is a toggle on most of these TVs, and the sleep timer asks twice (once at once, once
     *  when the remote says "ready"): the second "off" within 15 s would turn the TV back on. */
    protected boolean offOnce(String h) {
        long now = SystemClock.elapsedRealtime();
        if (h != null && h.equals(offHost) && now - offAt < 15_000) return false;
        offHost = h;
        offAt = now;
        return true;
    }

    // ------------------------------------------------------------ the TVs FlingPort knows

    @Override public List<Discovery.Device> known() {
        List<Discovery.Device> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                out.add(new Discovery.Device(o.getString("name"), o.getString("host"), o.optString("model", "")));
            }
        } catch (Exception ignored) {}
        return out;
    }

    @Override public boolean handles(String h) { return h != null && hosts.has(prefs.getString("tvs", "[]"), h); }

    /** Known again at a new address by the network card's own number (Roku says it, a Philips mostly,
     *  a Viera never: that one is found anew). */
    @Override public java.util.Map<String, String> ids() { return TvBook.ids(prefs.getString("tvs", "[]"), "mac"); }

    /** The search heard this TV at a second address (cable and Wi‑Fi at once) while it still answers at
     *  the saved one: that one stays, or the list and the choice would jump between the two. */
    private boolean stillElsewhere(JSONObject info) {
        String id = TvBook.id(info.optString("mac")), at = TvBook.elsewhere(ids(), info.optString("host"), id);
        if (at == null) return false;
        try {
            JSONObject there = identify(at);
            return there != null && id.equals(TvBook.id(there.optString("mac")));
        } catch (Exception e) {
            return false;
        }
    }

    protected JSONObject entry(String h) {
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) if (a.getJSONObject(i).optString("host").equals(h)) return a.getJSONObject(i);
        } catch (Exception ignored) {}
        return null;
    }

    /** Adds the TV or renews what is known about it; what `info` doesn't say stays as it was. */
    protected synchronized void remember(JSONObject info) {
        try {
            String h = info.optString("host");
            if (h.isEmpty()) return;
            String all = TvBook.put(prefs.getString("tvs", "[]"), info, "mac", "name", "model", "mac", "mac2", "api");
            if (info.optString("name").isEmpty()) all = TvBook.put(all, info.put("name", tag()), "mac");
            prefs.edit().putString("tvs", all).apply();
        } catch (Exception ignored) {}
    }

    @Override public void forget(String h) {
        if (h != null && h.equals(host)) disconnect();
        synchronized (this) {
            try { prefs.edit().putString("tvs", TvBook.without(prefs.getString("tvs", "[]"), h)).apply(); } catch (Exception ignored) {}
        }
    }

    // ------------------------------------------------------------ finding TVs

    /** An Android TV's remote is there: its own answer, not a connect a VPN accepted for it. */
    private static boolean androidTv(String h) { return Tailnet.talksBackMs(h, 6466, 500) >= 0; }

    private JSONObject ours(String h) {
        try {
            if (pingMs(h, 1500) < 0) return null;          // another maker's device
            JSONObject i = identify(h);
            if (i == null || androidTv(h)) return null;    // FlingPort's normal remote drives an Android TV
            return i.put("host", h);
        } catch (Exception e) {
            return null;
        }
    }

    @Override public Runnable probe(String h) {
        JSONObject i = ours(h);
        return i == null ? null : () -> { remember(i); claim.accept(h); };
    }

    @Override public boolean answered(String h, String reply) {
        JSONObject i = ours(h);
        if (i == null || stillElsewhere(i)) return false;
        boolean fresh = !handles(h);
        remember(i);
        if (fresh) claim.accept(h);
        return true;
    }

    // ------------------------------------------------------------ requests

    /** One HTTP request to the TV; the answer's text. Refused when the TV says no. */
    protected static String http(String method, String url, String body, String type, String[] headers, int timeoutMs) throws IOException {
        return new String(httpBytes(method, url, body, type, headers, timeoutMs, 512 * 1024), StandardCharsets.UTF_8);
    }

    protected static byte[] httpBytes(String method, String url, String body, String type, String[] headers, int timeoutMs, int limit) throws IOException {
        HttpURLConnection c = Lan.open(new URL(url));
        try (Limit all = new Limit(c::disconnect, 3L * timeoutMs)) {
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod(method);
            // home-network TVs use self-signed TLS (Vizio SmartCast, etc.)
            if (c instanceof javax.net.ssl.HttpsURLConnection) {
                try {
                    javax.net.ssl.SSLContext ctx = javax.net.ssl.SSLContext.getInstance("TLS");
                    ctx.init(null, new javax.net.ssl.TrustManager[]{new javax.net.ssl.X509TrustManager() {
                        public void checkClientTrusted(java.security.cert.X509Certificate[] c, String a) {}
                        public void checkServerTrusted(java.security.cert.X509Certificate[] c, String a) {}
                        public java.security.cert.X509Certificate[] getAcceptedIssuers() { return new java.security.cert.X509Certificate[0]; }
                    }}, new java.security.SecureRandom());
                    javax.net.ssl.HttpsURLConnection https = (javax.net.ssl.HttpsURLConnection) c;
                    https.setSSLSocketFactory(ctx.getSocketFactory());
                    https.setHostnameVerifier((h, s) -> true);
                } catch (Exception ignored) {}
            }
            if (headers != null) for (int i = 0; i + 1 < headers.length; i += 2) c.setRequestProperty(headers[i], headers[i + 1]);
            if (!"GET".equals(method)) {
                byte[] b = (body == null ? "" : body).getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(b.length);
                if (type != null) c.setRequestProperty("Content-Type", type);
                try (OutputStream o = c.getOutputStream()) { o.write(b); }
            }
            int code = c.getResponseCode();
            if (code < 200 || code >= 300) throw new Refused(code);
            try (InputStream in = c.getInputStream()) { return Samsung.readAll(in, limit); }
        } finally {
            c.disconnect();
        }
    }

    /** The request can't have reached the TV: there was no connection at all. No answer after it went is
     *  something else: the TV may have done it and gone off. */
    protected static boolean neverSent(IOException e) {
        if (e instanceof java.net.ConnectException || e instanceof java.net.NoRouteToHostException || e instanceof java.net.UnknownHostException) return true;
        return e instanceof java.net.SocketTimeoutException && String.valueOf(e.getMessage()).toLowerCase(java.util.Locale.ROOT).contains("connect");
    }

    protected interface Call { void run() throws Exception; }

    /** A command on the command thread. The TV not answering makes the remote "offline" (and
     *  keys pressed in the next 3 s don't each wait for it); a refusal is said once. */
    protected void send(String h, Call c) {
        if (h == null) return;
        final int n = gen;
        io.execute(() -> {
            if (h.equals(failedHost) && SystemClock.elapsedRealtime() - failedAt < 3000) return;
            try {
                c.run();
                if (n == gen && !linked(h)) ready(h);
            } catch (Refused e) {
                Diag.log(id(), "refused: " + e.getMessage());
                if (n == gen) say(L.t("ТВ отклонил команду"));
            } catch (Exception e) {
                down(h, n, e);
            }
        });
    }

    private volatile int typeNo;                            // typed before this changed: not sent any more

    @Override public void typeDrop() { typeNo++; }
    protected int typing() { return typeNo; }
    protected void still(int t) throws Dropped { if (t != typeNo) throw new Dropped(); }
    protected static final class Dropped extends Exception {}

    /** send() for typing: one that fails takes what was typed after it along, or the line would go on
     *  without its middle. */
    protected void sendTyped(String h, Call c) {
        if (h == null) return;
        final int n = gen, t = typeNo;
        io.execute(() -> {
            if (n != gen || t != typeNo) return;
            boolean ok = false;
            try {
                if (h.equals(failedHost) && SystemClock.elapsedRealtime() - failedAt < 3000) return;
                c.run();
                ok = true;
                if (n == gen && !linked(h)) ready(h);
            } catch (Dropped e) {
                ok = true;                                          // stopped on purpose: nobody waits to hear of it
            } catch (Refused e) {
                Diag.log(id(), "refused: typing");
                if (n == gen) say(L.t("ТВ отклонил команду"));
            } catch (Exception e) {
                down(h, n, e);
            } finally {
                if (!ok) { typeNo++; if (n == gen) l.onLink(this, "typelost", ""); }
            }
        });
    }

    private void ready(String h) {
        host = h;
        up = true;
        l.onLink(this, "ready", "");
        bg.execute(() -> { try { opened(h); } catch (Exception ignored) {} });
    }

    private void down(String h, int n, Exception e) {
        Diag.log(id(), "no answer: " + e);
        failedHost = h;
        failedAt = SystemClock.elapsedRealtime();
        if (n != gen) return;
        host = h;
        up = false;
        vol = -1;
        sayOffline();
    }

    private void sayOffline() { l.onLink(this, "offline", L.t("ТВ не отвечает — он выключен или в другой сети.")); }

    @Override public void connect(String h) { connect(h, false); }
    /** The person asks: tried now, also right after a failure or when it seems to be up. */
    @Override public void ask(String h) { connect(h, true); }

    private void connect(String h, boolean now) {
        if (h == null) return;
        final int n = gen;
        io.execute(() -> {
            if (n != gen) return;                          // another TV is chosen: it doesn't wait for this one
            if (!now && linked(h)) return;
            if (!now && h.equals(failedHost) && SystemClock.elapsedRealtime() - failedAt < 3000) { sayOffline(); return; }   // still: whoever asks hears it
            try {
                JSONObject i = identify(h);
                if (i == null) throw new IOException("not a " + tag());
                synchronized (this) {
                    if (!handles(h)) return;               // taken off the list meanwhile
                    remember(i.put("host", h));
                }
                failedHost = null;
                if (n == gen) ready(h);
            } catch (Exception e) {
                down(h, n, e);
            }
        });
    }

    @Override public void disconnect() {
        gen++;
        up = false;
        vol = -1;
    }

    // ------------------------------------------------------------ turning the TV on

    /** Wake-on-LAN to the TV's network cards ("mac", "mac2" of its entry); false when none is known. */
    protected boolean wol(String h) { return wol(h, () -> {}); }

    /** `sent` runs once a packet has gone. */
    protected boolean wol(String h, Runnable sent) {
        JSONObject e = entry(h);
        final List<byte[]> packets = new ArrayList<>();
        if (e != null) for (String k : new String[]{"mac", "mac2"}) {
            byte[] p = WebOsProto.magic(e.optString(k));
            if (p != null) packets.add(p);
        }
        if (packets.isEmpty()) return false;
        bg.execute(() -> { if (Lan.wake(h, packets)) sent.run(); });
        return true;
    }
}
