// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** JVM self-check of the WebSocket the Samsung and LG remotes speak (Ws.java) against a fake TV on
 *  this computer: words both ways, a TV that vanishes without a goodbye, one that answers no ping.
 *  Run by test/run-checks.sh. */
public final class WsCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS WsCheck " + WsCheck.checks + " " + WsCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    /** Says "hi", then answers pings while `alive`; counts them. */
    private static final class Tv implements AutoCloseable {
        final ServerSocket at = new ServerSocket(0, 1, InetAddress.getLoopbackAddress());
        final AtomicInteger pings = new AtomicInteger();
        final StringBuffer heard = new StringBuffer();
        volatile boolean alive;
        volatile Socket s;

        Tv(boolean answers) throws Exception {
            alive = answers;
            Thread t = new Thread(() -> { try { serve(); } catch (Exception ignored) {} });
            t.setDaemon(true);
            t.start();
        }

        private void serve() throws Exception {
            s = at.accept();
            InputStream in = s.getInputStream();
            OutputStream out = s.getOutputStream();
            StringBuilder h = new StringBuilder();
            while (h.indexOf("\r\n\r\n") < 0) h.append((char) in.read());
            out.write("HTTP/1.1 101 Switching Protocols\r\n\r\n".getBytes(StandardCharsets.US_ASCII));
            out.write(new byte[]{(byte) 0x81, 2, 'h', 'i'});
            while (true) {
                int b0 = in.read(), n = in.read() & 0x7f;           // the phone's frames are short and masked
                byte[] m = in.readNBytes(4), p = in.readNBytes(n);
                if (b0 < 0) return;
                for (int i = 0; i < p.length; i++) p[i] ^= m[i & 3];
                if ((b0 & 15) == 1) heard.append(new String(p, StandardCharsets.UTF_8));
                if (heard.indexOf("bye") >= 0) out.write(new byte[]{(byte) 0x88, 0});        // the TV ends it, the socket stays
                if (heard.indexOf("big") >= 0) out.write(new byte[]{(byte) 0x81, 127, 0, 0, 0, 0, 0x7f, 0, 0, 0});   // "2 GB follow"
                if ((b0 & 15) != 9) continue;
                pings.incrementAndGet();
                if (alive) out.write(new byte[]{(byte) 0x8a, 0});
            }
        }

        @Override public void close() throws Exception { at.close(); if (s != null) s.close(); }
    }

    private static Ws open(Tv tv, CountDownLatch hi, CountDownLatch end) throws Exception {
        Ws w = new Ws(new Socket(InetAddress.getLoopbackAddress(), tv.at.getLocalPort()), "tv", "/", t -> { if (t.equals("hi")) hi.countDown(); }, end::countDown);
        w.start();
        return w;
    }

    public static void main(String[] a) throws Exception {
        CountDownLatch hi = new CountDownLatch(1), end = new CountDownLatch(1);
        try (Tv tv = new Tv(true)) {
            Ws w = open(tv, hi, end);
            w.watch(100, 1000);
            check("the TV's word arrives", hi.await(2, TimeUnit.SECONDS));
            w.send("key");
            check("a TV that answers pings stays", !end.await(2000, TimeUnit.MILLISECONDS));
            check("ours arrives", tv.heard.toString().equals("key"));
            tv.alive = false;                                       // the plug is pulled: the socket says nothing
            check("one that stopped answering is gone", end.await(4, TimeUnit.SECONDS));
            boolean refused = false;
            try { w.send("key"); } catch (java.io.IOException e) { refused = true; }
            check("and takes no more keys", refused);
        }
        CountDownLatch end2 = new CountDownLatch(1);
        try (Tv tv = new Tv(false)) {
            Ws w = open(tv, new CountDownLatch(1), end2);
            w.watch(100, 500);
            check("a TV that never answered a ping is left alone", !end2.await(2000, TimeUnit.MILLISECONDS) && tv.pings.get() > 3);
            w.close();
            check("closed here: nothing is told", !end2.await(300, TimeUnit.MILLISECONDS));
            int n = tv.pings.get();
            Thread.sleep(400);
            check("and no more pings", tv.pings.get() <= n + 1);
        }
        for (String word : new String[]{"bye", "big"}) {
            CountDownLatch hi3 = new CountDownLatch(1), end3 = new CountDownLatch(1);
            try (Tv tv = new Tv(true)) {
                Ws w = open(tv, hi3, end3);
                check("the link is up before " + word, hi3.await(2, TimeUnit.SECONDS));
                w.send(word);
                check("the link ends on " + word, end3.await(2, TimeUnit.SECONDS));
            }
        }
        System.out.println(failures == 0 ? "WsCheck: all " + checks + " checks passed" : "WsCheck: " + failures + " of " + checks + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }
}
