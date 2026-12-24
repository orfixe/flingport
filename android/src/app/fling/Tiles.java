// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Which app tiles a TV gets, no Android in it. A tile is {name, link, id}. The rule (the same in
 *  FlingPort for PC): FlingPort makes a tile only for an app the TV itself listed, and a saved tile
 *  goes only when a whole list from the TV lacks its app. No list, a short or a failed answer:
 *  nothing changes. Checked on a plain JVM by test/TilesCheck.java. */
final class Tiles {
    private Tiles() {}

    static final String PKG = "[A-Za-z][\\w]*(\\.[\\w]+)+";
    /** Fewer packages than this is not a whole `pm list packages`. */
    static final int MIN_PACKAGES = 10;

    /** `pm list packages` → the packages; null when the answer is not a whole list. */
    static Set<String> packages(String out) {
        Set<String> s = new java.util.HashSet<>();
        if (out != null) for (String l : out.split("\n")) {
            l = l.trim();
            if (l.startsWith("package:")) s.add(l.substring(8));
        }
        return s.size() < MIN_PACKAGES ? null : s;
    }

    /** The saved tiles the TV still has. `ids`: every app the TV listed. A tile with no id stays;
     *  with `packages`, one whose id is not a package name stays too. */
    static List<String[]> kept(List<String[]> tiles, Set<String> ids, boolean packages) {
        List<String[]> out = new ArrayList<>();
        for (String[] a : tiles)
            if (a[2].isEmpty() || ids.contains(a[2]) || packages && !a[2].matches(PKG)) out.add(a);
        return out;
    }

    /** A Samsung: `tv` is its own list {name, tile link}. Only a tile made from that list (tizen:…)
     *  can be known to be gone; the others stay. */
    static List<String[]> keptSamsung(List<String[]> tiles, List<String[]> tv) {
        Set<String> ids = new java.util.HashSet<>();
        for (String[] t : tv) { String[] p = SamsungProto.parseLink(t[1]); if (p != null) ids.add(p[0]); }
        List<String[]> out = new ArrayList<>();
        for (String[] a : tiles) {
            String[] p = SamsungProto.parseLink(a[1]);
            if (p == null || ids.contains(p[0])) out.add(a);
        }
        return out;
    }

    /** A Samsung, nothing chosen: the well-known apps its own list {name, tile link} has, each
     *  under the TV's name and link. */
    static List<String[]> samsungAuto(List<String[]> tv) {
        List<String[]> out = new ArrayList<>();
        for (String[] k : SamsungProto.KNOWN) {
            String[] hit = null;
            for (String[] t : tv) {
                String[] p = SamsungProto.parseLink(t[1]);
                if (p != null && p[0].equals(k[0])) { hit = t; break; }
            }
            if (hit == null) for (String[] t : tv) {
                String n = t[0].toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]", "");
                for (String name : k[2].split(",")) if (n.equals(name)) { hit = t; break; }
                if (hit != null) break;
            }
            if (hit != null) out.add(new String[]{hit[0], hit[1], ""});
        }
        return out;
    }

    /** How many of the `apps` tiles show: all of them when the tiles (with "+", `all`) fit into `lines` rows of
     *  `cols` or the person opened them, else what is left there beside the "more" tile. */
    static int seen(int apps, int all, int cols, int lines, boolean open) {
        return open || all <= cols * lines ? apps : Math.min(apps, cols * lines - 1);
    }

    /** Names in the order of the app's language, whatever the case of their letters. */
    static Comparator<String> names(String lang) {
        java.text.Collator c = java.text.Collator.getInstance(Locale.forLanguageTag(lang.replace('_', '-')));
        c.setStrength(java.text.Collator.SECONDARY);
        return (x, y) -> { int d = c.compare(x, y); return d != 0 ? d : x.compareTo(y); };
    }

    /** The answer to `pm path <pkg>; echo __END__`: true only when the TV answered in full and has no such package. */
    static boolean missing(String out) {
        return out != null && out.contains(END) && !out.contains("package:");
    }

    static final String END = "__END__";

    static String missingCommand(String pkg) { return "pm path " + pkg + " 2>/dev/null; echo " + END; }
}
