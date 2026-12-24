// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.IOException;
import java.security.cert.X509Certificate;
import java.util.Map;
import java.util.List;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;

import javax.net.ssl.SSLSocket;

/** JVM-only: connects to the fake TVs of SwitchCheck instead of the network. */
final class Tls {
    /** A TV: what it does when the phone connects to one of its ports. */
    interface Tv { FakeSocket accept(int port) throws Exception; }
    static final Map<String, Tv> TVS = new ConcurrentHashMap<>();
    static final List<String> KNOCKS = new CopyOnWriteArrayList<>();
    static final List<String> LEARNT = new CopyOnWriteArrayList<>();

    static void init(android.content.Context c) {}
    static final class Identity {
        final KeyBook.Atv kept;
        final X509Certificate cert;
        Identity(KeyBook.Atv a) { kept = a; cert = FakeSocket.CERT; }
    }
    static Identity own(android.content.Context c) { return new Identity(KeyVault.OWN); }
    static Identity identity(android.content.Context c, String host) { return own(c); }
    static SSLSocket connect(String host, int port, Identity me, int ms) throws Exception {
        KNOCKS.add(host + ":" + port);
        return TVS.get(host).accept(port);
    }
    static SSLSocket connectUnpinned(String host, int port, Identity me, int ms) throws Exception { return connect(host, port, me, ms); }
    static void learn(String host, int port, X509Certificate c) { LEARNT.add(host); }
    static void forget(String host) {}
    static boolean pinned(String host, int port) { return true; }
    static byte[] unsigned(java.math.BigInteger n) {
        byte[] b = n.toByteArray();
        return b[0] == 0 && b.length > 1 ? java.util.Arrays.copyOfRange(b, 1, b.length) : b;
    }
    static void closeQuietly(java.io.Closeable c) { if (c != null) try { c.close(); } catch (IOException ignored) {} }
}
