// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.LinkedHashMap;
import java.util.Map;

/** The Home Assistant token in an encrypted file of its own (KeyBox, the protection of the TVs' keys).
 *  Not inside keys.vault: a .flingkeys export is made from that one, and a token must work when the
 *  TVs' keys don't open. A file that doesn't open is replaced when the person pastes a new token or
 *  presses Forget: unlike a TV's key, a token is easy to make again. */
final class ClimateSecrets implements ClimateHub.Secrets {
    private final File file;
    private final KeyBox box;

    ClimateSecrets(File file, KeyBox.Lock lock) {
        this.file = file;
        box = new KeyBox(file, lock);
    }

    /** null: no file. */
    private Map<String, Object> all() throws IOException {
        byte[] b = box.read();
        if (b == null) return null;
        Object o = WebOsProto.Json.parse(new String(b, StandardCharsets.UTF_8));
        if (!(o instanceof Map)) throw box.damaged(new IOException("not a list of secrets"));
        return new LinkedHashMap<>(WebOsProto.Json.obj(o));
    }

    private void drop() throws IOException {
        Files.deleteIfExists(file.toPath());
        box.setAside();                                            // no file any more: the next write makes a new key
    }

    @Override public synchronized String get(String name) throws IOException {
        Map<String, Object> m = all();
        Object v = m == null ? null : m.get(name);
        return v instanceof String ? (String) v : null;
    }

    @Override public synchronized void set(String name, String value) throws IOException {
        Map<String, Object> m;
        try { m = all(); } catch (IOException e) { drop(); m = null; }
        if (m == null) m = new LinkedHashMap<>();
        m.put(name, value);
        box.write(WebOsProto.Json.str(m).getBytes(StandardCharsets.UTF_8));
    }

    /** The file stays, without the secret: its key in Android Keystore is used again. */
    @Override public synchronized void delete(String name) throws IOException {
        Map<String, Object> m;
        try { m = all(); } catch (IOException e) { drop(); return; }
        if (m == null || m.remove(name) == null) return;
        box.write(WebOsProto.Json.str(m).getBytes(StandardCharsets.UTF_8));
    }
}
