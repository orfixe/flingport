// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.os.SystemClock;
import android.util.Base64;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URLEncoder;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.KeyPairGenerator;
import java.security.PrivateKey;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAPublicKeySpec;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Cipher;

/** Minimal ADB-over-TCP client (port 5555): RSA auth + one shell command.
 *  Used to read what the TV is really playing (`dumpsys media_session`); AdbLink keeps a
 *  connection open with several streams for LIVE. */
final class Adb {
    static final int CNXN = 0x4e584e43, AUTH = 0x48545541, OPEN = 0x4e45504f,
            OKAY = 0x59414b4f, CLSE = 0x45534c43, WRTE = 0x45545257, STLS = 0x534c5453;
    private static final int STLS_VERSION = 0x01000000;
    private static final int VERSION = 0x01000001, MAX_PAYLOAD = 256 * 1024;
    private static final byte[] SHA1_PREFIX = {0x30, 0x21, 0x30, 0x09, 0x06, 0x05, 0x2b, 0x0e, 0x03, 0x02, 0x1a,
            0x05, 0x00, 0x04, 0x14};

    /** "ok" | "unauthorized" (accept the prompt on the TV) | "closed" (ADB off) | error text */
    static volatile String lastState = "?";
    /** The TV lastState is about; null (no screen open): whichever answered last. */
    private static String chosen;

    /** Another TV is chosen: nothing is known about it yet, and a late answer of the last one isn't its. */
    static synchronized void choose(String host) {
        if (java.util.Objects.equals(chosen, host)) return;       // the screen was only built again
        chosen = host;
        lastState = "?";
    }

    private static synchronized void state(String host, String st) { if (chosen == null || chosen.equals(host)) lastState = st; }

    /** The person left the TV that was being asked "Allow debugging?": the next one isn't asked for
     *  it, and doesn't wait for the answer. */
    void dropAsk() {
        askNow = false;
        Socket w = waiting;
        if (w != null) try { w.close(); } catch (IOException ignored) {}
    }

    private final Context ctx;
    /** One ADB key: the phone's own comes first; the ones behind it (replaced by an import) are known to some TVs. */
    private static final class Key { PrivateKey priv; RSAPublicKey pub; }
    private List<Key> keys;
    private int keysEpoch;
    private static final Map<String, String[]> lookups = new java.util.concurrent.ConcurrentHashMap<>();   // title → {videoId, duration}

    Adb(Context ctx) { this.ctx = ctx; Lan.init(ctx); }

    // ------------------------------------------------------------ keys

    /** From KeyVault; the first use ever makes one. Throws (KeyVault.Unavailable) when the kept ones
     *  can't be opened: never a new one over them. */
    private synchronized List<Key> keys() throws Exception {
        int now = KeyVault.epoch;                                  // Settings made a new key, an import: read again
        if (keys != null && keysEpoch == now) return keys;
        List<byte[]> kept;
        synchronized (Adb.class) {                                 // several screens, one new key
            kept = KeyVault.need(ctx, b -> new ArrayList<>(b.adb));
            if (kept.isEmpty()) {
                KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
                g.initialize(2048);
                kept.add(g.generateKeyPair().getPrivate().getEncoded());
                byte[] made = kept.get(0);
                KeyVault.edit(ctx, b -> b.adb.add(made));
                now = KeyVault.epoch;
            }
        }
        KeyFactory f = KeyFactory.getInstance("RSA");
        List<Key> out = new ArrayList<>();
        for (byte[] b : kept) {
            Key k = new Key();
            k.priv = f.generatePrivate(new PKCS8EncodedKeySpec(b));
            RSAPrivateCrtKey r = (RSAPrivateCrtKey) k.priv;
            k.pub = (RSAPublicKey) f.generatePublic(new RSAPublicKeySpec(r.getModulus(), r.getPublicExponent()));
            out.add(k);
        }
        keysEpoch = now;
        return keys = out;
    }

    /** Settings → Keys: forget this phone's ADB key; the next connection makes a new one and the
     *  TV asks "Allow debugging?" again (or Wireless debugging needs its code again). */
    static void resetKey(Context ctx) throws IOException {
        KeyVault.edit(ctx, b -> b.adb.clear());
        KeyVault.dropOldFiles(ctx, "adbkey", "adbkey.pub.der");
        lastState = "?";
    }

    /** Pairs with the TV's "Pair device with pairing code" window (Wireless debugging). */
    void pair(String host, int port, String code) throws Exception {
        Key k = keys().get(0);
        AdbPair.pair(AdbPair.tls(k.priv, k.pub), host, port, code, androidPubKey(k.pub));
        noPubkeyUntil.remove(host);
        lastState = "?";
    }

    /** Android's mincrypt RSAPublicKey struct, base64 + " name". */
    private static byte[] androidPubKey(RSAPublicKey pub) {
        BigInteger n = pub.getModulus(), r32 = BigInteger.ONE.shiftLeft(32);
        int words = 64;
        BigInteger n0inv = n.mod(r32).modInverse(r32).negate().mod(r32);
        BigInteger rr = BigInteger.ONE.shiftLeft(words * 32).pow(2).mod(n);
        ByteBuffer b = ByteBuffer.allocate(4 + 4 + words * 4 * 2 + 4).order(ByteOrder.LITTLE_ENDIAN);
        b.putInt(words);
        b.putInt(n0inv.intValue());
        for (int i = 0; i < words; i++) b.putInt(n.shiftRight(32 * i).mod(r32).intValue());
        for (int i = 0; i < words; i++) b.putInt(rr.shiftRight(32 * i).mod(r32).intValue());
        b.putInt(pub.getPublicExponent().intValue());
        String s = Base64.encodeToString(b.array(), Base64.NO_WRAP) + " fling@android\0";
        return s.getBytes(StandardCharsets.UTF_8);
    }

    // ------------------------------------------------------------ wire

    static void send(OutputStream o, int cmd, int a0, int a1, byte[] data) throws IOException {
        if (data == null) data = new byte[0];
        int sum = 0;
        for (byte x : data) sum += x & 0xFF;
        ByteBuffer h = ByteBuffer.allocate(24).order(ByteOrder.LITTLE_ENDIAN);
        h.putInt(cmd).putInt(a0).putInt(a1).putInt(data.length).putInt(sum).putInt(~cmd);
        o.write(h.array());
        o.write(data);
        o.flush();
    }

    static final class Msg { int cmd, a0, a1; byte[] data; }

    /** Until the TV has let this phone in; one command with its answer. (Not final: the check's are shorter.) */
    static long helloMs = 20_000, shellMs = 60_000;
    private static final int MAX_OUTPUT = 32 << 20;                 // a 4K screenshot fits

    private static Msg read(DataInputStream in, Limit all) throws IOException {
        try { return read(in); } catch (IOException e) { throw all.why(e); }
    }

    static Msg read(DataInputStream in) throws IOException {
        byte[] h = new byte[24];
        in.readFully(h);
        ByteBuffer b = ByteBuffer.wrap(h).order(ByteOrder.LITTLE_ENDIAN);
        Msg m = new Msg();
        m.cmd = b.getInt(); m.a0 = b.getInt(); m.a1 = b.getInt();
        int len = b.getInt();
        if (len < 0 || len > MAX_PAYLOAD * 4) throw new IOException("bad adb length");
        m.data = new byte[len];
        in.readFully(m.data);
        return m;
    }

    /** Host → until-elapsedRealtime: do not send AUTH pubkey again (that re-prompts the TV). */
    private final Map<String, Long> noPubkeyUntil = new java.util.concurrent.ConcurrentHashMap<>();
    /** The person asked (First steps → Check): show "Allow debugging?" now and wait for them longer. */
    private volatile boolean askNow;
    void promptNow(String host) {
        if (host != null) noPubkeyUntil.remove(host);
        askNow = true;
        Socket w = waiting;                                  // an earlier ask still waits for the TV: drop it
        if (w != null) try { w.close(); } catch (IOException ignored) {}
    }
    /** The connection waiting for "Allow debugging?" to be answered on the TV. */
    private volatile Socket waiting;

    /** Runs one shell command; returns its output. Throws with a readable state on failure. */
    synchronized String shell(String host, String command) throws Exception {
        return new String(shellBytes(host, command), StandardCharsets.UTF_8);
    }

    /** True inside shellQuiet: this connection never offers the key ("Allow debugging?"). */
    private boolean quiet;

    /** Same, to a device that hasn't been chosen (is this our TV at a new address?): only a key it
     *  already allowed is used, so no other device on the network ever shows "Allow debugging?". */
    synchronized String shellQuiet(String host, String command) throws Exception {
        quiet = true;
        try { return shell(host, command); } finally { quiet = false; }
    }

    /** An authenticated ADB transport: what CNXN returned, ready for OPEN. */
    static final class Session {
        final Socket sock; final DataInputStream in; final OutputStream out;
        final int maxData;   // the TV's largest payload per WRTE
        Session(Socket sock, DataInputStream in, OutputStream out, int maxData) {
            this.sock = sock; this.in = in; this.out = out; this.maxData = maxData;
        }
    }

    /** Connects to adbd on host:5555 and authenticates with this phone's key (the TV shows
     *  "Allow debugging?" the first time). The caller owns the socket. */
    Session connect(String host) throws Exception { return connect(host, 5555); }

    /** Same, on another adbd port (wireless debugging, a Tailscale port map). */
    synchronized Session connect(String host, int port) throws Exception {
        if (host != null && host.indexOf(':') >= 0) {
            state(host, "closed");
            throw new IOException("IPv6 ADB is not used");
        }
        // The TV's "Allow debugging?" only when the person asked for it (Check, LIVE): a prompt
        // nobody answers leaves some TVs' adbd waiting forever, and then no prompt ever shows again.
        boolean allowPubkey = askNow && !this.quiet;          // shellQuiet: never
        Long quiet = noPubkeyUntil.get(host);
        if (quiet != null) {
            if (SystemClock.elapsedRealtime() < quiet) allowPubkey = false;
            else noPubkeyUntil.remove(host);
        }
        List<Key> ks = keys();
        for (int i = 0; ; i++) {
            try { return connect(host, port, ks, i, allowPubkey); }
            catch (Unpaired e) { if (i + 1 >= ks.size()) throw e; }   // Wireless debugging takes one key per connection
        }
    }

    /** Wireless debugging: the TV doesn't know the key offered. */
    private static final class Unpaired extends IOException {
        Unpaired() { super(L.t("ТВ просит код сопряжения.")); }
    }

    private Session connect(String host, int port, List<Key> ks, int tlsKey, boolean allowPubkey) throws Exception {
        Socket s = Lan.socket(host);
        boolean ok = false, asking = false;
        Limit all = null;
        try {
            try {
                // Numeric IPv4 host → IPv4 socket; never open an IPv6 path here
                try {
                    s.connect(new InetSocketAddress(java.net.InetAddress.getByName(host), port), 2500);
                } catch (java.net.SocketTimeoutException lost) {     // a weak Wi‑Fi loses a packet: once more before "closed"
                    try { s.close(); } catch (IOException ignored) {}
                    s = Lan.socket(host);
                    s.connect(new InetSocketAddress(java.net.InetAddress.getByName(host), port), 2500);
                }
            } catch (IOException e) {
                // 5555 closed: Wireless debugging (Android 11+) listens on its own port, found over mDNS
                int tlsPort = port == 5555 ? AdbPair.connectPort(ctx, host) : 0;
                boolean alt = false;
                if (tlsPort > 0) {
                    try { s.close(); } catch (IOException ignored) {}
                    s = Lan.socket(host);
                    try {
                        s.connect(new InetSocketAddress(java.net.InetAddress.getByName(host), tlsPort), 2500);
                        port = tlsPort;
                        alt = true;
                    } catch (IOException ignored) {}
                }
                if (!alt) {
                    state(host, "closed");
                    throw new IOException(L.t("Нужен ADB: «Отладка по сети» на ТВ"));
                }
            }
            s.setTcpNoDelay(true);   // keys and touches must not wait for Nagle
            Lan.watch(s);
            s.setSoTimeout(8000);
            all = new Limit(s, helloMs);
            DataInputStream in = new DataInputStream(new java.io.BufferedInputStream(s.getInputStream(), 64 * 1024));
            OutputStream o = s.getOutputStream();
            send(o, CNXN, VERSION, MAX_PAYLOAD, "host::fling\0".getBytes(StandardCharsets.UTF_8));
            int sigs = 0;
            boolean sentKey = false, tls = false;
            Msg m;
            while (true) {
                try { m = read(in, all); } catch (java.net.SocketTimeoutException e) {
                    if (!sentKey) throw new IOException(L.t("ТВ не отвечает."));   // slow, not a refusal: the state stays
                    state(host, "unauthorized");
                    noPubkeyUntil.put(host, SystemClock.elapsedRealtime() + 300_000L);
                    throw new IOException(L.t("Подтвердите на ТВ «Разрешить отладку» и повторите"));
                } catch (javax.net.ssl.SSLException e) {              // TLS 1.3 says no to a key only here
                    if (!tls) throw e;
                    state(host, "unpaired");
                    throw new Unpaired();
                }
                if (m.cmd == CNXN) break;
                if (m.cmd == STLS && !tls) {                                 // paired (Wireless debugging): TLS with our key
                    send(o, STLS, STLS_VERSION, 0, null);
                    javax.net.ssl.SSLSocket t;
                    try { t = AdbPair.wrap(AdbPair.tls(ks.get(tlsKey).priv, ks.get(tlsKey).pub), s, host, port); }
                    catch (java.net.SocketTimeoutException e) { throw e; }   // slow, not a refusal: the state stays
                    catch (IOException e) {                           // the TV doesn't know this key: pair first
                        if (all.over()) throw all.why(e);
                        state(host, "unpaired");
                        throw new Unpaired();
                    }
                    tls = true;
                    s = t;
                    in = new DataInputStream(new java.io.BufferedInputStream(t.getInputStream(), 64 * 1024));
                    o = t.getOutputStream();
                    continue;
                }
                if (m.cmd != AUTH || m.a0 != 1) throw new IOException("unexpected adb reply");
                if (sigs < ks.size()) {                             // each refused signature brings a new token
                    Cipher c = Cipher.getInstance("RSA/ECB/PKCS1Padding");
                    c.init(Cipher.ENCRYPT_MODE, ks.get(sigs++).priv);
                    byte[] payload = new byte[SHA1_PREFIX.length + m.data.length];
                    System.arraycopy(SHA1_PREFIX, 0, payload, 0, SHA1_PREFIX.length);
                    System.arraycopy(m.data, 0, payload, SHA1_PREFIX.length, m.data.length);
                    send(o, AUTH, 2, 0, c.doFinal(payload));
                } else if (!sentKey && allowPubkey) {
                    // Public key → TV "Allow debugging?" dialog. Only once per quiet window.
                    send(o, AUTH, 3, 0, androidPubKey(ks.get(0).pub));
                    sentKey = true;
                    state(host, "asking"); asking = true;                    // the TV now shows "Allow debugging?"
                    waiting = s;
                    s.setSoTimeout(askNow ? 90000 : 30000);
                    all.more(askNow ? 95_000 : 35_000);
                    askNow = false;
                } else {
                    state(host, "unauthorized");
                    noPubkeyUntil.put(host, SystemClock.elapsedRealtime() + 300_000L);
                    throw new IOException(L.t("Подтвердите на ТВ «Разрешить отладку» и повторите"));
                }
            }
            waiting = null;
            noPubkeyUntil.remove(host);
            s.setSoTimeout(8000);
            state(host, "ok");
            ok = true;
            return new Session(s, in, o, Math.max(4096, Math.min(m.a1, MAX_PAYLOAD)));
        } finally {
            if (all != null) all.close();
            waiting = null;
            if (!ok && asking && "asking".equals(lastState)) state(host, "unauthorized");   // dropped or refused
            if (!ok) try { s.close(); } catch (IOException ignored) {}
        }
    }

    /** Raw shell output (binary-safe, e.g. `screencap -p`). */
    synchronized byte[] shellBytes(String host, String command) throws Exception {
        Session ss = connect(host);
        try (Socket s = ss.sock; Limit all = new Limit(s, shellMs)) {
            DataInputStream in = ss.in;
            OutputStream o = ss.out;
            int local = 1;
            // "exec:" is raw (no PTY newline mangling) — needed for binary output like PNGs
            String service = command.startsWith("exec:") ? command : "shell:" + command;
            send(o, OPEN, local, 0, (service + "\0").getBytes(StandardCharsets.UTF_8));
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            int remote = 0;
            while (true) {
                Msg m = read(in, all);
                if (m.cmd == OKAY) { remote = m.a0; continue; }
                if (m.cmd == WRTE) {
                    if (out.size() + m.data.length > MAX_OUTPUT) throw new IOException("the TV's answer is too long");
                    out.write(m.data, 0, m.data.length);
                    send(o, OKAY, local, m.a0, null);
                    continue;
                }
                if (m.cmd == CLSE) { send(o, CLSE, local, remote, null); break; }
            }
            return out.toByteArray();
        }
    }

    // ------------------------------------------------------------ now playing

    /** "state=3, position=…" on older Android, "state=PLAYING(3), position=…" on newer (Google TV). */
    private static final Pattern STATE = Pattern.compile("state=(?:[A-Z_]+\\()?(\\d+)\\)?, position=(-?\\d+).*?speed=([\\d.]+), updated=(\\d+)");

    /** The shell command whose output nowPlayingFrom reads. */
    static final String NOW_PLAYING = "dumpsys media_session; echo __UP__; cat /proc/uptime";

    private static final AppClocks CLOCKS = new AppClocks();

    Cast.Status nowPlayingFrom(String host, String raw) throws Exception {
        int cut = raw.indexOf("__UP__");
        if (cut < 0) throw new IOException("no output");
        double uptimeMs = Double.parseDouble(raw.substring(cut + 6).trim().split("\\s+")[0]) * 1000;
        List<Map<String, Object>> sessions = new ArrayList<>();
        Map<String, Object> cur = null;
        for (String line : raw.substring(0, cut).split("\n")) {
            String l = line.trim();
            if (l.startsWith("package=")) { cur = new HashMap<>(); cur.put("pkg", l.substring(8)); sessions.add(cur); }
            else if (cur == null) continue;
            else if (l.startsWith("state=PlaybackState")) {
                Matcher m = STATE.matcher(l);
                if (m.find()) {
                    cur.put("st", Integer.parseInt(m.group(1)));
                    cur.put("pos", Long.parseLong(m.group(2)));
                    cur.put("speed", Double.parseDouble(m.group(3)));
                    cur.put("upd", Long.parseLong(m.group(4)));
                }
            } else if (l.startsWith("metadata:") && l.contains("description=")) {
                String[] p = l.substring(l.indexOf("description=") + 12).split(",");
                if (p.length >= 3) {
                    StringBuilder t = new StringBuilder();
                    for (int i = 0; i < p.length - 2; i++) { if (i > 0) t.append(","); t.append(p[i]); }
                    cur.put("title", t.toString().trim());
                    String a = p[p.length - 2].trim();
                    if (!a.equals("null")) cur.put("artist", a);
                } else cur.put("title", p[0].trim());
            }
        }
        return nowPlayingOf(host, sessions, uptimeMs);
    }

    /** sessions: pkg, st (PlaybackState), pos, speed, upd (ms), title, artist and, from Fling Agent, dur (ms). */
    Cast.Status nowPlayingOf(String host, List<Map<String, Object>> sessions, double uptimeMs) {
        Map<String, Object> best = null;
        int bestRank = 99;
        for (Map<String, Object> x : sessions) {
            Object st = x.get("st"), title = x.get("title");
            if (st == null || title == null || "null".equals(title)) continue;
            int rank = (int) st == 3 ? 0 : (int) st == 6 ? 1 : (int) st == 2 ? 2 : 99;
            if ("com.google.android.apps.mediashell".equals(x.get("pkg"))) rank += 3;   // Cast's stale session last
            if (rank < bestRank) { bestRank = rank; best = x; }
        }
        Cast.Status s = new Cast.Status();
        if (best == null || bestRank >= 99) { s.state = "IDLE"; return s; }
        int st = (int) best.get("st");
        s.state = st == 3 ? "PLAYING" : st == 6 ? "BUFFERING" : "PAUSED";
        long seen = SystemClock.elapsedRealtime();                     // before the lookup, which can take seconds
        s.title = (String) best.get("title");
        s.appId = (String) best.get("pkg");
        String artist = (String) best.get("artist");
        s.subtitle = artist;
        String[] look = lookup(s.title, artist);
        if (look != null) {
            s.contentId = look[0];
            s.imageUrl = "https://img.youtube.com/vi/" + look[0] + "/hqdefault.jpg";
            if (look[1] != null) s.duration = Double.parseDouble(look[1]);
        }
        if (best.get("dur") != null) s.duration = (long) best.get("dur") / 1000.0;   // the app's own word
        double pos = CLOCKS.position(host, s.appId, (long) best.get("pos"), (long) best.get("upd"), (double) best.get("speed"),
                uptimeMs, s.duration * 1000, st == 3, seen);
        s.noTime = Double.isNaN(pos);
        s.elapsed = s.noTime ? 0 : pos / 1000;
        s.updatedAt = seen;
        return s;
    }

    private static final Pattern VID = Pattern.compile("\"videoRenderer\":\\{\"videoId\":\"([\\w-]{11})\"");
    private static final Pattern LEN = Pattern.compile("\"simpleText\":\"(\\d+(?::\\d+)+)\"");

    /** First YouTube search hit for artwork + duration (cached). */
    static String[] lookup(String title, String artist) {
        String key = title + "|" + artist;
        String[] hit = lookups.get(key);
        if (hit != null) return hit.length == 0 ? null : hit;
        String[] res = null;
        try {
            String q = URLEncoder.encode(title + (artist != null ? " " + artist : ""), "UTF-8");
            java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                    new java.net.URL("https://www.youtube.com/results?search_query=" + q).openConnection();
            c.setConnectTimeout(5000); c.setReadTimeout(6000);
            c.setRequestProperty("User-Agent", UserAgent.VALUE);
            c.setRequestProperty("Accept-Language", "en");
            String html = new String(Cast.readAll(c.getInputStream()), StandardCharsets.UTF_8);
            Matcher m = VID.matcher(html);
            if (m.find()) {
                String dur = null;
                Matcher d = LEN.matcher(html.substring(m.start(), Math.min(html.length(), m.start() + 6000)));
                if (d.find()) {
                    int sec = 0;
                    for (String part : d.group(1).split(":")) sec = sec * 60 + Integer.parseInt(part);
                    dur = String.valueOf(sec);
                }
                res = new String[]{m.group(1), dur};
            }
        } catch (Exception ignored) {}
        lookups.put(key, res == null ? new String[0] : res);
        return res;
    }
}
