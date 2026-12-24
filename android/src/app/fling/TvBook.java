// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** The TVs a TV system has saved (prefs "tvs": [{name, host, mac or uuid, …}]) and what follows from
 *  them for the chosen TV. A TV is known by its MAC or uuid, never by its name or model: two TVs of one
 *  model are two TVs. No Android here but org.json: test/TvBookCheck.java checks it. */
final class TvBook {
    private TvBook() {}

    /** What a TV is known by, or null when this value tells nothing (empty, a placeholder many sets share). */
    static String id(String v) {
        if (v == null) return null;
        String s = v.trim().toLowerCase(Locale.ROOT).replaceFirst("^uuid:", "");
        String hex = s.replaceAll("[^0-9a-f]", "");
        if (hex.length() < 12 || hex.matches("0+|f+")) return null;
        return hex.length() == 12 && hex.startsWith("020000000000") ? null : s;
    }

    /** The list with `info` in it, in place of what was saved for its address or for the same TV (`key`:
     *  "mac" or "uuid") at another one. What `info` doesn't say in `keep` stays as it was. */
    static String put(String raw, JSONObject info, String key, String... keep) throws JSONException {
        JSONArray a = new JSONArray(raw), out = new JSONArray();
        String h = info.optString("host");
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o == null) continue;
            if (!o.optString("host").equals(h) && !same(o, info, key)) { out.put(o); continue; }
            for (String k : keep)
                if (info.optString(k).isEmpty() && !o.optString(k).isEmpty()) info.put(k, o.optString(k));
        }
        return out.put(info).toString();
    }

    /** The same TV: by `key` when both say it; when one doesn't, by a network card in common (a TV with a
     *  cable and Wi-Fi has two). Never by its name or model. */
    static boolean same(JSONObject a, JSONObject b, String key) {
        String x = id(a.optString(key)), y = id(b.optString(key));
        if (x != null && y != null) return x.equals(y);
        for (String k : new String[]{"mac", "mac2"}) {
            String m = id(a.optString(k));
            if (m != null && (m.equals(id(b.optString("mac"))) || m.equals(id(b.optString("mac2"))))) return true;
        }
        return false;
    }

    /** Address → new address of the TVs saved elsewhere now than in `before`. */
    static Map<String, String> moves(Map<String, String> before, Map<String, String> now) {
        Map<String, String> out = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : before.entrySet()) {
            String to = follow(e.getKey(), e.getValue(), now);
            if (to != null) out.put(e.getKey(), to);
        }
        return out;
    }

    /** The same moves one after another, safe when two TVs changed places: {from, to}, … */
    static List<String[]> steps(Map<String, String> moves) {
        List<String[]> out = new java.util.ArrayList<>(), last = new java.util.ArrayList<>();
        for (Map.Entry<String, String> m : moves.entrySet())
            if (moves.containsKey(m.getValue())) {                 // its new address is still another's old one
                out.add(new String[]{m.getKey(), "~" + m.getKey()});
                last.add(new String[]{"~" + m.getKey(), m.getValue()});
            } else last.add(new String[]{m.getKey(), m.getValue()});
        out.addAll(last);
        return out;
    }

    /** A card at `host` with this id is one more for a TV already listed (`listed`: address → id), unless it
     *  is the one chosen now. */
    static boolean twice(String host, String id, String chosen, Map<String, String> listed) {
        return id != null && !host.equals(chosen) && !listed.containsKey(host) && listed.containsValue(id);
    }

    /** The list without the TV at this address. */
    static String without(String raw, String host) throws JSONException {
        JSONArray a = new JSONArray(raw), out = new JSONArray();
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o != null && !o.optString("host").equals(host)) out.put(o);
        }
        return out.toString();
    }

    /** Address → id of every saved TV that has one. */
    static Map<String, String> ids(String raw, String key) {
        Map<String, String> out = new LinkedHashMap<>();
        List<JSONObject> l = Saved.list(raw, "host");
        if (l != null) for (JSONObject o : l) {
            String id = id(o.optString(key));
            if (id != null) out.put(o.optString("host"), id);
        }
        return out;
    }

    /** Where the same TV is saved, when that is another address than `host`; null: nowhere else. */
    static String elsewhere(Map<String, String> ids, String host, String id) {
        if (id != null) for (Map.Entry<String, String> e : ids.entrySet())
            if (id.equals(e.getValue()) && !e.getKey().equals(host)) return e.getKey();
        return null;
    }

    /** The chosen TV (`want`, its id) was at `host`: its new address, or null to stay. */
    static String follow(String host, String want, Map<String, String> ids) {
        return want == null || want.equals(ids.get(host)) ? null : elsewhere(ids, host, want);
    }

    /** Where to send what was meant for the TV `want` at `host` a while ago: there, or where the same TV is
     *  now; null: another TV has the address and the one meant is nowhere. */
    static String target(String host, String want, Map<String, String> ids) {
        String there = ids.get(host);
        if (want == null || want.equals(there)) return host;
        String now = elsewhere(ids, host, want);
        return now != null ? now : there == null ? host : null;
    }

    /** `removed` was taken off the list and `left` are the addresses still on it: the one chosen now.
     *  The same address again when the network still shows a device there; null: none, the person says
     *  which (another TV chosen for them would get the next key, perhaps in another room). */
    static String chosenAfter(String removed, String chosen, List<String> left) {
        if (!removed.equals(chosen) || left.contains(removed)) return chosen;
        return null;
    }

    /** The saved addresses, read again only when the list is another one: every reader of the settings
     *  (the app, the home-screen remote) sees a TV removed by another. */
    static final class Hosts {
        private volatile Object[] read;                    // {the list, its addresses}

        @SuppressWarnings("unchecked")
        boolean has(String raw, String host) {
            Object[] s = read;
            if (s == null || !raw.equals(s[0])) {
                Set<String> in = new HashSet<>();
                List<JSONObject> l = Saved.list(raw, "host");
                if (l != null) for (JSONObject o : l) in.add(o.optString("host"));
                read = s = new Object[]{raw, in};
            }
            return ((Set<String>) s[1]).contains(host);
        }
    }
}
