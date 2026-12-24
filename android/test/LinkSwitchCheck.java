// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import org.json.JSONObject;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.function.BooleanSupplier;

/** JVM self-check of the TVs with a remote of their own (Roku, Philips, LG, Samsung) when the person goes from
 *  one TV to another, back, and asks again: every wait ends with a word, no word and no key of the last TV
 *  reaches the next, and nothing that switches is sent twice. Fake TVs only. Run by test/run-checks.sh. */
public final class LinkSwitchCheck {
    private static int failures, checks;

    private static void ok(String what, boolean yes) {
        checks++;
        if (!yes) { failures++; System.out.println("FAIL " + what); }
    }

    private static boolean soon(BooleanSupplier c, int ms) throws InterruptedException {
        for (long end = System.nanoTime() + ms * 1_000_000L; System.nanoTime() < end; Thread.sleep(10)) if (c.getAsBoolean()) return true;
        return c.getAsBoolean();
    }

    /** What a link said, in order. */
    private static final class Heard implements TvLink.Listener {
        final List<String> said = new CopyOnWriteArrayList<>();
        @Override public void onLink(TvLink link, String state, String message) { said.add(state); }
        long count(String s) { return said.stream().filter(s::equals).count(); }
    }

    // ------------------------------------------------------------ a TV that speaks HTTP

    private static final class Http {
        final List<String> got = new CopyOnWriteArrayList<>();
        final HttpServer s;
        volatile CountDownLatch hold;                       // answers wait for it
        volatile String holds = "";                         // only on this path
        volatile int code = 200;
        volatile String volume = "10";
        /** Answers of its own, by the end of the path; "404" and the like: refused with it. */
        final java.util.Map<String, String> says = new java.util.concurrent.ConcurrentHashMap<>();
        final String mac;

        Http(String host, String mac) throws IOException {
            this.mac = mac;
            s = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
            s.setExecutor(Executors.newCachedThreadPool(r -> { Thread t = new Thread(r); t.setDaemon(true); return t; }));
            s.createContext("/", this::answer);
            s.start();
            Lan.AT.put(host, s.getAddress().getPort());
        }

        private void answer(HttpExchange x) throws IOException {
            String p = x.getRequestURI().getPath();
            String body = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            got.add(p + (body.isEmpty() ? "" : " " + body));
            CountDownLatch h = hold;
            if (h != null && p.contains(holds)) try { h.await(); } catch (InterruptedException ignored) {}
            String a = p.equals("/query/device-info") ? "<device-info><user-device-name>R</user-device-name><model-name>M</model-name><udn>1</udn><wifi-mac>" + mac + "</wifi-mac></device-info>"
                    : p.endsWith("system") ? "{\"name\":\"P\",\"model\":\"32PFL\",\"api_version\":{\"Major\":1}}"
                    : p.endsWith("audio/volume") ? "{\"muted\":false,\"current\":" + volume + ",\"min\":0,\"max\":60}" : "";
            int code = this.code;
            for (java.util.Map.Entry<String, String> e : says.entrySet())
                if (p.endsWith(e.getKey()) || body.contains(e.getKey())) { a = e.getValue(); if (a.matches("[45]\\d\\d")) { code = Integer.parseInt(a); a = ""; } }
            byte[] b = a.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(code, b.length == 0 ? -1 : b.length);
            if (b.length > 0) x.getResponseBody().write(b);
            x.close();
        }

        long keys(String k) { return got.stream().filter(g -> g.contains(k)).count(); }
    }

    private static Context saved(String key, String... hosts) throws Exception {
        Context c = new Context();
        String all = "[]";
        int n = 0;
        for (String h : hosts) all = TvBook.put(all, new JSONObject().put("name", h).put("model", "x").put("host", h).put(key, "a4:30:7a:11:22:3" + n++), key);
        c.saved.put("tvs", all);
        return c;
    }

    private static void roku() throws Exception {
        Heard l = new Heard();
        Roku r = new Roku(saved("mac", "ra", "rb"), l, h -> {});
        Http b = new Http("rb", "a4:30:7a:11:22:31");
        r.connect("ra");                                    // off: nobody at its address
        ok("roku: a TV that is off is said to be off", soon(() -> l.count("offline") == 1, 3000));
        // A → B → A at once: A failed a moment ago
        r.disconnect();
        r.connect("rb");
        soon(() -> r.linked("rb"), 2000);
        r.disconnect();
        l.said.clear();
        r.connect("ra");
        ok("roku: chosen again right after it failed: said again, not left connecting", soon(() -> l.count("offline") >= 1, 2500));

        Http a = new Http("ra", "a4:30:7a:11:22:30");
        l.said.clear();
        r.ask("ra");                                        // "Reconnect", the TV is back within the 3 s
        ok("roku: asked again by the person: tried at once", soon(() -> l.said.contains("ready"), 2500));

        // the answer of A comes after B was chosen
        r.disconnect();
        a.hold = new CountDownLatch(1); a.holds = "device-info";
        r.connect("ra");
        ok("roku: A is being asked", soon(() -> a.got.size() > 1, 2000));
        l.said.clear();
        r.disconnect();                                     // B is chosen
        a.hold.countDown(); a.hold = null;
        Thread.sleep(400);
        ok("roku: A's late answer is not B's: " + l.said, l.said.isEmpty() && !r.linked("ra"));
        r.connect("rb");
        ok("roku: B is up", soon(() -> r.linked("rb") && l.said.contains("ready"), 2000));

        // what waits for A is not begun once B is chosen
        a.hold = new CountDownLatch(1);
        r.disconnect();
        r.connect("ra");
        int before = a.got.size();
        soon(() -> a.got.size() > before, 2000);
        r.connect("ra"); r.connect("ra");
        r.disconnect();
        r.connect("rb");
        int asked = a.got.size();
        a.hold.countDown(); a.hold = null;
        ok("roku: B comes up", soon(() -> r.linked("rb"), 2000));
        ok("roku: A is not asked again on the way", a.got.size() == asked);

        // typing on A leaves nothing to rub out on B
        r.type("ra", TypedText.Edit.all("abc"));
        ok("roku: typed on A", soon(() -> a.keys("Lit_c") == 1, 2000));
        r.disconnect();
        r.connect("rb");
        r.type("rb", TypedText.Edit.all("x"));
        ok("roku: typed on B", soon(() -> b.keys("Lit_x") == 1, 2000));
        ok("roku: B's own text is not rubbed out", b.keys("Backspace") == 0);

        // power: one press, one command, also when the TV goes off without a word
        r.connect("rb");
        soon(() -> r.linked("rb"), 2000);
        b.hold = new CountDownLatch(1); b.holds = "keypress/Power";
        Lan.WOKEN.clear();
        r.key("rb", Atv.POWER);
        ok("roku: the TV went off and said nothing", soon(() -> l.count("offline") >= 1, 7000));
        ok("roku: not woken again after it: " + Lan.WOKEN, Lan.WOKEN.isEmpty() && b.keys("keypress/Power") == 1);
        b.hold.countDown(); b.hold = null;
        Lan.AT.remove("rb");
        Thread.sleep(3100);
        r.key("rb", Atv.POWER);
        ok("roku: a TV that isn't there is woken", soon(() -> Lan.WOKEN.size() == 1, 3000));

        // a TV that says no
        Heard l2 = new Heard();
        Http c = new Http("rc", "a4:30:7a:11:22:30");
        Roku q = new Roku(saved("mac", "rc"), l2, h -> {});
        q.connect("rc");
        soon(() -> q.linked("rc"), 2000);
        c.code = 403;
        q.key("rc", Atv.HOME);
        ok("roku: refusal said, the link stays", soon(() -> l2.said.contains("info"), 2000) && q.linked("rc") && l2.count("offline") == 0);
    }

    private static void philips() throws Exception {
        Http a = new Http("pa", "a4:30:7a:11:22:30"), b = new Http("pb", "a4:30:7a:11:22:31");
        Heard l = new Heard();
        a.volume = "55"; b.volume = "10";
        PhilipsTv p = new PhilipsTv(saved("mac", "pa", "pb"), l, h -> {});
        ok("typing: philips takes no text, a roku does", !p.takesText() && new Roku(saved("mac", "pb"), l, h -> {}).takesText());
        a.hold = new CountDownLatch(1); a.holds = "audio/volume";
        p.connect("pa");
        ok("philips: A's level is being asked", soon(() -> a.keys("audio/volume") == 1, 3000));
        p.disconnect();
        p.connect("pb");
        ok("philips: B's level", soon(() -> p.volume("pb") >= 0, 3000));
        int level = p.volume("pb");
        a.hold.countDown(); a.hold = null;
        Thread.sleep(400);
        ok("philips: A's level doesn't come up as B's: " + p.volume("pb"), p.volume("pb") == level);
    }

    // ------------------------------------------------------------ LG and Samsung: a WebSocket

    private static final class Sock implements Tls.Tv {
        final List<FakeSocket> socks = new CopyOnWriteArrayList<>();
        volatile CountDownLatch hold;
        volatile boolean off;
        @Override public FakeSocket accept(int port) throws Exception {
            CountDownLatch h = hold;
            if (h != null) h.await();
            if (off) throw new java.net.ConnectException("off");
            FakeSocket s = new FakeSocket();
            s.say("HTTP/1.1 101 Switching\r\n\r\n".getBytes(StandardCharsets.US_ASCII));
            socks.add(s);
            return s;
        }
        FakeSocket last() { return socks.get(socks.size() - 1); }
    }

    private static void say(FakeSocket s, String text) {
        byte[] t = text.getBytes(StandardCharsets.UTF_8), f = new byte[t.length + (t.length < 126 ? 2 : 4)];
        f[0] = (byte) 0x81;
        if (t.length < 126) f[1] = (byte) t.length; else { f[1] = 126; f[2] = (byte) (t.length >> 8); f[3] = (byte) t.length; }
        System.arraycopy(t, 0, f, f.length - t.length, t.length);
        s.say(f);
    }

    /** The text frames the phone has sent on this socket, unmasked. */
    private static List<String> frames(FakeSocket s) {
        List<String> out = new ArrayList<>();
        for (byte[] b : s.sent) {
            if (b.length < 6 || (b[0] & 0xff) != 0x81) continue;
            int n = b[1] & 0x7f, at = 2;
            if (n == 126) { n = (b[2] & 0xff) << 8 | b[3] & 0xff; at = 4; }
            byte[] t = new byte[n];
            for (int i = 0; i < n; i++) t[i] = (byte) (b[at + 4 + i] ^ b[at + i % 4]);
            out.add(new String(t, StandardCharsets.UTF_8));
        }
        return out;
    }

    private static boolean sent(FakeSocket s, String part) { return frames(s).stream().anyMatch(f -> f.contains(part)); }

    /** Lets the phone in, and names the socket for its keys. */
    private static FakeSocket letIn(Sock tv, FakeSocket s) throws Exception {
        soon(() -> sent(s, "\"register\""), 2000);
        say(s, "{\"type\":\"registered\",\"id\":\"reg\",\"payload\":{\"client-key\":\"k\"}}");
        soon(() -> sent(s, "getPointerInputSocket"), 2000);
        int n = tv.socks.size();
        say(s, "{\"type\":\"response\",\"id\":\"ptr\",\"payload\":{\"socketPath\":\"wss://1.2.3.4:3001/p\"}}");
        soon(() -> tv.socks.size() > n, 2000);
        return tv.last();
    }

    private static void lg() throws Exception {
        Sock a = new Sock(), b = new Sock();
        Tls.TVS.put("la", a); Tls.TVS.put("lb", b);
        Heard l = new Heard();
        WebOs w = new WebOs(saved("uuid", "la", "lb"), l, h -> {});
        a.off = true;
        w.connect("la");
        ok("lg: off is said", soon(() -> l.count("offline") == 1, 3000));
        w.disconnect(); w.connect("lb"); w.disconnect();
        l.said.clear();
        w.connect("la");
        ok("lg: chosen again right after it failed: said again", soon(() -> l.count("offline") >= 1, 2500));

        // A fails only after B was chosen
        a.hold = new CountDownLatch(1);
        w.ask("la");
        Thread.sleep(200);
        l.said.clear();
        w.disconnect();
        a.hold.countDown(); a.hold = null;
        Thread.sleep(300);
        ok("lg: A's late failure is not B's: " + l.said, l.said.isEmpty());

        // a key pressed on A, whose key socket never opened, doesn't go to B
        a.off = false;
        w.ask("la");
        ok("lg: back, and asked by the person: connected at once", soon(() -> !a.socks.isEmpty(), 2000));
        FakeSocket as = a.last();
        soon(() -> sent(as, "\"register\""), 2000);
        say(as, "{\"type\":\"registered\",\"id\":\"reg\",\"payload\":{\"client-key\":\"k\"}}");
        soon(() -> l.said.contains("ready"), 2000);
        w.key("la", Atv.HOME);
        Thread.sleep(150);
        w.disconnect();
        w.connect("lb");
        soon(() -> !b.socks.isEmpty(), 2000);
        FakeSocket keys = letIn(b, b.last());
        w.key("lb", Atv.UP);
        ok("lg: B's key goes", soon(() -> sent(keys, "name:UP"), 2000));
        ok("lg: A's key doesn't come up on B: " + frames(keys), !sent(keys, "name:HOME"));

        // the TV asks on its screen, the person asks again
        w.disconnect();
        l.said.clear();
        int n = a.socks.size();
        w.connect("la");
        soon(() -> a.socks.size() > n, 2000);
        FakeSocket first = a.last();
        soon(() -> sent(first, "\"register\""), 2000);
        say(first, "{\"type\":\"response\",\"id\":\"reg\",\"payload\":{\"pairingType\":\"PROMPT\"}}");
        ok("lg: the question is said", soon(() -> l.said.contains("waiting"), 2500));
        say(first, "{\"type\":\"error\",\"id\":\"reg\",\"error\":\"403 User denied access\"}");
        ok("lg: refusal is said", soon(() -> l.said.contains("denied"), 2000));
        w.ask("la");
        ok("lg: asked again: a new question", soon(() -> a.socks.size() == n + 2, 2000));
    }

    private static void samsung() throws Exception {
        Sock a = new Sock(), b = new Sock();
        Tls.TVS.put("sa", a); Tls.TVS.put("sb", b);
        List<String> said = new CopyOnWriteArrayList<>();
        Context c = saved("mac", "sa", "sb");
        KeyVault.keep(c, k -> { k.letIn("samsung", "sa", "ta"); k.letIn("samsung", "sb", "tb"); });
        Samsung s = new Samsung(c, (state, m) -> said.add(state));
        a.off = true;
        s.key("sa", Atv.HOME);                              // the home-screen remote of one TV …
        ok("samsung: off is said", soon(() -> said.contains("offline"), 3000));
        s.key("sb", Atv.UP);                                // … and of the other, over the same link
        soon(() -> !b.socks.isEmpty(), 3000);
        say(b.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        ok("samsung: B's key goes", soon(() -> sent(b.last(), "KEY_UP"), 3000));
        ok("samsung: A's key doesn't go to B", !sent(b.last(), "KEY_HOME"));

        // the link breaks as a key goes: an arrow goes again, power (one key for on and off) doesn't
        FakeSocket old = b.last();
        int n = b.socks.size();
        old.shut = true;
        s.key("sb", Atv.POWER);
        soon(() -> b.socks.size() > n, 4000);
        say(b.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        s.key("sb", Atv.DOWN);
        ok("samsung: the link is back", soon(() -> sent(b.last(), "KEY_DOWN"), 3000));
        ok("samsung: power is not sent a second time", !sent(b.last(), "KEY_POWER"));

        // power pressed twice while the link opens: one press
        s.disconnect();
        b.hold = new CountDownLatch(1);
        int m = b.socks.size();
        s.connect("sb");
        s.key("sb", Atv.POWER); s.key("sb", Atv.POWER);
        b.hold.countDown(); b.hold = null;
        soon(() -> b.socks.size() > m, 3000);
        say(b.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        s.key("sb", Atv.DOWN);
        soon(() -> sent(b.last(), "KEY_DOWN"), 3000);
        ok("samsung: power pressed twice while waiting goes once", frames(b.last()).stream().filter(f -> f.contains("KEY_POWER")).count() == 1);

        // A fails only after B was chosen
        a.hold = new CountDownLatch(1);
        s.disconnect();
        s.connect("sa");
        Thread.sleep(200);
        said.clear();
        s.disconnect();
        a.hold.countDown(); a.hold = null;
        Thread.sleep(400);
        ok("samsung: A's late failure is not B's: " + said, said.isEmpty());

        // the sleep timer: one press of the toggle, and it knows whether it went
        int was = b.socks.size();
        Http desc = new Http("sb", "");
        desc.says.put("/api/v2/", "{\"device\":{\"name\":\"S\",\"PowerState\":\"on\"}}");
        SleepOff off = new SleepOff("sb");
        SamsungLink night = new SamsungLink(c, off, h -> {});
        boolean[] went = {false};
        Thread run = new Thread(() -> { try { went[0] = off.run(night, 3000) == TvLink.OFF; } catch (InterruptedException ignored) {} });
        run.start();
        soon(() -> b.socks.size() > was, 2000);
        say(b.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        run.join();
        Thread.sleep(300);
        long times = frames(b.last()).stream().filter(f -> f.contains("KEY_POWER")).count();
        ok("sleep timer, samsung: power goes once, not " + times + " times", went[0] && times == 1);
        SleepOff no = new SleepOff("sa");
        a.off = true;
        ok("sleep timer: a TV that is away: not taken for done", no.run(new SamsungLink(c, no, h -> {}), 700) != TvLink.OFF);
        a.off = false;

        // a TV that never allowed this phone closes the link instead of answering
        Sock n1 = new Sock();
        Tls.TVS.put("sc", n1);
        Samsung q = new Samsung(saved("mac", "sc"), (state, w) -> said.add(state));
        q.connect("sc");
        soon(() -> !n1.socks.isEmpty(), 2000);
        Thread.sleep(100);
        n1.last().close();
        ok("samsung: the question ended without an answer: said", soon(() -> said.contains("error"), 2000));
    }

    // ------------------------------------------------------------ typing

    private static final String RU = "\u0401\u0436\u0438\u043A 42 & %";

    private static void type(TvLink k, String h, boolean enter, String... states) {
        TypedText t = new TypedText();
        for (int i = 0; i < states.length; i++) if (t.change(h, states[i])) k.type(h, t.edit(enter && i == states.length - 1));
    }

    private static List<String> lines(FakeSocket s, String kind) {
        List<String> l = new ArrayList<>();
        for (String f : frames(s)) {
            java.util.regex.Matcher m = java.util.regex.Pattern.compile("\"Cmd\":\"([^\"]*)\"").matcher(f);
            if (f.contains(kind)) l.add(m.find() ? new String(java.util.Base64.getDecoder().decode(m.group(1).replace("\\/", "/")), StandardCharsets.UTF_8) : f);
        }
        return l;
    }

    private static void typeSamsung() throws Exception {
        Sock a = new Sock();
        Context c = saved("mac", "t1");
        SamsungLink s = samsungAt("t1", a, c);
        type(s, "t1", true, "\u0451", "\u0401\u0436", RU);
        ok("typing, samsung: Done goes", soon(() -> sent(a.last(), "SendInputEnd"), 2000));
        List<String> l = lines(a.last(), "SendInputString");
        ok("typing, samsung: the whole line each time: " + l, l.equals(java.util.Arrays.asList("\u0451", "\u0401\u0436", RU)));
        ok("typing, samsung: Done once, and no Enter besides", lines(a.last(), "SendInputEnd").size() == 1 && !sent(a.last(), "KEY_ENTER"));
        // the link breaks
        FakeSocket old = a.last();
        int n = a.socks.size();
        old.gate = new CountDownLatch(1);
        old.shut = true;
        type(s, "t1", true, "sec", "secret");                    // both before anyone knows of the break
        old.gate.countDown();
        soon(() -> a.socks.size() > n, 4000);
        say(a.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        s.key("t1", Atv.UP);
        ok("typing, samsung: the link is back", soon(() -> sent(a.last(), "KEY_UP"), 3000));
        ok("typing, samsung: nothing typed before it: " + lines(a.last(), "SendInput"), lines(a.last(), "SendInput").isEmpty());
        // typed while the link opens: once and whole
        s.disconnect();
        int m = a.socks.size();
        type(s, "t1", false, "c", "ca", "cat");
        soon(() -> a.socks.size() > m, 3000);
        say(a.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        ok("typing, samsung: typed while it opened", soon(() -> lines(a.last(), "SendInputString").equals(java.util.Collections.singletonList("cat")), 3000));
    }

    private static void typeLg() throws Exception {
        Sock tv = new Sock();
        Tls.TVS.put("t2", tv);
        Heard l = new Heard();
        WebOs w = new WebOs(saved("uuid", "t2"), l, x -> {});
        type(w, "t2", false, "\u0451", "\u0401\u0436");               // nothing is open yet
        soon(() -> !tv.socks.isEmpty(), 2000);
        FakeSocket s = tv.last();
        soon(() -> sent(s, "\"register\""), 2000);
        say(s, "{\"type\":\"registered\",\"id\":\"reg\",\"payload\":{\"client-key\":\"k\"}}");
        ok("typing, lg: typed while it opened: once and whole", soon(() -> lines(s, "insertText").size() == 1, 3000) && lines(s, "insertText").get(0).contains("\u0401\u0436"));
        TypedText t = new TypedText();
        t.change("t2", "\u0401\u0436");
        t.change("t2", "\u0401 %");
        w.type("t2", t.edit(true));
        ok("typing, lg: Enter last", soon(() -> sent(s, "sendEnterKey"), 2000));
        List<String> f = frames(s);
        f = f.subList(f.size() - 3, f.size());
        ok("typing, lg: one off, the new ones, Enter: " + f, f.get(0).contains("deleteCharacters") && f.get(0).contains("\"count\":1")
                && f.get(1).contains("\" %\"") && f.get(1).contains("\"replace\":0") && f.get(2).contains("sendEnterKey"));
        s.shut = true;
        w.type("t2", TypedText.Edit.all("secret"));
        ok("typing, lg: a broken link is said", soon(() -> l.said.contains("typelost"), 2000));
        int n = tv.socks.size();
        w.connect("t2");
        soon(() -> tv.socks.size() > n, 4000);
        FakeSocket s2 = tv.last();
        soon(() -> sent(s2, "\"register\""), 2000);
        say(s2, "{\"type\":\"registered\",\"id\":\"reg\",\"payload\":{\"client-key\":\"k\"}}");
        soon(() -> sent(s2, "getSystemInfo"), 2000);
        Thread.sleep(200);
        ok("typing, lg: and not sent over the next", s2 != s && !sent(s2, "secret"));
    }

    private static void typeRoku() throws Exception {
        Http r = new Http("t3", "a4:30:7a:11:22:33");
        Heard l = new Heard();
        Roku k = new Roku(saved("mac", "t3"), l, x -> {});
        type(k, "t3", true, "cat", "ca\u0436 %");
        ok("typing, roku: Enter last", soon(() -> r.keys("keypress/Enter") == 1, 3000));
        List<String> got = new ArrayList<>();
        for (String g : r.got) if (g.startsWith("/keypress")) got.add(g.substring(10));
        ok("typing, roku: " + got, got.equals(java.util.Arrays.asList("Lit_c", "Lit_a", "Lit_t", "Backspace", "Lit_\u0436", "Lit_ ", "Lit_%", "Enter")));
        // the TV goes away in the middle of a line
        r.code = 503;
        type(k, "t3", false, "s", "se", "sec");
        ok("typing, roku: said", soon(() -> l.said.contains("typelost"), 3000));
        Thread.sleep(200);
        r.code = 200;
        int n = r.got.size();
        k.key("t3", Atv.UP);
        soon(() -> r.keys("keypress/Up") == 1, 3000);
        ok("typing, roku: the rest of the line doesn't come: " + r.got.subList(n, r.got.size()), r.keys("Lit_e") == 0);
        for (String x : Diag.LINES) ok("typed text in the log: " + x, !x.contains("secret") && !x.contains("Lit_") && !x.contains("\u0401\u0436"));
    }

    // ------------------------------------------------------------ "off" never turns a TV on

    /** What powerOff comes to; 99: it said nothing in 9 s. */
    private static int off(TvLink l, String h) throws Exception {
        final int[] r = {99};
        CountDownLatch end = new CountDownLatch(1);
        l.powerOff(h, x -> { r[0] = x; end.countDown(); });
        end.await(9, java.util.concurrent.TimeUnit.SECONDS);
        Thread.sleep(150);
        return r[0];
    }

    private static long powers(Sock s) {
        long n = 0;
        for (FakeSocket f : s.socks) n += frames(f).stream().filter(x -> x.contains("KEY_POWER") || x.contains("ssap://system/turnOff")).count();
        return n;
    }

    private static SamsungLink samsungAt(String h, Sock tv, Context c) throws Exception {
        Tls.TVS.put(h, tv);
        KeyVault.keep(c, k -> k.letIn("samsung", h, "t"));
        Heard l = new Heard();
        SamsungLink s = new SamsungLink(c, l, x -> {});
        int n = tv.socks.size();
        s.connect(h);
        soon(() -> tv.socks.size() > n, 3000);
        say(tv.last(), "{\"event\":\"ms.channel.connect\",\"data\":{}}");
        soon(() -> l.said.contains("ready"), 3000);
        return s;
    }

    private static void offSamsung() throws Exception {
        String on = "{\"device\":{\"name\":\"S\",\"PowerState\":\"on\"}}", asleep = on.replace("\"on\"", "\"standby\""), mum = "{\"device\":{\"name\":\"S\"}}";
        Sock a = new Sock();
        SamsungLink s = samsungAt("o1", a, saved("mac", "o1"));
        ok("off, samsung: a TV that doesn't describe itself gets nothing", off(s, "o1") == TvLink.OFF_AWAY && powers(a) == 0);
        Http d = new Http("o1", "");
        d.says.put("/api/v2/", asleep);
        ok("off, samsung: in standby: nothing sent, and it is off", off(s, "o1") == TvLink.OFF && powers(a) == 0);
        d.says.put("/api/v2/", on);
        ok("off, samsung: on: one key", off(s, "o1") == TvLink.OFF && powers(a) == 1);
        ok("off, samsung: asked again at once, still \"on\": not a second key", off(s, "o1") == TvLink.OFF && powers(a) == 1);

        Sock b = new Sock();
        SamsungLink t = samsungAt("o2", b, saved("mac", "o2"));
        new Http("o2", "").says.put("/api/v2/", mum);
        ok("off, samsung without PowerState: once", off(t, "o2") == TvLink.OFF && powers(b) == 1);

        Sock e = new Sock();
        Context ec = saved("mac", "o3");
        SamsungLink u = samsungAt("o3", e, ec);
        new Http("o3", "").says.put("/api/v2/", mum);
        u.key("o3", Atv.POWER);
        ok("off, samsung: the person's key is a toggle", soon(() -> powers(e) == 1, 2000));
        ok("off, samsung without PowerState: not after the power key", off(u, "o3") == TvLink.OFF_UNSURE && powers(e) == 1);
        u.disconnect();
        SamsungLink v = samsungAt("o3", e, ec);                  // the timer's own process
        ok("off, samsung without PowerState: nor from a new process", off(v, "o3") == TvLink.OFF_UNSURE && powers(e) == 1);

        Sock g = new Sock();
        g.off = true;
        Tls.TVS.put("o4", g);
        Context gc = saved("mac", "o4");
        KeyVault.keep(gc, k -> k.letIn("samsung", "o4", "t"));
        Heard gl = new Heard();
        SamsungLink w = new SamsungLink(gc, gl, x -> {});
        w.connect("o4");
        soon(() -> gl.said.contains("offline"), 3000);
        g.off = false;
        w.disconnect();
        SamsungLink w2 = samsungAt("o4", g, gc);
        new Http("o4", "").says.put("/api/v2/", mum);
        ok("off, samsung without PowerState: not when it was silent and is back", off(w2, "o4") == TvLink.OFF_UNSURE && powers(g) == 0);
    }

    private static void offLg() throws Exception {
        String[][] cases = {
                // getPowerState, getForegroundAppInfo, outcome, turnOff sent
                {"{\"type\":\"response\",\"id\":\"power\",\"payload\":{\"state\":\"Active\"}}", null, "1", "1"},
                {"{\"type\":\"response\",\"id\":\"power\",\"payload\":{\"state\":\"Active Standby\"}}", null, "1", "0"},
                {"{\"type\":\"response\",\"id\":\"power\",\"payload\":{\"state\":\"Active\",\"processing\":\"Request Power Off\"}}", null, "1", "0"},
                {"{\"type\":\"error\",\"id\":\"power\",\"error\":\"404 no such service\"}", "{\"type\":\"response\",\"id\":\"front\",\"payload\":{\"appId\":\"netflix\"}}", "1", "1"},
                {"{\"type\":\"error\",\"id\":\"power\",\"error\":\"404 no such service\"}", "{\"type\":\"response\",\"id\":\"front\",\"payload\":{\"appId\":\"\"}}", "-1", "0"},
                {null, null, "-1", "0"}};
        for (int i = 0; i < cases.length; i++) {
            String h = "ol" + i;
            String[] k = cases[i];
            Sock tv = new Sock();
            Tls.TVS.put(h, tv);
            Heard l = new Heard();
            WebOs w = new WebOs(saved("uuid", h), l, x -> {});
            w.connect(h);
            soon(() -> !tv.socks.isEmpty(), 2000);
            FakeSocket s = tv.last();
            soon(() -> sent(s, "\"register\""), 2000);
            say(s, "{\"type\":\"registered\",\"id\":\"reg\",\"payload\":{\"client-key\":\"k\"}}");
            soon(() -> l.said.contains("ready"), 2000);
            Thread tvSays = new Thread(() -> {
                try {
                    if (k[0] != null && soon(() -> sent(s, "getPowerState"), 3000)) say(s, k[0]);
                    if (k[1] != null && soon(() -> sent(s, "getForegroundAppInfo"), 3000)) say(s, k[1]);
                } catch (InterruptedException ignored) {}
            });
            tvSays.start();
            int r = off(w, h);
            ok("off, lg, case " + i + ": " + r + ", sent " + powers(tv), r == Integer.parseInt(k[2]) && powers(tv) == Integer.parseInt(k[3]));
        }
    }

    private static void offHttp() throws Exception {
        String[][] philips = {{"{\"powerstate\":\"On\"}", "1", "1"}, {"{\"powerstate\":\"Standby\"}", "1", "0"}, {"{\"powerstate\":\"StandbyKeep\"}", "1", "0"},
                {"404", "-1", "0"}, {"{}", "-1", "0"}};
        for (int i = 0; i < philips.length; i++) {
            String h = "op" + i;
            Http tv = new Http(h, "");
            tv.says.put("powerstate", philips[i][0]);
            int r = off(new PhilipsTv(saved("mac", h), new Heard(), x -> {}), h);
            ok("off, philips says " + philips[i][0] + ": " + r + " " + tv.got, r == Integer.parseInt(philips[i][1]) && tv.keys("Standby") == Integer.parseInt(philips[i][2]));
        }
        String[][] viera = {{"<CurrentMute>0</CurrentMute>", "1", "1"}, {"500", "1", "0"}, {"404", "-1", "0"}};
        for (int i = 0; i < viera.length; i++) {
            String h = "ov" + i;
            Http tv = new Http(h, "");
            tv.says.put("GetMute", viera[i][0]);
            Viera v = new Viera(saved("mac", h), new Heard(), x -> {});
            int r = off(v, h);
            ok("off, panasonic says " + viera[i][0] + ": " + r, r == Integer.parseInt(viera[i][1]) && tv.keys("NRC_POWER") == Integer.parseInt(viera[i][2]));
            if (i == 0) ok("off, panasonic: a second one at once: no second key", off(v, h) == TvLink.OFF && tv.keys("NRC_POWER") == 1);
        }
        Http p = new Http("ov9", "");
        p.says.put("GetMute", "<CurrentMute>0</CurrentMute>");
        Viera v = new Viera(saved("mac", "ov9"), new Heard(), x -> {});
        v.key("ov9", Atv.POWER);
        ok("off, panasonic: the person's key is a toggle", soon(() -> p.keys("NRC_POWER") == 1, 2000));
        ok("off, panasonic: not right after the power key", off(v, "ov9") == TvLink.OFF_UNSURE && p.keys("NRC_POWER") == 1);
        for (String h : new String[]{"oa", "ob"}) Lan.AT.remove(h);
        ok("off, philips, panasonic: no answer: nothing to say it is off", off(new PhilipsTv(saved("mac", "oa"), new Heard(), x -> {}), "oa") == TvLink.OFF_AWAY
                && off(new Viera(saved("mac", "ob"), new Heard(), x -> {}), "ob") == TvLink.OFF_AWAY);
        Http k = new Http("or", "a4:30:7a:11:22:30");
        ok("off, roku: a key that is only off", off(new Roku(saved("mac", "or"), new Heard(), x -> {}), "or") == TvLink.OFF && k.keys("PowerOff") == 1);
    }

    private interface Part { void run() throws Exception; }

    public static void main(String[] x) throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> { failures++; e.printStackTrace(); });
        for (Part p : new Part[]{LinkSwitchCheck::roku, LinkSwitchCheck::philips, LinkSwitchCheck::lg, LinkSwitchCheck::samsung,
                LinkSwitchCheck::typeSamsung, LinkSwitchCheck::typeLg, LinkSwitchCheck::typeRoku,
                LinkSwitchCheck::offSamsung, LinkSwitchCheck::offLg, LinkSwitchCheck::offHttp})
            try { p.run(); } catch (Throwable e) { failures++; System.out.println("FAIL stopped: " + e); e.printStackTrace(); }
        System.out.println("CHECKS LinkSwitchCheck " + checks + " " + failures);
        Runtime.getRuntime().halt(failures == 0 ? 0 : 1);
    }
}
