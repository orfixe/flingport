// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.LinkedHashMap;
import java.util.Map;

/** One encrypted file in the app's own folder: {"v":1,"key":…,"iv":…,"data":…}. "key" names the key
 *  in Android Keystore that opens it ("" on a phone whose Keystore makes no keys: then only the
 *  app's private folder protects it).
 *
 *  A file that doesn't open is never written over: read() throws Lost and write() refuses until
 *  the person decides (setAside keeps the old file under another name). Plain Java: the Keystore
 *  is behind Lock, test/KeysCheck.java has one of its own. */
final class KeyBox {
    interface Lock {
        /** A new key; its name. Throws when the phone can't make one. */
        String create() throws Exception;
        /** {iv, ciphertext and tag} */
        byte[][] seal(String key, byte[] plain) throws Exception;
        byte[] open(String key, byte[] iv, byte[] data) throws Exception;
    }

    /** The file is there and doesn't open: its key is gone, or the file is damaged. */
    static final class Lost extends IOException {
        Lost(Throwable why) { super("the key file doesn't open: " + why, why); }
    }

    private final File file;
    private final Lock lock;
    private String key;                                            // null: no file yet
    private boolean lost;

    KeyBox(File file, Lock lock) { this.file = file; this.lock = lock; }

    /** What is inside; null when there is no file yet. */
    byte[] read() throws Lost {
        lost = false;
        if (!file.exists()) { key = null; return null; }
        try {
            Object o = WebOsProto.Json.parse(new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
            Map<String, Object> m = WebOsProto.Json.obj(o);
            if (!Long.valueOf(1).equals(m.get("v")) || !(m.get("key") instanceof String)) throw new IOException("not a key file");
            String k = (String) m.get("key");
            byte[] data = KeyFile.unb64(m.get("data"));
            byte[] plain = k.isEmpty() ? data : lock.open(k, KeyFile.unb64(m.get("iv")), data);
            key = k;
            return plain;
        } catch (Exception e) {
            lost = true;
            throw new Lost(e);
        }
    }

    /** What opened isn't a key book: as lost as a file that didn't open. */
    Lost damaged(Throwable why) { lost = true; return new Lost(why); }

    /** Written whole or not at all (a new file takes the old one's place). */
    void write(byte[] plain) throws IOException {
        if (lost) throw new IOException("the old key file doesn't open: not written over");
        if (key == null) {
            if (file.exists()) throw new IOException("read the key file first");
            try { key = lock.create(); } catch (Exception e) { key = ""; }
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("v", 1);
        m.put("key", key);
        if (key.isEmpty()) m.put("data", KeyFile.b64(plain));
        else try {
            byte[][] s = lock.seal(key, plain);
            m.put("iv", KeyFile.b64(s[0]));
            m.put("data", KeyFile.b64(s[1]));
        } catch (Exception e) {
            throw new IOException("Keystore: " + e, e);
        }
        File dir = file.getParentFile(), tmp = new File(dir, file.getName() + ".new");
        try (FileOutputStream o = new FileOutputStream(tmp)) {
            o.write(WebOsProto.Json.str(m).getBytes(StandardCharsets.UTF_8));
            o.getFD().sync();
        }
        Files.move(tmp.toPath(), file.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    }

    /** "Start with new keys": the file that doesn't open stays, under another name. */
    void setAside() throws IOException {
        if (file.exists()) {
            File to;
            int i = 1;
            do to = new File(file.getParentFile(), file.getName() + ".old" + i++); while (to.exists());
            Files.move(file.toPath(), to.toPath());
        }
        key = null;                                                // the next write makes a new key: the old one stays too
        lost = false;
    }
}
