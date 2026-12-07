// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.webkit.WebStorage;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.TextView;

import androidx.webkit.WebStorageCompat;
import androidx.webkit.WebViewFeature;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** The widgets on the main screen: a card each, under the remote. With no widget added nothing of
 *  Android's web view is even loaded. Main thread. */
final class WidgetsPanel {
    /** What a widget may do on the TV (its permission and rate are checked already): null, or an error code. */
    interface Tv {
        String key(int code);
        String volume(int level);
        String launch(String url);
    }

    final LinearLayout box;
    private final Activity act;
    private final Ui ui;
    private final Tv tv;
    private final Handler main = new Handler(Looper.getMainLooper());
    private WidgetStore store;
    private final List<Card> cards = new ArrayList<>();
    private final Set<WidgetProvider> open = new HashSet<>();
    private boolean shown, motion;
    private String state = "null";
    /** Widgets that don't start by themselves: Flingport crashed while they ran. Otherwise one bad widget could
     *  end the app at every start, and Settings, where it can be removed, would be out of reach. */
    private static Set<String> held;
    private static final Map<String, Integer> heights = new HashMap<>();   // the last fit: no jump when the screen is built again

    WidgetsPanel(Activity act, Ui ui, Tv tv) {
        this.act = act;
        this.ui = ui;
        this.tv = tv;
        box = ui.col();
        box.setVisibility(View.GONE);
    }

    // ------------------------------------------------------------ files

    static File dir(Context c) { return new File(c.getFilesDir(), "widgets"); }

    /** The modules that come with Flingport: desktop/mm/modules, put into the assets by build.gradle.kts. */
    static List<String> bundled(Context c) {
        List<String> out = new ArrayList<>();
        try {
            for (String m : c.getAssets().list("mm-modules"))
                if (java.util.Arrays.asList(c.getAssets().list("mm-modules/" + m)).contains(m + ".js")) out.add(m);
        } catch (IOException ignored) {}
        out.sort((a, b) -> title(c, a).compareToIgnoreCase(title(c, b)));
        return out;
    }

    private static Map<String, WidgetCatalog.Entry> catalog;
    private static String catalogLang;

    /** What a module that comes with Flingport starts with. Main thread. */
    static WidgetCatalog.Entry start(Context c, String module) {
        String lang = L.english() ? "en" : "ru";
        if (!lang.equals(catalogLang)) {
            String s = null;
            try (InputStream in = c.getAssets().open("mm-modules/catalog.json")) { s = new String(WidgetStore.read(in, 1 << 20), java.nio.charset.StandardCharsets.UTF_8); }
            catch (IOException ignored) {}
            catalog = WidgetCatalog.read(s, lang);
            catalogLang = lang;
        }
        return catalog.getOrDefault(module, WidgetCatalog.NONE);
    }

    static WidgetPackage load(Context c, WidgetStore s, WidgetStore.Item i) throws IOException, WidgetPackage.Bad {
        return i.bundled ? asset(c, i.module) : WidgetPackage.zip(s.zip(i.module));
    }

    static WidgetPackage asset(Context c, String module) throws IOException, WidgetPackage.Bad {
        Map<String, byte[]> files = new LinkedHashMap<>();
        read(c, "mm-modules/" + module, "", files);
        return WidgetPackage.of(files);
    }

    private static void read(Context c, String at, String name, Map<String, byte[]> into) throws IOException {
        String[] l = c.getAssets().list(at);
        if (l == null || l.length == 0) {
            try (InputStream in = c.getAssets().open(at)) { into.put(name, WidgetStore.read(in, WidgetPackage.MAX_UNPACKED)); }
            return;
        }
        for (String x : l) read(c, at + "/" + x, name.isEmpty() ? x : name + "/" + x, into);
    }

    /** assets/mm: only what WidgetRules.site lets through asks for a name here. */
    private static WidgetRules.Runtime runtime(Context c) {
        final android.content.res.AssetManager a = c.getApplicationContext().getAssets();
        return n -> {
            try (InputStream in = a.open(n.equals("bridge.js") ? "mm-bridge/bridge.js" : "mm/" + n)) { return WidgetStore.read(in, WidgetPackage.MAX_UNPACKED); }
            catch (IOException e) { return null; }
        };
    }

    /** A removed widget's data in the web view. Where that can't delete localStorage of one site, it stays on the
     *  phone, out of reach of every other widget (WidgetRules.newSite), until the last widget goes. */
    static void forget(String site, boolean last) {
        try {
            WebStorage w = WebStorage.getInstance();
            if (WebViewFeature.isFeatureSupported(WebViewFeature.DELETE_BROWSING_DATA)) WebStorageCompat.deleteBrowsingDataForSite(w, WidgetRules.origin(site), () -> {});
            else if (last) w.deleteAllData();
            else w.deleteOrigin(WidgetRules.origin(site));
        } catch (RuntimeException ignored) {}                            // no web view: nothing kept
    }

    // ------------------------------------------------------------ on the screen

    /** The main screen came or went. Coming back from Settings, only what changed there starts again. */
    void show(boolean on) {
        if (on) {
            motion = Motion.on(act);
            store = new WidgetStore(dir(act));
            if (held == null) {
                held = new HashSet<>();
                if (running().exists() && crashed()) for (WidgetStore.Item i : store.items) held.add(i.module);
            }
            List<Card> old = new ArrayList<>(cards);
            cards.clear();
            box.removeAllViews();
            for (WidgetStore.Item i : store.items) {
                if (!i.enabled) continue;
                Card c = null;
                for (Card o : old) if (o.mark.equals(store.mark(i))) c = o;
                if (c != null) { old.remove(c); c.item = i; } else c = new Card(i);
                cards.add(c);
                box.addView(c.view, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 14));
            }
            for (Card o : old) o.end();
            box.setVisibility(cards.isEmpty() ? View.GONE : View.VISIBLE);
        }
        shown = on;
        try { if (on && !cards.isEmpty()) new java.io.FileOutputStream(running()).close(); else running().delete(); }
        catch (IOException ignored) {}
        for (Card c : cards) c.show();
        providers();
    }

    private File running() { return new File(dir(act), "running"); }

    /** The last run ended in an error, not by Force stop, an update or the like (unknown before Android 11: yes). */
    private boolean crashed() {
        if (android.os.Build.VERSION.SDK_INT < 30) return true;
        for (android.app.ApplicationExitInfo x : act.getSystemService(android.app.ActivityManager.class).getHistoricalProcessExitReasons(null, 0, 10)) {
            if (!act.getPackageName().equals(x.getProcessName())) continue;                  // a page's process
            int r = x.getReason();
            return r == android.app.ApplicationExitInfo.REASON_CRASH || r == android.app.ApplicationExitInfo.REASON_CRASH_NATIVE
                    || r == android.app.ApplicationExitInfo.REASON_ANR || r == android.app.ApplicationExitInfo.REASON_LOW_MEMORY;
        }
        return false;
    }

    /** Tells the parts of the API kept elsewhere (climate) when somebody listens. */
    private void providers() {
        for (WidgetProvider p : WidgetApi.providers()) {
            boolean want = false;
            for (Card c : cards) want |= shown && c.web != null && c.web.api.may(p.name());
            if (want && open.add(p)) {
                p.open(() -> main.post(() -> tell(p)));
            } else if (!want && open.remove(p)) p.close();
        }
    }

    private void tell(WidgetProvider p) {
        if (!shown) return;
        List<WidgetApi> to = new ArrayList<>();
        for (Card c : cards) if (c.web != null) to.add(c.web.api);
        WidgetView.worker().post(() -> { for (WidgetApi a : to) a.event(p); });
    }

    boolean any() { return !cards.isEmpty(); }

    void state(String json) {
        state = json;
        for (Card c : cards) if (c.web != null) c.web.api.state(json);
    }

    void destroy() {
        shown = false;
        for (WidgetProvider p : open) p.close();
        open.clear();
        for (Card c : cards) c.end();
        cards.clear();
        main.removeCallbacksAndMessages(null);
    }

    boolean motion() { return motion; }

    // ------------------------------------------------------------ a card

    private final class Card implements WidgetApi.Host, WidgetView.Owner {
        final LinearLayout view = ui.card(), trouble = ui.col();
        final TextView why = ui.text("", 14, ui.fg, false);
        final LinearLayout acts = ui.row();
        final TextView more;
        final String mark;
        final Set<String> wants = new LinkedHashSet<>();
        WidgetStore.Item item;
        WidgetView web;
        boolean starting, ended, told;

        Card(WidgetStore.Item i) {
            item = i;
            mark = store.mark(i);
            told = motion;
            ((android.graphics.drawable.GradientDrawable) view.getBackground()).setColor(ui.dark ? WidgetRules.PAGE_DARK : WidgetRules.PAGE_LIGHT);
            LinearLayout head = ui.row();
            head.setPadding(ui.dp(10), 0, 0, ui.dp(2));
            TextView name = ui.text(title(act, i.module), 13, ui.fgA(0.5f), false);
            name.setSingleLine(true);
            name.setEllipsize(android.text.TextUtils.TruncateAt.END);
            head.addView(name, Ui.lpW(1));
            more = ui.text("⋯", 18, ui.onSurfVar, true);
            more.setGravity(Gravity.CENTER);
            more.setBackground(ui.rippleRound(0, 12));
            more.setOnClickListener(v -> menu());
            head.addView(more, Ui.lp(ui.dp(44), ui.dp(32)));
            view.addView(head);
            why.setPadding(ui.dp(10), ui.dp(4), ui.dp(10), ui.dp(4));
            trouble.addView(why);
            trouble.addView(acts);
            trouble.setVisibility(View.GONE);
            view.addView(trouble);
            mention();
        }

        // ---- start, stop

        void show() {
            if (web != null) {
                if (shown && told != motion) { told = motion; web.api.look(look()); }
                web.show(shown);
            } else if (shown && !starting && trouble.getVisibility() != View.VISIBLE) {
                if (held.contains(item.module)) trouble(L.t("Flingport закрылся с ошибкой, когда виджеты работали."), L.t("Запустить"), this::start);
                else start();
            }
        }

        private void start() {
            starting = true;
            held.remove(item.module);
            trouble.setVisibility(View.GONE);
            final WidgetStore s = store;
            final WidgetStore.Item i = item;
            WidgetView.worker().post(() -> {
                WidgetPackage p = null;
                try { p = load(act, s, i); } catch (IOException | WidgetPackage.Bad e) { Diag.log("widget", i.module + ": " + e.getMessage()); }
                final WidgetPackage pkg = p;
                main.post(() -> seal(pkg));
            });
        }

        private void seal(WidgetPackage p) {
            if (ended) return;
            if (p == null) { begin(null, true); return; }
            try { WidgetView.seal(ok -> begin(p, ok)); }
            catch (RuntimeException e) { begin(p, false); }
        }

        private void begin(WidgetPackage p, boolean sealed) {
            starting = false;
            if (ended || web != null) return;
            if (p == null) { trouble(L.t("Файлы виджета повреждены."), L.t("Открыть настройки"), this::settings); return; }
            try {
                if (!sealed) throw new IllegalStateException("no proxy override");
                String boot = WidgetApi.boot(p.name, item.config, item.height, L.english() ? "en" : "ru", ui.dark, ui.accent, motion);
                web = new WidgetView(act, p, item.site, item.granted(p), item.hosts, store.data(p.name), boot, runtime(act), this, this);
            } catch (RuntimeException e) {                              // the web view is being updated, off or missing
                Diag.log("widget", "no web view: " + e);
                trouble(L.t("Для виджетов нужен Android System WebView 72 или новее."), L.t("Открыть в Google Play"), this::webViewPage);
                return;
            }
            told = motion;
            Integer h = heights.get(p.name);
            view.addView(web, Ui.lp(-1, ui.dp(item.height > 0 ? item.height : h == null ? 100 : h)));
            web.api.state(state);
            web.show(shown);
            providers();
        }

        private String look() { return WidgetApi.look(L.english() ? "en" : "ru", ui.dark, ui.accent, motion); }

        @Override public void stopped(String why) {
            view.removeView(web);
            web = null;
            providers();
            if (!ended) trouble(L.t("Виджет остановился."), L.t("Запустить"), this::start);
        }

        private void trouble(String text, String label, Runnable fix) {
            why.setText(text);
            acts.removeAllViews();
            action(label, fix);
            action(L.t("Выключить"), this::off);
            trouble.setVisibility(View.VISIBLE);
        }

        private void action(String label, Runnable r) {
            TextView t = ui.text(label, 15, ui.accent, true);
            t.setPadding(ui.dp(10), ui.dp(10), ui.dp(10), ui.dp(10));
            t.setBackground(ui.rippleRound(0, 10));
            t.setOnClickListener(v -> r.run());
            acts.addView(t);
        }

        void end() {
            ended = true;
            if (web != null) { WidgetView w = web; web = null; view.removeView(w); w.destroy(); }
        }

        // ---- its menu

        private void mention() {
            more.setText(wants.isEmpty() ? "⋯" : "⋯ •");
            more.setTextColor(wants.isEmpty() ? ui.onSurfVar : ui.accent);
            more.setContentDescription(wants.isEmpty() ? L.t("Меню виджета") : L.t("Меню виджета: есть запрос на подключение"));
        }

        private void menu() {
            PopupMenu m = new PopupMenu(act, more);
            for (String h : wants)
                m.getMenu().add(L.f("Хочет подключиться к %s: разрешить", h)).setOnMenuItemClickListener(x -> { asked(h); return true; });
            m.getMenu().add(L.t("Запустить заново")).setOnMenuItemClickListener(x -> { again(); return true; });
            m.getMenu().add(L.t("Настроить виджет")).setOnMenuItemClickListener(x -> { settings(); return true; });
            m.getMenu().add(L.t("Выключить")).setOnMenuItemClickListener(x -> { off(); return true; });
            m.show();
        }

        /** A menu cuts a long name, and its end is what counts: here it is whole. */
        private void asked(String h) {
            ui.ask(act, L.f("Разрешить «%s» подключаться?", title(act, item.module)), h, null,
                    new String[]{L.t("Разрешить"), L.t("Отмена")}, new Runnable[]{() -> allow(h), null});
        }

        private void allow(String h) {
            item.allow(h);
            save();
        }

        private void again() {
            if (web != null) { WidgetView w = web; web = null; view.removeView(w); w.destroy(); }
            start();
        }

        private void off() { item.enabled = false; save(); }

        private void save() {
            try { store.save(); } catch (IOException e) { trouble(L.t("Не удалось сохранить."), L.t("Запустить"), this::start); return; }
            WidgetsPanel.this.show(shown);
        }

        private void settings() { act.startActivity(new Intent(act, SettingsActivity.class).putExtra("widget", item.module)); }

        private void webViewPage() {
            try { act.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=com.google.android.webview"))); }
            catch (RuntimeException ignored) {}
        }

        // ---- what its page asks for (the widgets' thread)

        private void run(java.util.function.Supplier<String> what, WidgetApi.Reply r) {
            main.post(() -> {
                if (!shown || ended) { r.fail("unavailable"); return; }
                String e = what.get();
                if (e == null) r.ok(null); else r.fail(e);
            });
        }

        @Override public void key(int code, WidgetApi.Reply r) { run(() -> tv.key(code), r); }
        @Override public void volume(int level, WidgetApi.Reply r) { run(() -> tv.volume(level), r); }
        @Override public void launch(String url, WidgetApi.Reply r) { run(() -> tv.launch(url), r); }

        @Override public void resize(int h) {
            main.post(() -> {
                if (web == null || item.height > 0) return;
                heights.put(item.module, h);
                int px = ui.dp(h);
                if (web.getLayoutParams().height == px) return;
                web.getLayoutParams().height = px;
                web.requestLayout();
            });
        }

        @Override public void blocked(String h) {
            main.post(() -> {
                if (item.hosts.contains(h) || item.bundled && WidgetsPanel.start(act, item.module).notNeeded.contains(h)) return;
                if (wants.size() < 8 && wants.add(h)) mention();
            });
        }
    }

    /** How Flingport calls a module it brings along; any other by its own name. */
    static String title(Context c, String module) {
        switch (module) {                                              // Flingport's own are not in the catalogue
            case "MMM-FlingportKeys": return L.t("Быстрые сцены");
            case "MMM-FlingportClimate": return L.t("Климат");
            default: { String t = start(c, module).title; return t == null ? module : t; }
        }
    }
}
