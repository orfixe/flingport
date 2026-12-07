// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.net.Socket;

/** JVM-only: no Wireless debugging here. */
final class AdbPair {
    static Object tls(java.security.PrivateKey k, java.security.interfaces.RSAPublicKey p) { return null; }
    static void pair(Object tls, String host, int port, String code, byte[] key) {}
    static javax.net.ssl.SSLSocket wrap(Object tls, Socket s, String host, int port) throws java.io.IOException { throw new java.io.IOException(); }
    static int connectPort(android.content.Context c, String host) { return 0; }
}
