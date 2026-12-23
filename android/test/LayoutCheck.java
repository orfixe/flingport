// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.Arrays;

/** JVM self-check of the remote's saved layout (RemoteLayout.java), no phone needed:
 *    cd android && javac -d build/check src/app/fling/RemoteLayout.java test/LayoutCheck.java \
 *      && java -ea -cp build/check app.fling.LayoutCheck
 *  Whatever is saved — by an older or newer FlingPort, or broken — loads into a layout with every
 *  block exactly once and only known blocks hidden. */
public final class LayoutCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS LayoutCheck " + LayoutCheck.checks + " " + LayoutCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) {
        RemoteLayout d = new RemoteLayout();
        check("default order", d.order.equals(RemoteLayout.BLOCKS));
        check("default shows all", d.hidden.isEmpty() && !d.linkAbove && d.cols == 0 && d.size == 1);

        for (String id : RemoteLayout.PRESETS) {
            RemoteLayout p = RemoteLayout.preset(id);
            check(id + " round trip", RemoteLayout.parse(p.toString()).toString().equals(p.toString()));
            check(id + " has every block", p.order.size() == RemoteLayout.BLOCKS.size() && p.order.containsAll(RemoteLayout.BLOCKS));
        }

        RemoteLayout x = RemoteLayout.parse("v9|order=type,ghost,apps,type,pad|hide=footer,credit,settings,help,tv,sleep|"
                + "link=above|cols=7|size=9|preset=weird|future=1");
        check("unknown blocks dropped, missing back", x.order.size() == RemoteLayout.BLOCKS.size() && x.order.containsAll(RemoteLayout.BLOCKS));
        check("kept order first", x.order.get(0).equals("type") || x.order.indexOf("type") < x.order.indexOf("pad"));
        check("locked things can't be hidden", x.hidden.equals(new java.util.LinkedHashSet<>(Arrays.asList("sleep"))));
        check("bad numbers to defaults", x.cols == 0 && x.size == 1 && x.linkAbove);
        check("unknown preset is custom", x.preset.equals("custom"));

        for (String junk : new String[]{null, "", "garbage", "{\"order\":[1,2]}", "v1|||==|order=", "v1|order=,,,|hide=,"}) {
            RemoteLayout j = RemoteLayout.parse(junk);
            check("junk " + junk, j.order.size() == RemoteLayout.BLOCKS.size() && j.order.containsAll(RemoteLayout.BLOCKS));
        }

        RemoteLayout m = new RemoteLayout();
        check("first can't go up", !m.move("apps", -1));
        check("moves down", m.move("apps", 1) && m.order.get(1).equals("apps") && m.preset.equals("custom"));
        check("last can't go down", !m.move(m.order.get(m.order.size() - 1), 1));
        m.setHidden("footer", true);
        check("setHidden ignores unknown", !m.hides("footer"));
        check("moved back is classic again", m.move("apps", -1) && m.preset.equals("classic") && m.same(new RemoteLayout()));

        // presets give their values; the default is today's layout
        RemoteLayout cl = RemoteLayout.preset("classic");
        check("classic is the default", cl.same(new RemoteLayout()) && cl.toString().equals(new RemoteLayout().toString()));
        check("default saves as classic", new RemoteLayout().toString().equals(
                "v1|order=apps,modes,pad,volume,sliders,custom,sleep,type|hide=|link=below|cols=0|size=1|preset=classic"));
        RemoteLayout co = RemoteLayout.preset("compact");
        check("compact: small keys, 4 tiles, fewer blocks", co.size == 0 && co.cols == 4 && co.hides("sliders") && co.hides("sleep") && !co.hides("pad"));
        RemoteLayout lg = RemoteLayout.preset("large");
        check("large: big keys, 3 tiles, pad first", lg.size == 2 && lg.cols == 3 && lg.order.get(0).equals("pad") && lg.hides("modes"));
        check("sizes grow", RemoteLayout.SIZE[0] < RemoteLayout.SIZE[1] && RemoteLayout.SIZE[1] == 1f && RemoteLayout.SIZE[1] < RemoteLayout.SIZE[2]);
        check("unknown preset is classic", RemoteLayout.preset("nope").preset.equals("classic"));

        // tiles per row and key size by hand
        RemoteLayout t = new RemoteLayout();
        t.setCols(5);
        check("5 tiles", t.cols == 5 && t.preset.equals("custom") && RemoteLayout.parse(t.toString()).cols == 5);
        t.setCols(7);
        check("bad tiles: auto", t.cols == 0 && t.preset.equals("classic"));
        t.setSize(2);
        check("L keys", t.size == 2 && t.preset.equals("custom"));
        t.setSize(-3);
        check("bad size: M", t.size == 1 && t.preset.equals("classic"));
        for (int c : RemoteLayout.COLS) {
            RemoteLayout u = new RemoteLayout();
            u.setCols(c);
            check("cols " + c + " round trip", RemoteLayout.parse(u.toString()).cols == c);
        }
        check("cols 2 dropped", RemoteLayout.parse("v1|cols=2|preset=custom").cols == 0);

        // a hand-made layout equal to a preset is named after it
        RemoteLayout h = new RemoteLayout();
        RemoteLayout target = RemoteLayout.preset("compact");
        h.order.clear();
        h.order.addAll(target.order);
        h.hidden.addAll(target.hidden);
        h.setSize(target.size);
        h.setCols(target.cols);
        check("settles to compact", h.preset.equals("compact"));

        // order: saved, read back, every block once
        RemoteLayout o = new RemoteLayout();
        o.move("type", -1); o.move("type", -1); o.setHidden("apps", true); o.setHidden("link", true); o.linkAbove = true; o.settle();
        RemoteLayout back = RemoteLayout.parse(o.toString());
        check("custom order round trip", back.order.equals(o.order) && back.hidden.equals(o.hidden) && back.linkAbove && back.preset.equals("custom"));
        check("type moved up two", o.order.indexOf("type") == RemoteLayout.BLOCKS.size() - 3);
        check("a saved preset ignores stale fields", RemoteLayout.parse("v1|order=type,apps|cols=5|size=0|preset=classic").same(new RemoteLayout()));
        check("arranged by hand: asked before it goes", o.byHand() && back.byHand());
        check("a preset: nothing to ask", !new RemoteLayout().byHand() && !RemoteLayout.preset("compact").byHand() && !h.byHand());
        o.setHidden("link", false);
        check("link shown again", !o.hides("link"));
        for (String id : RemoteLayout.HIDABLE) {                       // the board's minus, a restart, "Add"
            RemoteLayout b = RemoteLayout.preset("compact"), was = b.copy();
            boolean hid = b.hides(id);
            b.setHidden(id, !hid);
            b = RemoteLayout.parse(b.toString());
            check(id + ": kept over a restart", b.hides(id) != hid && b.preset.equals("custom") && b.visible().contains(id) == hid);
            b.setHidden(id, hid);
            check(id + ": back in its old place", b.same(was) && b.visible().equals(was.visible()) && b.preset.equals("compact"));
        }

        // dragged on the picture of the remote: only what is shown moves, a hidden block keeps its place
        RemoteLayout d2 = new RemoteLayout();
        d2.setHidden("modes", true);
        java.util.List<String> seen = d2.visible();
        check("the link card is last", seen.size() == 8 && seen.get(7).equals("link") && !seen.contains("modes"));
        seen.remove("volume"); seen.add(0, "volume");
        d2.arrange(seen);
        check("volume first, modes second as before", d2.order.get(0).equals("volume") && d2.order.get(1).equals("modes")
                && d2.order.get(2).equals("apps") && d2.visible().equals(seen) && d2.preset.equals("custom"));
        seen.remove("link"); seen.add(0, "link");
        d2.arrange(seen);
        check("link above", d2.linkAbove && d2.visible().equals(seen) && RemoteLayout.parse(d2.toString()).visible().equals(seen));
        String kept = d2.toString();
        d2.arrange(java.util.Arrays.asList("link", "volume", "apps"));
        check("an incomplete order changes nothing", d2.toString().equals(kept));
        RemoteLayout only = new RemoteLayout();
        for (String id : RemoteLayout.BLOCKS) only.setHidden(id, true);
        only.arrange(only.visible());
        check("the link card alone", only.visible().size() == 1 && only.order.equals(RemoteLayout.BLOCKS));

        System.out.println(checks + " checks, " + failures + " failed");
        if (failures > 0) System.exit(1);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }
}
