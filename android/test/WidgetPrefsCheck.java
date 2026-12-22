// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of one home-screen widget's own setup (WidgetPrefs.java):
 *    cd android && javac -d build/check src/app/fling/WidgetPrefs.java test/WidgetPrefsCheck.java \
 *      && java -ea -cp build/check app.fling.WidgetPrefsCheck */
public final class WidgetPrefsCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS WidgetPrefsCheck " + WidgetPrefsCheck.checks + " " + WidgetPrefsCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    /** A widget nobody set up: the widget as it was before there was anything to set up. */
    private static boolean legacy(WidgetPrefs w) {
        return !w.pinned() && w.host.isEmpty() && w.name.isEmpty() && w.slot.equals("play") && w.power && w.seek && w.nav
                && w.apps.isEmpty() && w.showName && w.showVol && w.showLink && w.showApp
                && w.theme.equals("app") && w.accent.equals("app") && w.opacity == 100 && !w.compact;
    }

    public static void main(String[] a) {
        // nothing kept: as ever
        check("a new one is the old widget", legacy(new WidgetPrefs()));
        check("nothing kept is the old widget", legacy(WidgetPrefs.parse(null)) && legacy(WidgetPrefs.parse("")));
        check("the old widget keeps nothing", new WidgetPrefs().toString().isEmpty() && new WidgetPrefs().plain());
        check("it is for the TV chosen in the app", "192.168.50.7".equals(new WidgetPrefs().host("192.168.50.7")) && new WidgetPrefs().host(null) == null);

        // there and back
        WidgetPrefs w = new WidgetPrefs();
        w.host = "192.168.50.8";
        w.name = "Спальня; 50% = «тихо», a|b";
        w.slot = "mute";
        w.power = false;
        w.seek = false;
        w.nav = false;
        w.apps.add(new String[]{"YouTube", "", "com.google.android.youtube.tv"});
        w.apps.add(new String[]{"Кино, сериалы", "kino://open?a=1;b=2", ""});
        w.showName = false;
        w.showVol = false;
        w.showLink = false;
        w.showApp = false;
        w.theme = "dark";
        w.accent = "teal";
        w.opacity = 70;
        w.compact = true;
        WidgetPrefs r = WidgetPrefs.parse(w.toString());
        check("round trip: the line is the same again", r.toString().equals(w.toString()));
        check("round trip: the TV", r.pinned() && r.host.equals("192.168.50.8") && r.name.equals(w.name) && "192.168.50.8".equals(r.host("192.168.50.7")));
        check("round trip: the keys", r.slot.equals("mute") && !r.power && !r.seek && !r.nav);
        check("round trip: the apps, in order", r.apps.size() == 2 && r.apps.get(0)[0].equals("YouTube") && r.apps.get(0)[1].isEmpty()
                && r.apps.get(0)[2].equals("com.google.android.youtube.tv") && r.apps.get(1)[0].equals("Кино, сериалы")
                && r.apps.get(1)[1].equals("kino://open?a=1;b=2") && r.apps.get(1)[2].isEmpty());
        check("round trip: what shows", !r.showName && !r.showVol && !r.showLink && !r.showApp);
        check("round trip: the look", r.theme.equals("dark") && r.accent.equals("teal") && r.opacity == 70 && r.compact);
        check("set up is not plain", !r.plain());
        check("one line, no breaks", !w.toString().contains("\n"));
        check("a copy is equal and apart", w.copy().toString().equals(w.toString()) && w.copy().apps != w.apps);
        for (String slot : WidgetPrefs.SLOTS) { WidgetPrefs s = new WidgetPrefs(); s.slot = slot; check("slot " + slot, WidgetPrefs.parse(s.toString()).slot.equals(slot)); }
        for (String t : WidgetPrefs.THEMES) { WidgetPrefs s = new WidgetPrefs(); s.theme = t; check("theme " + t, WidgetPrefs.parse(s.toString()).theme.equals(t)); }
        for (String c : WidgetPrefs.ACCENTS) { WidgetPrefs s = new WidgetPrefs(); s.accent = c; check("accent " + c, WidgetPrefs.parse(s.toString()).accent.equals(c)); }
        for (int o : WidgetPrefs.OPACITY) { WidgetPrefs s = new WidgetPrefs(); s.opacity = o; check("opacity " + o, WidgetPrefs.parse(s.toString()).opacity == o); }
        WidgetPrefs one = new WidgetPrefs();
        one.showVol = false;
        check("one switch: only it is kept", one.toString().equals("hide=vol") && WidgetPrefs.parse("hide=vol").showName && !WidgetPrefs.parse("hide=vol").showVol);

        // what can't be read
        for (String junk : new String[]{";;;", "=", "===;;=", "slot", "slot=", "garbage", "\u0000\u0001", "%", "%%%", "host=%", "apps=|||,,,|", "hide=,,,",
                "{\"host\":\"192.168.50.9\"}", "opacity=abc;theme=;accent=;compact=", "apps=a|b", "apps=|x|y", "apps=name||"})
            check("junk is the old widget: " + junk.replaceAll("\\p{Cntrl}", "?"), legacy(WidgetPrefs.parse(junk)));
        WidgetPrefs odd = WidgetPrefs.parse("slot=rocket;theme=neon;accent=gold;opacity=73;compact=yes;hide=moon,vol;future=1;host= 192.168.50.9 ");
        check("an unknown key stays pause", odd.slot.equals("play"));
        check("an unknown theme and colour are the app's", odd.theme.equals("app") && odd.accent.equals("app"));
        check("an odd opacity goes to the nearest step", odd.opacity == 70 && WidgetPrefs.parse("opacity=0").opacity == 50 && WidgetPrefs.parse("opacity=999").opacity == 100
                && WidgetPrefs.parse("opacity=-5").opacity == 50);
        check("compact is 1 or nothing", !odd.compact);
        check("an unknown thing to hide hides nothing more", !odd.showVol && odd.showName && odd.power);
        check("the address is trimmed", odd.host.equals("192.168.50.9"));
        check("what was sanitised is written clean", WidgetPrefs.parse(odd.toString()).toString().equals(odd.toString()) && !odd.toString().contains("rocket"));
        check("a name without a TV is dropped", WidgetPrefs.parse("name=Bedroom").name.isEmpty() && WidgetPrefs.parse("name=Bedroom").plain());
        StringBuilder many = new StringBuilder("apps=");
        for (int i = 0; i < 9; i++) many.append(i > 0 ? "," : "").append("App").append(i).append("||pkg.app").append(i);
        check("four apps at most", WidgetPrefs.parse(many.toString()).apps.size() == WidgetPrefs.MAX_APPS);
        check("a control character in a name is not kept", !WidgetPrefs.parse("host=192.168.50.9;name=a%0Ab").name.contains("\n"));
        check("a very long name is cut", WidgetPrefs.parse("host=192.168.50.9;name=" + "x".repeat(500)).name.length() <= 60);
        check("the last word wins", WidgetPrefs.parse("slot=mute;slot=home").slot.equals("home"));

        // two widgets: two lines, two keys
        WidgetPrefs first = new WidgetPrefs(), second = new WidgetPrefs();
        first.host = "192.168.50.7";
        first.slot = "home";
        String firstLine = first.toString();
        second.host = "192.168.50.8";
        second.compact = true;
        check("the second's setup leaves the first's line alone", first.toString().equals(firstLine) && !first.toString().equals(second.toString()));
        check("each reads back its own", WidgetPrefs.parse(first.toString()).host.equals("192.168.50.7") && !WidgetPrefs.parse(first.toString()).compact
                && WidgetPrefs.parse(second.toString()).host.equals("192.168.50.8") && WidgetPrefs.parse(second.toString()).slot.equals("play"));
        WidgetPrefs parsed = WidgetPrefs.parse(firstLine);
        parsed.apps.add(new String[]{"A", "", "a.b"});
        check("one parsed from a line doesn't change another from the same line", WidgetPrefs.parse(firstLine).apps.isEmpty());
        check("a key per widget", WidgetPrefs.cfgKey(12).equals("wcfg_12") && !WidgetPrefs.cfgKey(12).equals(WidgetPrefs.cfgKey(13)));

        // what a TV said: the app's TV under the old names, another under its own
        check("the app's TV: the names as ever", WidgetPrefs.key("w_vol", "192.168.50.7", "192.168.50.7").equals("w_vol"));
        check("another TV: its address after the name", WidgetPrefs.key("w_vol", "192.168.50.8", "192.168.50.7").equals("w_vol@192.168.50.8"));
        check("no TV chosen in the app: every TV has its own", WidgetPrefs.key("w_host", "192.168.50.8", null).equals("w_host@192.168.50.8"));
        check("no TV at all: the old name", WidgetPrefs.key("w_say", null, "192.168.50.7").equals("w_say") && WidgetPrefs.key("w_say", null, null).equals("w_say"));
        check("two other TVs never share", !WidgetPrefs.key("w_on", "192.168.50.8", "192.168.50.7").equals(WidgetPrefs.key("w_on", "192.168.50.9", "192.168.50.7")));
        check("the address is read back from a key", "192.168.50.8".equals(WidgetPrefs.keyHost("w_vol@192.168.50.8")) && "ir:3".equals(WidgetPrefs.keyHost("w_say_at@ir:3")));
        check("the app's TV's keys have no address", WidgetPrefs.keyHost("w_vol") == null && WidgetPrefs.keyHost("w_tiles") == null);
        check("other settings are not state", WidgetPrefs.keyHost("wcfg_3") == null && WidgetPrefs.keyHost("name@home") == null && WidgetPrefs.keyHost(null) == null
                && WidgetPrefs.keyHost("wapps_192.168.50.8") == null);

        // each kind offers what its layout can do
        for (int k = WidgetPrefs.REMOTE; k <= WidgetPrefs.ONE; k++) check("every widget may have a TV of its own: " + k, WidgetPrefs.has(k, WidgetPrefs.O_TV));
        check("the accent key: where pause is not the point", WidgetPrefs.has(WidgetPrefs.REMOTE, WidgetPrefs.O_SLOT) && WidgetPrefs.has(WidgetPrefs.STRIP, WidgetPrefs.O_SLOT)
                && WidgetPrefs.has(WidgetPrefs.SMALL, WidgetPrefs.O_SLOT) && WidgetPrefs.has(WidgetPrefs.SQUARE, WidgetPrefs.O_SLOT)
                && !WidgetPrefs.has(WidgetPrefs.MEDIA, WidgetPrefs.O_SLOT) && !WidgetPrefs.has(WidgetPrefs.PAD, WidgetPrefs.O_SLOT));
        check("power can go where something is left", !WidgetPrefs.has(WidgetPrefs.ONE, WidgetPrefs.O_POWER) && !WidgetPrefs.has(WidgetPrefs.SMALL, WidgetPrefs.O_POWER)
                && WidgetPrefs.has(WidgetPrefs.PAD, WidgetPrefs.O_POWER));
        check("seeking is the player's, back and home the arrows'", WidgetPrefs.has(WidgetPrefs.MEDIA, WidgetPrefs.O_SEEK) && !WidgetPrefs.has(WidgetPrefs.REMOTE, WidgetPrefs.O_SEEK)
                && WidgetPrefs.has(WidgetPrefs.PAD, WidgetPrefs.O_NAV) && !WidgetPrefs.has(WidgetPrefs.MEDIA, WidgetPrefs.O_NAV));
        check("apps only for the apps", WidgetPrefs.has(WidgetPrefs.APPS, WidgetPrefs.O_APPS) && !WidgetPrefs.has(WidgetPrefs.REMOTE, WidgetPrefs.O_APPS));
        check("the volume widgets always show the level", !WidgetPrefs.has(WidgetPrefs.VOLUME, WidgetPrefs.O_VOL) && !WidgetPrefs.has(WidgetPrefs.SQUARE, WidgetPrefs.O_VOL)
                && WidgetPrefs.has(WidgetPrefs.STRIP, WidgetPrefs.O_VOL));
        check("the red key has no look to change", !WidgetPrefs.has(WidgetPrefs.ONE, WidgetPrefs.O_LOOK) && WidgetPrefs.has(WidgetPrefs.VOLUME, WidgetPrefs.O_LOOK));
        check("nothing for a widget that isn't one", !WidgetPrefs.has(-1, WidgetPrefs.O_TV) && !WidgetPrefs.has(9, WidgetPrefs.O_LOOK) && !WidgetPrefs.has(WidgetPrefs.REMOTE, 99));
    }
}
