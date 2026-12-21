// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** What a device with network debugging says about itself, for the TV search: its name, its model
 *  and whether it is a TV. Asked over ADB with the key the device already knows, so nothing shows
 *  on its screen (Adb.shellQuiet); a device that doesn't know this phone says nothing. */
final class AdbWho {
    /** One fixed line for the device's sh: nothing from outside goes into it. */
    static final String ASK = "echo name=$(settings get global device_name 2>/dev/null); "
            + "echo maker=$(getprop ro.product.manufacturer); echo brand=$(getprop ro.product.brand); "
            + "echo model=$(getprop ro.product.model); echo kind=$(getprop ro.build.characteristics)";

    static final int TV = 0, PHONE = 1, TABLET = 2;

    /** Shown as the card's name: the name its owner gave it, else "Maker Model". Never empty. */
    final String name;
    /** "Maker Model" when the name is something else; null when it would repeat the name. */
    final String model;
    final int kind;

    private AdbWho(String name, String model, int kind) { this.name = name; this.model = model; this.kind = kind; }

    /** ASK's output; null when it names nothing (not allowed, an empty answer). */
    static AdbWho parse(String out) {
        if (out == null) return null;
        String given = "", maker = "", brand = "", model = "", kind = "";
        for (String line : out.split("\n")) {
            int eq = line.indexOf('=');
            if (eq < 0) continue;
            String k = line.substring(0, eq).trim(), v = clean(line.substring(eq + 1));
            if (k.equals("name")) given = v; else if (k.equals("maker")) maker = v;
            else if (k.equals("brand")) brand = v; else if (k.equals("model")) model = v;
            else if (k.equals("kind")) kind = v;
        }
        if (maker.isEmpty()) maker = brand;
        String made = model.isEmpty() ? "" : starts(model, maker) || maker.isEmpty() ? model : cap(maker) + " " + model;
        if (given.isEmpty() && made.isEmpty()) return null;
        String name = given.isEmpty() ? made : given;
        String k = "," + kind.toLowerCase(java.util.Locale.ROOT) + ",";
        int what = k.contains(",tv,") ? TV : k.contains(",tablet,") ? TABLET : PHONE;
        return new AdbWho(name, made.isEmpty() || made.equalsIgnoreCase(name) ? null : made, what);
    }

    /** One line of plain text: no control characters, "null" (settings' word for unset) is nothing. */
    private static String clean(String s) {
        s = s.replaceAll("\\p{Cntrl}", " ").trim().replaceAll("\\s+", " ");
        if (s.equals("null") || s.equalsIgnoreCase("unknown")) return "";
        return s.length() > 48 ? s.substring(0, 48).trim() : s;
    }

    private static boolean starts(String model, String maker) {
        return !maker.isEmpty() && model.toLowerCase(java.util.Locale.ROOT).startsWith(maker.toLowerCase(java.util.Locale.ROOT));
    }

    /** "xiaomi" → "Xiaomi"; "TCL", "samsung" → "TCL", "Samsung". */
    private static String cap(String s) {
        return s.equals(s.toLowerCase(java.util.Locale.ROOT)) ? Character.toUpperCase(s.charAt(0)) + s.substring(1) : s;
    }
}
