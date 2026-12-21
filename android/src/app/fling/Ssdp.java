// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetSocketAddress;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

/** One SSDP search for the TVs of every system: one socket asks for all of them, and each answer
 *  is looked into as it comes. Plain Java: test/TvFinderCheck.java checks it. */
final class Ssdp {
    /** A TV system that looks for its TVs. */
    interface Asker {
        /** The SSDP search targets its TVs answer. */
        String[] targets();
        /** This address answered: true when it is a TV of this system (it is remembered then). Slow. */
        boolean answered(String host, String reply);
    }

    static final int WAIT_MS = 3000;
    private static final int AGAIN_MS = 600, HOSTS_MAX = 64;

    private final List<? extends Asker> askers;
    private final Runnable changed;
    private final ExecutorService pool = Executors.newFixedThreadPool(8);
    private final Set<String> asked = new HashSet<>(), hosts = new HashSet<>();
    private final Set<String> ours = ConcurrentHashMap.newKeySet();
    private volatile boolean stopped;
    private DatagramSocket socket;

    /** `changed` runs off the main thread after each TV found; never after stop(). */
    Ssdp(List<? extends Asker> askers, Runnable changed) { this.askers = askers; this.changed = changed; }

    /** Asks, and listens for waitMs. Blocking; closes the socket. */
    void run(DatagramSocket s, InetSocketAddress to, int waitMs) {
        synchronized (this) {
            if (stopped) { s.close(); return; }
            socket = s;
        }
        try {
            s.setSoTimeout(200);
            ask(s, to);
            long t0 = System.nanoTime(), ms;
            boolean again = false;
            byte[] buf = new byte[4096];
            while ((ms = (System.nanoTime() - t0) / 1_000_000) < waitMs && !stopped) {
                if (!again && ms >= AGAIN_MS) { again = true; ask(s, to); }        // Wi‑Fi loses multicast packets
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                try { s.receive(p); } catch (SocketTimeoutException t) { continue; }
                if (LanRule.madeUp(p.getAddress().getAddress())) continue;
                got(p.getAddress().getHostAddress(), new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
            }
        } catch (IOException ignored) {                        // stop() closed it, or there is no network
        } finally {
            s.close();
            pool.shutdown();                                   // the TVs being asked are still heard
        }
    }

    private void ask(DatagramSocket s, InetSocketAddress to) throws IOException {
        Set<String> all = new LinkedHashSet<>();
        for (Asker a : askers) for (String t : a.targets()) all.add(t);
        for (String t : all) {
            byte[] m = WebOsProto.search(t).getBytes(StandardCharsets.US_ASCII);
            s.send(new DatagramPacket(m, m.length, to));
        }
    }

    /** Each system looks into an address once for every target of its own that it answered to; an
     *  answer that names no known target goes to all of them. */
    private void got(String host, String reply) {
        if (hosts.size() >= HOSTS_MAX && !hosts.contains(host)) return;
        hosts.add(host);
        String st = WebOsProto.header(reply, "ST");
        boolean known = false;
        for (Asker a : askers) known |= looksFor(a, st);
        for (int i = 0; i < askers.size(); i++) {
            Asker a = askers.get(i);
            String me = i + " " + host;
            if (known && !looksFor(a, st) || !asked.add(me + " " + st)) continue;
            try {
                pool.execute(() -> {
                    if (stopped || ours.contains(me) || !a.answered(host, reply)) return;
                    ours.add(me);
                    if (!stopped) changed.run();
                });
            } catch (RejectedExecutionException ignored) {}     // stopped meanwhile
        }
    }

    private static boolean looksFor(Asker a, String st) {
        for (String t : a.targets()) if (t.equalsIgnoreCase(st)) return true;
        return false;
    }

    /** Ends the search now: its socket closes, and what comes later is not told. */
    synchronized void stop() {
        stopped = true;
        pool.shutdownNow();
        if (socket != null) socket.close();
    }
}
