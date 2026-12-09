// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** JVM self-check of the widgets' rules (Widget*.java, JsLiteral.java), no phone needed: run-checks.sh.
 *  Each part plays the untrusted module: zips that reach out of their folder, hosts that are the home
 *  network in disguise, redirects, calls without permission, floods, other widgets' files and data. */
public final class WidgetCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS WidgetCheck " + WidgetCheck.checks + " " + WidgetCheck.failures)));
    }

    private static int failures, checks;
    private static final String MODULE = "Module.register(\"MMM-Demo\", { defaults: {} });";

    public static void main(String[] a) throws Exception {
        zips();
        modules();
        literals();
        hosts();
        addresses();
        network();
        site();
        texts();
        api();
        providers();
        bundled();
        store();
        System.exit(failures == 0 ? 0 : 1);
    }

    // ------------------------------------------------------------ zip

    private static byte[] zip(String... nameAndText) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        try (ZipOutputStream z = new ZipOutputStream(b)) {
            for (int i = 0; i < nameAndText.length; i += 2) {
                z.putNextEntry(new ZipEntry(nameAndText[i]));
                z.write(nameAndText[i + 1].getBytes(StandardCharsets.UTF_8));
                z.closeEntry();
            }
        }
        return b.toByteArray();
    }

    private static String refused(byte[] z) {
        try { WidgetPackage.zip(z); return "accepted"; }
        catch (WidgetPackage.Bad e) { return e.code; }
    }

    /** The offset of the n-th entry in the central directory. */
    private static int central(byte[] z, int n) {
        int end = z.length - 22, p = (z[end + 16] & 0xff) | (z[end + 17] & 0xff) << 8 | (z[end + 18] & 0xff) << 16;
        for (; n > 0; n--) p += 46 + (z[p + 28] & 0xff) + (z[p + 30] & 0xff) + (z[p + 32] & 0xff);
        return p;
    }

    private static void zips() throws Exception {
        check("a plain zip", refused(zip("MMM-Demo.js", MODULE)).equals("accepted"));
        for (String n : new String[]{"../x.js", "a/../../x.js", "/etc/x", "C:/x", "a\\..\\x", "a//x", "./x", "a/./x", "a/..", "x\u0000.js", "x\n.js"})
            check("path " + n.replaceAll("\\p{Cntrl}", "?"), refused(zip("MMM-Demo.js", MODULE, n, "x")).equals("path"));
        check("the same name in other letters", refused(zip("MMM-Demo.js", MODULE, "a.js", "1", "A.js", "2")).equals("path"));

        byte[] link = zip("MMM-Demo.js", MODULE, "l", "/data/data/app.fling/shared_prefs/fling.xml");
        int c = central(link, 1);
        link[c + 41] = (byte) 0xA1;                                    // a symbolic link, 0120777
        link[c + 40] = (byte) 0xFF;
        check("a link", refused(link).equals("link"));
        link[c + 41] = (byte) 0x61;
        check("a device", refused(link).equals("link"));

        String[] many = new String[2 * 201];
        for (int i = 0; i < 201; i++) { many[2 * i] = i == 0 ? "MMM-Demo.js" : "f" + i; many[2 * i + 1] = i == 0 ? MODULE : ""; }
        check("201 files", refused(zip(many)).equals("big"));
        check("200 files", refused(zip(Arrays.copyOf(many, 400))).equals("accepted"));
        check("more than 5 MiB packed", refused(new byte[WidgetPackage.MAX_PACKED + 1]).equals("big"));
        String mib = new String(new char[1 << 20]);
        String[] bomb = new String[42];
        for (int i = 0; i < 21; i++) { bomb[2 * i] = i == 0 ? "MMM-Demo.js" : "f" + i; bomb[2 * i + 1] = i == 0 ? MODULE + mib : mib; }
        check("21 MiB in a small zip", refused(zip(bomb)).equals("big"));

        byte[] lies = zip("MMM-Demo.js", MODULE, "big", mib);
        c = central(lies, 1);
        lies[c + 24] = 10; lies[c + 25] = lies[c + 26] = lies[c + 27] = 0;                     // says 10 bytes, holds a MiB
        check("a size that lies", refused(lies).equals("big"));
        byte[] crc = zip("MMM-Demo.js", MODULE);
        crc[central(crc, 0) + 16] ^= 1;
        check("a wrong checksum", refused(crc).equals("zip"));
        byte[] enc = zip("MMM-Demo.js", MODULE);
        enc[central(enc, 0) + 8] |= 1;
        check("an encrypted entry", refused(enc).equals("zip"));
        check("not a zip", refused("hello".getBytes()).equals("zip") && refused(new byte[0]).equals("zip"));

        byte[] good = zip("MMM-Demo.js", MODULE, "a/b.css", "x");
        java.util.Random rnd = new java.util.Random(7);
        boolean calm = true;
        for (int i = 0; i < 20000 && calm; i++) {                                              // any broken byte: refused or read, never an exception
            byte[] z = good.clone();
            for (int k = 0; k <= i % 4; k++) z[rnd.nextInt(z.length)] = (byte) rnd.nextInt(256);
            if (i % 5 == 0) z = Arrays.copyOf(z, rnd.nextInt(z.length));
            try { WidgetPackage.zip(z); } catch (WidgetPackage.Bad e) { /* fine */ } catch (Throwable t) { calm = false; System.out.println(t); }
        }
        check("20000 damaged zips", calm);
    }

    // ------------------------------------------------------------ MagicMirror modules

    private static WidgetPackage pkg(String... files) throws Exception { return WidgetPackage.zip(zip(files)); }

    private static void modules() throws Exception {
        WidgetPackage p = pkg("MMM-Demo-main/MMM-Demo.js", "/* x */\nModule.register('MMM-Demo', {\n defaults: { a: 1 } })", "MMM-Demo-main/css/a.css", "x");
        check("GitHub's zip: the folder around it goes", p.name.equals("MMM-Demo") && p.file("css/a.css") != null && p.file("MMM-Demo-main/css/a.css") == null);
        check("the name isn't the folder's", pkg("other-master/MMM-Demo.js", MODULE).name.equals("MMM-Demo"));
        check("a Mac's extra folder", pkg("MMM-Demo/MMM-Demo.js", MODULE, "__MACOSX/MMM-Demo/._x", "x").name.equals("MMM-Demo"));
        check("a name from a variable", pkg("MMM-Var.js", "const n='MMM-Var'; Module.register(n, {})").name.equals("MMM-Var"));
        check("no module", refused(zip("index.js", "hello")).equals("module"));
        check("registered under another name than its file", refused(zip("a.js", "Module.register('b', {})")).equals("module"));
        for (String n : new String[]{"..", ".", ".x", "a b", "a/b", "é", "", new String(new char[65]).replace('\0', 'a')})
            check("name '" + n + "'", !WidgetPackage.validName(n));
        check("no block, no permissions", p.permissions.isEmpty() && !p.needsServer);
        check("a server part is told", pkg("MMM-Demo.js", MODULE, "node_helper.js", "require('fs')").needsServer);
        p = pkg("MMM-Demo.js", MODULE, "package.json", "{\"flingport\":{\"permissions\":[\"state\",\"climate\"],\"hosts\":[\"api.example.com\",\"192.168.1.1\"]}}");
        check("permissions from package.json", p.permissions.equals(Set.of("state", "climate")) && p.hosts.equals(Set.of("api.example.com")));
        check("an unknown permission", refused(zip("MMM-Demo.js", MODULE, "package.json", "{\"flingport\":{\"permissions\":[\"shell\"]}}")).equals("newer"));
        check("not even a text", refused(zip("MMM-Demo.js", MODULE, "package.json", "{\"flingport\":{\"permissions\":[7]}}")).equals("newer"));
        p = pkg("MMM-Demo.js", MODULE + "fetch('https://API.example.com/x'); 'https://192.168.1.1/'; 'https://tv.local/'; 'http://plain.example.com'",
                "node_helper.js", "https://server.example.com", "README.md", "https://readme.example.com");
        check("hosts found in the source", p.hosts.equals(Set.of("api.example.com")));
    }

    private static void literals() throws Exception {
        Map<String, Object> d = JsLiteral.defaults("Module.register('x', {\n// defaults: none\ndefaults: { n: 60 * 1000, neg: -1.5, 's': \"a\\u0041\\'\", on: true, none: null,"
                + " list: [1, 'b', ], deep: {a: {b: 2}}, f: function (a) { return {x: ','}; }, g() { return 1 }, h: (a, b) => a + b, loc: config.language, ok: 'end', }, start() {} })");
        check("defaults: plain values", Long.valueOf(60000).equals(d.get("n")) && Double.valueOf(-1.5).equals(d.get("neg")) && "aA'".equals(d.get("s"))
                && Boolean.TRUE.equals(d.get("on")) && d.containsKey("none") && Arrays.asList(1L, "b").equals(d.get("list")) && "end".equals(d.get("ok")));
        check("defaults: code is left out", !d.containsKey("f") && !d.containsKey("g") && !d.containsKey("h") && !d.containsKey("loc"));
        check("defaults: none or broken", JsLiteral.defaults("x").isEmpty() && JsLiteral.defaults("defaults: {a: 'x").isEmpty() && JsLiteral.defaults(null).isEmpty());
        check("config as copied from a README", JsLiteral.config("config: {\n  key: 'v', // note\n},").equals(Collections.singletonMap("key", "v")));
        check("config: JSON there and back", JsLiteral.config(JsLiteral.pretty(d)).equals(d));
        check("an empty config", JsLiteral.config("  ").isEmpty());
        int line = 0;
        try { JsLiteral.config("{\n a: 1,\n b: process.env.KEY\n}"); } catch (JsLiteral.Bad e) { line = e.line; }
        check("config: the line of the mistake", line == 3);
        for (String s : new String[]{"[]", "{", "{a:}", "{a:1", "{a 1}", "x", "{} {}", "{a:'\n'}", new String(new char[5000]).replace("\0", "{a:")}) {
            boolean bad = false;
            try { JsLiteral.config(s); } catch (JsLiteral.Bad e) { bad = true; }
            check("config refused: " + s.substring(0, Math.min(9, s.length())).trim(), bad);
        }
        check("deep nesting in defaults", JsLiteral.defaults("defaults: " + new String(new char[20000]).replace("\0", "{a:")).isEmpty());
    }

    // ------------------------------------------------------------ network

    private static void hosts() {
        for (String h : new String[]{"api.example.com", "a-b.example.co.uk", "xn--e1afmkfd.xn--p1ai", "api.openweathermap.org"}) check("host " + h, WidgetRules.publicName(h));
        for (String h : new String[]{null, "", "localhost", "tv", "192.168.1.1", "127.1", "0x7f.0.0.1", "0x7f000001", "2130706433", "1.2.3.0x4", "[::1]", "::1",
                "*.example.com", "example.com:8443", "example.com.", ".example.com", "a..com", "API.example.com", "a_b.example.com", "tv.local", "nas.lan", "x.home.arpa",
                "box.tail1234.ts.net", "a.localhost", "router.home", "x.internal", "w0.invalid", "user@example.com", "example.com/x", "example.com\n", "exаmple.com"})
            check("no host " + h, !WidgetRules.publicName(h));
        for (String u : new String[]{"http://example.com/", "https://user:pw@example.com/", "https://example.com:8443/", "https://example.com\\@192.168.1.1/", "https://192.168.1.1/",
                "https://[::1]/", "https://0x7f.1/", "//example.com/", "file:///sdcard/x", "javascript:alert(1)", "intent://x#Intent;end", "content://x/y", "market://details?id=x",
                "https://example.com/ x", "https://example.com/\n", "https:example.com", "https://", "wss://example.com/", "ftp://example.com/", "https://localhost/", " https://example.com/"})
            check("no link " + u.trim(), WidgetRules.link(u) == null);
        check("a link", WidgetRules.link("https://www.youtube.com/watch?v=a%20b&t=1") != null && WidgetRules.link("HTTPS://Example.com:443/") != null);
        Set<String> only = Set.of("api.example.com");
        check("its host", WidgetRules.allowed("https://API.example.com/x", only) != null);
        for (String u : new String[]{"https://example.com/", "https://x.api.example.com/", "https://api.example.com.evil.com/", "https://evil.com/?https://api.example.com/", "http://api.example.com/"})
            check("not its host " + u, WidgetRules.allowed(u, only) == null);
        String csp = WidgetRules.csp(Arrays.asList("api.example.com", "x; script-src *", "192.168.1.1"));
        check("CSP: hosts, and nothing smuggled in", csp.contains("connect-src 'self' https://api.example.com;") && !csp.contains("*") && !csp.contains("192"));
        check("CSP: no javascript: links, no scripts in the page's text", !csp.replace("script-src-attr 'unsafe-inline'", "").matches(".*script-src[^;]*'unsafe-inline'.*"));
        check("CSP: no WebSocket, frames, workers, forms", !csp.contains("ws") && csp.contains("frame-src 'none'") && csp.contains("worker-src 'none'")
                && csp.contains("form-action 'none'") && csp.startsWith("default-src 'none'"));
    }

    private static void addresses() throws Exception {
        for (String s : new String[]{"127.0.0.1", "127.9.9.9", "0.0.0.0", "10.0.0.1", "172.16.0.1", "172.31.255.255", "192.168.0.1", "169.254.1.1", "100.64.0.1", "100.127.1.1",
                "192.0.2.1", "198.51.100.1", "203.0.113.1", "224.0.0.251", "239.255.255.250", "255.255.255.255", "::", "::1", "fe80::1", "fec0::1", "fc00::1", "fd7a:115c:a1e0::1", "ff02::fb",
                "::ffff:192.168.1.1", "::192.168.1.1", "64:ff9b::192.168.1.1", "64:ff9b::7f00:1", "64:ff9b:1::1", "2002:c0a8:101::1", "2002:7f00:1::", "2001:0:1::1", "2001:db8::1"})
            check("not the internet: " + s, !WidgetRules.publicAddress(InetAddress.getByName(s)));
        for (String s : new String[]{"8.8.8.8", "1.1.1.1", "172.32.0.1", "100.128.0.1", "198.18.0.5", "2606:4700::1111", "64:ff9b::8.8.8.8"})
            check("the internet: " + s, WidgetRules.publicAddress(InetAddress.getByName(s)));
        InetAddress own = InetAddress.getByName("2a00:1450:1:2::5");
        check("a neighbour with a public address", WidgetRules.sameNet(InetAddress.getByName("2a00:1450:1:2::9"), own, 64));
        check("not a neighbour", !WidgetRules.sameNet(InetAddress.getByName("2a00:1450:1:3::9"), own, 64) && !WidgetRules.sameNet(InetAddress.getByName("8.8.8.8"), own, 64));
        check("stand-in addresses behind a VPN app", !WidgetRules.sameNet(InetAddress.getByName("198.18.0.9"), InetAddress.getByName("198.18.0.1"), 16));
    }

    private static final List<String> sent = new ArrayList<>();

    /** A fetch where DNS and the servers are tables: host → address, url → "status location". */
    private static String go(String url, String method, Map<String, String> dns, Map<String, String> web, Map<String, String> headers) {
        sent.clear();
        try {
            WidgetNet.Answer a = WidgetNet.fetch(url, method, headers, Set.of("a.example.com", "b.example.com"),
                    h -> { if (!dns.containsKey(h)) throw new IOException("dns"); List<InetAddress> l = new ArrayList<>(); for (String x : dns.get(h).split(" ")) l.add(InetAddress.getByName(x)); return l.toArray(new InetAddress[0]); },
                    (u, m, hs) -> {
                        sent.add(u + " " + hs);
                        String[] r = web.getOrDefault(u.toString(), "200").split(" ", 2);
                        return new WidgetNet.Answer(Integer.parseInt(r[0]), r.length > 1 ? Map.of("location", r[1]) : Map.of(), new ByteArrayInputStream(new byte[0]));
                    });
            return String.valueOf(a.status);
        } catch (WidgetNet.Refused e) { return e.getMessage() + (e.host == null ? "" : " " + e.host); }
        catch (IOException e) { return "io"; }
    }

    private static void network() throws Exception {
        Map<String, String> dns = new LinkedHashMap<>(), web = new LinkedHashMap<>(), none = Map.of();
        dns.put("a.example.com", "8.8.8.8");
        dns.put("b.example.com", "8.8.4.4");
        check("a request", go("https://a.example.com/x", "GET", dns, web, none).equals("200") && sent.size() == 1);
        check("POST", go("https://a.example.com/x", "POST", dns, web, none).equals("method") && sent.isEmpty());
        check("another host is named for the menu", go("https://c.example.com/x", "GET", dns, web, none).equals("host c.example.com") && sent.isEmpty());
        check("an address isn't", go("https://192.168.1.1/x", "GET", dns, web, none).equals("host") && sent.isEmpty());
        check("plain http", go("http://a.example.com/x", "GET", dns, web, none).equals("host") && sent.isEmpty());
        for (String home : new String[]{"192.168.1.1", "127.0.0.1", "8.8.8.8 10.0.0.1", "::1", "100.100.100.100"}) {
            dns.put("a.example.com", home);
            check("its host points home: " + home, go("https://a.example.com/x", "GET", dns, web, none).equals("address") && sent.isEmpty());
        }
        dns.put("a.example.com", "8.8.8.8");
        for (String to : new String[]{"https://192.168.1.1/", "http://a.example.com/", "https://evil.example.net/", "//evil.example.net/", "file:///etc/hosts", "https://a.example.com:22/", "::bad"}) {
            web.put("https://a.example.com/r", "302 " + to);
            String r = go("https://a.example.com/r", "GET", dns, web, none);
            check("a redirect to " + to, (r.startsWith("host") || r.equals("redirect")) && sent.size() == 1);
        }
        web.put("https://a.example.com/r", "302 https://b.example.com/y");
        Map<String, String> h = new LinkedHashMap<>();
        h.put("Authorization", "secret"); h.put("Cookie", "c"); h.put("X-Requested-With", "app.fling"); h.put("Accept", "x/y");
        check("a redirect between its hosts", go("https://a.example.com/r", "GET", dns, web, h).equals("200") && sent.size() == 2);
        check("its key stays with the first host", sent.get(0).contains("secret") && !sent.get(1).contains("secret") && sent.get(1).contains("x/y"));
        check("no cookie, no app name", !sent.get(0).contains("Cookie") && !sent.get(0).contains("app.fling"));
        dns.put("b.example.com", "192.168.1.1");
        check("the second host points home", go("https://a.example.com/r", "GET", dns, web, none).equals("address") && sent.size() == 1);
        web.put("https://a.example.com/loop", "302 /loop");
        check("a loop ends", go("https://a.example.com/loop", "GET", dns, web, none).equals("redirects") && sent.size() == WidgetNet.MAX_HOPS + 1);
        Map<String, String> back = WidgetNet.back(Map.of("set-cookie", "a", "access-control-allow-origin", "*", "content-encoding", "gzip"));
        check("headers back", back.equals(Map.of("access-control-allow-origin", "*")));

        boolean stopped = false;
        try (WidgetNet.Capped in = new WidgetNet.Capped(new java.io.InputStream() {
            @Override public int read() { return 1; }
            @Override public int read(byte[] b, int o, int l) { return l; }
        }, null)) {
            byte[] buf = new byte[1 << 16];
            for (int i = 0; i < 400; i++) in.read(buf);
        } catch (WidgetNet.Refused e) { stopped = true; }
        check("an endless answer ends", stopped);

        try (java.net.ServerSocket srv = new java.net.ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {   // the name changed its address in between
            java.net.Socket s = new java.net.Socket("127.0.0.1", srv.getLocalPort());
            boolean no = false;
            try { WidgetNet.Checked.ONE.createSocket(s, "a.example.com", 443, true); } catch (WidgetNet.Refused e) { no = true; }
            check("connected to this phone after all: closed before TLS", no && s.isClosed());
        }
    }

    // ------------------------------------------------------------ files

    private static void site() throws Exception {
        WidgetPackage p = pkg("MMM-Demo.js", MODULE, "css/a b.css", "x", "index.html", "own", "modules/MMM-Other/secret.js", "y");
        WidgetRules.Runtime rt = n -> n.equals("index.html") ? "<!DOCTYPE html><html><link rel=\"stylesheet\" href=\"runtime/a.css\"><script src=x></script>".getBytes()
                : n.equals("runtime/mm.js") || n.equals("vendor/v.js") || n.equals("bridge.js") || n.equals("secret") ? n.getBytes() : null;
        String page = new String(WidgetRules.site("/index.html", p, rt), StandardCharsets.UTF_8);
        check("no <link> in the page", !page.contains("<link") && page.contains("<style>@import \"runtime/a.css\";</style>"));
        String real = new String(WidgetRules.site("/index.html", p, n -> {
            try { return java.nio.file.Files.readAllBytes(java.nio.file.Paths.get("assets/mm/" + n)); } catch (java.io.IOException e) { return null; }
        }));
        check("nor in the real one", !real.toLowerCase().contains("<link") && real.contains("@import \"runtime/runtime.css\""));
        check("the page is the runtime's, the bridge first", page.startsWith("<!DOCTYPE html><script src=\"/.flingport/bridge.js\"></script>") && !page.contains("own"));
        check("the bridge", WidgetRules.site("/.flingport/bridge.js", p, rt) != null && WidgetRules.site("/runtime/bridge.js", p, rt) == null);
        check("runtime, vendor, own files", WidgetRules.site("/runtime/mm.js", p, rt) != null && WidgetRules.site("/vendor/v.js", p, rt) != null
                && WidgetRules.site("/modules/MMM-Demo/MMM-Demo.js", p, rt) != null && WidgetRules.site("/modules/MMM-Demo//MMM-Demo.js", p, rt) != null && WidgetRules.site("/modules/MMM-Demo/css/a b.css", p, rt) != null);
        for (String s : new String[]{null, "", "/", "/secret", "/runtime/../secret", "/modules/MMM-Demo/../../secret", "/modules/MMM-Other/secret.js", "/modules/MMM-Demo",
                "/modules/MMM-Demo/", "/modules/mmm-demo/MMM-Demo.js", "/MMM-Demo.js", "/index.html/", "/runtime/..\\secret", "/runtime//../secret", "/list.json", "/runtime/"})
            check("nothing at " + s, WidgetRules.site(s, p, rt) == null);
        check("sites of their own", !WidgetRules.newSite().equals(WidgetRules.newSite()) && WidgetRules.site(WidgetRules.newSite())
                && WidgetRules.origin(WidgetRules.newSite()).matches("https://w[0-9a-f]{32}\\.invalid"));
        for (String x : new String[]{null, "", "w", "x/../y", "wABCDEF0123456789abcdef0123456789a", "w0123456789abcdef0123456789abcdef.evil"}) check("no site: " + x, !WidgetRules.site(x));
    }

    private static void texts() {
        for (String s : new String[]{"192.168.1.20", "TV at 10.0.0.5:5555", "aa:bb:cc:dd:ee:ff", "AA-BB-CC-DD-EE-FF", "fe80::1", "http://192.168.1.2/x.mp4", "fd7a:115c:a1e0::53", "2001:db8:1:2:3:4:5:6", "tv.local", "box.tail1234.ts.net"}) {
            String t = WidgetRules.scrub(s);
            check("cut out of " + s, t.contains("…") && !t.matches(".*(\\d+\\.\\d+\\.\\d+|[0-9a-fA-F]{2}[:-][0-9a-fA-F]{2}|fe80|fd7a|local|ts\\.net).*"));
        }
        for (String s : new String[]{"Living room", "12:34:56", "C::B", "Re::Zero", "2026-12-07T18:00:00Z", "Doctor Who 2.1", "Часы 10:15", "::"}) check("kept: " + s, WidgetRules.scrub(s).equals(s));
        check("in lists and maps", WebOsProto.Json.str(WidgetRules.scrubAll(Map.of("a", Arrays.asList("10.0.0.1", 5, Double.NaN)))).equals("{\"a\":[\"…\",5,null]}"));
        check("a name that pretends", WidgetRules.plain("Clock\n\u202Egnp\u0000  x", 40).equals("Clock gnp x") && WidgetRules.plain(new String(new char[99]).replace('\0', 'a'), 40).length() == 40);
        String st = WidgetApi.state("192.168.1.20", "TV", true, "YouTube", "http://10.0.0.2/a", true, 300, "en", true, 0xff336699, false);
        check("state: no address, no impossible volume", st.equals("{\"tv\":{\"name\":\"TV\",\"online\":true},\"app\":\"YouTube\",\"title\":\"http://…/a\",\"playing\":true,\"volume\":null,"
                + "\"lang\":\"en\",\"theme\":{\"dark\":true,\"accent\":\"#336699\"},\"motion\":false}"));
    }

    // ------------------------------------------------------------ calls

    private static final List<String> did = new ArrayList<>(), got = new ArrayList<>();

    private static final WidgetApi.Host HOST = new WidgetApi.Host() {
        @Override public void key(int code, WidgetApi.Reply r) { did.add("key " + code); r.ok(null); }
        @Override public void volume(int level, WidgetApi.Reply r) { did.add("volume " + level); r.ok(null); r.fail("twice"); }
        @Override public void launch(String url, WidgetApi.Reply r) { did.add("launch " + url); r.ok(null); }
        @Override public void resize(int h) { did.add("resize " + h); }
        @Override public void blocked(String h) { did.add("blocked " + h); }
    };

    private static WidgetApi widget(String... granted) throws IOException {
        did.clear();
        got.clear();
        File d = Files.createTempDirectory("fling-widget").toFile();
        d.deleteOnExit();
        return new WidgetApi(Arrays.asList(granted), new WidgetStore(d).data("w"), "{\"module\":\"w\"}", HOST, got::add);
    }

    private static String call(WidgetApi w, long now, String method, String args) {
        got.clear();
        w.message("{\"i\":1,\"m\":\"" + method + "\",\"a\":" + args + "}", now);
        return got.isEmpty() ? "" : got.get(got.size() - 1);
    }

    private static void api() throws Exception {
        String[][] calls = {{"state", "[]", "state"}, {"key", "{\"key\":\"HOME\"}", "keys"}, {"volume", "{\"level\":20}", "volume"}, {"launch", "{\"url\":\"https://www.example.com/\"}", "launch"},
                {"climate.get", "[]", "climate"}, {"climate.set", "{\"id\":\"a\",\"target\":20}", "climate.set"}, {"climate.setup", "[]", "climate"}};
        for (String[] c : calls) {
            List<String> others = new ArrayList<>(WidgetPackage.PERMISSIONS);
            others.remove(c[2]);
            check(c[0] + " without its permission", call(widget(others.toArray(new String[0])), 0, c[0], c[1]).contains("\"e\":\"permission\"") && did.isEmpty());
            check(c[0] + " with it", !call(widget(c[2]), 0, c[0], c[1]).contains("permission"));
        }
        WidgetApi w = widget(WidgetPackage.PERMISSIONS.toArray(new String[0]));
        call(w, 0, "key", "{\"key\":\"HOME\"}");
        check("a key", did.equals(List.of("key 3")));
        for (String k : new String[]{"3", "\"3; reboot\"", "\"home\"", "null", "[\"HOME\"]", "\"KEYCODE_HOME\""}) check("no key " + k, call(w, 5000, "key", "{\"key\":" + k + "}").contains("args"));
        for (String v : new String[]{"-1", "101", "\"20\"", "1e999", "null"}) check("no volume " + v, call(w, 5000, "volume", "{\"level\":" + v + "}").contains("args"));
        for (String u : new String[]{"\"http://example.com/\"", "\"https://192.168.1.1/\"", "\"intent://x\"", "\"market://launch?id=x\"", "5"}) check("no launch " + u, call(w, 5000, "launch", "{\"url\":" + u + "}").contains("args"));
        check("one answer only", did.size() == 1 && call(w, 9000, "volume", "{\"level\":20.4}").equals("{\"i\":1,\"v\":null}") && got.size() == 1 && did.get(1).equals("volume 20"));
        for (String m : new String[]{"shell", "adb", "climate.", "climate.x", ".get", "store", "store.", "", "toString", "climate.get.x"}) check("no method " + m, call(w, 20000, m, "[]").contains("unknown"));

        w = widget("keys");
        int keys = 0;
        for (int t = 0; t < 1000; t += 10) if (!call(w, t, "key", "{\"key\":\"UP\"}").contains("rate")) keys++;
        check("20 keys in a second", keys == 20 && did.size() == 20);
        for (int t = 1000; t < 2000; t += 10) call(w, t, "key", "{\"key\":\"UP\"}");
        check("and 20 in the next", did.size() == 40);

        w = widget("keys");
        boolean on = true;
        int n = 0;
        while (on && n < 5000) { on = w.message("{}", 0); n++; }
        check("a flood is stopped", !on && n == WidgetApi.FLOOD + 1);

        w = widget("keys");
        check("a page with a frame is stopped", w.message("{\"pong\":1,\"frames\":0}", 0) && w.pong() == 1 && !w.message("{\"pong\":2,\"frames\":1}", 0) && !w.message("{\"pong\":3}", 0));

        w = widget("keys");
        for (String junk : new String[]{null, "", "null", "[]", "{", "{\"i\":\"x\",\"m\":\"key\"}", new String(new char[50000]).replace("\0", "["),
                new String(new char[200_000]).replace('\0', ' ') + "{\"i\":1,\"m\":\"key\",\"a\":{\"key\":\"HOME\"}}"}) w.message(junk, 0);
        check("junk does nothing", did.isEmpty() && got.isEmpty());
        call(w, 0, "resize", "{\"height\":9000}");
        call(w, 0, "resize", "{\"height\":1}");
        check("its height stays 40..400", did.equals(List.of("resize 400", "resize 40")));
        check("boot needs nothing", call(w, 0, "boot", "[]").equals("{\"i\":1,\"v\":{\"module\":\"w\"}}"));
        did.clear();
        for (int i = 0; i < 20; i++) call(w, 0, "blocked", "{\"host\":\"h" + i + ".example.com\"}");
        for (String h : new String[]{"\"192.168.1.1\"", "\"tv.local\"", "5"}) check("not a host to ask for: " + h, call(w, 0, "blocked", "{\"host\":" + h + "}").contains("args"));
        check("hosts it asks for: 8 public ones", did.size() == 8 && did.get(0).equals("blocked h0.example.com"));

        w = widget();
        w.state("{\"a\":1}");
        w.event(WidgetApi.providers().iterator().next());
        check("events need the permission", got.isEmpty());
        w.visible(false);
        check("but every widget hears that it is hidden", got.equals(List.of("{\"ev\":\"visible\",\"v\":{\"visible\":false}}")));
        w = widget("state");
        w.state("{\"a\":1}");
        w.state("{\"a\":1}");
        check("the state is told once", got.equals(List.of("{\"ev\":\"state\",\"v\":{\"a\":1}}")));
    }

    private static void providers() throws Exception {
        check("climate without a provider", call(widget("climate"), 0, "climate.get", "[]").equals("{\"i\":1,\"v\":{\"configured\":false,\"sources\":[]}}"));
        WidgetProvider mine = new WidgetProvider() {
            @Override public String name() { return "climate"; }
            @Override public String permission(String m) { return m.equals("get") ? "climate" : m.equals("set") ? "climate.set" : null; }
            @Override public void call(String m, Map<String, Object> a, java.util.function.Predicate<String> may, WidgetApi.Reply r) {
                did.add(m + a);
                if (m.equals("get")) r.ok(Map.of("name", "at 192.168.1.9")); else r.fail("no answer from 192.168.1.9");
            }
            @Override public Object value(java.util.function.Predicate<String> may) { return may.test("climate.set") ? "sets at 192.168.1.9" : "reads"; }
            @Override public void open(Runnable c) {}
            @Override public void close() {}
        };
        WidgetApi.register(mine);
        check("a provider answers, its address cut out", call(widget("climate"), 0, "climate.get", "[]").equals("{\"i\":1,\"v\":{\"name\":\"at …\"}}"));
        check("also from its errors", call(widget("climate.set"), 0, "climate.set", "{\"id\":\"a\",\"target\":21.5}").contains("from …") && did.equals(List.of("set{id=a, target=21.5}")));
        check("reading is not setting", call(widget("climate"), 0, "climate.set", "[]").contains("permission") && did.isEmpty());
        WidgetApi w = widget("climate");
        w.event(mine);
        check("an event for one that reads", got.equals(List.of("{\"ev\":\"climate\",\"v\":\"reads\"}")));
        w = widget("climate", "climate.set");
        w.event(mine);
        check("another for one that sets, no address in it", got.equals(List.of("{\"ev\":\"climate\",\"v\":\"sets at …\"}")));
        w = widget("climate.set", "state");
        w.event(mine);
        check("none without the permission to read", got.isEmpty());
        WidgetApi.unregister(new WidgetClimate(null));
        check("only the registered one can go", call(widget("climate"), 0, "climate.get", "[]").contains("at …"));
        WidgetApi.unregister(mine);
        check("gone again", call(widget("climate"), 0, "climate.get", "[]").contains("\"configured\":false"));
    }

    private static void bundled() throws Exception {
        check("links in comments are not suggested", pkg("m.js", "/* https://a.example.com/\n */Module.register('m', { // https://b.example.com\n u: 'https://c.example.com/x', w: 'https://www.w3.org/2000/svg' })//https://d.example.com").hosts.equals(Set.of("c.example.com")));
        java.nio.file.Path at = java.nio.file.Paths.get("../desktop/mm/modules");
        String json = new String(Files.readAllBytes(at.resolve("catalog.json")), "UTF-8");
        Map<String, WidgetCatalog.Entry> en = WidgetCatalog.read(json, "en"), ru = WidgetCatalog.read(json, "ru");
        String own = new String(Files.readAllBytes(at.resolve("own.json")), "UTF-8");
        en.putAll(WidgetCatalog.read(own, "en"));
        ru.putAll(WidgetCatalog.read(own, "ru"));
        int n = 0;
        for (File d : at.toFile().listFiles(File::isDirectory)) {
            Map<String, byte[]> files = new java.util.LinkedHashMap<>();
            try (java.util.stream.Stream<java.nio.file.Path> all = Files.walk(d.toPath())) {
                for (java.nio.file.Path f : (Iterable<java.nio.file.Path>) all.filter(Files::isRegularFile)::iterator)
                    files.put(d.toPath().relativize(f).toString().replace('\\', '/'), Files.readAllBytes(f));
            }
            WidgetPackage p = WidgetPackage.of(files);
            check("comes with Flingport and is fine: " + d.getName(), p.name.equals(d.getName()) && !p.needsServer);
            n++;
            WidgetCatalog.Entry e = en.get(p.name);
            check("offers nothing it doesn't need: " + p.name, e == null || p.hosts.stream().allMatch(h -> e.hosts.contains(h) || e.notNeeded.contains(h)));
            check("in the catalogue, in both languages: " + p.name, e != null && e.title != null && ru.get(p.name).title != null);
        }
        check("each one in the catalogue is there", n > 0 && en.keySet().stream().allMatch(m -> at.resolve(m).resolve(m + ".js").toFile().isFile()));

        String c = "{\"modules\":[{\"module\":\"m\",\"title\":{\"en\":\"T\"},\"config\":{\"en\":{\"a\":1},\"ru\":{\"a\":2}},\"height\":5000,\"hosts\":[\"a.example.com\",\"192.168.1.1\"],\"hostsNotNeeded\":[\"b.example.com\"]},7,{}]}";
        WidgetCatalog.Entry e = WidgetCatalog.read(c, "ru").get("m");
        check("a catalogue", e.title.equals("T") && e.config.equals(Map.of("a", 2L)) && e.height == 400 && e.hosts.equals(Set.of("a.example.com")) && e.notNeeded.equals(Set.of("b.example.com")));
        check("none, or a broken one", WidgetCatalog.read(null, "en").isEmpty() && WidgetCatalog.read("[", "en").isEmpty() && WidgetCatalog.read("{\"modules\":3}", "en").isEmpty());

        File d = Files.createTempDirectory("widgets").toFile();
        WidgetStore s = new WidgetStore(d);
        s.add(pkg("m.js", "Module.register('m', {})"), null, List.of(), e.hosts, e);
        WidgetStore.Item i = new WidgetStore(d).find("m");
        check("it starts with that", i.config.equals(Map.of("a", 2L)) && i.height == 400 && i.hosts.equals(e.hosts));
        s.items.get(0).config = new java.util.LinkedHashMap<>(Map.of("a", 3L));
        s.add(pkg("m.js", "Module.register('m', {})"), null, List.of(), List.of(), e);
        check("but keeps what was changed", s.items.get(0).config.equals(Map.of("a", 3L)) && s.items.get(0).hosts.isEmpty());

        String js = new String(Files.readAllBytes(java.nio.file.Paths.get("assets/mm/runtime/flingport.js")), "UTF-8");
        check("the card has the page's colours", js.contains(String.format("DARK = { text: \"#b9b5c0\", dimmed: \"#8f8a97\", bright: \"#f4f2f7\", background: \"#%06x\"", WidgetRules.PAGE_DARK & 0xffffff))
                && js.matches(String.format("(?s).*LIGHT = \\{[^}]*background: \"#%06x\".*", WidgetRules.PAGE_LIGHT & 0xffffff)));
    }

    // ------------------------------------------------------------ what is kept

    private static void store() throws Exception {
        File d = Files.createTempDirectory("fling-widgets").toFile();
        WidgetStore s = new WidgetStore(d);
        check("nothing until one is added", s.items.isEmpty());
        byte[] z = zip("MMM-Demo.js", MODULE, "package.json", "{\"flingport\":{\"permissions\":[\"state\",\"keys\"]}}");
        WidgetPackage p = WidgetPackage.zip(z);
        s.add(p, z, List.of("state", "launch"), List.of("api.example.com", "192.168.1.1"));
        s = new WidgetStore(d);
        WidgetStore.Item i = s.items.get(0);
        check("kept: approved, not all it asked for, nothing it didn't", i.granted(p).equals(Set.of("state")) && i.hosts.equals(Set.of("api.example.com")) && i.enabled && !i.bundled);
        check("its files", Arrays.equals(s.zip("MMM-Demo"), z));
        i.permissions.add("keys");
        check("new files that ask for less get less", i.granted(pkg("MMM-Demo.js", MODULE)).isEmpty());

        WidgetStore.Data one = s.data("one"), two = s.data("two");
        check("save a value", one.set("k", Arrays.asList(1L, "ж")) == null && s.data("one").get("k").equals(Arrays.asList(1L, "ж")));
        check("another widget doesn't see it", two.get("k") == null && two.set("k", "2") == null && s.data("one").get("k") instanceof List);
        check("64 KiB in all", "quota".equals(one.set("big", new String(new char[65536]).replace('\0', 'x'))) && one.get("big") == null && one.set("k2", new String(new char[40000]).replace('\0', 'x')) == null
                && "quota".equals(one.set("k3", new String(new char[40000]).replace('\0', 'x'))));
        check("null removes", one.set("k2", null) == null && one.get("k2") == null);
        for (String odd : new String[]{"../../x", "/etc/x", "a/b"}) s.data(odd).set("k", "v");
        boolean inside = true;
        for (File f : d.listFiles()) inside &= f.getName().matches("list\\.json|w[0-9a-f]{32}\\.(zip|json)");
        check("no name reaches out of the folder", inside && !new File(d.getParentFile(), "x.json").exists());

        s.items.get(0).config = JsLiteral.config("{a: 1}");
        s.add(p, z, List.of(), List.of());
        check("added again: config stays, permissions are asked anew", s.items.size() == 1 && s.items.get(0).config.containsKey("a") && s.items.get(0).permissions.isEmpty() && s.items.get(0).hosts.isEmpty());
        s.add(pkg("clock.js", "Module.register('clock', {})"), null, List.of(), List.of());
        s.move(0, 1);
        s.move(0, -1);
        s.move(5, 1);
        check("order", new WidgetStore(d).items.get(0).module.equals("clock") && new WidgetStore(d).items.get(0).bundled);
        s.data("MMM-Demo").set("k", "v");
        String site = s.find("MMM-Demo").site;
        check("a widget keeps its site", WidgetRules.site(site) && new WidgetStore(d).find("MMM-Demo").site.equals(site));
        s.add(p, z, List.of(), List.of());
        check("also with new files", s.find("MMM-Demo").site.equals(site));
        s.remove("MMM-Demo");
        s.add(p, z, List.of(), List.of());
        check("removed and added again: another site", !s.find("MMM-Demo").site.equals(site));
        s.remove("MMM-Demo");
        boolean gone = false;
        try { s.zip("MMM-Demo"); } catch (IOException e) { gone = true; }
        check("removed with files and data", gone && s.data("MMM-Demo").get("k") == null && new WidgetStore(d).items.size() == 1);
        for (int k = 0; k < 11; k++) s.add(pkg("m" + k + ".js", "Module.register('m" + k + "', {})"), null, List.of(), List.of());
        boolean full = false;
        try { s.add(p, z, List.of(), List.of()); } catch (IOException e) { full = true; }
        check("12 at most", full && s.items.size() == WidgetStore.MAX);

        Files.write(new File(d, "list.json").toPath(), ("{\"widgets\":[{\"module\":\"../x\"},{\"module\":\"ok\",\"height\":9999,\"permissions\":[\"root\",\"keys\"],\"hosts\":[\"127.0.0.1\",\"a.example.com\"],\"enabled\":true},"
                + "{\"module\":\"ok\"},7]}").getBytes());
        s = new WidgetStore(d);
        check("a damaged list", s.items.size() == 1 && s.items.get(0).height == 400 && s.items.get(0).permissions.equals(Set.of("keys")) && s.items.get(0).hosts.equals(Set.of("a.example.com")));
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }
}
