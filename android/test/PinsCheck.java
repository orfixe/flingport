// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.File;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.file.Files;
import java.util.Collections;

/** JVM self-check of the TVs' certificate pins (Tls.java): a damaged file doesn't stop the app, a full
 *  phone doesn't lose them; and a handshake that drips ends. */
public final class PinsCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS PinsCheck " + PinsCheck.checks + " " + PinsCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) throws Exception {
        File dir = Files.createTempDirectory("pins-check").toFile(), pins = new File(dir, "tls-pins.properties");
        Files.write(pins.toPath(), "192.0.2.10\\:3001=aa\n192.0.2.11\\:3001=\\u12zz\n".getBytes());
        android.content.Context c = new android.content.Context();
        c.files = dir;
        boolean ok = true;
        try { Tls.init(c); } catch (RuntimeException e) { ok = false; }
        check("a damaged pin file ends the app at every start", ok);
        check("the pins before the damage are kept", Tls.pinned("192.0.2.10", 3001));

        Tls.BY_HOST.set("192.0.2.12", Collections.singletonMap("3001", "bb"));
        check("a pin is saved", new String(Files.readAllBytes(pins.toPath())).contains("192.0.2.12"));
        File inTheWay = new File(dir, "tls-pins.properties.new");             // it can't be written: as with no space left
        check("a folder in its place", inTheWay.mkdir() && new File(inTheWay, "x").createNewFile());
        String before = new String(Files.readAllBytes(pins.toPath()));
        Tls.BY_HOST.set("192.0.2.13", Collections.singletonMap("3001", "cc"));
        check("a save that fails touches the old file", new String(Files.readAllBytes(pins.toPath())).equals(before));

        try (ServerSocket tv = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"))) {
            Thread t = new Thread(() -> {
                try (Socket s = tv.accept()) {                               // a TLS record of 16 KB, a byte at a time
                    s.getOutputStream().write(new byte[]{22, 3, 3, 64, 0, 2});
                    while (true) { s.getOutputStream().write(0); s.getOutputStream().flush(); Thread.sleep(50); }
                } catch (Exception ignored) {}
            });
            t.setDaemon(true);
            t.start();
            String[] end = {"hangs"};
            Thread go = new Thread(() -> { try { Tls.connect("127.0.0.1", tv.getLocalPort(), null, 500); } catch (Exception e) { end[0] = e.getClass().getSimpleName(); } });
            go.setDaemon(true);
            go.start();
            go.join(5000);
            check("a handshake that drips never ends: " + end[0], end[0].equals("SocketTimeoutException"));
        }
        for (File f : new File[]{new File(inTheWay, "x"), inTheWay, pins, dir}) f.delete();
        System.out.println(failures == 0 ? "PinsCheck: all " + checks + " checks passed" : "PinsCheck: " + failures + " of " + checks + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }
}
