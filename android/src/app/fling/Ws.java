// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.util.Base64;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;

/** A minimal RFC 6455 client: text frames out (masked), text/ping/close in. */
final class Ws {
    interface OnText { void on(String s); }

    private static final int MAX_FRAME = 1 << 20;
    private final Socket sock;
    private final String hostPort, path;
    private final OnText onText;
    private final Runnable onClose;
    private OutputStream out;
    private InputStream in;
    private volatile boolean closed;
    private final SecureRandom rnd = new SecureRandom();
    /** > 0: no frame from the peer for this long (the owner pings it) and the link counts as dead. */
    int deadMs;
    private volatile int armMs;

    Ws(Socket sock, String hostPort, String path, OnText onText, Runnable onClose) {
        this.sock = sock; this.hostPort = hostPort; this.path = path; this.onText = onText; this.onClose = onClose;
    }

    void start() throws IOException { start(6000); }

    void start(int timeoutMs) throws IOException {
        try (Limit all = new Limit(sock, 2L * timeoutMs)) {      // header after header would never end
            try { hello(timeoutMs); } catch (IOException e) { throw all.why(e); }
        }
        sock.setSoTimeout(Math.max(0, deadMs));
        Thread t = new Thread(this::readLoop, "fling-ws");
        t.setDaemon(true);
        t.start();
    }

    private void hello(int timeoutMs) throws IOException {
        sock.setSoTimeout(timeoutMs);
        out = sock.getOutputStream();
        in = sock.getInputStream();
        byte[] k = new byte[16];
        rnd.nextBytes(k);
        String req = "GET " + path + " HTTP/1.1\r\nHost: " + hostPort + "\r\nUpgrade: websocket\r\n"
                + "Connection: Upgrade\r\nSec-WebSocket-Key: " + Base64.encodeToString(k, Base64.NO_WRAP)
                + "\r\nSec-WebSocket-Version: 13\r\n\r\n";
        out.write(req.getBytes(StandardCharsets.US_ASCII));
        out.flush();
        String status = line();
        if (status == null || !status.contains(" 101")) throw new IOException("WebSocket: " + status);
        for (String h; (h = line()) != null && !h.isEmpty(); ) { /* headers */ }
    }

    private String line() throws IOException {
        StringBuilder b = new StringBuilder();
        for (int c; (c = in.read()) != -1; ) {
            if (c == '\n') return b.toString().trim();
            if (b.length() > 8192) throw new IOException("header too long");
            b.append((char) c);
        }
        return b.length() == 0 ? null : b.toString();
    }

    private void readFully(byte[] b) throws IOException {
        int off = 0;
        while (off < b.length) {
            int n = in.read(b, off, b.length - off);
            if (n < 0) throw new IOException("closed");
            off += n;
        }
    }

    private void readLoop() {
        try {
            ByteArrayOutputStream msg = new ByteArrayOutputStream();
            while (!closed) {
                int b0 = in.read(), b1 = in.read();
                if (b0 < 0 || b1 < 0) break;
                int op = b0 & 0x0f;
                long len = b1 & 0x7f;
                if (len == 126) { byte[] e = new byte[2]; readFully(e); len = ((e[0] & 0xff) << 8) | (e[1] & 0xff); }
                else if (len == 127) { byte[] e = new byte[8]; readFully(e); len = 0; for (byte x : e) len = (len << 8) | (x & 0xff); }
                if (len < 0 || len > MAX_FRAME) break;          // 8 bytes of length can say "less than nothing"
                byte[] mask = null;
                if ((b1 & 0x80) != 0) { mask = new byte[4]; readFully(mask); }
                byte[] p = new byte[(int) len];
                readFully(p);
                if (mask != null) for (int i = 0; i < p.length; i++) p[i] ^= mask[i & 3];
                if (op == 8) break;
                if (op == 9) { frame(10, p); continue; }
                if (op == 10 && armMs > 0 && deadMs == 0) { deadMs = armMs; sock.setSoTimeout(deadMs); }
                if (op == 1 || op == 0) {
                    msg.write(p);
                    if (msg.size() > MAX_FRAME) break;
                    if ((b0 & 0x80) != 0) {
                        String s = new String(msg.toByteArray(), StandardCharsets.UTF_8);
                        msg.reset();
                        // org.json reads brackets in brackets one call deeper each: 300 KB of them end the thread's stack
                        try { onText.on(s); }
                        catch (RuntimeException | StackOverflowError e) { Diag.log("ws", "message dropped: " + e); }
                    }
                }
            }
        } catch (IOException ignored) {
        } finally {
            boolean was = closed;
            close();
            if (!was) onClose.run();
        }
    }

    synchronized void send(String text) throws IOException { frame(1, text.getBytes(StandardCharsets.UTF_8)); }

    void ping() throws IOException { frame(9, new byte[0]); }

    /** Pings the peer every `everyMs` while the link is open. From its first answer on, no frame for
     *  `silentMs` and the link counts as dead (onClose): one that never answers a ping is left alone. */
    void watch(int everyMs, int silentMs) {
        armMs = silentMs;
        Thread t = new Thread(() -> {
            while (!closed) {
                try {
                    Thread.sleep(everyMs);
                    if (!closed) ping();
                } catch (InterruptedException e) {
                    return;
                } catch (IOException e) {                        // the read loop sees it and says so
                    try { sock.close(); } catch (IOException ignored) {}
                    return;
                }
            }
        }, "fling-ws-ping");
        t.setDaemon(true);
        t.start();
    }

    private synchronized void frame(int op, byte[] p) throws IOException {
        if (closed) throw new IOException("closed");
        ByteArrayOutputStream f = new ByteArrayOutputStream();
        f.write(0x80 | op);
        if (p.length < 126) f.write(0x80 | p.length);
        else if (p.length < 65536) { f.write(0x80 | 126); f.write(p.length >> 8); f.write(p.length & 0xff); }
        else { f.write(0x80 | 127); for (int i = 7; i >= 0; i--) f.write((int) (((long) p.length >> (8 * i)) & 0xff)); }
        byte[] m = new byte[4];
        rnd.nextBytes(m);
        f.write(m);
        for (int i = 0; i < p.length; i++) f.write(p[i] ^ m[i & 3]);
        out.write(f.toByteArray());
        out.flush();
    }

    void close() {
        closed = true;
        try { sock.close(); } catch (IOException ignored) {}
    }
}
