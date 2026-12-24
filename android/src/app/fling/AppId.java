// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Which app a tile {name, link, id} is: one answer for the remote, its menus, "Apps on the TV" and the custom keys.
 *  The same rule as the desktop's fling_appid.py. Two tiles are one app when they open the same thing on this TV: the
 *  same package, the same id in the TV's own list, or a link and a package known to belong together (TvApps.TV_APPS, or
 *  a tile that holds both). The title proves nothing: two apps may share one. A link that opens something inside an app
 *  (a profile, a title) is a tile of its own, and is compared whole. Nothing here guesses by a prefix, and nothing here
 *  reads or writes settings. Plain Java: test/AppIdCheck.java. */
final class AppId {
    /** The usual apps' ids in the lists of Samsung, Roku and LG TVs, and Amazon's packages of them on Fire TV. */
    private static final String[][] OWN = {
            {"com.google.android.youtube.tv", "111299001912", "837", "youtube.leanback.v4", "com.amazon.firetv.youtube"},
            {"com.netflix.ninja", "3201907018807", "12", "netflix"},
            {"com.amazon.amazonvideo.livingroom", "3201910019365", "13", "amazon", "com.amazon.avod"},
            {"com.disney.disneyplus", "3201901017640", "291097", "com.disney.disneyplus-prod"},
            {"com.spotify.tv.android", "3201606009684", "22297", "spotify-beehive"},
            {"com.plexapp.android", "3201512006963", "13535", "cdp-30"},
            {"com.tubitv", "41468"},
    };
    private static final Map<String, String> BY_ID = new HashMap<>(), HOME = new HashMap<>();
    static {
        for (String[] a : OWN) for (int i = 1; i < a.length; i++) BY_ID.put(a[i], a[0]);
        for (String[] a : TvApps.TV_APPS) HOME.put(a[1], a[2]);        // opens the app itself
    }

    private final Map<String, String> linked = new HashMap<>();      // what this TV's tiles confirm, for this TV only

    AppId(List<String[]> tiles) {
        for (String[] t : tiles) {
            String link = nz(t[1]), id = pkg(t[2]);
            if (link.isEmpty() || id.isEmpty()) continue;
            String was = linked.putIfAbsent(link, id);
            if (was != null && !was.equals(id)) linked.put(link, "");   // a link two packages claim (a web page) says nothing
        }
    }

    private static String nz(String s) { return s == null ? "" : s.trim(); }

    private static String pkg(String id) { String s = nz(id); return BY_ID.getOrDefault(s, s); }

    /** Equal keys: one app. null: a tile that opens nothing, like no other. */
    String key(String[] tile) {
        String link = nz(tile[1]), id = pkg(tile[2]);
        String[] tizen = SamsungProto.parseLink(link);
        if (tizen != null) return pkg(tizen[0]) + "\n";              // the id is what opens, whatever package came with it
        String home = HOME.get(link);
        if (home != null && (id.isEmpty() || id.equals(home))) return home + "\n";
        if (id.isEmpty()) id = linked.getOrDefault(link, "");
        return id.isEmpty() && link.isEmpty() ? null : id + "\n" + link;
    }

    /** Where the app stands in the list, or -1. */
    static int find(List<String[]> tiles, String[] app) {
        AppId ids = new AppId(tiles);
        String k = ids.key(app);
        if (k != null) for (int i = 0; i < tiles.size(); i++) if (k.equals(ids.key(tiles.get(i)))) return i;
        return -1;
    }

    /** Each app once, in the place of its first tile. Before any limit: repeats must not push other apps out. */
    static List<String[]> unique(List<String[]> tiles) {
        AppId ids = new AppId(tiles);
        List<String[]> out = new ArrayList<>();
        Map<String, Integer> at = new HashMap<>();
        for (String[] t : tiles) {
            String k = ids.key(t);
            Integer i = k == null ? null : at.get(k);
            if (i != null) { out.set(i, join(out.get(i), t)); continue; }
            if (k != null) at.put(k, out.size());
            out.add(t);
        }
        return out;
    }

    /** One tile of two that are one app: the place and the look of `a`, with the ways to start it that only `b` knew.
     *  A name FlingPort gives gives way to the person's own. */
    private static String[] join(String[] a, String[] b) {
        String[] out = a.clone();
        if (nz(out[2]).isEmpty()) out[2] = nz(b[2]);
        if (nz(out[1]).isEmpty() || SamsungProto.parseLink(b[1]) != null && SamsungProto.parseLink(a[1]) == null) out[1] = nz(b[1]);
        if (!nz(b[0]).isEmpty() && usual(a) && !usual(b)) out[0] = b[0];
        return out;
    }

    private static boolean usual(String[] t) {
        String name = nz(t[0]), id = nz(t[2]);
        if (name.isEmpty() || name.equals(id) || !id.isEmpty() && name.equals(TvApps.labelFor(id))) return true;
        String home = HOME.get(nz(t[1]));
        return home != null && name.equals(TvApps.labelFor(home));
    }
}
