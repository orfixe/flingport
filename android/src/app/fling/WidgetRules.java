// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.net.InetAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** What a widget may reach: hosts, addresses, links, keys, and what its page is served with.
 *  Widgets are untrusted code. Plain Java: test/WidgetCheck.java. */
final class WidgetRules {
    private WidgetRules() {}

    // ------------------------------------------------------------ origin

    /** Files and storage are named by this, never by the module's own name. */
    static String key(String module) {
        try {
            byte[] h = MessageDigest.getInstance("SHA-256").digest(module.getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder("w");
            for (int i = 0; i < 16; i++) b.append(String.format(Locale.ROOT, "%02x", h[i] & 0xff));
            return b.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    /** A new site for a widget being added. Random: one added later under the same name can't read what the
     *  web view still keeps for an earlier one (its own deleting leaves localStorage alone). */
    static String newSite() { return "w" + java.util.UUID.randomUUID().toString().replace("-", ""); }
    static boolean site(String s) { return s != null && s.matches("w[0-9a-f]{32}"); }

    /** Each widget's own site: .invalid never resolves (RFC 6761), and no two share a parent domain. */
    static String origin(String site) { return "https://" + site + ".invalid"; }

    // ------------------------------------------------------------ hosts and addresses

    private static final Pattern NAME = Pattern.compile("(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]");
    private static final Pattern LOCAL = Pattern.compile(
            "(?:.*\\.)?(?:localhost|local|lan|home|internal|intranet|corp|private|invalid|test|localdomain|arpa|onion|ts\\.net)");

    /** A full lower-case public DNS name: no address in any spelling, port, wildcard or local-only zone. */
    static boolean publicName(String h) {
        return h != null && h.length() <= 253 && NAME.matcher(h).matches() && !LOCAL.matcher(h).matches();
    }

    /** Not the phone, the home network, a tailnet or anything else that isn't the internet. 198.18/15
     *  stays allowed: routers and VPN apps that answer DNS with stand-in addresses use it for every site. */
    static boolean publicAddress(InetAddress a) {
        byte[] b = a.getAddress();
        if (b.length == 4) return public4(b, 0);
        int w0 = u16(b, 0), w1 = u16(b, 2);
        if (w0 == 0x2002) return public4(b, 2);                                        // 6to4
        if (w0 == 0x64 && w1 == 0xff9b) return zero(b, 4, 12) && public4(b, 12);       // NAT64
        if (w0 == 0x2001 && (w1 == 0 || w1 == 0xdb8)) return false;                     // Teredo, documentation
        return (w0 & 0xe000) == 0x2000;                                               // global unicast only
    }

    private static boolean public4(byte[] b, int i) {
        int x = b[i] & 0xff, y = b[i + 1] & 0xff, z = b[i + 2] & 0xff;
        if (x == 0 || x == 10 || x == 127 || x >= 224) return false;
        if (x == 100 && y >= 64 && y < 128) return false;                              // carrier NAT, Tailscale
        if (x == 169 && y == 254 || x == 172 && y >= 16 && y < 32 || x == 192 && y == 168) return false;
        return !(x == 192 && y == 0 && (z == 0 || z == 2) || x == 198 && y == 51 && z == 100 || x == 203 && y == 0 && z == 113);
    }

    /** In the network of one of the phone's own addresses (a home network may have public ones). */
    static boolean sameNet(InetAddress a, InetAddress own, int prefix) {
        byte[] x = a.getAddress(), y = own.getAddress();
        if (x.length != y.length || prefix <= 0 || prefix > x.length * 8) return false;
        if (x.length == 4 && (x[0] & 0xff) == 198 && (x[1] & 0xfe) == 18) return false;   // stand-in addresses, see above
        for (int i = 0; i < prefix; i++)
            if (((x[i / 8] ^ y[i / 8]) >> (7 - i % 8) & 1) != 0) return false;
        return true;
    }

    private static int u16(byte[] b, int i) { return (b[i] & 0xff) << 8 | b[i + 1] & 0xff; }
    private static boolean zero(byte[] b, int from, int to) { for (int i = from; i < to; i++) if (b[i] != 0) return false; return true; }

    /** A link of the one kind widgets may use, else null: https, a public name, the usual port, no login. */
    static URI link(String s) {
        if (s == null || s.length() > 2048 || !s.matches("[\\x21-\\x7e]+")) return null;
        try {
            URI u = new URI(s);
            boolean ok = "https".equalsIgnoreCase(u.getScheme()) && u.getHost() != null && u.getRawUserInfo() == null
                    && (u.getPort() == -1 || u.getPort() == 443) && publicName(u.getHost().toLowerCase(Locale.ROOT));
            return ok ? u : null;
        } catch (java.net.URISyntaxException e) {
            return null;
        }
    }

    /** A link to one of these hosts exactly (no subdomains), else null. */
    static URI allowed(String s, Collection<String> hosts) {
        URI u = link(s);
        return u != null && hosts.contains(u.getHost().toLowerCase(Locale.ROOT)) ? u : null;
    }

    // ------------------------------------------------------------ what its page is served with

    /** No wss: anywhere: the page itself refuses WebSocket, which WebViewClient never sees. eval and
     *  onclick="" are for the modules; a script in the page's text isn't, because the same word would allow
     *  javascript: links, and with them a new document without bridge.js. */
    static String csp(Collection<String> hosts) {
        StringBuilder b = new StringBuilder();
        for (String x : hosts) if (publicName(x)) b.append(" https://").append(x);
        String h = b.toString();
        return "default-src 'none'; script-src 'self' 'unsafe-eval'" + h + "; script-src-elem 'self'" + h + "; script-src-attr 'unsafe-inline'; style-src 'self' 'unsafe-inline'" + h
                + "; img-src 'self' data: blob:" + h + "; font-src 'self' data:" + h + "; media-src 'self' data: blob:" + h
                + "; connect-src 'self'" + h + "; frame-src 'none'; child-src 'none'; worker-src 'none'; object-src 'none'"
                + "; form-action 'none'; base-uri 'none'; frame-ancestors 'none'; upgrade-insecure-requests";
    }

    static Map<String, String> headers(Collection<String> hosts) {
        Map<String, String> m = new LinkedHashMap<>();
        m.put("Content-Security-Policy", csp(hosts));
        m.put("X-Content-Type-Options", "nosniff");
        m.put("Cache-Control", "no-store");
        m.put("Referrer-Policy", "no-referrer");
        m.put("X-DNS-Prefetch-Control", "off");
        m.put("Cross-Origin-Resource-Policy", "same-origin");
        m.put("Permissions-Policy", "camera=(), microphone=(), geolocation=(), clipboard-read=(), usb=(), bluetooth=(), midi=(),"
                + " display-capture=(), accelerometer=(), gyroscope=(), magnetometer=(), payment=(), serial=(), hid=()");
        return m;
    }

    static String mime(String name) {
        switch (name.substring(name.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT)) {
            case "html": case "htm": return "text/html";
            case "js": case "mjs": return "text/javascript";
            case "css": return "text/css";
            case "json": return "application/json";
            case "svg": return "image/svg+xml";
            case "png": return "image/png";
            case "jpg": case "jpeg": return "image/jpeg";
            case "gif": return "image/gif";
            case "webp": return "image/webp";
            case "woff": return "font/woff";
            case "woff2": return "font/woff2";
            case "ttf": return "font/ttf";
            case "mp3": return "audio/mpeg";
            case "ogg": return "audio/ogg";
            case "wav": return "audio/wav";
            case "mp4": return "video/mp4";
            case "webm": return "video/webm";
            case "txt": case "njk": case "md": return "text/plain";
            default: return "application/octet-stream";
        }
    }

    /** The runtime's and the vendor files that come with Flingport; null when there is no such file. */
    interface Runtime { byte[] file(String name); }

    /** What a widget's site has: its page, the runtime, its own module. The path as in the URL, decoded once. */
    static byte[] site(String path, WidgetPackage p, Runtime runtime) {
        if (path == null || path.indexOf('\\') >= 0 || path.indexOf(0) >= 0) return null;
        path = path.replaceAll("/+", "/");                             // nunjucks asks for modules/weather//current.njk
        for (String part : path.substring(path.startsWith("/") ? 1 : 0).split("/", -1))
            if (part.isEmpty() || part.equals(".") || part.equals("..")) return null;
        if (path.equals("/index.html")) { byte[] b = runtime.file("index.html"); return b == null ? null : inject(b); }
        if (path.equals(BRIDGE)) return runtime.file("bridge.js");
        if (path.startsWith("/runtime/") || path.startsWith("/vendor/")) return runtime.file(path.substring(1));
        String own = "/modules/" + p.name + "/";
        return path.startsWith(own) ? p.file(path.substring(own.length())) : null;
    }

    /** The page's own background (assets/mm/runtime/flingport.js, DARK and LIGHT): its card has the same. */
    static final int PAGE_DARK = 0xFF1D1C20, PAGE_LIGHT = 0xFFF7F5FA;

    static final String READY = "/.flingport/ready";

    /** The first script of the page (assets/mm-bridge/bridge.js): no module code runs before it. */
    static final String BRIDGE = "/.flingport/bridge.js";

    private static final Pattern DOCTYPE = Pattern.compile("^(?:\u00ef\u00bb\u00bf)?\\s*<!doctype[^>]*>", Pattern.CASE_INSENSITIVE);

    private static final Pattern STYLE = Pattern.compile("<link rel=\"stylesheet\" href=\"([A-Za-z0-9_./-]+)\">");

    private static byte[] inject(byte[] html) {
        String s = new String(html, StandardCharsets.ISO_8859_1);
        Matcher m = DOCTYPE.matcher(s);
        int at = m.find() ? m.end() : 0;
        s = STYLE.matcher(s).replaceAll("<style>@import \"$1\";</style>");   // no <link> for a module to copy: see bridge.js
        return (s.substring(0, at) + "<script src=\"" + BRIDGE + "\"></script>" + s.substring(at)).getBytes(StandardCharsets.ISO_8859_1);
    }

    // ------------------------------------------------------------ texts

    /** One line, no control or direction characters: names from a widget go into Flingport's own dialogs. */
    static String plain(String s, int max) {
        String t = s.replaceAll("[\\p{Cntrl}\\p{Cf}\\p{Zl}\\p{Zp}\\s]+", " ").trim();
        return t.codePointCount(0, t.length()) > max ? t.substring(0, t.offsetByCodePoints(0, max)) : t;
    }

    // [-:], not [:-]: Android's regex takes "[:" for a class name
    private static final String MAC = "(?:[0-9A-Fa-f]{2}[-:]){5}[0-9A-Fa-f]{2}";
    private static final Pattern ADDRESS = Pattern.compile(
            "(?<![\\w.])(?:\\d{1,3}\\.){3}\\d{1,3}(?!\\w|\\.\\d)"                                   // IPv4
            + "|(?<![0-9A-Za-z:])" + MAC + "(?![0-9A-Za-z:])"
            + "|(?<![0-9A-Za-z:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,8}(?![0-9A-Za-z:])"       // IPv6, see six()
            + "|(?i:\\b(?:[\\w-]+\\.)+(?:local|lan|ts\\.net)\\b)");

    private static boolean six(String t) {                    // "12:34:56" is a time, "C::B" a title
        String[] g = t.split(":", -1);
        int full = 0, longest = 0;
        for (String x : g) { if (!x.isEmpty()) full++; longest = Math.max(longest, x.length()); }
        return t.contains("::") ? full >= 3 || longest >= 3 : full == 8;
    }

    /** The text without network addresses and local host names. */
    static String scrub(String s) {
        if (s == null) return null;
        Matcher m = ADDRESS.matcher(s);
        StringBuffer b = new StringBuffer();
        while (m.find()) {
            String t = m.group();
            boolean keep = t.indexOf(':') >= 0 && !t.matches(MAC) && !six(t);
            m.appendReplacement(b, Matcher.quoteReplacement(keep ? t : "…"));
        }
        m.appendTail(b);
        return b.toString();
    }

    /** The same for everything in a value that goes to a widget; what JSON can't hold becomes null. */
    static Object scrubAll(Object o) {
        if (o instanceof String) return scrub((String) o);
        if (o instanceof Map) {
            Map<String, Object> out = new LinkedHashMap<>();
            for (Map.Entry<?, ?> e : ((Map<?, ?>) o).entrySet()) out.put(scrub(String.valueOf(e.getKey())), scrubAll(e.getValue()));
            return out;
        }
        if (o instanceof Collection) {
            java.util.List<Object> out = new java.util.ArrayList<>();
            for (Object x : (Collection<?>) o) out.add(scrubAll(x));
            return out;
        }
        if (o instanceof Number) { double d = ((Number) o).doubleValue(); return Double.isNaN(d) || Double.isInfinite(d) ? null : o; }
        return o;
    }

    // ------------------------------------------------------------ keys, rates

    private static final Map<String, Integer> KEYS = new HashMap<>();

    static {
        Object[] k = {"UP", 19, "DOWN", 20, "LEFT", 21, "RIGHT", 22, "OK", 23, "ENTER", 66, "BACK", 4, "HOME", 3, "MENU", 82, "SEARCH", 84,
                "PLAY_PAUSE", 85, "PLAY", 126, "PAUSE", 127, "STOP", 86, "NEXT", 87, "PREV", 88, "PREVIOUS", 88, "REWIND", 89,
                "FFWD", 90, "FAST_FORWARD", 90, "VOL_UP", 24, "VOLUME_UP", 24, "VOL_DOWN", 25, "VOLUME_DOWN", 25, "MUTE", 164,
                "CH_UP", 166, "CHANNEL_UP", 166, "CH_DOWN", 167, "CHANNEL_DOWN", 167, "INFO", 165, "GUIDE", 172, "CAPTIONS", 175,
                "AUDIO", 222, "INPUT", 178, "RED", 183, "GREEN", 184, "YELLOW", 185, "BLUE", 186, "POWER", 26, "SLEEP", 223, "WAKEUP", 224};
        for (int i = 0; i < k.length; i += 2) KEYS.put((String) k[i], (Integer) k[i + 1]);
        for (int d = 0; d < 10; d++) KEYS.put(String.valueOf(d), 7 + d);
    }

    /** The key code of a remote key's name, else -1: names only, never a number from the widget. */
    static int keyCode(Object name) {
        Integer c = name instanceof String ? KEYS.get(name) : null;
        return c == null ? -1 : c;
    }

    /** At most n in any `ms` milliseconds. */
    static final class Limit {
        private final long[] at;
        private final long ms;
        private int i;

        Limit(int n, long ms) { at = new long[n]; this.ms = ms; java.util.Arrays.fill(at, Long.MIN_VALUE / 2); }

        synchronized boolean take(long now) {
            if (now - at[i] < ms) return false;
            at[i] = now;
            i = (i + 1) % at.length;
            return true;
        }
    }
}
