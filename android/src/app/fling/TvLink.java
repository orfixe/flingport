// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.List;

/** A network TV that isn't Android TV: it has its own remote protocol (Samsung's Smart View,
 *  LG's webOS, …). One implementation per TV system; TvLinks picks the one an address belongs
 *  to, and Atv sends every remote call for that address there — so the app's normal remote
 *  works on such a TV unchanged, and the systems know nothing about each other.
 *
 *  Adding a system: write a class that implements this, add it in TvLinks' constructor. What a
 *  system can't do keeps its default here, and the app hides it or says so. */
interface TvLink extends Ssdp.Asker {
    /** state: waiting (the TV asks on its screen) | ready | denied | error | offline — the remote's
     *  own state; info (only a message to show); apps | volume (they changed: redraw). Called on
     *  any thread. */
    interface Listener { void onLink(TvLink link, String state, String message); }

    /** A short name for logs and saved settings: "samsung", "webos". */
    String id();
    /** The protocol by its real name, for the TV's card: "Samsung Remote", "LG webOS". */
    String tag();
    /** The status line while the remote is up: "Samsung · Smart View". */
    String label();
    /** The status line while the TV asks on its own screen. */
    String askText();
    /** The ports this remote answers on (the TV list checks them), the preferred one first. */
    int[] ports();

    /** The TVs of this system seen before. */
    List<Discovery.Device> known();
    boolean handles(String host);
    /** The TV allowed this phone once (its token / key is kept). */
    boolean allowed(String host);
    /** A connection to this TV is up or being set up (it may be asking): leave it be. */
    boolean linked(String host);
    /** A TV added by address: what remembers it when it is one of this system, else null. Slow: off
     *  the main thread. (The search on the Wi‑Fi: Ssdp.Asker.) */
    Runnable probe(String host);
    void forget(String host);

    void connect(String host);
    /** Connect again even if a connection is waiting: the TV asks on its screen once more. */
    default void ask(String host) { connect(host); }
    void disconnect();

    /** An Android key code (Atv's constants); a key the TV doesn't have does nothing. */
    void key(String host, int code);
    /** key() has something to send for this code (POWER apart: every system has its own way). */
    boolean hasKey(int code);
    void text(String host, String s);
    /** Letters can be typed on this TV at all. */
    default boolean takesText() { return true; }
    /** One change of the line being typed, letter by letter; with e.enter, the TV's Enter after it.
     *  All of it or, when the link is gone, nothing: then the listener hears "typelost". */
    default void type(String host, TypedText.Edit e) {
        if (!e.add.isEmpty() && e.add.length() == e.whole.length()) text(host, e.add);     // "takes no text": once a line
        if (e.enter) key(host, Atv.ENTER);
    }
    /** What was typed and hasn't left yet never will (the screen closed, the link broke). */
    default void typeDrop() {}
    /** What Atv.launch gets (an app's link or id, or a web page). */
    void launch(String host, String link);
    /** What powerOff came to. */
    int OFF = 1, OFF_AWAY = 0, OFF_UNSURE = -1;
    /** Off, never on (the sleep timer): on most of these TVs power is a toggle, and one in standby may
     *  still answer, so the TV is asked first. done hears, once and on any thread: OFF, it was told to
     *  turn off or is off already; OFF_AWAY, no answer; OFF_UNSURE, it can't say whether it is on. Only
     *  with OFF may anything have been sent. */
    void powerOff(String host, java.util.function.IntConsumer done);
    /** On over the network (Wake-on-LAN). */
    void wake(String host);
    /** Its network card's number is known: wake() can reach it switched off. */
    default boolean wakes(String host) { return false; }
    /** Plays a file or a stream by its URL. Slow: off the main thread. */
    void play(String host, String url, String title, String mime) throws Exception;
    /** What the TV's player does now (ServeRule.PLAYING, PAUSED, OVER), UNKNOWN when this system doesn't
     *  tell. Throws when the TV doesn't answer. Slow: off the main thread. */
    default int player(String host) throws Exception { return ServeRule.UNKNOWN; }
    /** Ends what play() started. */
    default void stopPlayer(String host) { key(host, Atv.STOP); }

    /** First steps wait until the TV has allowed this phone (a step of its own). */
    default boolean asks() { return false; }
    /** Address → what the TV there is known by whatever its address (MAC, uuid), of the saved TVs. */
    default java.util.Map<String, String> ids() { return java.util.Collections.emptyMap(); }
    /** How fast the remote's port answers (ms), or -1; only for ports the app doesn't check anyway. */
    default long pingMs(String host, int timeoutMs) { return -1; }
    /** The TV's own apps as tiles {name, link, id}; null: this system has no such list. */
    default List<String[]> apps(String host) { return null; }
    /** This system opens no apps: no tiles for it. */
    default boolean noApps() { return false; }
    /** The TV's volume 0–100 as it last said, or -1. */
    default int volume(String host) { return -1; }
    default void setVolume(String host, int level) {}
}
