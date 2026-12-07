// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.Inflater;

/** A MagicMirror² module's files, checked. The zip is never unpacked to disk: files are read from
 *  memory by their exact name, so no name in it can reach anything else. The central directory is
 *  the only list of entries that counts (java.util.zip doesn't show links). node_helper.js, the
 *  module's server part, is never run. Plain Java: test/WidgetCheck.java. */
final class WidgetPackage {
    static final int MAX_PACKED = 5 << 20, MAX_UNPACKED = 20 << 20, MAX_FILES = 200, MAX_HOSTS = 16;
    static final List<String> PERMISSIONS = Collections.unmodifiableList(Arrays.asList(
            "state", "keys", "volume", "launch", "climate", "climate.set"));

    /** Why a file was refused: a code for WidgetSettings' texts, and what exactly. */
    static final class Bad extends Exception {
        final String code;
        Bad(String code, String detail) { super(code + ": " + detail); this.code = code; }
    }

    final String name;
    /** Asked for in package.json {"flingport":{"permissions":[…]}}; nothing without that block. */
    final Set<String> permissions;
    /** Found in the source: suggestions only. */
    final Set<String> hosts;
    final boolean needsServer;
    private final Map<String, byte[]> files;

    private WidgetPackage(Map<String, byte[]> files) throws Bad {
        this.files = files;
        name = moduleName(files);
        needsServer = files.containsKey("node_helper.js");
        Map<String, Object> pkg = WebOsProto.Json.obj(WebOsProto.Json.parse(text("package.json")));
        Map<String, Object> own = WebOsProto.Json.obj(pkg.get("flingport"));
        Set<String> p = new LinkedHashSet<>();
        if (own.get("permissions") instanceof List)
            for (Object x : (List<?>) own.get("permissions")) {
                if (!PERMISSIONS.contains(x)) throw new Bad("newer", "permission");   // never approve what can't be explained
                p.add((String) x);
            }
        permissions = Collections.unmodifiableSet(p);
        Set<String> h = new LinkedHashSet<>();
        if (own.get("hosts") instanceof List)
            for (Object x : (List<?>) own.get("hosts")) if (x instanceof String && WidgetRules.publicName((String) x)) h.add((String) x);
        for (String f : files.keySet())
            if (f.matches("(?i).*\\.(js|mjs|css|html?|njk)") && !f.equals("node_helper.js") && !f.matches("(?i)(.*/)?(node_modules|tests?)/.*"))
                for (String x : hostsIn(f.matches("(?i).*(js|css)") ? COMMENT.matcher(text(f)).replaceAll(" ") : text(f))) if (!LINKS.contains(x)) h.add(x);
        hosts = Collections.unmodifiableSet(first(h));
    }

    private static Set<String> first(Set<String> in) {
        Set<String> out = new LinkedHashSet<>();
        for (String x : in) if (out.size() < MAX_HOSTS) out.add(x);
        return out;
    }

    /** A link in a comment is no reason to connect; "https://" isn't a comment. */
    private static final Pattern COMMENT = Pattern.compile("(?s)/\\*.*?\\*/|(?<![:\"'`\\\\])//[^\\n]*");
    private static final List<String> LINKS = Arrays.asList("www.w3.org", "github.com");

    private static final Pattern URL = Pattern.compile("https://([A-Za-z0-9.-]{4,253})");

    /** The public https hosts a text names. */
    static Set<String> hostsIn(String s) {
        Set<String> out = new LinkedHashSet<>();
        Matcher m = URL.matcher(s == null ? "" : s);
        while (m.find() && out.size() < MAX_HOSTS) {
            String h = m.group(1).toLowerCase(Locale.ROOT).replaceAll("\\.+$", "");
            if (WidgetRules.publicName(h)) out.add(h);
        }
        return out;
    }

    /** The file with exactly this name, else null. */
    byte[] file(String n) { return files.get(n); }

    private String text(String n) {
        byte[] b = files.get(n);
        String s = b == null ? null : new String(b, StandardCharsets.UTF_8);
        return s != null && s.startsWith("﻿") ? s.substring(1) : s;
    }

    /** The module's own defaults as far as they are plain values: what the config editor starts with. */
    Map<String, Object> defaults() { return JsLiteral.defaults(text(name + ".js")); }

    // ------------------------------------------------------------ which module

    private static final Pattern REGISTER = Pattern.compile("\\bModule\\s*\\.\\s*register\\s*\\(\\s*(?:([\"'`])([^\"'`\\n]{1,100})\\1)?");

    static boolean validName(String n) { return n != null && n.matches("[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}"); }

    /** From Module.register("Name") in Name.js; from the file's name when the call uses a variable. */
    private static String moduleName(Map<String, byte[]> files) throws Bad {
        String byFile = null;
        for (Map.Entry<String, byte[]> e : files.entrySet()) {
            String f = e.getKey();
            if (f.indexOf('/') >= 0 || !f.endsWith(".js") || f.equals("node_helper.js")) continue;
            String base = f.substring(0, f.length() - 3);
            Matcher m = REGISTER.matcher(new String(e.getValue(), StandardCharsets.UTF_8));
            while (m.find()) {
                if (m.group(2) == null) { if (validName(base) && byFile == null) byFile = base; continue; }
                if (m.group(2).equals(base) && validName(base)) return base;
            }
        }
        if (byFile != null) return byFile;
        throw new Bad("module", "no Module.register");
    }

    // ------------------------------------------------------------ files

    /** A folder of files (the modules that come with Flingport): the same checks as for a zip. */
    static WidgetPackage of(Map<String, byte[]> in) throws Bad {
        Set<String> seen = new HashSet<>();
        long total = 0;
        for (Map.Entry<String, byte[]> e : in.entrySet()) {
            checkName(e.getKey(), seen);
            total += e.getValue().length;
        }
        if (in.size() > MAX_FILES || total > MAX_UNPACKED) throw new Bad("big", "folder");
        return new WidgetPackage(new LinkedHashMap<>(in));
    }

    private static void checkName(String n, Set<String> seen) throws Bad {
        if (n.isEmpty() || n.length() > 200 || n.startsWith("/") || n.indexOf('\\') >= 0 || n.indexOf(':') >= 0)
            throw new Bad("path", WidgetRules.plain(n, 80));
        for (int i = 0; i < n.length(); i++)
            if (n.charAt(i) < 0x20 || n.charAt(i) == 0x7f || n.charAt(i) == 0xFFFD) throw new Bad("path", "characters");
        for (String part : n.split("/", -1))
            if (part.isEmpty() || part.equals(".") || part.equals("..")) throw new Bad("path", WidgetRules.plain(n, 80));
        if (!seen.add(n.toLowerCase(Locale.ROOT))) throw new Bad("path", "twice: " + WidgetRules.plain(n, 80));
    }

    static WidgetPackage zip(byte[] z) throws Bad {
        if (z.length > MAX_PACKED) throw new Bad("big", "packed");
        try {
            return new WidgetPackage(unwrap(entries(z)));
        } catch (IndexOutOfBoundsException | java.util.zip.DataFormatException e) {
            throw new Bad("zip", "broken");
        }
    }

    /** One folder around everything (GitHub's "Download ZIP"): what is in it is the module. */
    private static Map<String, byte[]> unwrap(Map<String, byte[]> in) {
        String top = null;
        for (String n : in.keySet()) {
            if (n.startsWith("__MACOSX/")) continue;
            int s = n.indexOf('/');
            if (s < 0 || top != null && !n.startsWith(top)) return in;
            top = n.substring(0, s + 1);
        }
        if (top == null) return in;
        Map<String, byte[]> out = new LinkedHashMap<>();
        for (Map.Entry<String, byte[]> e : in.entrySet())
            if (e.getKey().startsWith(top)) out.put(e.getKey().substring(top.length()), e.getValue());
        return out;
    }

    private static Map<String, byte[]> entries(byte[] z) throws Bad, java.util.zip.DataFormatException {
        int end = -1;
        for (int i = z.length - 22; i >= 0 && i >= z.length - 22 - 0xffff; i--)
            if (u32(z, i) == 0x06054b50L && i + 22 + u16(z, i + 20) == z.length) { end = i; break; }
        if (end < 0) throw new Bad("zip", "not a zip");
        int count = u16(z, end + 10);
        long at = u32(z, end + 16);
        if (u16(z, end + 4) != 0 || u16(z, end + 8) != count || count == 0xffff || at + u32(z, end + 12) > end) throw new Bad("zip", "directory");
        if (count > 2 * MAX_FILES) throw new Bad("big", "entries");
        Map<String, byte[]> out = new LinkedHashMap<>();
        Set<String> seen = new HashSet<>();
        long total = 0;
        int p = (int) at;
        for (int i = 0; i < count; i++) {
            if (u32(z, p) != 0x02014b50L) throw new Bad("zip", "directory");
            int flags = u16(z, p + 8), method = u16(z, p + 10);
            long crc = u32(z, p + 16), packed = u32(z, p + 20), size = u32(z, p + 24), attr = u32(z, p + 38), local = u32(z, p + 42);
            int nameLen = u16(z, p + 28);
            if (p + 46 + nameLen > end) throw new Bad("zip", "directory");
            String n = new String(z, p + 46, nameLen, StandardCharsets.UTF_8);
            p += 46 + nameLen + u16(z, p + 30) + u16(z, p + 32);
            int type = (int) (attr >>> 16) & 0xF000;
            if (type != 0 && type != 0x8000 && type != 0x4000) throw new Bad("link", WidgetRules.plain(n, 80));
            if (n.endsWith("/") || type == 0x4000) {
                checkName(n.endsWith("/") ? n.substring(0, n.length() - 1) : n, seen);
                continue;
            }
            checkName(n, seen);
            if (out.size() >= MAX_FILES) throw new Bad("big", "files");
            if ((flags & 1) != 0 || method != 0 && method != 8) throw new Bad("zip", "method");
            if (size > MAX_UNPACKED - total) throw new Bad("big", "unpacked");
            if (local + 30 > z.length || u32(z, (int) local) != 0x04034b50L) throw new Bad("zip", "entry");
            long data = local + 30 + u16(z, (int) local + 26) + u16(z, (int) local + 28);
            if (data + packed > z.length) throw new Bad("zip", "entry");
            byte[] b = method == 0 ? Arrays.copyOfRange(z, (int) data, (int) (data + packed)) : inflate(z, (int) data, (int) packed, (int) size);
            CRC32 c = new CRC32();
            c.update(b);
            if (b.length != size || c.getValue() != crc) throw new Bad("zip", "entry");
            total += size;
            out.put(n, b);
        }
        return out;
    }

    /** Never more than the size the directory gives (already within the limit), whatever the data holds. */
    private static byte[] inflate(byte[] z, int at, int len, int size) throws Bad, java.util.zip.DataFormatException {
        Inflater inf = new Inflater(true);
        try {
            inf.setInput(z, at, len);
            ByteArrayOutputStream out = new ByteArrayOutputStream(Math.min(size, 1 << 16));
            byte[] buf = new byte[1 << 13];
            while (!inf.finished()) {
                int n = inf.inflate(buf);
                if (n == 0 && !inf.finished() && (inf.needsInput() || inf.needsDictionary())) throw new Bad("zip", "entry");
                if (out.size() + n > size) throw new Bad("big", "more than it says");
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        } finally {
            inf.end();
        }
    }

    private static int u16(byte[] b, int i) { return b[i] & 0xff | (b[i + 1] & 0xff) << 8; }
    private static long u32(byte[] b, int i) { return u16(b, i) | (long) u16(b, i + 2) << 16; }
}
