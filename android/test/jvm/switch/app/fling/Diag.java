// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

final class Diag {
    static final java.util.List<String> LINES = new java.util.concurrent.CopyOnWriteArrayList<>();
    static void log(String tag, String text) { LINES.add(tag + ": " + text); }
}
