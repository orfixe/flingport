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

/** JVM self-check: a TV that answers without end, a drop at a time, or with nonsense holds nothing up and
 *  crashes nothing (Limit.java and those who use it). Real sockets against a fake TV on this computer. */
public final class LimitCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS LimitCheck " + LimitCheck.checks + " " + LimitCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private interface Talk { void with(DataInputStream in, OutputStream out) throws Exception; }

    /** A TV that takes every connection and says what `t` says. */
    private static ServerSocket tv(Talk t) throws Exception {
        ServerSocket s = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"));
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

    /** What the call threw, "done", or "hangs" when it is still at it after `ms`. */
    private static String within(int ms, Callable<?> c) throws Exception {
        String[] end = {"hangs"};
        CountDownLatch over = new CountDownLatch(1);
        Thread t = new Thread(() -> {
            try { c.call(); end[0] = "done"; } catch (Throwable e) { end[0] = e.getClass().getSimpleName(); }
            over.countDown();
        });
        t.setDaemon(true);
        t.start();
        over.await(ms, TimeUnit.MILLISECONDS);
        return end[0];
    }

    /** The limits of the app are longer than a check should take. */
    private static void shorter(Class<?> c, String field, long ms) throws Exception {
        try { java.lang.reflect.Field f = c.getDeclaredField(field); f.setAccessible(true); f.setLong(null, ms); } catch (NoSuchFieldException old) { System.out.println("no " + field); }
    }

    private static void line(InputStream in) throws Exception { for (int n = 0, c; n < 4 && (c = in.read()) >= 0; ) n = c == '\r' || c == '\n' ? n + 1 : 0; }

    private static void say(OutputStream o, int cmd, int a0, int a1, byte[] d) throws Exception { Adb.send(o, cmd, a0, a1, d); }

    public static void main(String[] a) throws Exception {
        // ---- the LG and Samsung link (Ws)
        try (ServerSocket tv = tv((in, out) -> {
            line(in);
            out.write("HTTP/1.1 101 ok\r\n".getBytes());
            for (int i = 0; ; i++) { out.write(("X-" + i + ": b\r\n").getBytes()); out.flush(); Thread.sleep(50); }
        })) {
            Socket s = new Socket("127.0.0.1", tv.getLocalPort());
            String r = within(4000, () -> { new Ws(s, "tv", "/", t -> {}, () -> {}).start(500); return null; });
            check("headers without end hold up the remote: " + r, r.equals("SocketTimeoutException"));
        }
        List<String> got = new CopyOnWriteArrayList<>();
        List<Throwable> crash = new CopyOnWriteArrayList<>();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> crash.add(e));
        try (ServerSocket tv = tv((in, out) -> {
            line(in);
            out.write("HTTP/1.1 101 ok\r\n\r\n".getBytes());
            for (String w : new String[]{"deep", "bad", "good"}) { out.write(new byte[]{(byte) 0x81, (byte) w.length()}); out.write(w.getBytes()); }
            out.flush();
            Thread.sleep(3000);
        })) {
            CountDownLatch good = new CountDownLatch(1);
            new Ws(new Socket("127.0.0.1", tv.getLocalPort()), "tv", "/", t -> {
                if (t.equals("deep")) throw new StackOverflowError();       // what org.json does with 300 KB of "["
                if (t.equals("bad")) throw new IllegalStateException();
                got.add(t);
                good.countDown();
            }, () -> {}).start(500);
            good.await(2, TimeUnit.SECONDS);
            check("a message that can't be read ends the app: " + crash, crash.isEmpty());
            check("the ones after it are lost: " + got, got.contains("good"));
        }
        Thread.setDefaultUncaughtExceptionHandler(null);

        // ---- broken protobuf (Android TV remote, Cast)
        byte[] big = {0x0A, 0, 0, 0, 0, 0};
        ByteBuffer.wrap(big, 1, 5).put(new byte[]{(byte) 0xFF, (byte) 0xFF, (byte) 0xFF, (byte) 0xFF, 0x07});    // a field of 2 GB
        check("a length past 2 GB asks for the memory", within(3000, () -> new Proto.R(big)).equals("IOException"));
        byte[] ones = new byte[64];
        java.util.Arrays.fill(ones, (byte) 0x80);
        check("a number without end is read on", within(3000, () -> Proto.readVarint(new java.io.ByteArrayInputStream(ones) {
            @Override public synchronized int read() { return 0x80; }
        })).equals("IOException"));

        // ---- pairing with an Android TV: one answer, a byte at a time
        shorter(Atv.class, "pairMs", 700);
        FakeSocket slow = new FakeSocket();
        Tls.TVS.put("192.0.2.10", port -> slow);
        List<String> said = new CopyOnWriteArrayList<>();
        Atv atv = new Atv(new android.content.Context(), new Atv.Listener() {
            @Override public void onPower(Boolean on) {}
            @Override public void onApp(String pkg) {}
            @Override public void onPairing(String state, String message) { said.add(state); }
            @Override public void onError(String message) {}
        });
        atv.startPairing("192.0.2.10");
        slow.say(new byte[]{100});
        for (int i = 0; i < 40 && !said.contains("failed"); i++) { slow.say(new byte[]{0}); Thread.sleep(100); }
        check("a pairing that drips never ends: " + said, said.contains("failed"));

        // ---- a dropped session leaves no open socket, off screen too
        FakeSocket gone = new FakeSocket();
        gone.say(new byte[]{5, (byte) 0xC2, 2, 2, 8, 1});                    // RemoteStart: on
        Tls.TVS.put("192.0.2.11", port -> gone);
        android.content.Context paired = new android.content.Context();
        KeyVault.keep(paired, b -> b.make("192.0.2.11").atv = KeyVault.OWN.paired(true));
        Atv away = new Atv(paired, new Atv.Listener() {
            @Override public void onPower(Boolean on) {}
            @Override public void onApp(String pkg) {}
            @Override public void onPairing(String state, String message) {}
            @Override public void onError(String message) {}
        });
        away.connect("192.0.2.11");
        for (int i = 0; i < 100 && !away.up("192.0.2.11"); i++) Thread.sleep(20);
        check("the session is up", away.up("192.0.2.11"));
        gone.hush();
        for (int i = 0; i < 100 && !gone.shut; i++) Thread.sleep(20);
        check("the socket of an ended session stays open", gone.shut);

        // ---- debugging (ADB)
        java.io.File dir = java.nio.file.Files.createTempDirectory("limit-check").toFile();
        android.content.Context c = new android.content.Context();
        c.files = dir;
        Adb adb = new Adb(c);
        shorter(Adb.class, "helloMs", 1000);
        shorter(Adb.class, "shellMs", 1000);
        shorter(AdbLink.class, "hungMs", 700);
        try (ServerSocket tv = tv((in, out) -> { while (true) { out.write(1); out.flush(); Thread.sleep(400); } })) {
            String r = within(5000, () -> adb.connect("127.0.0.1", tv.getLocalPort()));
            check("a hello that drips holds up every ADB command: " + r, !r.equals("hangs"));
        }
        Talk shell = (in, out) -> {
            Adb.read(in);
            say(out, Adb.CNXN, 0x01000001, 4096, "device::".getBytes());
            Adb.Msg o = Adb.read(in);
            say(out, Adb.OKAY, 7, o.a0, null);
            if (new String(o.data).contains("mute")) { Thread.sleep(20000); return; }
            boolean quick = new String(o.data).contains("echo");
            while (true) {
                say(out, Adb.WRTE, 7, o.a0, "x".getBytes());
                Adb.read(in);
                if (quick) { say(out, Adb.CLSE, 7, o.a0, null); return; }
                Thread.sleep(50);
            }
        };
        try (ServerSocket tv = tv(shell)) {
            Adb other = new Adb(c);
            Lan.adb = tv.getLocalPort();
            String r = within(6000, () -> other.shell("127.0.0.1", "yes"));
            check("a command that never ends: " + r, r.equals("SocketTimeoutException"));
            check("the next one works", within(5000, () -> { if (!new Adb(c).shell("127.0.0.1", "echo").equals("x")) throw new Exception(); return null; }).equals("done"));
            for (String cmd : new String[]{"yes", "mute"}) {
                AdbLink l = AdbLink.open(new Adb(c), "127.0.0.1", tv.getLocalPort());
                String w = within(5000, () -> l.shell(cmd, 300));
                check("a hung command on the open link, " + cmd + ": " + w, w.equals("SocketTimeoutException"));
                l.close();
            }
            AdbLink l = AdbLink.open(new Adb(c), "127.0.0.1", tv.getLocalPort());
            check("a quick one is read whole", l.shell("echo", 300).equals("x"));
            l.close();
        }
        java.io.File[] f = dir.listFiles();
        if (f != null) for (java.io.File x : f) x.delete();
        dir.delete();
        System.out.println(failures == 0 ? "LimitCheck: all " + checks + " checks passed" : "LimitCheck: " + failures + " of " + checks + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }
}
