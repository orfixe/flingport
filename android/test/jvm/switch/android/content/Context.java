// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.content;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/** JVM-only: one set of preferences in memory. */
public class Context {
    public static final int MODE_PRIVATE = 0;
    public final Map<String, Object> saved = new ConcurrentHashMap<>();

    /** A folder of the check's own (the ADB key goes there). */
    public java.io.File files;
    public java.io.File getFilesDir() { return files; }
    public Context getApplicationContext() { return this; }

    public Object getContentResolver() { return null; }

    public SharedPreferences getSharedPreferences(String name, int mode) {
        return new SharedPreferences() {
            public boolean getBoolean(String k, boolean d) { Object v = saved.get(k); return v == null ? d : (Boolean) v; }
            public String getString(String k, String d) { Object v = saved.get(k); return v == null ? d : (String) v; }
            public long getLong(String k, long d) { Object v = saved.get(k); return v == null ? d : (Long) v; }
            public Map<String, ?> getAll() { return saved; }
            public Editor edit() {
                return new Editor() {
                    public Editor putBoolean(String k, boolean v) { saved.put(k, v); return this; }
                    public Editor putString(String k, String v) { if (v == null) saved.remove(k); else saved.put(k, v); return this; }
                    public Editor putLong(String k, long v) { saved.put(k, v); return this; }
                    public Editor remove(String k) { saved.remove(k); return this; }
                    public void apply() {}
                    public boolean commit() { return true; }
                };
            }
        };
    }
}
