// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package org.json;

import java.util.ArrayList;
import java.util.List;

/** JVM-only: see JSONObject. */
public class JSONArray {
    private final List<Object> a = new ArrayList<>();

    public JSONArray() {}
    public JSONArray(java.util.Collection<?> l) { a.addAll(l); }
    public JSONArray(String s) throws JSONException {
        Object o = app.fling.JsonText.parse(s);
        if (!(o instanceof List)) throw new JSONException("not an array");
        a.addAll((List<?>) o);
    }

    public int length() { return a.size(); }
    public String getString(int i) { return optString(i); }
    public JSONArray getJSONArray(int i) throws JSONException { JSONArray v = optJSONArray(i); if (v == null) throw new JSONException("no " + i); return v; }
    public JSONObject getJSONObject(int i) { return optJSONObject(i); }
    public String optString(int i) { Object v = i < a.size() ? a.get(i) : null; return v == null ? "" : String.valueOf(v); }
    public JSONArray optJSONArray(int i) {
        Object v = i < a.size() ? JSONObject.wrap(a.get(i)) : null;
        return v instanceof JSONArray ? (JSONArray) v : null;
    }
    public JSONArray put(Object v) { a.add(v); return this; }
    public JSONObject optJSONObject(int i) {
        Object v = i < a.size() ? JSONObject.wrap(a.get(i)) : null;
        return v instanceof JSONObject ? (JSONObject) v : null;
    }
    @Override public String toString() {
        StringBuilder b = new StringBuilder("[");
        for (Object v : a) b.append(b.length() > 1 ? "," : "").append(JSONObject.text(JSONObject.wrap(v)));
        return b.append(']').toString();
    }
}
