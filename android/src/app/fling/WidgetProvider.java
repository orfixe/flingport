// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Map;
import java.util.function.Predicate;

/** One more part of the widgets' API, kept apart from the rest: the methods "<name>.<method>" and
 *  the event "<name>". Registered with WidgetApi.register(). WidgetApi has checked the permission
 *  before call(); the provider checks the arguments, which come from untrusted code.
 *  `may`: has the asking widget this permission. */
interface WidgetProvider {
    /** "climate": also the permission that lets a widget hear its event. */
    String name();

    /** The permission this method needs ("climate", "climate.set"), or null when there is no such method. */
    String permission(String method);

    /** On the widgets' background thread, shared by all widgets: don't block it, do network elsewhere.
     *  args: the call's JSON object ({id, target}), never null; values are Map, List, String, Long, Double,
     *  Boolean or null. Answer once, from any thread. Network addresses in the answer are cut out;
     *  secrets can't be told apart, so leave them out. */
    void call(String method, Map<String, Object> args, Predicate<String> may, WidgetApi.Reply reply);

    /** What the event tells this widget now. The widgets' thread: never wait for the network. */
    Object value(Predicate<String> may);

    /** Main thread. The panel is on screen with a widget that may hear the event: refresh now and then.
     *  Run `changed` after new data, from any thread; value() is then asked for each widget. */
    void open(Runnable changed);

    /** Main thread. The panel is hidden, or no such widget is left: no more polling. */
    void close();
}
