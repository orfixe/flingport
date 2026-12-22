// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** "Does the device itself answer on this port?" Behind a VPN that accepts every connection
 *  (TUN mode), a connect alone proves nothing: only the device's own protocol counts.
 *  Plain Java (no Android): checked on the JVM by TalkBackCheck. */
final class TalkBack {
    private TalkBack() {}

    static final int ADB_PORT = 5555, CNXN = 0x4e584e43, AUTH = 0x48545541, STLS = 0x534c5453;

    /** An ADB CNXN packet ("host::"): adbd answers it with AUTH (or CNXN / STLS) and says nothing
     *  to HTTP. Only the RSA key that may follow makes the TV ask "Allow debugging?"; this alone
     *  never does. The checksum is the byte sum: adbd checks it on the first packet. */
    static byte[] adbHello() {
        byte[] data = "host::\0".getBytes(StandardCharsets.US_ASCII);
        int sum = 0;
        for (byte x : data) sum += x & 0xFF;
        ByteBuffer b = ByteBuffer.allocate(24 + data.length).order(ByteOrder.LITTLE_ENDIAN);
        b.putInt(CNXN).putInt(0x01000000).putInt(256 * 1024).putInt(data.length).putInt(sum).putInt(~CNXN);
        b.put(data);
        return b.array();
    }

    /** What to send so the device says something: a GET, or an ADB hello to adbd. */
    static byte[] hello(int port) {
        return port == ADB_PORT ? adbHello() : "GET / HTTP/1.0\r\n\r\n".getBytes(StandardCharsets.US_ASCII);
    }

    /** Milliseconds a connect takes, or -1. `s` is not connected yet, and is closed after. Blocking. */
    static long connectMs(Socket s, String host, int port, int timeoutMs) {
        try (Socket sock = s) {
            InetAddress a = InetAddress.getByName(host);       // the name lookup is not part of the measurement
            long t0 = System.nanoTime();
            sock.connect(new InetSocketAddress(a, port), timeoutMs);
            // 0 ms is a real sub-ms connect on LAN — callers that show it use "<1 ms", not "0".
            return Math.max(0, (System.nanoTime() - t0) / 1_000_000);
        } catch (Exception e) { return -1; }
    }

    /** The ports where the device speaks TLS: Cast, the Android TV remote and its pairing, Samsung, LG. */
    private static boolean tls(int port) { return port == 8009 || port == 6466 || port == 6467 || port == 8002 || port == 3001; }

    /** Milliseconds until host:port answers in its own protocol (connect included), or -1: refused, no
     *  connection within timeoutMs, silence for answerMs after it, or words of something else.
     *  A TLS port shows its certificate, adbd answers the hello, the rest speak HTTP. `s` is not
     *  connected yet, and is closed after. Blocking. */
    static long ms(Socket s, String host, int port, int timeoutMs, int answerMs) { return ms(s, host, port, port, timeoutMs, answerMs); }

    /** `as`: the port whose protocol is expected (the checks use ports of their own). */
    static long ms(Socket s, String host, int port, int as, int timeoutMs, int answerMs) {
        try (Socket sock = s) {
            InetAddress a = InetAddress.getByName(host);
            long t0 = System.nanoTime();
            sock.connect(new InetSocketAddress(a, port), timeoutMs);
            sock.setSoTimeout(answerMs);
            if (!(tls(as) ? certificate(sock, host, port) : answers(sock, as))) return -1;
            return Math.max(1, (System.nanoTime() - t0) / 1_000_000);
        } catch (Exception e) { return -1; }
    }

    private static boolean answers(Socket s, int as) throws IOException {
        OutputStream o = s.getOutputStream();
        o.write(hello(as));
        o.flush();
        byte[] b = new byte[4];
        new DataInputStream(s.getInputStream()).readFully(b);
        if (as != ADB_PORT) return new String(b, StandardCharsets.US_ASCII).equals("HTTP");
        int cmd = ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN).getInt();
        return cmd == CNXN || cmd == AUTH || cmd == STLS;
    }

    /** A TLS server showed a certificate: enough, the handshake ends there. (The remote's port wants
     *  one from the phone after that, and may not say a word to a plain GET.) */
    private static boolean certificate(Socket s, String host, int port) throws Exception {
        final boolean[] shown = {false};
        SSLContext c = SSLContext.getInstance("TLS");
        c.init(null, new TrustManager[]{new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException { throw new CertificateException("a client"); }
            public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
                shown[0] = chain != null && chain.length > 0;
                throw new CertificateException("seen");         // nothing is sent over this connection
            }
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
        }}, null);
        try (SSLSocket t = (SSLSocket) c.getSocketFactory().createSocket(s, host, port, true)) {
            t.startHandshake();
        } catch (IOException ended) { /* always */ }
        return shown[0];
    }
}
