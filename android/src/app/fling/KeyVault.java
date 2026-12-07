// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.Key;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** The keys TVs know this phone by, in one file: files/keys.vault (KeyBook inside KeyBox), encrypted
 *  with a key that never leaves Android Keystore. That key belongs to the installed app: an update
 *  keeps it, uninstalling or "Clear storage" deletes it together with the file.
 *
 *  The first run copies what versions up to 0.10.9 kept in files/adbkey, files/client.* and the
 *  settings files "atv", "samsung", "webos", "yt-lounge". They stay (an older version still finds
 *  them) until the person resets or forgets that key.
 *
 *  When the file doesn't open (a cloning app copied it to another phone, the Keystore was wiped),
 *  nothing is made in its place: read() gives the fallback, edit() and need() throw Unavailable, and
 *  KeysActivity offers the repairs. Any thread; the pins' lock (Tls) is only ever taken inside this one. */
final class KeyVault {
    private KeyVault() {}

    /** The keys are there but can't be opened; the message is for the person. */
    static final class Unavailable extends IOException {
        Unavailable(Throwable why) { super(message(), why); }
        static String message() { return L.t("Ключи телевизоров не открываются."); }
    }

    private static final Object LOCK = new Object();
    private static final long AGAIN_MS = 3000;
    private static KeyBox box;
    private static KeyBook book;
    private static KeyBox.Lost lost;
    private static long lostAt;
    /** Changes with every edit: what was made from the keys (Adb) is read again. */
    static volatile int epoch;

    interface Read<T> { T of(KeyBook b); }
    interface Edit { void on(KeyBook b) throws IOException; }

    private static KeyBook open(Context c) throws Unavailable {
        if (book != null) return book;
        if (lost != null && SystemClock.elapsedRealtime() - lostAt < AGAIN_MS) throw new Unavailable(lost);
        if (box == null) box = new KeyBox(new File(c.getApplicationContext().getFilesDir(), "keys.vault"), new Keystore());
        try {
            byte[] b = box.read();
            KeyBook k;
            if (b == null) {
                k = KeyBook.migrate(old(c));
                try { box.write(k.bytes()); }                      // not written: copied again next time
                catch (IOException e) { Diag.log("keys", "not saved: " + e); }
                Diag.log("keys", "new key file: " + k.tvs.size() + " TVs");
            } else {
                try { k = KeyBook.fromBytes(b); } catch (IOException e) { throw box.damaged(e); }
            }
            lost = null;
            return book = k;
        } catch (KeyBox.Lost e) {                                  // the Keystore can also be busy: tried again
            if (lost == null) Diag.log("keys", e.getMessage());
            lost = e;
            lostAt = SystemClock.elapsedRealtime();
            throw new Unavailable(e);
        }
    }

    static <T> T read(Context c, T fallback, Read<T> r) {
        synchronized (LOCK) {
            try { return r.of(open(c)); } catch (Unavailable e) { return fallback; }
        }
    }

    /** The same where the person must hear why there are no keys. */
    static <T> T need(Context c, Read<T> r) throws Unavailable {
        synchronized (LOCK) { return r.of(open(c)); }
    }

    /** On a copy that counts only once it is on disk. */
    static void edit(Context c, Edit e) throws IOException {
        synchronized (LOCK) {
            KeyBook k = open(c).copy();
            e.on(k);
            box.write(k.bytes());
            book = k;
            epoch++;
        }
    }

    /** An edit nobody waits for (the TV paired, the TV gave a new token): a failure goes to the log. */
    static void keep(Context c, Edit e) {
        try { edit(c, e); } catch (IOException x) { Diag.log("keys", "not kept: " + x); }
    }

    /** The same protection for a file that is not the TVs' keys (ClimateSecrets). */
    static KeyBox.Lock lock() { return new Keystore(); }

    static boolean broken(Context c) {
        synchronized (LOCK) {
            try { open(c); return false; } catch (Unavailable e) { return true; }
        }
    }

    /** "Start with new keys", after the person chose it: the file that doesn't open stays under another
     *  name; the keys of an older version, if they are still here, are copied again. */
    static void startOver(Context c) throws IOException {
        synchronized (LOCK) {
            if (book != null) return;                              // it opens after all
            if (box == null) broken(c);
            box.setAside();
            lost = null;
            open(c);
            epoch++;
        }
    }

    /** A TV said who it is (mDNS, its own description): its keys follow it to this address, and another
     *  TV's keys leave it. kv: kind, value, … (KeyBook.norm). Off the main thread. */
    static void observe(Context c, String host, String name, String... kv) {
        Map<String, String> ids = new java.util.HashMap<>();
        for (int i = 0; i + 1 < kv.length; i += 2) if (kv[i + 1] != null) ids.put(kv[i], kv[i + 1]);
        Tls.init(c);
        synchronized (LOCK) {
            try {
                KeyBook k = open(c);
                if (!k.observe(host, ids, name, Tls.BY_HOST)) return;
                box.write(k.bytes());
            } catch (IOException e) { Diag.log("keys", "observe: " + e); }
        }
    }

    // ------------------------------------------------------------ what the old places hold

    private static byte[] file(Context c, String name) {
        File f = new File(c.getFilesDir(), name);
        try { return f.exists() ? Files.readAllBytes(f.toPath()) : null; }
        catch (IOException e) { Diag.log("keys", name + ": " + e); return null; }
    }

    private static SharedPreferences prefs(Context c, String name) { return c.getSharedPreferences(name, Context.MODE_PRIVATE); }

    private static KeyBook.Old old(Context c) {
        KeyBook.Old o = new KeyBook.Old();
        o.adb = file(c, "adbkey");
        o.atvKey = file(c, "client.key");
        o.atvCert = file(c, "client.crt");
        o.atv = prefs(c, "atv").getAll();
        o.samsung = prefs(c, "samsung").getAll();
        o.webos = prefs(c, "webos").getAll();
        o.yt = prefs(c, "yt-lounge").getAll();
        SharedPreferences p = prefs(c, "fling");
        try {
            JSONArray a = new JSONArray(p.getString("manual", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject t = a.getJSONObject(i);
                o.names.put(t.optString("host"), t.optString("name"));
            }
        } catch (Exception ignored) {}
        if (p.getString("host", null) != null && p.getString("name", null) != null) o.names.put(p.getString("host", null), p.getString("name", null));
        return o;
    }

    /** The person reset or forgot something: its old copy goes too, or "start over" would bring it back. */
    static void dropOld(Context c, String prefsName, String prefix, java.util.function.Predicate<String> which) {
        SharedPreferences p = prefs(c, prefsName);
        SharedPreferences.Editor e = p.edit();
        for (String k : p.getAll().keySet()) if (k.startsWith(prefix) && which.test(k.substring(prefix.length()))) e.remove(k);
        e.apply();
    }

    static void dropOldFiles(Context c, String... names) {
        //noinspection ResultOfMethodCallIgnored
        for (String n : names) new File(c.getFilesDir(), n).delete();
    }

    /** Settings → Keys: forget what one TV gave (`t` from a read). */
    static void forget(Context c, KeyBook.Tv t) throws IOException {
        final List<String> ips = new ArrayList<>(t.ips);
        edit(c, b -> {
            for (KeyBook.Tv x : b.tvs) if (x.ids.equals(t.ids) && x.ips.equals(t.ips)) { b.forget(x); break; }
        });
        for (String ip : ips) Tls.forget(ip);
        dropOld(c, "atv", "paired_", ips::contains);
        dropOld(c, "samsung", "token_", k -> ips.contains(k) || t.ids.containsValue(KeyBook.norm("mac", k)));
        dropOld(c, "webos", "key_", k -> ips.contains(k) || t.ids.containsValue(KeyBook.norm("uuid", k)));
    }

    // ------------------------------------------------------------ Android Keystore

    private static final class Keystore implements KeyBox.Lock {
        private static final byte[] AAD = "flingport-vault:1".getBytes(StandardCharsets.US_ASCII);

        private static KeyStore store() throws Exception {
            KeyStore s = KeyStore.getInstance("AndroidKeyStore");
            s.load(null);
            return s;
        }

        /** Never an old name: the key of a file set aside stays as well. */
        @Override public String create() throws Exception {
            String name = "flingport-keys-" + Long.toString(System.currentTimeMillis(), 36);
            KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            g.init(new KeyGenParameterSpec.Builder(name, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256).build());                     // no screen lock needed: a new lock doesn't void it
            g.generateKey();
            open(name, seal(name, new byte[]{1}));                 // a Keystore that makes keys it can't use: not used
            return name;
        }

        private static SecretKey key(String name) throws Exception {
            Key k = store().getKey(name, null);
            if (k == null) throw new IOException("no such key in Android Keystore");
            return (SecretKey) k;
        }

        @Override public byte[][] seal(String name, byte[] plain) throws Exception {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, key(name));                // the Keystore picks the nonce
            c.updateAAD(AAD);
            byte[] data = c.doFinal(plain);
            return new byte[][]{c.getIV(), data};
        }

        private void open(String name, byte[][] s) throws Exception { open(name, s[0], s[1]); }

        @Override public byte[] open(String name, byte[] iv, byte[] data) throws Exception {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, key(name), new GCMParameterSpec(128, iv));
            c.updateAAD(AAD);
            return c.doFinal(data);
        }
    }
}
