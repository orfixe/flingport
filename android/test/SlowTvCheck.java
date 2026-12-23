// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.DataInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** JVM self-check, the other half of LimitCheck: a TV that is slow for a good reason (somebody walks to it to
 *  press "Allow", types its code, a big file, an installation, a quiet link) is waited for, longer than every
 *  limit; and a TV that floods, stops reading or breaks off neither fills the phone's memory nor holds a thread.
 *  Real sockets against a fake TV on this computer. */
public final class SlowTvCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS SlowTvCheck " + SlowTvCheck.checks + " " + SlowTvCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private interface Talk { void with(DataInputStream in, OutputStream out) throws Exception; }

    /** A TV that takes every connection and says what `t` says; `buffer` > 0: how little it takes unread. */
    private static ServerSocket tv(int buffer, Talk t) throws Exception {
        ServerSocket s = new ServerSocket();
        if (buffer > 0) s.setReceiveBufferSize(buffer);
        s.bind(new java.net.InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 5);
        Thread a = new Thread(() -> {
            while (!s.isClosed()) try {
                Socket c = s.accept();
                Thread x = new Thread(() -> { try (Socket k = c) { t.with(new DataInputStream(k.getInputStream()), k.getOutputStream()); } catch (Exception ignored) {} });
                x.setDaemon(true);
                x.start();
            } catch (Exception e) { return; }
        });
        a.setDaemon(true);
        a.start();
        return s;
    }

    /** What the call gave ("null" too), the exception's name, or "hangs" when it is still at it after `ms`. */
    private static String within(int ms, Callable<?> c) throws Exception {
        String[] end = {"hangs"};
        CountDownLatch over = new CountDownLatch(1);
        Thread t = new Thread(() -> {
            try { end[0] = String.valueOf(c.call()); } catch (Throwable e) { end[0] = e.getClass().getSimpleName(); }
            over.countDown();
        });
        t.setDaemon(true);
        t.start();
        over.await(ms, TimeUnit.MILLISECONDS);
        return end[0];
    }

    private static boolean soon(int ms, java.util.function.BooleanSupplier b) throws Exception {
        for (long end = System.nanoTime() + ms * 1_000_000L; System.nanoTime() < end; Thread.sleep(10)) if (b.getAsBoolean()) return true;
        return b.getAsBoolean();
    }

    /** The limits of the app are longer than a check should take. */
    private static void shorter(Class<?> c, String field, long ms) throws Exception {
        java.lang.reflect.Field f = c.getDeclaredField(field);
        f.setAccessible(true);
        f.setLong(null, ms);
    }

    private static void line(InputStream in) throws Exception { for (int n = 0, c; n < 4 && (c = in.read()) >= 0; ) n = c == '\r' || c == '\n' ? n + 1 : 0; }

    private static void frame(OutputStream o, String w) throws Exception { o.write(new byte[]{(byte) 0x81, (byte) w.length()}); o.write(w.getBytes()); o.flush(); }

    public static void main(String[] a) throws Exception {
        List<Throwable> crash = new CopyOnWriteArrayList<>();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> crash.add(e));
        limit();
        ws();
        check("a frame of a nonsense length ends the app: " + crash, crash.isEmpty());
        code();
        java.io.File dir = java.nio.file.Files.createTempDirectory("slow-tv-check").toFile();
        android.content.Context c = new android.content.Context();
        c.files = dir;
        shorter(Adb.class, "helloMs", 1000);
        shorter(AdbLink.class, "hungMs", 700);
        allow(c);
        links(c);
        check("nothing ended a thread: " + crash, crash.isEmpty());
        java.io.File[] f = dir.listFiles();
        if (f != null) for (java.io.File x : f) x.delete();
        dir.delete();
        System.out.println(failures == 0 ? "SlowTvCheck: all " + checks + " checks passed" : "SlowTvCheck: " + failures + " of " + checks + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void limit() throws Exception {
        CountDownLatch never = new CountDownLatch(1), closed = new CountDownLatch(1);
        new Limit(() -> { try { never.await(); } catch (InterruptedException ignored) {} }, 50);
        Thread.sleep(150);
        new Limit(closed::countDown, 50);
        check("one connection that doesn't close holds up every other limit", closed.await(2, TimeUnit.SECONDS));
        AtomicInteger shut = new AtomicInteger();
        Limit l = new Limit(shut::incrementAndGet, 200);
        Thread.sleep(100);
        l.more(500);
        Thread.sleep(300);
        check("given more time, it is cut off at the first one", shut.get() == 0 && !l.over());
        l.close();
        Thread.sleep(400);
        check("finished in time, and closed afterwards", shut.get() == 0);
        never.countDown();
    }

    // ---- the LG and Samsung link

    private static void ws() throws Exception {
        List<String> got = new CopyOnWriteArrayList<>();
        try (ServerSocket tv = tv(0, (in, out) -> {
            line(in);
            Thread.sleep(300);                                              // busy with a video
            out.write("HTTP/1.1 101 ok\r\n\r\n".getBytes());
            out.flush();
            Thread.sleep(1800);                                             // "Allow?" is on its screen
            frame(out, "allowed");
            Thread.sleep(2000);
        })) {
            CountDownLatch ended = new CountDownLatch(1);
            Ws w = new Ws(new Socket("127.0.0.1", tv.getLocalPort()), "tv", "/", got::add, ended::countDown);
            w.start(500);                                                   // its limit: 1 s
            check("a quiet healthy link is cut off", !ended.await(1500, TimeUnit.MILLISECONDS));
            check("the answer after \"Allow\" is lost: " + got, soon(1500, () -> got.contains("allowed")));
            w.close();
        }
        byte[][] ends = {
                {(byte) 0x81, 127, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xF0},   // a length below zero
                {(byte) 0x81, 127, 0, 0, 0, 1, 0, 0, 0, 0},                 // 4 GB
                {(byte) 0x81, 100, 'h', 'a', 'l', 'f'}};                    // and gone
        for (int i = 0; i < ends.length; i++) {
            byte[] say = ends[i];
            boolean stays = i < 2;
            try (ServerSocket tv = tv(0, (in, out) -> {
                line(in);
                out.write("HTTP/1.1 101 ok\r\n\r\n".getBytes());
                out.write(say);
                out.flush();
                if (stays) Thread.sleep(5000);
            })) {
                CountDownLatch ended = new CountDownLatch(1);
                new Ws(new Socket("127.0.0.1", tv.getLocalPort()), "tv", "/", got::add, ended::countDown).start(500);
                check("broken frame " + i + ": the remote isn't told the link is gone", ended.await(2, TimeUnit.SECONDS));
            }
        }
    }

    // ---- pairing with an Android TV: the person types the code in their own time

    private static byte[] pair(int field) {
        byte[] d = new Proto.W().varint(1, 2).varint(2, 200).msg(field, new Proto.W().varint(1, 1)).out();
        byte[] f = new byte[d.length + 1];
        f[0] = (byte) d.length;
        System.arraycopy(d, 0, f, 1, d.length);
        return f;
    }

    private static void code() throws Exception {
        shorter(Atv.class, "pairMs", 400);
        FakeSocket s = new FakeSocket();
        Tls.TVS.put("192.0.2.10", port -> s);
        List<String> said = new CopyOnWriteArrayList<>();
        Atv atv = new Atv(new android.content.Context(), new Atv.Listener() {
            @Override public void onPower(Boolean on) {}
            @Override public void onApp(String pkg) {}
            @Override public void onPairing(String state, String message) { said.add(state); }
            @Override public void onError(String message) {}
        });
        atv.startPairing("192.0.2.10");
        for (int f : new int[]{11, 20, 31}) { Thread.sleep(250); s.say(pair(f)); }   // each in time, together not
        check("a TV that takes a moment for every step: " + said, soon(2000, () -> said.contains("pin")));
        Thread.sleep(1500);
        check("the code window closes while the person types", !s.shut && !said.contains("failed"));
        java.security.MessageDigest h = java.security.MessageDigest.getInstance("SHA-256");
        for (int i = 0; i < 2; i++) {
            h.update(Tls.unsigned(FakeSocket.KEY.getModulus()));
            h.update(Tls.unsigned(FakeSocket.KEY.getPublicExponent()));
        }
        h.update(new byte[]{0x12, 0x34});
        atv.finishPairing(String.format("%02X1234", h.digest()[0] & 255));
        Thread.sleep(200);
        s.say(pair(41));
        check("the code typed late isn't taken: " + said, soon(2000, () -> atv.paired("192.0.2.10")));
    }

    // ---- debugging (ADB)

    private static void say(OutputStream o, int cmd, int a0, int a1, byte[] d) throws Exception { Adb.send(o, cmd, a0, a1, d); }

    private static void welcome(DataInputStream in, OutputStream out) throws Exception {
        Adb.read(in);
        say(out, Adb.CNXN, 0x01000001, 256 * 1024, "device::".getBytes());
    }

    private static void allow(android.content.Context c) throws Exception {
        try (ServerSocket tv = tv(0, (in, out) -> {
            Adb.read(in);
            say(out, Adb.AUTH, 1, 0, new byte[20]);
            while (Adb.read(in).a0 != 3) say(out, Adb.AUTH, 1, 0, new byte[20]);   // the key isn't known: it is sent, and the TV asks
            Thread.sleep(2500);                                             // the person gets up and presses "Allow"
            say(out, Adb.CNXN, 0x01000001, 4096, "device::".getBytes());
            Thread.sleep(2000);
        })) {
            Adb adb = new Adb(c);
            adb.promptNow("127.0.0.1");
            String r = within(6000, () -> { try (Socket s = adb.connect("127.0.0.1", tv.getLocalPort()).sock) { return "in"; } });
            check("\"Allow debugging?\" is taken back before the person gets to the TV: " + r, r.equals("in"));
        }
        for (String how : new String[]{"silent", "gone", "huge", "asks for ever"}) {
            try (ServerSocket tv = tv(0, (in, out) -> {
                Adb.read(in);
                if (how.equals("silent")) Thread.sleep(20000);
                if (how.equals("gone")) { out.write(new byte[10]); out.flush(); }
                if (how.equals("huge")) {
                    out.write(ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN).putInt(Adb.CNXN).putInt(1).putInt(1).putInt(0x7FFFFFFF).putInt(0).putInt(0).array());
                    out.flush();
                    Thread.sleep(20000);
                }
                while (true) { say(out, Adb.AUTH, 1, 0, new byte[20]); Adb.read(in); }
            })) {
                Adb adb = new Adb(c);
                long t0 = System.nanoTime();
                String r = within(5000, () -> adb.connect("127.0.0.1", tv.getLocalPort()));
                check("a hello, " + how + ": " + r + " in " + (System.nanoTime() - t0) / 1_000_000 + " ms", r.endsWith("Exception"));
            }
        }
    }

    private static final AtomicInteger flooded = new AtomicInteger(), given = new AtomicInteger();

    /** One stream at a time, by what is asked of it. */
    private static final Talk DEVICE = (in, out) -> {
        welcome(in, out);
        while (true) {
            Adb.Msg o = Adb.read(in);
            if (o.cmd != Adb.OPEN) continue;
            String what = new String(o.data);
            say(out, Adb.OKAY, 7, o.a0, null);
            if (what.startsWith("shell:pm install")) {                      // minutes on a real TV
                Thread.sleep(2000);
                say(out, Adb.WRTE, 7, o.a0, "Success".getBytes());
                Adb.read(in);
                say(out, Adb.CLSE, 7, o.a0, null);
            } else if (what.startsWith("shell:echo")) {
                say(out, Adb.WRTE, 7, o.a0, "x".getBytes());
                Adb.read(in);
                say(out, Adb.CLSE, 7, o.a0, null);
            } else if (what.startsWith("shell:cut")) {
                say(out, Adb.WRTE, 7, o.a0, "hal".getBytes());
                return;
            } else if (what.startsWith("shell:flood")) {                    // doesn't wait to be told "go on"
                byte[] mb = new byte[1 << 20];
                while (true) { say(out, Adb.WRTE, 7, o.a0, mb); flooded.incrementAndGet(); }
            } else if (what.startsWith("shell:cat")) {                      // 40 MB, as fast as it is told "go on"
                for (int i = 0; i < 160; i++) {
                    say(out, Adb.WRTE, 7, o.a0, new byte[256 * 1024]);
                    given.set(i + 1);
                    if (Adb.read(in).cmd != Adb.OKAY) return;
                }
                say(out, Adb.CLSE, 7, o.a0, null);
            } else if (what.startsWith("sync:")) {
                int chunks = 0;
                while (true) {
                    Adb.Msg m = Adb.read(in);
                    if (m.cmd != Adb.WRTE) return;
                    String s = new String(m.data, 0, Math.min(4, m.data.length), "US-ASCII");
                    if (s.equals("DATA")) { chunks++; Thread.sleep(150); }  // a slow memory
                    say(out, Adb.OKAY, 7, o.a0, null);
                    if (s.equals("DONE")) {
                        Thread.sleep(1500);                                 // it writes what it has to the memory
                        say(out, Adb.WRTE, 7, o.a0, ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).put("OKAY".getBytes()).putInt(0).array());
                        Adb.read(in);
                    } else if (s.equals("QUIT")) break;
                }
            }
        }
    };

    private static void links(android.content.Context c) throws Exception {
        try (ServerSocket tv = tv(0, DEVICE)) {
            AdbLink l = AdbLink.open(new Adb(c), "127.0.0.1", tv.getLocalPort());
            Thread.sleep(2500);                                             // LIVE: a still picture
            check("a quiet link to the TV is cut off", l.isOpen());
            check("…and answers", within(2000, () -> l.shell("echo", 300)).equals("x"));
            check("an installation is cut off as a hung command", within(6000, () -> l.shell("pm install x", 300)).equals("Success"));
            long[] sent = {0};
            String r = within(15000, () -> { l.push(new java.io.ByteArrayInputStream(new byte[20 * 65536 + 5]), "/x", 0644, n -> sent[0] = n); return "pushed"; });
            check("a big file to a slow TV: " + r + " after " + sent[0], r.equals("pushed") && sent[0] == 20 * 65536 + 5);
            AdbLink.Stream cat = l.open("shell:cat", 2000);                 // the phone's memory card is slower than the Wi-Fi
            Thread.sleep(1000);
            check("a fast file piles up in memory: " + given.get() / 4 + " MB", given.get() / 4 <= 9);
            long[] all = {0};
            within(8000, () -> { byte[] b = new byte[65536]; for (int n; (n = cat.in.read(b, 0, b.length)) > 0; ) all[0] += n; return null; });
            check("the TV made to wait isn't told to go on: " + all[0], all[0] == 160 * 256 * 1024L);
            check("half an answer passes for a whole one", within(3000, () -> l.shell("cut", 300)).endsWith("Exception"));
            check("the link is known to be gone", soon(1000, () -> !l.isOpen()));
            l.close();

            AdbLink f = AdbLink.open(new Adb(c), "127.0.0.1", tv.getLocalPort());
            AdbLink.Stream st = f.open("shell:flood", 2000);                // read by nobody for now
            boolean cut = soon(4000, () -> !st.isOpen());
            check("a flood nobody reads fills the memory: " + flooded.get() + " MB", cut && flooded.get() < 60);
            f.close();
        }
        try (ServerSocket tv = tv(4096, (in, out) -> {
            welcome(in, out);
            Adb.Msg o = Adb.read(in);
            while (true) { say(out, Adb.OKAY, 7, o.a0, null); if (new String(Adb.read(in).data).contains("/x")) break; }
            say(out, Adb.OKAY, 7, o.a0, null);
            Thread.sleep(60000);                                            // stops reading in the middle of the file
        })) {
            shorter(AdbLink.class, "writeMs", 700);
            AdbLink l = AdbLink.open(new Adb(c), "127.0.0.1", tv.getLocalPort());
            String r = within(20000, () -> { l.push(new byte[4 << 20], "/x", 0644); return "pushed"; });
            check("a TV that stops reading holds the installation for ever: " + r, r.endsWith("Exception"));
            l.close();
        }
    }
}
