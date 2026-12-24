// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** The text of a Samsung TV's app messages on its remote channel (Samsung.java), no Android in
 *  it: the request for the installed apps, its answer, a tile's link and the launch message.
 *  Checked on a plain JVM by test/SamsungCheck.java. */
final class SamsungProto {
    private SamsungProto() {}

    /** A key that switches there and back: sent twice, it undoes itself. */
    static final String POWER_CLICK = "{\"method\":\"ms.remote.control\",\"params\":{\"Cmd\":\"Click\",\"DataOfCmd\":\"KEY_POWER\","
            + "\"Option\":\"false\",\"TypeOfRemote\":\"SendRemoteKey\"}}";

    static boolean switches(String message) { return message.contains("\"KEY_POWER\"") || message.contains("\"KEY_MUTE\""); }

    /** A tile of one of the TV's own apps: tizen:<appId>:<type>. */
    static final String TIZEN = "tizen:";
    static final String APPS_EVENT = "ed.installedApp.get";
    private static final String ID = "[A-Za-z0-9_.\\-]{1,120}";
    private static final int MAX_APPS = 500;

    static String appsRequest() {
        return WebOsProto.Json.str(WebOsProto.map("method", "ms.channel.emit",
                "params", WebOsProto.map("event", APPS_EVENT, "to", "host")));
    }

    /** {name, appId, type} of each app in the TV's answer, in its order; null when the message is not that answer. */
    static List<String[]> apps(String text) {
        Map<String, Object> m = WebOsProto.Json.obj(WebOsProto.Json.parse(text));
        if (!APPS_EVENT.equals(m.get("event"))) return null;
        List<String[]> out = new ArrayList<>();
        java.util.Set<String> ids = new java.util.HashSet<>();     // an app said twice counts once in MAX_APPS
        Object list = WebOsProto.Json.obj(m.get("data")).get("data");
        if (!(list instanceof List)) return out;
        for (Object o : (List<?>) list) {
            Map<String, Object> a = WebOsProto.Json.obj(o);
            String id = WebOsProto.Json.str(a, "appId"), name = WebOsProto.Json.str(a, "name").trim();
            if (name.isEmpty() || !id.matches(ID) || !ids.add(id)) continue;
            long type = WebOsProto.Json.num(a, "app_type", 2);
            out.add(new String[]{name, id, String.valueOf(type > 0 && type < 100 ? type : 2)});
            if (out.size() >= MAX_APPS) break;
        }
        return out;
    }

    /** Store apps every Samsung region has under one id: {appId, words of a link that mean it,
     *  names the TV may list it under (lower case, letters and digits only)}. */
    static final String[][] KNOWN = {
            {"111299001912", "youtube,youtu.be", "youtube"},
            {"3201907018807", "netflix", "netflix"},
            {"3201910019365", "primevideo,amazon", "primevideo,amazonprimevideo"},
            {"3201901017640", "disney", "disney,disneyplus"},
            {"3201606009684", "spotify", "spotify,spotifymusicandpodcasts"},
            {"3201512006963", "plex", "plex"},
    };

    /** The Samsung app an Android app's link or a web address means, or null. */
    static String knownId(String link) {
        if (link == null) return null;
        String s = link.toLowerCase(java.util.Locale.ROOT);
        for (String[] k : KNOWN) for (String w : k[1].split(",")) if (s.contains(w)) return k[0];
        return null;
    }

    static String link(String appId, int type) { return TIZEN + appId + ":" + (type > 0 ? type : 2); }

    /** {appId, type} of a tile made from the TV's own list, else null. */
    static String[] parseLink(String link) {
        if (link == null || !link.startsWith(TIZEN)) return null;
        String rest = link.substring(TIZEN.length()), id = rest, type = "2";
        int colon = rest.lastIndexOf(':');
        if (colon >= 0) { id = rest.substring(0, colon); type = rest.substring(colon + 1); }
        if (!id.matches(ID)) return null;
        return new String[]{id, type.matches("[1-9]\\d?") ? type : "2"};
    }

    /** Type 4 is the TV's own program (the browser), anything else a store app. */
    static String launch(String appId, int type, String meta) {
        return WebOsProto.Json.str(WebOsProto.map("method", "ms.channel.emit",
                "params", WebOsProto.map("event", "ed.apps.launch", "to", "host",
                        "data", WebOsProto.map("appId", appId, "action_type", type == 4 ? "NATIVE_LAUNCH" : "DEEP_LINK",
                                "metaTag", meta == null ? "" : meta))));
    }
}
