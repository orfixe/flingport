// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.FutureTask;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;

/** The search behind the TV list: what answers at each address, the look for ADB devices on the
 *  Wi‑Fi, the order of the list, when it is redrawn, and what to say about the search. The network
 *  and the clock are given to it. Plain Java: test/TvFinderCheck.java checks it.
 *
 *  Everything here runs on the window's thread (Later); only Net's methods run on the pool. */
final class TvFinder {
    /** The network. All but close() block, on the pool. */
    interface Net {
        /** Milliseconds until the device at host:port answered, or -1. */
        long ask(String host, int port, int timeoutMs);
        /** The same for debugging (5555), counting only an answer in ADB's own words. */
        long adb(String ip, int timeoutMs);
        /** Connects around this address reach the devices themselves: no VPN on the way answers for them. Blocks. */
        boolean honest(String own);
        /** The window is closed: ends every ask under way. */
        void close();
    }

    /** The window's thread, and its clock. */
    interface Later { void run(long inMs, Runnable r); }

    static final int AT_ONCE = 16;                             // connects under way, at most
    static final int LIMIT_MS = 1500, FAR_MS = 2500;           // one address, all its ports; over Tailscale
    static final int SWEEP_MS = 600, BATCH_MS = 250;
    static final int ADB_MAX = 32;                             // more is not a home network

    /** What answered at one address, and how fast. */
    static final class Probe {
        final Set<Integer> ports = new HashSet<>();
        long ms = -1;
        boolean done;                                          // every port has answered, or had its time
        boolean any() { return ms >= 0; }
    }

    private static final class Ask {
        final String host;
        final int[] ports;
        final int ms;
        Ask(String host, int[] ports, int ms) { this.host = host; this.ports = ports; this.ms = ms; }
    }

    private interface Got { void on(long ms); }

    private final Net net;
    private final ExecutorService pool;
    private final Later main;
    private final Runnable changed;

    private final Map<String, Probe> probes = new HashMap<>(); // the latest that answered or ended
    private final Set<String> asked = new HashSet<>();         // in this search
    private final Set<String> running = new HashSet<>();       // one ask per address at a time
    private final ArrayDeque<Ask> waiting = new ArrayDeque<>();
    private final ArrayDeque<String> sweep = new ArrayDeque<>();
    private final Set<String> adb = new LinkedHashSet<>();
    private final Set<String> order = new LinkedHashSet<>();
    private int busy, search;
    private boolean searching, posted, closed;

    /** `changed`: the list is to be redrawn; at most once in BATCH_MS. */
    TvFinder(Net net, ExecutorService pool, Later main, Runnable changed) {
        this.net = net;
        this.pool = pool;
        this.main = main;
        this.changed = changed;
    }

    /** A new search, `ms` long: every address is asked again. What is known stays until then. */
    void start(long ms) {
        if (closed) return;
        final int mine = ++search;
        searching = true;
        asked.clear();
        waiting.clear();
        main.run(ms, () -> { if (mine == search && !closed) { searching = false; changed(); } });
        changed();
    }

    boolean searching() { return searching; }
    Probe probe(String host) { return probes.get(host); }
    /** Addresses where the look for ADB found a device, the first found first. */
    List<String> adb() { return new ArrayList<>(adb); }

    /** Asks this address on all these ports at once; once per search. */
    void look(String host, int[] ports, boolean far) {
        if (closed || !asked.add(host)) return;
        waiting.add(new Ask(host, ports, far ? FAR_MS : LIMIT_MS));
        pump();
    }

    /** Looks for network debugging on every address around `own` (a /24). Only when the person asks
     *  for it, and not where a VPN would answer for every address (and choke on 254 connects). */
    void sweep(String own) {
        if (closed || own == null) return;
        sweep.clear();
        work(() -> net.honest(own) ? 1L : -1, ok -> { if (ok >= 0 && sweep.isEmpty()) sweep.addAll(around(own)); });   // work() pumps after
    }

    /** Known addresses first, then the sweep; AT_ONCE connects at most. */
    private void pump() {
        for (Iterator<Ask> i = waiting.iterator(); i.hasNext(); ) {
            Ask q = i.next();
            if (running.contains(q.host)) continue;            // the last search's ask is still out
            if (busy > 0 && busy + q.ports.length > AT_ONCE) return;
            i.remove();
            ask(q);
        }
        while (busy < AT_ONCE && !sweep.isEmpty()) {
            final String ip = sweep.poll();
            work(() -> net.adb(ip, SWEEP_MS), ms -> { if (ms >= 0 && adb.size() < ADB_MAX && adb.add(ip)) changed(); });
        }
    }

    private void ask(Ask q) {
        final Probe p = new Probe();
        final int[] left = {q.ports.length};
        running.add(q.host);
        main.run(q.ms, () -> settle(q.host, p));               // a slow name lookup, a TV half asleep: shown as is; a later answer still counts
        for (int port : q.ports)
            work(() -> net.ask(q.host, port, q.ms), ms -> {
                if (--left[0] == 0) running.remove(q.host);
                if (ms >= 0) {
                    p.ports.add(port);
                    p.ms = p.any() ? Math.min(p.ms, ms) : ms;
                    probes.put(q.host, p);
                    changed();
                }
                if (left[0] == 0) settle(q.host, p);
            });
    }

    private void settle(String host, Probe p) {
        if (closed || p.done) return;
        p.done = true;
        probes.put(host, p);
        changed();
    }

    /** On the pool; the answer comes back on the window's thread, unless the window is closed. */
    private void work(Callable<Long> c, Got got) {
        busy++;
        try {
            pool.execute(() -> {
                long ms;
                try { ms = c.call(); } catch (Exception e) { ms = -1; }
                final long m = ms;
                main.run(0, () -> {
                    if (closed) return;
                    busy--;
                    got.on(m);
                    pump();
                });
            });
        } catch (RejectedExecutionException e) { busy--; }
    }

    /** Something in the list changed: redrawn soon, once for everything that comes meanwhile. */
    void changed() {
        if (posted || closed) return;
        posted = true;
        main.run(BATCH_MS, () -> { posted = false; if (!closed) changed.run(); });
    }

    /** These addresses in the order they were first seen: new ones go to the end, no repeats. */
    List<String> order(Collection<String> hosts) {
        order.retainAll(new HashSet<>(hosts));
        order.addAll(hosts);
        return new ArrayList<>(order);
    }

    /** The window is closed: nothing more is asked, and what still comes is dropped. */
    void close() {
        closed = true;
        searching = false;
        waiting.clear();
        sweep.clear();
        net.close();
        pool.shutdownNow();
    }

    // ------------------------------------------------------------ what to say

    static final int SEARCHING = 0, FOUND = 1, NONE = 2, NO_WIFI = 3, BLOCKED = 4;

    /** `online`: TVs that answer now. Why there are none is said only when there are none. */
    static int state(boolean searching, int online, boolean wifi, boolean blocked) {
        if (online > 0) return searching ? SEARCHING : FOUND;
        if (!wifi) return NO_WIFI;
        return searching ? SEARCHING : blocked ? BLOCKED : NONE;
    }

    // ------------------------------------------------------------ adding by address

    /** Asks everything at once and waits limitMs at most. The first in the list that says yes wins,
     *  however late next to the others; -1: none did in time. Blocking. */
    static int first(long limitMs, List<Callable<Boolean>> asks) {
        long end = System.nanoTime() + limitMs * 1_000_000;
        ExecutorService pool = Executors.newFixedThreadPool(Math.max(1, asks.size()));
        try {
            List<FutureTask<Boolean>> out = new ArrayList<>();
            for (Callable<Boolean> c : asks) {
                FutureTask<Boolean> f = new FutureTask<>(c);
                out.add(f);
                pool.execute(f);
            }
            for (int i = 0; i < out.size(); i++)
                try {
                    if (out.get(i).get(Math.max(0, end - System.nanoTime()), TimeUnit.NANOSECONDS)) return i;
                } catch (InterruptedException e) {
                    return -1;
                } catch (Exception no) { /* failed, or late: the next one */ }
            return -1;
        } finally { pool.shutdownNow(); }
    }

    /** 1 … 254 around this address, without it. */
    static List<String> around(String own) {
        List<String> out = new ArrayList<>();
        String base = own.substring(0, own.lastIndexOf('.') + 1);
        for (int i = 1; i < 255; i++) if (!own.equals(base + i)) out.add(base + i);
        return out;
    }
}
