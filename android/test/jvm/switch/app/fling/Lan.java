// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.net.Socket;

/** JVM-only: no networks to choose from. */
final class Lan {
    static void init(android.content.Context c) {}
    static void watch(Socket s) {}
    static Socket socket(String host) { return new Socket(); }
}
