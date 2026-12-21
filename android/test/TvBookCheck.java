// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import org.json.JSONObject;

import java.util.Arrays;
import java.util.Collections;
import java.util.Map;

/** JVM self-check of the saved TVs with a remote of their own (TvBook.java): taking one off the list,
 *  a new address, two TVs of one model. Run by test/run-checks.sh (org.json: test/jvm/switch). */
public final class TvBookCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TvBookCheck " + TvBookCheck.checks + " " + TvBookCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static JSONObject tv(String host, String key, String id) throws Exception {
        return new JSONObject().put("name", "TV").put("model", "QE55").put("host", host).put(key, id);
    }

    private static final String A = "a4:30:7a:11:22:33", B = "a4:30:7a:11:22:44";

    public static void main(String[] x) throws Exception {
        // taken off the list
        String two = TvBook.put(TvBook.put("[]", tv("10.0.0.5", "mac", A), "mac"), tv("10.0.0.6", "mac", B), "mac");
        TvBook.Hosts hosts = new TvBook.Hosts();
        check("both saved", hosts.has(two, "10.0.0.5") && hosts.has(two, "10.0.0.6"));
        String one = TvBook.without(two, "10.0.0.5");
        check("removed, the other stays", !hosts.has(one, "10.0.0.5") && hosts.has(one, "10.0.0.6"));
        check("removing an unknown address changes nothing", TvBook.without(one, "10.0.0.99").equals(one));
        check("removed: chosen again by nobody", TvBook.follow("10.0.0.6", TvBook.id(A), TvBook.ids(one, "mac")) == null);
        check("found again: listed again", hosts.has(TvBook.put(one, tv("10.0.0.5", "mac", A), "mac"), "10.0.0.5"));
        check("another TV removed: the choice stays", "h1".equals(TvBook.chosenAfter("h2", "h1", Arrays.asList("h1"))));
        check("the chosen one removed: no other is chosen", TvBook.chosenAfter("h1", "h1", Arrays.asList("h2", "h3")) == null);
        check("the only one removed: none", TvBook.chosenAfter("h1", "h1", Collections.emptyList()) == null);

        // an LG saved on someone else's Wi-Fi, an Android TV at that address at home
        String lg = TvBook.put("[]", tv("192.168.1.20", "uuid", "0f3b9c1e-1111-2222-3333-a43111aabbcc"), "uuid");
        check("stale: driven as an LG before", hosts.has(lg, "192.168.1.20"));
        check("stale: not after", !hosts.has(TvBook.without(lg, "192.168.1.20"), "192.168.1.20"));
        check("stale: the Android TV there stays chosen",
                "192.168.1.20".equals(TvBook.chosenAfter("192.168.1.20", "192.168.1.20", Arrays.asList("192.168.1.7", "192.168.1.20"))));

        // a new address
        String moved = TvBook.put(one, tv("10.0.0.9", "mac", B.toUpperCase()), "mac");
        Map<String, String> ids = TvBook.ids(moved, "mac");
        check("moved: one entry", ids.size() == 1 && ids.containsKey("10.0.0.9"));
        check("moved: the choice follows", "10.0.0.9".equals(TvBook.follow("10.0.0.6", TvBook.id(B), ids)));
        check("moved: already there", TvBook.follow("10.0.0.9", TvBook.id(B), ids) == null);
        check("nothing known about the chosen one", TvBook.follow("10.0.0.6", null, ids) == null);
        JSONObject renewed = new JSONObject().put("host", "192.168.1.31").put("uuid", "0f3b9c1e-1111-2222-3333-a43111aabbcc");
        String lg2 = TvBook.put(lg.replace("\"model\"", "\"mac\":\"" + A + "\",\"model\""), renewed, "uuid", "name", "model", "uuid", "mac");
        check("moved: what the TV didn't say stays", lg2.contains(A) && lg2.contains("QE55") && !lg2.contains("192.168.1.20"));

        // Roku, Philips: what is known of the TV besides its name
        String ph = TvBook.put("[]", tv("10.0.0.7", "mac", A).put("api", "5").put("mac2", B), "mac");
        String ph2 = TvBook.put(ph, tv("10.0.0.8", "mac", A), "mac", "name", "model", "mac", "mac2", "api");
        check("Philips at a new address: one entry, its API stays", TvBook.ids(ph2, "mac").size() == 1 && ph2.contains("10.0.0.8") && !ph2.contains("10.0.0.7") && ph2.contains("api") && ph2.contains(B));
        String mute = TvBook.put(ph, tv("10.0.0.7", "mac", ""), "mac", "name", "model", "mac", "mac2", "api");
        check("asked without an answer about its card: still known", TvBook.id(A).equals(TvBook.ids(mute, "mac").get("10.0.0.7")));

        // two TVs of one model and name
        ids = TvBook.ids(two, "mac");
        check("one model: two entries", ids.size() == 2);
        check("one model: the choice stays", TvBook.follow("10.0.0.5", TvBook.id(A), ids) == null);
        check("one model, the chosen one away: never the other", TvBook.follow("10.0.0.5", TvBook.id(A), TvBook.ids(one, "mac")) == null);
        String swap = TvBook.put(two, tv("10.0.0.5", "mac", B), "mac");       // the router swapped their addresses
        check("swapped, half known: stay", TvBook.follow("10.0.0.5", TvBook.id(A), TvBook.ids(swap, "mac")) == null);
        swap = TvBook.put(swap, tv("10.0.0.6", "mac", A), "mac");
        check("swapped: the choice goes with its TV", "10.0.0.6".equals(TvBook.follow("10.0.0.5", TvBook.id(A), TvBook.ids(swap, "mac"))));
        String none = TvBook.put(TvBook.put("[]", tv("10.0.0.5", "mac", ""), "mac"), tv("10.0.0.6", "mac", ""), "mac");
        check("no MAC: two entries, none to follow", hosts.has(none, "10.0.0.5") && hosts.has(none, "10.0.0.6") && TvBook.ids(none, "mac").isEmpty());
        String zero = "00:00:00:00:00:00";
        none = TvBook.put(TvBook.put("[]", tv("10.0.0.5", "mac", zero), "mac"), tv("10.0.0.6", "mac", zero), "mac");
        check("a placeholder MAC is no MAC", hosts.has(none, "10.0.0.5") && TvBook.ids(none, "mac").isEmpty());
        check("ids", TvBook.id("none") == null && TvBook.id(null) == null && TvBook.id("02:00:00:00:00:00") == null && TvBook.id("uuid:" + A).equals(A));
    }
}
