// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Android 11+'s "Wireless debugging" on the TV: a second way in for ADB after a restart closes port 5555. It is
 *  a setting of the person's TV, so FlingPort asks before it switches it on: once for each TV, in a line on the
 *  remote, and in "Check connection", where the answer can be changed. Without a yes nothing is written. Widgets,
 *  tiles and timers don't come here: they go without. The same rule as fling_wifiadb.py.
 *  The answers: {the TV's own id, hashed: {"say": "yes" | "no", "asked": the line was seen, "done": it was switched
 *  on once; switched off on the TV since, it stays off}}. No Android here: test/WifiAdbCheck.java. */
final class WifiAdb {
    /** Nothing to say; not asked yet; allowed and on; refused; on, and nobody was asked; allowed, but off on the TV since. */
    static final int NONE = 0, ASK = 1, YES = 2, NO = 3, ON = 4, OFF = 5;
    static final int SDK = 30;                                      // Android 11
    static final long SEEN_MS = 6000;                               // the line this long on the screen: it was asked

    /** The TV's own id: it keeps it with another name or address, and loses it with a factory reset. */
    static final String READ = "echo id=$(settings get secure android_id); echo sn=$(getprop ro.serialno); "
            + "echo sdk=$(getprop ro.build.version.sdk); echo on=$(settings get global adb_wifi_enabled)";
    static final String WRITE = "settings put global adb_wifi_enabled 1";

    interface Shell { String run(String command) throws Exception; }

    /** What a TV said of itself. */
    static final class Facts {
        final String id;                                            // "" : it didn't say
        final int sdk;
        final Boolean on;
        Facts(String out) {
            Map<String, String> v = new HashMap<>();
            Matcher m = Pattern.compile("(?m)^\\s*(id|sn|sdk|on)=(.*?)\\s*$").matcher(out == null ? "" : out);
            while (m.find()) v.put(m.group(1), m.group(2).trim());
            String raw = "";
            for (String k : new String[]{"id", "sn"}) {
                String x = v.getOrDefault(k, "");
                if (raw.isEmpty() && x.matches("[0-9A-Za-z._-]{4,64}") && !x.equalsIgnoreCase("null") && !x.equalsIgnoreCase("unknown")
                        && x.chars().distinct().count() > 1) raw = k + "=" + x;
            }
            id = raw.isEmpty() ? "" : hash(raw);
            String s = v.getOrDefault("sdk", ""), o = v.getOrDefault("on", "");
            sdk = s.matches("\\d{1,4}") ? Integer.parseInt(s) : 0;
            on = o.equals("1") ? Boolean.TRUE : o.equals("0") ? Boolean.FALSE : null;
        }
    }

    private static String hash(String s) {
        try {
            StringBuilder b = new StringBuilder();
            for (byte x : MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8))) b.append(String.format("%02x", x));
            return b.substring(0, 16);
        } catch (Exception e) { return ""; }
    }

    private final JSONObject all;

    WifiAdb(String saved) {
        JSONObject o;
        try { o = new JSONObject(saved == null ? "{}" : saved); } catch (Exception e) { o = new JSONObject(); }
        all = o;
    }

    private JSONObject entry(String id) { JSONObject e = all.optJSONObject(id); return e == null ? new JSONObject() : e; }

    int view(Facts f) {
        if (f == null || f.id.isEmpty() || f.sdk < SDK || f.on == null) return NONE;
        String say = entry(f.id).optString("say");
        if (f.on) return say.equals("yes") ? YES : ON;
        return say.equals("yes") ? OFF : say.equals("no") ? NO : ASK;
    }

    /** The line on the remote asks about this TV: nobody answered, and it hasn't been there before. */
    boolean asks(Facts f) { return view(f) == ASK && !entry(f.id).optBoolean("asked", false); }

    /** An earlier yes that never reached the TV. */
    boolean owed(Facts f) { return view(f) == OFF && !entry(f.id).optBoolean("done", false); }

    /** → what to save. */
    String seen(String id) { return put(id, "asked", true); }
    String done(String id) { return put(id, "done", true); }
    String answer(String id, boolean yes) {
        put(id, "say", yes ? "yes" : "no");
        put(id, "done", false);
        return put(id, "asked", true);
    }

    private String put(String id, String key, Object value) {
        try { all.put(id, entry(id).put(key, value)); } catch (Exception ignored) {}
        return all.toString();
    }

    /** On, if the very TV that was asked about is still there, it is off, and the yes stands. The TV may ask on its
     *  own screen first ("Allow wireless debugging on this network?") and says "off" until then: looked at again
     *  every `everyMs`, 15 times. → as it is now. */
    Facts switchOn(String id, Shell sh, long everyMs) throws Exception {
        Facts f = new Facts(sh.run(READ));
        if (id.isEmpty() || !f.id.equals(id) || f.sdk < SDK || !Boolean.FALSE.equals(f.on) || !entry(id).optString("say").equals("yes")) return f;
        sh.run(WRITE);
        for (int i = 0; ; i++) {
            f = new Facts(sh.run(READ));
            if (i == 15 || !f.id.equals(id) || !Boolean.FALSE.equals(f.on)) return f;
            Thread.sleep(everyMs);
        }
    }
}
