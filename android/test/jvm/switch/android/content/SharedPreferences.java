// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.content;

import java.util.Map;

/** JVM-only: what Atv uses of it. */
public interface SharedPreferences {
    boolean getBoolean(String k, boolean d);
    Map<String, ?> getAll();
    Editor edit();

    interface Editor {
        Editor putBoolean(String k, boolean v);
        Editor remove(String k);
        void apply();
    }
}
