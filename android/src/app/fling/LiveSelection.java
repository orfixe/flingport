// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** After LIVE was paused: keep the launch host, or stop — never silently switch TVs.
 *  No Android here: checked on the JVM (test/LiveSelectionCheck.java). */
final class LiveSelection {
    private LiveSelection() {}

    /** Reconnect to the same host the activity was started with. */
    static final int KEEP = 0;
    /** The chosen TV was cleared — close LIVE. */
    static final int CLEARED = 1;
    /** Another TV (or IR) is selected — close LIVE; reopen from the remote. */
    static final int CHANGED = 2;

    /**
     * @param launchHost host from the LIVE intent (never rewritten to another TV)
     * @param chosenHost current prefs "host" (may be null)
     * @param demo       debug demo session: always KEEP (no network TV)
     */
    static int afterPause(String launchHost, String chosenHost, boolean demo) {
        if (demo) return KEEP;
        if (launchHost == null || launchHost.isEmpty()) return CLEARED;
        if (chosenHost == null || chosenHost.isEmpty()) return CLEARED;
        if (!chosenHost.equals(launchHost)) return CHANGED;
        return KEEP;
    }

    /** IR pseudo-hosts must never be given to scrcpy. */
    static boolean unsuitableForLive(String host) {
        return host == null || host.isEmpty() || host.startsWith("ir:");
    }
}
