// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.Predicate;

/** One widget's calls: each is checked here, not in its page. Which widget it is comes from the
 *  object its message port belongs to; nothing in a message can change that.
 *  Plain Java: test/WidgetCheck.java. Messages:
 *    page → here  {"i":7,"m":"key","a":{"key":"HOME"}}  {"pong":3,"frames":0}
 *    here → page  {"i":7,"v":…}  {"i":7,"e":"permission"}  {"ev":"state","v":…}  {"ping":3}
 *  Errors: permission, rate, args, offline, quota, storage, unavailable, unknown; a provider has its own. */
final class WidgetApi {
    static final int MAX_MESSAGE = 100_000, FLOOD = 300;

    /** Answer once, from any thread. */
    interface Reply {
        void ok(Object value);
        void fail(String code);
    }

    /** What the panel does for a widget; called on the widgets' thread. */
    interface Host {
        void key(int code, Reply r);
        void volume(int level, Reply r);
        void launch(String url, Reply r);
        /** The content's height in dp, 40..400. */
        void resize(int height);
        /** Its page was not let through to this public host. */
        void blocked(String host);
    }

    interface Out { void send(String json); }

    // ------------------------------------------------------------ extra parts (climate)

    private static final Map<String, WidgetProvider> PROVIDERS = new ConcurrentHashMap<>();

    /** What climate.* answers until a real provider is registered. */
    private static final WidgetProvider NO_CLIMATE = new WidgetProvider() {
        @Override public String name() { return "climate"; }
        @Override public String permission(String m) {
            return m.equals("get") || m.equals("setup") ? "climate" : m.equals("set") ? "climate.set" : null;
        }
        @Override public void call(String m, Map<String, Object> args, Predicate<String> may, Reply r) {
            if (m.equals("get")) r.ok(value(may)); else r.fail("unavailable");
        }
        @Override public Object value(Predicate<String> may) {
            Map<String, Object> v = new LinkedHashMap<>();
            v.put("configured", false);
            v.put("sources", Collections.emptyList());
            return v;
        }
        @Override public void open(Runnable changed) {}
        @Override public void close() {}
    };

    static { PROVIDERS.put(NO_CLIMATE.name(), NO_CLIMATE); }

    /** In place of the one with the same name. Before the panel is first shown. */
    static void register(WidgetProvider p) { PROVIDERS.put(p.name(), p); }

    /** Nothing when another one has taken its place already. */
    static void unregister(WidgetProvider p) {
        if (p.name().equals(NO_CLIMATE.name())) PROVIDERS.replace(p.name(), p, NO_CLIMATE); else PROVIDERS.remove(p.name(), p);
    }

    static Collection<WidgetProvider> providers() { return PROVIDERS.values(); }

    // ------------------------------------------------------------ one widget

    private final Set<String> granted;
    private final WidgetStore.Data data;
    private final String boot;
    private final Host host;
    private final Out out;
    private final WidgetRules.Limit all = new WidgetRules.Limit(FLOOD, 1000), keys = new WidgetRules.Limit(20, 1000),
            volume = new WidgetRules.Limit(20, 1000), launch = new WidgetRules.Limit(2, 2000), writes = new WidgetRules.Limit(10, 1000),
            size = new WidgetRules.Limit(20, 1000), extra = new WidgetRules.Limit(10, 1000), setup = new WidgetRules.Limit(1, 3000);
    private final Set<String> blocked = new HashSet<>();
    private volatile String state = "null";
    private volatile long pong = -1;

    /** granted: what the person approved, and the module asks for. boot: json of boot(). */
    WidgetApi(Collection<String> granted, WidgetStore.Data data, String boot, Host host, Out out) {
        this.granted = Collections.unmodifiableSet(new HashSet<>(granted));
        this.data = data;
        this.boot = boot;
        this.host = host;
        this.out = out;
    }

    boolean may(String permission) { return granted.contains(permission); }
    long pong() { return pong; }

    /** The panel's state (json of state()); told to the page when it changed. */
    void state(String json) {
        if (json.equals(state)) return;
        state = json;
        if (may("state")) out.send("{\"ev\":\"state\",\"v\":" + json + "}");
    }

    /** Told to every widget: the look (json of look()), the panel shown or hidden. */
    void look(String json) { out.send("{\"ev\":\"theme\",\"v\":" + json + "}"); }
    void visible(boolean on) { out.send("{\"ev\":\"visible\",\"v\":{\"visible\":" + on + "}}"); }

    /** A provider's event, for those that may read it, with what this widget may know. The widgets' thread. */
    void event(WidgetProvider p) {
        if (may(p.name())) out.send("{\"ev\":" + json(p.name()) + ",\"v\":" + json(WidgetRules.scrubAll(p.value(this::may))) + "}");
    }

    private static String json(Object o) { return WebOsProto.Json.str(o); }

    /** One message from the page. False: it has to be stopped (a flood, a frame). */
    boolean message(String text, long now) {
        if (!all.take(now)) return false;
        if (text == null || text.length() > MAX_MESSAGE) return true;
        Object o = WebOsProto.Json.parse(text);
        if (!(o instanceof Map)) return true;
        Map<String, Object> m = WebOsProto.Json.obj(o);
        if (m.get("pong") instanceof Long) {
            pong = (Long) m.get("pong");
            return Long.valueOf(0).equals(m.get("frames"));            // bridge.js lets none be made: one means a way around it
        }
        if (!(m.get("i") instanceof Long)) return true;
        final long i = (Long) m.get("i");
        final AtomicBoolean done = new AtomicBoolean();
        Reply r = new Reply() {
            @Override public void ok(Object v) { if (done.compareAndSet(false, true)) out.send("{\"i\":" + i + ",\"v\":" + json(v) + "}"); }
            @Override public void fail(String code) {
                if (done.compareAndSet(false, true)) out.send("{\"i\":" + i + ",\"e\":" + json(WidgetRules.scrub(String.valueOf(code))) + "}");
            }
        };
        try {
            call(m.get("m") instanceof String ? (String) m.get("m") : "", WebOsProto.Json.obj(m.get("a")), r, i, now);
        } catch (RuntimeException e) {
            r.fail("unknown");
        }
        return true;
    }

    private void call(String method, Map<String, Object> a, Reply r, long i, long now) {
        switch (method) {
            case "boot":
                out.send("{\"i\":" + i + ",\"v\":" + boot + "}");
                return;
            case "resize": {
                double v = number(a.get("height"));
                if (!(v >= 0)) { r.fail("args"); return; }
                if (!size.take(now)) { r.fail("rate"); return; }
                host.resize((int) Math.ceil(Math.max(40, Math.min(400, v))));
                r.ok(null);
                return;
            }
            case "blocked": {                              // any module can say this: only ever a suggestion
                Object h = a.get("host");
                if (!(h instanceof String) || !WidgetRules.publicName((String) h)) { r.fail("args"); return; }
                if (blocked.size() < 8 && blocked.add((String) h)) host.blocked((String) h);
                r.ok(null);
                return;
            }
            case "state":
                if (!may("state")) r.fail("permission");
                else out.send("{\"i\":" + i + ",\"v\":" + state + "}");
                return;
            case "key": {
                if (!may("keys")) { r.fail("permission"); return; }
                int code = WidgetRules.keyCode(a.get("key"));
                if (code < 0) r.fail("args");
                else if (!keys.take(now)) r.fail("rate");
                else host.key(code, r);
                return;
            }
            case "volume": {
                if (!may("volume")) { r.fail("permission"); return; }
                double v = number(a.get("level"));
                if (!(v >= 0 && v <= 100)) r.fail("args");
                else if (!volume.take(now)) r.fail("rate");
                else host.volume((int) Math.round(v), r);
                return;
            }
            case "launch": {
                if (!may("launch")) { r.fail("permission"); return; }
                java.net.URI u = a.get("url") instanceof String ? WidgetRules.link((String) a.get("url")) : null;
                if (u == null) r.fail("args");
                else if (!launch.take(now)) r.fail("rate");
                else host.launch(u.toString(), r);
                return;
            }
            case "store.get":
                if (!(a.get("key") instanceof String)) r.fail("args");
                else r.ok(data.get((String) a.get("key")));
                return;
            case "store.set": {
                Object k = a.get("key");
                if (!(k instanceof String) || ((String) k).length() > 256) { r.fail("args"); return; }
                if (!writes.take(now)) { r.fail("rate"); return; }
                String e = data.set((String) k, a.get("value"));
                if (e == null) r.ok(null); else r.fail(e);
                return;
            }
            default:
        }
        int dot = method.indexOf('.');
        WidgetProvider p = dot > 0 ? PROVIDERS.get(method.substring(0, dot)) : null;
        String name = method.substring(dot + 1), need = p == null ? null : p.permission(name);
        if (need == null) { r.fail("unknown"); return; }
        if (!may(need)) { r.fail("permission"); return; }
        if (!extra.take(now) || name.equals("setup") && !setup.take(now)) { r.fail("rate"); return; }
        p.call(name, a, this::may, new Reply() {
            @Override public void ok(Object v) { r.ok(WidgetRules.scrubAll(v)); }
            @Override public void fail(String code) { r.fail(code); }
        });
    }

    private static double number(Object o) { return o instanceof Number ? ((Number) o).doubleValue() : -1; }

    // ------------------------------------------------------------ what the page is told

    private static Map<String, Object> theme(boolean dark, int accent) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("dark", dark);
        m.put("accent", String.format(java.util.Locale.ROOT, "#%06x", accent & 0xffffff));
        return m;
    }

    static String boot(String module, Map<String, Object> config, int height, String lang, boolean dark, int accent, boolean motion) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("module", module);
        m.put("config", config);
        m.put("lang", lang);
        m.put("theme", theme(dark, accent));
        m.put("motion", motion);
        m.put("height", height);
        return json(m);
    }

    static String look(String lang, boolean dark, int accent, boolean motion) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("theme", theme(dark, accent));
        m.put("motion", motion);
        m.put("lang", lang);
        return json(m);
    }

    /** What state() gives. A TV named by its address is just `tv`. */
    static String state(String name, String tv, boolean online, String app, String title, boolean playing, int volume,
                        String lang, boolean dark, int accent, boolean motion) {
        Map<String, Object> t = new LinkedHashMap<>(), m = new LinkedHashMap<>();
        t.put("name", name == null ? null : name.equals(WidgetRules.scrub(name)) ? name : tv);
        t.put("online", online);
        m.put("tv", t);
        m.put("app", WidgetRules.scrub(app));
        m.put("title", WidgetRules.scrub(title));
        m.put("playing", playing);
        m.put("volume", volume < 0 || volume > 100 ? null : volume);
        m.put("lang", lang);
        m.put("theme", theme(dark, accent));
        m.put("motion", motion);
        return json(m);
    }
}
