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
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;

/** LG TVs with webOS, over their own network remote (SSAP; the messages are in WebOsProto).
 *
 *  A WebSocket to the TV (wss://TV:3001 with its self-signed certificate, pinned by Tls; older
 *  sets ws://TV:3000). The first time the TV asks on its screen; then it hands out a key, kept
 *  in prefs "webos" per TV, and never asks again. Keys go over a second socket the TV names;
 *  volume, apps, typing, links and power off are requests on the first one; power on is
 *  Wake-on-LAN. TVs are found by SSDP. Atv routes every remote call for an LG address here
 *  (TvLink), so the app's normal remote drives the TV unchanged.
 *
 *  Nothing here blocks the caller: commands run on one thread in order, slow things on a pool. */
final class WebOs implements TvLink {
    private static final int TLS_PORT = 3001, PORT = 3000;
    private static final String REG = "reg", PTR = "ptr", VOL = "vol", APPS = "apps", NET = "net", SW = "sw", SYS = "sys", GO = "go";
    private static final int MAX_ICONS = 40, MAX_ICON_BYTES = 1 << 20;

    private final Context ctx;
    private final Listener l;
    private final Consumer<String> claim;
    private final SharedPreferences prefs;
    private final ExecutorService io = Atv.serial("webos");
    private final ExecutorService bgPool = Executors.newCachedThreadPool();
    private final Map<String, List<String[]>> appsOf = new ConcurrentHashMap<>();   // host → {title, id, icon URL}

    private volatile Ws ws, ptr;                    // the session; the socket for keys
    private volatile String host;
    private volatile boolean ready, asking;
    private volatile int vol = -1;
    private volatile String[] pendingButton;                // {TV, button}: pressed while the key socket was opening
    private volatile long pendingAt, ptrAskedAt;
    private volatile Object[] pendingCall;                  // {host, uri, payload, when}: asked for while the session was opening
    private boolean pauseNext = true;                       // play/pause is two buttons on this TV
    private int seq;
    private String failedHost;                              // the last connect that failed, and when:
    private long failedAt;                                  // keys pressed right after don't each wait for it again
    private String[] failedSaid = {"offline", ""};          // what was said then
    /** Bumped by disconnect() (another TV is chosen): what was begun before says nothing any more. */
    private volatile int gen;
    private final TvBook.Hosts hosts = new TvBook.Hosts();

    WebOs(Context ctx, Listener l, Consumer<String> claim) {
        this.ctx = ctx.getApplicationContext();
        this.l = l;
        this.claim = claim;
        Tls.init(this.ctx);                                // TV certificate pins
        this.prefs = ctx.getSharedPreferences("webos", Context.MODE_PRIVATE);
    }

    @Override public String id() { return "webos"; }
    @Override public String tag() { return "LG webOS"; }
    @Override public String label() { return "LG · webOS"; }
    @Override public String askText() { return L.t("Подтвердите на экране ТВ"); }
    @Override public int[] ports() { return new int[]{TLS_PORT, PORT}; }
    @Override public boolean asks() { return true; }

    // ------------------------------------------------------------ the TVs FlingPort knows

    /** LG TVs seen before: [{name, host, model, uuid, mac, mac2}]. */
    @Override public List<Discovery.Device> known() {
        List<Discovery.Device> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                out.add(new Discovery.Device(o.getString("name"), o.getString("host"), ("LG " + o.optString("model", "")).trim()));
            }
        } catch (Exception ignored) {}
        return out;
    }

    @Override public boolean handles(String h) { return h != null && hosts.has(prefs.getString("tvs", "[]"), h); }

    @Override public Map<String, String> ids() { return TvBook.ids(prefs.getString("tvs", "[]"), "uuid"); }

    private JSONObject entry(String h) {
        try {
            JSONArray a = new JSONArray(prefs.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) if (a.getJSONObject(i).optString("host").equals(h)) return a.getJSONObject(i);
        } catch (Exception ignored) {}
        return null;
    }

    /** Adds the TV or renews what is known about it; what `info` doesn't say stays as it was. */
    private synchronized void remember(JSONObject info) {
        try {
            String h = info.optString("host");
            if (h.isEmpty()) return;
            String all = TvBook.put(prefs.getString("tvs", "[]"), info, "uuid", "name", "model", "uuid", "mac", "mac2");
            if (info.optString("name").isEmpty()) all = TvBook.put(all, info.put("name", "LG webOS TV"), "uuid");
            prefs.edit().putString("tvs", all).apply();
            KeyVault.observe(ctx, h, info.optString("name"), "uuid", info.optString("uuid"), "mac", info.optString("mac"), "mac2", info.optString("mac2"));
        } catch (Exception ignored) {}
    }

    /** What a session learned about its TV; a TV taken off the list meanwhile stays off it. */
    private synchronized void renew(JSONObject info) { if (handles(info.optString("host"))) remember(info); }

    /** The search heard this TV at a second address (cable and Wi‑Fi at once) while it still answers
     *  at the saved one: that one stays, or the list and the choice would jump between the two. */
    private boolean stillElsewhere(JSONObject info) {
        String id = TvBook.id(info.optString("uuid")), at = TvBook.elsewhere(ids(), info.optString("host"), id);
        String[] f = at == null ? null : ssdp(at, 1200);
        JSONObject there = f == null ? null : describe(at, f);
        return there != null && id.equals(TvBook.id(there.optString("uuid")));
    }

    @Override public void forget(String h) {
        Tls.forget(h);
        appsOf.remove(h);
        if (h != null && h.equals(host)) disconnect();     // no session left to a TV that is no longer this system's
        synchronized (this) {
            try { prefs.edit().putString("tvs", TvBook.without(prefs.getString("tvs", "[]"), h)).apply(); } catch (Exception ignored) {}
        }
    }

    /** FlingPort knows an LG TV (Settings shows "forget" for them only then). */
    static boolean anyKnown(Context ctx) {
        return ctx.getSharedPreferences("webos", Context.MODE_PRIVATE).getString("tvs", "[]").length() > 2;
    }

    /** Settings → Keys: forget every TV's key and certificate; each TV asks on its screen again. */
    static void forgetKeys(Context ctx) throws IOException {
        SharedPreferences p = ctx.getSharedPreferences("webos", Context.MODE_PRIVATE);
        KeyVault.edit(ctx, b -> { for (KeyBook.Tv t : b.tvs) t.lg = ""; });
        KeyVault.dropOld(ctx, "webos", "key_", k -> true);
        Tls.init(ctx);
        try {
            JSONArray a = new JSONArray(p.getString("tvs", "[]"));
            for (int i = 0; i < a.length(); i++) Tls.forget(a.getJSONObject(i).optString("host"));
        } catch (Exception ignored) {}
    }

    /** The name the TV's apps are kept under: its own id, so a new address keeps them. */
    private String tvId(String h) {
        JSONObject e = entry(h);
        String uuid = e == null ? "" : e.optString("uuid");
        return uuid.isEmpty() ? h : uuid;
    }

    private String clientKey(String h) {
        String k = KeyVault.read(ctx, "", b -> b.sendable("lg", h));   // a new address: the TV asks again
        return k.isEmpty() ? null : k;
    }

    /** No certificate is known at this address, so the key would go to whatever answers; or there is no
     *  key, and a TV that gave one may have moved here: ask the TV for its id first. No answer: the
     *  address is all there is. */
    private void whoseTv(String h) {
        boolean any = KeyVault.read(ctx, false, b -> {
            for (KeyBook.Tv t : b.tvs) if (!t.lg.isEmpty()) return true;
            return false;
        });
        if (!any || clientKey(h) != null && Tls.pinned(h, TLS_PORT)) return;
        String[] found = ssdp(h, 1200);
        JSONObject i = found == null ? null : describe(h, found);
        if (i != null) renew(i);
    }

    @Override public boolean allowed(String h) { return h != null && clientKey(h) != null; }

    // ------------------------------------------------------------ finding TVs

    /** What an SSDP answer says: {LOCATION, "1" when it names webOS itself}; null without a LOCATION. */
    private static String[] found(String reply) {
        String loc = WebOsProto.header(reply, "LOCATION");
        return loc == null ? null : new String[]{loc, WebOsProto.saysWebOs(reply) ? "1" : ""};
    }

    /** Asks this address alone over SSDP; null: no answer. */
    private static String[] ssdp(String h, int waitMs) {
        String[] out = null;
        try (DatagramSocket s = Lan.udp(h)) {
            s.setSoTimeout(400);
            InetAddress to = InetAddress.getByName(h);
            for (String st : new String[]{WebOsProto.ST_WEBOS, WebOsProto.ST_RENDERER}) {
                byte[] m = WebOsProto.search(st).getBytes(StandardCharsets.US_ASCII);
                for (int k = 0; k < 2; k++) s.send(new DatagramPacket(m, m.length, to, 1900));
            }
            long end = System.currentTimeMillis() + waitMs;
            byte[] buf = new byte[4096];
            while (System.currentTimeMillis() < end && (out == null || out[1].isEmpty())) {
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                try { s.receive(p); } catch (SocketTimeoutException t) { continue; }
                String[] f = found(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
                if (f != null && (out == null || !f[1].isEmpty())) out = f;
            }
        } catch (Exception ignored) {}
        return out;
    }

    /** The TV's UPnP description → what to remember; null when it isn't an LG with this remote. */
    private JSONObject describe(String h, String[] found) {
        try {
            URL u = new URL(found[0]);
            if (!"http".equals(u.getProtocol())) return null;
            HttpURLConnection c = Lan.open(new URL("http", h, u.getPort() < 0 ? 80 : u.getPort(), u.getFile()));
            c.setConnectTimeout(2500);
            c.setReadTimeout(2500);
            c.setInstanceFollowRedirects(false);
            String xml;
            try (Limit all = new Limit(c::disconnect, 7500); InputStream in = c.getInputStream()) { xml = new String(Samsung.readAll(in, 256 * 1024), StandardCharsets.UTF_8); }
            finally { c.disconnect(); }
            String[] d = WebOsProto.describe(xml, !found[1].isEmpty());
            if (d == null || pingMs(h, 1500) < 0) return null;       // an LG without this remote (not webOS)
            return new JSONObject().put("host", h).put("name", d[0]).put("model", d[1]).put("uuid", d[2]);
        } catch (Exception e) {
            return null;
        }
    }

    @Override public String[] targets() { return new String[]{WebOsProto.ST_WEBOS, WebOsProto.ST_RENDERER}; }

    @Override public boolean answered(String h, String reply) {
        String[] f = found(reply);
        JSONObject i = f == null ? null : describe(h, f);
        if (i == null || stillElsewhere(i)) return false;
        boolean fresh = !handles(h);
        remember(i);
        if (fresh) claim.accept(h);
        return true;
    }

    @Override public long pingMs(String h, int timeoutMs) {
        long ms = Tailnet.connectMs(h, TLS_PORT, timeoutMs);
        return ms >= 0 ? ms : Tailnet.connectMs(h, PORT, timeoutMs);
    }

    @Override public Runnable probe(String h) {
        if (pingMs(h, 1000) < 0) return null;
        String[] found = ssdp(h, 1200);
        JSONObject i = found == null ? null : describe(h, found);
        try {
            if (i == null) {
                if (!speaksSsap(h)) return null;
                i = new JSONObject().put("host", h);
            }
        } catch (Exception e) { return null; }
        final JSONObject tv = i;
        return () -> { remember(tv); claim.accept(h); };
    }

    /** The TV's certificate is not the one seen before: no falling back to the open port. */
    private static boolean pinChanged(Throwable e) {
        for (int i = 0; e != null && i < 8; e = e.getCause(), i++)
            if (e instanceof java.security.cert.CertificateException && String.valueOf(e.getMessage()).contains("certificate changed")) return true;
        return false;
    }

    /** {socket, "1" for TLS}: 3001 first, the open 3000 for sets that have no other. */
    private static Object[] open(String h, int timeoutMs) throws Exception {
        try {
            return new Object[]{Tls.connect(h, TLS_PORT, null, timeoutMs), "1"};
        } catch (Exception e) {
            // a set that has shown its certificate has the TLS port: its key never goes out in the open again
            if (pinChanged(e) || Tls.pinned(h, TLS_PORT)) throw e;
            return new Object[]{plain(h, PORT, timeoutMs), ""};
        }
    }

    private static Socket plain(String h, int port, int timeoutMs) throws IOException {
        Socket s = Lan.socket(h);
        try {
            s.connect(new InetSocketAddress(h, port), timeoutMs);
            s.setTcpNoDelay(true);
            return s;
        } catch (IOException e) {
            Tls.closeQuietly(s);
            throw e;
        }
    }

    /** Asks "who is there" (the TV shows nothing): true when what answers speaks this protocol. */
    private boolean speaksSsap(String h) {
        Ws w = null;
        try {
            Object[] o = open(h, 3000);
            final CountDownLatch got = new CountDownLatch(1);
            w = new Ws((Socket) o[0], h + ":" + (o[1].equals("1") ? TLS_PORT : PORT), "/", t -> {
                WebOsProto.Msg m = WebOsProto.parse(t);
                if (m != null && (m.type.equals("hello") || m.type.equals("error") || m.type.equals("response"))) got.countDown();
            }, () -> {});
            w.start();
            w.send(WebOsProto.hello("hello"));
            return got.await(2500, TimeUnit.MILLISECONDS);
        } catch (Exception e) {
            return false;
        } finally {
            if (w != null) w.close();
        }
    }

    // ------------------------------------------------------------ the session

    @Override public void connect(String h) {
        final int n = gen;
        if (h != null) io.execute(() -> connectNow(h, false, n));
    }

    @Override public void ask(String h) {
        final int n = gen;
        if (h != null) io.execute(() -> connectNow(h, true, n));
    }

    @Override public void disconnect() {
        gen++;
        pendingButton = null;                               // not for the next TV, and not for this one later
        pendingCall = null;
        io.execute(this::closeNow);
    }

    /** A connect that failed: said, unless another TV is chosen, and remembered for the next 3 s. */
    private void failed(String h, int n, String state, String why) {
        failedHost = h;
        failedAt = SystemClock.elapsedRealtime();
        failedSaid = new String[]{state, why};
        if (n == gen) l.onLink(this, state, why);
    }

    @Override public boolean linked(String h) { return h != null && h.equals(host) && ws != null; }

    private boolean up(String h) { return h != null && h.equals(host) && ws != null && ready; }

    private void closeNow() {
        ready = false;
        asking = false;
        vol = -1;
        ptrAskedAt = 0;                                     // a new session asks for its key socket at once
        Ws w = ws, p = ptr;
        ws = null;
        ptr = null;
        if (w != null) w.close();
        if (p != null) p.close();
    }

    /** On the command thread. A connection that is up or waiting for the person's answer on the
     *  TV is left alone (each new one would ask again), unless `again`. `n`: gen when it was asked for. */
    private void connectNow(String h, boolean again, int n) {
        if (n != gen) return;                               // another TV is chosen: it doesn't wait for this one
        if (!again && h.equals(host) && ws != null) return;
        if (!again && h.equals(failedHost) && SystemClock.elapsedRealtime() - failedAt < 3000) {
            l.onLink(this, failedSaid[0], failedSaid[1]);   // still so: whoever asks hears it
            return;
        }
        closeNow();
        host = h;
        if (KeyVault.broken(ctx)) {                         // without its key the TV would ask about a new device
            failed(h, n, "denied", KeyVault.Unavailable.message());
            return;
        }
        Ws w = null;
        try {
            whoseTv(h);
            Object[] o = open(h, 4000);
            if (n != gen) { Tls.closeQuietly((Socket) o[0]); return; }      // nothing is asked on the last TV's screen
            final Ws[] me = new Ws[1];
            w = me[0] = new Ws((Socket) o[0], h + ":" + (o[1].equals("1") ? TLS_PORT : PORT), "/",
                    t -> onMessage(me[0], t), () -> onClosed(me[0]));
            ws = w;
            w.start();
            w.watch(5000, 12000);                           // an unplugged TV says no goodbye: keys must not go to it for minutes
            w.send(WebOsProto.register(REG, clientKey(h)));
            failedHost = null;
        } catch (Exception e) {
            if (w != null) w.close();
            closeNow();
            if (pinChanged(e)) failed(h, n, "denied", L.t("Это другой ТВ? Настройки → «Забыть разрешения»."));
            else failed(h, n, "offline", L.t("ТВ не отвечает — он выключен или в другой сети."));
            return;
        }
        final Ws mine = w;
        bgPool.execute(() -> {                              // nothing at all in 8 s: not waiting for a person
            try { Thread.sleep(8000); } catch (InterruptedException ignored) {}
            if (ws != mine || ready || asking || n != gen) return;
            io.execute(() -> { if (ws == mine) closeNow(); });
            l.onLink(this, "error", L.t("ТВ не ответил на запрос разрешения."));
        });
    }

    /** The session ended by itself (the TV went off, the Wi‑Fi dropped). */
    private void onClosed(Ws w) {
        if (w != ws) return;
        io.execute(() -> { if (ws == w) closeNow(); });
        l.onLink(this, "error", "");
    }

    private void onMessage(Ws w, String text) {
        WebOsProto.Msg m = WebOsProto.parse(text);
        if (m == null || w != ws) return;
        final String h = host;
        if (m.id.equals(POWER) || m.id.equals(FRONT)) offSaid(w, m);
        else if (m.type.equals("registered")) {
            String k = WebOsProto.clientKey(m);
            if (!k.isEmpty() && h != null && !k.equals(clientKey(h))) KeyVault.keep(ctx, b -> b.letIn("lg", h, k));
            asking = false;
            ready = true;
            pauseNext = !WebOsProto.stillPaused(h, prefs.getString("lg_paused", null), prefs.getLong("lg_paused_at", 0), System.currentTimeMillis());
            l.onLink(this, "ready", "");
            try {
                askPointer(w);
                w.send(WebOsProto.subscribe(VOL, WebOsProto.URI_VOLUME));
                w.send(WebOsProto.request(APPS, WebOsProto.URI_APPS, null));
                w.send(WebOsProto.request(NET, WebOsProto.URI_NET, null));   // its MAC, to turn it on later
                w.send(WebOsProto.request(SW, WebOsProto.URI_SW, null));
                w.send(WebOsProto.request(SYS, WebOsProto.URI_SYSTEM, null));
                sendPending(w, h);
            } catch (IOException ignored) {}                 // the socket is gone: onClosed says so
        } else if (m.type.equals("error")) {
            Diag.log("webos", m.id + ": " + m.error);
            if (m.id.startsWith(GO)) l.onLink(this, "info", L.t("ТВ отклонил команду"));
            if (!m.id.equals(REG)) return;                  // a request this TV doesn't know: nothing to do
            io.execute(() -> { if (ws == w) closeNow(); });
            if (WebOsProto.denied(m)) l.onLink(this, "denied", L.t("ТВ не разрешил подключение"));
            else l.onLink(this, "error", L.t("ТВ не ответил на запрос разрешения."));
        } else if (m.type.equals("response")) {
            switch (m.id) {
                case REG:
                    if (!WebOsProto.prompting(m) || ready) break;
                    asking = true;
                    bgPool.execute(() -> {                  // a TV that knows the key answers "registered" right after
                        try { Thread.sleep(700); } catch (InterruptedException ignored) {}
                        if (ws == w && asking && !ready) l.onLink(this, "waiting", askText());
                    });
                    break;
                case PTR: {
                    final String path = WebOsProto.Json.str(m.payload, "socketPath");
                    bgPool.execute(() -> openPointer(w, path));
                    break;
                }
                case VOL: {
                    int[] v = WebOsProto.volume(m);
                    if (v[0] < 0) break;
                    vol = v[0];
                    l.onLink(this, "volume", "");
                    break;
                }
                case APPS: {
                    List<String[]> list = WebOsProto.launchPoints(m);
                    if (list.isEmpty() || h == null) break;
                    saveApps(h, list);
                    l.onLink(this, "apps", "");
                    bgPool.execute(() -> { if (fetchIcons(h, list)) l.onLink(this, "apps", ""); });
                    break;
                }
                case NET: case SW: case SYS: {
                    List<String> macs = WebOsProto.macs(m);
                    String model = m.id.equals(SYS) ? WebOsProto.Json.str(m.payload, "modelName") : "";
                    if (h == null || (macs.isEmpty() && model.isEmpty())) break;
                    try {
                        JSONObject i = new JSONObject().put("host", h);
                        JSONObject e = entry(h);
                        if (!macs.isEmpty() && (e == null || e.optString("mac").isEmpty() || m.id.equals(NET))) {
                            i.put("mac", macs.get(0));
                            if (macs.size() > 1) i.put("mac2", macs.get(1));
                        }
                        if (!model.isEmpty() && (e == null || e.optString("model").isEmpty())) i.put("model", model);
                        if (i.length() > 1) renew(i);
                    } catch (Exception ignored) {}
                    break;
                }
                default:
            }
        }
    }

    private void askPointer(Ws w) throws IOException {
        long now = SystemClock.elapsedRealtime();
        if (now - ptrAskedAt < 2000) return;
        ptrAskedAt = now;
        w.send(WebOsProto.request(PTR, WebOsProto.URI_POINTER, null));
    }

    /** The socket for remote keys, at the address the TV named (always on the TV itself). */
    private void openPointer(Ws session, String socketPath) {
        String[] u = WebOsProto.socket(socketPath);
        final String h = host;
        if (u == null || h == null || ws != session) return;
        Ws p = null;
        try {
            int port = Integer.parseInt(u[1]);
            Socket s = u[0].equals("wss") ? Tls.connect(h, port, null, 4000) : plain(h, port, 4000);
            final Ws[] me = new Ws[1];
            p = me[0] = new Ws(s, h + ":" + port, u[2], t -> {}, () -> { if (ptr == me[0]) ptr = null; });
            p.start();
            if (ws != session) { p.close(); return; }       // the session ended meanwhile
            Ws old = ptr;
            ptr = p;
            if (old != null) old.close();
            String[] b = pendingButton;
            pendingButton = null;
            if (b != null && b[0].equals(h) && SystemClock.elapsedRealtime() - pendingAt < 4000) p.send(WebOsProto.button(b[1]));
        } catch (Exception e) {
            if (p != null) { p.close(); if (ptr == p) ptr = null; }
            Diag.log("webos", "key socket: " + e.getMessage());
        }
    }

    // ------------------------------------------------------------ commands

    /** What was asked for while the session was opening (a tile, power off by the sleep timer),
     *  now that it is up; not later than 8 s after the tap. */
    @SuppressWarnings("unchecked")
    private void sendPending(Ws w, String h) throws IOException {
        java.util.List<TypedText.Edit> typed = typedWait.take(h, SystemClock.elapsedRealtime(), TYPED_MS);
        if (typed == null) typeLost(gen);
        else for (TypedText.Edit e : typed) typeNow(w, e);
        Object[] pc = pendingCall;
        pendingCall = null;
        if (pc == null || !pc[0].equals(h) || SystemClock.elapsedRealtime() - (Long) pc[3] > 8000) return;
        w.send(WebOsProto.request(WebOsProto.opens((String) pc[1]) ? GO : "late", (String) pc[1], (Map<String, Object>) pc[2]));
    }

    /** A request to the TV; without a session it connects first, and the last request waits
     *  for it (sendPending). */
    private void call(String h, String uri, Map<String, Object> payload) {
        if (h == null) return;
        final int n = gen;
        io.execute(() -> {
            if (!h.equals(host) || ws == null || !ready) {
                if (n != gen) return;                       // asked for before another TV was chosen: too late for it
                pendingCall = new Object[]{h, uri, payload, SystemClock.elapsedRealtime()};
                if (!h.equals(host) || ws == null) connectNow(h, false, n);
                return;
            }
            try { ws.send(WebOsProto.request((WebOsProto.opens(uri) ? GO : "c") + (++seq), uri, payload)); }
            catch (Exception e) { closeNow(); l.onLink(this, "error", L.t("Связь с ТВ прервалась.")); }
        });
    }

    private void button(String h, String name) {
        final int n = gen;
        io.execute(() -> {
            Ws w = ws, p = ptr;
            if (!h.equals(host) || w == null) { if (n == gen) { pend(h, name); connectNow(h, false, n); } return; }
            if (!ready) return;                             // the TV is still asking
            try {
                if (p == null) { if (n == gen) pend(h, name); askPointer(w); return; }
                try { p.send(WebOsProto.button(name)); }
                catch (IOException e) {                     // that socket died: a new one, then the key
                    p.close();
                    if (ptr == p) ptr = null;
                    if (n == gen && !name.equals("MUTE")) pend(h, name);     // one that switches is not sent twice
                    askPointer(w);
                }
            } catch (IOException e) { closeNow(); l.onLink(this, "error", L.t("Связь с ТВ прервалась.")); }
        });
    }

    private void pend(String h, String name) { pendingButton = new String[]{h, name}; pendingAt = SystemClock.elapsedRealtime(); }

    @Override public boolean hasKey(int code) { return code == Atv.PLAY_PAUSE || WebOsProto.buttonFor(code) != null; }
    @Override public void key(String h, int code) {
        if (h == null) return;
        if (code == Atv.POWER) {                            // on: off; no answer: wake it
            if (up(h)) call(h, WebOsProto.URI_OFF, null);
            else { wakeQuietly(h, () -> {}); connect(h); }
            return;
        }
        if (code == Atv.ENTER) { call(h, WebOsProto.URI_ENTER, null); return; }      // the keyboard's Enter
        if (code == 67) { call(h, WebOsProto.URI_DELETE, WebOsProto.map("count", 1)); return; }   // DEL
        String b;
        if (code == Atv.PLAY_PAUSE) {
            b = pauseNext ? "PAUSE" : "PLAY";
            prefs.edit().putString("lg_paused", pauseNext ? h : null).putLong("lg_paused_at", System.currentTimeMillis()).apply();   // for the next session (the widget's are short)
            pauseNext = !pauseNext;
        }
        else b = WebOsProto.buttonFor(code);
        if (b == null) { l.onLink(this, "info", L.t("На этом ТВ нет такой кнопки")); return; }
        button(h, b);
    }

    /** The pointer on the TV's screen (the same socket as the keys). */
    void pointer(String h, String line) {
        io.execute(() -> {
            Ws p = ptr;
            if (!up(h) || p == null) return;
            try { p.send(line); } catch (IOException e) { p.close(); if (ptr == p) ptr = null; }
        });
    }

    @Override public void text(String h, String s) {
        if (s != null && !s.isEmpty()) type(h, TypedText.Edit.all(s));
    }

    private final TypedText.Wait typedWait = new TypedText.Wait();
    private volatile int typeNo;                            // typed before this changed: not sent any more
    private static final long TYPED_MS = 8000;

    @Override public void typeDrop() { typeNo++; typedWait.drop(); }

    @Override public void type(String h, TypedText.Edit e) {
        if (h == null) return;
        final int n = gen, t = typeNo;
        io.execute(() -> {
            if (n != gen || t != typeNo) return;
            Ws w = ws;
            if (!h.equals(host) || w == null || !ready) {
                typedWait.put(h, e, SystemClock.elapsedRealtime());
                if (!h.equals(host) || w == null) connectNow(h, false, n);
                return;
            }
            try { typeNow(w, e); }
            catch (Exception x) {                           // not sent again: part of it may be there
                closeNow();
                typeLost(n);
                l.onLink(this, "error", L.t("Связь с ТВ прервалась."));
            }
        });
    }

    private void typeNow(Ws w, TypedText.Edit e) throws IOException {
        if (!e.cut.isEmpty()) w.send(WebOsProto.request("c" + (++seq), WebOsProto.URI_DELETE, WebOsProto.map("count", e.points())));
        if (!e.add.isEmpty()) w.send(WebOsProto.request("c" + (++seq), WebOsProto.URI_TEXT, WebOsProto.map("text", e.add, "replace", 0)));
        if (e.enter) w.send(WebOsProto.request("c" + (++seq), WebOsProto.URI_ENTER, null));
    }

    private void typeLost(int n) {
        typeDrop();
        if (n == gen) l.onLink(this, "typelost", "");
    }

    @SuppressWarnings("unchecked")
    @Override public void launch(String h, String link) {
        Object[] r = WebOsProto.launch(link, list(h));
        if (r == null) { l.onLink(this, "info", L.t("Этого приложения нет на ТВ.")); return; }
        pauseNext = true;
        call(h, (String) r[0], (Map<String, Object>) r[1]);
    }

    @Override public void play(String h, String url, String title, String mime) throws IOException {
        if (!up(h)) {                                       // the caller is off the main thread: wait for the session
            connect(h);
            for (int i = 0; i < 60 && !up(h); i++)
                try { Thread.sleep(100); } catch (InterruptedException e) { break; }
            if (!up(h)) throw new IOException(L.t("Нет соединения с ТВ"));
        }
        pauseNext = true;
        call(h, WebOsProto.URI_MEDIA, WebOsProto.media(url, title, mime));   // the TV's own player
    }

    private static final String POWER = "power", FRONT = "front";
    private volatile java.util.function.IntConsumer offDone;                 // powerOff waits for the TV's word

    /** turnOff turns a set in standby on: the TV is asked first. An older one that knows no
     *  getPowerState is on if it has an app on the screen. */
    @Override public void powerOff(String h, java.util.function.IntConsumer done) {
        io.execute(() -> {
            Ws w = ws;
            if (!up(h) || w == null) { done.accept(OFF_AWAY); return; }
            if (offDone != null) { done.accept(OFF_UNSURE); return; }        // one question at a time
            offDone = done;
            try { w.send(WebOsProto.request(POWER, WebOsProto.URI_POWER, null)); }
            catch (Exception e) { offEnd(done, OFF_AWAY); return; }
            bgPool.execute(() -> {
                try { Thread.sleep(6000); } catch (InterruptedException ignored) {}
                offEnd(done, OFF_UNSURE);
            });
        });
    }

    private void offEnd(java.util.function.IntConsumer done, int r) {
        synchronized (this) { if (done == null || offDone != done) return; offDone = null; }
        done.accept(r);
    }

    /** The TV's word for powerOff. */
    private void offSaid(Ws w, WebOsProto.Msg m) {
        final java.util.function.IntConsumer done = offDone;
        if (done == null) return;
        io.execute(() -> {
            if (offDone != done || ws != w) return;
            Boolean on = m.id.equals(POWER) ? WebOsProto.isOn(m) : m.type.equals("response") && !WebOsProto.Json.str(m.payload, "appId").isEmpty() ? true : null;
            try {
                if (on == null && m.id.equals(POWER)) { w.send(WebOsProto.request(FRONT, WebOsProto.URI_FRONT, null)); return; }
                if (Boolean.TRUE.equals(on)) w.send(WebOsProto.request("c" + (++seq), WebOsProto.URI_OFF, null));
                else Diag.log("webos", on == null ? "off not sent: the TV doesn't say whether it is on" : "off not sent: it is off");
                offEnd(done, on == null ? OFF_UNSURE : OFF);
            } catch (Exception e) { offEnd(done, OFF_AWAY); }
        });
    }

    @Override public int volume(String h) { return up(h) ? vol : -1; }

    @Override public void setVolume(String h, int level) {
        int v = Math.max(0, Math.min(100, level));
        if (up(h)) vol = v;
        call(h, WebOsProto.URI_SET_VOLUME, WebOsProto.map("volume", v));
    }

    // ------------------------------------------------------------ turning the TV on

    @Override public boolean wakes(String h) {
        JSONObject e = entry(h);
        return e != null && WebOsProto.magic(e.optString("mac")) != null;
    }

    @Override public void wake(String h) {
        if (!wakeQuietly(h, () -> l.onLink(this, "info", L.t("Включаю ТВ…")))) l.onLink(this, "info", L.t("Не знаю MAC-адрес ТВ — включите его один раз пультом, чтобы FlingPort его запомнил."));
    }

    /** Wake-on-LAN to the TV's network cards (works when the TV's own setting for it is on); `sent` runs
     *  once a packet has gone. False: no card is known. */
    private boolean wakeQuietly(String h, Runnable sent) {
        JSONObject e = entry(h);
        final List<byte[]> packets = new ArrayList<>();
        if (e != null) for (String k : new String[]{"mac", "mac2"}) {
            byte[] p = WebOsProto.magic(e.optString(k));
            if (p != null) packets.add(p);
        }
        if (packets.isEmpty()) return false;
        bgPool.execute(() -> { if (Lan.wake(h, packets)) sent.run(); });
        return true;
    }

    // ------------------------------------------------------------ the TV's apps

    /** {title, id, icon URL} as the TV listed them last (kept, so the tiles are there before it answers). */
    private List<String[]> list(String h) {
        if (h == null) return new ArrayList<>();
        List<String[]> have = appsOf.get(h);
        if (have != null) return have;
        List<String[]> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(prefs.getString("apps_" + tvId(h), "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONArray x = a.getJSONArray(i);
                out.add(new String[]{x.getString(0), x.getString(1), x.optString(2)});
            }
        } catch (Exception ignored) { out.clear(); }
        appsOf.put(h, out);
        return out;
    }

    private void saveApps(String h, List<String[]> list) {
        JSONArray a = new JSONArray();
        for (String[] x : list) a.put(new JSONArray().put(x[0]).put(x[1]).put(x[2]));
        prefs.edit().putString("apps_" + tvId(h), a.toString()).apply();
        appsOf.put(h, list);
        for (String[] x : list) TvIcons.put(ctx, x[1], x[0], null);   // their names, as the TV spells them
    }

    /** The TV's own apps as tiles {name, link, id}, in the order of its home screen. */
    @Override public List<String[]> apps(String h) {
        List<String[]> out = new ArrayList<>();
        for (String[] x : list(h)) out.add(new String[]{x[0], "", x[1]});
        return out;
    }

    /** The apps' icons from the TV (it serves them itself), once each. True when some are new. */
    private boolean fetchIcons(String h, List<String[]> list) {
        int got = 0, tried = 0;
        for (String[] x : list) {
            if (x[2].isEmpty() || TvIcons.icon(ctx, x[1]) != null) continue;
            if (++tried > MAX_ICONS) break;
            try {
                if (TvIcons.put(ctx, x[1], x[0], get(h, x[2]))) got++;
            } catch (Exception e) {
                Diag.log("webos", "icon of " + x[1] + ": " + e.getMessage());
                if (e instanceof java.net.ConnectException || e instanceof SocketTimeoutException) break;   // the TV is gone
            }
        }
        return got > 0;
    }

    /** A small file from the TV by the URL it gave — always from the TV's own address, over TLS
     *  with its pinned certificate when the URL says https. */
    private static byte[] get(String h, String url) throws Exception {
        URL u = new URL(url);
        boolean tls = "https".equals(u.getProtocol());
        int port = u.getPort() < 0 ? (tls ? 443 : 80) : u.getPort();
        String file = u.getFile().isEmpty() ? "/" : u.getFile();
        if (!file.matches("[\\x21-\\x7e]+")) throw new IOException("bad path");
        Socket s = tls ? Tls.connect(h, port, null, 4000) : plain(h, port, 4000);
        try (Limit all = new Limit(s, 12_000)) {
            s.setSoTimeout(4000);
            OutputStream o = s.getOutputStream();
            o.write(("GET " + file + " HTTP/1.0\r\nHost: " + h + ":" + port + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            o.flush();
            return WebOsProto.httpBody(Samsung.readAll(s.getInputStream(), MAX_ICON_BYTES));
        } finally {
            Tls.closeQuietly(s);
        }
    }
}
