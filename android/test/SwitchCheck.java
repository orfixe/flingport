// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayInputStream;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

import org.json.JSONArray;
import org.json.JSONObject;

/** JVM self-check of choosing another TV (Atv.java, Cast.java), no device needed: the real classes
 *  against fake TVs (test/jvm/switch). Run by test/run-checks.sh. */
public final class SwitchCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS SwitchCheck " + SwitchCheck.checks + " " + SwitchCheck.failures)));
    }

    private static int failures, checks;
    private static final String A = "192.0.2.10", B = "192.0.2.20", OLD = "192.0.2.30";

    private interface Case { void run() throws Exception; }

    public static void main(String[] a) {
        one("silent TV", SwitchCheck::silentTv);
        one("handshake", SwitchCheck::silentAfterConnect);
        one("queued work", SwitchCheck::queuedWork);
        one("late events", SwitchCheck::lateEvents);
        one("event on its way", SwitchCheck::eventOnItsWay);
        one("features", SwitchCheck::features);
        one("text field", SwitchCheck::textField);
        one("pairing", SwitchCheck::pairing);
        one("pairing mark", SwitchCheck::pairingMark);
        one("late code", SwitchCheck::lateCode);
        one("retry", SwitchCheck::retry);
        one("last keys", SwitchCheck::lastKeys);
        one("disconnect", SwitchCheck::disconnectKeepsTheKey);
        one("cast command", SwitchCheck::castCommand);
        one("cast load", SwitchCheck::castLoad);
        one("cast status", SwitchCheck::castStatus);
        one("cast gone", SwitchCheck::castGone);
        one("timed thread", SwitchCheck::timedThread);
        one("debugging answer", SwitchCheck::adbAnswer);
        one("debugging question", SwitchCheck::adbQuestion);
        one("debugging streams", SwitchCheck::adbLate);
        one("levels", SwitchCheck::levels);
        one("typing", SwitchCheck::typing);
        one("saved lists", SwitchCheck::savedLists);
        one("YouTube link", SwitchCheck::youtubeLink);
        System.out.println(failures == 0 ? "SwitchCheck: all " + checks + " checks passed" : "SwitchCheck: " + failures + " of " + checks + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void one(String name, Case c) {
        Tls.TVS.clear(); Tls.KNOCKS.clear(); Tls.LEARNT.clear();
        try { c.run(); } catch (Throwable e) { check(name + ": " + e, false); }
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private interface Cond { boolean ok() throws Exception; }

    private static boolean within(int ms, Cond c) throws Exception {
        long end = System.nanoTime() + ms * 1_000_000L;
        while (System.nanoTime() < end) { if (c.ok()) return true; Thread.sleep(10); }
        return c.ok();
    }

    // ------------------------------------------------------------ the fake TVs

    private static byte[] frame(Proto.W w) {
        byte[] d = w.out();
        Proto.W n = new Proto.W();
        n.raw(d.length);
        byte[] h = n.out(), o = java.util.Arrays.copyOf(h, h.length + d.length);
        System.arraycopy(d, 0, o, h.length, d.length);
        return o;
    }

    private static Proto.R read(byte[] raw) throws Exception {
        ByteArrayInputStream in = new ByteArrayInputStream(raw);
        int n = (int) Proto.readVarint(in);
        return new Proto.R(Proto.readFully(in, n));
    }

    private static Proto.W power(boolean on) { return new Proto.W().msg(40, new Proto.W().varint(1, on ? 1 : 0)); }
    private static Proto.W app(String pkg) { return new Proto.W().msg(20, new Proto.W().msg(1, new Proto.W().str(12, pkg))); }

    /** An Android TV that says it is on as soon as the phone connects. */
    private static final class Tv implements Tls.Tv {
        volatile FakeSocket s;
        final byte[][] first;
        Tv(Proto.W... first) {
            this.first = new byte[first.length][];
            for (int i = 0; i < first.length; i++) this.first[i] = frame(first[i]);
        }
        @Override public FakeSocket accept(int port) {
            FakeSocket x = new FakeSocket();
            for (byte[] f : first) x.say(f);
            x.say(frame(power(true)));
            return s = x;
        }
        /** The next message with this field the phone sent, or null. */
        Proto.R got(int field) throws Exception {
            for (byte[] b; (b = s.sent.poll(2, TimeUnit.SECONDS)) != null; ) {
                Proto.R m = read(b);
                if (m.has(field)) return m.msg(field);
            }
            return null;
        }
    }

    /** A TV whose address takes 5 s to say nothing. */
    private static FakeSocket silent(int port) throws Exception { Thread.sleep(5000); throw new java.net.SocketTimeoutException("timeout"); }

    private static final class Said implements Atv.Listener, Cast.Listener {
        final List<String> all = new CopyOnWriteArrayList<>();
        @Override public void onPower(Boolean on) { all.add("power " + on); }
        @Override public void onApp(String pkg) { all.add("app " + pkg); }
        @Override public void onPairing(String state, String message) { all.add("pair " + state); }
        @Override public void onError(String message) { all.add("error " + message); }
        @Override public void onOffline(String message) { all.add("offline " + message); }
        @Override public void onStatus(Cast.Status s) { all.add("status " + s.title); }
    }

    private static android.content.Context paired(String... hosts) {
        android.content.Context c = new android.content.Context();
        for (String h : hosts) KeyVault.keep(c, b -> b.make(h).atv = KeyVault.OWN.paired(true));
        return c;
    }

    // ------------------------------------------------------------ the remote

    private static void silentTv() throws Exception {
        Tls.TVS.put(A, SwitchCheck::silent);
        Tls.TVS.put(B, new Tv());
        Atv atv = new Atv(paired(A, B), new Said());
        atv.connect(A);
        Thread.sleep(200);
        atv.leave();
        atv.connect(B);
        check("a silent TV holds up the next one's remote", within(2000, () -> atv.up(B)));
    }

    private static void silentAfterConnect() throws Exception {
        final FakeSocket mute = new FakeSocket();
        Tls.TVS.put(A, port -> mute);
        Tls.TVS.put(B, new Tv());
        Atv atv = new Atv(paired(A, B), new Said());
        atv.connect(A);
        Thread.sleep(200);
        atv.leave();
        atv.connect(B);
        check("a TV that takes the connection and says nothing holds up the next one", within(2000, () -> atv.up(B)));
    }

    private static void queuedWork() throws Exception {
        Tls.TVS.put(A, SwitchCheck::silent);
        Tls.TVS.put(B, new Tv());
        Said said = new Said();
        Atv atv = new Atv(paired(A, B), said);
        atv.connect(A);
        atv.launch(A, "https://example.com/");
        atv.text(A, "cat");
        Thread.sleep(200);
        atv.leave();
        atv.connect(B);
        within(20000, () -> atv.up(B));
        int knocks = 0;
        for (String k : Tls.KNOCKS) if (k.startsWith(A)) knocks++;
        check("what waited for the last TV connects to it again: " + Tls.KNOCKS, knocks == 1);
        boolean error = false;
        for (String x : said.all) error |= x.startsWith("error") || x.startsWith("offline");
        check("the last TV's error shows on the next: " + said.all, !error);
    }

    private static void lateEvents() throws Exception {
        Tls.TVS.put(A, new Tv(app("com.example.a")));
        Said said = new Said();
        Atv atv = new Atv(paired(A), said);
        atv.connect(A);
        check("the TV's events arrive", within(2000, () -> said.all.contains("power true") && said.all.contains("app com.example.a")));
        within(2000, () -> atv.up(A));
        said.all.clear();
        atv.leave();                                             // an unpaired TV is chosen: nothing connects
        Thread.sleep(400);
        check("the last TV's session end is told about the next TV: " + said.all, said.all.isEmpty());
    }

    private static void eventOnItsWay() throws Exception {
        Tls.TVS.put(A, new Tv());
        Said said = new Said();
        Atv atv = new Atv(paired(A), said);
        BlockingQueue<Runnable> screen = new LinkedBlockingQueue<>();
        atv.ui = screen::add;
        atv.connect(A);
        Runnable e = screen.poll(2, TimeUnit.SECONDS);
        atv.leave();
        if (e != null) e.run();
        check("an event waiting for the screen's thread when the TV changed is delivered", e != null && said.all.isEmpty());
    }

    private static void features() throws Exception {
        Proto.W all = new Proto.W().msg(1, new Proto.W().varint(1, 1023)), few = new Proto.W().msg(1, new Proto.W().varint(1, 3));
        Tls.TVS.put(A, new Tv(few));
        Tv b = new Tv(all);
        Tls.TVS.put(B, b);
        Atv atv = new Atv(paired(A, B), new Said());
        atv.connect(A);
        within(2000, () -> atv.up(A));
        atv.leave();
        atv.connect(B);
        within(2000, () -> atv.up(B));
        Proto.R cfg = b.got(1);
        check("what the last TV can't do stays off for the next", cfg != null && cfg.varint(1) == (1 | 2 | 4 | 32 | 64 | 512));
    }

    private static void textField() throws Exception {
        Tls.TVS.put(A, new Tv(new Proto.W().msg(22, new Proto.W().msg(2, new Proto.W().varint(1, 24)))));
        Tv b = new Tv();
        Tls.TVS.put(B, b);
        Atv atv = new Atv(paired(A, B), new Said());
        atv.connect(A);
        within(2000, () -> atv.up(A));
        atv.leave();
        atv.text(B, "cat");
        Proto.R edit = b.s == null && !within(2000, () -> b.s != null) ? null : b.got(21);
        check("text goes out with the number of the last TV's field", edit != null && !edit.has(2));
    }

    /** A TV's pairing service: answers each step; the code is 6 hex digits made of our keys. */
    private static FakeSocket pairingTv() {
        FakeSocket s = new FakeSocket();
        for (int f : new int[]{11, 20, 31, 41})
            s.say(frame(new Proto.W().varint(1, 2).varint(2, 200).msg(f, new Proto.W().varint(1, 1))));
        return s;
    }

    private static String code() throws Exception {
        MessageDigest h = MessageDigest.getInstance("SHA-256");
        for (int i = 0; i < 2; i++) {
            h.update(Tls.unsigned(FakeSocket.KEY.getModulus()));
            h.update(Tls.unsigned(FakeSocket.KEY.getPublicExponent()));
        }
        h.update(new byte[]{0x12, 0x34});
        return String.format("%02X1234", h.digest()[0] & 255);
    }

    private static void pairing() throws Exception {
        Tls.TVS.put(A, port -> port == 6467 ? pairingTv() : new Tv().accept(port));
        android.content.Context c = new android.content.Context();
        Said said = new Said();
        Atv atv = new Atv(c, said);
        atv.startPairing(A);
        check("the code is asked for", within(2000, () -> said.all.contains("pair pin")));
        atv.finishPairing(code());
        check("paired: " + said.all, within(2000, () -> atv.up(A)) && atv.paired(A) && Tls.LEARNT.contains(A));
    }

    private static void pairingMark() throws Exception {
        Tls.TVS.put(A, port -> pairingTv());
        Tls.TVS.put(B, port -> { throw new java.net.ConnectException("refused"); });
        Said said = new Said();
        Atv atv = new Atv(paired(OLD), said);                    // some TV is paired: adopt() tries the next one
        atv.startPairing(A);
        within(2000, () -> said.all.contains("pair pin"));
        atv.leave();
        atv.adopt(B);
        within(2000, () -> Tls.KNOCKS.contains(B + ":6466"));
        Thread.sleep(100);
        atv.finishPairing(code());
        Thread.sleep(500);
        check("the next TV counts as paired with the last one's code", !atv.paired(B));
        check("the next TV is given the last one's certificate: " + Tls.LEARNT, !Tls.LEARNT.contains(B));
    }

    private static void lateCode() throws Exception {
        CountDownLatch go = new CountDownLatch(1);
        Tls.TVS.put(A, port -> { go.await(3, TimeUnit.SECONDS); return pairingTv(); });
        Said said = new Said();
        Atv atv = new Atv(new android.content.Context(), said);
        atv.startPairing(A);
        Thread.sleep(200);
        atv.leave();
        said.all.clear();
        go.countDown();
        Thread.sleep(500);
        check("the last TV's code is asked for on the next: " + said.all, said.all.isEmpty());
    }

    private static void retry() throws Exception {
        Tls.TVS.put(A, port -> { throw new java.net.ConnectException("refused"); });
        Tv up = new Tv();
        int[] n = {0};
        Tls.TVS.put(B, port -> { if (n[0]++ == 0) throw new java.net.ConnectException("refused"); return up.accept(port); });
        Atv atv = new Atv(paired(A, B), new Said());
        atv.foreground(true);
        atv.connect(A);
        Thread.sleep(300);                                       // its next try waits
        atv.leave();
        atv.connect(B);
        check("the next TV isn't tried again after a failed connect", within(4000, () -> atv.up(B)));
    }

    private static void lastKeys() throws Exception {
        Tv a = new Tv();
        Tls.TVS.put(A, a);
        Atv atv = new Atv(paired(A), new Said());
        atv.connect(A);
        within(2000, () -> atv.up(A));
        atv.hold(A, Atv.UP, true);
        atv.hold(A, Atv.UP, false);
        atv.leave();
        Proto.R down = a.got(10), up = a.got(10);
        check("a held key is let go on the TV it was held on", down != null && up != null && up.varint(2) == 2);
        check("then the session ends", within(2000, () -> a.s.shut));
    }

    /** The tile in the shade: a key, then its service is gone. Only leave() drops what waits. */
    private static void disconnectKeepsTheKey() throws Exception {
        Tv a = new Tv();
        Tls.TVS.put(A, port -> { Thread.sleep(300); return a.accept(port); });
        Atv atv = new Atv(paired(A), new Said());
        atv.key(A, Atv.PLAY_PAUSE);
        Thread.sleep(50);
        atv.disconnect();
        check("disconnect() drops a key pressed before it", within(2000, () -> a.s != null) && a.got(10) != null);
    }

    // ------------------------------------------------------------ Cast

    private static byte[] cast(String ns, JSONObject p) {
        byte[] d = new Proto.W().varint(1, 0).str(2, ns.equals(Cast.NS_MEDIA) ? "app-1" : "receiver-0").str(3, "sender-0")
                .str(4, ns).varint(5, 0).str(6, p.toString()).out();
        byte[] o = new byte[d.length + 4];
        o[2] = (byte) (d.length >> 8);
        o[3] = (byte) d.length;
        System.arraycopy(d, 0, o, 4, d.length);
        return o;
    }

    private static byte[] player() throws Exception {
        JSONObject app = new JSONObject().put("appId", Cast.DEFAULT_RECEIVER).put("transportId", "app-1").put("sessionId", "s1").put("displayName", "Player");
        return cast(Cast.NS_RECV, new JSONObject().put("type", "RECEIVER_STATUS").put("status", new JSONObject()
                .put("volume", new JSONObject().put("level", 0.4)).put("applications", new JSONArray().put(app))));
    }

    /** What the phone has written to it so far. */
    private static String all(FakeSocket s) {
        StringBuilder b = new StringBuilder();
        for (byte[] x : new ArrayList<>(s.sent)) b.append(new String(x, java.nio.charset.StandardCharsets.UTF_8));
        return b.toString();
    }

    private static void castCommand() throws Exception {
        List<FakeSocket> a = new CopyOnWriteArrayList<>();
        Tls.TVS.put(A, port -> { FakeSocket s = new FakeSocket(); a.add(s); return s; });
        Cast c = new Cast(null, new Said());
        c.connect(A);
        within(2000, () -> a.size() == 1 && all(a.get(0)).contains("GET_STATUS"));
        c.leave();                                               // a TV with a remote of its own is chosen: no connect()
        c.setVolume(80);
        Thread.sleep(500);
        StringBuilder b = new StringBuilder();
        for (FakeSocket s : a) b.append(all(s));
        check("the next TV's volume goes to the last one", a.size() == 1 && !b.toString().contains("SET_VOLUME"));
    }

    private static void castLoad() throws Exception {
        FakeSocket a = new FakeSocket(), b = new FakeSocket();
        Tls.TVS.put(A, port -> a);
        Tls.TVS.put(B, port -> b);
        Cast c = new Cast(null, new Said());
        c.connect(A);
        c.load("http://192.0.2.5/a.mp4", "A");
        check("the player is started", within(2000, () -> all(a).contains("LAUNCH")));
        c.leave();
        c.connect(B);
        within(2000, () -> all(b).contains("GET_STATUS"));
        b.say(player());                                         // its player happens to be open
        check("the next TV's player is joined", within(2000, () -> all(b).contains("app-1")));
        Thread.sleep(300);
        check("a video sent to the last TV starts on the next", !all(b).contains("LOAD"));
    }

    private static void castStatus() throws Exception {
        FakeSocket a = new FakeSocket();
        Tls.TVS.put(A, port -> a);
        Said said = new Said();
        Cast c = new Cast(null, said);
        c.connect(A);
        a.say(player());
        a.say(cast(Cast.NS_MEDIA, new JSONObject().put("type", "MEDIA_STATUS").put("status", new JSONArray().put(new JSONObject()
                .put("mediaSessionId", 1).put("playerState", "PLAYING").put("currentTime", 5)
                .put("media", new JSONObject().put("contentId", "http://192.0.2.5/a.mp4").put("duration", 60)
                        .put("metadata", new JSONObject().put("title", "Film A")))))));
        check("what plays is known", within(2000, () -> "Film A".equals(c.status().title) && c.status().volume == 40));
        c.leave();
        Cast.Status s = c.status();
        check("the last TV's film and volume stay: " + s.title + ", " + s.volume, s.title == null && s.volume == -1 && !s.hasMedia());
    }

    /** The TV is unplugged: no goodbye, only silence. */
    private static void castGone() throws Exception {
        List<FakeSocket> a = new CopyOnWriteArrayList<>();
        Tls.TVS.put(A, port -> { FakeSocket s = new FakeSocket(); a.add(s); return s; });
        Cast c = new Cast(null, new Said());
        c.connect(A);
        within(2000, () -> a.size() == 1 && all(a.get(0)).contains("GET_STATUS"));
        int t = a.get(0).soTimeout;
        check("silence is allowed for some pings, not for ever: " + t, t > 10000 && t <= 30000);
        a.get(0).hush();
        check("a silent TV's socket is closed", within(2000, () -> a.get(0).shut));
        c.setVolume(30);
        check("the next command connects again", within(2000, () -> a.size() == 2 && all(a.get(1)).contains("SET_VOLUME")));
        c.leave();
    }

    private static void timedThread() throws Exception {
        java.util.concurrent.ScheduledThreadPoolExecutor e = (java.util.concurrent.ScheduledThreadPoolExecutor) Atv.timed("check");
        e.setKeepAliveTime(100, TimeUnit.MILLISECONDS);
        java.util.concurrent.atomic.AtomicInteger n = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.ScheduledFuture<?> f = e.scheduleWithFixedDelay(n::incrementAndGet, 250, 250, TimeUnit.MILLISECONDS);
        check("runs again and again, longer apart than the thread idles", within(3000, () -> n.get() >= 3));
        f.cancel(false);
        check("no thread is left when nothing is to do", within(3000, () -> e.getPoolSize() == 0));
        CountDownLatch again = new CountDownLatch(1);
        e.execute(again::countDown);
        check("and a later task still runs", again.await(2, TimeUnit.SECONDS));
    }

    // ------------------------------------------------------------ debugging (ADB)

    private static String denied(Adb adb, String host) {
        try { adb.connect(host, 1); return "connected"; } catch (Exception e) { return Adb.lastState; }
    }

    private static void adbAnswer() {
        Adb adb = new Adb(new android.content.Context());
        String a = "2001:db8::a", b = "2001:db8::b";             // refused before anything is sent: ADB goes over IPv4 only
        Adb.choose(a);
        check("the chosen TV's answer counts", denied(adb, a).equals("closed"));
        Adb.choose(b);
        check("nothing is known about the next TV", Adb.lastState.equals("?"));
        check("the last TV's late answer is taken for the next one's: " + denied(adb, a), Adb.lastState.equals("?"));
        Adb.choose(null);
    }

    /** "Allow debugging?" waits for its answer on the last TV, for up to 90 s: the next one's poll must not. */
    private static void adbQuestion() throws Exception {
        java.io.File dir = java.nio.file.Files.createTempDirectory("switch-check").toFile();
        try (java.net.ServerSocket tv = new java.net.ServerSocket(0, 5, java.net.InetAddress.getByName("127.0.0.1"))) {
            android.content.Context c = new android.content.Context();
            c.files = dir;
            Adb adb = new Adb(c);
            Adb.choose("127.0.0.1");
            Thread srv = new Thread(() -> {
                try (java.net.Socket s = tv.accept()) {
                    java.io.DataInputStream in = new java.io.DataInputStream(s.getInputStream());
                    for (int i = 0; i < 2; i++) {                // a token for the signature, again for the public key
                        skipAdb(in);
                        java.nio.ByteBuffer m = java.nio.ByteBuffer.allocate(44).order(java.nio.ByteOrder.LITTLE_ENDIAN);
                        m.putInt(Adb.AUTH).putInt(1).putInt(0).putInt(20).putInt(0).putInt(~Adb.AUTH);
                        s.getOutputStream().write(m.array());
                    }
                    Thread.sleep(20000);                         // nobody answers on the TV
                } catch (Exception ignored) {}
            });
            srv.setDaemon(true);
            srv.start();
            adb.promptNow("127.0.0.1");
            CountDownLatch over = new CountDownLatch(1);
            Thread t = new Thread(() -> { try { adb.connect("127.0.0.1", tv.getLocalPort()); } catch (Exception ignored) {} over.countDown(); });
            t.setDaemon(true);
            t.start();
            check("the TV is asked", within(5000, () -> Adb.lastState.equals("asking")));
            Adb.choose(B);
            adb.dropAsk();
            check("the question on the last TV holds up the next one's", over.await(2, TimeUnit.SECONDS));
            check("the next TV counts as having said no", Adb.lastState.equals("?"));
        } finally {
            Adb.choose(null);
            java.io.File[] f = dir.listFiles();
            if (f != null) for (java.io.File x : f) x.delete();
            dir.delete();
        }
    }

    private static void skipAdb(java.io.DataInputStream in) throws Exception {
        byte[] h = new byte[24];
        in.readFully(h);
        in.readFully(new byte[java.nio.ByteBuffer.wrap(h).order(java.nio.ByteOrder.LITTLE_ENDIAN).getInt(12)]);
    }

    // ------------------------------------------------------------ what the screen keeps per TV

    /** A TV slow to open a shell: given up on, then it opens after all. */
    private static void adbLate() throws Exception {
        try (java.net.ServerSocket tv = new java.net.ServerSocket(0, 5, java.net.InetAddress.getByName("127.0.0.1"))) {
            final BlockingQueue<Integer> shut = new LinkedBlockingQueue<>();
            Thread t = new Thread(() -> {
                try (java.net.Socket s = tv.accept()) {
                    java.io.DataInputStream in = new java.io.DataInputStream(s.getInputStream());
                    java.io.OutputStream o = s.getOutputStream();
                    Adb.read(in);
                    Adb.send(o, Adb.CNXN, 0x01000000, 4096, "device::\0".getBytes());
                    int slow = Adb.read(in).a0;                       // the first shell: no answer in time
                    int next = Adb.read(in).a0;
                    Adb.send(o, Adb.OKAY, 70, slow, null);            // now it opens
                    Adb.send(o, Adb.OKAY, 71, next, null);
                    Adb.send(o, Adb.WRTE, 71, next, "hello".getBytes());
                    Adb.send(o, Adb.CLSE, 71, next, null);
                    for (Adb.Msg m; (m = Adb.read(in)) != null; ) if (m.cmd == Adb.CLSE) shut.add(m.a1);
                } catch (Exception ignored) {}
            });
            t.setDaemon(true);
            t.start();
            Adb.choose("127.0.0.1");
            try (AdbLink l = AdbLink.open(new Adb(new android.content.Context()), "127.0.0.1", tv.getLocalPort())) {
                boolean gaveUp = false;
                try { l.shell("slow", 200); } catch (java.io.IOException e) { gaveUp = true; }
                check("a shell the TV doesn't open is given up on", gaveUp);
                check("the next one works on the same connection", "hello".equals(l.shell("next", 2000)));
                Integer id = shut.poll(2, TimeUnit.SECONDS);
                check("the late one is closed on the TV: " + id, id != null && id == 70);
            }
        }
    }

    private static void levels() {
        LevelWalk w = new LevelWalk();
        check("the first level starts a worker", w.start(A, 30));
        check("the next one is left to it", !w.start(A, 40) && w.want(A) == 40);
        check("another TV's level waits for the last TV's worker", w.start(B, 10));
        check("another TV's level goes to the last TV", w.want(A) == 40 && w.want(B) == 10);
        w.done(A);
        check("only the finished one is free", !w.busy(A) && w.busy(B) && w.start(A, 50));
    }

    private static void typing() {
        TypedText t = new TypedText();
        check("typed", t.change(A, "cat") && t.del == 0 && t.add.equals("cat"));
        check("only the change goes", t.change(A, "car") && t.del == 1 && t.add.equals("r") && !t.change(A, "car"));
        check("an emoji is one character", t.change(A, "ca\uD83D\uDE00") && t.change(A, "ca\uD83D\uDE01") && t.del == 1 && t.add.equals("\uD83D\uDE01"));
        check("the next TV's own text is deleted", t.change(B, "dog") && t.del == 0 && t.add.equals("dog"));
        t.clear();
        check("a cleared field starts over", t.change(B, "do") && t.del == 0 && t.add.equals("do"));
        tvField();
    }

    /** The keyboard FlingPort up to 0.13.0 put on the TV is taken off. */
    private static void oldKeyboard() {
        try {
            List<String> ran = new ArrayList<>();
            check("a TV without it is left alone", !OldTvKeyboard.remove(c -> { ran.add(c); return ""; }) && ran.size() == 1);
            ran.clear();
            boolean was = OldTvKeyboard.remove(c -> {
                ran.add(c);
                if (c.startsWith("pm list")) return "package:app.fling.keyboard\n";
                if (c.startsWith("settings get")) return "app.fling.keyboard/.FlingKeyboard\n";
                if (c.equals("ime list -s")) return "com.google.android.tv.remote.service/.Bridge\napp.fling.keyboard/.FlingKeyboard\ncom.example.ime/.Latin\n";
                return "";
            });
            check("left as the TV's keyboard: the TV's own first, then it goes",
                    was && ran.contains("ime set com.example.ime/.Latin") && ran.get(ran.size() - 1).equals("pm uninstall app.fling.keyboard"));
        } catch (Exception e) {
            check("the old keyboard is taken off", false);
        }
    }

    /** The TV's word about its field, as Google TV 14 was seen to send it. */
    private static void tvField() {
        try {
            Proto.W app = new Proto.W().varint(1, 3).varint(2, 1).str(12, "com.example.tv");
            Proto.W st = new Proto.W().varint(1, 4).str(2, "you");
            TvField f = TvField.read(new Proto.R(new Proto.W().msg(20, new Proto.W().msg(1, app).msg(2, st)).out()), null);
            check("a field opened with its text", f != null && f.value.equals("you") && !f.password);
            TvField g = TvField.read(new Proto.R(new Proto.W().msg(22, new Proto.W().msg(2, new Proto.W().varint(1, 5).str(2, "youт"))).out()), f);
            check("its text after a change", g != null && g != f && g.value.equals("youт"));
            TvField same = TvField.read(new Proto.R(new Proto.W().msg(50, new Proto.W().varint(6, 100)).out()), g);
            check("another message says nothing of it", same == g);
            check("the keyboard came up: still open",
                    TvField.read(new Proto.R(new Proto.W().msg(21, new Proto.W().varint(1, 1).varint(2, 1)).out()), g) == g);
            check("closed by an empty edit",
                    TvField.read(new Proto.R(new Proto.W().msg(21, new Proto.W().varint(2, 1)).out()), g) == null);
            check("closed by the app's word alone",
                    TvField.read(new Proto.R(new Proto.W().msg(20, new Proto.W().msg(1, app)).out()), g) == null);
            check("the keyboard shown again on the same field",
                    TvField.read(new Proto.R(new Proto.W().msg(21, new Proto.W().varint(1, 1).varint(2, 1)).out()), null, g) == g
                    && TvField.read(new Proto.R(new Proto.W().msg(21, new Proto.W().varint(1, 1).varint(2, 1)).out()), null, null) == null);
            Proto.W pw = new Proto.W().varint(1, 3).varint(2, 129).str(12, "com.example.tv");
            TvField p = TvField.read(new Proto.R(new Proto.W().msg(20, new Proto.W().msg(1, pw).msg(2, new Proto.W().varint(1, 6))).out()), null);
            check("a password field", p != null && p.password && p.value.isEmpty());
            TvField p2 = TvField.read(new Proto.R(new Proto.W().msg(22, new Proto.W().msg(2, new Proto.W().varint(1, 7).str(2, "•"))).out()), p);
            check("stays a password after a change", p2 != null && p2.password);
            check("dots are not text", p2.masked() && !p.masked() && !new TvField("a\u2022", true).masked());
            check("password kinds", TvField.isPassword(129) && TvField.isPassword(145) && TvField.isPassword(18)
                    && !TvField.isPassword(1) && !TvField.isPassword(524289));
        } catch (java.io.IOException e) {
            check("the TV's field messages are read", false);
        }
        oldKeyboard();
        TypedText t = new TypedText();
        check("nothing typed yet: the TV's text is taken", t.settled(1000));
        t.change(A, "ca", 1000);
        check("a letter is on its way: not yet", !t.settled(1000 + TypedText.QUIET - 1) && t.settled(1000 + TypedText.QUIET));
        t.tv(A, "cat");
        check("typing goes on from the TV's text", t.change(A, "cats", 5000) && t.del == 0 && t.add.equals("s"));
        t.tv(A, "old");
        check("text that was there can be deleted", t.change(A, "", 9000) && t.del == 3 && t.add.isEmpty());
    }

    private static void savedLists() {
        List<JSONObject> l = Saved.list("[{\"name\":\"Hall\",\"host\":\"" + A + "\"},null,7,{\"name\":\"No address\"},{\"name\":\"Kitchen\",\"host\":\"" + B + "\"}]", "host");
        check("one bad entry takes the ones after it along", l != null && l.size() == 2 && l.get(1).optString("host").equals(B));
        check("no list at all", Saved.list("{oops") == null && Saved.list(null) == null);
    }

    private static void youtubeLink() {
        check("the TV it was linked on", YtLounge.here(A, "Hall", A, "Hall"));
        check("the same TV at a new address", YtLounge.here(A, "Hall", B, "Hall"));
        check("a seek on another TV goes to the linked one", !YtLounge.here(A, "Hall", B, "Kitchen"));
        check("linked by an older version", YtLounge.here(null, null, B, "Kitchen"));
    }
}
