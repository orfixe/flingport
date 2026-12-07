// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Room temperature and the thermostat for the widgets: the provider behind flingport.climate.
 *
 *  get() and set() block (the network, and set() its turn): call them from a worker thread.
 *  snapshot(), opened(), closed() and reload() never wait for the network and may be called from any
 *  thread. `changed` runs on a worker thread after every new reading; ask snapshot() for the data.
 *  No address, token or entity id leaves this class. The same behaviour as desktop/fling_climate.py. */
final class ClimateHub {
    /** Where the address and the token are kept: prefs now, the key vault later. get() gives null when
     *  there is nothing and throws when there is something it can't read. */
    interface Secrets {
        String get(String name) throws IOException;
        void set(String name, String value) throws IOException;
        void delete(String name) throws IOException;
    }

    /** The chosen entities, as one JSON text ("" none). */
    interface Store {
        String load();
        void save(String json);
    }

    // ------------------------------------------------------------ settings

    static final String SECRET = "climate_token";                  // {"url", "token"}: a token stays with its address

    static final class Settings {
        private final Store store;
        private final Secrets secrets;
        Settings(Store store, Secrets secrets) { this.store = store; this.secrets = secrets; }

        /** {address, token}; null when not set up; Failure("locked") when it can't be read. */
        String[] login() throws ClimateProto.Failure {
            String raw;
            try { raw = secrets.get(SECRET); } catch (IOException | RuntimeException e) { throw new ClimateProto.Failure("locked"); }
            if (raw == null || raw.isEmpty()) return null;
            Map<String, Object> m = WebOsProto.Json.obj(WebOsProto.Json.parse(raw));
            String url = WebOsProto.Json.str(m, "url"), token = WebOsProto.Json.str(m, "token");
            if (url.isEmpty() || token.isEmpty()) throw new ClimateProto.Failure("locked");
            return new String[]{url, token};
        }

        private Map<String, Object> conf() { return WebOsProto.Json.obj(WebOsProto.Json.parse(store.load())); }

        List<HomeAssistant.Choice> thermostats() {
            List<HomeAssistant.Choice> out = new ArrayList<>();
            Object l = conf().get("thermostats");
            if (l instanceof List) for (Object o : (List<?>) l) {
                Map<String, Object> t = WebOsProto.Json.obj(o);
                String e = WebOsProto.Json.str(t, "entity");
                if (ClimateProto.isEntity(e)) out.add(new HomeAssistant.Choice(e, WebOsProto.Json.str(t, "name")));
            }
            return out;
        }

        /** `key`: "temperature" or "humidity"; "" when no separate sensor is chosen. */
        String sensor(String key) {
            String e = WebOsProto.Json.str(conf(), key);
            return ClimateProto.isEntity(e) ? e : "";
        }

        void save(String url, String token, List<HomeAssistant.Choice> thermostats, String temperature, String humidity) throws ClimateProto.Failure {
            Map<String, Object> login = WebOsProto.map("url", ClimateProto.cleanUrl(url), "token", ClimateProto.cleanToken(token));
            try { secrets.set(SECRET, WebOsProto.Json.str(login)); } catch (IOException | RuntimeException e) { throw new ClimateProto.Failure("locked"); }
            List<Object> l = new ArrayList<>();
            for (HomeAssistant.Choice c : thermostats) l.add(WebOsProto.map("entity", c.entity, "name", c.name));
            store.save(WebOsProto.Json.str(WebOsProto.map("thermostats", l, "temperature", temperature, "humidity", humidity)));
        }

        void forget() throws ClimateProto.Failure {
            try { secrets.delete(SECRET); } catch (IOException | RuntimeException e) { throw new ClimateProto.Failure("locked"); }
            store.save("");
        }

        /** The configured Home Assistant, or null: nothing is set up or nothing is chosen. */
        HomeAssistant client() throws ClimateProto.Failure {
            String[] login = login();
            List<HomeAssistant.Choice> t = thermostats();
            String temp = sensor("temperature"), hum = sensor("humidity");
            if (login == null || t.isEmpty() && temp.isEmpty() && hum.isEmpty()) return null;
            return new HomeAssistant(login[0], login[1], t, temp, hum);
        }
    }

    // ------------------------------------------------------------ the hub

    /** ms; not final for the checks. */
    volatile long refreshMs = 60_000, retryMs = 5_000, setGapMs = 1_000, expectMs = 20_000;

    final Settings settings;
    private final Runnable changed;
    private final Object lock = new Object();                      // guards everything below
    private final Object reading = new Object();                   // one reading at a time
    private int gen, writes;                                       // settings version; changes sent
    private boolean loaded, failed, halted, sending;
    private HomeAssistant client;
    private String broken;                                         // why there is no client although it is set up
    private List<Map<String, Object>> sources = new ArrayList<>();
    private Long tried;                                            // when the last reading ended
    private long nextSend = Long.MIN_VALUE;
    private final Map<String, Long> expectUntil = new HashMap<>();
    private final Map<String, Map<String, Object>> expect = new HashMap<>();
    private final Map<String, Integer> turns = new HashMap<>();
    private Thread poller;

    ClimateHub(Settings settings, Runnable changed) {
        this.settings = settings;
        this.changed = changed == null ? () -> {} : changed;
    }

    private static long now() { return System.nanoTime() / 1_000_000; }

    /** The panel is on the screen: read now and every minute until closed(). */
    void opened() {
        synchronized (lock) {
            if (poller != null) return;
            poller = new Thread(this::poll, "climate");
            poller.setDaemon(true);
            poller.start();
        }
    }

    void closed() {
        synchronized (lock) {
            poller = null;
            lock.notifyAll();
        }
    }

    private void poll() {
        Thread me = Thread.currentThread();
        while (true) {
            synchronized (lock) { if (poller != me) return; }
            refresh(retryMs);
            synchronized (lock) {
                long end = now() + refreshMs;
                while (poller == me && now() < end) {
                    try { lock.wait(Math.max(1, end - now())); } catch (InterruptedException e) { return; }
                }
            }
        }
    }

    /** The settings have changed: forget the readings and, with the panel open, read again. */
    void reload() {
        boolean open;
        synchronized (lock) {
            gen++;
            loaded = failed = halted = false;
            client = null;
            broken = null;
            tried = null;
            sources = new ArrayList<>();
            expect.clear();
            open = poller != null;
            lock.notifyAll();
        }
        Thread t = new Thread(() -> { if (!open || !refresh(0)) changed.run(); }, "climate");
        t.setDaemon(true);
        t.start();
    }

    /** flingport.climate.get(). Reads only when the panel is open and the last reading is old.
     *  `allowSet`: the widget has the climate.set permission (otherwise canSet is false). */
    Map<String, Object> get(boolean allowSet) {
        boolean open;
        long wait;
        synchronized (lock) {
            open = poller != null;
            wait = failed ? retryMs : refreshMs;
        }
        if (open) refresh(wait);
        return snapshot(allowSet);
    }

    /** The same object without touching the network. WebOsProto.Json.str() makes it JSON. */
    Map<String, Object> snapshot(boolean allowSet) {
        synchronized (lock) {
            load();
            List<Object> out = new ArrayList<>();
            for (Map<String, Object> s : sources) out.add(shown(s, allowSet));
            return WebOsProto.map("configured", client != null || broken != null, "sources", out);
        }
    }

    /** flingport.climate.set(); the caller has checked the climate.set permission. Returns the new
     *  source object. At most one change a second goes out; a change overtaken by a newer one of the
     *  same kind is not sent and returns the source as it is. */
    Map<String, Object> set(String id, Map<String, Object> change) throws ClimateProto.Failure {
        int g;
        HomeAssistant ha;
        boolean known;
        synchronized (lock) {
            load();
            g = gen;
            ha = client;
            Map<String, Object> s = find(id);
            if (ha == null || s == null) throw new ClimateProto.Failure(broken == null ? "missing" : broken);
            known = s.get("readAt") != null;
        }
        if (!known) refresh(retryMs);
        Map<String, Object> want;
        synchronized (lock) {
            if (g != gen || find(id) == null) throw new ClimateProto.Failure("missing");
            ClimateProto.checkChange(find(id), change);            // wrong ones don't wait for a turn
            String kind = id + (change.containsKey("mode") ? "|mode" : "|temp");
            int turn = turns.merge(kind, 1, Integer::sum);
            lock.notifyAll();                                      // an older one of this kind gives up now
            while (g == gen && turns.get(kind) == turn && (sending || now() < nextSend)) {
                try { lock.wait(sending ? 0 : Math.max(1, nextSend - now())); }
                catch (InterruptedException e) { Thread.currentThread().interrupt(); throw new ClimateProto.Failure("refused"); }
            }
            Map<String, Object> s = find(id);
            if (g != gen || s == null) throw new ClimateProto.Failure("missing");
            if (turns.get(kind) != turn) return shown(s, true);
            if (halted) throw new ClimateProto.Failure(s.get("error") == null ? "auth" : (String) s.get("error"));
            want = ClimateProto.checkChange(s, change);            // the thermostat may have changed meanwhile
            sending = true;
        }
        try {
            ha.send(id, want);
            synchronized (lock) {
                writes++;
                if (!want.containsKey("mode") && g == gen) {
                    expect.put(id, want);
                    expectUntil.put(id, now() + expectMs);
                }
            }
        } catch (ClimateProto.Failure e) {
            if (halts(e.code)) { fail(g, e.code); changed.run(); }
            throw e;
        } finally {
            synchronized (lock) {
                sending = false;
                nextSend = now() + setGapMs;
                lock.notifyAll();
            }
        }
        refresh(0);
        if (want.containsKey("mode") && !reports(id, want.get("mode"))) {      // some report a new mode a moment later
            try { Thread.sleep(setGapMs); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            refresh(0);
        }
        synchronized (lock) {
            Map<String, Object> s = find(id);
            if (g != gen || s == null) throw new ClimateProto.Failure("missing");
            return shown(s, true);
        }
    }

    // ------------------------------------------------------------ inside

    /** Asking again with a refused token only gets the phone banned. */
    private static boolean halts(String code) { return code.equals("auth") || code.equals("blocked"); }

    private boolean reports(String id, Object mode) {
        synchronized (lock) {
            Map<String, Object> s = find(id);
            return s == null || mode.equals(s.get("mode"));
        }
    }

    private void load() {                                          // with lock
        if (loaded) return;
        loaded = true;
        try {
            client = settings.client();
            if (client != null) sources = client.blank();
        } catch (ClimateProto.Failure e) {
            broken = e.code;
            for (HomeAssistant.Choice t : settings.thermostats()) sources.add(ClimateProto.emptySource(ClimateProto.sourceId(t.entity), t.title(), e.code));
            if (sources.isEmpty()) sources.add(ClimateProto.emptySource("c0", "", e.code));
        }
    }

    private Map<String, Object> find(String id) {                  // with lock
        for (Map<String, Object> s : sources) if (s.get("id").equals(id)) return s;
        return null;
    }

    private Map<String, Object> shown(Map<String, Object> src, boolean allowSet) {     // with lock
        Map<String, Object> s = new LinkedHashMap<>(src);
        String id = (String) s.get("id");
        Map<String, Object> want = expect.get(id);
        if (want != null) {
            boolean same = true, can = true;
            for (Map.Entry<String, Object> w : want.entrySet()) {
                same &= w.getValue().equals(s.get(w.getKey()));
                can &= s.get(w.getKey()) != null;                  // null: the mode has changed since
            }
            if (same || now() > expectUntil.get(id)) expect.remove(id);
            else if (can) s.putAll(want);
        }
        s.put("canSet", allowSet && Boolean.TRUE.equals(s.get("canSet")) && s.get("error") == null);
        return s;
    }

    /** Read unless the last reading is younger than that, or the token was refused. True: `changed` ran. */
    private boolean refresh(long olderThan) {
        synchronized (reading) {
            HomeAssistant ha;
            int g, w;
            synchronized (lock) {
                load();
                ha = client;
                g = gen;
                w = writes;
                if (ha == null || halted) return false;
                if (olderThan > 0 && tried != null && now() - tried < olderThan) return false;
            }
            try {
                List<Map<String, Object>> fresh = ha.read(System.currentTimeMillis());
                synchronized (lock) {
                    if (g != gen || w != writes) return false;     // it began before a change went out
                    failed = false;
                    List<Map<String, Object>> merged = new ArrayList<>();
                    for (Map<String, Object> s : fresh) {
                        Map<String, Object> old = find((String) s.get("id"));
                        failed |= s.get("error") != null;
                        if ("unavailable".equals(s.get("error")) && old != null && old.get("readAt") != null) {
                            s = new LinkedHashMap<>(old);          // it keeps its last values, with their old readAt
                            s.put("error", "unavailable");
                        }
                        merged.add(s);
                    }
                    sources = merged;
                    tried = now();
                }
            } catch (ClimateProto.Failure e) {
                fail(g, e.code);
            } catch (RuntimeException e) {                         // a surprise in an answer must not end the polling
                fail(g, "not_ha");
            }
        }
        changed.run();
        return true;
    }

    private void fail(int g, String code) {
        synchronized (lock) {
            if (g != gen) return;
            tried = now();
            failed = true;
            halted = halts(code);
            List<Map<String, Object>> out = new ArrayList<>();
            for (Map<String, Object> s : sources) {
                s = new LinkedHashMap<>(s);
                s.put("error", code);
                out.add(s);
            }
            sources = out;
        }
    }
}
