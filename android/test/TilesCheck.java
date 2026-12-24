// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** JVM self-check of the app tiles' rule (Tiles.java), no TV needed:
 *    cd android && javac -d build/check src/app/fling/WebOsProto.java src/app/fling/SamsungProto.java \
 *      src/app/fling/Tiles.java src/app/fling/AppId.java src/app/fling/TvApps.java test/jvm/L.java test/TilesCheck.java \
 *      && java -ea -cp build/check app.fling.TilesCheck */
public final class TilesCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TilesCheck " + TilesCheck.checks + " " + TilesCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) {
        packages();
        kept();
        samsung();
        missing();
        seen();
        oneAppOneTile();
        differentApps();
        merged();
        order();
        System.out.println(failures == 0 ? "TilesCheck: all " + checks + " checks passed" : "TilesCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static void eq(String what, Object got, Object want) {
        check(what + " — got " + got + ", want " + want, want == null ? got == null : want.equals(got));
    }

    private static String[] t(String name, String link, String id) { return new String[]{name, link, id}; }

    private static String names(List<String[]> l) {
        StringBuilder b = new StringBuilder();
        for (String[] x : l) b.append(b.length() == 0 ? "" : ",").append(x[0]);
        return b.toString();
    }

    private static List<String[]> l(String[]... t) { return new java.util.ArrayList<>(Arrays.asList(t)); }

    private static String all(List<String[]> l) {
        StringBuilder b = new StringBuilder();
        for (String[] x : l) b.append(String.join("|", x)).append(';');
        return b.toString();
    }

    private static final String NF = "com.netflix.ninja", YT = "com.google.android.youtube.tv";

    /** The desktop's cases (TASK-FULL, appendix B), on the phone's tiles. */
    private static void oneAppOneTile() {
        String[] link = t("Netflix", "netflix://", ""), whole = t("Netflix", "netflix://", NF), pkg = t("Netflix", "", NF);
        eq("a link, then the same with its package", all(AppId.unique(l(link, whole))), all(l(whole)));
        eq("the package alone, then its link", all(AppId.unique(l(pkg, link))), all(l(whole)));
        eq("adding finds the one there", AppId.find(l(t("VLC", "", "org.videolan.vlc"), link), pkg), 1);
        String[] vlc = t("VLC", "", "org.videolan.vlc"), other = t("Other", "", "org.example.other");
        eq("a saved repeat", all(AppId.unique(l(vlc, vlc, other))), all(l(vlc, other)));
        List<String[]> many = l();
        for (int i = 0; i < 15; i++) many.add(vlc);
        many.add(other);
        eq("repeats don't push another app out of the limit", all(AppId.unique(many)), all(l(vlc, other)));
        eq("the TV names an app twice", AppId.unique(l(t("YouTube", "tizen:111299001912:2", ""), t("YouTube", "tizen:111299001912:2", ""))).size(), 1);
        eq("a Samsung's own id and the usual link", AppId.unique(l(t("YouTube", "vnd.youtube.launch://", YT), t("YouTube", "tizen:111299001912:2", ""))).size(), 1);
        eq("LG's id and the package", AppId.unique(l(t("Netflix", "", "netflix"), pkg)).size(), 1);
        eq("Fire TV's package of YouTube", AppId.unique(l(t("YouTube", "", "com.amazon.firetv.youtube"), t("YouTube", "", YT))).size(), 1);
        eq("a pair this TV's own tile confirms", AppId.unique(l(t("Foo", "foo://start", "com.foo.tv"), t("Foo", "foo://start", ""))).size(), 1);
        eq("nothing chosen stays nothing", AppId.unique(l()).size(), 0);
    }

    private static void differentApps() {
        eq("one title, two apps", AppId.unique(l(t("VLC", "", "org.videolan.vlc"), t("VLC", "", "org.example.other"))).size(), 2);
        eq("YouTube and YouTube Music", AppId.unique(l(t("YouTube", "", YT), t("YouTube", "", "com.google.android.youtube.tvmusic"))).size(), 2);
        eq("two titles of one app", AppId.unique(l(t("A", "netflix://title/1", NF), t("B", "netflix://title/2", NF), t("Netflix", "netflix://", NF))).size(), 3);
        eq("two profiles, by the parameters", AppId.unique(l(t("Me", "https://www.netflix.com/browse?p=1", ""), t("Kids", "https://www.netflix.com/browse?p=2", ""))).size(), 2);
        eq("a link two packages claim says nothing", AppId.unique(l(t("A", "https://tv.example/", "com.a.a"), t("B", "https://tv.example/", "com.b.b"), t("C", "https://tv.example/", ""))).size(), 3);
        eq("tiles that open nothing are not one app", AppId.unique(l(t("A", "", ""), t("B", "", ""))).size(), 2);
    }

    private static void merged() {
        List<String[]> was = l(t("Netflix", "netflix://", ""), t("VLC", "", "org.videolan.vlc"), t("Кино", "", NF));
        List<String[]> now = AppId.unique(was);
        eq("the first place, the person's own name, both ways to open", all(now), "Кино|netflix://|" + NF + ";VLC||org.videolan.vlc;");
        eq("once more changes nothing", all(AppId.unique(now)), all(now));
        eq("what was given is left as it was", was.get(0)[0], "Netflix");
        eq("the TV's own id is the one that opens", AppId.unique(l(t("YouTube", "vnd.youtube.launch://", ""), t("YouTube", "tizen:111299001912:2", ""))).get(0)[1], "tizen:111299001912:2");
    }

    private static void order() {
        List<String> n = new java.util.ArrayList<>(Arrays.asList("яблоко", "Ёлка", "Zoo", "apple", "Жук", "Élan"));
        n.sort(Tiles.names("ru"));
        eq("names in the language's order", n.indexOf("Ёлка") < n.indexOf("Жук") && n.indexOf("Жук") < n.indexOf("яблоко"), true);
        eq("whatever the case", n.indexOf("apple") < n.indexOf("Élan") && n.indexOf("Élan") < n.indexOf("Zoo"), true);
    }

    private static void packages() {
        StringBuilder full = new StringBuilder();
        for (int i = 0; i < 12; i++) full.append("package:com.example.app").append(i).append("\r\n");
        Set<String> s = Tiles.packages(full.toString());
        check("a whole list is read", s != null && s.size() == 12 && s.contains("com.example.app3"));
        eq("nothing", Tiles.packages(null), null);
        eq("an empty answer", Tiles.packages(""), null);
        eq("an error text", Tiles.packages("error: closed"), null);
        eq("a cut answer", Tiles.packages("package:com.a.b\npackage:com.c.d\npack"), null);
    }

    private static void kept() {
        List<String[]> tiles = Arrays.asList(t("YouTube", "vnd.youtube.launch://", "com.google.android.youtube.tv"),
                t("Netflix", "netflix://", "com.netflix.ninja"), t("Page", "https://example.com", ""), t("LG app", "", "netflix"));
        Set<String> tv = new HashSet<>(Arrays.asList("com.google.android.youtube.tv", "com.example.other"));
        eq("packages: the app the list lacks goes, a link and a foreign id stay", names(Tiles.kept(tiles, tv, true)), "YouTube,Page,LG app");
        eq("ids: only listed ones and links stay", names(Tiles.kept(tiles, tv, false)), "YouTube,Page");
        eq("everything listed: nothing goes", Tiles.kept(tiles, new HashSet<>(Arrays.asList("com.google.android.youtube.tv", "com.netflix.ninja", "netflix")), false).size(), 4);
        eq("no tiles", Tiles.kept(new ArrayList<>(), tv, true).size(), 0);
    }

    private static void samsung() {
        List<String[]> tv = Arrays.asList(
                new String[]{"Internet", "tizen:org.tizen.browser:4"},
                new String[]{"Prime Video", "tizen:3201512006785:2"},          // an older id: found by name
                new String[]{"Spotify - Music and Podcasts", "tizen:3201606009684:2"},
                new String[]{"YouTube Kids", "tizen:3201611010983:2"},
                new String[]{"YouTube", "tizen:111299001912:2"});
        List<String[]> auto = Tiles.samsungAuto(tv);
        eq("only well-known apps the TV listed, in the usual order", names(auto), "YouTube,Prime Video,Spotify - Music and Podcasts");
        eq("the TV's own link", auto.get(1)[1], "tizen:3201512006785:2");
        eq("no package", auto.get(0)[2], "");
        eq("the TV has not answered: no tiles", Tiles.samsungAuto(new ArrayList<>()).size(), 0);
        eq("none of the well-known ones", Tiles.samsungAuto(Arrays.asList(new String[][]{{"Internet", "tizen:org.tizen.browser:4"}})).size(), 0);

        List<String[]> saved = Arrays.asList(t("YouTube", "tizen:111299001912:2", ""), t("Gone", "tizen:3201999999999:2", ""),
                t("Netflix", "netflix://", "com.netflix.ninja"), t("Page", "https://example.com", ""));
        eq("only a tile of the TV's own list can go", names(Tiles.keptSamsung(saved, tv)), "YouTube,Netflix,Page");

        eq("a link's app", SamsungProto.knownId("netflix://"), "3201907018807");
        eq("a web address's app", SamsungProto.knownId("https://app.primevideo.com"), "3201910019365");
        eq("YouTube video", SamsungProto.knownId("https://youtu.be/abcdefghijk"), "111299001912");
        eq("no such app on a Samsung", SamsungProto.knownId("https://tubitv.com/"), null);
        eq("no link", SamsungProto.knownId(null), null);
    }

    /** Two lines of tiles, the rest behind "more"; nothing is hidden for a "more" that would hide nothing. */
    private static void seen() {
        eq("they fit with \"+\": all", Tiles.seen(5, 6, 3, 2, false), 5);
        eq("one too many: the last place is \"more\"", Tiles.seen(6, 7, 3, 2, false), 5);
        eq("many", Tiles.seen(24, 24, 4, 2, false), 7);
        eq("one line on a low screen", Tiles.seen(6, 7, 3, 1, false), 2);
        eq("opened: all", Tiles.seen(24, 24, 4, 2, true), 24);
        eq("none", Tiles.seen(0, 1, 4, 2, false), 0);
        for (int cols = 2; cols <= 5; cols++) for (int apps = 0; apps < 30; apps++) for (int lines = 1; lines <= 2; lines++) {
            int s = Tiles.seen(apps, apps + 1, cols, lines, false);
            if (s < 0 || s > apps || s == apps && apps + 1 > cols * lines || s < apps && s + 1 != cols * lines) check("cols " + cols + ", apps " + apps + ", lines " + lines + ": " + s, false);
        }
    }

    private static void missing() {
        check("no package", Tiles.missing("__END__\n"));
        check("the package is there", !Tiles.missing("package:/data/app/x/base.apk\n__END__\n"));
        check("a cut answer says nothing", !Tiles.missing(""));
        check("no answer says nothing", !Tiles.missing(null));
        eq("the command", Tiles.missingCommand("com.netflix.ninja"), "pm path com.netflix.ninja 2>/dev/null; echo __END__");
    }
}
