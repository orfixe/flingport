// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.content;

import java.util.Map;

/** JVM-only: what the checked classes use of it. */
public interface SharedPreferences {
    boolean getBoolean(String k, boolean d);
    String getString(String k, String d);
    long getLong(String k, long d);
    Map<String, ?> getAll();
    Editor edit();

    interface Editor {
        Editor putBoolean(String k, boolean v);
        Editor putString(String k, String v);
        Editor putLong(String k, long v);
        Editor remove(String k);
        void apply();
        boolean commit();
    }
}
