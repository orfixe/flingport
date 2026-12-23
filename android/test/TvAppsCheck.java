// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Arrays;

/** JVM self-check of the TV apps' names, links and launch command (TvApps.java):
 *    cd android && javac -d build/check src/app/fling/TvApps.java test/jvm/L.java test/TvAppsCheck.java \
 *      && java -ea -cp build/check app.fling.TvAppsCheck */
public final class TvAppsCheck {
    private static int failures, checks;

    private static void eq(String what, Object got, Object want) {
        checks++;
        if (!want.equals(got)) { failures++; System.out.println("FAIL " + what + ": " + got + ", not " + want); }
    }

    public static void main(String[] a) {
        eq("a tile's app", TvApps.labelFor("com.netflix.ninja"), "Netflix");
        eq("a known one", TvApps.labelFor("org.xbmc.kodi"), "Kodi");
        eq("words that say nothing are skipped", TvApps.labelFor("com.foo_bar.tv.android"), "Foo bar");
        eq("nothing but such words: the last", TvApps.labelFor("com.tv.app"), "App");
        eq("one word", TvApps.labelFor("kiosk"), "Kiosk");
        eq("no known name", String.valueOf(TvApps.knownName("com.foo.tv")), "null");
        eq("a link", TvApps.knownLink("com.spotify.tv.android"), "spotify://");
        eq("no link", TvApps.knownLink("org.xbmc.kodi"), "");

        eq("query-activities", TvApps.launcherPackages("2 activities found:\r\n  com.netflix.ninja/.MainActivity\r\n"
                + "  org.xbmc.kodi/.Splash\n  com.netflix.ninja/.Other\n"), Arrays.asList("com.netflix.ninja", "org.xbmc.kodi"));
        eq("pm list packages", TvApps.launcherPackages("package:com.plexapp.android\npackage:ru.ivi.client\n"),
                Arrays.asList("com.plexapp.android", "ru.ivi.client"));
        eq("home screens are no apps", TvApps.launcherPackages("com.google.android.tvlauncher/.A\napp.fling.keyboard/.K\n"), Arrays.asList());
        eq("errors are no apps", TvApps.launcherPackages("Error: no such command\n\nkiosk/.A\n"), Arrays.asList());
        eq("no answer", TvApps.launcherPackages(null), Arrays.asList());

        String c = TvApps.launchCommand("org.xbmc.kodi");
        eq("the TV's own launcher is asked first", c.indexOf("LEANBACK_LAUNCHER org.xbmc.kodi") > 0
                && c.indexOf("LEANBACK_LAUNCHER") < c.indexOf("category.LAUNCHER org.xbmc.kodi"), true);
        eq("and what isn't there says so", c.endsWith("*) echo 'No activities found';; esac"), true);

        java.util.Set<String> seen = new java.util.HashSet<>();
        for (String[] t : TvApps.TV_APPS) eq("once: " + t[2], seen.add(t[2]) && t.length == 3 && t[1].contains("://"), true);
        for (String[] t : TvApps.KNOWN_APPS) eq("once: " + t[0], seen.add(t[0]) && t.length == 2, true);
        System.out.println("CHECKS TvAppsCheck " + checks + " " + failures);
        System.exit(failures == 0 ? 0 : 1);
    }
}
