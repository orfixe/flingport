// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.SynchronousQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.function.Predicate;

/** flingport.climate for the widgets, on the app's one ClimateHub. The same calls and error codes as on
 *  the PC (fling_widgets.Api._climate). Plain Java: test/ClimateCheck.java. */
final class WidgetClimate implements WidgetProvider {
    /** Climate, and the screen the panel is on. */
    interface App {
        ClimateHub hub();
        void listen(Runnable r);
        void unlisten(Runnable r);
        /** Open the form (ClimateActivity). From any thread. */
        void setup(WidgetApi.Reply r);
    }

    private static final String[] CHANGE = {"target", "low", "high", "mode"};
    // the hub's get() and set() wait for the network. A newer set() ends the wait of an older one, so they
    // need threads of their own, and readings must never take those.
    private static final ThreadPoolExecutor READS = pool(3), WRITES = pool(8);

    private final App app;
    private Runnable changed;

    WidgetClimate(App app) { this.app = app; }

    private static ThreadPoolExecutor pool(int most) {
        return new ThreadPoolExecutor(0, most, 20, TimeUnit.SECONDS, new SynchronousQueue<>(), r -> {
            Thread t = new Thread(r, "widget-climate");
            t.setDaemon(true);
            return t;
        });
    }

    @Override public String name() { return "climate"; }

    @Override public String permission(String m) {
        return m.equals("get") || m.equals("setup") ? "climate" : m.equals("set") ? "climate.set" : null;
    }

    @Override public Object value(Predicate<String> may) { return app.hub().snapshot(may.test("climate.set")); }

    @Override public void call(String method, Map<String, Object> a, Predicate<String> may, WidgetApi.Reply r) {
        if (method.equals("setup")) { app.setup(r); return; }
        if (method.equals("get")) {
            try { READS.execute(() -> answer(r, () -> app.hub().get(may.test("climate.set")))); }
            catch (RejectedExecutionException e) { r.ok(value(may)); }        // others are reading already: what is known now
            return;
        }
        Map<String, Object> change = new LinkedHashMap<>();
        for (String k : CHANGE) if (a.get(k) != null) change.put(k, a.get(k));
        if (!(a.get("id") instanceof String) || !shape(change)) { r.fail("bad"); return; }
        try { WRITES.execute(() -> answer(r, () -> app.hub().set((String) a.get("id"), change))); }
        catch (RejectedExecutionException e) { r.fail("rate"); }
    }

    /** {target} | {low, high} | {mode}; ClimateProto.checkChange compares it with the thermostat. */
    private static boolean shape(Map<String, Object> c) {
        if (c.size() == 1 && c.get("mode") instanceof String) return true;
        boolean keys = c.size() == 1 && c.containsKey("target") || c.size() == 2 && c.containsKey("low") && c.containsKey("high");
        for (Object v : c.values()) keys &= v instanceof Number && Double.isFinite(((Number) v).doubleValue());
        return keys;
    }

    private interface Work { Object run() throws ClimateProto.Failure; }

    private static void answer(WidgetApi.Reply r, Work w) {
        try { r.ok(w.run()); }
        catch (ClimateProto.Failure e) { r.fail(e.code); }
        catch (RuntimeException e) { r.fail("failed"); }
    }

    @Override public void open(Runnable r) {
        changed = r;
        app.listen(r);
        app.hub().opened();
        r.run();                                                     // what changed while nobody listened (the form)
    }

    @Override public void close() {
        if (changed != null) app.unlisten(changed);
        changed = null;
        app.hub().closed();
    }
}
