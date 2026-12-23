// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** How the person arranged the remote on the main screen: the order of its blocks, the hidden
 *  ones, tiles per row, key size, and where the link card goes. Plain Java (no Android), kept
 *  in prefs "fling" / "remote_layout" as one line:
 *    v1|order=apps,modes,pad,volume,sliders,custom,sleep,type|hide=sleep|link=below|cols=0|size=1|preset=classic
 *  Unknown fields, blocks and values are dropped on load and missing blocks come back in their
 *  default place, so an older or newer FlingPort reads it safely.
 *
 *  Only these blocks exist here. The remote's header (TV name, pin, ⋯, power, the edit key),
 *  Settings, Help, the TV chooser ("Сменить"), the authorship and version lines and the first-
 *  steps dialogs are not blocks: no layout can move or hide them. */
final class RemoteLayout {
    /** The remote's blocks in their default order. */
    static final List<String> BLOCKS = Arrays.asList("apps", "modes", "pad", "volume", "sliders", "custom", "sleep", "type");
    /** Blocks that may be hidden: every block of the remote, and the link card. */
    static final Set<String> HIDABLE = new LinkedHashSet<>(Arrays.asList(
            "apps", "modes", "pad", "volume", "custom", "sliders", "sleep", "type", "link"));
    static final String[] PRESETS = {"classic", "compact", "large"};
    /** Key size factors: S, M, L. */
    static final float[] SIZE = {0.85f, 1f, 1.15f};

    final List<String> order = new ArrayList<>(BLOCKS);
    final Set<String> hidden = new LinkedHashSet<>();
    boolean linkAbove;            // the link card above the remote (default: below)
    int cols;                     // tiles per row: 0 = as before (3 with icons, else 4), 3, 4 or 5
    int size = 1;                 // 0 S, 1 M, 2 L
    String preset = "classic";    // the preset it started from; "custom" once changed by hand

    static RemoteLayout preset(String id) {
        RemoteLayout l = new RemoteLayout();
        switch (id) {
            case "compact":       // everything on one screen: small keys, the rarely used blocks off
                l.order.clear();
                l.order.addAll(Arrays.asList("modes", "pad", "volume", "custom", "apps", "type", "sliders", "sleep"));
                l.hidden.addAll(Arrays.asList("sliders", "sleep"));
                l.cols = 4;
                l.size = 0;
                break;
            case "large":         // big keys first, three wide tiles, the plain buttons only
                l.order.clear();
                l.order.addAll(Arrays.asList("pad", "volume", "sliders", "custom", "apps", "type", "sleep", "modes"));
                l.hidden.add("modes");
                l.cols = 3;
                l.size = 2;
                break;
            default:
                id = "classic";
        }
        l.preset = id;
        return l;
    }

    /** The choices of "tiles per row", 0 = auto. */
    static final int[] COLS = {0, 3, 4, 5};

    RemoteLayout copy() { return parse(toString()); }

    /** The same arrangement, whatever preset it is named after. */
    boolean same(RemoteLayout o) {
        return order.equals(o.order) && hidden.equals(o.hidden) && linkAbove == o.linkAbove && cols == o.cols && size == o.size;
    }

    /** Arranged by hand: no preset brings it back. */
    boolean byHand() {
        for (String id : PRESETS) if (same(preset(id))) return false;
        return true;
    }

    /** After a change by hand: the preset it now equals, else "custom". */
    RemoteLayout settle() {
        preset = "custom";
        for (String id : PRESETS) if (same(preset(id))) { preset = id; break; }
        return this;
    }

    void setCols(int c) { cols = c >= 3 && c <= 5 ? c : 0; settle(); }

    void setSize(int s) { size = s >= 0 && s < SIZE.length ? s : 1; settle(); }

    boolean hides(String id) { return hidden.contains(id); }

    void setHidden(String id, boolean h) {
        if (!HIDABLE.contains(id)) return;
        if (h) hidden.add(id); else hidden.remove(id);
        settle();
    }

    /** Moves a block one place up (-1) or down (+1); false at the ends. */
    boolean move(String id, int dir) {
        int i = order.indexOf(id), j = i + dir;
        if (i < 0 || j < 0 || j >= order.size()) return false;
        order.set(i, order.get(j));
        order.set(j, id);
        settle();
        return true;
    }

    boolean place(String id, int index) {
        int i = order.indexOf(id);
        if (i < 0 || index < 0 || index >= order.size() || i == index) return false;
        order.remove(i);
        order.add(index, id);
        settle();
        return true;
    }

    /** The blocks shown, from top to bottom, with the link card first or last. */
    List<String> visible() {
        List<String> v = new ArrayList<>();
        for (String id : order) if (!hides(id)) v.add(id);
        if (!hides("link")) v.add(linkAbove ? 0 : v.size(), "link");
        return v;
    }

    /** Those blocks in another order. A hidden one keeps its place among them. */
    void arrange(List<String> shown) {
        List<String> v = new ArrayList<>(shown);
        if (v.remove("link")) linkAbove = shown.indexOf("link") == 0 && !v.isEmpty();
        List<String> now = visible();
        now.remove("link");
        if (v.size() != now.size() || !v.containsAll(now)) return;
        int n = 0;
        for (int i = 0; i < order.size(); i++) if (!hides(order.get(i))) order.set(i, v.get(n++));
        settle();
    }

    @Override public String toString() {
        StringBuilder b = new StringBuilder("v1|order=");
        b.append(String.join(",", order)).append("|hide=").append(String.join(",", hidden))
                .append("|link=").append(linkAbove ? "above" : "below")
                .append("|cols=").append(cols).append("|size=").append(size).append("|preset=").append(preset);
        return b.toString();
    }

    /** Never fails: anything it doesn't know is left out, the rest checked. */
    static RemoteLayout parse(String s) {
        RemoteLayout l = new RemoteLayout();
        if (s == null || !s.startsWith("v")) return l;
        for (String part : s.split("\\|")) {
            int eq = part.indexOf('=');
            if (eq <= 0) continue;
            String k = part.substring(0, eq), v = part.substring(eq + 1);
            switch (k) {
                case "order": {
                    List<String> o = new ArrayList<>();
                    for (String x : v.split(",")) if (BLOCKS.contains(x) && !o.contains(x)) o.add(x);
                    for (int i = 0; i < BLOCKS.size(); i++) {        // missing (a newer block): its default place
                        String x = BLOCKS.get(i);
                        if (!o.contains(x)) o.add(Math.min(i, o.size()), x);
                    }
                    l.order.clear();
                    l.order.addAll(o);
                    break;
                }
                case "hide":
                    for (String x : v.split(",")) if (HIDABLE.contains(x)) l.hidden.add(x);
                    break;
                case "link": l.linkAbove = "above".equals(v); break;
                case "cols": { int c = num(v, 0); l.cols = c >= 3 && c <= 5 ? c : 0; break; }
                case "size": { int z = num(v, 1); l.size = z >= 0 && z < SIZE.length ? z : 1; break; }
                case "preset":
                    l.preset = Arrays.asList(PRESETS).contains(v) ? v : "custom";
                    break;
                default:                                          // a field of a newer version
            }
        }
        if (!"custom".equals(l.preset)) return preset(l.preset);
        return l;
    }

    private static int num(String s, int def) {
        try { return Integer.parseInt(s.trim()); } catch (Exception e) { return def; }
    }
}
