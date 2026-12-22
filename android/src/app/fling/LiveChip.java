// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Locale;

/** LIVE status-chip ping text (Russian keys / forms). No Android — JVM-checked
 *  (test/LiveChipCheck.java). The UI passes fixed keys through L.t / L.f. */
final class LiveChip {
    private LiveChip() {}

    /**
     * @param rttMs TCP round trip in whole ms; -1 unknown; 0 is a valid sub-ms connect
     * @return Russian chip fragment: "пинг —", "пинг <1 мс", or "пинг N мс"
     */
    static String pingRu(int rttMs) {
        if (rttMs < 0) return "пинг —";
        if (rttMs == 0) return "пинг <1 мс";
        return String.format(Locale.ROOT, "пинг %d мс", rttMs);
    }
}