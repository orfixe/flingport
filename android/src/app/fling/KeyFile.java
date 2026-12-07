// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.text.Normalizer;
import java.util.Arrays;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;

import javax.crypto.AEADBadTagException;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** The *.flingkeys file: TV keys moved from one Flingport to another (phone, PC, Mac), always under
 *  a passphrase; the same format on every platform.
 *
 *    {"format":"flingport-keys","v":1,"kdf":"PBKDF2-HMAC-SHA256","iter":600000,"salt":…,"nonce":…,"data":…}
 *
 *  AES-256-GCM, AAD "flingport-keys:1", the 16-byte tag after the ciphertext, base64 with padding,
 *  the passphrase in UTF-8 after NFC. GCM can't tell a wrong passphrase from a changed file, so
 *  AUTH means either. Plain Java (no Android): test/KeysCheck.java runs it on a computer. */
final class KeyFile {
    private KeyFile() {}

    static final int ITER = 600_000, ITER_MIN = 100_000, ITER_MAX = 5_000_000;
    static final int MAX_FILE = 4 * 1024 * 1024, MIN_PASS = 8;
    private static final String FORMAT = "flingport-keys", KDF = "PBKDF2-HMAC-SHA256";
    private static final byte[] AAD = "flingport-keys:1".getBytes(StandardCharsets.US_ASCII);

    enum Why { SHORT, SIZE, FORMAT, VERSION, AUTH }

    static final class Bad extends IOException {
        final Why why;
        Bad(Why why) { super("flingkeys: " + why); this.why = why; }
    }

    private static String nfc(String pass) { return Normalizer.normalize(pass, Normalizer.Form.NFC); }

    static boolean longEnough(String pass) {
        String p = nfc(pass);
        return p.codePointCount(0, p.length()) >= MIN_PASS;
    }

    private static SecretKeySpec key(String pass, byte[] salt, int iter) throws Exception {
        PBEKeySpec spec = new PBEKeySpec(nfc(pass).toCharArray(), salt, iter, 256);
        try { return new SecretKeySpec(SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded(), "AES"); }
        finally { spec.clearPassword(); }
    }

    /** The content (KeyBook.export) → the bytes of a file. Slow on purpose: off the main thread. */
    static byte[] seal(Map<String, Object> content, String pass, int iter) throws Exception {
        if (!longEnough(pass)) throw new Bad(Why.SHORT);
        SecureRandom r = new SecureRandom();
        byte[] salt = new byte[16], nonce = new byte[12];
        r.nextBytes(salt);
        r.nextBytes(nonce);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, key(pass, salt, iter), new GCMParameterSpec(128, nonce));
        c.updateAAD(AAD);
        byte[] data = c.doFinal(WebOsProto.Json.str(content).getBytes(StandardCharsets.UTF_8));
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("format", FORMAT);
        m.put("v", 1);
        m.put("kdf", KDF);
        m.put("iter", iter);
        m.put("salt", b64(salt));
        m.put("nonce", b64(nonce));
        m.put("data", b64(data));
        byte[] out = WebOsProto.Json.str(m).getBytes(StandardCharsets.UTF_8);
        if (out.length > MAX_FILE) throw new Bad(Why.SIZE);
        return out;
    }

    /** The header alone, before a passphrase is asked for: throws when this isn't such a file. */
    static Map<String, Object> head(byte[] file) throws Bad {
        if (file.length > MAX_FILE) throw new Bad(Why.SIZE);
        String s = new String(file, StandardCharsets.UTF_8);
        if (s.startsWith("﻿")) s = s.substring(1);
        Map<String, Object> m = WebOsProto.Json.obj(WebOsProto.Json.parse(s));
        if (!FORMAT.equals(m.get("format"))) throw new Bad(Why.FORMAT);
        if (!Long.valueOf(1).equals(m.get("v")) || !KDF.equals(m.get("kdf"))) throw new Bad(Why.VERSION);
        Object n = m.get("iter");
        if (!(n instanceof Long) || (Long) n < ITER_MIN || (Long) n > ITER_MAX) throw new Bad(Why.FORMAT);
        if (unb64(m.get("salt")).length != 16 || unb64(m.get("nonce")).length != 12) throw new Bad(Why.FORMAT);
        if (unb64(m.get("data")).length < 16) throw new Bad(Why.FORMAT);
        return m;
    }

    /** The bytes of a file → its content, not checked yet (KeyBook.fromFile does). Slow: off the main thread. */
    static Map<String, Object> open(byte[] file, String pass) throws Exception {
        Map<String, Object> m = head(file);
        if (pass.isEmpty()) throw new Bad(Why.AUTH);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, key(pass, unb64(m.get("salt")), (int) (long) (Long) m.get("iter")),
                new GCMParameterSpec(128, unb64(m.get("nonce"))));
        c.updateAAD(AAD);
        byte[] plain;
        try { plain = c.doFinal(unb64(m.get("data"))); }
        catch (AEADBadTagException e) { throw new Bad(Why.AUTH); }
        Object o = WebOsProto.Json.parse(new String(plain, StandardCharsets.UTF_8));
        Arrays.fill(plain, (byte) 0);
        if (!(o instanceof Map)) throw new Bad(Why.FORMAT);
        return WebOsProto.Json.obj(o);
    }

    static String b64(byte[] b) { return Base64.getEncoder().encodeToString(b); }

    /** Standard base64 with its padding, nothing else (Java alone would take it without). */
    static byte[] unb64(Object o) throws Bad {
        if (!(o instanceof String) || ((String) o).length() % 4 != 0) throw new Bad(Why.FORMAT);
        try { return Base64.getDecoder().decode((String) o); }
        catch (IllegalArgumentException e) { throw new Bad(Why.FORMAT); }
    }
}
