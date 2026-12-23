// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//
// Plain-JVM checks of the TV keys (no device, no network): the *.flingkeys file (with the vector all
// platforms share, test/keys/vector.*), whose key is whose when addresses change, the copy of the old
// keys, import, and the encrypted file on the phone (KeyBox, with a stand-in for Android Keystore).
//
//   javac -d build/check src/app/fling/WebOsProto.java src/app/fling/Key{File,Book,Box}.java test/KeysCheck.java
//   java -cp build/check app.fling.KeysCheck        (from android/)
package app.fling;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.KeyPairGenerator;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

public final class KeysCheck {
    private static int run, failed;

    private static void ok(String what, boolean good) {
        run++;
        if (!good) { failed++; System.out.println("FAIL " + what); }
    }

    private static void eq(String what, Object want, Object got) {
        ok(what + ": want " + want + ", got " + got, want == null ? got == null : want.equals(got));
    }

    private interface Try { void run() throws Exception; }

    private static String why(Try t) {
        try { t.run(); return "opened"; }
        catch (KeyFile.Bad e) { return e.why.name(); }
        catch (Exception e) { return e.toString(); }
    }

    private static final String PASS = "correct horse 1";
    private static final int FAST = KeyFile.ITER_MIN;
    private static final String A = "192.0.2.10", B = "192.0.2.20", TAIL = "100.64.0.7";

    private static Map<String, String> ids(String... kv) {
        Map<String, String> m = new LinkedHashMap<>();
        for (int i = 0; i + 1 < kv.length; i += 2) m.put(kv[i], kv[i + 1]);
        return m;
    }

    /** The pins as Tls keeps them, in memory. */
    private static final class Pins implements KeyBook.Pins {
        final Map<String, Map<String, String>> all = new HashMap<>();
        @Override public Map<String, String> get(String h) { return all.getOrDefault(h, Collections.emptyMap()); }
        @Override public void set(String h, Map<String, String> p) { if (p.isEmpty()) all.remove(h); else all.put(h, new HashMap<>(p)); }
    }

    private static KeyBook vector() throws Exception {
        return KeyBook.fromFile(KeyFile.open(Files.readAllBytes(Paths.get("test/keys/vector.flingkeys")), PASS));
    }

    private static byte[] rsa(int bits) throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
        g.initialize(bits);
        return g.generateKeyPair().getPrivate().getEncoded();
    }

    // ------------------------------------------------------------ the file

    private static void file() throws Exception {
        byte[] v = Files.readAllBytes(Paths.get("test/keys/vector.flingkeys"));
        Object want = WebOsProto.Json.parse(new String(Files.readAllBytes(Paths.get("test/keys/vector.json")), StandardCharsets.UTF_8).trim());
        ok("vector.json parses", want instanceof Map);
        eq("the shared vector opens to its plaintext", want, KeyFile.open(v, PASS));
        KeyBook b = vector();
        eq("vector: ADB keys", 1, b.adb.size());
        eq("vector: TVs", 3, b.tvs.size());
        ok("vector: the remote's certificate", b.tvs.get(0).atv != null && b.tvs.get(0).atv.paired);
        eq("vector: names in UTF-8", "Гостиная", b.tvs.get(1).name);
        eq("vector: Samsung", "12345678", b.tvs.get(1).samsung);
        eq("vector: LG", "0123456789abcdef0123456789abcdef", b.tvs.get(2).lg);

        byte[] mine = KeyFile.seal(b.export(), PASS, FAST);
        KeyBook back = KeyBook.fromFile(KeyFile.open(mine, PASS));
        eq("round trip", new String(b.bytes(), StandardCharsets.UTF_8), new String(back.bytes(), StandardCharsets.UTF_8));
        ok("no secret readable in the file", !new String(mine, StandardCharsets.UTF_8).contains("12345678"));
        ok("a new salt and nonce every time", !Arrays.equals(mine, KeyFile.seal(b.export(), PASS, FAST)));

        // the passphrase: NFC, UTF-8 (Cyrillic, an emoji)
        byte[] ru = KeyFile.seal(b.export(), "пароль й🔑", FAST);
        eq("NFD typed, NFC saved", "opened", why(() -> KeyFile.open(ru, "пароль й🔑")));
        eq("wrong passphrase", "AUTH", why(() -> KeyFile.open(mine, "correct horse 2")));
        eq("empty passphrase", "AUTH", why(() -> KeyFile.open(mine, "")));
        eq("7 characters", "SHORT", why(() -> KeyFile.seal(b.export(), "1234567", FAST)));
        ok("an emoji is one character", !KeyFile.longEnough("123456🔑") && KeyFile.longEnough("1234567🔑"));
        ok("length after NFC", !KeyFile.longEnough("1234567̆".substring(0, 6) + "й"));

        // tampering: any part of it
        String s = new String(mine, StandardCharsets.UTF_8);
        for (String part : new String[]{"salt", "nonce", "data"}) {
            Map<String, Object> m = WebOsProto.Json.obj(WebOsProto.Json.parse(s));
            byte[] x = KeyFile.unb64(m.get(part));
            x[x.length / 2] ^= 1;
            m.put(part, KeyFile.b64(x));
            eq("one bit of " + part, "AUTH", why(() -> KeyFile.open(WebOsProto.Json.str(m).getBytes(StandardCharsets.UTF_8), PASS)));
        }
        eq("another iteration count", "AUTH", why(() -> KeyFile.open(s.replace("\"iter\":" + FAST, "\"iter\":" + (FAST + 1)).getBytes(StandardCharsets.UTF_8), PASS)));
        for (String n : new String[]{"99999", "5000001", "-1", "\"600000\"", "600000.0"})
            eq("iter " + n, "FORMAT", why(() -> KeyFile.open(s.replace("\"iter\":" + FAST, "\"iter\":" + n).getBytes(StandardCharsets.UTF_8), PASS)));
        eq("version 2", "VERSION", why(() -> KeyFile.open(s.replace("\"v\":1", "\"v\":2").getBytes(StandardCharsets.UTF_8), PASS)));
        eq("another kdf", "VERSION", why(() -> KeyFile.open(s.replace("SHA256", "SHA1").getBytes(StandardCharsets.UTF_8), PASS)));
        eq("another format", "FORMAT", why(() -> KeyFile.head("{\"format\":\"x\",\"v\":1}".getBytes(StandardCharsets.UTF_8))));
        eq("not JSON", "FORMAT", why(() -> KeyFile.head(new byte[]{(byte) 0x50, 0x4b, 3, 4})));
        eq("an empty file", "FORMAT", why(() -> KeyFile.head(new byte[0])));
        eq("cut short", "FORMAT", why(() -> KeyFile.head(Arrays.copyOf(mine, mine.length / 2))));
        eq("over 4 MiB", "SIZE", why(() -> KeyFile.head(new byte[KeyFile.MAX_FILE + 1])));
        eq("base64 without padding", "FORMAT", why(() -> KeyFile.unb64("QQ")));
        eq("a BOM in front", "opened", why(() -> KeyFile.open(("﻿" + s).getBytes(StandardCharsets.UTF_8), PASS)));
    }

    /** What is wrong inside a file stays out; the rest comes in. */
    private static void content() throws Exception {
        KeyBook v = vector();
        Map<String, Object> m = v.export();
        Map<String, Object> bad = new LinkedHashMap<>();
        bad.put("future", 1L);
        bad.put("adb", Arrays.asList(ids("pkcs8", "AAAA"), ids("pkcs8", KeyFile.b64(rsa(1024))), ids("pkcs8", KeyFile.b64(v.adb.get(0))), "x"));
        Map<String, Object> other = new LinkedHashMap<>();
        other.put("ids", ids("mac", "02-00-00-00-00-0A", "shoe", "42"));
        Map<String, Object> mixed = new LinkedHashMap<>();
        mixed.put("cert", KeyFile.b64(v.tvs.get(0).atv.cert));
        mixed.put("pkcs8", KeyFile.b64(v.adb.get(0)));                 // not this certificate's key
        mixed.put("paired", true);
        other.put("atv", mixed);
        other.put("samsung", ids("token", "t"));
        Map<String, Object> nobody = new LinkedHashMap<>();
        nobody.put("samsung", ids("token", "t"));                       // no id and no address
        bad.put("tvs", Arrays.asList(other, nobody, "x", 5L));
        KeyBook b = KeyBook.fromFile(bad);
        eq("only a 2048-bit RSA key is an ADB key", 1, b.adb.size());
        eq("a TV nobody can find is left out", 1, b.tvs.size());
        ok("a certificate with another key is left out", b.tvs.get(0).atv == null);
        eq("the rest of that TV stays", "t", b.tvs.get(0).samsung);
        eq("MAC spelling, unknown ids", ids("mac", "02:00:00:00:00:0a"), b.tvs.get(0).ids);
        eq("Cast id: a PC's and mDNS's spelling", KeyBook.norm("cast", "00112233-4455-6677-8899-AABBCCDDEEFF"),
                KeyBook.norm("cast", "00112233445566778899aabbccddeeff"));
        ok("export has no local fields", !m.containsKey("own") && !m.containsKey("yt")
                && !WebOsProto.Json.obj(((List<?>) m.get("tvs")).get(0)).containsKey("ips"));
    }

    // ------------------------------------------------------------ whose key

    private static void addresses() throws Exception {
        Pins pins = new Pins();
        KeyBook b = new KeyBook();
        b.observe(A, ids("mac", "02:00:00:00:00:01"), "Hall", pins);
        ok("seeing a TV keeps nothing about it", b.tvs.isEmpty());
        b.make(A).samsung = "one";
        pins.set(A, ids("8002", "fp-one"));
        eq("at its address", "one", b.at(A).samsung);

        ok("a new address", b.observe(B, ids("mac", "02:00:00:00:00:01"), "Hall", pins));
        eq("the token comes along", "one", b.at(B).samsung);
        eq("so does the certificate pin", ids("8002", "fp-one"), pins.get(B));
        eq("one record", 1, b.tvs.size());
        ok("nothing to write the second time", !b.observe(B, ids("mac", "02:00:00:00:00:01"), "Hall", pins));

        // another TV at the old address: after a restart, when only the file is left
        KeyBook r = KeyBook.fromBytes(b.bytes());
        ok("the address it left is nobody's", r.at(A) == null);
        eq("after a restart the address is enough", "one", r.at(B).samsung);
        r.observe(B, ids("mac", "02:00:00:00:00:02"), "Kitchen", pins);
        ok("another TV there doesn't get the token", r.at(B) == null);
        ok("nor the pin", pins.get(B).isEmpty());
        r.make(B).samsung = "two";
        pins.set(B, ids("8002", "fp-two"));
        eq("two TVs", 2, r.tvs.size());
        r = KeyBook.fromBytes(r.bytes());
        r.observe(A, ids("mac", "02:00:00:00:00:01"), "Hall", pins);
        eq("the first one is back elsewhere", "one", r.at(A).samsung);
        eq("with the pin it had", ids("8002", "fp-one"), pins.get(A));
        eq("the second one keeps its own", "two", r.at(B).samsung);
        eq("and its pin", ids("8002", "fp-two"), pins.get(B));

        // they swap addresses, seen one after the other
        r.observe(A, ids("mac", "02:00:00:00:00:02"), "Kitchen", pins);
        eq("swap, half seen", "two", r.at(A).samsung);
        r.observe(B, ids("mac", "02:00:00:00:00:01"), "Hall", pins);
        eq("swap: the first", "one", r.at(B).samsung);
        eq("swap: the second", "two", r.at(A).samsung);
        eq("swap: the first's pin", ids("8002", "fp-one"), pins.get(B));
        eq("swap: the second's pin", ids("8002", "fp-two"), pins.get(A));

        // known only by its address (paired before 0.10.10), then by its Cast id
        KeyBook c = new KeyBook();
        c.make(A).lg = "k";
        c.observe(A, ids("cast", "c1"), "Hall", pins);
        eq("an id for a record that had none", "c1", c.at(A).ids.get("cast"));
        c.observe(B, ids("cast", "c1"), "Hall", pins);
        eq("found by it", "k", c.at(B).lg);
        c.observe(B, ids("uuid", "u1"), "", pins);
        eq("another kind of id, the same TV", ids("cast", "c1", "uuid", "u1"), c.at(B).ids);

        // Tailscale: a second address of the same TV stays when the home one changes
        KeyBook t = new KeyBook();
        t.make(TAIL).samsung = "x";
        t.observe(TAIL, ids("mac", "02:00:00:00:00:03"), "", pins);
        t.observe(A, ids("mac", "02:00:00:00:00:03"), "", pins);
        t.observe(B, ids("mac", "02:00:00:00:00:03"), "", pins);
        eq("addresses", Arrays.asList(B, TAIL), t.tvs.get(0).ips);

        // two records turn out to be one TV
        KeyBook d = new KeyBook();
        d.make(A).samsung = "s";
        d.observe(B, ids("mac", "02:00:00:00:00:04"), "", pins);
        d.make(B).lg = "l";
        d.observe(A, ids("mac", "02:00:00:00:00:04"), "", pins);
        eq("one TV kept twice", 1, d.tvs.size());
        eq("with both secrets", "s/l", d.at(A).samsung + "/" + d.at(A).lg);

        // ... and where both had one, the kept TV's own stays: the other may be older
        KeyBook two = new KeyBook();
        two.make(A).samsung = "mine";
        two.tvs.get(0).atv = new KeyBook.Atv(new byte[]{1}, new byte[]{1}, true);
        two.observe(A, ids("mac", "02:00:00:00:00:07"), "", pins);
        two.make(B).samsung = "other";
        two.at(B).atv = new KeyBook.Atv(new byte[]{2}, new byte[]{2}, false);
        two.observe(B, ids("mac", "02:00:00:00:00:07"), "", pins);
        eq("the secret that was there stays", "mine", two.at(B).samsung);
        ok("a certificate the TV refused doesn't replace a working one", two.at(B).atv.paired && two.at(B).atv.cert[0] == 1);

        ok("wired and Wi-Fi MAC", KeyBook.same(ids("mac", "02:00:00:00:00:05", "mac2", "02:00:00:00:00:06"), ids("mac", "02:00:00:00:00:06")));
        ok("ids of different kinds say nothing", !KeyBook.differ(ids("mac", "02:00:00:00:00:05"), ids("cast", "c1")));
        ok("one equal id is enough", !KeyBook.differ(ids("mac", "02:00:00:00:00:05", "cast", "old"), ids("mac", "02:00:00:00:00:05", "cast", "new")));
    }

    /** A Samsung token and an LG key go only where they are known to belong. */
    private static void homes() throws Exception {
        Pins pins = new Pins();
        Map<String, String> hall = ids("mac", "02:00:00:00:00:01");
        for (String kind : new String[]{"samsung", "lg"}) {
            KeyBook b = new KeyBook();
            b.letIn(kind, A, "old");
            b.observe(A, hall, "Hall", pins);
            eq(kind + ": at home", "old", b.sendable(kind, A));
            b.observe(B, hall, "Hall", pins);                      // moved, or somebody naming its MAC
            eq(kind + ": not to a new address", "", b.sendable(kind, B));
            ok(kind + ": but known there", b.knows(kind, B));
            b = KeyBook.fromBytes(b.bytes());
            eq(kind + ": not after a restart either", "", b.sendable(kind, B));
            b.observe(A, hall, "Hall", pins);
            eq(kind + ": the TV itself still opens", "old", b.sendable(kind, A));
            b.observe(B, hall, "Hall", pins);
            b.letIn(kind, B, "new");
            eq(kind + ": allowed again there", "new", b.sendable(kind, B));
            b.observe(A, hall, "Hall", pins);
            eq(kind + ": and no longer at the old one", "", b.sendable(kind, A));
            b.letIn(kind, TAIL, "far");
            eq(kind + ": another TV for all we know", 2, b.tvs.size());
        }
        KeyBook t = new KeyBook();
        t.observe(TAIL, hall, "", pins);
        t.observe(A, hall, "", pins);
        t.letIn("samsung", A, "k");
        t.letIn("samsung", TAIL, "k2");
        eq("the tailnet beside the home", "k2/k2", t.sendable("samsung", A) + "/" + t.sendable("samsung", TAIL));
        t.doubt(A);
        eq("another certificate at home", "/k2", t.sendable("samsung", A) + "/" + t.sendable("samsung", TAIL));

        // kept by a version that didn't remember: its address counts, once
        String was = "{\"adb\":[],\"tvs\":[{\"ids\":{\"mac\":\"02:00:00:00:00:01\"},\"ip\":\"" + A + "\",\"ips\":[\"" + A + "\"],\"samsung\":{\"token\":\"old\"}}]}";
        KeyBook o = KeyBook.fromBytes(was.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        eq("from an older version", "old", o.sendable("samsung", A));
        o.observe(B, hall, "", pins);
        eq("and then not elsewhere", "", KeyBook.fromBytes(o.bytes()).sendable("samsung", B));

        // a file: the key opens the TV where it was, not another TV that lives there here
        KeyBook in = KeyBook.fromFile(o.export()), empty = new KeyBook(), other = new KeyBook();
        empty.merge(in, Collections.emptySet());
        empty.observe(A, hall, "", pins);
        eq("imported", "old/", empty.sendable("samsung", A) + "/" + empty.sendable("samsung", B));
        other.observe(A, ids("mac", "02:00:00:00:00:09"), "", pins);
        other.letIn("samsung", A, "mine");
        other.merge(in, Collections.emptySet());
        eq("imported beside another TV", "mine", other.sendable("samsung", A));
        other.observe(A, hall, "", pins);
        ok("the imported one is there", other.knows("samsung", A));
        eq("but isn't sent to that address", "", other.sendable("samsung", A));
    }

    private static void remote() throws Exception {
        KeyBook v = vector();
        KeyBook.Atv theirs = v.tvs.get(0).atv, own = new KeyBook.Atv(new byte[]{1}, new byte[]{2}, false);
        Pins pins = new Pins();
        KeyBook b = new KeyBook();
        b.own = own;
        ok("nothing paired: nothing to try", b.tryAt(A).isEmpty());
        b.observe(A, ids("cast", "c1"), "", pins);
        b.make(A).atv = own.paired(true);
        eq("paired somewhere: this phone's certificate is tried", 1, b.tryAt(B).size());
        b.merge(v, Collections.emptySet());
        eq("then the imported one", 2, b.tryAt(TAIL).size());
        ok("its own first", b.tryAt(TAIL).get(0).same(own) && b.tryAt(TAIL).get(1).same(theirs));
        b.observe(TAIL, ids("cast", "c9"), "", pins);
        eq("an imported one never at a TV known to be another", 1, b.tryAt(TAIL).size());
        b.forget(b.at(A));
        ok("forgotten: not paired again by itself", b.at(A).empty() && b.tryAt(A).isEmpty());
        KeyBook r = KeyBook.fromBytes(b.bytes());
        r.observe(B, ids("cast", "c1"), "", pins);
        ok("also after a restart and at a new address", r.tryAt(B).isEmpty());
        eq("not in an export", 3, ((List<?>) r.export().get("tvs")).size());
        r.make(B).atv = own.paired(true);
        ok("pairing it again ends that", !r.at(B).forgot);

        // the same while another TV still takes this phone's certificate: only "forget" keeps it from A now
        KeyBook f = new KeyBook();
        f.own = own;
        f.make(A).atv = own.paired(true);
        f.make(B).atv = own.paired(true);
        f.forget(f.at(A));
        ok("forgotten, another TV paired", f.tryAt(A).isEmpty() && f.tryAt(TAIL).size() == 1);
    }

    // ------------------------------------------------------------ the old keys

    private static void migration() throws Exception {
        KeyBook.Old o = new KeyBook.Old();
        KeyBook v = vector();
        o.adb = v.adb.get(0);
        o.atvKey = v.tvs.get(0).atv.key;
        o.atvCert = v.tvs.get(0).atv.cert;
        Map<String, Object> atv = new HashMap<>(), sam = new HashMap<>(), lg = new HashMap<>(), yt = new HashMap<>();
        atv.put("paired_" + A, true);
        atv.put("paired_" + TAIL, true);
        atv.put("paired_192.0.2.99", false);
        sam.put("tvs", "[{\"host\":\"192.0.2.30\",\"name\":\"Samsung\",\"mac\":\"02:00:00:00:00:30\",\"model\":\"QE\"},{\"host\":\"192.0.2.31\",\"name\":\"Asked never\"}]");
        sam.put("token_02:00:00:00:00:30", "tok30");
        sam.put("token_192.0.2.30", "tok30");
        sam.put("token_192.0.2.5", "tok30");                           // its older address
        sam.put("token_02:00:00:00:00:32", "tok32");                   // a TV removed from the list
        sam.put("token_192.0.2.32", "tok32");
        lg.put("tvs", "[{\"host\":\"192.0.2.40\",\"name\":\"LG\",\"uuid\":\"U-40\",\"mac\":\"02:00:00:00:00:40\",\"mac2\":\"02:00:00:00:00:41\"},{\"host\":\"192.0.2.42\",\"name\":\"LG 2\"}]");
        lg.put("key_U-40", "key40");
        lg.put("key_192.0.2.42", "key42");                             // allowed before its id was known
        yt.put("screen", "scr");
        yt.put("token", "lounge");
        yt.put("device", "not a secret of a TV");
        o.atv = atv; o.samsung = sam; o.webos = lg; o.yt = yt;
        o.names.put(A, "Hall");
        KeyBook b = KeyBook.fromBytes(KeyBook.migrate(o).bytes());     // as it comes back from the file
        ok("the ADB key, byte for byte", b.adb.size() == 1 && Arrays.equals(b.adb.get(0), o.adb));
        ok("the remote's certificate", Arrays.equals(b.own.cert, o.atvCert) && Arrays.equals(b.own.key, o.atvKey));
        ok("paired at both addresses", b.at(A).atv.paired && b.at(TAIL).atv.paired && b.at(A).atv.same(b.own));
        ok("not where it wasn't", b.at("192.0.2.99") == null);
        eq("its name", "Hall", b.at(A).name);
        eq("Samsung", "tok30", b.at("192.0.2.30").samsung);
        eq("Samsung's MAC", "02:00:00:00:00:30", b.at("192.0.2.30").ids.get("mac"));
        ok("a Samsung without a token has no record", b.at("192.0.2.31") == null);
        ok("a token under an older address adds no TV", b.at("192.0.2.5") == null);
        Pins pins = new Pins();
        b.observe("192.0.2.77", ids("mac", "02:00:00:00:00:32"), "", pins);
        eq("a TV that left the list is known again", "tok32", b.at("192.0.2.77").samsung);
        eq("LG by its id", "key40", b.at("192.0.2.40").lg);
        eq("LG by its address", "key42", b.at("192.0.2.42").lg);
        eq("LG's id found again in another case", "u-40", b.at("192.0.2.40").ids.get("uuid"));
        eq("records", 6, b.tvs.size());
        eq("YouTube's code", ids("screen", "scr", "token", "lounge"), b.yt);

        KeyBook none = KeyBook.migrate(new KeyBook.Old());
        ok("a new phone starts empty", none.adb.isEmpty() && none.own == null && none.tvs.isEmpty());
        KeyBook.Old half = new KeyBook.Old();
        half.atvKey = o.atvKey;
        half.atv = atv;
        KeyBook h = KeyBook.migrate(half);
        ok("a key without its certificate pairs nothing", h.own == null && h.tvs.isEmpty());
        half.samsung = ids("tvs", "{not json", "token_" + A, "x");
        eq("a broken list loses no token", "x", KeyBook.migrate(half).at(A).samsung);
    }

    // ------------------------------------------------------------ import

    private static void imports() throws Exception {
        KeyBook v = vector(), fresh = new KeyBook();
        KeyBook.Merged m = fresh.merge(v, Collections.emptySet());
        eq("into an empty phone", "4+0, 0 questions", m.added + "+" + m.replaced + ", " + m.conflicts.size() + " questions");
        m = fresh.merge(v, Collections.emptySet());
        eq("the same file again", "0+0, 0 questions", m.added + "+" + m.replaced + ", " + m.conflicts.size() + " questions");

        KeyBook b = new KeyBook();
        byte[] mine = rsa(2048);
        b.adb.add(mine);
        b.own = new KeyBook.Atv(new byte[]{1}, new byte[]{2}, false);
        Pins pins = new Pins();
        b.observe("192.0.2.110", ids("cast", "demo-cast-0001"), "Mine", pins);   // the vector's TV at another address
        b.make("192.0.2.110").atv = b.own.paired(true);
        b.observe("192.0.2.20", ids("mac", "02:00:00:00:00:99"), "Not that one", pins);   // another TV at the vector's address
        b.make("192.0.2.20").samsung = "other";
        b.observe("192.0.2.130", ids("mac", "02:00:00:00:00:03"), "LG", pins);
        b.make("192.0.2.130").lg = "mine";
        byte[] before = b.bytes();
        m = b.copy().merge(v, Collections.emptySet());
        Set<String> kinds = new HashSet<>();
        for (KeyBook.Conflict c : m.conflicts) kinds.add(c.kind + " " + c.name);
        eq("questions", new HashSet<>(Arrays.asList("adb ", "atv Mine", "lg LG")), kinds);
        ok("asking changes nothing", Arrays.equals(before, b.bytes()));

        KeyBook keep = b.copy();
        m = keep.merge(v, Collections.emptySet());
        eq("keep mine: only the new Samsung comes in", "1+0", m.added + "+" + m.replaced);
        ok("keep mine: the ADB key", keep.adb.size() == 1 && Arrays.equals(keep.adb.get(0), mine));
        ok("keep mine: the remote", keep.at("192.0.2.110").atv.same(b.own));
        eq("keep mine: LG", "mine", keep.at("192.0.2.130").lg);
        eq("the other TV at that address keeps its token", "other", keep.at("192.0.2.20").samsung);
        keep.observe("192.0.2.21", ids("mac", "02:00:00:00:00:02"), "", pins);
        eq("the imported one is found by its MAC", "12345678", keep.at("192.0.2.21").samsung);

        KeyBook take = b.copy();
        Set<String> all = new HashSet<>();
        for (KeyBook.Conflict c : m.conflicts) all.add(c.id);
        m = take.merge(v, all);
        eq("take the file's", 3, m.replaced);
        ok("the file's ADB key is the phone's, the old one behind it",
                take.adb.size() == 2 && Arrays.equals(take.adb.get(0), v.adb.get(0)) && Arrays.equals(take.adb.get(1), mine));
        ok("the remote", take.at("192.0.2.110").atv.same(v.tvs.get(0).atv));
        ok("this phone's own certificate stays for new pairings", take.own.same(b.own));
        eq("LG", v.tvs.get(2).lg, take.at("192.0.2.130").lg);
        eq("its address stays the one seen here", "192.0.2.130", take.at("192.0.2.130").ip());
    }

    // ------------------------------------------------------------ the file on the phone

    private static final class FakeKeystore implements KeyBox.Lock {
        final Map<String, byte[]> keys = new HashMap<>();
        boolean none;
        @Override public String create() {
            if (none) throw new IllegalStateException("no Keystore");
            byte[] k = new byte[32];
            new SecureRandom().nextBytes(k);
            String n = "k" + keys.size();
            keys.put(n, k);
            return n;
        }
        private Cipher c(int mode, String key, byte[] iv) throws Exception {
            if (!keys.containsKey(key)) throw new java.io.IOException("no such key");
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(mode, new SecretKeySpec(keys.get(key), "AES"), new GCMParameterSpec(128, iv));
            return c;
        }
        @Override public byte[][] seal(String key, byte[] plain) throws Exception {
            byte[] iv = new byte[12];
            new SecureRandom().nextBytes(iv);
            return new byte[][]{iv, c(Cipher.ENCRYPT_MODE, key, iv).doFinal(plain)};
        }
        @Override public byte[] open(String key, byte[] iv, byte[] data) throws Exception { return c(Cipher.DECRYPT_MODE, key, iv).doFinal(data); }
    }

    private static boolean lost(KeyBox b) { try { b.read(); return false; } catch (KeyBox.Lost e) { return true; } }
    private static boolean writes(KeyBox b, byte[] d) { try { b.write(d); return true; } catch (java.io.IOException e) { return false; } }

    private static void box() throws Exception {
        Path dir = Files.createTempDirectory("keys-check");
        try {
            File f = new File(dir.toFile(), "keys.vault");
            FakeKeystore ks = new FakeKeystore();
            byte[] data = "{\"secret\":\"token-xyz\"}".getBytes(StandardCharsets.UTF_8), data2 = "{}".getBytes(StandardCharsets.UTF_8);
            KeyBox b = new KeyBox(f, ks);
            ok("no file yet", b.read() == null);
            b.write(data);
            ok("nothing readable on disk", !new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8).contains("token-xyz"));
            b = new KeyBox(f, ks);                                     // the next start, or an updated app
            ok("opens after a restart", Arrays.equals(data, b.read()));
            b.write(data2);
            ok("written over", Arrays.equals(data2, new KeyBox(f, ks).read()));
            eq("one Keystore key for the file", 1, ks.keys.size());
            ok("no half-written file left", !new File(dir.toFile(), "keys.vault.new").exists());
            ok("a box that hasn't read doesn't write over a file", !writes(new KeyBox(f, ks), data));

            byte[] good = Files.readAllBytes(f.toPath());
            byte[] key = ks.keys.remove("k0");                         // the Keystore lost it
            b = new KeyBox(f, ks);
            ok("a lost key says so", lost(b));
            ok("and nothing is written over the file", !writes(b, data) && Arrays.equals(good, Files.readAllBytes(f.toPath())));
            ks.keys.put("k0", key);
            ok("it opens when the key is back", Arrays.equals(data2, b.read()) && writes(b, data2));

            byte[] bad = Files.readAllBytes(f.toPath());
            bad[bad.length - 12] ^= 1;
            Files.write(f.toPath(), bad);
            b = new KeyBox(f, ks);
            ok("a changed file says so", lost(b) && !writes(b, data));
            Files.write(f.toPath(), new byte[0]);
            ok("an emptied file isn't a new phone", lost(b) && !writes(b, data));
            Files.write(f.toPath(), bad);

            b.setAside();
            ok("the person starts over: the old file stays", !f.exists()
                    && Arrays.equals(bad, Files.readAllBytes(new File(dir.toFile(), "keys.vault.old1").toPath())));
            ok("and a new one opens", b.read() == null && writes(b, data) && Arrays.equals(data, new KeyBox(f, ks).read()));
            ok("with a new key, the old one kept", ks.keys.size() == 2);
            b.setAside();
            ok("twice: neither is written over", new File(dir.toFile(), "keys.vault.old2").exists());

            FakeKeystore no = new FakeKeystore();
            no.none = true;
            b = new KeyBox(f, no);
            b.read();
            ok("a phone without a Keystore still keeps its keys", writes(b, data) && Arrays.equals(data, new KeyBox(f, no).read()));
        } finally {
            for (File x : dir.toFile().listFiles()) x.delete();
            dir.toFile().delete();
        }
    }

    public static void main(String[] a) throws Exception {
        file();
        content();
        addresses();
        homes();
        remote();
        migration();
        imports();
        box();
        System.out.println("CHECKS KeysCheck " + run + " " + failed);
        if (failed > 0) System.exit(1);
    }
}
