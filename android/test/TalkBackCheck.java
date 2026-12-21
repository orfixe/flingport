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
        check("nobody listening", TalkBack.ms(new Socket(), lo, 1, 500, 300) < 0);
        check("nor to a connect", TalkBack.connectMs(new Socket(), lo, 1, 500) < 0);
        // something that talks, but not what the port should
        int babble = fake(s -> { s.getInputStream().read(new byte[64]); s.getOutputStream().write("HELLO THERE".getBytes("US-ASCII")); });
        check("other words on an HTTP port don't count", talksTo(lo, babble, false) < 0);
        babble = fake(s -> { s.getInputStream().read(new byte[64]); s.getOutputStream().write("HTTP/1.1 502 x\r\n\r\n".getBytes("US-ASCII")); });
        check("a proxy's error page is not adbd", talksTo(lo, babble, true) < 0);

        // Cast and the Android TV remote: a certificate, whatever comes after it
        check("a TLS port with a certificate counts", TalkBack.ms(new Socket(), lo, tls(false), 8009, 1000, 3000) >= 0);
        check("also one that wants the phone's first", TalkBack.ms(new Socket(), lo, tls(true), 6466, 1000, 3000) >= 0);
        babble = fake(s -> { s.getInputStream().read(new byte[64]); s.getOutputStream().write("HTTP/1.1 502 x\r\n\r\n".getBytes("US-ASCII")); });
        check("a proxy's error page is not a TV", TalkBack.ms(new Socket(), lo, babble, 8009, 1000, 500) < 0);
        closes = fake(Socket::close);
        check("a VPN that accepts and closes is not a TV", TalkBack.ms(new Socket(), lo, closes, 6466, 1000, 500) < 0);
        silent = fake(s -> Thread.sleep(1500));
        check("nor one that stays silent", TalkBack.ms(new Socket(), lo, silent, 6466, 1000, 500) < 0);
        silent = fake(s -> Thread.sleep(500));
        check("though a connect alone would say yes", TalkBack.connectMs(new Socket(), lo, silent, 1000) >= 0);

        System.out.println(failures == 0 ? "TalkBackCheck: all " + checks + " checks passed" : "TalkBackCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }

    /** TalkBack.ms on a fake's random port, as if it were port 5555 (adb) or an HTTP one. */
    private static long talksTo(String host, int port, boolean adb) {
        return TalkBack.ms(new Socket(), host, port, adb ? TalkBack.ADB_PORT : 8008, 1000, 500);
    }

    /** A TLS server with a throwaway certificate (the JDK's keytool makes it); returns its port. */
    private static int tls(boolean wantsClient) throws Exception {
        java.io.File f = java.io.File.createTempFile("talkback", ".p12");
        f.delete();
        f.deleteOnExit();
        new ProcessBuilder(System.getProperty("java.home") + "/bin/keytool", "-genkeypair", "-alias", "tv", "-keyalg", "RSA", "-dname", "CN=tv",
                "-storetype", "PKCS12", "-storepass", "throwaway", "-keystore", f.getPath()).inheritIO().start().waitFor();
        java.security.KeyStore ks = java.security.KeyStore.getInstance("PKCS12");
        try (InputStream in = new java.io.FileInputStream(f)) { ks.load(in, "throwaway".toCharArray()); }
        javax.net.ssl.KeyManagerFactory k = javax.net.ssl.KeyManagerFactory.getInstance(javax.net.ssl.KeyManagerFactory.getDefaultAlgorithm());
        k.init(ks, "throwaway".toCharArray());
        javax.net.ssl.SSLContext c = javax.net.ssl.SSLContext.getInstance("TLS");
        c.init(k.getKeyManagers(), null, null);
        javax.net.ssl.SSLServerSocket srv = (javax.net.ssl.SSLServerSocket) c.getServerSocketFactory().createServerSocket(0, 1, InetAddress.getLoopbackAddress());
        srv.setNeedClientAuth(wantsClient);
        Thread t = new Thread(() -> { try (ServerSocket ss = srv; Socket s = ss.accept()) { s.getInputStream().read(); } catch (Exception ended) {} });
        t.setDaemon(true);
        t.start();
        return srv.getLocalPort();
    }
}
