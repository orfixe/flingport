// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of the home-screen remote's dot (WidgetState.java):
 *    cd android && javac -d build/check src/app/fling/WidgetState.java test/WidgetStateCheck.java \
 *      && java -ea -cp build/check app.fling.WidgetStateCheck */
public final class WidgetStateCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS WidgetStateCheck " + WidgetStateCheck.checks + " " + WidgetStateCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        check("unsized widgets keep their shape", WidgetState.strip(true, 0) && !WidgetState.strip(false, 0));
        check("short remote", WidgetState.strip(false, 123) && !WidgetState.strip(false, 124));
        check("stretched strip", WidgetState.strip(true, 139) && !WidgetState.strip(true, 140));
        check("square needs a known width", !WidgetState.narrow(0) && WidgetState.narrow(180) && !WidgetState.narrow(236));
        check("strip reserves room for text", !WidgetState.stripPlay(293) && WidgetState.stripPlay(294));
        final long t = 1_000_000_000L, min = 60_000L;
        check("seen a minute ago: online", WidgetState.dot("tv", "tv", true, t, t + min) == WidgetState.ONLINE);
        check("no answer a minute ago: offline", WidgetState.dot("tv", "tv", false, t, t + min) == WidgetState.OFFLINE);
        check("an old answer says nothing", WidgetState.dot("tv", "tv", true, t, t + WidgetState.FRESH_MS + 1) == WidgetState.UNKNOWN);
        check("an old miss says nothing either", WidgetState.dot("tv", "tv", false, t, t + 60 * min) == WidgetState.UNKNOWN);
        check("another TV was seen: unknown", WidgetState.dot("tv", "other", true, t, t + min) == WidgetState.UNKNOWN);
        check("never looked: unknown", WidgetState.dot("tv", null, false, 0, t) == WidgetState.UNKNOWN);
        check("no TV chosen: unknown", WidgetState.dot(null, null, true, t, t) == WidgetState.UNKNOWN);
        check("the clock went back: unknown", WidgetState.dot("tv", "tv", true, t, t - 1) == WidgetState.UNKNOWN);
        check("the next look comes while the answer is still shown", WidgetState.AGAIN_MS < WidgetState.FRESH_MS);

        check("the TV went away: tell", WidgetState.worthTelling("tv", false, "tv", true, t, t + 1000));
        check("another TV: tell", WidgetState.worthTelling("b", true, "tv", true, t, t + 1000));
        check("the same a second later: don't", !WidgetState.worthTelling("tv", true, "tv", true, t, t + 1000));
        check("the same two minutes later: renew", WidgetState.worthTelling("tv", true, "tv", true, t, t + 2 * min));
        check("no TV: nothing to tell", !WidgetState.worthTelling(null, true, "tv", true, t, t + 2 * min));

        check("a key a second ago: the session is there", WidgetState.live("tv", "tv", 5000, 6000));
        check("a key long ago: it is closed", !WidgetState.live("tv", "tv", 5000, 5000 + WidgetState.IDLE_MS));
        check("another TV's session doesn't count", !WidgetState.live("tv", "b", 5000, 6000));
        check("away: says so whatever was known", WidgetState.line(WidgetState.OFFLINE, 1, "a.b") == WidgetState.L_AWAY);
        check("an old answer: nothing is claimed", WidgetState.line(WidgetState.UNKNOWN, 1, "a.b") == WidgetState.L_UNKNOWN);
        check("on standby: off, not the last app", WidgetState.line(WidgetState.ONLINE, 0, "a.b") == WidgetState.L_OFF);
        check("on: the app", WidgetState.line(WidgetState.ONLINE, 1, "a.b") == WidgetState.L_APP);
        check("on, no app known", WidgetState.line(WidgetState.ONLINE, -1, null) == WidgetState.L_ONLINE);
        check("header, no answer: not the home screen", WidgetState.now(true, false, true, "launcher", true) == WidgetState.N_AWAY);
        check("header, connecting", WidgetState.now(false, true, null, "launcher", true) == WidgetState.N_CONNECTING);
        check("header, standby with the home screen last", WidgetState.now(false, false, false, "launcher", true) == WidgetState.N_OFF);
        check("header, standby with an app last", WidgetState.now(false, false, false, "a.b", false) == WidgetState.N_OFF);
        check("header, on: the app", WidgetState.now(false, false, true, "a.b", false) == WidgetState.N_APP);
        check("header, power not said: the app", WidgetState.now(false, false, null, "a.b", false) == WidgetState.N_APP);
        check("header, the home screen", WidgetState.now(false, false, true, "launcher", true) == WidgetState.N_HOME);
        check("header, no app known", WidgetState.now(false, false, null, null, false) == WidgetState.N_HOME);
        check("an app's own link", WidgetState.ownLink("netflix://"));
        check("a web page or the store isn't", !WidgetState.ownLink("https://hd.kinopoisk.ru") && !WidgetState.ownLink("market://x") && !WidgetState.ownLink(""));
        check("12 of 25 is 48 %", WidgetState.percent(12, 25) == 48);
        check("no scale: 0", WidgetState.percent(5, 0) == 0);
        check("never over 100", WidgetState.percent(30, 25) == 100);

        check("a tap that waited a second still goes", !WidgetState.late(5000, 6000));
        check("a tap that waited three is dropped", WidgetState.late(5000, 8000));
        check("no key yet", !WidgetState.live("tv", null, 0, 6000));

        check("offline: offer recheck", WidgetState.offerRecheck(true, false, true, false, 0));
        check("offline is a check, not reconnect", WidgetState.recheckIsCheck(true));
        check("connecting under 5 s: no button", !WidgetState.offerRecheck(true, false, false, true, 4999));
        check("connecting 5 s: reconnect button", WidgetState.offerRecheck(true, false, false, true, 5000)
                && !WidgetState.recheckIsCheck(false));
        check("no host: no recheck", !WidgetState.offerRecheck(false, false, true, false, 0));
        check("IR-only: no recheck", !WidgetState.offerRecheck(true, true, true, false, 0));
        check("up and idle: no recheck", !WidgetState.offerRecheck(true, false, false, false, 0));

        check("a short message is one toast", WidgetState.toasts("ТВ не отвечает.").equals(java.util.Arrays.asList("ТВ не отвечает.")));
        check("a long one goes by sentences", WidgetState.toasts("Похоже, ТВ в другой сети. Подключите телефон и ТВ к одному роутеру.")
                .equals(java.util.Arrays.asList("Похоже, ТВ в другой сети.", "Подключите телефон и ТВ к одному роутеру.")));

        String fail = WidgetState.fail(12, 26, t);
        check("the key that didn't go", WidgetState.failed(fail, 12, t, 2000) == 26 && WidgetState.failed(fail, 12, t + 1999, 2000) == 26);
        check("only for a moment", WidgetState.failed(fail, 12, t + 2000, 2000) == 0 && WidgetState.failed(fail, 12, t - 1, 2000) == 0);
        check("only on the widget that was tapped", WidgetState.failed(fail, 13, t, 2000) == 0);
        check("nothing kept, or something else", WidgetState.failed(null, 12, t, 2000) == 0 && WidgetState.failed("", 12, t, 2000) == 0
                && WidgetState.failed("12:x:1", 12, t, 2000) == 0 && WidgetState.failed("12:26", 12, t, 2000) == 0);

        check("TalkBack invites when away", WidgetState.inviteRecheck(WidgetState.OFFLINE));
        check("TalkBack invites when stale", WidgetState.inviteRecheck(WidgetState.UNKNOWN));
        check("TalkBack quiet when online", !WidgetState.inviteRecheck(WidgetState.ONLINE));
        check("cleared host: no stuck online",
                WidgetState.lineFor(null, "tv", true, t, t + min, 1, "a.b") == WidgetState.L_UNKNOWN);
        check("other host: no stuck online",
                WidgetState.lineFor("b", "tv", true, t, t + min, 1, "a.b") == WidgetState.L_UNKNOWN);
        check("same host still online",
                WidgetState.lineFor("tv", "tv", true, t, t + min, 1, "a.b") == WidgetState.L_APP);
    }
}
