// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Settings → Widgets: add (a file, or one that comes with Flingport), approve, order, config, remove. */
final class WidgetSettings {
    static final int REQ_FILE = 21;

    private final Activity act;
    private final Ui ui;
    private final LinearLayout card;
    private WidgetStore store;

    WidgetSettings(Activity act, Ui ui, LinearLayout card) {
        this.act = act;
        this.ui = ui;
        this.card = card;
        fill();
    }

    private void fill() {
        store = new WidgetStore(WidgetsPanel.dir(act));
        card.removeAllViews();
        for (int i = 0; i < store.items.size(); i++) {
            card.addView(row(i));
            card.addView(ui.separator());
        }
        for (String m : WidgetsPanel.bundled(act))
            if (store.find(m) == null) card.addView(ui.row(L.f("Добавить: %s", WidgetsPanel.title(act, m)), "plus", null, false, v -> addBundled(m)));
        if (BuildConfig.WIDGET_FILES) card.addView(ui.row(L.t("Добавить из файла"), "plus", "ZIP", false, v -> pick()));
        TextView hint = ui.text(BuildConfig.WIDGET_FILES ? L.t("Карточки под пультом. Подходят модули MagicMirror²: ZIP с GitHub.") : L.t("Карточки под пультом."), 13, ui.fgA(0.5f), false);
        hint.setLineSpacing(0, 1.15f);
        hint.setPadding(ui.dp(12), ui.dp(4), ui.dp(12), ui.dp(10));
        card.addView(hint);
    }

    private View row(int at) {
        WidgetStore.Item i = store.items.get(at);
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(12), ui.dp(6), ui.dp(8), ui.dp(6));
        TextView name = ui.text(WidgetsPanel.title(act, i.module), 16, ui.fg, false);
        name.setMaxLines(2);
        name.setEllipsize(android.text.TextUtils.TruncateAt.END);
        r.addView(name, Ui.lpW(1));
        r.addView(small("up", L.t("Выше"), at > 0, v -> move(at, -1)));
        r.addView(small("down", L.t("Ниже"), at < store.items.size() - 1, v -> move(at, 1)));
        Ui.M3Switch sw = ui.new M3Switch(i.enabled);
        sw.setContentDescription(WidgetsPanel.title(act, i.module));
        sw.onChange = () -> { i.enabled = sw.on; save(); };
        r.addView(sw, ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
        r.setBackground(ui.rippleRound(0, 12));
        r.setOnClickListener(v -> edit(i.module));
        return r;
    }

    private View small(String glyph, String what, boolean on, View.OnClickListener l) {
        View k = ui.key(glyph, null, 34, false, l);
        k.setContentDescription(what);
        k.setEnabled(on);
        k.setAlpha(on ? 1f : 0.3f);
        k.setLayoutParams(ui.margins(Ui.lp(ui.dp(34), ui.dp(34)), 4, 0, 0, 0));
        return k;
    }

    private void move(int at, int by) {
        try { store.move(at, by); } catch (IOException e) { failed(); }
        fill();
    }

    private void save() { try { store.save(); } catch (IOException e) { failed(); } }

    private void failed() {
        ui.ask(act, L.t("Не удалось сохранить."), L.t("Возможно, на телефоне нет места."), null, new String[]{L.t("Повторить"), L.t("Отмена")}, new Runnable[]{this::save, this::fill});
    }

    // ------------------------------------------------------------ adding

    private void pick() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/zip", "application/x-zip-compressed", "application/octet-stream"});
        try { act.startActivityForResult(i, REQ_FILE); }
        catch (RuntimeException e) { ui.ask(act, L.t("На телефоне нет приложения для выбора файлов."), null, null, new String[]{L.t("Закрыть")}, new Runnable[]{null}); }
    }

    /** The file chosen in pick(). */
    void picked(Uri u) {
        if (!BuildConfig.WIDGET_FILES || u == null) return;
        new Thread(() -> {
            byte[] z = null;
            WidgetPackage p = null;
            String bad = null;
            try (InputStream in = act.getContentResolver().openInputStream(u)) {
                z = WidgetStore.read(in, WidgetPackage.MAX_PACKED);
                p = WidgetPackage.zip(z);
            } catch (WidgetPackage.Bad e) {
                Diag.log("widget", "refused: " + e.getMessage());
                bad = e.code;
            } catch (Exception e) {
                bad = "big".equals(e.getMessage()) ? "big" : "read";
            }
            final byte[] zip = z;
            final WidgetPackage pkg = p;
            final String why = bad;
            act.runOnUiThread(() -> {
                if (act.isFinishing() || act.isDestroyed()) return;
                if (why == null) approve(pkg, zip); else refused(why);
            });
        }).start();
    }

    private void refused(String code) {
        ui.ask(act, L.t("Виджет не добавлен"), reason(code), null, new String[]{L.t("Выбрать другой файл"), L.t("Закрыть")}, new Runnable[]{this::pick, null});
    }

    private static String reason(String code) {
        switch (code) {
            case "big": return L.t("Виджет слишком большой: до 5 МБ в архиве, 20 МБ без сжатия, 200 файлов.");
            case "path": case "link": return L.t("В архиве есть ссылки или пути за пределы папки виджета.");
            case "module": return L.t("В архиве нет модуля MagicMirror².");
            case "newer": return L.t("Виджет просит разрешение, которого нет в этой версии Flingport.");
            case "read": return L.t("Не удалось открыть файл.");
            default: return L.t("Это не ZIP, или файл повреждён.");
        }
    }

    private void addBundled(String module) {
        try { approve(WidgetsPanel.asset(act, module), null); }
        catch (IOException | WidgetPackage.Bad e) { Diag.log("widget", module + ": " + e.getMessage()); }
    }

    /** What it may do is chosen here, before it runs for the first time. */
    private void approve(WidgetPackage p, byte[] zip) {
        if (store.find(p.name) == null && store.items.size() >= WidgetStore.MAX) {
            ui.ask(act, L.t("Виджетов уже 12"), L.t("Удалите один из списка, чтобы добавить новый."), null, new String[]{L.t("Закрыть")}, new Runnable[]{null});
            return;
        }
        WidgetCatalog.Entry start = zip == null ? WidgetsPanel.start(act, p.name) : WidgetCatalog.NONE;       // never for somebody's file with the same name
        Set<String> perms = new LinkedHashSet<>(p.permissions), hosts = new LinkedHashSet<>(start.hosts), named = new LinkedHashSet<>(start.hosts);
        named.addAll(p.hosts);
        named.removeAll(start.notNeeded);
        StringBuilder about = new StringBuilder();
        if (store.find(p.name) != null) about.append(L.t("Заменит установленный. Настройки и данные виджета останутся.")).append("\n\n");
        if (p.needsServer) about.append(L.t("Модулю нужна серверная часть MagicMirror, Flingport её не запускает. Может не работать.")).append("\n\n");
        about.append(p.permissions.isEmpty() && named.isEmpty() ? L.t("Доступа к ТВ и интернету нет.") : L.t("Что разрешить виджету:"));
        LinearLayout list = ui.col();
        for (String x : p.permissions) list.addView(choice(permission(x), true, on -> { if (on) perms.add(x); else perms.remove(x); }));
        for (String h : named) list.addView(choice(L.f("Подключаться к %s", h), hosts.contains(h), on -> { if (on) hosts.add(h); else hosts.remove(h); }));
        ui.ask(act, L.f("Добавить «%s»?", WidgetsPanel.title(act, p.name)), about.toString(), list.getChildCount() == 0 ? null : scroll(list, 300),
                new String[]{p.needsServer ? L.t("Всё равно добавить") : L.t("Добавить"), L.t("Отмена")}, new Runnable[]{() -> add(p, zip, perms, hosts, start), null});
    }

    private void add(WidgetPackage p, byte[] zip, Set<String> perms, Set<String> hosts, WidgetCatalog.Entry start) {
        try { store.add(p, zip, perms, hosts, start); }
        catch (IOException e) {
            ui.ask(act, L.t("Не удалось сохранить."), L.t("Возможно, на телефоне нет места."), null,
                    new String[]{L.t("Повторить"), L.t("Отмена")}, new Runnable[]{() -> add(p, zip, perms, hosts, start), null});
        }
        fill();
    }

    static String permission(String p) {
        switch (p) {
            case "state": return L.t("Видеть, что идёт на ТВ");
            case "keys": return L.t("Нажимать кнопки пульта");
            case "volume": return L.t("Менять громкость");
            case "launch": return L.t("Открывать ссылки на ТВ");
            case "climate": return L.t("Видеть температуру в доме");
            case "climate.set": return L.t("Менять температуру в доме");
            default: return p;
        }
    }

    private View choice(String text, boolean on, java.util.function.Consumer<Boolean> changed) {
        LinearLayout r = ui.row();
        r.setPadding(0, ui.dp(6), 0, ui.dp(6));
        r.addView(ui.text(text, 15, ui.fg, false), Ui.lpW(1));
        Ui.M3Switch sw = ui.new M3Switch(on);
        sw.setContentDescription(text);
        sw.onChange = () -> changed.accept(sw.on);
        r.addView(sw, ui.margins(Ui.lp(-2, -2), 12, 0, 0, 0));
        r.setOnClickListener(v -> sw.toggle());
        return r;
    }

    private View scroll(View v, int maxDp) {
        ScrollView s = new ScrollView(act) {
            @Override protected void onMeasure(int w, int h) { super.onMeasure(w, MeasureSpec.makeMeasureSpec(ui.dp(maxDp), MeasureSpec.AT_MOST)); }
        };
        s.addView(v);
        return s;
    }

    // ------------------------------------------------------------ one widget

    void edit(String module) {
        WidgetStore.Item i = store.find(module);
        if (i == null) return;
        WidgetPackage p = null;
        try { p = WidgetsPanel.load(act, store, i); } catch (IOException | WidgetPackage.Bad ignored) {}
        Map<String, Object> start = i.config;
        if (start.isEmpty() && p != null) start = p.defaults();
        edit(i, p, start.isEmpty() ? "{\n}" : JsLiteral.pretty(start), String.valueOf(i.height), new LinkedHashSet<>(i.permissions), new LinkedHashSet<>(i.hosts), null);
    }

    private void edit(WidgetStore.Item i, WidgetPackage p, String text, String height, Set<String> perms, Set<String> hosts, String error) {
        LinearLayout c = ui.col();
        if (error != null) c.addView(ui.text(error, 14, ui.red, true), ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
        c.addView(ui.label(L.t("Настройки (config)")), ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        EditText config = ui.field("{}", true);
        config.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        config.setSingleLine(false);
        config.setGravity(Gravity.TOP | Gravity.START);
        config.setTextSize(13);
        config.setText(text);
        c.addView(config, Ui.lp(-1, -2));
        c.addView(ui.label(L.t("Высота: 40–400, 0 — по содержимому")), ui.margins(Ui.lp(-1, -2), 0, 14, 0, 6));
        EditText high = ui.field("0", false);
        high.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        high.setText(height);
        c.addView(high, Ui.lp(-1, -2));
        if (p != null) for (String x : p.permissions) c.addView(choice(permission(x), perms.contains(x), on -> { if (on) perms.add(x); else perms.remove(x); }));
        Set<String> known = new LinkedHashSet<>(hosts);
        if (p != null) known.addAll(p.hosts);
        known.addAll(WidgetPackage.hostsIn(text));
        for (String h : known) c.addView(choice(L.f("Подключаться к %s", h), hosts.contains(h), on -> { if (on) hosts.add(h); else hosts.remove(h); }));
        List<String> labels = new ArrayList<>(List.of(L.t("Сохранить"), L.t("Удалить виджет"), L.t("Отмена")));
        ui.ask(act, WidgetsPanel.title(act, i.module), null, scroll(c, 360), labels.toArray(new String[0]), new Runnable[]{() -> {
            String t = config.getText().toString(), h = high.getText().toString().trim();
            String bad = null;
            Map<String, Object> m = new LinkedHashMap<>();
            if (t.length() > WidgetStore.MAX_CONFIG) bad = L.t("Настройки длиннее 64 КБ.");
            else try { m = JsLiteral.config(t); } catch (JsLiteral.Bad e) { bad = L.f("Ошибка в строке %s: нужен JSON.", String.valueOf(e.line)); }
            int n = h.isEmpty() ? 0 : h.matches("\\d{1,3}") ? Integer.parseInt(h) : -1;
            if (bad == null && n != 0 && (n < 40 || n > 400)) bad = L.t("Высота — от 40 до 400 или 0.");
            if (bad != null) { edit(i, p, t, h, perms, hosts, bad); return; }       // the text stays as typed
            i.config = m;
            i.height = n;
            i.permissions.clear();
            i.permissions.addAll(perms);
            i.hosts.clear();
            for (String x : hosts) i.allow(x);
            save();
            fill();
        }, () -> ui.ask(act, L.f("Удалить виджет «%s»?", WidgetsPanel.title(act, i.module)), L.t("Вместе с настройками и данными виджета."), null,
                new String[]{L.t("Удалить виджет"), L.t("Отмена")}, new Runnable[]{() -> remove(i.module), null}), null});
    }

    private void remove(String module) {
        WidgetStore.Item i = store.find(module);
        if (i == null) return;
        try { store.remove(module); } catch (IOException e) { failed(); }
        WidgetsPanel.forget(i.site, store.items.isEmpty());
        fill();
    }
}
