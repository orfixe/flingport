// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** The player card in the notification shade as the person set it up: its colour and the four
 *  buttons around pause. Plain Java, kept in prefs "fling" / "card" as one line:
 *    v1;c=teal;auto;fwd30;k:26:Питание:power;none
 *  Anything unknown reads as "auto", so an older or newer FlingPort opens it safely.
 *
 *  Android draws the card itself; an app gives it the picture (the colour comes from that) and up
 *  to four buttons besides pause. LEFT and RIGHT stand beside pause, C and D at the edges. */
final class CardLook {
    static final int LEFT = 0, RIGHT = 1, C = 2, D = 3, SLOTS = 4;
    /** Buttons FlingPort knows by itself; the rest is a CustomKeys entry: "k:code:name:icon", "a:package:name:icon". */
    static final String AUTO = "auto", NONE = "none", PREV = "prev", NEXT = "next", BACK30 = "back30", FWD30 = "fwd30",
            CLOSE = "close", STOP = "stop";
    static final String[] OWN = {PREV, NEXT, BACK30, FWD30, CLOSE, STOP};
    static final String COVER = "cover";
    /** The icons a button may have: res/drawable (CastService.iconRes). */
    static final String[] ICONS = {"star", "heart", "bolt", "power", "home", "back", "up", "down", "left", "right", "ok", "play",
            "next", "prev", "stop", "back30", "fwd30", "spk_plus", "spk_minus", "spk_slash", "moon", "more", "search", "tv", "keyboard"};

    String color = COVER;                        // COVER, an accent's id (Ui.ACCENTS) or "#rrggbb"
    final String[] slots = {AUTO, AUTO, AUTO, AUTO};

    static CardLook parse(String s) {
        CardLook l = new CardLook();
        if (s == null || !s.startsWith("v")) return l;
        String[] p = s.split(";", -1);
        if (p.length > 1 && p[1].startsWith("c=") && color(p[1].substring(2))) l.color = p[1].substring(2);
        for (int i = 0; i < SLOTS && i + 2 < p.length; i++) l.slots[i] = valid(p[i + 2]) ? p[i + 2] : AUTO;
        return l;
    }

    @Override public String toString() { return "v1;c=" + color + ";" + String.join(";", slots); }

    boolean plain() { return toString().equals(new CardLook().toString()); }

    static boolean color(String c) { return c.matches("[a-z]{2,12}|#[0-9a-f]{6}"); }

    static boolean valid(String slot) {
        if (slot.equals(AUTO) || slot.equals(NONE)) return true;
        for (String o : OWN) if (o.equals(slot)) return true;
        return key(slot) != null;
    }

    /** A TV key or a TV app; null for the rest. */
    static CustomKeys.Key key(String slot) {
        String[] f = slot.split(":", -1);
        if (f.length != 4 || !(f[0].equals("k") || f[0].equals("a"))) return null;
        String value = CustomKeys.unesc(f[1]), icon = f[3];
        if (!CustomKeys.valid(f[0], value) || !java.util.Arrays.asList(ICONS).contains(icon)) return null;
        return new CustomKeys.Key(f[0], value, CustomKeys.unesc(f[2]), icon);
    }

    static String slot(String kind, String value, String label, String icon) {
        return kind + ":" + CustomKeys.esc(value) + ":" + CustomKeys.esc(label) + ":" + icon;
    }

    /** The icon a TV key starts with; the person can take another one. */
    static String iconFor(int code) {
        for (CustomKeys.Choice[] g : CustomKeys.GROUPS)
            for (CustomKeys.Choice c : g)
                if (code != 0 && c.code == code && java.util.Arrays.asList(ICONS).contains(c.icon)) return c.icon;
        return code == 23 ? "ok" : code == 84 ? "search" : code == 166 ? "up" : code == 167 ? "down" : code == 178 ? "tv" : "star";
    }

    /** What stands in each slot now. `queue`: several files of the phone play one after another.
     *  `strip`: the older notification (up to Android 12), where the last button ends the casting. */
    String[] now(boolean queue, boolean strip) {
        String[] out = slots.clone();
        if (out[LEFT].equals(AUTO)) out[LEFT] = queue ? PREV : BACK30;
        if (out[RIGHT].equals(AUTO)) out[RIGHT] = queue ? NEXT : FWD30;
        boolean jump = queue && !strip && slots[C].equals(AUTO) && slots[D].equals(AUTO);
        if (out[C].equals(AUTO)) out[C] = jump ? BACK30 : strip ? STOP : CLOSE;
        if (out[D].equals(AUTO)) out[D] = jump ? FWD30 : NONE;
        return out;
    }
}
