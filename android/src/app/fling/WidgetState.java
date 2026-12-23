// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** What the home-screen remote's dot says: the last time the TV was looked for, and how old that is.
 *  No Android here: checked on the JVM (test/WidgetStateCheck.java). */
final class WidgetState {
    // Tall remotes need two rows. A narrow, tall slot fits the four-key square better.
    static boolean strip(boolean wasStrip, int height) {
        return height <= 0 ? wasStrip : height < (wasStrip ? 140 : 124);
    }

    static boolean narrow(int width) { return width > 0 && width < 236; }

    static boolean stripPlay(int width) { return width <= 0 || width >= 294; }

    private WidgetState() {}

    static final int UNKNOWN = 0, ONLINE = 1, OFFLINE = 2;
    /** An answer older than this says nothing any more, ms. */
    static final long FRESH_MS = 12 * 60_000L;
    /** The next look after an answer, if the phone is awake then, ms. */
    static final long AGAIN_MS = 10 * 60_000L;
    /** The app tells the widget what it sees no more often than this, ms. */
    static final long TELL_MS = 60_000L;
    /** A session a key opened closes after this long without another key, ms. */
    static final long IDLE_MS = 8_000L;

    /** The screen is off or there is no Wi-Fi: look again after this long, once the phone is awake anyway, ms. */
    static final long ASLEEP_MS = 30 * 60_000L;
    /** A tap that waited longer than this for the ones before it is dropped, ms. */
    static final long LATE_MS = 2_000L;

    static boolean late(long tapped, long now) { return now - tapped > LATE_MS; }

    static final int L_UNKNOWN = 0, L_AWAY = 1, L_OFF = 2, L_APP = 3, L_ONLINE = 4;

    /** The status line: what is worth saying about the TV. power: 1 on, 0 off, -1 it didn't say. */
    static int line(int dot, int power, String app) {
        if (dot == OFFLINE) return L_AWAY;
        if (dot != ONLINE) return L_UNKNOWN;
        if (power == 0) return L_OFF;
        return app != null && !app.isEmpty() ? L_APP : L_ONLINE;
    }

    static final int N_AWAY = 0, N_CONNECTING = 1, N_OFF = 2, N_HOME = 3, N_APP = 4;

    /** The app's header, "Now": the link and the power first, the last app known only when both are there.
     *  on: null, the TV didn't say; launcher: that app is the TV's home screen. */
    static int now(boolean offline, boolean connecting, Boolean on, String app, boolean launcher) {
        if (offline) return N_AWAY;
        if (connecting) return N_CONNECTING;
        if (Boolean.FALSE.equals(on)) return N_OFF;
        return app == null || launcher ? N_HOME : N_APP;
    }

    /** An app's own link (netflix://), which a TV opens over the remote; a web or market link it mostly refuses. */
    static boolean ownLink(String link) {
        return link != null && link.contains("://") && !link.startsWith("http://") && !link.startsWith("https://") && !link.startsWith("market://");
    }

    /** The key that didn't go: which widget, which key, when (wall clock, ms). */
    static String fail(int widget, int code, long at) { return widget + ":" + code + ":" + at; }

    /** The key to show "!" on this widget now, or 0. */
    static int failed(String kept, int widget, long now, long forMs) {
        String[] f = kept == null ? new String[0] : kept.split(":");
        try {
            if (f.length != 3 || Integer.parseInt(f[0]) != widget) return 0;
            long at = Long.parseLong(f[2]);
            return now >= at && now - at < forMs ? Integer.parseInt(f[1]) : 0;
        } catch (NumberFormatException e) { return 0; }
    }

    /** A message for toasts: Android shows two lines of one and cuts the rest, so a longer text goes a
     *  sentence at a time ("The TV seems to be on another network." and then what to do). */
    static java.util.List<String> toasts(String text) {
        java.util.List<String> out = new java.util.ArrayList<>();
        if (text.length() > TOAST) {
            java.text.BreakIterator b = java.text.BreakIterator.getSentenceInstance(java.util.Locale.ROOT);
            b.setText(text);
            for (int from = b.first(), to = b.next(); to != java.text.BreakIterator.DONE; from = to, to = b.next())
                if (!text.substring(from, to).trim().isEmpty()) out.add(text.substring(from, to).trim());
        }
        if (out.isEmpty()) out.add(text);
        return out;
    }

    /** What surely fits the two lines, letters. */
    private static final int TOAST = 50;

    static int percent(int level, int max) {
        return max <= 0 ? 0 : Math.max(0, Math.min(100, Math.round(100f * level / max)));
    }

    /** host: the chosen TV; seenHost, on, at: the last look (wall clock, ms). */
    static int dot(String host, String seenHost, boolean on, long at, long now) {
        if (host == null || !host.equals(seenHost)) return UNKNOWN;
        if (now < at || now - at > FRESH_MS) return UNKNOWN;       // the clock was set back: as good as never
        return on ? ONLINE : OFFLINE;
    }

    /** Does what the app sees now change what the widget shows, or renew an answer that is getting old? */
    static boolean worthTelling(String host, boolean on, String seenHost, boolean seenOn, long at, long now) {
        if (host == null) return false;
        if (!host.equals(seenHost) || on != seenOn) return true;
        return now < at || now - at > TELL_MS;
    }

    /** Is the session of the last key still there for the next one? (elapsed clock, ms) */
    static boolean live(String host, String lastHost, long lastAt, long now) {
        return host != null && host.equals(lastHost) && now >= lastAt && now - lastAt < IDLE_MS;
    }

    /** How long "Подключаюсь…" must last before the in-app recheck key appears, ms. */
    static final long RECHECK_CONNECTING_MS = 5_000L;

    /**
     * Show a durable "check connection" / "reconnect" control for the *selected* TV.
     * Offline: always (user rechecks; no power/volume replay). Connecting: only after a wait,
     * so a fast handoff does not flash the button. IR-only / no host: never.
     */
    static boolean offerRecheck(boolean hasHost, boolean irOnly, boolean offline, boolean connecting,
                                long connectingForMs) {
        if (!hasHost || irOnly) return false;
        if (offline) return true;
        return connecting && connectingForMs >= RECHECK_CONNECTING_MS;
    }

    /** True → label "Check connection"; false → "Reconnect" (still connecting). */
    static boolean recheckIsCheck(boolean offline) { return offline; }

    /** TalkBack on the widget status/dot: invite a look when the TV is away or the answer is stale. */
    static boolean inviteRecheck(int dot) {
        return dot == OFFLINE || dot == UNKNOWN;
    }

    /**
     * Status text for the widget: never keep another TV's "online"/"app" when the chosen host
     * no longer matches what was last seen (or when nothing is chosen).
     */
    static int lineFor(String host, String seenHost, boolean on, long at, long now, int power, String app) {
        return line(dot(host, seenHost, on, at, now), power, app);
    }
}
