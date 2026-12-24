// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.List;

/** JVM self-check of WifiAdb.java: Wireless debugging is never switched on without a yes. */
public final class WifiAdbCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS WifiAdbCheck " + WifiAdbCheck.checks + " " + WifiAdbCheck.failures)));
    }

    private static int checks, failures;

    private static void ok(String what, boolean yes) {
        checks++;
        if (!yes) { failures++; System.out.println("FAILED: " + what); }
    }

    private static final class Tv implements WifiAdb.Shell {
        String id = "abcd1234", on = "0", sdk = "34";
        boolean stubborn;
        int asks = -1;                                               // it asks on its own screen, answered after so many looks
        final List<String> ran = new ArrayList<>();
        @Override public String run(String c) {
            ran.add(c);
            if (c.equals(WifiAdb.WRITE)) { if (!stubborn) on = "1"; return ""; }
            if (asks > 0 && --asks == 0) on = "1";
            return "id=" + id + "\nsn=unknown\nsdk=" + sdk + "\non=" + on + "\n";
        }
        boolean written() { return ran.contains(WifiAdb.WRITE); }
        WifiAdb.Facts facts() { return new WifiAdb.Facts(run(WifiAdb.READ)); }
    }

    public static void main(String[] a) throws Exception {
        Tv tv = new Tv();
        WifiAdb w = new WifiAdb(null);
        String id = tv.facts().id;
        ok("a new TV is asked about", w.view(tv.facts()) == WifiAdb.ASK && w.asks(tv.facts()) && !w.owed(tv.facts()));
        w.switchOn(id, tv, 0);
        ok("no answer: nothing written", !tv.written());
        String saved = w.seen(id);
        w = new WifiAdb(saved);
        ok("asked once: the line doesn't come again, the connection screen still has it", !w.asks(tv.facts()) && w.view(tv.facts()) == WifiAdb.ASK);
        w = new WifiAdb(w.answer(id, false));
        w.switchOn(id, tv, 0);
        ok("no: never asked again, nothing written", !w.asks(tv.facts()) && w.view(tv.facts()) == WifiAdb.NO && !w.owed(tv.facts()) && !tv.written());
        w = new WifiAdb(w.answer(id, true));
        ok("changed to yes: owed", w.owed(tv.facts()));
        Tv other = new Tv();
        other.id = "ffff0000";
        ok("another TV at that address: nothing written", !w.switchOn(id, other, 0).id.equals(id) && !other.written());
        ok("yes: written, and on", Boolean.TRUE.equals(w.switchOn(id, tv, 0).on) && tv.written());
        w = new WifiAdb(w.done(id));
        ok("on, as allowed", w.view(tv.facts()) == WifiAdb.YES);
        tv.on = "0";
        ok("switched off on the TV since: stays off", w.view(tv.facts()) == WifiAdb.OFF && !w.owed(tv.facts()));
        w = new WifiAdb(w.answer(id, true));
        ok("allowed again", w.owed(tv.facts()));
        tv.stubborn = true;
        ok("the TV didn't let it", Boolean.FALSE.equals(w.switchOn(id, tv, 0).on));
        Tv slow = new Tv();
        w = new WifiAdb(w.answer(id, true));
        slow.stubborn = true; slow.asks = 5;
        ok("allowed on the TV's screen a little later", Boolean.TRUE.equals(w.switchOn(id, slow, 0).on));
        Tv on = new Tv();
        on.on = "1"; on.id = "12ab34cd";
        ok("on already: no question", new WifiAdb(null).view(on.facts()) == WifiAdb.ON && !new WifiAdb(null).asks(on.facts()));
        on.on = "0"; on.sdk = "29";
        ok("Android 10 has no such thing", new WifiAdb(null).view(on.facts()) == WifiAdb.NONE);
        on.sdk = "34"; on.on = "null";
        ok("a TV without the setting", new WifiAdb(null).view(on.facts()) == WifiAdb.NONE);
        on.on = "0"; on.id = "null";
        ok("a TV without an id is left alone", new WifiAdb(null).view(on.facts()) == WifiAdb.NONE && on.facts().id.isEmpty());
        for (String bad : new String[]{"[]", "{oops", "{\"" + id + "\":7}"}) ok("a broken file: asks, writes nothing", new WifiAdb(bad).asks(new Tv().facts()));
        ok("the id isn't kept as it is", !saved.contains("abcd1234") && saved.contains(id) && id.length() == 16);
        System.exit(failures == 0 ? 0 : 1);
    }
}
