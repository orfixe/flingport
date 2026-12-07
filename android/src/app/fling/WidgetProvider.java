// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.Map;
import java.util.function.Consumer;

/** One more part of the widgets' API, kept apart from the rest: the methods "<name>.<method>" and
 *  the event "<name>". Registered with WidgetApi.register(). WidgetApi has checked the permission
 *  before call(); the provider checks the arguments, which come from untrusted code. */
interface WidgetProvider {
    /** "climate": also the permission that lets a widget hear its event. */
    String name();

    /** The permission this method needs ("climate", "climate.set"), or null when there is no such method. */
    String permission(String method);

    /** On the widgets' background thread, shared by all widgets: don't block it, do network elsewhere.
     *  args: the call's JSON object ({id, target}), never null; values are Map, List, String, Long, Double,
     *  Boolean or null. Answer once, from any thread. Network addresses in the answer are cut out;
     *  secrets can't be told apart, so leave them out. */
    void call(String method, Map<String, Object> args, WidgetApi.Reply reply);

    /** Main thread. The panel is on screen with a widget that may hear the event: refresh now and then.
     *  `changed` takes the new value from any thread. */
    void open(Consumer<Object> changed);

    /** Main thread. The panel is hidden, or no such widget is left: no more polling. */
    void close();
}
