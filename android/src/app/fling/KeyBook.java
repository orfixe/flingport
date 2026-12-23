// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/** What FlingPort keeps to be let in by TVs, and whose it is: this phone's ADB key(s) and remote
 *  certificate, and one record per TV (Tv) with what that TV accepts.
 *
 *  A TV is known by what doesn't change (ids): the Cast id, the MAC, LG's UPnP id, a serial number.
 *  Its address is only a fallback: a TV at a new address keeps its record, and another TV at an old
 *  address never gets the old one's secrets once the ids are known to differ (observe, at).
 *  Those ids are the device's own word: they find the record, they don't open it. A Samsung token or an
 *  LG key is sent only to the address where the TV last took it (home, sendable); anywhere else the TV
 *  asks on its screen again. The certificates can't tell: sets of one make share theirs.
 *  Plain Java: KeyVault keeps it in a file, test/KeysCheck.java checks the rules. */
final class KeyBook {
    /** The certificate and key an Android TV knows a remote by. */
    static final class Atv {
        final byte[] cert, key;
        final boolean paired;
        Atv(byte[] cert, byte[] key, boolean paired) { this.cert = cert; this.key = key; this.paired = paired; }
        boolean same(Atv o) { return o != null && Arrays.equals(cert, o.cert); }
        Atv paired(boolean p) { return new Atv(cert, key, p); }
    }

    static final class Tv {
        final Map<String, String> ids = new LinkedHashMap<>();     // kind → value (norm)
        final List<String> ips = new ArrayList<>();                // the newest first
        /** Its certificate pins (port → SHA-256) while it is at no address (Tls keeps them by address). */
        final Map<String, String> pins = new LinkedHashMap<>();
        String name = "", samsung = "", lg = "";
        /** "samsung" / "lg" → the addresses its key may be sent to: one at home, one in the tailnet. */
        final Map<String, List<String>> home = new HashMap<>();
        String key(String kind) { return kind.equals("samsung") ? samsung : lg; }
        Atv atv;
        /** "Forget": no secrets here, and this phone's own certificate isn't tried on it by itself. */
        boolean forgot;
        boolean empty() { return atv == null && samsung.isEmpty() && lg.isEmpty(); }
        String ip() { return ips.isEmpty() ? "" : ips.get(0); }
    }

    /** "mac2" (a second network card) and "uuid" (UPnP, LG) are this app's own: the others skip them. */
    private static final String[] IDS = {"mac", "cast", "mdns", "serial", "mac2", "uuid"};
    private static final String[] KEYS = {"samsung", "lg"};
    private static final String[] NAMES = {"cast", "mdns", "serial", "uuid"};   // all but the MACs

    final List<byte[]> adb = new ArrayList<>();                    // PKCS#8; the first is the phone's, the rest still open TVs
    Atv own;                                                       // this phone's remote certificate
    final List<Tv> tvs = new ArrayList<>();
    final Map<String, String> yt = new LinkedHashMap<>();          // YouTube's TV code: screen, token, name
    /** Address → what answered there in this run. */
    private final Map<String, Map<String, String>> seen = new HashMap<>();
    private final Map<String, String> seenName = new HashMap<>();

    // ------------------------------------------------------------ who is who

    static String norm(String kind, String v) {
        if (v == null) return "";
        v = v.trim();
        if (v.length() > 200) v = v.substring(0, 200);
        String l = v.toLowerCase(Locale.ROOT);
        switch (kind) {
            case "mac": case "mac2": {
                String h = l.replaceAll("[^0-9a-f]", "");
                if (h.length() != 12 || h.equals("000000000000") || h.equals("ffffffffffff")) return "";
                return h.replaceAll("(..)(?!$)", "$1:");
            }
            case "cast": {                                          // a UUID: with dashes on a PC, without in mDNS
                String h = l.replace("-", "");
                return h.matches("[0-9a-f]{32}") ? h : v;
            }
            case "mdns": return l.replaceAll("\\.$", "");
            case "uuid": return l;
            default: return v;
        }
    }

    private static Map<String, String> norm(Map<?, ?> raw) {
        Map<String, String> out = new LinkedHashMap<>();
        for (String k : IDS) {
            Object o = raw.get(k);
            String v = o instanceof String ? norm(k, (String) o) : "";
            if (!v.isEmpty()) out.put(k, v);
        }
        return out;
    }

    private static Set<String> macs(Map<String, String> ids) {
        Set<String> s = new HashSet<>();
        for (String k : new String[]{"mac", "mac2"}) if (ids.containsKey(k)) s.add(ids.get(k));
        return s;
    }

    /** Some id is the same: the same TV, whatever else changed (a reset gives a new Cast id). */
    static boolean same(Map<String, String> a, Map<String, String> b) {
        if (!Collections.disjoint(macs(a), macs(b))) return true;
        for (String k : NAMES) if (a.containsKey(k) && a.get(k).equals(b.get(k))) return true;
        return false;
    }

    /** Known to be two TVs: the same kind of id on both, and none equal. */
    static boolean differ(Map<String, String> a, Map<String, String> b) {
        if (same(a, b)) return false;
        if (!macs(a).isEmpty() && !macs(b).isEmpty()) return true;
        for (String k : NAMES) if (a.containsKey(k) && b.containsKey(k)) return true;
        return false;
    }

    private Tv find(Map<String, String> ids, String ip) {
        for (Tv t : tvs) if (same(t.ids, ids)) return t;
        for (Tv t : tvs) if (!ip.isEmpty() && t.ips.contains(ip) && !differ(t.ids, ids)) return t;
        return null;
    }

    /** The record of the TV at this address, or null. */
    Tv at(String host) {
        if (host == null || host.isEmpty()) return null;
        Map<String, String> now = seen.get(host);
        return find(now == null ? Collections.emptyMap() : now, host);
    }

    /** The same, made when there is none: something is about to be kept in it. */
    Tv make(String host) {
        Tv t = at(host);
        if (t == null) {
            t = new Tv();
            if (seen.containsKey(host)) t.ids.putAll(seen.get(host));
            t.name = seenName.getOrDefault(host, "");
            t.ips.add(host);
            tvs.add(t);
        }
        t.forgot = false;
        return t;
    }

    /** The key ("samsung" | "lg") that may be sent to this address, or "". */
    String sendable(String kind, String host) {
        Tv t = at(host);
        return t != null && t.home.getOrDefault(kind, Collections.emptyList()).contains(host) ? t.key(kind) : "";
    }

    /** This TV was allowed once, here or at another address (as it calls itself). */
    boolean knows(String kind, String host) {
        Tv t = at(host);
        return t != null && !t.key(kind).isEmpty();
    }

    /** The TV at this address let us in and gave this key. */
    void letIn(String kind, String host, String key) {
        Tv t = make(host);
        if (kind.equals("samsung")) t.samsung = key; else t.lg = key;
        List<String> l = new ArrayList<>(Collections.singletonList(host));
        for (String x : t.home.getOrDefault(kind, Collections.emptyList())) if (tailnet(x) != tailnet(host)) l.add(x);
        t.home.put(kind, l);
    }

    /** This address shows another certificate than the TV did: its keys don't go there any more. */
    void doubt(String host) {
        Tv t = at(host);
        if (t != null) for (List<String> l : t.home.values()) l.remove(host);
    }

    /** Tailscale proves by itself who is there, so an address in it isn't given up for one at home. */
    private static boolean tailnet(String host) {
        return host.matches("100\\.(6[4-9]|[7-9]\\d|1[01]\\d|12[0-7])\\..*") || host.endsWith(".ts.net");
    }

    /** A key kept by a version that didn't remember where it works: the addresses it has count, once. */
    private static void settle(Tv t, boolean all) {
        for (String kind : KEYS) if (!t.key(kind).isEmpty() && !t.home.containsKey(kind))
            t.home.put(kind, new ArrayList<>(all || t.ips.isEmpty() ? t.ips : t.ips.subList(0, 1)));
    }

    /** Where the certificate pins are (Tls): address → {port → SHA-256}. */
    interface Pins {
        Map<String, String> get(String host);
        void set(String host, Map<String, String> pins);           // empty: forget them
    }

    /** This TV answered at this address. Its record comes along; a record whose TV was here before and
     *  is known to be another one leaves. Certificate pins go with their TV. True: the book changed. */
    boolean observe(String host, Map<String, String> raw, String name, Pins pins) {
        Map<String, String> ids = norm(raw);
        if (host == null || host.isEmpty() || ids.isEmpty()) return false;
        Map<String, String> had = seen.get(host);
        boolean stranger = had != null && differ(had, ids), changed = false;
        Map<String, String> now = new LinkedHashMap<>();
        if (had != null && !stranger) now.putAll(had);
        now.putAll(ids);
        seen.put(host, now);
        name = name == null ? "" : name.trim();
        if (stranger || !name.isEmpty()) seenName.put(host, name);

        Tv tv = null;
        for (Tv t : tvs) if (same(t.ids, now)) { tv = t; break; }
        for (Tv o : new ArrayList<>(tvs)) {
            if (o == tv || !o.ips.contains(host)) continue;
            changed = true;
            if (differ(o.ids, now)) {                              // another TV took its address
                Map<String, String> p = pins.get(host);
                if (!p.isEmpty() && o.ip().equals(host)) { o.pins.clear(); o.pins.putAll(p); }
                o.ips.remove(host);
                stranger = true;
            } else if (tv == null) tv = o;                         // known only by its address until now
            else {                                                 // the same TV, kept twice
                fill(tv, o);
                if (o.empty()) tvs.remove(o);
                else o.ips.remove(host);
            }
        }
        if (tv == null) {
            if (stranger) pins.set(host, Collections.emptyMap());
            return changed;
        }
        if (!tv.ips.contains(host)) {                              // it moved here
            Map<String, String> p = new LinkedHashMap<>(tv.pins);
            if (p.isEmpty() && !tv.ips.isEmpty()) p.putAll(pins.get(tv.ip()));
            if (stranger || !p.isEmpty()) pins.set(host, p);
            tv.pins.clear();
        }
        if (!tv.ip().equals(host)) {
            tv.ips.remove(host);
            tv.ips.removeIf(x -> subnet(x) != null && subnet(x).equals(subnet(host)));   // its old address; a Tailscale one stays
            tv.ips.add(0, host);
            changed = true;
        }
        for (Map.Entry<String, String> e : now.entrySet())
            if (!e.getValue().equals(tv.ids.put(e.getKey(), e.getValue()))) changed = true;
        if (!name.isEmpty() && !name.equals(tv.name)) { tv.name = name; changed = true; }
        return changed;
    }

    private static String subnet(String ip) {
        return ip.matches("\\d{1,3}(\\.\\d{1,3}){3}") ? ip.substring(0, ip.lastIndexOf('.')) : null;
    }

    /** What `to` lacks comes from `from` (and leaves it): never over a secret that is there. */
    private static void fill(Tv to, Tv from) {
        for (Map.Entry<String, String> e : from.ids.entrySet()) to.ids.putIfAbsent(e.getKey(), e.getValue());
        if (to.name.isEmpty()) to.name = from.name;
        boolean better = from.atv != null && (to.atv == null || from.atv.paired && !to.atv.paired);
        if (better) to.atv = from.atv;
        if (better || from.atv != null && (!from.atv.paired || from.atv.same(to.atv))) from.atv = null;
        for (String kind : KEYS) if (to.key(kind).isEmpty() && from.home.containsKey(kind)) to.home.put(kind, from.home.get(kind));
        if (to.samsung.isEmpty()) to.samsung = from.samsung;
        if (to.samsung.equals(from.samsung)) from.samsung = "";
        if (to.lg.isEmpty()) to.lg = from.lg;
        if (to.lg.equals(from.lg)) from.lg = "";
        to.forgot = to.empty() && (to.forgot || from.forgot);
    }

    /** Some TV accepts this phone's own certificate. */
    boolean pairedAnywhere() {
        for (Tv t : tvs) if (t.atv != null && t.atv.paired && t.atv.same(own)) return true;
        return false;
    }

    /** The certificates worth trying at an address not paired yet: this phone's own, then the imported
     *  ones of TVs not known to be others. None for a TV whose keys were forgotten. */
    List<Atv> tryAt(String host) {
        List<Atv> out = new ArrayList<>();
        Tv here = at(host);
        if (here != null && here.forgot) return out;
        if (pairedAnywhere()) out.add(own);
        Map<String, String> now = seen.containsKey(host) ? seen.get(host) : Collections.emptyMap();
        for (Tv t : tvs) {
            if (t.atv == null || t.atv.same(own) || differ(t.ids, now)) continue;
            boolean have = false;
            for (Atv a : out) have |= a.same(t.atv);
            if (!have) out.add(t.atv);
        }
        return out;
    }

    /** "Forget this TV's keys". The record stays, empty, so that this phone's certificate, which the
     *  TV itself still trusts, doesn't pair it again without being asked. */
    void forget(Tv t) {
        t.atv = null;
        t.samsung = t.lg = "";
        t.pins.clear();
        t.home.clear();
        t.forgot = true;
    }

    // ------------------------------------------------------------ JSON: the app's own file and *.flingkeys

    private static Map<String, Object> obj(String... kv) {
        Map<String, Object> m = new LinkedHashMap<>();
        for (int i = 0; i + 1 < kv.length; i += 2) m.put(kv[i], kv[i + 1]);
        return m;
    }

    private static Map<String, Object> json(Atv a) {
        Map<String, Object> m = obj("cert", KeyFile.b64(a.cert), "pkcs8", KeyFile.b64(a.key));
        m.put("paired", a.paired);
        return m;
    }

    private Map<String, Object> json(boolean all) {
        Map<String, Object> m = new LinkedHashMap<>();
        List<Object> keys = new ArrayList<>(), list = new ArrayList<>();
        for (byte[] k : adb) keys.add(obj("pkcs8", KeyFile.b64(k)));
        for (Tv t : tvs) {
            if (!all && t.empty()) continue;
            Map<String, Object> o = new LinkedHashMap<>();
            o.put("ids", new LinkedHashMap<>(t.ids));
            if (!t.name.isEmpty()) o.put("name", t.name);
            if (!t.ips.isEmpty()) o.put("ip", t.ip());
            if (t.atv != null) o.put("atv", json(t.atv));
            if (!t.samsung.isEmpty()) o.put("samsung", obj("token", t.samsung));
            if (!t.lg.isEmpty()) o.put("lg", obj("client_key", t.lg));
            Map<String, Object> at = new LinkedHashMap<>();        // the desktop's form (fling_tvtrust.py)
            for (String kind : KEYS) if (!t.key(kind).isEmpty() && t.home.containsKey(kind)) {
                List<Object> l = new ArrayList<>();
                for (String ip : t.home.get(kind)) l.add(obj("ip", ip, "pin", ""));
                at.put(kind, l);
            }
            if (!at.isEmpty()) o.put("at", at);
            if (all) {
                o.put("ips", new ArrayList<>(t.ips));
                if (!t.pins.isEmpty()) o.put("pins", new LinkedHashMap<>(t.pins));
                if (t.forgot) o.put("forgot", true);
            }
            list.add(o);
        }
        m.put("adb", keys);
        m.put("tvs", list);
        if (all) {
            if (own != null) m.put("own", json(own));
            if (!yt.isEmpty()) m.put("yt", new LinkedHashMap<>(yt));
        }
        return m;
    }

    /** For a *.flingkeys file: the ADB key(s) and the TVs; not YouTube's code (it has no TV). */
    Map<String, Object> export() { return json(false); }

    byte[] bytes() { return WebOsProto.Json.str(json(true)).getBytes(StandardCharsets.UTF_8); }

    static KeyBook fromBytes(byte[] b) throws KeyFile.Bad {
        Object o = WebOsProto.Json.parse(new String(b, StandardCharsets.UTF_8));
        if (!(o instanceof Map)) throw new KeyFile.Bad(KeyFile.Why.FORMAT);
        return read(WebOsProto.Json.obj(o), true);
    }

    /** What a *.flingkeys file holds, checked: a broken record is left out, unknown fields too. */
    static KeyBook fromFile(Map<String, Object> content) { return read(content, false); }

    KeyBook copy() {
        try {
            KeyBook b = fromBytes(bytes());
            for (Map.Entry<String, Map<String, String>> e : seen.entrySet()) b.seen.put(e.getKey(), new LinkedHashMap<>(e.getValue()));
            b.seenName.putAll(seenName);
            return b;
        } catch (KeyFile.Bad e) { throw new IllegalStateException(e); }   // its own JSON
    }

    private static KeyBook read(Map<String, Object> m, boolean mine) {
        KeyBook b = new KeyBook();
        for (Object o : list(m.get("adb"))) {
            byte[] k = bin(WebOsProto.Json.obj(o).get("pkcs8"));
            if (k != null && (mine || adbKey(k)) && !has(b.adb, k)) b.adb.add(k);
        }
        for (Object x : list(m.get("tvs"))) {
            if (!(x instanceof Map)) continue;
            Map<String, Object> o = WebOsProto.Json.obj(x);
            Tv t = new Tv();
            t.ids.putAll(norm(WebOsProto.Json.obj(o.get("ids"))));
            t.name = text(o.get("name"), 120);
            String ip = text(o.get("ip"), 253);
            if (!ip.isEmpty()) t.ips.add(ip);
            t.atv = atv(o.get("atv"), mine);
            t.samsung = text(WebOsProto.Json.obj(o.get("samsung")).get("token"), 1000);
            t.lg = text(WebOsProto.Json.obj(o.get("lg")).get("client_key"), 1000);
            for (String kind : KEYS) if (WebOsProto.Json.obj(o.get("at")).get(kind) instanceof List && !t.key(kind).isEmpty()) {
                List<String> l = new ArrayList<>();
                for (Object e : list(WebOsProto.Json.obj(o.get("at")).get(kind))) {
                    String at = e instanceof Map ? text(WebOsProto.Json.obj(e).get("ip"), 253) : "";
                    if (!at.isEmpty() && l.size() < 2) l.add(at);
                }
                t.home.put(kind, l);
            }
            if (!mine) settle(t, false);
            if (mine) {
                for (Object a : list(o.get("ips"))) if (a instanceof String && !t.ips.contains(a)) t.ips.add((String) a);
                for (Map.Entry<String, Object> e : WebOsProto.Json.obj(o.get("pins")).entrySet()) t.pins.put(e.getKey(), String.valueOf(e.getValue()));
                t.forgot = Boolean.TRUE.equals(o.get("forgot"));
                settle(t, true);
                b.tvs.add(t);
            } else if (!t.empty() && !(t.ids.isEmpty() && t.ips.isEmpty())) b.tvs.add(t);
        }
        if (mine) {
            b.own = atv(m.get("own"), true);
            for (Map.Entry<String, Object> e : WebOsProto.Json.obj(m.get("yt")).entrySet())
                if (e.getValue() instanceof String) b.yt.put(e.getKey(), (String) e.getValue());
        }
        return b;
    }

    private static Collection<?> list(Object o) { return o instanceof List ? (List<?>) o : Collections.emptyList(); }

    private static String text(Object o, int max) {
        String s = o instanceof String ? ((String) o).trim() : "";
        return s.length() > max ? s.substring(0, max) : s;
    }

    private static byte[] bin(Object o) {
        try { return o == null ? null : KeyFile.unb64(o); } catch (KeyFile.Bad e) { return null; }
    }

    private static boolean has(List<byte[]> l, byte[] k) {
        for (byte[] x : l) if (Arrays.equals(x, k)) return true;
        return false;
    }

    private static RSAPrivateKey rsa(byte[] pkcs8) {
        try { return (RSAPrivateKey) KeyFactory.getInstance("RSA").generatePrivate(new PKCS8EncodedKeySpec(pkcs8)); }
        catch (Exception e) { return null; }
    }

    /** ADB on the TV takes RSA of 2048 bits only. */
    private static boolean adbKey(byte[] k) {
        RSAPrivateKey r = rsa(k);
        return r instanceof RSAPrivateCrtKey && r.getModulus().bitLength() == 2048;
    }

    private static Atv atv(Object x, boolean mine) {
        if (!(x instanceof Map)) return null;
        Map<String, Object> o = WebOsProto.Json.obj(x);
        byte[] c = bin(o.get("cert")), k = bin(o.get("pkcs8"));
        if (c == null || k == null || !mine && !belong(c, k)) return null;
        return new Atv(c, k, Boolean.TRUE.equals(o.get("paired")));
    }

    /** An RSA certificate and its own private key. */
    private static boolean belong(byte[] cert, byte[] key) {
        try {
            X509Certificate c = (X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(new ByteArrayInputStream(cert));
            RSAPrivateKey r = rsa(key);
            return r != null && ((RSAPublicKey) c.getPublicKey()).getModulus().equals(r.getModulus());
        } catch (Exception e) { return false; }
    }

    // ------------------------------------------------------------ import

    /** A secret in the file that isn't the one kept here. */
    static final class Conflict {
        final String id, kind, name;                               // kind: adb | atv | samsung | lg
        Conflict(String id, String kind, String name) { this.id = id; this.kind = kind; this.name = name; }
    }

    static final class Merged {
        int added, replaced;                                       // secrets
        final List<Conflict> conflicts = new ArrayList<>();        // all of them, replaced or not

        private boolean take(Set<String> replace, String id, String kind, String name) {
            conflicts.add(new Conflict(id, kind, name));
            if (!replace.contains(id)) return false;
            replaced++;
            return true;
        }
    }

    /** Adds what the file has. A secret that differs from one kept here stays out, unless the person
     *  chose to replace it (`replace`: Conflict.id). To see what would happen, merge into a copy(). */
    Merged merge(KeyBook in, Set<String> replace) {
        Merged r = new Merged();
        List<byte[]> fresh = new ArrayList<>();
        for (byte[] k : in.adb) if (!has(adb, k)) fresh.add(k);
        if (adb.isEmpty()) { adb.addAll(fresh); r.added += fresh.size(); }
        // the file's key becomes this phone's; the old one stays behind it, so the TVs that know it still open
        else if (!fresh.isEmpty() && r.take(replace, "adb", "adb", "")) adb.addAll(0, fresh);
        for (int i = 0; i < in.tvs.size(); i++) {
            Tv t = in.tvs.get(i), m = find(t.ids, t.ip());
            if (m == null) {
                m = new Tv();
                tvs.add(m);
            }
            for (Map.Entry<String, String> e : t.ids.entrySet()) m.ids.putIfAbsent(e.getKey(), e.getValue());
            if (m.name.isEmpty()) m.name = t.name;
            if (m.ips.isEmpty()) m.ips.addAll(t.ips);
            String name = m.name.isEmpty() ? m.ip() : m.name;
            String samsung = m.samsung, lg = m.lg;
            if (t.atv != null) {
                if (m.atv == null || t.atv.paired && !m.atv.paired) { m.atv = t.atv; r.added++; }
                else if (t.atv.paired && !t.atv.same(m.atv) && r.take(replace, "atv" + i, "atv", name)) m.atv = t.atv;
            }
            if (!t.samsung.isEmpty() && !t.samsung.equals(m.samsung)) {
                if (m.samsung.isEmpty()) { m.samsung = t.samsung; r.added++; }
                else if (r.take(replace, "samsung" + i, "samsung", name)) m.samsung = t.samsung;
            }
            if (!t.lg.isEmpty() && !t.lg.equals(m.lg)) {
                if (m.lg.isEmpty()) { m.lg = t.lg; r.added++; }
                else if (r.take(replace, "lg" + i, "lg", name)) m.lg = t.lg;
            }
            if (!m.samsung.equals(samsung)) homeOf(m, "samsung", t);
            if (!m.lg.equals(lg)) homeOf(m, "lg", t);
            if (!m.empty()) m.forgot = false;
        }
        return r;
    }

    /** An imported key works where the file says, unless another TV lives there here. */
    private void homeOf(Tv m, String kind, Tv t) {
        List<String> l = new ArrayList<>(t.home.getOrDefault(kind, Collections.emptyList()));
        for (Tv x : tvs) if (x != m) l.removeAll(x.ips);
        if (!l.isEmpty() || !m.home.containsKey(kind)) m.home.put(kind, l);
    }

    // ------------------------------------------------------------ the keys of versions up to 0.10.9

    /** Where they were: the files adbkey, client.key, client.crt and the settings file of each TV system. */
    static final class Old {
        byte[] adb, atvKey, atvCert;
        Map<String, ?> atv = Collections.emptyMap(), samsung = Collections.emptyMap(),
                webos = Collections.emptyMap(), yt = Collections.emptyMap();
        final Map<String, String> names = new HashMap<>();         // address → the name shown
    }

    /** A copy of them; the old places stay as they are. */
    static KeyBook migrate(Old o) {
        KeyBook b = new KeyBook();
        if (o.adb != null) b.adb.add(o.adb);
        if (o.atvKey != null && o.atvCert != null) b.own = new Atv(o.atvCert, o.atvKey, false);
        for (Object x : list(WebOsProto.Json.parse(str(o.samsung.get("tvs"))))) {
            Map<String, Object> e = WebOsProto.Json.obj(x);
            String host = text(e.get("host"), 253), mac = text(e.get("mac"), 60);
            String tok = mac.isEmpty() ? "" : str(o.samsung.get("token_" + mac));
            if (tok.isEmpty()) tok = str(o.samsung.get("token_" + host));
            if (!tok.isEmpty()) b.old(obj("mac", mac), host, text(e.get("name"), 120)).samsung = tok;
        }
        for (Object x : list(WebOsProto.Json.parse(str(o.webos.get("tvs"))))) {
            Map<String, Object> e = WebOsProto.Json.obj(x);
            String host = text(e.get("host"), 253), uuid = text(e.get("uuid"), 200);
            String k = uuid.isEmpty() ? "" : str(o.webos.get("key_" + uuid));
            if (k.isEmpty()) k = str(o.webos.get("key_" + host));
            if (!k.isEmpty())
                b.old(obj("uuid", uuid, "mac", text(e.get("mac"), 60), "mac2", text(e.get("mac2"), 60)), host, text(e.get("name"), 120)).lg = k;
        }
        b.loose(o.samsung, "token_", "mac");
        b.loose(o.webos, "key_", "uuid");
        if (b.own != null) for (String key : new TreeSet<>(o.atv.keySet()))
            if (key.startsWith("paired_") && Boolean.TRUE.equals(o.atv.get(key)))
                b.old(Collections.emptyMap(), key.substring(7), "").atv = b.own.paired(true);
        for (Tv t : b.tvs) if (t.name.isEmpty() && o.names.containsKey(t.ip())) t.name = o.names.get(t.ip());
        for (Tv t : b.tvs) settle(t, true);
        if (!str(o.yt.get("screen")).isEmpty())
            for (String k : new String[]{"screen", "token", "name"}) if (!str(o.yt.get(k)).isEmpty()) b.yt.put(k, str(o.yt.get(k)));
        return b;
    }

    private Tv old(Map<String, ?> raw, String host, String name) {
        Map<String, String> ids = norm(raw);
        Tv t = find(ids, host);
        if (t == null) {
            t = new Tv();
            tvs.add(t);
        }
        t.ids.putAll(ids);
        if (!host.isEmpty() && !t.ips.contains(host)) t.ips.add(host);
        if (t.name.isEmpty()) t.name = name;
        return t;
    }

    /** Permissions of TVs that left the list (it kept them): under an id first, then under an address
     *  alone (the same permission was often kept under both). */
    private void loose(Map<String, ?> prefs, String prefix, String kind) {
        for (boolean address : new boolean[]{false, true})
            for (String key : new TreeSet<>(prefs.keySet())) {
                String v = str(prefs.get(key));
                if (!key.startsWith(prefix) || v.isEmpty()) continue;
                String under = key.substring(prefix.length());
                if (under.indexOf('.') >= 0 != address) continue;
                boolean samsung = kind.equals("mac"), known = false;
                for (Tv t : tvs) known |= v.equals(samsung ? t.samsung : t.lg);
                if (known) continue;
                Tv t = new Tv();                                   // never over another TV's secret at that address
                if (address) t.ips.add(under); else t.ids.putAll(norm(obj(kind, under)));
                if (t.ids.isEmpty() && t.ips.isEmpty()) continue;
                if (samsung) t.samsung = v; else t.lg = v;
                tvs.add(t);
            }
    }

    private static String str(Object o) { return o instanceof String ? (String) o : ""; }
}
