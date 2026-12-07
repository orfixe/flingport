// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.content.SharedPreferences;

import java.io.File;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/** The app's one ClimateHub: what to show is in prefs "climate", the address and the token are in
 *  files/climate.vault, encrypted with a key in Android Keystore (ClimateSecrets). */
final class Climate {
    private Climate() {}

    private static ClimateHub hub;
    private static final List<Runnable> LISTENERS = new CopyOnWriteArrayList<>();

    static synchronized ClimateHub hub(Context ctx) {
        if (hub == null) {
            Context app = ctx.getApplicationContext();
            Prefs p = new Prefs(app.getSharedPreferences("climate", Context.MODE_PRIVATE));
            ClimateSecrets s = new ClimateSecrets(new File(app.getFilesDir(), "climate.vault"), KeyVault.lock());
            hub = new ClimateHub(new ClimateHub.Settings(p, s), () -> { for (Runnable r : LISTENERS) r.run(); });
        }
        return hub;
    }

    /** `r` runs on a worker thread after every new reading; ask hub().snapshot() for the data. */
    static void listen(Runnable r) { LISTENERS.add(r); }
    static void unlisten(Runnable r) { LISTENERS.remove(r); }

    private static final class Prefs implements ClimateHub.Store {
        private final SharedPreferences p;
        Prefs(SharedPreferences p) { this.p = p; }
        @Override public String load() { return p.getString("conf", ""); }
        @Override public void save(String json) { p.edit().putString("conf", json).apply(); }
    }
}
