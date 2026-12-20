// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;

/** "Does the device itself answer on this port?" Behind a VPN that accepts every connection
 *  (TUN mode), a connect alone proves nothing: only bytes back from the device count.
 *  Plain Java (no Android): checked on the JVM by TalkBackCheck. */
final class TalkBack {
    private TalkBack() {}

    static final int ADB_PORT = 5555, CNXN = 0x4e584e43;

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

    /** What to send so the device says something: a GET (an HTTP port answers it, a TLS one sends
     *  an alert), an ADB hello to adbd. */
    static byte[] hello(int port) {
        return port == ADB_PORT ? adbHello() : "GET / HTTP/1.0\r\n\r\n".getBytes(StandardCharsets.US_ASCII);
    }

    /** Milliseconds until host:port says something back (connect included), or -1: refused, no
     *  connection within timeoutMs, or silence for answerMs after it. Blocking. */
    static long ms(String host, int port, int timeoutMs, int answerMs) {
        return ms(host, port, hello(port), timeoutMs, answerMs);
    }

    static long ms(String host, int port, byte[] hello, int timeoutMs, int answerMs) {
        try (Socket s = new Socket()) {
            InetAddress a = InetAddress.getByName(host);
            long t0 = System.nanoTime();
            s.connect(new InetSocketAddress(a, port), timeoutMs);
            s.setSoTimeout(answerMs);
            OutputStream o = s.getOutputStream();
            o.write(hello);
            o.flush();
            if (s.getInputStream().read() < 0) return -1;
            return Math.max(1, (System.nanoTime() - t0) / 1_000_000);
        } catch (Exception e) { return -1; }
    }
}
