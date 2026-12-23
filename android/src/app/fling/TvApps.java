// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** What is known about the apps of Android TVs: their names and links, which of the installed ones are
 *  worth a tile, and the command that opens one. Plain Java: test/TvAppsCheck.java. */
final class TvApps {
    private TvApps() {}

    static final String[][] TV_APPS = {
            {"YouTube", "vnd.youtube.launch://", "com.google.android.youtube.tv"},
            {"Netflix", "netflix://", "com.netflix.ninja"},
            {"Prime Video", "https://app.primevideo.com", "com.amazon.amazonvideo.livingroom"},
            {"Disney+", "https://www.disneyplus.com", "com.disney.disneyplus"},
            {"Spotify", "spotify://", "com.spotify.tv.android"},
            {"Plex", "plex://", "com.plexapp.android"},
            {"Tubi", "https://tubitv.com/", "com.tubitv"},
            {"Kinopoisk", "https://hd.kinopoisk.ru", "ru.kinopoisk"},
    };
    /** Names of TV apps a package name doesn't spell well (shared with FlingPort for PC). */
    static final String[][] KNOWN_APPS = {
            {"com.google.android.youtube.tvmusic", "YouTube Music"},
            {"com.google.android.youtube.tvkids", "YouTube Kids"},
            {"org.xbmc.kodi", "Kodi"},
            {"org.videolan.vlc", "VLC"},
            {"tv.twitch.android.app", "Twitch"},
            {"org.jellyfin.androidtv", "Jellyfin"},
            {"tv.pluto.android", "Pluto TV"},
            {"com.apple.atve.androidtv.appletv", "Apple TV"},
            {"com.wbd.stream", "Max"},
            {"com.hulu.livingroomplus", "Hulu"},
            {"com.cbs.ott", "Paramount+"},
            {"com.teamsmart.videomanager.tv", "SmartTube"},
            {"com.liskovsoft.smarttubetv.beta", "SmartTube"},
            {"ru.ivi.client", "ivi"},
            {"ru.more.play", "Okko"},
            {"com.android.tv.settings", "Настройки"},
            {"com.google.android.videos", "Google TV"},
            {"com.google.android.play.games", "Play Игры"},
            {"com.android.vending", "Google Play"},
            {"gpm.tnt_premier", "Premier"},
            {"ru.rt.video.app.tv", "Wink"},
            {"com.zaneschepke.wireguardautotunnel", "WG Tunnel"},
    };
    /** Package-name words that say nothing about the app ("com.foo.tv.android" → "Foo"). */
    static final java.util.Set<String> GENERIC = new java.util.HashSet<>(java.util.Arrays.asList(
            "android", "androidtv", "app", "apps", "atv", "beta", "client", "com", "free", "launcher", "leanback",
            "livingroom", "mobile", "net", "ninja", "org", "ott", "player", "ru", "stream", "tv"));
    /** The TV's own home screens: not apps to pin. */
    static final java.util.Set<String> HIDDEN = new java.util.HashSet<>(java.util.Arrays.asList(
            "com.google.android.apps.tv.launcher", "com.google.android.apps.tv.launcherx",
            "com.google.android.leanbacklauncher", "com.google.android.tvlauncher",
            "com.android.tv.settings", "com.mitv.tvhome.atv",
            "app.fling.keyboard", "app.fling.padtest"));

    /** An app's own link from TV_APPS (opens it over the remote without ADB), or "". */
    static String knownLink(String pkg) {
        for (String[] a : TV_APPS) if (a[2].equals(pkg)) return a[1];
        return "";
    }

    /** Opens a validated package's launcher activity (Leanback first, then a phone-style one). */
    static String launchCommand(String pkg) {
        String find = "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.";
        return "c=$(" + find + "LEANBACK_LAUNCHER " + pkg + " 2>/dev/null | tail -n 1); case \"$c\" in */*) ;; *) c=$("
                + find + "LAUNCHER " + pkg + " 2>/dev/null | tail -n 1);; esac; case \"$c\" in */*) am start -a android.intent.action.MAIN"
                + " -f 0x10200000 -n \"$c\";; *) echo 'No activities found';; esac";
    }

    /** `cmd package query-activities --brief` ("pkg/activity" lines) or `pm list packages` → packages. */
    static List<String> launcherPackages(String text) {
        List<String> out = new ArrayList<>();
        if (text == null) return out;
        Pattern p = Pattern.compile("^\\s*(?:package:)?([A-Za-z][\\w]*(?:\\.[\\w]+)+)(?:/|$)");
        for (String line : text.split("\n")) {
            Matcher m = p.matcher(line.trim());
            if (m.find() && !out.contains(m.group(1)) && !HIDDEN.contains(m.group(1))) out.add(m.group(1));
        }
        return out;
    }

    /** The name of an app from the lists above; null: not there. */
    static String knownName(String pkg) {
        for (String[] a : TV_APPS) if (a[2].equals(pkg)) return a[0];
        for (String[] a : KNOWN_APPS) if (a[0].equals(pkg)) return L.t(a[1]);
        return null;
    }

    /** A name for any package: a known one, else its last word that says something. */
    static String labelFor(String pkg) {
        String name = knownName(pkg);
        if (name != null) return name;
        String tail = null;
        String[] parts = pkg.split("\\.");
        for (int i = parts.length - 1; i >= 0; i--) if (!GENERIC.contains(parts[i].toLowerCase(Locale.ROOT))) { tail = parts[i]; break; }
        if (tail == null) tail = parts[parts.length - 1];
        tail = tail.replace('_', ' ');
        return tail.isEmpty() ? pkg : Character.toUpperCase(tail.charAt(0)) + tail.substring(1);
    }
}
