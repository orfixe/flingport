// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM-only: no TV here has a remote of its own. */
interface TvLink {
    void connect(String h);
    boolean linked(String h);
    void key(String h, int code);
    void launch(String h, String link);
    void text(String h, String s);
    void type(String h, TypedText.Edit e);
    int OFF = 1;
    void powerOff(String h, java.util.function.IntConsumer done);
}
