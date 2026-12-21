// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.PriorityQueue;
import java.util.Set;
import java.util.concurrent.AbstractExecutorService;
import java.util.concurrent.Callable;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** JVM self-check of the search for TVs: TvFinder with a network and a clock of its own, Ssdp with
 *  fake TVs on the loopback, LanRule. The command is in run-checks.sh. */
public final class TvFinderCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS TvFinderCheck " + TvFinderCheck.checks + " " + TvFinderCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    /** The window's thread and the pool in one: things happen in the order of a clock that only this moves. */
    private static final class World extends AbstractExecutorService implements TvFinder.Net, TvFinder.Later {
        long now;
        private long no;
        private final PriorityQueue<Object[]> todo = new PriorityQueue<>((a, b) -> {
            int c = Long.compare((Long) a[0], (Long) b[0]);
            return c != 0 ? c : Long.compare((Long) a[1], (Long) b[1]);
        });
        final Map<String, Integer> takes = new HashMap<>();      // "host:port" → how long its answer takes; none: refused in 5 ms
        final Set<String> silent = new HashSet<>();              // runs into the timeout
        final List<String> asked = new ArrayList<>();
        final Map<String, Integer> out = new HashMap<>();
        int under, most, sameHost, redraws;
        boolean honest = true, closed;
        final TvFinder f = new TvFinder(this, this, this, () -> redraws++);

        @Override public void run(long in, Runnable r) { todo.add(new Object[]{now + in, no++, r}); }

        /** Lets this much time pass. */
        void pass(long ms) {
            long end = now + ms;
            while (!todo.isEmpty() && (Long) todo.peek()[0] <= end) {
                Object[] n = todo.poll();
                now = (Long) n[0];
                ((Runnable) n[2]).run();
            }
            now = end;
        }

        private long cost;
        private String host;

        /** A task on the pool: what it posts comes after the time its connect takes. */
        @Override public void execute(Runnable r) {
            under++;
            most = Math.max(most, under);
            final long at = now;
            cost = 0;
            host = null;
            r.run();                                             // its answer is posted for "now" …
            Object[] answer = null;
            for (Object[] x : todo) if (answer == null || (Long) x[1] > (Long) answer[1]) answer = x;
            todo.remove(answer);                                 // … and moved to when it is really there
            final Runnable then = (Runnable) answer[2];
            final String h = host;
            if (h != null) sameHost = Math.max(sameHost, out.merge(h, 1, Integer::sum));
            todo.add(new Object[]{at + cost, no++, (Runnable) () -> { under--; if (h != null) out.merge(h, -1, Integer::sum); then.run(); }});
        }

        @Override public long ask(String h, int port, int timeout) {
            String k = h + ":" + port;
            asked.add(k);
            host = h;
            Integer t = takes.get(k);
            cost = silent.contains(k) ? timeout : t == null ? 5 : t;
            return silent.contains(k) || t == null ? -1 : t;
        }
        @Override public long adb(String ip, int timeout) { return ask(ip, 5555, timeout); }
        @Override public boolean honest(String own) { cost = 5; return honest; }
        @Override public void close() { closed = true; }
        @Override public void shutdown() {}
        @Override public List<Runnable> shutdownNow() { return Collections.emptyList(); }
        @Override public boolean isShutdown() { return false; }
        @Override public boolean isTerminated() { return false; }
        @Override public boolean awaitTermination(long t, TimeUnit u) { return true; }
    }

    private static final int[] PORTS = {8009, 6466, 5555};

    public static void main(String[] a) throws Exception {
        order();
        asking();
        limits();
        sweep();
        closing();
        states();
        first();
        lanRule();
        ssdp();
        if (failures != 0) System.exit(1);
    }

    private static void order() {
        TvFinder f = new World().f;
        check("the first list as it comes", f.order(Arrays.asList("b", "a")).equals(Arrays.asList("b", "a")));
        check("a new one goes to the end", f.order(Arrays.asList("0", "a", "b")).equals(Arrays.asList("b", "a", "0")));
        check("no address twice", f.order(Arrays.asList("a", "a", "b", "0")).equals(Arrays.asList("b", "a", "0")));
        check("a gone one leaves", f.order(Arrays.asList("0", "b")).equals(Arrays.asList("b", "0")));
    }

    private static void asking() {
        World w = new World();
        w.takes.put("tv:8009", 40);
        w.takes.put("tv:6466", 60);
        w.f.start(10_000);
        w.f.look("tv", PORTS, false);
        check("all ports are asked at once", w.asked.size() == 3 && w.under == 3);
        check("nothing known yet", w.f.probe("tv") == null);
        w.f.look("tv", PORTS, false);
        w.pass(50);
        check("the first answer already counts", w.f.probe("tv").any() && !w.f.probe("tv").done);
        w.pass(50);
        TvFinder.Probe p = w.f.probe("tv");
        check("what answered", p.done && p.ports.equals(new HashSet<>(Arrays.asList(8009, 6466))) && p.ms == 40);
        w.f.look("tv", PORTS, false);
        w.pass(1000);
        check("asked once per search", w.asked.size() == 3);
        check("one redraw for all that came together", w.redraws == 1);

        w.f.start(10_000);
        check("a new search keeps what is known", w.f.probe("tv") == p && w.f.searching());
        w.takes.clear();
        w.f.look("tv", PORTS, false);
        w.pass(300);
        check("a TV that went away is said to be off", w.asked.size() == 6 && w.f.probe("tv").done && !w.f.probe("tv").any());
        w.pass(5_000);
        check("the first search's end doesn't end the second", w.f.searching());
        w.pass(6_000);
        check("the search ends", !w.f.searching());
    }

    private static void limits() {
        World w = new World();
        for (int port : PORTS) w.silent.add("off:" + port);
        w.takes.put("slow:8009", 2_200);
        w.f.start(10_000);
        w.f.look("off", PORTS, false);
        w.f.look("slow", PORTS, false);
        w.pass(1_499);
        check("not given up early", w.f.probe("off") == null);
        w.pass(1);
        check("an address has 1.5 s in all", w.f.probe("off").done && w.f.probe("slow").done && !w.f.probe("slow").any());
        w.pass(1_000);
        check("a late answer still turns it on", w.f.probe("slow").any());

        World two = new World();                                 // a second search while the first ask is still out
        for (int port : PORTS) two.takes.put("tv:" + port, 1_400);
        two.f.start(10_000);
        two.f.look("tv", PORTS, false);
        two.pass(100);
        two.f.start(10_000);
        two.f.look("tv", PORTS, false);
        check("one ask per address at a time", two.under == 3);
        two.pass(3_000);
        check("the second one came after it", two.asked.size() == 6 && two.sameHost == 3);

        World many = new World();
        for (int i = 0; i < 40; i++) for (int port : PORTS) many.silent.add("h" + i + ":" + port);
        many.f.start(60_000);
        for (int i = 0; i < 40; i++) many.f.look("h" + i, PORTS, false);
        many.pass(60_000);
        check("16 connects at most", many.most <= TvFinder.AT_ONCE);
        check("everyone had a turn", many.asked.size() == 120 && many.under == 0);
    }

    private static void sweep() {
        World w = new World();
        w.f.start(10_000);
        w.pass(12_000);
        check("a search alone scans nothing", w.asked.isEmpty());
        w.takes.put("192.0.2.7:5555", 20);
        w.takes.put("192.0.2.200:5555", 20);
        w.f.sweep("192.0.2.9");
        w.f.look("tv", PORTS, false);
        w.pass(20_000);
        check("the whole /24 but the phone", w.asked.size() == 253 + 3 && !w.asked.contains("192.0.2.9:5555"));
        check("16 at most here too", w.most <= TvFinder.AT_ONCE);
        check("the ADB devices", w.f.adb().equals(Arrays.asList("192.0.2.7", "192.0.2.200")));

        World vpn = new World();
        vpn.honest = false;
        vpn.f.sweep("192.0.2.9");
        vpn.pass(20_000);
        check("no scan where a VPN answers for everyone", vpn.asked.isEmpty() && vpn.f.adb().isEmpty());
        vpn.f.sweep(null);
        vpn.pass(1_000);
        check("no scan without a home network", vpn.asked.isEmpty());
    }

    private static void closing() {
        World w = new World();
        w.takes.put("tv:8009", 500);
        w.f.start(10_000);
        for (int i = 0; i < 20; i++) w.f.look(i == 0 ? "tv" : "h" + i, PORTS, false);
        w.f.sweep("192.0.2.9");
        w.pass(2);
        int asked = w.asked.size(), redraws = w.redraws;
        w.f.close();
        check("closing ends the network", w.closed && !w.f.searching());
        w.pass(20_000);
        check("nothing is asked after closing", w.asked.size() == asked);
        check("a late answer after closing changes nothing", w.redraws == redraws && w.f.probe("tv") == null);
        w.f.look("other", PORTS, false);
        w.f.changed();
        w.f.start(1_000);
        w.pass(5_000);
        check("a closed one stays closed", w.asked.size() == asked && w.redraws == redraws && !w.f.searching());
    }

    private static void states() {
        check("searching", TvFinder.state(true, 0, true, false) == TvFinder.SEARCHING);
        check("still searching with some found", TvFinder.state(true, 2, true, true) == TvFinder.SEARCHING);
        check("found", TvFinder.state(false, 1, true, false) == TvFinder.FOUND);
        check("a VPN that lets the TV through is no trouble", TvFinder.state(false, 1, true, true) == TvFinder.FOUND);
        check("the VPN is to blame only when nothing answers", TvFinder.state(false, 0, true, true) == TvFinder.BLOCKED);
        check("not while it is still looking", TvFinder.state(true, 0, true, true) == TvFinder.SEARCHING);
        check("none", TvFinder.state(false, 0, true, false) == TvFinder.NONE);
        check("no Wi-Fi", TvFinder.state(false, 0, false, false) == TvFinder.NO_WIFI);
        check("a TV over Tailscale without Wi-Fi", TvFinder.state(false, 1, false, false) == TvFinder.FOUND);
    }

    private static Callable<Boolean> says(long ms, boolean yes) { return () -> { Thread.sleep(ms); return yes; }; }

    private static void first() {
        long t0 = System.nanoTime();
        check("the first in the list wins, not the fastest", TvFinder.first(3_000, Arrays.asList(says(200, true), says(0, true))) == 0);
        check("a no lets the next one win", TvFinder.first(3_000, Arrays.asList(says(10, false), says(200, true))) == 1);
        check("they are asked at once", TvFinder.first(3_000, Arrays.asList(says(300, false), says(300, false), says(300, false), says(300, true))) == 3
                && (System.nanoTime() - t0) / 1_000_000 < 1_500);
        t0 = System.nanoTime();
        check("a late one gives way", TvFinder.first(300, Arrays.asList(says(5_000, true), says(10, true))) == 1);
        check("nobody in time", TvFinder.first(300, Arrays.asList(says(5_000, true), says(10, false))) == -1);
        check("and the limit holds", (System.nanoTime() - t0) / 1_000_000 < 2_000);
        check("a failure is a no", TvFinder.first(1_000, Arrays.asList(() -> { throw new java.io.IOException("x"); }, says(0, true))) == 1);
    }

    private static byte[] ip(String s) throws Exception { return InetAddress.getByName(s).getAddress(); }
    private static String said(List<byte[]> l) throws Exception {
        StringBuilder b = new StringBuilder();
        for (byte[] a : l) b.append(java.net.InetAddress.getByAddress(a).getHostAddress()).append(' ');
        return b.toString();
    }

    private static LanRule.Net net(String s, int bits) throws Exception { return new LanRule.Net(ip(s), bits); }

    private static void lanRule() throws Exception {
        List<LanRule.Net> lan = Arrays.asList(net("fe80::1", 64), net("192.168.77.20", 24)), none = Collections.emptyList();
        check("a wake-up packet goes to the home network first, then to everyone",
                said(LanRule.broadcasts(ip("192.168.77.50"), lan)).equals("192.168.77.255 255.255.255.255 "));
        check("in a wider network, to its own broadcast address too",
                said(LanRule.broadcasts(ip("10.0.1.7"), Arrays.asList(net("10.0.0.20", 22)))).equals("10.0.3.255 10.0.1.255 255.255.255.255 "));
        check("a TV outside the phone's network: as in a /24",
                said(LanRule.broadcasts(ip("10.0.1.7"), lan)).equals("10.0.1.255 255.255.255.255 "));
        check("a TV next to the phone", LanRule.own(ip("192.168.77.50"), lan, none));
        List<LanRule.Net> all = Arrays.asList(net("0.0.0.0", 0));
        check("a 10.0.0.x home past a VPN", LanRule.own(ip("10.0.0.50"), Arrays.asList(net("10.0.0.20", 24)), all));
        check("the same with the wide mask some routers give", LanRule.own(ip("10.0.0.50"), Arrays.asList(net("10.0.0.20", 8)), all));
        check("a 172.16.x home", LanRule.own(ip("172.16.4.50"), Arrays.asList(net("172.16.4.20", 22)), all));
        check("another network", !LanRule.own(ip("192.168.78.50"), lan, none));
        check("past a VPN that takes everything", LanRule.own(ip("192.168.77.50"), lan, Arrays.asList(net("0.0.0.0", 0), net("172.19.0.0", 30))));
        check("past one that takes it in halves", LanRule.own(ip("192.168.77.50"), lan, Arrays.asList(net("0.0.0.0", 1), net("128.0.0.0", 1))));
        check("a VPN's own way to that home network stays", !LanRule.own(ip("192.168.77.50"), lan, Arrays.asList(net("192.168.77.0", 24))));
        check("also a wider one", !LanRule.own(ip("192.168.77.50"), lan, Arrays.asList(net("192.168.0.0", 16))));
        check("Tailscale keeps the ordinary route", !LanRule.own(ip("100.100.1.2"), Arrays.asList(net("100.64.0.0", 10)), none));
        List<LanRule.Net> zt = Arrays.asList(net("10.147.17.5", 24)), wg = Arrays.asList(net("10.8.0.2", 32));
        check("a ZeroTier neighbour", LanRule.neighbour(ip("10.147.17.9"), zt, lan) && !LanRule.neighbour(ip("10.147.18.9"), zt, lan));
        check("a home TV isn't one", !LanRule.neighbour(ip("192.168.77.50"), zt, lan)
                && !LanRule.neighbour(ip("192.168.77.50"), Arrays.asList(net("192.168.0.9", 16)), lan));
        check("nor what a VPN only leads to", !LanRule.neighbour(ip("10.8.0.1"), wg, lan) && !LanRule.neighbour(ip("10.8.0.1"), Arrays.asList(net("0.0.0.0", 0)), lan));
        check("the edges of 100.64/10", LanRule.tailnet(ip("100.64.0.1")) && LanRule.tailnet(ip("100.127.9.9"))
                && !LanRule.tailnet(ip("100.128.0.1")) && !LanRule.tailnet(ip("100.63.0.1")));
        check("a proxy's made-up address", LanRule.madeUp(ip("198.18.0.5")) && LanRule.madeUp(ip("198.19.255.1")) && !LanRule.madeUp(ip("198.20.0.1")));
    }

    /** A TV system that knows its TVs by a word in the answer. */
    private static Ssdp.Asker system(String target, String word, List<String> heard) {
        return new Ssdp.Asker() {
            @Override public String[] targets() { return new String[]{target, "all:shared"}; }
            @Override public boolean answered(String host, String reply) { heard.add(target); return reply.contains(word); }
        };
    }

    private static void ssdp() throws Exception {
        InetAddress lo = InetAddress.getLoopbackAddress();
        List<String> one = Collections.synchronizedList(new ArrayList<>()), two = Collections.synchronizedList(new ArrayList<>());
        Set<Integer> from = Collections.synchronizedSet(new HashSet<>());
        List<String> searches = Collections.synchronizedList(new ArrayList<>());
        try (DatagramSocket tv = new DatagramSocket(0, lo)) {
            Thread t = new Thread(() -> {
                byte[] buf = new byte[2048];
                try {
                    while (true) {
                        DatagramPacket p = new DatagramPacket(buf, buf.length);
                        tv.receive(p);
                        String st = WebOsProto.header(new String(p.getData(), 0, p.getLength(), "US-ASCII"), "ST");
                        searches.add(st);
                        from.add(p.getPort());
                        byte[] r = ("HTTP/1.1 200 OK\r\nST: " + st + "\r\nSERVER: brand-one\r\n\r\n").getBytes("US-ASCII");
                        tv.send(new DatagramPacket(r, r.length, p.getSocketAddress()));
                    }
                } catch (Exception ended) {}
            });
            t.setDaemon(true);
            t.start();

            AtomicInteger found = new AtomicInteger();
            long[] at = {0};
            long t0 = System.nanoTime();
            Ssdp s = new Ssdp(Arrays.asList(system("a:one", "brand-one", one), system("b:two", "brand-two", two)),
                    () -> { if (found.incrementAndGet() == 1) at[0] = (System.nanoTime() - t0) / 1_000_000; });
            s.run(new DatagramSocket(0, lo), new InetSocketAddress(lo, tv.getLocalPort()), 1_500);
            Thread.sleep(200);
            check("one socket asks for everyone", from.size() == 1);
            check("a shared target is asked for once a round", Collections.frequency(searches, "all:shared") == 2);
            check("the TV is told as soon as it answers, not after the wait", found.get() >= 1 && at[0] < 1_000);
            check("a system hears its own targets only", !two.contains("a:one") && two.size() <= 2 && two.size() >= 1);
            check("repeats are not looked into again", one.size() <= 2);

            AtomicInteger late = new AtomicInteger();
            Ssdp.Asker slow = new Ssdp.Asker() {
                @Override public String[] targets() { return new String[]{"c:slow"}; }
                @Override public boolean answered(String host, String reply) {
                    long end = System.nanoTime() + 700_000_000L;
                    while (System.nanoTime() < end) Thread.onSpinWait();   // an HTTP request doesn't hear an interrupt either
                    return true;
                }
            };
            Ssdp c = new Ssdp(Arrays.asList(slow), late::incrementAndGet);
            DatagramSocket sock = new DatagramSocket(0, lo);
            Thread run = new Thread(() -> c.run(sock, new InetSocketAddress(lo, tv.getLocalPort()), 5_000));
            run.start();
            Thread.sleep(300);
            c.stop();
            run.join(1_000);
            check("stop closes the socket at once", sock.isClosed() && !run.isAlive());
            Thread.sleep(900);
            check("a TV that answers after stop is not told", late.get() == 0);
            DatagramSocket never = new DatagramSocket(0, lo);
            c.run(never, new InetSocketAddress(lo, tv.getLocalPort()), 5_000);
            check("a stopped search doesn't start", never.isClosed());
        }
    }
}
