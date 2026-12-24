// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.LinkedHashMap;

/** JVM self-check of "Check connection" (TvCheck): what is said, what is offered next, and that the report
 *  names nobody. Run by test/run-checks.sh. */
public final class TvCheckCheck {
    private static int failures, checks;

    private static void ok(String what, boolean yes) {
        checks++;
        if (!yes) { failures++; System.out.println("FAIL " + what); }
    }

    private static TvCheck.Facts tv(String link, int... open) {
        TvCheck.Facts f = new TvCheck.Facts();
        f.tv = new TvCaps.Facts();
        f.tv.link = link;
        f.ports = new LinkedHashMap<>();
        for (int p : link == null ? new int[]{6466, 8009, 5555} : new int[]{8002}) f.ports.put(p, false);
        for (int p : open) f.ports.put(p, true);
        return f;
    }

    private static TvCheck of(TvCheck.Facts f) { return new TvCheck(f, s -> s, "FlingPort 1.1.0"); }

    public static void main(String[] x) {
        TvCheck.Facts f = tv(null, 6466, 5555);
        f.tv.paired = f.tv.up = true;
        TvCheck c = of(f);
        ok("a paired Android TV: nothing to do: " + c.text, c.answers && c.next == TvCheck.NOTHING && c.text.contains("Работает: Пульт"));

        c = of(tv(null, 6466));
        ok("not paired: Pair", c.next == TvCheck.PAIR);

        f = tv(null, 8009);
        f.tv.noRemote = true; f.tv.cast = true; f.tv.adb = "closed";
        c = of(f);
        ok("a Chromecast without a remote is not offered Pair: " + c.next, c.answers && c.next != TvCheck.PAIR && c.next != TvCheck.ALLOW);

        f = tv("samsung", 8002);
        f.tv.asks = true; f.tv.linkState = "denied"; f.askText = "Allow";
        c = of(f);
        ok("a Samsung that refused: confirm on the TV", c.next == TvCheck.ALLOW && c.text.contains("Allow"));

        f = tv("samsung");
        f.tv.asks = f.tv.allowed = true; f.tv.linkState = "ready"; f.why = "off";
        c = of(f);
        ok("no door opens: away, whatever its link said before", !c.answers && c.next == TvCheck.RETRY && c.text.equals("off"));
        f.network = true;
        ok("the phone is on another network: that first", of(f).next == TvCheck.NETWORK);

        f = new TvCheck.Facts();
        f.tv = new TvCaps.Facts(); f.tv.ir = true; f.ports = new LinkedHashMap<>();
        c = of(f);
        ok("infrared never answers: not called away, not called answering: " + c.text, c.next == TvCheck.NOTHING && !c.text.contains("отвечает."));

        // every kind of TV: an answer, and a report with every operation and no address in it
        for (String k : new String[]{null, "samsung", "webos", "roku", "philips", "viera"}) {
            c = of(tv(k, k == null ? 6466 : 8002));
            boolean all = true;
            for (String op : TvCaps.OPS) all &= c.report.contains("\n" + op + ": ");
            ok(k + ": the report is whole", all && !c.text.isEmpty() && !c.text.contains("%s"));
            ok(k + ": no address, no MAC in it", !c.report.matches("(?s).*(\\d+\\.\\d+\\.\\d+\\.\\d+|([0-9a-f]{2}:){3}).*"));
        }
        System.out.println("CHECKS TvCheckCheck " + checks + " " + failures);
        if (failures > 0) System.exit(1);
    }
}
