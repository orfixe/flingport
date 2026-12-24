// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package org.json;

import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;

/** JVM-only: the part of Android's org.json the checked classes use, over the app's own reader. */
public class JSONObject {
    final Map<String, Object> m;

    public JSONObject() { m = new LinkedHashMap<>(); }
    JSONObject(Map<String, Object> m) { this.m = m; }
    public JSONObject(String s) throws JSONException {
        if (s.contains("[".repeat(100_000))) throw new StackOverflowError();        // Android's reader sets no limit
        Object o = app.fling.JsonText.parse(s);
        if (!(o instanceof Map)) throw new JSONException("not an object");
        m = cast(o);
    }

    @SuppressWarnings("unchecked") static Map<String, Object> cast(Object o) { return (Map<String, Object>) o; }
    static Object wrap(Object o) {
        return o instanceof Map ? new JSONObject(cast(o)) : o instanceof java.util.List ? new JSONArray((java.util.List<?>) o) : o;
    }

    public JSONObject put(String k, Object v) throws JSONException { m.put(k, v); return this; }
    public Object get(String k) throws JSONException {
        Object v = wrap(m.get(k));
        if (v == null) throw new JSONException("no " + k);
        return v;
    }
    public Object opt(String k) { return wrap(m.get(k)); }
    public int length() { return m.size(); }
    public Object remove(String k) { return m.remove(k); }
    public boolean has(String k) { return m.containsKey(k); }
    public boolean isNull(String k) { return m.get(k) == null; }
    public Iterator<String> keys() { return m.keySet().iterator(); }
    public String getString(String k) throws JSONException { return String.valueOf(get(k)); }
    public String optString(String k) { return optString(k, ""); }
    public String optString(String k, String d) { Object v = m.get(k); return v == null ? d : String.valueOf(v); }
    public boolean optBoolean(String k, boolean d) { Object v = m.get(k); return v instanceof Boolean ? (Boolean) v : d; }
    public double optDouble(String k, double d) { Object v = m.get(k); return v instanceof Number ? ((Number) v).doubleValue() : d; }
    public long optLong(String k, long d) { Object v = m.get(k); return v instanceof Number ? ((Number) v).longValue() : d; }
    public int optInt(String k) { Object v = m.get(k); return v instanceof Number ? ((Number) v).intValue() : 0; }
    public JSONObject optJSONObject(String k) { Object v = wrap(m.get(k)); return v instanceof JSONObject ? (JSONObject) v : null; }
    public JSONArray getJSONArray(String k) { return optJSONArray(k); }
    public JSONArray optJSONArray(String k) { Object v = wrap(m.get(k)); return v instanceof JSONArray ? (JSONArray) v : null; }

    static String text(Object v) {
        return v instanceof String ? "\"" + ((String) v).replace("\\", "\\\\").replace("\"", "\\\"") + "\"" : String.valueOf(v);
    }
    @Override public String toString() {
        StringBuilder b = new StringBuilder("{");
        for (Map.Entry<String, Object> e : m.entrySet())
            b.append(b.length() > 1 ? "," : "").append(text(e.getKey())).append(':').append(text(wrap(e.getValue())));
        return b.append('}').toString();
    }
}
