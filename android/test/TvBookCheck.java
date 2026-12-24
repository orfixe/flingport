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

        // the sleep timer: hours later the same TV, never the one that got its address
        java.util.Map<String, String> at = new java.util.HashMap<>();
        at.put("h1", "lg:a"); at.put("h2", "lg:b");
        check("later: still there", "h1".equals(TvBook.target("h1", "lg:a", at)));
        check("later: it moved, and so does the command", "h2".equals(TvBook.target("h1", "lg:b", at)));
        check("later: another TV has the address: nothing is sent", TvBook.target("h1", "lg:c", at) == null);
        check("later: not listed any more: the address as set", "h3".equals(TvBook.target("h3", "lg:c", at)));
        check("later: a TV that says no id: the address as set", "h1".equals(TvBook.target("h1", null, at)));

        // one TV, one entry: an LG that didn't say its uuid this time, on its other network card
        JSONObject cable = tv("10.0.0.5", "uuid", "0f3b9c1e-1111-2222-3333-a43111aabbcc").put("mac", "a4:31:11:aa:bb:cc").put("mac2", "a4:31:11:aa:bb:cd");
        String both = TvBook.put(TvBook.put("[]", cable, "uuid"), tv("10.0.0.7", "mac", "a4:31:11:aa:bb:cd"), "uuid", "uuid", "mac2");
        check("one TV by its other card: one entry " + both, new org.json.JSONArray(both).length() == 1 && TvBook.ids(both, "uuid").containsKey("10.0.0.7"));
        String apart = TvBook.put(TvBook.put("[]", cable, "uuid"), tv("10.0.0.7", "uuid", "0f3b9c1e-1111-2222-3333-a43111aabbdd"), "uuid");
        check("two uuids: two TVs", new org.json.JSONArray(apart).length() == 2);
        apart = TvBook.put(TvBook.put("[]", tv("h1", "name", "LG").put("model", "C1"), "uuid"), tv("h2", "name", "LG").put("model", "C1"), "uuid");
        check("one name and model, no id: two TVs", new org.json.JSONArray(apart).length() == 2);

        // widgets, given names and the timer follow every TV that moved, also two that changed places
        java.util.Map<String, String> then = new java.util.LinkedHashMap<>(), now = new java.util.LinkedHashMap<>();
        then.put("h1", "lg:a"); then.put("h2", "lg:b"); then.put("h3", "lg:c"); then.put("h5", "lg:gone");
        now.put("h2", "lg:a"); now.put("h1", "lg:b"); now.put("h3", "lg:c");
        String w1 = "h1", w2 = "h2", w3 = "h3", w5 = "h5";
        for (String[] m : TvBook.steps(TvBook.moves(then, now))) {
            if (w1.equals(m[0])) w1 = m[1];
            if (w2.equals(m[0])) w2 = m[1];
            if (w3.equals(m[0])) w3 = m[1];
            if (w5.equals(m[0])) w5 = m[1];
        }
        check("changed places: each follows its TV: " + w1 + " " + w2, w1.equals("h2") && w2.equals("h1"));
        check("one that stayed, and one that is gone, stay", w3.equals("h3") && w5.equals("h5"));

        java.util.Map<String, String> listed = java.util.Collections.singletonMap("h1", "id1");
        check("the same Cast id at its address from away: not a second card", TvBook.twice("100.64.0.9", "id1", "h1", listed));
        check("chosen: stays", !TvBook.twice("100.64.0.9", "id1", "100.64.0.9", listed));
        check("another id: stays", !TvBook.twice("100.64.0.9", "id2", "h1", listed));
        check("no id: stays", !TvBook.twice("100.64.0.9", null, "h1", listed));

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
