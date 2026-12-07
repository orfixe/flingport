// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Lists kept in the settings as JSON arrays of objects. An entry that can't be read is left out;
 *  the ones after it stay (the next save would write the list without them). */
final class Saved {
    private Saved() {}

    /** The entries that are objects with a text in every one of `need`; null: not a list at all. */
    static List<JSONObject> list(String raw, String... need) {
        JSONArray a;
        try { a = new JSONArray(raw); } catch (Exception e) { return null; }
        List<JSONObject> out = new ArrayList<>();
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            boolean ok = o != null;
            for (String k : need) ok = ok && !o.optString(k).isEmpty();
            if (ok) out.add(o);
        }
        return out;
    }
}
