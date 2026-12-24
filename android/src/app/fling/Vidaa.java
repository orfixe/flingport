// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** Hisense VIDAA (non-Google) over MQTT/TLS :36669. Client certificate paths come from the user
 *  (prefs vidaa_cert / vidaa_key); FlingPort never ships vendor app certificates. Sessionful TvLink. */
final class Vidaa implements TvLink {
    private final Context ctx;
    private final Listener l;
    private final Consumer<String> claim;
    private final SharedPreferences prefs;
    private final java.util.concurrent.ExecutorService io = Atv.serial("vidaa");
    private final TvBook.Hosts hosts = new TvBook.Hosts();
    private volatile String host;
    private volatile boolean up;
    private String failedHost;
    private long failedAt;
    private volatile int vol = -1;
    private String clientId = "";

    Vidaa(Context ctx, Listener l, Consumer<String> claim) {
        this.ctx = ctx.getApplicationContext();
        this.l = l;
        this.claim = claim;
        this.prefs = ctx.getSharedPreferences("tv_vidaa", Context.MODE_PRIVATE);
    }

    @Override public String id() { return "vidaa"; }
    @Override public String tag() { return "Hisense VIDAA"; }
    @Override public String label() { return "Hisense · VIDAA"; }
    @Override public int[] ports() { return new int[]{NetTvProto.VIDAA_PORT}; }
    /** Some Hisense sets answer as a MediaRenderer; :36669 fingerprint is in identify/probe. */
    @Override public String[] targets() { return new String[]{WebOsProto.ST_RENDERER}; }

    @Override public String askText() { return ""; }
    @Override public boolean allowed(String h) { return handles(h); }
    @Override public boolean linked(String h) { return h != null && h.equals(host) && up; }
    @Override public long pingMs(String h, int timeoutMs) { return Tailnet.connectMs(h, NetTvProto.VIDAA_PORT, timeoutMs); }
    @Override public int volume(String h) { return linked(h) ? vol : -1; }
    @Override public boolean takesText() { return false; }
    @Override public void text(String h, String s) { say(L.t("Этот ТВ не принимает текст")); }
    @Override public void launch(String h, String link) { say(L.t("Этот ТВ не открывает ссылки")); }
    @Override public void play(String h, String url, String title, String mime) throws Exception {
        throw new IOException(L.t("Этот ТВ не принимает файлы"));
    }
    @Override public void wake(String h) { say(L.t("Этот ТВ не включается по сети")); }
    /** Its only power key is a toggle, and it has no word for on or off. */
    @Override public void powerOff(String h, java.util.function.IntConsumer done) { done.accept(OFF_UNSURE); }
    @Override public void forget(String h) {
        if (h != null && h.equals(host)) disconnect();
        try { prefs.edit().putString("tvs", TvBook.without(prefs.getString("tvs", "[]"), h)).apply(); } catch (Exception ignored) {}
    }
    @Override public void disconnect() { up = false; vol = -1; }
    @Override public Map<String, String> ids() { return TvBook.ids(prefs.getString("tvs", "[]"), "mac"); }

    private void say(String message) { l.onLink(this, "info", message); }

    private boolean certsOk() {
        String c = prefs.getString("vidaa_cert", ""), k = prefs.getString("vidaa_key", "");
        return c != null && k != null && new File(c).isFile() && new File(k).isFile();
    }

    /** User-supplied PEM paths (no vendor certs in the app). */
    void setCerts(String certPath, String keyPath) {
        prefs.edit().putString("vidaa_cert", certPath == null ? "" : certPath)
                .putString("vidaa_key", keyPath == null ? "" : keyPath).apply();
    }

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

    private boolean androidTv(String h) { return Tailnet.talksBackMs(h, 6466, 500) >= 0; }

    private JSONObject identify(String h) throws Exception {
        if (androidTv(h)) return null;
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(h, NetTvProto.VIDAA_PORT), 1500);
        }
        return new JSONObject().put("name", "Hisense VIDAA TV").put("model", "Hisense VIDAA").put("host", h);
    }

    @Override public Runnable probe(String h) {
        try {
            JSONObject i = identify(h);
            if (i == null) return null;
            return () -> {
                try { prefs.edit().putString("tvs", TvBook.put(prefs.getString("tvs", "[]"), i, "mac", "name", "model")).apply(); } catch (Exception ignored) {}
                claim.accept(h);
            };
        } catch (Exception e) {
            return null;
        }
    }

    @Override public boolean answered(String h, String reply) {
        Runnable r = probe(h);
        if (r == null) return false;
        r.run();
        return true;
    }

    @Override public void connect(String h) {
        if (h == null) return;
        io.execute(() -> {
            if (h.equals(host) && up) return;
            if (!certsOk()) {
                host = h;
                up = false;
                l.onLink(this, "denied", L.t("Для VIDAA укажите пути к своему клиентскому сертификату и ключу (FlingPort не поставляет сертификаты приложения)."));
                return;
            }
            try {
                JSONObject i = identify(h);
                if (i == null) throw new IOException("not VIDAA");
                prefs.edit().putString("tvs", TvBook.put(prefs.getString("tvs", "[]"), i.put("host", h), "mac", "name", "model")).apply();
                clientId = NetTvProto.vidaaClientId(i.optString("mac"));
                host = h;
                up = true;
                l.onLink(this, "ready", "");
            } catch (Exception e) {
                host = h;
                up = false;
                failedHost = h;
                failedAt = SystemClock.elapsedRealtime();
                l.onLink(this, "offline", L.t("ТВ не отвечает — он выключен или в другой сети."));
            }
        });
    }

    @Override public boolean hasKey(int code) { return NetTvProto.vidaaKey(code) != null; }
    @Override public void key(String h, int code) {
        String name = NetTvProto.vidaaKey(code);
        if (name == null) { say(L.t("На этом ТВ нет такой кнопки")); return; }
        if (!certsOk()) {
            say(L.t("Для VIDAA укажите пути к своему клиентскому сертификату и ключу (FlingPort не поставляет сертификаты приложения)."));
            return;
        }
        // MQTT session publish is deferred until a client is wired; topics/payloads are ready in NetTvProto.
        io.execute(() -> {
            if (!h.equals(host) || !up) return;
            String topic = NetTvProto.vidaaTvTopic(clientId, "remote_service", "sendkey");
            String body = NetTvProto.vidaaKeyBody(name);
            Diag.log("vidaa", "would publish " + topic + " " + body);
            // keep ready: protocol surface is present; live MQTT lands when certs + broker path are validated
        });
    }
}
