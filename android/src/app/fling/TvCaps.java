// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.function.BooleanSupplier;
import java.util.function.IntPredicate;

/** What the chosen TV can do now, in one place for the remote, the tiles, the menus and the widget. The
 *  operations and the answers are the desktop's (fling_caps.py). Asked again by whatever does the thing, not
 *  only by what draws its button: between the two the TV may have gone away. Only reads what is known:
 *  no network. No Android here: test/TvCapsCheck.java checks it. */
final class TvCaps {
    private TvCaps() {}

    /** Works now | not known yet (try it) | the TV or the person has to allow it first | it did, and the TV
     *  doesn't answer now | this TV has no such thing. */
    static final String YES = "yes", UNKNOWN = "unknown", ASK = "ask", DOWN = "down", NO = "no";

    static final String REMOTE = "remote", APPS = "apps", VOLUME = "volume", VOLSTEP = "volstep", MUTE = "mute",
            INPUTS = "inputs", CHANNELS = "channels", OFF = "off", ON = "on", SETTINGS = "settings", MEDIA = "media",
            CAST = "cast", SLEEP = "sleep", ADB = "adb";
    static final String[] OPS = {REMOTE, APPS, VOLUME, VOLSTEP, MUTE, INPUTS, CHANNELS, OFF, ON, SETTINGS, MEDIA, CAST, SLEEP, ADB};

    /** What is known about one TV. What nobody has said yet stays as it is here. */
    static final class Facts {
        boolean chosen = true;
        /** An infrared TV: only keys go to it, and it never answers. */
        boolean ir;
        /** TvLink.id() of a TV with a network remote of its own; null: Android TV, Cast or not known. */
        String link;
        /** That remote's last word (TvLink.Listener): "", waiting, ready, denied, error, offline. */
        String linkState = "";
        /** That TV asks on its screen, and it has allowed this phone. */
        boolean asks, allowed;
        /** The keys that remote (or the infrared set) has. */
        IntPredicate key = c -> true;
        /** The TV answers; null: being checked. */
        Boolean reachable;
        /** Android TV: paired; its session is up; its remote's port never answered though the TV does. */
        boolean paired, up, noRemote;
        /** Adb.lastState, and debugging has worked on this TV before. */
        String adb = "?";
        boolean adbBefore;
        /** It is a Cast device (null: not seen), and the connection to it is up. */
        Boolean cast;
        boolean castUp;
        /** The TV told its volume as a level and the level can be moved. */
        boolean level;
        /** Something plays there that FlingPort sees. */
        boolean playing;
        /** A tuner / HDMI inputs: null while the TV hasn't said (an Android box has neither). */
        Boolean tuner;
        /** Its network card's number is known (Wake-on-LAN). */
        BooleanSupplier mac = () -> false;
    }

    /** The answer for one operation; no TV chosen: NO. */
    static String state(Facts f, String op) {
        if (f == null || !f.chosen) return NO;
        if (f.ir) return ir(f, op);
        return f.link != null ? link(f, op) : android(f, op);
    }

    /** May it be tried now: shown among the working ones, and sent when pressed. */
    static boolean can(Facts f, String op) { return tries(state(f, op)); }
    static boolean tries(String state) { return YES.equals(state) || UNKNOWN.equals(state); }

    /** Is there any point in a place for it: everything but "this TV has no such thing". */
    static boolean has(Facts f, String op) { return !NO.equals(state(f, op)); }

    private static final java.util.regex.Pattern BOX = java.util.regex.Pattern.compile(
            "\\b(tv ?box|mi ?box|box|stick|chromecast|shield|streamer|dongle|onn)\\b|\\bMIBOX|\\bMiTV-(AFKR|AYFR|AESP)", java.util.regex.Pattern.CASE_INSENSITIVE);

    /** A stick or a box by its model or name: no inputs and no tuner of its own. */
    static boolean box(String model, String name) {
        return BOX.matcher((model == null ? "" : model) + " " + (name == null ? "" : name)).find();
    }

    // ------------------------------------------------------------ infrared

    private static String ir(Facts f, String op) {
        switch (op) {
            case REMOTE: return YES;
            case VOLSTEP: return key(f, 24, YES);
            case MUTE: return key(f, 164, YES);
            case INPUTS: return key(f, 178, YES);
            case CHANNELS: return key(f, 166, YES);
            case OFF: case ON: return key(f, 26, YES);
            case SETTINGS: return NO;                      // a menu key at most
            case MEDIA: return key(f, 85, YES);
            default: return NO;                            // nothing here can be asked back or run by an alarm
        }
    }

    private static String key(Facts f, int code, String then) { return f.key.test(code) ? then : NO; }

    // ------------------------------------------------------------ a TV with a remote of its own

    private static String link(Facts f, String op) {
        String on = linkRemote(f);
        switch (op) {
            case REMOTE: return on;
            case APPS: return in(f.link, "samsung webos roku") ? on : NO;
            case VOLUME: return !in(f.link, "samsung webos philips viera") ? NO : YES.equals(on) && !f.level ? UNKNOWN : on;
            case VOLSTEP: return key(f, 24, on);
            case MUTE: return key(f, 164, on);
            case INPUTS: return key(f, 178, on);
            case CHANNELS: return key(f, 166, on);
            case OFF: case SLEEP: return on;
            case ON: return in(f.link, "viera") ? NO : in(f.link, "roku") && YES.equals(on) || f.mac.getAsBoolean() ? YES : UNKNOWN;
            case SETTINGS: return in(f.link, "samsung webos viera") ? key(f, 176, on) : NO;      // elsewhere it opens options of what is on screen
            case MEDIA: return key(f, 85, on);
            // a file goes to the TV's player, which needs no permission for the remote
            case CAST: return !in(f.link, "samsung webos roku viera") ? NO : in(f.link, "webos") ? on : away(f) ? DOWN : f.reachable == null ? UNKNOWN : YES;
            default: return NO;                            // adb
        }
    }

    private static boolean in(String id, String ids) { return (" " + ids + " ").contains(" " + id + " "); }
    private static boolean away(Facts f) { return Boolean.FALSE.equals(f.reachable); }

    private static String linkRemote(Facts f) {
        if ("denied".equals(f.linkState) || "waiting".equals(f.linkState)) return away(f) ? DOWN : ASK;
        if (away(f) || "offline".equals(f.linkState) || "error".equals(f.linkState)) return DOWN;
        if ("ready".equals(f.linkState)) return YES;
        return f.asks && !f.allowed ? ASK : UNKNOWN;       // being connected
    }

    // ------------------------------------------------------------ Android TV, a Chromecast, a box with debugging

    private static String android(Facts f, String op) {
        String adb = adb(f), on = remote(f, adb);
        switch (op) {
            case REMOTE: case OFF: case SLEEP: return on;
            case ON: return on;                            // it answers in standby; switched off at the wall, nothing does
            case APPS: return YES.equals(adb) ? YES : on;  // a link over the remote; the list of apps itself needs debugging
            case VOLUME: return away(f) ? DOWN : f.level ? YES : best(YES.equals(on) ? UNKNOWN : on, cast(f));   // keys work, the level isn't told
            case VOLSTEP: case MUTE: return best(on, cast(f));
            case INPUTS: return Boolean.FALSE.equals(f.tuner) ? NO : on;
            case CHANNELS: return Boolean.FALSE.equals(f.tuner) ? NO : YES.equals(on) && f.tuner == null ? UNKNOWN : on;     // the key is there; the tuner, nobody says
            case SETTINGS: return best(on, adb);           // its key over the remote, its screen over debugging
            case MEDIA: return away(f) ? DOWN : f.playing ? YES : best(on, f.castUp ? UNKNOWN : NO);
            case CAST: return cast(f);
            case ADB: return adb;
            default: return NO;
        }
    }

    private static String adb(Facts f) {
        if ("ok".equals(f.adb)) return away(f) ? DOWN : YES;
        if (away(f)) return DOWN;
        if ("unauthorized".equals(f.adb) || "asking".equals(f.adb) || "unpaired".equals(f.adb)) return ASK;
        if ("closed".equals(f.adb)) return f.noRemote && !f.adbBefore ? NO : ASK;       // a Chromecast has none; elsewhere it is off in the TV's menus
        return "?".equals(f.adb) ? UNKNOWN : DOWN;
    }

    private static String remote(Facts f, String adb) {
        if (away(f)) return DOWN;
        if (f.paired) return f.up || YES.equals(adb) ? YES : UNKNOWN;
        if (YES.equals(adb)) return YES;
        if (f.noRemote) return adb;                        // nothing to pair with: debugging is the only way
        return f.reachable == null ? UNKNOWN : ASK;
    }

    private static String cast(Facts f) {
        if (Boolean.FALSE.equals(f.cast)) return NO;
        if (away(f)) return DOWN;
        return f.castUp || Boolean.TRUE.equals(f.cast) ? YES : UNKNOWN;
    }

    private static final java.util.List<String> ORDER = java.util.Arrays.asList(NO, DOWN, ASK, UNKNOWN, YES);

    /** The better of two ways to do the same thing. */
    private static String best(String a, String b) { return ORDER.indexOf(a) >= ORDER.indexOf(b) ? a : b; }
}
