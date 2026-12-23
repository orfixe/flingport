// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Which problems to tell the person about on the TV, and when. No Android in here:
 *  test/AgentCheck.java runs it on a plain JVM. */
final class Tell {
    /** The same problem again no sooner than this. */
    static final long AGAIN = 12 * 60 * 60 * 1000L;
    /** Memory and Wi-Fi come and go: only when they stay bad this long. */
    static final long STAYS = 9 * 60 * 1000L;

    static final String[] CODES = {"disk_low", "ram_low", "hot", "wifi_weak", "adb_off"};

    private final Map<String, Long> since = new HashMap<>();

    static int id(String code) {
        for (int i = 0; i < CODES.length; i++) if (CODES[i].equals(code)) return i;
        return -1;
    }

    /** The problems there are; `now`: a clock that only goes forward. */
    void look(List<String> problems, long now) {
        since.keySet().retainAll(problems);
        for (String c : problems) if (id(c) >= 0 && !since.containsKey(c)) since.put(c, now);
    }

    /** `told`: the wall clock when it was last told (0: never). A TV without a battery starts in the
     *  past until the network sets its clock: a time ahead of `wall` counts as long ago.
     *  With the screen off nobody would see it; over a film only heat is worth it. */
    boolean due(String code, long now, long wall, long told, boolean screenOn, boolean plays) {
        Long from = since.get(code);
        if (from == null || !screenOn || plays && !code.equals("hot")) return false;
        if ((code.equals("ram_low") || code.equals("wifi_weak")) && now - from < STAYS) return false;
        return told <= 0 || told > wall + 60000 || wall - told >= AGAIN;
    }
}
