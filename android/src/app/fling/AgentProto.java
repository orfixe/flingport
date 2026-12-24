// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Fling Agent's control link in words (android/tvagent/Link.java, desktop fling_tvagent.AgentLink): one
 *  JSON object per line. No sockets in here: test/AgentCheck.java runs it on a plain JVM. An agent may
 *  be older or newer than this app: what isn't there reads as "not known". */
final class AgentProto {
    private AgentProto() {}

    static final String SOCKET = "localabstract:fling-agent";
    /** What the phone wants to hear at once. */
    static final String[] EVENTS = {"fg", "media", "volume", "screen"};

    /** What the agent says first. */
    static final class Hello {
        int code;
        final Set<String> features = new HashSet<>();
        boolean usage, media, overlay;

        /** It knows the app in front and what plays: the phone needs no shell for them. */
        boolean tellsNow() { return features.contains("now") && usage && media; }
        /** Android 10+ lets it open apps only with the overlay permission, and an agent up to 8 doesn't say so. */
        boolean opens() { return features.contains("launch") && overlay; }
    }

    /** null: not Fling Agent. */
    static Hello hello(String line) {
        JSONObject o = object(line);
        if (o == null || !"hello".equals(o.optString("ev")) || o.optLong("proto", 0) < 1) return null;
        Hello h = new Hello();
        h.code = (int) o.optLong("code", 0);
        JSONArray f = o.optJSONArray("features");
        for (int i = 0; f != null && i < f.length(); i++) h.features.add(f.optString(i));
        JSONObject p = o.optJSONObject("perm");
        if (p != null) {
            h.usage = p.optBoolean("usage", false);
            h.media = p.optBoolean("media", false);
            h.overlay = p.optBoolean("overlay", false);
        }
        return h;
    }

    static JSONObject object(String line) {
        try { return new JSONObject(line); } catch (Exception | StackOverflowError e) { return null; }   // thousands of "[" from a broken TV: org.json runs out of stack
    }

    /** The longest line taken from the TV: far above what an agent says. */
    static final int MAX_LINE = 1 << 20;

    /** The next line without its end; null: the other side is gone. */
    static String line(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int c; (c = in.read()) >= 0; ) {
            if (c == '\n') return b.toString("UTF-8");
            if (b.size() == MAX_LINE) throw new IOException("line too long");
            b.write(c);
        }
        return null;                                   // half a line is none
    }

    /** `pm install -r` was refused because the agent on the TV is signed with another key (a build of somebody's own):
     *  only then is it taken off first. An update from FlingPort never comes here, nor does any other refusal
     *  (no room, blocked by the TV): the old agent, its permissions and settings stay. */
    static boolean otherKey(String pmSaid) { return pmSaid.contains("INSTALL_FAILED_UPDATE_INCOMPATIBLE"); }

    /** Taken off to put ours on: its settings go with it, so only when the person pressed the button. */
    static boolean takeOff(String pmSaid, boolean asked) { return asked && otherKey(pmSaid); }

    /** What `pm install` said, in one line: its code, else the reason inside the stack trace some Androids print. */
    static String refusal(String pmSaid) {
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("INSTALL_[A-Z_]+|Exception: ([^\\n:]{4,})(?=\\s*(\\n|$))").matcher(pmSaid);
        String s = m.find() ? (m.group(1) != null ? m.group(1) : m.group()) : pmSaid.trim().split("\n")[0];
        return s.length() > 160 ? s.substring(0, 160) : s.trim();
    }

    /** An older agent on the TV is brought up to date by itself: never one put on a TV that has none, never a newer
     *  one taken back, one try for each TV and version of FlingPort (`tried`: what the last try was made with). */
    static boolean outdated(int installed, int mine, String tried, String now) {
        return installed > 0 && installed < mine && !now.equals(tried);
    }

    /** May the agent be put on now? Gone from the TV since it was looked at: the person took it off, and that is a no;
     *  only the button (`asked`) puts it on again. */
    static boolean mayPut(int installed, boolean asked) { return asked || installed > 0; }

    static String request(int id, String op, Map<String, ?> args) {
        try {
            JSONObject o = new JSONObject();
            o.put("id", id);
            o.put("op", op);
            if (args != null) for (Map.Entry<String, ?> e : args.entrySet()) o.put(e.getKey(), e.getValue());
            return o + "\n";
        } catch (org.json.JSONException e) { throw new IllegalArgumentException(op); }
    }

    // Fling Agent and the names and icons of the TV's apps are two answers: neither one speaks for the other.

    /** "tv_helper" as saved; null: 1.0.0 and before never asked, and showed them. */
    static boolean namesOn(String answer) { return answer == null || answer.equals("yes"); }

    static final String NAMES_THERE = "ls /data/local/tmp/fling-icons.dex 2>/dev/null";
    /** The TV has the tool that reads them: somebody said yes here. An agent there says nothing about it. */
    static boolean namesThere(String out) { return out != null && out.contains("fling-icons.dex"); }

    /** What the TV is, asked of its shell alone: with the names and icons off no tool goes onto the TV. */
    static final String PLAIN = "echo manufacturer=$(getprop ro.product.manufacturer); echo model=$(getprop ro.product.model); echo android=$(getprop ro.build.version.release); "
            + "echo security=$(getprop ro.build.version.security_patch); echo screen=$(wm size | tail -n 1 | sed 's/.*: //'); echo uptime=$(cut -d. -f1 /proc/uptime); "
            + "echo apps=$(pm list packages | wc -l); grep -E 'MemTotal|MemAvailable' /proc/meminfo; df -k /data | tail -n 1";

    private static String kb(String n) { return String.valueOf(Long.parseLong(n) * 1024); }

    static Map<String, String> plain(String out) {
        Map<String, String> m = new HashMap<>();
        for (String line : out.split("\n")) {
            String s = line.trim();
            String[] f = s.split("\\s+");
            int eq = s.indexOf('=');
            if (s.startsWith("Mem") && f.length > 1 && f[1].matches("\\d+")) m.put(s.startsWith("MemTotal") ? "ram_total" : "ram_free", kb(f[1]));
            else if (f.length >= 6 && f[1].matches("\\d+") && f[3].matches("\\d+")) { m.put("disk_total", kb(f[1])); m.put("disk_free", kb(f[3])); }
            else if (eq > 0 && eq + 1 < s.length()) m.put(s.substring(0, eq), s.substring(eq + 1));
        }
        return m;
    }

    static String subscribe(int id) {
        JSONArray a = new JSONArray();
        for (String e : EVENTS) a.put(e);
        Map<String, Object> m = new HashMap<>();
        m.put("events", a);
        return request(id, "sub", m);
    }

    /** What the TV does now, in the words Adb.nowPlaying reads. */
    static final class Now {
        String top;                                    // the app in front
        int level = -1, max = -1;
        double uptime;                                 // ms, the clock of the sessions' "upd"
        final List<Map<String, Object>> sessions = new ArrayList<>();
    }

    /** null when the agent doesn't see what plays or which app is in front: the shell can. "" is all it ever says of the
     *  app on a TV whose firmware keeps no usage events (a Xiaomi stick with Android 14). */
    static Now now(JSONObject r) {
        if (r == null) return null;
        JSONArray ss = r.optJSONArray("sessions");
        String fg = text(r, "fg");
        if (ss == null || fg == null || fg.isEmpty()) return null;
        Now n = new Now();
        n.top = fg;
        n.uptime = r.optDouble("uptime", 0);
        JSONObject v = r.optJSONObject("volume");
        if (v != null) { n.level = (int) v.optLong("level", -1); n.max = (int) v.optLong("max", -1); }
        for (int i = 0; i < ss.length(); i++) {
            JSONObject s = ss.optJSONObject(i);
            if (s == null || text(s, "pkg") == null) continue;
            Map<String, Object> m = new HashMap<>();
            m.put("pkg", text(s, "pkg"));
            if (s.has("state")) {
                m.put("st", (int) s.optLong("state", 0));
                m.put("pos", s.optLong("pos", 0));
                m.put("speed", s.optDouble("speed", 1));
                m.put("upd", s.optLong("upd", 0));
            }
            if (text(s, "title") != null) m.put("title", text(s, "title"));
            if (text(s, "artist") != null) m.put("artist", text(s, "artist"));
            if (s.optLong("dur", 0) > 0) m.put("dur", s.optLong("dur", 0));
            n.sessions.add(m);
        }
        return n;
    }

    /** "rows" of `info` and `health`: [key, value] pairs. */
    static List<String[]> rows(JSONObject r) {
        List<String[]> out = new ArrayList<>();
        JSONArray a = r == null ? null : r.optJSONArray("rows");
        for (int i = 0; a != null && i < a.length(); i++) {
            JSONArray x = a.optJSONArray(i);
            if (x != null && x.length() >= 2) out.add(new String[]{x.optString(0), x.optString(1)});
        }
        return out;
    }

    static Map<String, String> map(List<String[]> rows) {
        Map<String, String> m = new LinkedHashMap<>();
        for (String[] r : rows) m.put(r[0], r[1]);
        return m;
    }

    /** `health`'s rows as `content query` prints them, for the code that reads that. */
    static String asQuery(List<String[]> rows) {
        StringBuilder b = new StringBuilder("Row: 0 key=agent, value=app\n");
        int i = 1;
        for (String[] r : rows) b.append("Row: ").append(i++).append(" key=").append(r[0]).append(", value=").append(r[1]).append('\n');
        return b.toString();
    }

    /** A JSON null reads as null, not as the word (org.json). */
    private static String text(JSONObject o, String k) {
        return !o.has(k) || o.isNull(k) ? null : o.optString(k);
    }
}
