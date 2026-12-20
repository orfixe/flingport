// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.DataInputStream;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Arrays;

/** JVM self-check of "the device itself said something back" (TalkBack.java) with fake devices
 *  on local sockets:
 *    cd android && javac -d build/check src/app/fling/TalkBack.java test/TalkBackCheck.java \
 *      && java -ea -cp build/check app.fling.TalkBackCheck */
public final class TalkBackCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TalkBackCheck " + TalkBackCheck.checks + " " + TalkBackCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    interface Device { void serve(Socket s) throws Exception; }

    /** One connection on a local port, served by `d` on its own thread; returns the port. */
    private static int fake(Device d) throws Exception {
        ServerSocket srv = new ServerSocket(0, 1, InetAddress.getLoopbackAddress());
        Thread t = new Thread(() -> {
            try (ServerSocket ss = srv; Socket s = ss.accept()) {
                s.setSoTimeout(3000);
                d.serve(s);
                Thread.sleep(800);                      // stay open: silence is not a close
            } catch (Exception ignored) {}
        });
        t.setDaemon(true);
        t.start();
        return srv.getLocalPort();
    }

    /** adbd: reads a 24-byte header and its payload; answers AUTH only to a well-formed CNXN. */
    private static final Device ADBD = s -> {
        DataInputStream in = new DataInputStream(s.getInputStream());
        byte[] h = new byte[24];
        in.readFully(h);
        ByteBuffer b = ByteBuffer.wrap(h).order(ByteOrder.LITTLE_ENDIAN);
        int cmd = b.getInt(); b.getInt(); b.getInt();
        int len = b.getInt(), sum = b.getInt(), magic = b.getInt();
        if (cmd != TalkBack.CNXN || magic != ~cmd || len < 0 || len > 4096) return;
        byte[] data = new byte[len];
        in.readFully(data);
        int got = 0;
        for (byte x : data) got += x & 0xFF;
        if (got != sum || !new String(data, "US-ASCII").startsWith("host::")) return;
        ByteBuffer auth = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
        auth.putInt(0x48545541).putInt(1).putInt(0).putInt(20).putInt(0).putInt(~0x48545541);
        s.getOutputStream().write(auth.array());
        s.getOutputStream().flush();
    };

    public static void main(String[] a) throws Exception {
        byte[] hello = TalkBack.adbHello();
        ByteBuffer b = ByteBuffer.wrap(hello).order(ByteOrder.LITTLE_ENDIAN);
        check("CNXN command", b.getInt(0) == 0x4e584e43);
        check("magic is the command inverted", b.getInt(20) == ~0x4e584e43);
        check("payload is host::\\0", Arrays.equals(Arrays.copyOfRange(hello, 24, hello.length), "host::\0".getBytes("US-ASCII")));
        check("length field", b.getInt(12) == 7);
        check("5555 gets the ADB hello", Arrays.equals(TalkBack.hello(5555), hello));
        check("other ports get a GET", new String(TalkBack.hello(8008), "US-ASCII").startsWith("GET / "));

        String lo = InetAddress.getLoopbackAddress().getHostAddress();
        // adbd on the ADB port: the hello gets AUTH back, so the box counts as there
        int adb = fake(ADBD);
        check("adbd's AUTH counts", talksTo(lo, adb, true) >= 0);
        // the same adbd asked with a GET (what was sent before): silence
        adb = fake(ADBD);
        check("adbd is silent to HTTP", talksTo(lo, adb, false) < 0);
        // an HTTP device answers a GET
        int http = fake(s -> { InputStream in = s.getInputStream(); in.read(new byte[64]);
            s.getOutputStream().write("HTTP/1.0 404 x\r\n\r\n".getBytes("US-ASCII")); });
        check("an HTTP answer counts", talksTo(lo, http, false) >= 0);
        // a tunnel that accepts and closes, and one that only stays silent
        int closes = fake(Socket::close);
        check("a close is not an answer", talksTo(lo, closes, true) < 0);
        int silent = fake(s -> s.getInputStream().read(new byte[64]));
        check("silence is not an answer", talksTo(lo, silent, true) < 0);
        check("nobody listening", TalkBack.ms(lo, 1, 500, 300) < 0);

        System.out.println(failures == 0 ? "TalkBackCheck: all " + checks + " checks passed" : "TalkBackCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }

    /** TalkBack.ms on a fake's random port, sending what port 5555 (adb) or any other port gets. */
    private static long talksTo(String host, int port, boolean adb) {
        return TalkBack.ms(host, port, TalkBack.hello(adb ? TalkBack.ADB_PORT : 8008), 1000, 500);
    }
}
