// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** One placed widget's own setup (WidgetPrefs): which TV, which keys, what it shows, how it looks.
 *  The launcher opens it (a long press on the widget → edit; older launchers when the widget is
 *  placed), and so does Settings → Widgets. The widget is drawn on top as it will be, from the same
 *  RemoteViews the home screen gets; nothing is kept until "Save". */
public class WidgetConfigActivity extends Activity {
    /** The picture's size for each kind of widget, dp: about what a launcher gives it. */
    private static final int[][] SIZE = {{320, 132}, {320, 66}, {160, 66}, {300, 216}, {170, 66}, {160, 150}, {320, 132}, {320, 80}, {66, 66}};

    private Ui ui;
    private SharedPreferences prefs;
    private int id, kind;
    private WidgetPrefs cur;
    private Map<String, String> tvs;
    private LinearLayout options;
    private FrameLayout stage;

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        setResult(RESULT_CANCELED);                                   // a launcher that asks at placing: back means "don't place"
        id = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, AppWidgetManager.INVALID_APPWIDGET_ID);
        kind = RemoteWidget.kindOf(this, id);
        if (kind < 0 && BuildConfig.DEBUG && id != AppWidgetManager.INVALID_APPWIDGET_ID)     // a look at the screen with no widget placed
            kind = Math.max(0, Math.min(WidgetPrefs.ONE, getIntent().getIntExtra("kind", 0)));
        if (kind < 0) { finish(); return; }
        setResult(RESULT_CANCELED, new Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id));
        ui = new Ui(this);
        prefs = getSharedPreferences("fling", MODE_PRIVATE);
        cur = b != null && b.getString("cur") != null ? WidgetPrefs.parse(b.getString("cur")) : RemoteWidget.cfg(this, id);
        tvs = RemoteWidget.savedTvs(this, true);
        build();
    }

    @Override protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        if (cur != null) b.putString("cur", cur.toString());
    }

    /** Turned, folded, split: the picture stays on top only where there is room for it. */
    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        if (ui != null) build();
    }

    private void build() {
        getWindow().setBackgroundDrawable(new ColorDrawable(ui.page));
        getWindow().setStatusBarColor(0);
        getWindow().setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView();                  // creates the decor: no controller before it
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
            }
        } else {
            int f = View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (!ui.dark) f |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            getWindow().getDecorView().setSystemUiVisibility(f);
        }
        FrameLayout center = new FrameLayout(this);
        center.setBackgroundColor(ui.page);
        LinearLayout page = ui.col();
        center.addView(page, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT, Gravity.CENTER_HORIZONTAL));
        ui.column(page, 480);
        setContentView(center);
        center.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : ins.consumeSystemWindowInsets();
        });
        final int pad = ui.dim(R.dimen.page_pad);

        // header: back, the title, which widget it is
        LinearLayout header = ui.row();
        header.setPaddingRelative(pad, ui.dim(R.dimen.page_pad_top) + ui.dp(6), pad + ui.dp(4), ui.dp(10));
        View back = ui.key("left", null, 36, false, v -> finish());
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        LinearLayout names = ui.col();
        names.setPaddingRelative(ui.dp(10), 0, 0, 0);
        TextView title = ui.text(L.t("Настроить виджет"), 22, ui.fg, true);
        title.setMaxLines(2);
        names.addView(title);
        String what = label();
        if (what != null) {
            TextView sub = ui.text(what, 13, ui.mute, false);
            sub.setPadding(0, ui.dp(3), 0, 0);
            names.addView(sub);
        }
        header.addView(names, Ui.lpW(1));
        page.addView(header);

        // the widget as it will be: nothing in it can be pressed here
        stage = new FrameLayout(this) {
            @Override public boolean onInterceptTouchEvent(MotionEvent e) { return true; }
        };
        stage.setBackground(wallpaper(ui, 24));
        stage.setPadding(ui.dp(12), ui.dp(14), ui.dp(12), ui.dp(14));
        stage.setContentDescription(what);
        stage.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        // a low screen (landscape, a split window, a large font): the picture scrolls with the rest
        boolean roomy = getResources().getConfiguration().screenHeightDp
                >= SIZE[kind][1] + 430 * Math.max(1f, getResources().getConfiguration().fontScale);
        if (roomy) page.addView(stage, ui.margins(Ui.lp(-1, -2), 14, 0, 14, 6));

        ScrollView scroll = ui.new Page();
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        LinearLayout body = ui.col();
        body.setPadding(pad, ui.dp(8), pad, ui.dp(12));
        if (!roomy) body.addView(stage, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 14));
        options = ui.col();
        body.addView(options);
        scroll.addView(body);
        page.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        // under the thumb: what ends the screen
        final TextView reset = button(L.t("Сбросить"), 0, ui.accentInk, () -> { cur = new WidgetPrefs(); fill(); });
        final TextView cancel = button(L.t("Отмена"), ui.tonal, ui.onTonal, this::finish), done = button(L.t("Сохранить"), ui.accent, ui.onAccent, this::save);
        final ViewGroup bar;
        if (getResources().getConfiguration().screenWidthDp / getResources().getConfiguration().fontScale < 260) {
            bar = ui.new Wrap(true);                                 // large letters: on two lines
            for (TextView k : new TextView[]{reset, cancel, done}) bar.addView(k);
        } else {
            bar = ui.row();
            bar.addView(reset, new LinearLayout.LayoutParams(0, -2, 1));
            bar.addView(cancel, ui.margins(new LinearLayout.LayoutParams(0, -2, 1), 8, 0, 0, 0));
            bar.addView(done, ui.margins(new LinearLayout.LayoutParams(0, -2, 1.25f), 8, 0, 0, 0));
        }
        bar.setPadding(pad, ui.dp(8), pad, ui.dp(10));
        page.addView(bar);
        fill();
    }

    /** The widget's name as the launcher's list has it. */
    private String label() {
        try {
            android.appwidget.AppWidgetProviderInfo i = AppWidgetManager.getInstance(this).getAppWidgetInfo(id);
            return i == null ? null : RemoteWidget.kindName(this, i);
        } catch (Exception e) { return null; }
    }

    private void save() {
        if (cur.pinned()) RemoteWidget.keep(this, cur.host, cur.name);
        RemoteWidget.save(this, id, cur);
        setResult(RESULT_OK, new Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id));
        finish();
    }

    // ---------------------------------------------------------------- the picture

    private void preview() {
        stage.removeAllViews();
        View v = picture(this, kind, cur, Math.min(getResources().getConfiguration().screenWidthDp, 480) - 2 * 14 - 2 * 12 - 4);
        if (v != null) stage.addView(v, new FrameLayout.LayoutParams(v.getLayoutParams().width, v.getLayoutParams().height, Gravity.CENTER));
    }

    /** A wallpaper of no colour in particular: transparency shows on it. */
    static GradientDrawable wallpaper(Ui ui, float radiusDp) {
        GradientDrawable wall = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                ui.dark ? new int[]{0xFF39465E, 0xFF5A4763} : new int[]{0xFFAFC0DD, 0xFFDCC3DF});
        wall.setCornerRadius(ui.dp(radiusDp));
        return wall;
    }

    /** The widget as it will be, no wider than `room` dp, its size in its layout params; null: it can't be drawn. */
    static View picture(Context c, int kind, WidgetPrefs p, int room) {
        float d = c.getResources().getDisplayMetrics().density;
        int w = Math.min(SIZE[kind][0], room), h = SIZE[kind][1];
        try {
            Context home = c.getApplicationContext();                // day or night as the home screen is, not as the app is set
            View v = RemoteWidget.views(home, RemoteWidget.layoutOf(kind), w, h, sample(c, p), p, -1).apply(home, new FrameLayout(home));
            v.setLayoutParams(new FrameLayout.LayoutParams(Math.round(w * d), Math.round(h * d)));
            return v;
        } catch (Exception e) {
            Diag.log("widget", "preview: " + e);
            return null;
        }
    }

    /** The widget's own TV under its own name, with a level and an app to show: what each switch
     *  hides must be there to be hidden. A TV that is gone is shown as it is; none chosen yet: any TV. */
    private static RemoteWidget.Shown sample(Context c, WidgetPrefs p) {
        RemoteWidget.Shown s = RemoteWidget.Shown.of(c, p);
        if (s.gone) return s;
        if (s.host == null) {
            s.host = "";
            s.name = L.t("Телевизор");
            for (int i = 0; i < 4; i++) s.tiles.add(TvApps.TV_APPS[i]);
        }
        s.line = null;
        s.dot = WidgetState.ONLINE;
        s.power = 1;
        s.vol = 8;
        s.max = 20;
        s.muted = false;
        s.app = "com.google.android.youtube.tv";
        return s;
    }

    // ---------------------------------------------------------------- what can be set up

    private void fill() {
        options.removeAllViews();
        tv();
        keys();
        apps();
        shown();
        look();
        if (WidgetPrefs.has(kind, WidgetPrefs.O_COMPACT)) {
            LinearLayout c = card();
            c.addView(toggle(L.t("Компактный вид"), L.t("Без подписей, текст мельче."), cur.compact, on -> cur.compact = on));
        }
        preview();
    }

    private void tv() {
        section(L.t("Телевизор"));
        LinearLayout c = card();
        String chosen = prefs.getString("host", null);
        c.addView(choice(L.t("Тот, что выбран в приложении"), chosen == null ? null : tvs.get(chosen), !cur.pinned(), false, () -> pick("", "")));
        for (Map.Entry<String, String> e : tvs.entrySet())
            c.addView(choice(e.getValue(), null, e.getKey().equals(cur.host), false, () -> pick(e.getKey(), e.getValue())));
        if (cur.pinned() && !tvs.containsKey(cur.host)) {
            c.addView(choice(cur.name.isEmpty() ? cur.host : cur.name, null, true, false, () -> {}));
            c.addView(note(L.t("Этого ТВ больше нет в приложении"), ui.redInk));
        }
    }

    private void pick(String host, String name) {
        if (host.equals(cur.host)) return;
        cur.host = host;
        cur.name = name;
        cur.apps.clear();                                             // they were the other TV's
        fill();
    }

    private void keys() {
        boolean slot = WidgetPrefs.has(kind, WidgetPrefs.O_SLOT), power = WidgetPrefs.has(kind, WidgetPrefs.O_POWER),
                seek = WidgetPrefs.has(kind, WidgetPrefs.O_SEEK), nav = WidgetPrefs.has(kind, WidgetPrefs.O_NAV);
        if (!slot && !power && !seek && !nav) return;
        section(L.t("Кнопки"));
        LinearLayout c = card();
        if (slot) segments(c, L.t("Выделенная кнопка"), new String[]{L.t("Пауза"), L.t("Без звука"), L.t("Домой")},
                java.util.Arrays.asList(WidgetPrefs.SLOTS).indexOf(cur.slot), i -> cur.slot = WidgetPrefs.SLOTS[i]);
        if (power) c.addView(toggle(L.t("Кнопка питания"), null, cur.power, on -> cur.power = on));
        if (seek) c.addView(toggle(L.t("Перемотка"), null, cur.seek, on -> cur.seek = on));
        if (nav) c.addView(toggle(L.t("Назад и Домой"), null, cur.nav, on -> cur.nav = on));
    }

    private static boolean same(String[] a, String[] b) { return a[1].equals(b[1]) && a[2].equals(b[2]); }

    private void apps() {
        if (!WidgetPrefs.has(kind, WidgetPrefs.O_APPS)) return;
        section(L.t("Любимые приложения"));
        LinearLayout c = card();
        String host = cur.host(prefs.getString("host", null));
        List<String[]> known = new ArrayList<>();
        if (host != null) {
            known.addAll(RemoteWidget.apps(prefs, host));
            if (known.isEmpty()) known.addAll(RemoteWidget.tiles(prefs, host));
        }
        for (String[] mine : cur.apps) {                              // one the app no longer lists can still be taken off
            boolean there = false;
            for (String[] k : known) there |= same(k, mine);
            if (!there) known.add(mine);
        }
        if (known.isEmpty()) { c.addView(note(L.t(host == null ? "Выберите ТВ" : "Список приложений появится после связи с ТВ."), ui.mute)); return; }
        for (String[] app : known) {
            int at = -1;
            for (int i = 0; i < cur.apps.size(); i++) if (same(cur.apps.get(i), app)) at = i;
            final int had = at;
            c.addView(choice(app[0], null, had >= 0, true, () -> {
                if (had >= 0) cur.apps.remove(had);
                else if (cur.apps.size() < WidgetPrefs.MAX_APPS) cur.apps.add(app);   // in the order they were picked
                fill();
            }));
        }
        c.addView(note(L.t("До четырёх. Ничего не выбрано — как в приложении."), ui.mute));
    }

    private void shown() {
        if (!WidgetPrefs.has(kind, WidgetPrefs.O_NAME)) return;
        section(L.t("Показывать"));
        LinearLayout c = card();
        c.addView(toggle(L.t("Название ТВ"), null, cur.showName, on -> cur.showName = on));
        c.addView(toggle(L.t("Громкость"), null, cur.showVol, on -> cur.showVol = on));
        c.addView(toggle(L.t("Подключение"), null, cur.showLink, on -> cur.showLink = on));
        c.addView(toggle(L.t("Что открыто"), null, cur.showApp, on -> cur.showApp = on));
    }

    private void look() {
        if (!WidgetPrefs.has(kind, WidgetPrefs.O_LOOK)) return;
        section(L.t("Оформление"));
        LinearLayout c = card();
        if (Build.VERSION.SDK_INT < 31) {                             // a widget can't be given colours there: nothing to offer
            c.addView(note(L.t("Тему и цвет виджета можно менять с Android 12."), ui.mute));
            return;
        }
        segments(c, L.t("Тема"), new String[]{L.t("Как в приложении"), L.t("Светлая"), L.t("Тёмная"), L.t("Системная")},
                java.util.Arrays.asList(WidgetPrefs.THEMES).indexOf(cur.theme), i -> cur.theme = WidgetPrefs.THEMES[i]);
        final boolean own = !cur.accent.equals("app");
        caption(c, L.t("Цвет"));
        c.addView(tall(ui.segmented(new String[]{L.t("Как в приложении"), L.t("Свой цвет")}, own ? 1 : 0, i -> {
            cur.accent = i == 0 ? "app" : Ui.accentId(this);
            fill();
        })), ui.margins(Ui.lp(-1, -2), 8, 0, 8, 8));
        if (own) {
            LinearLayout row = null;
            String[] ids = Ui.ACCENTS;                                // "you" first: the wallpaper's colours
            for (int i = 0; i < (ids.length + 3) / 4 * 4; i++) {
                if (i % 4 == 0) { row = ui.row(); c.addView(row, Ui.lp(-1, -2)); }
                final String a = i < ids.length ? ids[i] : null;
                View s = a == null ? new View(this) : swatch(a, a.equals(cur.accent), () -> { cur.accent = a; fill(); });
                row.addView(s, new LinearLayout.LayoutParams(0, ui.dp(48), 1));
            }
            TextView name = ui.text(SettingsActivity.accentName(cur.accent), 14, ui.mute, false);
            name.setGravity(Gravity.CENTER);
            c.addView(name, ui.margins(Ui.lp(-1, -2), 8, 2, 8, 8));
        }
        int at = 0;
        for (int i = 0; i < WidgetPrefs.OPACITY.length; i++) if (WidgetPrefs.OPACITY[i] == cur.opacity) at = i;
        String[] through = new String[WidgetPrefs.OPACITY.length];    // said as it is named: how much shows through
        for (int i = 0; i < through.length; i++) through[i] = (100 - WidgetPrefs.OPACITY[i]) + " %";
        segments(c, L.t("Прозрачность фона"), through, at, i -> cur.opacity = WidgetPrefs.OPACITY[i]);
    }

    // ---------------------------------------------------------------- the pieces

    private void section(String name) {
        options.addView(ui.label(name), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
    }

    private LinearLayout card() {
        LinearLayout c = ui.card();
        options.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 14));
        return c;
    }

    private void caption(LinearLayout c, String name) {
        c.addView(ui.text(name, 14, ui.mute, false), ui.margins(Ui.lp(-1, -2), 12, 8, 12, 8));
    }

    private TextView note(String text, int color) {
        TextView t = ui.text(text, 13, color, false);
        t.setLineSpacing(0, 1.15f);
        t.setPadding(ui.dp(12), ui.dp(8), ui.dp(12), ui.dp(8));
        return t;
    }

    /** Every segment as tall as the tallest: a long name takes two lines at a large font. */
    private LinearLayout tall(LinearLayout seg) {
        for (int i = 0; i < seg.getChildCount(); i++) seg.getChildAt(i).getLayoutParams().height = -1;
        return seg;
    }

    /** Do these stand side by side with every word whole? Segments share the width evenly. */
    private boolean fits(String[] items) {
        float room = (Math.min(getResources().getConfiguration().screenWidthDp, 480) - 2 * 16 - 2 * 8 - 8) * getResources().getDisplayMetrics().density / items.length - 2 * ui.dp(6);
        Paint p = ui.text("", 14, 0, true).getPaint();
        for (String item : items) for (String word : item.split("[ \\-]")) if (p.measureText(word) > room) return false;
        return true;
    }

    private void segments(LinearLayout c, String name, String[] items, int selected, java.util.function.IntConsumer on) {
        caption(c, name);
        if (!fits(items)) {                                           // a large font, long words: one under another, none broken in two
            for (int i = 0; i < items.length; i++) {
                final int at = i;
                c.addView(choice(items[i], null, i == Math.max(0, selected), false, () -> { on.accept(at); fill(); }));
            }
            return;
        }
        c.addView(tall(ui.segmented(items, Math.max(0, selected), i -> { on.accept(i); preview(); })), ui.margins(Ui.lp(-1, -2), 8, 0, 8, 8));
    }

    private View toggle(String title, String hint, boolean now, java.util.function.Consumer<Boolean> on) {
        LinearLayout r = ui.row();
        r.setMinimumHeight(ui.dp(48));
        r.setPaddingRelative(ui.dp(12), ui.dp(7), ui.dp(8), ui.dp(7));
        LinearLayout t = ui.col();
        t.addView(ui.text(title, 16, ui.fg, false));
        if (hint != null) {
            TextView h = ui.text(hint, 13, ui.mute, false);
            h.setLineSpacing(0, 1.15f);
            h.setPadding(0, ui.dp(4), 0, 0);
            t.addView(h);
        }
        r.addView(t, Ui.lpW(1));
        Ui.M3Switch sw = ui.new M3Switch(now);
        sw.onChange = () -> { on.accept(sw.on); preview(); };
        sw.setContentDescription(title);
        r.addView(sw, ui.margins(Ui.lp(-2, -2), 12, 0, 0, 0));
        r.setOnClickListener(v -> sw.toggle());
        r.setBackground(ui.rippleRound(0, 12));
        return r;
    }

    /** One of a list: a round mark for "this one", a square one for "these". */
    private View choice(String title, String trail, boolean on, boolean many, Runnable pick) {
        LinearLayout r = ui.row();
        r.setMinimumHeight(ui.dp(48));
        r.setPadding(ui.dp(12), ui.dp(7), ui.dp(12), ui.dp(7));
        final int ink = on ? ui.accent : ui.onSurfVar;
        View mark = new View(this) {
            final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas cv) {
                float cx = getWidth() / 2f, cy = getHeight() / 2f, r = ui.dp(9), sw = ui.dp(2);
                p.setColor(ink);
                p.setStrokeWidth(sw);
                p.setStrokeCap(Paint.Cap.ROUND);
                p.setStrokeJoin(Paint.Join.ROUND);
                p.setStyle(on && many ? Paint.Style.FILL_AND_STROKE : Paint.Style.STROKE);
                if (many) cv.drawRoundRect(cx - r + sw, cy - r + sw, cx + r - sw, cy + r - sw, ui.dp(3), ui.dp(3), p);
                else cv.drawCircle(cx, cy, r, p);
                if (!on) return;
                if (!many) { p.setStyle(Paint.Style.FILL); cv.drawCircle(cx, cy, ui.dp(4.5f), p); return; }
                p.setStyle(Paint.Style.STROKE);
                p.setColor(ui.onAccent);
                android.graphics.Path k = new android.graphics.Path();
                k.moveTo(cx - ui.dp(4.5f), cy);
                k.lineTo(cx - ui.dp(1.2f), cy + ui.dp(3.2f));
                k.lineTo(cx + ui.dp(4.8f), cy - ui.dp(3.4f));
                cv.drawPath(k, p);
            }
        };
        r.addView(mark, Ui.lp(ui.dp(24), ui.dp(24)));
        TextView t = ui.text(title, 16, ui.fg, on);
        t.setPaddingRelative(ui.dp(14), 0, ui.dp(8), 0);
        t.setMaxLines(5);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        r.addView(t, Ui.lpW(1));
        if (trail != null && !trail.isEmpty()) {
            TextView e = ui.text(trail, 14, ui.mute, false);
            e.setSingleLine(true);
            e.setEllipsize(android.text.TextUtils.TruncateAt.END);
            e.setMaxWidth(ui.dp(130));
            r.addView(e);
        }
        r.setBackground(ui.rippleRound(0, 12));
        r.setOnClickListener(v -> pick.run());
        r.setContentDescription(trail == null || trail.isEmpty() ? title : title + ", " + trail);
        r.setSelected(on);
        if (Build.VERSION.SDK_INT >= 30) r.setStateDescription(on ? L.t("Включено") : L.t("Выключено"));
        return r;
    }

    private View swatch(String accent, boolean on, Runnable pick) {
        final int[] tones = Ui.tones(this, accent, ui.dark);
        View v = new View(this) {
            final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas cv) {             // as Settings → Appearance draws an accent
                float cx = getWidth() / 2f, cy = getHeight() / 2f, r = ui.dp(15);
                p.setStyle(Paint.Style.FILL);
                p.setColor(tones[0]);
                cv.drawCircle(cx, cy, r, p);
                p.setColor(tones[1]);
                cv.drawArc(cx - r, cy - r, cx + r, cy + r, 90, 90, true, p);
                p.setColor(tones[2]);
                cv.drawArc(cx - r, cy - r, cx + r, cy + r, 0, 90, true, p);
                if (!on) return;
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(ui.dp(2));
                p.setColor(tones[0]);
                cv.drawCircle(cx, cy, r + ui.dp(5), p);
            }
        };
        v.setContentDescription(SettingsActivity.accentName(accent));
        v.setSelected(on);
        v.setBackground(ui.rippleOval(0));
        v.setOnClickListener(x -> pick.run());
        return v;
    }

    private TextView button(String label, int fill, int ink, Runnable on) {
        TextView b = ui.new Fit(label, 15, ink, true, 1);                // a long word at a large font: smaller, not cut
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(ui.dim(R.dimen.tap));
        b.setPadding(ui.dp(8), ui.dp(12), ui.dp(8), ui.dp(12));
        b.setBackground(ui.rippleRound(fill, ui.dimDp(R.dimen.btn_radius)));
        b.setOnClickListener(v -> on.run());
        return b;
    }
}
