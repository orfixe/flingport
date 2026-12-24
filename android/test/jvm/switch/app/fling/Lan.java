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
    /** Fake TVs that speak plain HTTP: their address → the port of 127.0.0.1 where they are. */
    static final java.util.Map<String, Integer> AT = new java.util.concurrent.ConcurrentHashMap<>();
    static java.net.HttpURLConnection open(java.net.URL u) throws java.io.IOException {
        Integer p = AT.get(u.getHost());
        if (p == null) throw new java.net.ConnectException("nobody at " + u.getHost());
        return (java.net.HttpURLConnection) new java.net.URL("http", "127.0.0.1", p, u.getFile()).openConnection();
    }
    static java.net.DatagramSocket udp(String host) throws java.io.IOException { throw new java.io.IOException("no search here"); }
    /** Wake-on-LAN packets sent, by address. */
    static final java.util.List<String> WOKEN = new java.util.concurrent.CopyOnWriteArrayList<>();
    static boolean wake(String host, java.util.List<byte[]> packets) { WOKEN.add(host); return true; }
    static Socket socket(String host) {
        return new Socket() {
            @Override public void connect(java.net.SocketAddress a, int ms) throws java.io.IOException {
                java.net.InetSocketAddress to = (java.net.InetSocketAddress) a;
                super.connect(adb > 0 && to.getPort() == 5555 ? new java.net.InetSocketAddress(to.getAddress(), adb) : to, ms);
            }
        };
    }
}
