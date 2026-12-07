// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/** The app's one ClimateHub, with its settings in prefs "climate" (private to the app, never backed
 *  up: see data_extraction_rules.xml), as the Samsung tokens are kept in prefs "samsung". */
final class Climate {
    private Climate() {}

    private static ClimateHub hub;
    private static final List<Runnable> LISTENERS = new CopyOnWriteArrayList<>();

    static synchronized ClimateHub hub(Context ctx) {
        if (hub == null) {
            Prefs p = new Prefs(ctx.getApplicationContext().getSharedPreferences("climate", Context.MODE_PRIVATE));
            hub = new ClimateHub(new ClimateHub.Settings(p, p), () -> { for (Runnable r : LISTENERS) r.run(); });
        }
        return hub;
    }

    /** `r` runs on a worker thread after every new reading; ask hub().snapshot() for the data. */
    static void listen(Runnable r) { LISTENERS.add(r); }
    static void unlisten(Runnable r) { LISTENERS.remove(r); }

    /** Another ClimateHub.Secrets (the key vault) can take this one's place in hub(). */
    private static final class Prefs implements ClimateHub.Secrets, ClimateHub.Store {
        private final SharedPreferences p;
        Prefs(SharedPreferences p) { this.p = p; }
        @Override public String get(String name) { return p.getString(name, null); }
        @Override public void set(String name, String value) { p.edit().putString(name, value).apply(); }
        @Override public void delete(String name) { p.edit().remove(name).apply(); }
        @Override public String load() { return p.getString("conf", ""); }
        @Override public void save(String json) { p.edit().putString("conf", json).apply(); }
    }
}
