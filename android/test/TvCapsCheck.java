// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of what the chosen TV can do (TvCaps.java): each kind of TV in each state of its link.
 *  Run by test/run-checks.sh. */
public final class TvCapsCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TvCapsCheck " + TvCapsCheck.checks + " " + TvCapsCheck.failures)));
    }

    private static int failures, checks;

    private static void is(String what, TvCaps.Facts f, String want, String... ops) {
        for (String op : ops) {
            checks++;
            String got = TvCaps.state(f, op);
            if (!want.equals(got)) { failures++; System.out.println("FAIL " + what + ", " + op + ": " + got + ", want " + want); }
        }
    }

    private static void ok(String what, boolean yes) { checks++; if (!yes) { failures++; System.out.println("FAIL " + what); } }

    /** An Android TV: paired, its session up, seen as a Cast device, no debugging. */
    private static TvCaps.Facts tv() {
        TvCaps.Facts f = new TvCaps.Facts();
        f.reachable = true; f.paired = f.up = true; f.cast = true; f.castUp = true; f.adb = "closed";
        return f;
    }

    private static TvCaps.Facts own(String id) {
        TvCaps.Facts f = new TvCaps.Facts();
        f.link = id; f.reachable = true; f.linkState = "ready"; f.level = true; f.mac = () -> true;
        f.asks = id.equals("samsung") || id.equals("webos"); f.allowed = true;
        f.key = c -> id.equals("samsung") ? c != 222
                : id.equals("webos") ? c == 85 || WebOsProto.buttonFor(c) != null
                : id.equals("roku") ? NetTvProto.rokuKey(c) != null
                : id.equals("philips") ? NetTvProto.philipsKey(c) != null
                : c == 85 || NetTvProto.vieraKey(c) != null;
        return f;
    }

    public static void main(String[] a) {
        // nothing chosen: nothing to do it with
        TvCaps.Facts none = new TvCaps.Facts();
        none.chosen = false;
        is("no TV", none, "no", TvCaps.OPS);
        is("no facts", null, "no", TvCaps.OPS);
        is("an operation nobody knows", tv(), "no", "dance");

        // paired Android TV without debugging: everything a remote does; the rest says what is missing
        TvCaps.Facts f = tv();
        is("paired, no ADB", f, "yes", "remote", "apps", "volstep", "mute", "off", "on", "media", "cast", "sleep", "settings", "inputs");
        is("paired, no ADB", f, "ask", "adb");
        is("paired: a tuner, not said", f, "unknown", "channels");
        f.tuner = false;
        is("a box", f, "no", "inputs", "channels");
        f.tuner = true;
        is("a TV with a tuner", f, "yes", "inputs", "channels");
        f.adb = "ok";
        is("with debugging", f, "yes", "adb", "settings", "apps");
        f.reachable = false;
        is("went away", f, "down", TvCaps.OPS);
        f = tv(); f.up = false; f.castUp = false; f.cast = null; f.adb = "?"; f.reachable = null;
        is("just chosen, connecting", f, "unknown", TvCaps.OPS);
        f = tv(); f.cast = false; f.castUp = false;
        is("the remote works, the level isn't told", f, "unknown", "volume");
        f = tv(); f.up = f.paired = false;
        is("not paired", f, "ask", "remote", "off", "on", "sleep", "apps");
        is("not paired: Cast goes on", f, "yes", "cast", "volume", "volstep", "mute");
        f.adb = "ok";
        is("not paired, debugging drives it", f, "yes", "remote", "off", "sleep", "apps", "media");
        f = tv(); f.paired = f.up = false; f.adb = "unauthorized"; f.cast = false; f.noRemote = true;
        is("a box that asks about debugging", f, "ask", "remote", "adb", "off", "settings");
        is("and is no Cast device", f, "no", "cast");

        // a Chromecast: only sending to it
        f = tv(); f.paired = f.up = false; f.noRemote = true;
        is("Chromecast", f, "yes", "cast", "volume", "volstep", "mute");
        is("Chromecast", f, "no", "remote", "off", "on", "sleep", "adb", "settings", "inputs", "channels", "apps");
        is("Chromecast, nothing plays", f, "unknown", "media");
        f.playing = true;
        is("Chromecast plays", f, "yes", "media");
        f.reachable = false;
        is("Chromecast unplugged", f, "down", "cast", "media");
        ok("no timer for what can't be turned off", !TvCaps.can(tvNoRemote(), TvCaps.SLEEP) && !TvCaps.has(tvNoRemote(), TvCaps.SLEEP));

        for (String b : new String[]{"Chromecast", "Google TV Streamer", "SHIELD Android TV", "MiTV Stick", "Mi Box S", "MIBOX4", "MiTV-AESP0"}) ok("a box: " + b, TvCaps.box(b, null));
        for (String b : new String[]{"BRAVIA 4K VH2", "Xiaomi TV A2", "TCL Smart TV Pro", "Philips Google TV", "Boxer's TV", "Sonny"}) ok("a TV: " + b, !TvCaps.box(null, b));

        // Samsung, LG: allowed on the TV's screen
        for (String id : new String[]{"samsung", "webos"}) {
            f = own(id);
            is(id, f, "yes", "remote", "apps", "volstep", "mute", "inputs", "channels", "off", "on", "settings", "media", "cast", "sleep");
            is(id, f, "no", "adb");
            f.linkState = "waiting"; f.allowed = false;
            is(id + " asks", f, "ask", "remote", "off", "sleep", "apps", "inputs");
            f.linkState = "denied";
            is(id + " refused", f, "ask", "remote", "off", "sleep");
            f.linkState = ""; f.reachable = null;
            is(id + ", never allowed", f, "ask", "remote");
            f.allowed = true;
            is(id + ", connecting", f, "unknown", "remote", "off", "media", "cast");
            f.linkState = "offline"; f.reachable = false;
            is(id + " is off", f, "down", "remote", "off", "media", "cast", "sleep", "apps");
            is(id + " is off: Wake-on-LAN", f, "yes", "on");
            f.mac = () -> false;
            is(id + ", its card not known", f, "unknown", "on");
        }
        is("Samsung", own("samsung"), "yes", "volume");
        is("LG", own("webos"), "yes", "volume");
        f = own("samsung"); f.level = false;
        is("a Samsung that hasn't told its level", f, "unknown", "volume");
        f = own("samsung"); f.linkState = "denied";
        is("Samsung refused the remote: files still go (DLNA)", f, "yes", "cast");

        // plain HTTP
        is("Roku", own("roku"), "yes", "remote", "apps", "volstep", "mute", "channels", "off", "on", "media", "cast", "sleep");
        is("Roku", own("roku"), "no", "volume", "inputs", "settings", "adb");
        is("Philips", own("philips"), "yes", "remote", "volume", "volstep", "off", "on", "sleep", "media");
        is("Philips", own("philips"), "no", "cast", "apps", "settings", "adb");
        is("Viera", own("viera"), "yes", "remote", "volume", "inputs", "channels", "off", "cast", "settings", "media");
        is("Viera", own("viera"), "no", "on", "apps", "adb");

        // infrared
        f = new TvCaps.Facts(); f.ir = true; f.key = c -> c != 85;
        is("infrared", f, "yes", "remote", "volstep", "mute", "inputs", "channels", "off", "on");
        is("infrared", f, "no", "media", "cast", "apps", "volume", "sleep", "settings", "adb");

        // every operation has an answer for every kind of TV
        for (TvCaps.Facts x : new TvCaps.Facts[]{tv(), own("samsung"), own("webos"), own("roku"), own("philips"), own("viera"), f, none})
            for (String op : TvCaps.OPS) ok("an answer: " + op, java.util.Arrays.asList("yes", "unknown", "ask", "down", "no").contains(TvCaps.state(x, op)));
        System.exit(failures == 0 ? 0 : 1);
    }

    private static TvCaps.Facts tvNoRemote() { TvCaps.Facts f = tv(); f.paired = f.up = false; f.noRemote = true; return f; }
}
