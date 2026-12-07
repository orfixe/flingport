// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** The modules the person added: their order, config and what was approved, the files and each one's
 *  own data. All in one private folder: list.json, <key>.zip, <key>.json (WidgetRules.key).
 *  Plain Java: test/WidgetCheck.java. */
final class WidgetStore {
    static final int MAX = 12, MAX_DATA = 64 << 10, MAX_CONFIG = 64 << 10;

    /** {"v":1,"module":"MMM-Name","config":{},"height":0,"hosts":[],"permissions":[],"enabled":true}; here also
     *  "bundled": its files come with Flingport, "site": its address in the web view. */
    static final class Item {
        final String module;
        String site;
        boolean bundled, enabled = true;
        int height;                                    // 0: as high as its content
        Map<String, Object> config = new LinkedHashMap<>();
        final Set<String> permissions = new LinkedHashSet<>(), hosts = new LinkedHashSet<>();   // approved

        Item(String module) { this.module = module; }

        /** What it gets: approved, and still asked for by the files there are now. */
        Set<String> granted(WidgetPackage p) { Set<String> s = new LinkedHashSet<>(p.permissions); s.retainAll(permissions); return s; }

        boolean allow(String host) { return WidgetRules.publicName(host) && hosts.size() < WidgetPackage.MAX_HOSTS && hosts.add(host); }
    }

    private final File dir;
    final List<Item> items = new ArrayList<>();

    WidgetStore(File dir) {
        this.dir = dir;
        Map<String, Object> all = WebOsProto.Json.obj(WebOsProto.Json.parse(text(new File(dir, "list.json"))));
        if (!(all.get("widgets") instanceof List)) return;
        for (Object o : (List<?>) all.get("widgets")) {
            Map<String, Object> m = WebOsProto.Json.obj(o);
            Item i = new Item(WebOsProto.Json.str(m, "module"));
            if (!WidgetPackage.validName(i.module) || find(i.module) != null || items.size() >= MAX) continue;
            String site = WebOsProto.Json.str(m, "site");
            i.site = WidgetRules.site(site) ? site : WidgetRules.key(i.module);
            i.bundled = Boolean.TRUE.equals(m.get("bundled"));
            i.enabled = Boolean.TRUE.equals(m.get("enabled"));
            i.height = height(WebOsProto.Json.num(m, "height", 0));
            i.config = WebOsProto.Json.obj(m.get("config"));
            for (String x : strings(m.get("permissions"))) if (WidgetPackage.PERMISSIONS.contains(x)) i.permissions.add(x);
            for (String x : strings(m.get("hosts"))) i.allow(x);
            items.add(i);
        }
    }

    static int height(long h) { return h <= 0 ? 0 : (int) Math.max(40, Math.min(400, h)); }

    private static List<String> strings(Object o) {
        List<String> l = new ArrayList<>();
        if (o instanceof List) for (Object x : (List<?>) o) if (x instanceof String) l.add((String) x);
        return l;
    }

    Item find(String module) { for (Item i : items) if (i.module.equals(module)) return i; return null; }

    void save() throws IOException {
        List<Object> l = new ArrayList<>();
        for (Item i : items) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("v", 1);
            m.put("module", i.module);
            m.put("config", i.config);
            m.put("height", i.height);
            m.put("hosts", new ArrayList<>(i.hosts));
            m.put("permissions", new ArrayList<>(i.permissions));
            m.put("enabled", i.enabled);
            m.put("bundled", i.bundled);
            m.put("site", i.site);
            l.add(m);
        }
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("widgets", l);
        write(new File(dir, "list.json"), WebOsProto.Json.str((Object) m).getBytes(StandardCharsets.UTF_8));
    }

    /** With exactly what the person approved; zip null: it comes with Flingport. The same module again:
     *  new files in the old place, with its config and data; what it may do is approved anew. */
    void add(WidgetPackage p, byte[] zip, Collection<String> permissions, Collection<String> hosts) throws IOException { add(p, zip, permissions, hosts, WidgetCatalog.NONE); }

    /** start: the config and height of a module that is new here. */
    void add(WidgetPackage p, byte[] zip, Collection<String> permissions, Collection<String> hosts, WidgetCatalog.Entry start) throws IOException {
        Item old = find(p.name), n = new Item(p.name);
        if (old == null && items.size() >= MAX) throw new IOException("full");
        n.bundled = zip == null;
        n.site = old == null ? WidgetRules.newSite() : old.site;
        n.config = old != null ? old.config : new LinkedHashMap<>(start.config);
        n.height = old != null ? old.height : start.height;
        for (String x : permissions) if (p.permissions.contains(x)) n.permissions.add(x);
        for (String x : hosts) n.allow(x);
        if (zip != null) write(zipFile(p.name), zip); else zipFile(p.name).delete();
        if (old == null) items.add(n); else items.set(items.indexOf(old), n);
        save();
    }

    void remove(String module) throws IOException {
        Item i = find(module);
        if (i == null) return;
        items.remove(i);
        zipFile(module).delete();
        dataFile(module).delete();
        save();
    }

    void move(int from, int by) throws IOException {
        int to = from + by;
        if (from < 0 || from >= items.size() || to < 0 || to >= items.size()) return;
        java.util.Collections.swap(items, from, to);
        save();
    }

    byte[] zip(String module) throws IOException {
        try (InputStream in = new FileInputStream(zipFile(module))) { return read(in, WidgetPackage.MAX_PACKED); }
    }

    /** Changes whenever this widget has to be started again. */
    String mark(Item i) {
        return i.module + i.site + i.bundled + i.height + i.permissions + i.hosts + WebOsProto.Json.str((Object) i.config) + zipFile(i.module).lastModified();
    }

    private File zipFile(String module) { return new File(dir, WidgetRules.key(module) + ".zip"); }
    private File dataFile(String module) { return new File(dir, WidgetRules.key(module) + ".json"); }
    Data data(String module) { return new Data(dataFile(module)); }

    /** flingport.store: one widget's own values, 64 KiB as JSON. */
    static final class Data {
        private final File file;
        private Map<String, Object> values;

        Data(File file) { this.file = file; }

        private Map<String, Object> values() {
            if (values == null) values = WebOsProto.Json.obj(WebOsProto.Json.parse(text(file)));
            return values;
        }

        synchronized Object get(String k) { return values().get(k); }

        /** null when saved, else the error; a null value removes the key. */
        synchronized String set(String k, Object v) {
            Map<String, Object> n = new LinkedHashMap<>(values());
            if (v == null) n.remove(k); else n.put(k, v);
            byte[] b = WebOsProto.Json.str((Object) n).getBytes(StandardCharsets.UTF_8);
            if (b.length > MAX_DATA) return "quota";
            try { write(file, b); } catch (IOException e) { return "storage"; }
            values = n;
            return null;
        }
    }

    // ------------------------------------------------------------ files

    private static String text(File f) {
        try (InputStream in = new FileInputStream(f)) { return new String(read(in, 2 << 20), StandardCharsets.UTF_8); }
        catch (IOException e) { return null; }
    }

    /** Everything, or an IOException when there is more than max. */
    static byte[] read(InputStream in, int max) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[1 << 14];
        for (int n; (n = in.read(buf)) > 0; ) {
            if (out.size() + n > max) throw new IOException("big");
            out.write(buf, 0, n);
        }
        return out.toByteArray();
    }

    private static void write(File f, byte[] b) throws IOException {
        File d = f.getParentFile(), tmp = new File(d, f.getName() + ".new");
        if (!d.isDirectory() && !d.mkdirs()) throw new IOException("folder");
        try (FileOutputStream o = new FileOutputStream(tmp)) { o.write(b); o.getFD().sync(); }
        java.nio.file.Files.move(tmp.toPath(), f.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    }
}
