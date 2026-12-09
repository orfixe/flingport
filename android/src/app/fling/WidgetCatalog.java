// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** desktop/mm/modules/catalog.json: what the modules that come with Flingport are called and start with
 *  (bundled_start on the PC). Flingport's own are in own.json beside it. Plain Java: test/WidgetCheck.java. */
final class WidgetCatalog {
    static final class Entry {
        String title;
        Map<String, Object> config = new LinkedHashMap<>();
        int height;
        /** It can't work without these: ticked when it is added. */
        final Set<String> hosts = new LinkedHashSet<>();
        /** Its code names these but doesn't need them: not offered. */
        final Set<String> notNeeded = new LinkedHashSet<>();
    }

    static final Entry NONE = new Entry();

    private WidgetCatalog() {}

    /** By module name; lang: "ru" or "en". Empty when the text isn't a catalogue. */
    static Map<String, Entry> read(String json, String lang) {
        Map<String, Entry> out = new LinkedHashMap<>();
        Object l = WebOsProto.Json.obj(WebOsProto.Json.parse(json)).get("modules");
        for (Object o : l instanceof List ? (List<?>) l : Collections.emptyList()) {
            Map<String, Object> m = WebOsProto.Json.obj(o);
            if (!(m.get("module") instanceof String)) continue;
            Entry e = new Entry();
            Object title = pick(m.get("title"), lang);
            e.title = title instanceof String ? (String) title : null;
            e.config = WebOsProto.Json.obj(pick(m.get("config"), lang));
            e.height = WidgetStore.height(WebOsProto.Json.num(m, "height", 0));
            hosts(m.get("hosts"), e.hosts);
            hosts(m.get("hostsNotNeeded"), e.notNeeded);
            out.put((String) m.get("module"), e);
        }
        return out;
    }

    private static Object pick(Object o, String lang) {
        Map<String, Object> m = WebOsProto.Json.obj(o);
        return m.get(lang) != null ? m.get(lang) : m.get("en");
    }

    private static void hosts(Object o, Set<String> into) {
        if (o instanceof List) for (Object h : (List<?>) o) if (h instanceof String && WidgetRules.publicName((String) h)) into.add((String) h);
    }
}
