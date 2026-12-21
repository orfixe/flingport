// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

/** Which apps paint DRM / secure video that screen capture (LIVE, screencap) replaces with black.
 *  Menus and chrome often still show; the video plane does not. SmartTube and similar clients are
 *  omitted - they usually encode without a secure buffer and mirror fine. */
final class Capture {
    private Capture() {}

    /** "secure" when the app in front is known to blank LIVE; "open" otherwise (incl. unknown). */
    static String hint(String pkg) {
        return blocked(pkg) ? "secure" : "open";
    }

    static boolean blocked(String pkg) {
        if (pkg == null || pkg.isEmpty()) return false;
        String p = pkg.toLowerCase();
        // Official YouTube on TV / Kids / Music - Widevine secure surfaces
        if (p.equals("com.google.android.youtube.tv")
                || p.equals("com.google.android.youtube.tvunplugged")
                || p.equals("com.google.android.youtube.tvmusic")
                || p.equals("com.google.android.youtube.tvkids")
                || p.equals("com.google.android.apps.youtube.unplugged"))
            return true;
        // Common DRM streamers on Android TV
        if (p.equals("com.netflix.ninja")
                || p.equals("com.amazon.amazonvideo.livingroom")
                || p.equals("com.disney.disneyplus")
                || p.equals("com.hbo.hbonow")
                || p.startsWith("com.wbd.")
                || p.equals("ru.kinopoisk.tv")
                || p.equals("ru.more.play")
                || p.equals("com.megogo")
                || p.equals("tv.okko.androidtv")
                || p.equals("com.ivi.client")
                || p.equals("ru.tv1")
                || p.equals("com.plexapp.android")
                || p.equals("com.spotify.tv.android"))
            return true;
        return false;
    }
}