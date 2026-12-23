// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.net.Socket;

/** JVM-only: no networks to choose from. */
final class Lan {
    static void init(android.content.Context c) {}
    static void watch(Socket s) {}
    /** Where the fake TV's port 5555 really is; 0: there. */
    static volatile int adb;
    static Socket socket(String host) {
        return new Socket() {
            @Override public void connect(java.net.SocketAddress a, int ms) throws java.io.IOException {
                java.net.InetSocketAddress to = (java.net.InetSocketAddress) a;
                super.connect(adb > 0 && to.getPort() == 5555 ? new java.net.InetSocketAddress(to.getAddress(), adb) : to, ms);
            }
        };
    }
}
