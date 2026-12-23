// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

/** The project's page on GitHub is missing: said once, and by itself only when it stays missing for three
 *  days (the desktop's rule: fling_update.gone_step). Kept in prefs as "upd_gone". */
final class RepoGone {
    private RepoGone() {}

    static final long SAID = -1, WAIT = 3L * 24 * 60 * 60 * 1000;

    /** `since`: when it was first seen missing (0: never). What to remember now; SAID after telling the person. */
    static long next(long since, long now, boolean manual) {
        if (since == SAID || manual) return SAID;              // manual: the answer is on the screen
        if (since == 0 || since > now) return now;
        return now - since >= WAIT ? SAID : since;
    }
}
