// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/** "Optimise TV" when the connection breaks in the middle: what the TV had before can always be put back.
 *  Sources: TvCleanup.java and test/jvm; the TV, the texts and the lists are stand-ins below. */
final class TvCleanupCheck {
    private static int run, failed;

    private static void is(String what, Object got, Object want) {
        run++;
        if (!want.equals(got)) { failed++; System.out.println("FAIL " + what + ": " + got + ", not " + want); }
    }

    private static final String K = "Demo|Box|ABC123", PKG = "com.google.android.leanbacklauncher.recommendations";
    private static final List<String> NONE = new ArrayList<>(), ONE = Collections.singletonList(PKG);

    private static TvCleanup.Detection seen(AdbLink tv) {
        TvCleanup.Detection d = new TvCleanup.Detection();
        d.key = K;
        d.anim.putAll(tv.anim);
        TvCleanup.Offer o = new TvCleanup.Offer();
        o.pkg = PKG;
        d.offers.add(o);
        return d;
    }

    /** As CleanupActivity does it. */
    private static void disable(Context c, AdbLink tv, TvCleanup.Detection d, boolean app, boolean anim) {
        List<String> had = TvCleanup.mine(c, K);
        boolean hadAnim = !TvCleanup.anim(c, K).isEmpty();
        TvCleanup.note(c, K, app ? ONE : NONE);
        if (anim) TvCleanup.animNote(c, d);
        List<TvCleanup.Result> res = new ArrayList<>(), a = new ArrayList<>();
        if (tv == null) {                                            // no connection at all
            if (app) res.add(new TvCleanup.Result(PKG, false, "?"));
            if (anim) a.add(new TvCleanup.Result("", false, ""));
        } else {
            if (app) res.add(TvCleanup.disable(tv, d, PKG));
            if (anim) a.addAll(TvCleanup.animApply(tv));
        }
        TvCleanup.settle(c, K, res, a, had, hadAnim);
    }

    public static void main(String[] x) {
        Context c = new Context();
        AdbLink tv = new AdbLink();
        Map<String, String> old = new TreeMap<>(tv.anim);
        TvCleanup.Detection d = seen(tv);
        tv.cut = 1;
        disable(c, tv, d, false, true);
        is("the first speed is changed", tv.anim.get("window_animation_scale"), "0.5");
        is("the answer is lost: kept", new TreeMap<>(TvCleanup.anim(c, K)), old);
        disable(c, null, d, false, true);
        is("a second try without a TV: kept", new TreeMap<>(TvCleanup.anim(c, K)), old);
        tv.cut = 0;
        tv.hush = true;
        is("cut off while putting back", TvCleanup.animRestore(tv, TvCleanup.anim(c, K)), false);
        tv.hush = false;
        is("put back", TvCleanup.animRestore(tv, TvCleanup.anim(c, K)), true);
        is("as before", tv.anim, old);

        c = new Context();
        tv = new AdbLink();
        tv.cut = 1;
        disable(c, tv, d, true, false);
        is("the app is off", tv.off, ONE);
        disable(c, null, d, true, false);
        is("a second try without a TV: the app is kept", TvCleanup.mine(c, K), ONE);

        c = new Context();
        tv = new AdbLink();
        tv.refuse = true;
        disable(c, tv, d, true, true);
        is("refused: no app to restore", TvCleanup.mine(c, K), NONE);
        is("refused: no speeds to restore", TvCleanup.anim(c, K).isEmpty(), true);
        is("refused while putting back", TvCleanup.animRestore(tv, old), false);
        disable(c, null, d, true, true);
        is("no TV: no app to restore", TvCleanup.mine(c, K), NONE);
        is("no TV: no speeds to restore", TvCleanup.anim(c, K).isEmpty(), true);

        c = new Context();
        tv = new AdbLink();
        disable(c, tv, d, true, true);
        is("done: to restore", TvCleanup.mine(c, K).size() + TvCleanup.anim(c, K).size(), 4);
        System.out.println("CHECKS TvCleanupCheck " + run + " " + failed);
    }
}

/** The TV. `cut`: the connection breaks at this change, made but not answered; `hush`: ends without a word; `refuse`: says no. */
final class AdbLink {
    final Map<String, String> anim = new TreeMap<>();
    final List<String> off = new ArrayList<>();
    int cut, changes;
    boolean refuse, hush;

    AdbLink() {
        anim.put("window_animation_scale", "1.0");
        anim.put("transition_animation_scale", "0.75");
        anim.put("animator_duration_scale", "null");
    }

    String shell(String command, long ms) throws IOException {
        if (cut > 0 && changes >= cut) throw new IOException("ADB connection closed");
        if (hush) return "";
        String end = "";
        if (command.endsWith("; echo __DONE__")) { end = "__DONE__\n"; command = command.substring(0, command.indexOf(';')); }
        if (refuse) return "java.lang.SecurityException: no\n" + end;
        String[] w = command.split(" ");
        String out = "";
        if (command.startsWith("settings put global ")) anim.put(w[3], w[4]);
        else if (command.startsWith("settings delete global ")) { anim.put(w[3], "null"); out = "Deleted 1 rows\n"; }
        else if (command.startsWith("pm disable-user ")) { off.add(w[4]); out = "Package " + w[4] + " new state: disabled-user\n"; }
        else throw new IOException("unexpected: " + command);
        if (++changes == cut) throw new IOException("ADB connection closed");
        return out + end;
    }
}

final class Guard {
    static byte[] asset(Context c, String name) { return new byte[0]; }
}

final class L {
    static boolean english() { return true; }
}
