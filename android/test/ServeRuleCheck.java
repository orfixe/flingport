// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of how long a file is served to a Samsung, LG… (ServeRule.java); see run-checks.sh. */
public final class ServeRuleCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS ServeRuleCheck " + ServeRuleCheck.checks + " " + ServeRuleCheck.failures)));
    }

    private static int failures, checks;
    private static final int S = 1000, MIN = 60 * S;

    /** Asks every 5 s as CastService does, from `at` for `ms`; the time it was over, or -1. */
    private static long run(ServeRule r, long at, long ms, int told, boolean answers, long readAt, boolean goesOn, boolean open, boolean whole) {
        for (long t = at; t <= at + ms; t += 5 * S) {
            r.heard(t, told, answers);
            if (r.over(t, goesOn ? t : readAt, open, whole)) return t - at;
        }
        return -1;
    }

    public static void main(String[] a) {
        final long T = 1_000_000;
        ServeRule r = new ServeRule(T);
        check("a film plays for three hours", run(r, T, 180 * MIN, ServeRule.PLAYING, true, 0, true, true, false) < 0);
        long t = T + 180 * MIN;
        check("paused for an hour, the connection closed", run(r, t, 60 * MIN, ServeRule.PAUSED, true, t, false, false, false) < 0);
        check("a paused film lets the phone sleep", !r.awake(t + 60 * MIN, t, false) && r.paused());
        t += 60 * MIN;
        r.heard(t, 0, false);
        check("one lost answer in that pause", !r.over(t, t - 60 * MIN, false, false));
        r.heard(t, ServeRule.PLAYING, true);
        check("goes on after that pause", !r.over(t, t - 60 * MIN, false, false) && r.awake(t, t - 60 * MIN, false));
        check("a photo on the screen lets the phone sleep", !r.awake(t, t - 60 * MIN, true));
        long end = run(r, t, 5 * MIN, ServeRule.OVER, true, t - 60 * MIN, false, false, true);
        check("stopped: over within 15 s: " + end, end > 0 && end <= 15 * S);

        r = new ServeRule(T);
        check("a TV that says STOPPED while it reads isn't cut off", run(r, T, 30 * MIN, ServeRule.OVER, true, 0, true, true, false) < 0);

        r = new ServeRule(T);
        run(r, T, MIN, ServeRule.PLAYING, true, 0, true, true, false);
        end = run(r, T + MIN, 10 * MIN, 0, false, T + MIN, false, true, false);
        check("unplugged with its connection hanging: over in about a minute: " + end, end >= 55 * S && end <= 75 * S);

        r = new ServeRule(T);
        run(r, T, MIN, ServeRule.PLAYING, true, 0, true, true, false);
        run(r, T + MIN, 20 * S, 0, false, T + MIN, false, true, false);
        check("a short gap in the Wi‑Fi", run(r, T + MIN + 20 * S, 5 * MIN, ServeRule.PLAYING, true, 0, true, true, false) < 0);

        r = new ServeRule(T);                                      // an LG: it tells nothing
        run(r, T, 10 * MIN, 0, true, 0, true, true, false);
        check("LG paused for an hour with its connection held", run(r, T + 10 * MIN, 60 * MIN, 0, true, T + 10 * MIN, false, true, false) < 0);
        r = new ServeRule(T);
        run(r, T, 10 * MIN, 0, true, 0, true, false, true);
        end = run(r, T + 10 * MIN, 30 * MIN, 0, true, T + 10 * MIN, false, false, true);
        check("LG has the whole file: over in 3 min: " + end, end >= 175 * S && end <= 190 * S);
        check("and the phone sleeps meanwhile", !r.awake(T + 11 * MIN, T + 10 * MIN, false));
        r = new ServeRule(T);
        run(r, T, 10 * MIN, 0, true, 0, true, false, false);
        end = run(r, T + 10 * MIN, 30 * MIN, 0, true, T + 10 * MIN, false, false, false);
        check("LG left in the middle: over in 10 min: " + end, end >= 595 * S && end <= 610 * S);

        end = run(new ServeRule(T), T, 5 * MIN, ServeRule.OVER, true, 0, false, false, false);
        check("never came for the file: " + end, end >= 55 * S && end <= 65 * S);
        end = run(new ServeRule(T), T, 5 * MIN, 0, false, 0, false, false, false);
        check("neither came nor answered: " + end, end >= 55 * S && end <= 65 * S);

        check("UPnP", ServeRule.upnp("<a><CurrentTransportState>PAUSED_PLAYBACK</CurrentTransportState>") == ServeRule.PAUSED
                && ServeRule.upnp("<CurrentTransportState>STOPPED<") == ServeRule.OVER && ServeRule.upnp("<CurrentTransportState>TRANSITIONING<") == ServeRule.PLAYING
                && ServeRule.upnp(null) == 0 && ServeRule.upnp("<html>") == 0);
        check("Roku", ServeRule.roku("<player error=\"false\" state=\"pause\"><plugin/>") == ServeRule.PAUSED && ServeRule.roku("<player state=\"close\"/>") == ServeRule.OVER
                && ServeRule.roku("<player state=\"play\">") == ServeRule.PLAYING && ServeRule.roku("<player state=\"none\">") == 0);
        if (failures > 0) { System.out.println(failures + " check(s) FAILED"); System.exit(1); }
        System.out.println("ServeRuleCheck: all checks passed");
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }
}
