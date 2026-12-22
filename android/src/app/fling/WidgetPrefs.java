// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** How one placed home-screen widget is set up by the person: which TV, which keys, what it shows
 *  and how it looks. Kept per widget (prefs "fling", "wcfg_" + its id) as one line of text; a widget
 *  with nothing kept is the widget as it always was.
 *  No Android here: checked on the JVM (test/WidgetPrefsCheck.java). */
final class WidgetPrefs {
    /** The widgets, in RemoteWidget's own order. */
    static final int REMOTE = 0, STRIP = 1, SMALL = 2, PAD = 3, VOLUME = 4, SQUARE = 5, MEDIA = 6, APPS = 7, ONE = 8;
    /** What can be set up; has() says for which widgets. */
    static final int O_TV = 0, O_SLOT = 1, O_POWER = 2, O_SEEK = 3, O_NAV = 4, O_APPS = 5,
            O_NAME = 6, O_VOL = 7, O_LINK = 8, O_APP = 9, O_LOOK = 10, O_COMPACT = 11;

    /** The key in the accent slot. */
    static final String[] SLOTS = {"play", "mute", "home"};
    /** "app": as FlingPort itself. */
    static final String[] THEMES = {"app", "light", "dark", "system"};
    /** "app": FlingPort's accent; the rest are Ui.ACCENTS ("you": the wallpaper's colours). */
    static final String[] ACCENTS = {"app", "you", "blue", "teal", "green", "amber", "pink", "purple", "graphite"};
    /** How solid the background is, %. */
    static final int[] OPACITY = {100, 85, 70, 50};
    static final int MAX_APPS = 4;

    String host = "", name = "";                // "": the TV chosen in the app; else this one, under the name it had
    String slot = "play";
    boolean power = true, seek = true, nav = true;
    final List<String[]> apps = new ArrayList<>();   // {name, link, package}; none: the app's first tiles
    boolean showName = true, showVol = true, showLink = true, showApp = true;
    String theme = "app", accent = "app";
    int opacity = 100;
    boolean compact;

    /** Does this widget have that to set up? Only what its layout can show or hide. */
    static boolean has(int kind, int option) {
        switch (option) {
            case O_TV: return kind >= REMOTE && kind <= ONE;
            case O_SLOT: return kind == REMOTE || kind == STRIP || kind == SMALL || kind == SQUARE;
            case O_POWER: return kind == REMOTE || kind == STRIP || kind == SQUARE || kind == PAD;
            case O_SEEK: return kind == MEDIA;
            case O_NAV: return kind == PAD;
            case O_APPS: return kind == APPS;
            case O_NAME: case O_VOL: case O_LINK: case O_APP:
                return kind == REMOTE || kind == STRIP || kind == PAD || kind == MEDIA;
            case O_LOOK: return kind >= REMOTE && kind < ONE;        // the one red key has nothing to tint
            case O_COMPACT: return kind == REMOTE || kind == STRIP || kind == PAD || kind == MEDIA || kind == APPS;
            default: return false;
        }
    }

    static String cfgKey(int id) { return "wcfg_" + id; }

    /** Where a TV's state is kept: the TV chosen in the app has the names it always had, any other
     *  one the same names with its address after them. */
    static String key(String name, String host, String chosen) {
        return host == null || host.equals(chosen) ? name : name + "@" + host;
    }

    /** The address in a state key ("w_vol@192.168.50.7"), or null: the chosen TV's, or not a state key. */
    static String keyHost(String key) {
        int at = key == null || !key.startsWith("w_") ? -1 : key.indexOf('@');
        return at < 0 ? null : key.substring(at + 1);
    }

    boolean pinned() { return !host.isEmpty(); }

    /** The TV this widget is for. */
    String host(String chosen) { return pinned() ? host : chosen; }

    /** Nothing set up: nothing needs keeping. */
    boolean plain() { return toString().isEmpty(); }

    WidgetPrefs copy() { return parse(toString()); }

    // ---------------------------------------------------------------- as text

    /** "host=192.168.50.7;name=Bedroom;slot=mute;hide=power,vol": only what differs from a widget
     *  never set up, so an empty line is one. */
    @Override public String toString() {
        StringBuilder b = new StringBuilder();
        if (pinned()) { put(b, "host", esc(host)); if (!name.isEmpty()) put(b, "name", esc(name)); }
        if (!slot.equals("play")) put(b, "slot", slot);
        StringBuilder hide = new StringBuilder();
        boolean[] shown = {power, seek, nav, showName, showVol, showLink, showApp};
        for (int i = 0; i < HIDE.length; i++) if (!shown[i]) hide.append(hide.length() > 0 ? "," : "").append(HIDE[i]);
        if (hide.length() > 0) put(b, "hide", hide.toString());
        if (!apps.isEmpty()) {
            StringBuilder a = new StringBuilder();
            for (String[] t : apps) a.append(a.length() > 0 ? "," : "").append(esc(t[0])).append('|').append(esc(t[1])).append('|').append(esc(t[2]));
            put(b, "apps", a.toString());
        }
        if (!theme.equals("app")) put(b, "theme", theme);
        if (!accent.equals("app")) put(b, "accent", accent);
        if (opacity != 100) put(b, "opacity", String.valueOf(opacity));
        if (compact) put(b, "compact", "1");
        return b.toString();
    }

    private static final String[] HIDE = {"power", "seek", "nav", "name", "vol", "link", "app"};

    private static void put(StringBuilder b, String k, String v) { b.append(b.length() > 0 ? ";" : "").append(k).append('=').append(v); }

    /** Never fails: what can't be read, or isn't one of the known values, is as if it weren't set. */
    static WidgetPrefs parse(String raw) {
        WidgetPrefs w = new WidgetPrefs();
        if (raw == null) return w;
        for (String part : raw.split(";")) {
            int eq = part.indexOf('=');
            if (eq <= 0) continue;
            String k = part.substring(0, eq).trim(), v = part.substring(eq + 1);
            switch (k) {
                case "host": w.host = clean(unesc(v), 255); break;
                case "name": w.name = clean(unesc(v), 60); break;
                case "slot": w.slot = oneOf(SLOTS, v.trim(), "play"); break;
                case "theme": w.theme = oneOf(THEMES, v.trim(), "app"); break;
                case "accent": w.accent = oneOf(ACCENTS, v.trim(), "app"); break;
                case "opacity": w.opacity = step(v.trim()); break;
                case "compact": w.compact = v.trim().equals("1"); break;
                case "hide": {
                    List<String> h = Arrays.asList(v.split(","));
                    w.power = !h.contains("power"); w.seek = !h.contains("seek"); w.nav = !h.contains("nav");
                    w.showName = !h.contains("name"); w.showVol = !h.contains("vol");
                    w.showLink = !h.contains("link"); w.showApp = !h.contains("app");
                    break;
                }
                case "apps":
                    w.apps.clear();
                    for (String one : v.split(",")) {
                        String[] t = one.split("\\|", -1);
                        if (t.length != 3 || w.apps.size() >= MAX_APPS) continue;
                        String[] app = {clean(unesc(t[0]), 60), clean(unesc(t[1]), 300), clean(unesc(t[2]), 200)};
                        if (!app[0].isEmpty() && !(app[1].isEmpty() && app[2].isEmpty())) w.apps.add(app);   // something to show and to open
                    }
                    break;
                default: break;                              // a newer version's: not ours to read
            }
        }
        if (!w.host.matches("[\\w.:%\\[\\]-]*\\w[\\w.:%\\[\\]-]*")) w.host = "";   // an address, a name on the network, "ir:3"
        if (w.host.isEmpty()) w.name = "";                 // a name with no TV names nothing
        return w;
    }

    private static String oneOf(String[] known, String v, String or) { return Arrays.asList(known).contains(v) ? v : or; }

    /** The nearest of the steps; not a number: solid. */
    private static int step(String v) {
        int n;
        try { n = Integer.parseInt(v); } catch (NumberFormatException e) { return 100; }
        int best = 100;
        for (int s : OPACITY) if (Math.abs(s - n) < Math.abs(best - n)) best = s;
        return best;
    }

    private static String clean(String s, int max) {
        s = s.replaceAll("\\p{Cntrl}", " ").trim();
        return s.length() > max ? s.substring(0, max).trim() : s;
    }

    // the marks the line is cut at never stand in a value: %3B, not ";"
    private static final String MARKS = "%;=,|";

    private static String esc(String s) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (MARKS.indexOf(c) >= 0 || c < ' ') b.append('%').append(String.format("%02X", (int) c));
            else b.append(c);
        }
        return b.toString();
    }

    private static String unesc(String s) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '%' && i + 2 < s.length()) {
                try { b.append((char) Integer.parseInt(s.substring(i + 1, i + 3), 16)); i += 2; continue; } catch (NumberFormatException ignored) {}
            }
            b.append(c);
        }
        return b.toString();
    }
}
