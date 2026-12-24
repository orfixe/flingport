// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM-only: a fake TV answers when it is there. */
final class Tailnet {
    static long connectMs(String host, int port, int ms) { return Lan.AT.containsKey(host) || Tls.TVS.containsKey(host) ? 1 : -1; }
    static long talksBackMs(String host, int port, int ms) { return -1; }
}
