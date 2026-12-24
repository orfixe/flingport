// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.ColorDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Settings: theme and accent colour (with a live preview), remote behaviour, language, updates. */
public class SettingsActivity extends Activity {
    private Ui ui;
    private SharedPreferences prefs;
    private LinearLayout root;
    private TextView motionNote;
    private Updater updater;

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        AppIcon.watch(getApplication());
        ui = new Ui(this);
        prefs = getSharedPreferences("fling", MODE_PRIVATE);
        updater = new Updater(this, ui, prefs);
        lookSeen = lookNow();
        if (getIntent().getStringExtra("page") == null) getIntent().putExtra("list", true);
        build();
    }

    // On a phone each page is a screen of its own over the list. With room for two (Ui.wide) the list stays
    // on the left and the page beside it changes in place; the intent holds which one, so a restyle keeps it.
    private boolean wide;

    private String shownPage() {
        String p = getIntent().getStringExtra("page");               // null: the list of categories
        return p == null && wide ? "look" : p;
    }

    /** The page this one is opened from, or null: from the list. */
    private static String over(String page) {
        return page != null && java.util.Arrays.asList("preset", "panel", "card", "icon", "widgets").contains(page) ? "look" : null;
    }

    private void show(String page) {
        if (page == null) getIntent().removeExtra("page"); else getIntent().putExtra("page", page);
        build();
    }

    /** Back goes to a page of this same screen: {the page}, {null} for the list; null: it leaves. */
    private String[] backTo() {
        String p = getIntent().getStringExtra("page");
        boolean list = getIntent().getBooleanExtra("list", false);
        if (over(p) != null && (wide || list)) return new String[]{over(p)};
        return p != null && list && !wide ? new String[]{null} : null;          // it was two columns, then turned
    }

    private void back() {
        String[] to = backTo();
        if (to == null) finish(); else show(to[0]);
    }

    @android.annotation.SuppressLint("GestureBackNavigation")          // Android 13+: watchBack
    @Override public void onBackPressed() { back(); }

    private Object backCb;

    /** The back gesture is caught only while it stays on this screen. */
    private void watchBack() {
        if (Build.VERSION.SDK_INT < 33) return;
        boolean here = backTo() != null;
        if (here == (backCb != null)) return;
        if (here) {
            android.window.OnBackInvokedCallback cb = this::back;
            backCb = cb;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb);
        } else {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback((android.window.OnBackInvokedCallback) backCb);
            backCb = null;
        }
    }

    @Override public void onConfigurationChanged(android.content.res.Configuration c) {
        super.onConfigurationChanged(c);
        if (ui != null && Ui.wide(this) != wide) build();
    }

    /** Theme, accent and language apply at once: the screen is rebuilt in the new look. */
    private void restyle() {
        AppIcon.syncSplash(this);                                     // the next start opens in this theme
        RemoteWidget.refresh(getApplicationContext());
        recreate();
    }

    private void build() {
        wide = Ui.wide(this);
        widgetsBox = panelBox = cardBox = null;                       // of the page that was here
        motionNote = null;
        watchBack();
        getWindow().setBackgroundDrawable(new ColorDrawable(ui.page));
        getWindow().setStatusBarColor(0);
        getWindow().setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView();                  // creates the decor: no controller before it (Android 17 crashed)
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
        ScrollView scroll = ui.new Page();
        scroll.setBackgroundColor(ui.page);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), ui.dp(24));
        FrameLayout center = new FrameLayout(this);
        center.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        scroll.addView(center);
        ui.column(root, wide ? 600 : 480);
        View all = scroll;
        LinearLayout side = null;                                     // the list of categories, beside the page
        if (wide) {
            LinearLayout two = ui.row();
            two.setBackgroundColor(ui.page);
            ScrollView ls = new ScrollView(this);
            ls.setClipToPadding(false);
            side = ui.col();
            side.setPaddingRelative(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dp(4), ui.dp(24));
            ls.addView(side);
            two.addView(ls, Ui.lp(ui.dp(340), -1));
            two.addView(scroll, new LinearLayout.LayoutParams(0, -1, 1));
            all = two;
        }
        setContentView(all);
        all.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : ins.consumeSystemWindowInsets();
        });

        // header: back + title
        LinearLayout header = ui.row();
        header.setPaddingRelative(0, ui.dp(6), ui.dp(4), ui.dp(14));
        View back = ui.key("left", null, 36, false, v -> back());
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        final String page = shownPage();
        TextView title = ui.text(page == null ? L.t("Настройки") : pageTitle(page), 26, ui.fg, true);
        title.setPaddingRelative(ui.dp(10), 0, 0, 0);
        header.addView(title, Ui.lpW(1));
        root.addView(header);
        ui.reach(root, back);
        if (side != null) {                                           // the list's own title and way out; the page's back only from a page under a page
            header.setMinimumHeight(ui.dp(56));                       // level with the list's title, with a back key or without
            back.setVisibility(over(page) == null ? View.GONE : View.VISIBLE);
            LinearLayout page0 = root;
            root = side;
            LinearLayout h = ui.row();
            h.setPaddingRelative(0, ui.dp(6), ui.dp(4), ui.dp(14));
            View out = ui.key("left", null, 36, false, v -> finish());
            out.setContentDescription(L.t("Назад"));
            h.addView(out);
            TextView name = ui.text(L.t("Настройки"), 26, ui.fg, true);
            name.setPaddingRelative(ui.dp(10), 0, 0, 0);
            h.addView(name, Ui.lpW(1));
            root.addView(h);
            ui.reach(root, out);
            categories(over(page) == null ? page : over(page));
            root = page0;
        }

        if (page == null) { categories(null); return; }
        switch (page) {
            case "look": buildLook(); buildAccent(); buildLookLinks(); buildMotion(); break;
            case "preset": buildIcon(); break;
            case "panel": buildPanel(); break;
            case "card": buildCard(); break;
            case "icon": buildIcon(); break;
            case "widgets": buildWidgets(); break;
            case "remote": buildBehaviour(); break;
            case "tv": buildBehaviourMore(); buildYoutube(); break;
            case "keys": buildKeys(); break;
            case "updates": buildUpdates(); break;
            case "help": buildHelp(); break;
            default: buildAbout(); break;
        }
    }

    /** The categories, and the language (one tap). `on`: the one shown beside them, or null. */
    private void categories(String on) {
        LinearLayout c = card();
        c.addView(category("look", "sun", themeName(Ui.theme(this)) + " · " + accentName(Ui.accentId(this)), on));
        c.addView(category("remote", "grip", L.t("Чувствительность") + " · " + L.t("Вибрация"), on));
        c.addView(category("tv", "tv_play", "LIVE · YouTube", on));
        c = card();
        buildLanguage(c);
        c.addView(category("keys", "key", L.t("Ключи телевизоров"), on));
        c = card();
        if (BuildConfig.SELF_UPDATE) c.addView(category("updates", "refresh", Updater.installedVersion(this), on));
        c.addView(category("help", "help", L.t("Первые шаги"), on));
        c.addView(category("about", "github", BuildConfig.SELF_UPDATE ? L.t("Лицензии открытого ПО") : Updater.installedVersion(this), on));
    }

    private View category(String page, String icon, String under, String on) {
        View r = line(icon, pageTitle(page), under, page.equals(on), v -> page(page));
        if (page.equals(on)) {
            r.setBackground(ui.rippleRound(ui.accA(0.14f), ui.dimDp(R.dimen.row_radius)));
            r.setSelected(true);
        }
        return r;
    }

    /** A picture on a round ground, a name and under it what is there now. */
    private LinearLayout line(String icon, String name, String under, boolean on, View.OnClickListener go) {
        LinearLayout r = ui.row();
        r.setPaddingRelative(ui.dp(8), ui.dp(9), ui.dp(12), ui.dp(9));
        r.setBackground(ui.rippleRound(0, ui.dimDp(R.dimen.row_radius)));
        r.addView(ui.disc(icon, on ? ui.onPrimC : ui.onTonal, on ? ui.primC : ui.tonal), ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 0, 0, 14, 0));
        LinearLayout t = ui.col();
        t.addView(ui.text(name, 16, on ? ui.accentInk : ui.fg, on));
        if (under != null && !under.isEmpty()) t.addView(ui.text(under, 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        r.addView(t, Ui.lpW(1));
        r.setFocusable(true);
        r.setOnClickListener(go);
        return r;
    }

    private static String themeName(String id) { return L.t("light".equals(id) ? "Светлая" : "dark".equals(id) ? "Тёмная" : "Системная"); }

    private static String pageTitle(String page) {
        switch (page) {
            case "look": return L.t("Оформление");
            case "preset": return L.t("Наборы");
            case "panel": return L.t("Вид панели");
            case "card": return L.t("Карточка плеера");
            case "icon": return L.t("Значок приложения");
            case "widgets": return L.t("Виджеты");
            case "remote": return L.t("Пульт");
            case "tv": return L.t("Телевизор");
            case "keys": return L.t("Ключи и разрешения");
            case "updates": return L.t("Обновления");
            case "help": return L.t("Справка");
            default: return L.t("О программе");
        }
    }

    /** The look the list of categories was built in: a page under it may change it. */
    private String lookSeen;

    private String lookNow() { return Ui.theme(this) + "|" + Ui.amoled(this) + "|" + Ui.accentId(this) + "|" + L.lang(this) + "|" + L.code() + "|" + AppIcon.now(this).id; }

    /** "First steps", "Show the tips again": they show on the main screen, so back to it past the list. */
    private void toMain() {
        startActivity(new android.content.Intent(this, Flingport.class)
                .addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP | android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP));
        finish();
    }

    private void page(String name) {
        if (wide) { if (!name.equals(shownPage())) show(name); return; }
        startActivity(new android.content.Intent(this, SettingsActivity.class).putExtra("page", name));
    }

    private void section(String name) {
        root.addView(ui.label(name), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
    }

    private LinearLayout card() {
        LinearLayout c = ui.card();
        root.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 12));
        return c;
    }

    // ------------------------------------------------------------ appearance

    private void buildLook() {
        LinearLayout c = card();
        // each theme as it looks; pure black is a switch of its own below, for whenever the theme
        // ends up dark (Auto at night too)
        String cur = Ui.theme(this);
        String[] names = {L.t("Системная"), L.t("Светлая"), L.t("Тёмная")};
        final Ui day = new Ui(shade(false)), night = new Ui(shade(true));
        c.addView(picks(L.t("Тема"), names, java.util.Arrays.asList(Ui.THEMES).indexOf(cur), i -> new ThemeThumb(i == 2 ? night : day, i == 1 ? day : night), idx -> {
            String id = Ui.THEMES[idx];
            if (id.equals(Ui.theme(this))) return;
            prefs.edit().putString("theme", id).apply();
            restyle();
        }));
        if (ui.dark) c.addView(toggle("moon", L.t("Чёрный фон"), null, "amoled", false, this::restyle));
    }

    private Context shade(boolean night) {
        android.content.res.Configuration f = new android.content.res.Configuration(getResources().getConfiguration());
        f.uiMode = f.uiMode & ~android.content.res.Configuration.UI_MODE_NIGHT_MASK
                | (night ? android.content.res.Configuration.UI_MODE_NIGHT_YES : android.content.res.Configuration.UI_MODE_NIGHT_NO);
        return createConfigurationContext(f);
    }

    /** The main screen in small, in one theme or in two halves (as the system: light by day, dark at night). */
    private final class ThemeThumb extends View {
        private final Ui a, b;

        ThemeThumb(Ui a, Ui b) {
            super(SettingsActivity.this);
            this.a = a; this.b = b;
            setLayoutParams(new FrameLayout.LayoutParams(ui.dp(72), ui.dp(104)));
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            draw(c, a, w, h);
            if (a == b) return;
            android.graphics.Path half = new android.graphics.Path();
            half.moveTo(w, 0); half.lineTo(w, h); half.lineTo(0, h); half.close();
            c.save();
            c.clipPath(half);
            draw(c, b, w, h);
            c.restore();
        }

        private void draw(Canvas c, Ui u, float w, float h) {
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            float r = ui.dp(12), k = w / 72;
            p.setColor(u.page);
            c.drawRoundRect(0, 0, w, h, r, r, p);
            p.setColor(u.fgA(0.8f));
            c.drawRoundRect(10 * k, 11 * k, 38 * k, 15 * k, 2 * k, 2 * k, p);
            p.setColor(u.tonal);
            for (int i = 0; i < 3; i++) c.drawRoundRect((8 + i * 19.5f) * k, 23 * k, (25 + i * 19.5f) * k, 35 * k, 4 * k, 4 * k, p);
            p.setColor(u.fgA(0.1f));
            c.drawCircle(w / 2, 64 * k, 21 * k, p);
            p.setColor(u.accent);
            c.drawCircle(w / 2, 64 * k, 8 * k, p);
            p.setColor(u.tonal);
            c.drawRoundRect(14 * k, 91 * k, 58 * k, 97 * k, 3 * k, 3 * k, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(Math.max(1, ui.dp(1)));
            p.setColor(ui.fgA(0.2f));
            c.drawRoundRect(1, 1, w - 1, h - 1, r, r, p);
        }
    }

    /** What else has a look of its own, each as it looks now; then the ready-made sets of all of it. */
    private void buildLookLinks() {
        java.util.List<View> cells = new java.util.ArrayList<>();
        cells.add(show(L.t("Вид панели"), "panel", new PanelBoard.Thumb(this, ui, RemoteLayout.parse(prefs.getString("remote_layout", null))), 132));
        CardView player = new CardView(CardLook.parse(prefs.getString("card", null)));
        player.setLayoutParams(new FrameLayout.LayoutParams(-1, ui.dp(92)));
        cells.add(show(L.t("Карточка плеера"), "card", player, 132));
        android.widget.ImageView im = new android.widget.ImageView(this);
        im.setImageDrawable(getDrawable(AppIcon.now(this).icon));
        im.setLayoutParams(new FrameLayout.LayoutParams(ui.dp(64), ui.dp(64)));
        cells.add(show(L.t("Значок приложения"), "icon", im, 84));
        View w = WidgetConfigActivity.picture(this, 0, new WidgetPrefs(), 300);
        cells.add(show(L.t("Виджеты"), "widgets", w == null ? ui.icon("devices", ui.onSurfVar, 48) : new Shrunk(w), 84));
        ui.grid(root, cells, ui.across(), 0);

        LinearLayout c = card();
        ((LinearLayout.LayoutParams) c.getLayoutParams()).topMargin = ui.dp(12);
        AppIcon.Look current = AppIcon.now(this);
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(12), ui.dp(8), ui.dp(12), ui.dp(8));
        r.setMinimumHeight(ui.dp(56));
        r.setBackground(ui.rippleRound(0, ui.dimDp(R.dimen.row_radius)));
        LinearLayout t = ui.col();
        t.addView(ui.text(L.t("Наборы"), 16, ui.fg, false));
        if (current.matches(this)) t.addView(ui.text(AppIcon.name(current.id), 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        r.addView(t, Ui.lpW(1));
        for (int i = 2; i < 6; i++) {
            android.widget.ImageView k = new android.widget.ImageView(this);
            k.setImageDrawable(getDrawable(AppIcon.ALL[i].icon));
            r.addView(k, ui.margins(Ui.lp(ui.dp(32), ui.dp(32)), i == 2 ? 8 : -8, 0, 0, 0));
        }
        r.setOnClickListener(v -> page("preset"));
        r.setContentDescription(L.t("Наборы"));
        c.addView(r);
    }

    /** A page's subject as it looks now, over its name. */
    private View show(String name, String page, View art, float tall) {
        LinearLayout c = ui.card();
        c.setGravity(Gravity.CENTER_HORIZONTAL);
        c.setPadding(ui.dp(10), ui.dp(12), ui.dp(10), ui.dp(12));
        FrameLayout room = new FrameLayout(this) {
            @Override public boolean onInterceptTouchEvent(android.view.MotionEvent e) { return true; }     // a picture, not keys
        };
        ViewGroup.LayoutParams p = art.getLayoutParams();
        room.addView(art, new FrameLayout.LayoutParams(p.width, p.height, Gravity.CENTER));
        room.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        c.addView(room, new LinearLayout.LayoutParams(-1, ui.dp(tall), 1));
        TextView t = ui.new Fit(name, 14, ui.fg, true, 2);
        t.setGravity(Gravity.CENTER);
        c.addView(t, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        c.setForeground(ui.rippleRound(0, ui.dimDp(R.dimen.card_radius)));
        c.setContentDescription(name);
        c.setFocusable(true);
        c.setOnClickListener(v -> page(page));
        return c;
    }

    /** A widget's picture drawn at its own size and made small enough for its place. */
    private final class Shrunk extends ViewGroup {
        private final View of;
        private float k = 1;

        Shrunk(View of) {
            super(SettingsActivity.this);
            this.of = of;
            addView(of);
            setLayoutParams(new FrameLayout.LayoutParams(-1, -2));
        }

        @Override protected void onMeasure(int w, int h) {
            ViewGroup.LayoutParams p = of.getLayoutParams();
            of.measure(MeasureSpec.makeMeasureSpec(p.width, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(p.height, MeasureSpec.EXACTLY));
            int room = MeasureSpec.getSize(w);
            k = Math.min(1, room / (float) p.width);
            if (MeasureSpec.getMode(h) != MeasureSpec.UNSPECIFIED) k = Math.min(k, MeasureSpec.getSize(h) / (float) p.height);
            setMeasuredDimension(room, Math.round(p.height * k));
        }

        @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
            ViewGroup.LayoutParams p = of.getLayoutParams();
            int x = Math.round((r - l - p.width * k) / 2);
            of.layout(x, 0, x + p.width, p.height);
            of.setPivotX(0);
            of.setPivotY(0);
            of.setScaleX(k);
            of.setScaleY(k);
        }
    }

    private void buildMotion() {
        LinearLayout c = card();
        LinearLayout mv = ui.segmentedCompact(new String[]{L.t("Авто"), L.t("Всегда"), L.t("Выключены")},
                MotionRule.index(Motion.mode(this)), idx -> {
            prefs.edit().putString("motion", MotionRule.MODES[idx]).apply();
            AppIcon.syncSplash(this);
            motionText();
        });
        c.addView(ui.iconRow("play", L.t("Анимации"), mv));   // the last: chosen once, if ever
        for (int i = 0; i < mv.getChildCount(); i++) mv.getChildAt(i).getLayoutParams().height = -1;   // one name takes two lines
        motionNote = ui.text("", 13, ui.mute, false);
        c.addView(motionNote, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));
        motionText();
    }

    private void motionText() {
        if (motionNote == null) return;
        boolean off = Motion.mode(this).equals(MotionRule.MODES[0]) && Motion.system(this) <= 0;
        motionNote.setText(off ? L.t("В системе анимации выключены.") : "");
        motionNote.setVisibility(off ? View.VISIBLE : View.GONE);
    }

    /** Back from the notification shade or the system's settings: its switch may have changed. */
    @Override public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) motionText();
    }

    private void buildAccent() {
        section(L.t("Цвет акцента"));
        LinearLayout c = card();
        c.setPadding(ui.dp(8), ui.dp(6), ui.dp(8), ui.dp(8));
        String cur = Ui.accentId(this);
        java.util.List<String> ids = new java.util.ArrayList<>();
        for (String id : Ui.ACCENTS) if (!id.equals("you") || Ui.dynamicAvailable()) ids.add(id);
        LinearLayout row = null;
        for (int i = 0; i < ids.size(); i++) {
            if (i % 4 == 0) { row = ui.row(); c.addView(row, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 0)); }
            final String id = ids.get(i);
            row.addView(swatch(id, id.equals(cur), x -> {
                if (x.equals(Ui.accentId(this))) return;
                prefs.edit().putString("accent", x).apply();
                restyle();
            }), new LinearLayout.LayoutParams(0, ui.dp(48), 1));   // a set height: a plain View takes all it is offered
        }
        for (int i = ids.size(); i % 4 != 0; i++) row.addView(new View(this), new LinearLayout.LayoutParams(0, ui.dp(48), 1));   // keep the last row on the grid
        TextView name = ui.text(accentName(cur), 14, ui.mute, false);
        name.setGravity(Gravity.CENTER);
        c.addView(name, ui.margins(Ui.lp(-1, -2), 8, 2, 8, 0));
        if (!Ui.dynamicAvailable()) {
            TextView n = ui.text(L.t("Цвета обоев — с Android 12."), 12, ui.mute, false);
            n.setGravity(Gravity.CENTER);
            c.addView(n, ui.margins(Ui.lp(-1, -2), 8, 6, 8, 0));
        }
    }

    private View swatch(String id, boolean on, java.util.function.Consumer<String> pick) {
        final int[] tones = Ui.tones(this, id, ui.dark);                  // the scheme's primary, secondary, tertiary
        final int color = tones[0];
        View v = new View(this) {
            final Paint pt = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas cv) {
                float cx = getWidth() / 2f, cy = getHeight() / 2f, r = ui.dp(15);
                pt.setStyle(Paint.Style.FILL);
                pt.setColor(color);
                cv.drawCircle(cx, cy, r, pt);
                // as Android's own colour picker: top half the main tone, bottom quarters the other two
                pt.setColor(tones[1]);
                cv.drawArc(cx - r, cy - r, cx + r, cy + r, 90, 90, true, pt);
                pt.setColor(tones[2]);
                cv.drawArc(cx - r, cy - r, cx + r, cy + r, 0, 90, true, pt);
                if (on) {
                    pt.setStyle(Paint.Style.STROKE);
                    pt.setStrokeWidth(ui.dp(2));
                    pt.setColor(color);
                    cv.drawCircle(cx, cy, r + ui.dp(5), pt);
                }
            }
        };
        v.setMinimumHeight(ui.dp(48));
        v.setContentDescription(accentName(id));
        v.setSelected(on);
        v.setBackground(ui.rippleOval(0));
        v.setOnClickListener(x -> pick.accept(id));
        return v;
    }

    static String accentName(String id) {
        switch (id) {
            case "you": return L.t("Цвета обоев");
            case "indigo": return L.t("Индиго");
            case "purple": return L.t("Фиолетовый");
            case "pink": return L.t("Розовый");
            case "teal": return L.t("Бирюзовый");
            case "amber": return L.t("Янтарный");
            case "green": return L.t("Зелёный");
            case "graphite": return L.t("Графит");
            case "custom": return L.t("Свой цвет");
            default: return L.t("Синий");
        }
    }

    // ------------------------------------------------------------ the player card in the notification shade

    private LinearLayout cardBox;

    private void buildCard() {
        cardBox = ui.col();
        root.addView(cardBox);
        fillCard();
    }

    private void saveCard(CardLook l) {
        prefs.edit().putString("card", l.toString()).apply();          // a card on screen takes it at once (CastService)
        fillCard();
    }

    private LinearLayout cardIn(LinearLayout box) {
        LinearLayout c = ui.card();
        box.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 18));
        return c;
    }

    private void fillCard() {
        cardBox.removeAllViews();
        final CardLook l = CardLook.parse(prefs.getString("card", null));
        final CardView view = new CardView(l);
        view.pick = slot -> pickButton(l, slot);
        cardBox.addView(view, ui.margins(Ui.lp(-1, ui.dp(168)), 0, 0, 0, 18));

        LinearLayout c = cardIn(cardBox);
        final int[] order = {CardLook.C, CardLook.LEFT, CardLook.RIGHT, CardLook.D};      // as they stand on the card
        String[] where = {L.t("Слева с краю"), L.t("Слева от паузы"), L.t("Справа от паузы"), L.t("Справа с краю")};
        for (int i = 0; i < order.length; i++) {
            if (i > 0) c.addView(ui.separator());
            final int slot = order[i];
            c.addView(ui.row(where[i], null, CastService.slotName(l.slots[slot]), false, v -> pickButton(l, slot)));
        }

        c = cardIn(cardBox);
        c.setPadding(ui.dp(8), ui.dp(10), ui.dp(8), ui.dp(12));
        final boolean own = !l.color.equals(CardLook.COVER);
        c.addView(ui.segmented(new String[]{L.t("Как обложка"), L.t("Свой цвет")}, own ? 1 : 0, idx -> {
            l.color = idx == 0 ? CardLook.COVER : Ui.accentId(this);
            saveCard(l);
        }));
        if (own) {
            java.util.List<String> ids = new java.util.ArrayList<>();
            for (String id : Ui.ACCENTS) if (!id.equals("you") || Ui.dynamicAvailable()) ids.add(id);
            LinearLayout row = null;
            for (int i = 0; i < (ids.size() + 3) / 4 * 4; i++) {
                if (i % 4 == 0) { row = ui.row(); c.addView(row, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 14 : 10, 0, 0)); }
                View s = i < ids.size() ? swatch(ids.get(i), ids.get(i).equals(l.color), x -> { l.color = x; saveCard(l); }) : new View(this);
                row.addView(s, new LinearLayout.LayoutParams(0, ui.dp(48), 1));
            }
            TextView name = ui.text(L.t("Оттенок"), 14, ui.mute, false);
            c.addView(name, ui.margins(Ui.lp(-1, -2), 8, 14, 8, 0));
            final Ui.Slider s = ui.new Slider();
            float[] hsv = new float[3];
            android.graphics.Color.colorToHSV(CastService.cardColor(this, l.color) == null ? ui.accent : CastService.cardColor(this, l.color), hsv);
            s.format = v -> String.valueOf(Math.round(v * 3.6f)) + "°";
            s.set(Math.round(hsv[0] / 3.6f));
            s.setContentDescription(L.t("Оттенок"));
            s.listener = (v, user) -> {
                if (!user) return;
                l.color = String.format(java.util.Locale.ROOT, "#%06x", 0xFFFFFF & android.graphics.Color.HSVToColor(new float[]{Math.min(359, v * 3.6f), 0.68f, 0.66f}));
                prefs.edit().putString("card", l.toString()).apply();          // not fillCard: the finger is on the slider
                view.invalidate();
            };
            c.addView(s, ui.margins(Ui.lp(-1, ui.dp(48)), 4, 4, 4, 0));
        }
        if (!l.plain()) cardIn(cardBox).addView(ui.row(L.t("Сбросить"), null, null, false, v -> saveCard(new CardLook())));
    }

    /** The card about as Android draws it: the colour, what plays, the buttons where they will stand. */
    private final class CardView extends View {
        private final CardLook l;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

        java.util.function.IntConsumer pick;                              // a tap on a button of the picture

        private float step() { return Math.min(Math.min(ui.dp(52), (getWidth() - ui.dp(28)) / 5.6f) * 1.25f, (getWidth() - ui.dp(28)) / 5f); }

        @android.annotation.SuppressLint("ClickableViewAccessibility")    // TalkBack has the rows under the picture
        @Override public boolean onTouchEvent(android.view.MotionEvent e) {
            if (pick == null) return super.onTouchEvent(e);
            int at = Math.round((e.getX() - getWidth() / 2f) / step()) + 2;
            boolean on = e.getY() > getHeight() * 0.5f && at >= 0 && at < 5 && at != 2;
            if (e.getActionMasked() == android.view.MotionEvent.ACTION_UP && on)
                pick.accept(new int[]{CardLook.C, CardLook.LEFT, 0, CardLook.RIGHT, CardLook.D}[at]);
            return on;
        }

        CardView(CardLook l) {
            super(SettingsActivity.this);
            this.l = l;
            setContentDescription(L.t("Карточка плеера"));
        }

        @Override protected void onDraw(Canvas cv) {
            float w = getWidth(), h = getHeight(), r = ui.dp(28);
            Integer own = CastService.cardColor(SettingsActivity.this, l.color);
            int col = own != null ? own : 0xFF5B5F77;
            p.setStyle(Paint.Style.FILL);
            p.setColor(0xFF000000);                                       // the last button left it see-through: the second drawing came out pale
            p.setShader(new android.graphics.LinearGradient(0, 0, w, h, Ui.blend(col, 0xFF000000, 0.25f), Ui.blend(col, 0xFF000000, 0.7f),
                    android.graphics.Shader.TileMode.CLAMP));
            cv.drawRoundRect(0, 0, w, h, r, r, p);
            p.setShader(null);
            p.setColor(0xFFFFFFFF);
            p.setTextSize(android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, 15, getResources().getDisplayMetrics()));
            p.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
            String title = L.t("Название ролика") + (pick == null ? "" : " · YouTube");
            title = android.text.TextUtils.ellipsize(title, new android.text.TextPaint(p), w - ui.dp(44), android.text.TextUtils.TruncateAt.END).toString();
            cv.drawText(title, ui.dp(22), Math.min(ui.dp(36), h * 0.26f), p);
            float y = Math.min(ui.dp(62), h * 0.44f), x1 = w - ui.dp(22);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeWidth(ui.dp(4));
            p.setColor(0x55FFFFFF);
            cv.drawLine(ui.dp(24), y, x1, y, p);
            p.setColor(0xFFFFFFFF);
            cv.drawLine(ui.dp(24), y, w * 0.35f, y, p);
            cv.drawCircle(w * 0.35f, y, ui.dp(7), p);
            String[] s = l.now(false, Build.VERSION.SDK_INT < 33);
            String[] line = {s[CardLook.C], s[CardLook.LEFT], "pause", s[CardLook.RIGHT], s[CardLook.D]};
            float d = Math.min(ui.dp(52), (w - ui.dp(28)) / 5.6f), step = step(), cy = h - Math.min(ui.dp(48), h * 0.29f);
            for (int i = 0; i < line.length; i++) {
                float cx = w / 2 + (i - 2) * step;
                if (line[i].equals(CardLook.NONE)) {                      // an empty place: it can be filled
                    p.setColor(0x40FFFFFF);
                    p.setStyle(Paint.Style.STROKE);
                    p.setStrokeWidth(ui.dp(1.5f));
                    cv.drawCircle(cx, cy, d / 2 - ui.dp(1), p);
                    p.setStyle(Paint.Style.FILL);
                    continue;
                }
                p.setColor(0x2EFFFFFF);
                cv.drawCircle(cx, cy, d / 2, p);
                android.graphics.drawable.Drawable g = getDrawable(line[i].equals("pause") ? R.drawable.ic_n_pause : CastService.slotIcon(line[i])).mutate();
                int k = Math.round(d * 0.24f);
                g.setTint(0xFFFFFFFF);
                g.setBounds(Math.round(cx) - k, Math.round(cy) - k, Math.round(cx) + k, Math.round(cy) + k);
                g.draw(cv);
            }
        }
    }

    /** A dialog's long content: scrolls inside 60 % of the screen. */
    private View scrolled(View v) {
        ScrollView sv = new ScrollView(this) {
            @Override protected void onMeasure(int w, int hs) {
                super.onMeasure(w, Ui.listHeight(this, 0.6f, hs));
            }
        };
        sv.addView(v);
        return sv;
    }

    /** Chips, three in a row (two when the words are long for that), under a small heading. */
    private void chips(LinearLayout col, String head, java.util.List<String> names, String now, java.util.function.IntConsumer on) {
        TextView h = ui.label(head);
        h.setPaddingRelative(ui.dp(4), ui.dp(12), 0, ui.dp(6));
        col.addView(h);
        LinearLayout row = null;
        // 80: the dialog's sides; 6 and 24: between the chips and inside one
        int cols = Ui.Fit.tooLong(ui, names, (Math.min(getResources().getConfiguration().screenWidthDp, 480) - 80) / 3f - 6 - 24) ? 2 : 3;
        for (int i = 0; i < (names.size() + cols - 1) / cols * cols; i++) {
            if (i % cols == 0) { row = ui.row(); col.addView(row, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6)); }
            final int at = i;
            View v = new View(this);
            if (i < names.size()) {
                TextView t = ui.chip(names.get(i).replaceAll("(?<=\\d) (?=\\S{1,2}$)", "\u00a0"), x -> on.accept(at));
                t.setMaxLines(2);                                     // two words over each other, not "Остановить транс…"
                if (names.get(i).equals(now)) ui.setChipActive(t, true);
                ui.reach(col, t);
                v = t;
            }
            row.addView(v, ui.margins(new LinearLayout.LayoutParams(0, -1, 1), 3, 0, 3, 0));
        }
    }

    /** What a button of the card does: the player's own, any TV key, an app of the TV. */
    private void pickButton(CardLook l, int slot) {
        LinearLayout col = ui.col();
        final android.app.Dialog[] dlg = new android.app.Dialog[1];
        final String now = CastService.slotName(l.slots[slot]);
        java.util.List<String> names = new java.util.ArrayList<>(), ids = new java.util.ArrayList<>();
        ids.add(CardLook.AUTO);
        ids.addAll(java.util.Arrays.asList(CardLook.OWN));
        ids.add(CardLook.NONE);
        for (String id : ids) names.add(CastService.slotName(id));
        chips(col, L.t("Плеер"), names, now, i -> { dlg[0].dismiss(); l.slots[slot] = ids.get(i); saveCard(l); });

        // the TV's apps: the first tiles of the main screen and the person's own keys
        final java.util.LinkedHashMap<String, String> apps = new java.util.LinkedHashMap<>();
        for (String[] t : RemoteWidget.tiles(prefs, prefs.getString("host", null))) {
            String what = !t[2].isEmpty() ? t[2] : t[1];
            if (CustomKeys.valid("a", what)) apps.put(what, t[0]);
        }
        for (CustomKeys.Key k : CustomKeys.parse(prefs.getString("custom_keys", null)).keys) if (k.kind.equals("a")) apps.put(k.value, k.label);
        if (!apps.isEmpty()) {
            final java.util.List<String> what = new java.util.ArrayList<>(apps.keySet());
            chips(col, L.t("Приложение"), new java.util.ArrayList<>(apps.values()), now, i -> {
                dlg[0].dismiss();
                pickIcon(l, slot, "a", what.get(i), apps.get(what.get(i)), "tv");
            });
        }
        for (CustomKeys.Choice[] g : CustomKeys.GROUPS) {
            names = new java.util.ArrayList<>();
            for (int i = 1; i < g.length; i++) names.add(L.t(g[i].label));
            chips(col, L.t(g[0].label), names, now, i -> {
                dlg[0].dismiss();
                CustomKeys.Choice c = g[i + 1];
                pickIcon(l, slot, "k", String.valueOf(c.code), L.t(c.label), CardLook.iconFor(c.code));
            });
        }
        dlg[0] = ui.ask(this, L.t("Кнопка"), null, scrolled(col), new String[]{L.t("Отмена")}, new Runnable[]{null});
    }

    /** The button's name and picture. Android takes only pictures there, so every button has one. */
    private void pickIcon(CardLook l, int slot, String kind, String value, String label, String icon) {
        final EditText name = ui.field(L.t("Название"), false);
        name.setText(label);
        final String[] chosen = {icon};
        LinearLayout col = ui.col();
        col.addView(name);
        final java.util.List<FrameLayout> cells = new java.util.ArrayList<>();
        final Runnable paint = () -> {
            for (int i = 0; i < cells.size(); i++) {
                boolean on = CardLook.ICONS[i].equals(chosen[0]);
                cells.get(i).setBackground(ui.rippleRound(on ? ui.accA(0.3f) : ui.tonal, 14));
                cells.get(i).setSelected(on);
            }
        };
        LinearLayout row = null;
        for (int i = 0; i < CardLook.ICONS.length; i++) {
            if (i % 5 == 0) { row = ui.row(); col.addView(row, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 14 : 6, 0, 0)); }
            final String id = CardLook.ICONS[i];
            FrameLayout f = new FrameLayout(this);
            android.widget.ImageView im = new android.widget.ImageView(this);
            im.setImageResource(CastService.iconRes(id));
            im.setColorFilter(ui.fg);
            f.addView(im, new FrameLayout.LayoutParams(ui.dp(24), ui.dp(24), Gravity.CENTER));
            f.setContentDescription(iconName(id));
            f.setOnClickListener(v -> { chosen[0] = id; paint.run(); });
            cells.add(f);
            row.addView(f, ui.margins(new LinearLayout.LayoutParams(0, ui.dp(48), 1), 3, 0, 3, 0));
        }
        paint.run();
        ui.ask(this, L.t("Вид кнопки"), null, scrolled(col), new String[]{L.t("Сохранить"), L.t("Отмена")}, new Runnable[]{() -> {
            String t = name.getText().toString().trim();
            l.slots[slot] = CardLook.slot(kind, value, t.isEmpty() ? label : t.length() > 24 ? t.substring(0, 24) : t, chosen[0]);
            saveCard(l);
        }, null});
    }

    /** CardLook.ICONS in words, for TalkBack. */
    private static String iconName(String id) {
        switch (id) {
            case "heart": return L.t("Сердце");
            case "bolt": return L.t("Молния");
            case "power": return L.t("Питание");
            case "home": return L.t("Домой");
            case "back": return L.t("Назад");
            case "up": return L.t("Вверх");
            case "down": return L.t("Вниз");
            case "left": return L.t("Влево");
            case "right": return L.t("Вправо");
            case "ok": return "OK";
            case "play": return L.t("Пауза / пуск");
            case "next": return L.t("Следующий");
            case "prev": return L.t("Предыдущий");
            case "stop": return L.t("Стоп");
            case "back30": return L.t("Назад на 30 с");
            case "fwd30": return L.t("Вперёд на 30 с");
            case "spk_plus": return L.t("Громче");
            case "spk_minus": return L.t("Тише");
            case "spk_slash": return L.t("Без звука");
            case "moon": return L.t("Луна");
            case "more": return L.t("Меню");
            case "search": return L.t("Поиск");
            case "tv": return L.t("Телевизор");
            case "keyboard": return L.t("Клавиатура");
            default: return L.t("Звезда");
        }
    }

    // ------------------------------------------------------------ the app's icon

    private boolean choosingPreset() { return "preset".equals(getIntent().getStringExtra("page")); }

    private void buildIcon() {
        if (choosingPreset()) {
            TextView subtitle = ui.text(L.t("Тема") + " · " + L.t("Цвет акцента") + " · " + L.t("Значок приложения"),
                    14, ui.mute, false);
            root.addView(subtitle, ui.margins(Ui.lp(-1, -2), 8, 0, 8, 12));
        }
        final LinearLayout c = card();
        c.setPadding(ui.dp(8), ui.dp(16), ui.dp(8), ui.dp(12));
        fillIcons(c, null);
        TextView n = ui.text(L.t("Значок сменится, когда вы выйдете из приложения.") + " " + L.t("Значок на рабочем столе может переехать в конец: перетащите его обратно."), 13, ui.mute, false);
        n.setLineSpacing(0, 1.15f);
        root.addView(n, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 0));
    }

    private void fillIcons(LinearLayout c, AppIcon.Look preview) {
        c.removeAllViews();
        AppIcon.Look now = AppIcon.now(this);
        LinearLayout row = null;
        boolean preset = choosingPreset();
        final float room = getResources().getConfiguration().screenWidthDp / getResources().getConfiguration().fontScale;
        int columns = preset || room < 260 ? 2 : getResources().getConfiguration().screenWidthDp < 360
                || getResources().getConfiguration().fontScale > 1.15f ? 3 : 4;
        int i = 0;
        for (final AppIcon.Look k : AppIcon.ALL) {
            if (k.id.equals("you") && !Ui.dynamicAvailable()) continue;
            if (i++ % columns == 0) { row = ui.row(); c.addView(row, ui.margins(Ui.lp(-1, -2), 0, i == 1 ? 0 : 14, 0, 0)); }
            boolean on = k == now && (!preset || k.matches(this));
            LinearLayout cell = ui.col();
            cell.setGravity(Gravity.CENTER_HORIZONTAL);
            cell.setPadding(ui.dp(2), ui.dp(8), ui.dp(2), ui.dp(8));
            cell.setBackground(ui.rippleRound(on ? ui.accA(0.22f) : 0, 16));
            android.widget.ImageView im = new android.widget.ImageView(this);
            if (on && k == preview) AppIcon.show(im, k, false);
            else im.setImageDrawable(getDrawable(k.icon));
            cell.addView(im, Ui.lp(ui.dp(54), ui.dp(54)));
            final String title = AppIcon.name(k.id);
            TextView t = ui.text(title, 12, on ? ui.accentInk : ui.fgA(0.7f), on);
            t.setGravity(Gravity.CENTER);
            t.setMaxLines(3);
            cell.addView(t, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
            String description = title;
            if (preset) {
                String detail = L.t("system".equals(k.theme) ? "Системная" : "light".equals(k.theme) ? "Светлая" : "Тёмная");
                if (k.black) detail += " · " + L.t("Чёрный фон");
                if (!title.equals(accentName(k.accent))) detail += " · " + accentName(k.accent);
                TextView hint = ui.text(detail, 12, ui.mute, false);
                hint.setGravity(Gravity.CENTER);
                cell.addView(hint);
                description += ", " + detail;
            }
            cell.setContentDescription(description);
            cell.setSelected(on);
            cell.setOnClickListener(v -> {
                if (preset) {
                    if (k != AppIcon.now(this)) AppIcon.set(this, k);
                    prefs.edit().putString("theme", k.theme).putString("accent", k.accent)
                            .putBoolean("amoled", k.black).apply();
                    if (backTo() != null) { getIntent().putExtra("page", "look"); restyle(); return; }
                    AppIcon.syncSplash(this);
                    RemoteWidget.refresh(getApplicationContext());
                    finish();
                    return;
                }
                if (k == AppIcon.now(this)) {
                    if (Motion.on(this)) fillIcons(c, k);
                    return;
                }
                AppIcon.set(this, k);
                AppIcon.syncSplash(this);
                fillIcons(c, k);
            });
            row.addView(cell, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1));
        }
        for (; i % columns != 0; i++) row.addView(new android.widget.Space(this), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1));       // 1 px high it made the whole last row 1 px high
    }

    // ------------------------------------------------------------ the main screen's layout

    /** The PC's "Вид панели": a preset, the keys' size, style and shape, tiles per row, and which
     *  blocks of the remote show in what order. Saved at once (prefs "remote_layout", the same the
     *  pencil on the main screen edits); the main screen takes it on return. */
    private LinearLayout panelBox;
    private String panelFocus;                                         // the block just moved or added keeps TalkBack's focus

    private void buildPanel() {
        panelBox = card();
        fillPanel();
    }

    private void savePanel(RemoteLayout l) {
        prefs.edit().putString("remote_layout", l.toString()).apply();
        fillPanel();
    }

    /** Another arrangement in place of this one: asked first when the person made it by hand. */
    private void replacePanel(RemoteLayout now, String title, String yes, RemoteLayout l) {
        if (!now.byHand()) { savePanel(l); return; }
        ui.askRisky(this, title, L.t("Ваш порядок блоков, скрытые блоки и размер кнопок не сохранятся."), null,
                new String[]{yes, L.t("Отмена")}, new Runnable[]{() -> savePanel(l), this::fillPanel})
                .setOnCancelListener(d -> fillPanel());                 // the template tapped is not the one in use
    }

    private void fillPanel() {
        LinearLayout c = panelBox;
        c.removeAllViews();
        final RemoteLayout l = RemoteLayout.parse(prefs.getString("remote_layout", null));
        final String[] presets = {"compact", "classic", "large"};
        String[] pn = new String[presets.length];
        for (int i = 0; i < presets.length; i++) pn[i] = MainActivity.presetName(presets[i]);
        c.addView(picks(L.t("Шаблон"), pn, java.util.Arrays.asList(presets).indexOf(l.preset),
                i -> new PanelBoard.Thumb(this, ui, RemoteLayout.preset(presets[i])),
                i -> replacePanel(l, L.f("Заменить на «%s»?", pn[i]), L.t("Заменить"), RemoteLayout.preset(presets[i]))));
        c.addView(ui.separator());

        c.addView(ui.text(L.t("Пульт"), 16, ui.fg, false), ui.margins(Ui.lp(-1, -2), 12, 10, 12, 4));
        PanelBoard board = new PanelBoard(this, ui, l, id -> { panelFocus = id; savePanel(l); });
        c.addView(board, ui.margins(Ui.lp(-1, -2), 8, 0, 8, 0));
        if (panelFocus != null) { board.focus(panelFocus); panelFocus = null; }
        if (!l.hidden.isEmpty()) {
            c.addView(ui.text(L.t("Добавить"), 14, ui.mute, false), ui.margins(Ui.lp(-1, -2), 12, 12, 12, 6));
            Ui.Wrap w = ui.new Wrap(false);
            for (String id : RemoteLayout.HIDABLE) {
                if (!l.hides(id)) continue;
                LinearLayout p = ui.pill("plus", MainActivity.blockName(id), v -> { l.setHidden(id, false); panelFocus = id; savePanel(l); });
                p.setPaddingRelative(ui.dp(12), ui.dp(12), ui.dp(14), ui.dp(12));
                p.setContentDescription(L.t("Добавить") + ": " + MainActivity.blockName(id));
                w.addView(p);
            }
            c.addView(w, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 4));
        }
        TextView hint = ui.text(L.t("Блоки можно перетаскивать и на главном экране: карандаш над пультом."), 13, ui.mute, false);
        hint.setLineSpacing(0, 1.15f);
        c.addView(hint, ui.margins(Ui.lp(-1, -2), 12, 8, 12, 10));
        c.addView(ui.separator());

        c.addView(picks(L.t("Размер кнопок"), new String[]{"S", "M", "L"}, l.size,
                i -> sample(44 * RemoteLayout.SIZE[i], ui.keyStyle, ui.keyShape), i -> { l.setSize(i); savePanel(l); }));
        String[] styles = {L.t("Тональные"), L.t("Залитые"), L.t("Контур"), L.t("Без фона")};
        c.addView(picks(L.t("Стиль кнопок"), styles, java.util.Arrays.asList(Ui.KEY_STYLES).indexOf(ui.keyStyle),
                i -> sample(44, Ui.KEY_STYLES[i], ui.keyShape), i -> {
            ui.keyStyle = Ui.KEY_STYLES[i];
            prefs.edit().putString("keys_style", ui.keyStyle).apply();
            fillPanel();
        }));
        String[] shapes = {L.t("Круг"), L.t("Скруглённые"), L.t("Квадрат")};
        c.addView(picks(L.t("Форма кнопок"), shapes, java.util.Arrays.asList(Ui.KEY_SHAPES).indexOf(ui.keyShape),
                i -> sample(44, ui.keyStyle, Ui.KEY_SHAPES[i]), i -> {
            ui.keyShape = Ui.KEY_SHAPES[i];
            prefs.edit().putString("keys_shape", ui.keyShape).apply();
            fillPanel();
        }));
        int ci = 0;
        for (int i = 0; i < RemoteLayout.COLS.length; i++) if (RemoteLayout.COLS[i] == l.cols) ci = i;
        c.addView(lookRow(L.t("Плиток в ряд"), new String[]{L.t("Авто"), "3", "4", "5"}, ci,
                idx -> { l.setCols(RemoteLayout.COLS[idx]); savePanel(l); }));
        if (!l.same(new RemoteLayout())) {
            c.addView(ui.separator());
            c.addView(ui.row(L.t("Сбросить вид панели"), null, null, false,
                    v -> replacePanel(l, L.t("Сбросить вид панели?"), L.t("Сбросить"), new RemoteLayout())));
        }
    }

    /** A name over pictures to choose from, each with its word: seen before it is chosen. */
    private View picks(String name, String[] labels, int sel, java.util.function.IntFunction<View> art, java.util.function.IntConsumer on) {
        LinearLayout r = ui.col();
        r.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        r.addView(ui.text(name, 16, ui.fg, false));
        android.content.res.Configuration f = getResources().getConfiguration();
        int cols = labels.length == 3 && Ui.Fit.tooLong(ui, java.util.Arrays.asList(labels), (Math.min(f.screenWidthDp, 600) - 56) / 3f - 15) ? 2       // three long words can't stand side by side whole
                : labels.length < 4 ? Math.max(2, labels.length) : f.fontScale > 1.15f || f.screenWidthDp < 340 ? 2 : 4;
        LinearLayout line = null;
        for (int i = 0; i < labels.length; i++) {
            if (i % cols == 0) { line = ui.row(); r.addView(line, ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0)); }
            final int idx = i;
            boolean chosen = i == sel;
            LinearLayout cell = ui.col();
            cell.setGravity(Gravity.CENTER_HORIZONTAL);
            cell.setPadding(ui.dp(4), ui.dp(8), ui.dp(4), ui.dp(8));
            android.graphics.drawable.GradientDrawable edge = ui.round(chosen ? ui.accA(0.07f) : 0, 14);    // a fill would swallow the key in it
            if (chosen) edge.setStroke(ui.dp(2), ui.accent);
            cell.setBackground(ui.ripple(edge, ui.round(0xFFFFFFFF, 14)));
            FrameLayout room = new FrameLayout(this);
            View a = art.apply(i);
            a.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            ViewGroup.LayoutParams size = a.getLayoutParams();
            room.addView(a, new FrameLayout.LayoutParams(size.width, size.height, Gravity.CENTER));
            cell.addView(room, Ui.lp(-1, Math.max(size.height, ui.dp(52))));
            Ui.Fit t = ui.new Fit(labels[i], 12, chosen ? ui.accentInk : ui.fgA(0.7f), chosen, 2);
            t.setGravity(Gravity.CENTER);
            cell.addView(t, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
            cell.setContentDescription(name + ": " + labels[i]);
            cell.setSelected(chosen);
            cell.setFocusable(true);
            cell.setOnClickListener(v -> on.accept(idx));
            line.addView(cell, ui.margins(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1), i % cols == 0 ? 0 : 4, 0, 0, 0));
        }
        if (cols == 2 && labels.length == 3) line.addView(new android.widget.Space(this), ui.margins(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1), 4, 0, 0, 0));
        return r;
    }

    /** One of the remote's keys in a look that may not be the chosen one. */
    private View sample(float size, String style, String shape) {
        String st = ui.keyStyle, sh = ui.keyShape;
        ui.keyStyle = style;
        ui.keyShape = shape;
        View k = ui.remoteKey("spk_plus", null, size, Ui.K_KEY, null);
        ui.keyStyle = st;
        ui.keyShape = sh;
        k.setClickable(false);
        k.setFocusable(false);
        k.setLayoutParams(new FrameLayout.LayoutParams(ui.dp(size), ui.dp(size)));
        return k;
    }

    /** A name over a segmented control at the card's width (four words don't fit beside a name). */
    private View lookRow(String name, String[] items, int sel, java.util.function.IntConsumer on) {
        LinearLayout r = ui.col();
        r.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        r.addView(ui.text(name, 16, ui.fg, false));
        r.addView(ui.segmented(items, sel, on), ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));
        return r;
    }

    // ------------------------------------------------------------ behaviour

    private void buildBehaviour() {
        LinearLayout c = card();
        final boolean ring = prefs.getBoolean("analog_pad", false);
        c.addView(picks(L.t("Пульт"), new String[]{L.t("Кнопки"), L.t("Аналоговый пульт")}, ring ? 1 : 0, i -> new PadThumb(i == 1), i -> {
            prefs.edit().putBoolean("analog_pad", i == 1).apply();
            build();
        }));
        c.addView(ui.separator());
        {   // one speed for the touchpad and the mouse: 0.5x to 2x, the middle is 1x
            LinearLayout r = ui.col();
            r.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(8));
            LinearLayout top = ui.row();
            top.addView(ui.text(L.t("Чувствительность"), 16, ui.fg, false), Ui.lpW(1));
            TextView num = ui.text("", 14, ui.mute, false);
            top.addView(num, ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
            r.addView(top);
            Ui.Slider s = ui.new Slider();
            s.setContentDescription(L.t("Чувствительность"));
            int v0 = prefs.getInt("pointer_sens", MainActivity.SENS_DEFAULT);
            num.setText(String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v0)));
            s.format = v -> String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v));
            s.set(v0);
            s.listener = (v, user) -> {
                num.setText(String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v)));
                if (user) prefs.edit().putInt("pointer_sens", v).apply();
            };
            r.addView(s, ui.margins(Ui.lp(-1, ui.dp(48)), 0, 4, 0, 0));
            c.addView(r);
        }
        c = card();                                                       // what a press gives back
        c.addView(toggle("buzz", L.t("Вибрация"), null, "haptics", true, null));
        c.addView(toggle("chat", L.t("Сообщать о нажатиях"), L.t("Короткое сообщение, когда кнопка ушла на ТВ."), "say_sent", false, null));
        c = card();                                                       // the phone itself
        c.addView(toggle("spk_wave", L.t("Кнопки громкости телефона"), null, "volKeys", true, null));
        c.addView(toggle("bell", L.t("Уведомление о воспроизведении"), null, "notify", true, null));
        c.addView(toggle("sun", L.t("Не гасить экран"), null, "keepOn", false, null));
        c = card();
        c.addView(toggle("bolt", L.t("Быстрые кнопки"), L.t("Нажатия доходят сразу. На ТВ должна быть включена отладка."), "fast_keys", true, null));
    }

    /** The two d-pads in small: a ring of arrows, or a stick. */
    private final class PadThumb extends View {
        private final boolean stick;

        PadThumb(boolean stick) {
            super(SettingsActivity.this);
            this.stick = stick;
            setLayoutParams(new FrameLayout.LayoutParams(ui.dp(88), ui.dp(88)));
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), m = w / 2;
            if (!stick) {
                PanelBoard.sketch(c, ui, new RemoteLayout(), "pad", new android.graphics.RectF(0, 0, w, w), w / 84);
                return;
            }
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            p.setColor(ui.fgA(ui.dark ? 0.06f : 0.05f));
            c.drawCircle(m, m, m, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(ui.dp(1.5f));
            p.setColor(ui.fgA(0.18f));
            c.drawCircle(m, m, w * 0.37f, p);
            p.setStyle(Paint.Style.FILL);
            p.setColor(ui.primC);
            c.drawCircle(m + w * 0.1f, m - w * 0.08f, w * 0.2f, p);        // pushed a little: it moves
        }
    }

    private void buildBehaviourMore() {
        LinearLayout c = card();
        c.addView(toggle("tv_play", L.t("Чёткая картинка в LIVE"), L.t("Чётче, но менее плавно."), "live_sharp", false, null));
        final boolean on = TvIcons.allowed(this);
        prefs.edit().putBoolean("tv_helper_on", on).apply();
        c.addView(toggle("apps", L.t("Названия и значки приложений ТВ"), null, "tv_helper_on", on,
                () -> prefs.edit().putString("tv_helper", prefs.getBoolean("tv_helper_on", true) ? "yes" : "no").apply()));
        if (TvAudio.seenBox(this))                                        // only where a box sits on a TV FlingPort can drive
            c.addView(toggle("spk_wave", L.t("Громкость — на ТВ за приставкой"), L.t("Громкость меняет сам телевизор."), "tv_behind", true, null));
    }

    private View toggle(String glyph, String title, String hint, String key, boolean def, Runnable after) {
        LinearLayout r = ui.row();
        r.setMinimumHeight(ui.dp(48));
        r.setPaddingRelative(ui.dp(12), ui.dp(9), ui.dp(8), ui.dp(9));
        r.addView(ui.icon(glyph, ui.onSurfVar, 22), ui.margins(Ui.lp(ui.dp(22), ui.dp(22)), 0, 0, 14, 0));
        LinearLayout t = ui.col();
        t.addView(ui.text(title, 16, ui.fg, false));
        if (hint != null && !hint.isEmpty()) {
            TextView h = ui.text(hint, 13, ui.mute, false);
            h.setLineSpacing(0, 1.15f);
            h.setPadding(0, ui.dp(4), 0, 0);
            t.addView(h);
        }
        r.addView(t, Ui.lpW(1));
        Ui.M3Switch sw = ui.new M3Switch(prefs.getBoolean(key, def));   // Material Design 3
        sw.onChange = () -> {
            prefs.edit().putBoolean(key, sw.on).apply();
            if (after != null) after.run();
        };
        sw.setContentDescription(title);
        r.addView(sw, ui.margins(Ui.lp(-2, -2), 12, 0, 0, 0));
        r.setOnClickListener(v -> sw.toggle());
        r.setBackground(ui.rippleRound(0, 12));
        return r;
    }

    // ------------------------------------------------------------ YouTube on the TV

    /** Seeking YouTube on the TV: with keys (nothing to set up), or exactly — FlingPort linked to the
     *  TV's YouTube with its code (the Lounge API: seek to a second, speed, next / previous). */
    private void buildYoutube() {
        section("YouTube");
        LinearLayout c = card();
        YtLounge yt = new YtLounge(this);
        boolean exact = "lounge".equals(prefs.getString("yt_seek", "keys")) && yt.paired()
                && yt.here(prefs.getString("host", null), prefs.getString("name", null));
        final TextView[] says = new TextView[1];
        LinearLayout box = ui.col();
        box.setPadding(ui.dp(12), ui.dp(12), ui.dp(12), ui.dp(8));
        box.addView(ui.segmented(new String[]{L.t("Кнопками ±30 с").replace("30 ", "30\u00a0"), L.t("Точно, по коду")}, exact ? 1 : 0, idx -> {
            if (idx == 0) { prefs.edit().putString("yt_seek", "keys").apply(); restyle(); return; }
            final String tv = prefs.getString("host", null), tvName = prefs.getString("name", null);
            if (yt.paired() && yt.here(tv, tvName)) { prefs.edit().putString("yt_seek", "lounge").apply(); restyle(); return; }
            EditText code = ui.field("1234 5678 9012", true);
            code.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
            ui.ask(this, L.t("Подключить YouTube на ТВ"),
                    L.t("На телевизоре откройте YouTube → Настройки → «Подключить телевизор по коду» и введите код с экрана."),
                    code, new String[]{L.t("Подключить"), L.t("Отмена")},
                    new Runnable[]{() -> { says[0].setText(L.t("Подключаюсь…")); new Thread(() -> {
                        try {
                            yt.pair(code.getText().toString());
                            yt.linkedOn(tv, tvName);
                            prefs.edit().putString("yt_seek", "lounge").apply();
                            runOnUiThread(this::restyle);
                        } catch (Exception e) {
                            runOnUiThread(() -> {
                                android.widget.Toast.makeText(this, L.t("Не получилось: ") + e.getMessage(), android.widget.Toast.LENGTH_LONG).show();
                                if (!isDestroyed()) restyle();
                            });
                        }
                    }).start(); }, this::restyle}).setOnCancelListener(d -> restyle());   // not linked: back to what is in use
        }), Ui.lp(-1, -2));
        c.addView(box);
        TextView hint = ui.text(exact
                ? L.f("Подключено: %s", yt.screenName() == null ? "YouTube" : yt.screenName())
                : L.t("Точно — перемотка до секунды и скорость."), 13, ui.mute, false);
        says[0] = hint;
        hint.setPadding(ui.dp(12), ui.dp(4), ui.dp(12), ui.dp(10));
        c.addView(hint);
        if (yt.paired()) {
            c.addView(ui.separator());
            c.addView(ui.row(L.t("Отключить YouTube"), "close", null, false, v -> {
                yt.forget();
                prefs.edit().putString("yt_seek", "keys").apply();
                restyle();
            }));
        }
    }

    // ------------------------------------------------------------ keys and permissions

    /** Pairing keys, each reset on its own: the rest of FlingPort (TVs, tiles, settings) stays. */
    private void buildKeys() {
        LinearLayout c = card();
        c.addView(line("key", L.t("Ключи телевизоров"), null, false, v -> KeysActivity.open(this)));   // the list, forget one, to a file and back
        TextView hint = ui.text(L.t("Если ТВ перестал слушаться."), 14, ui.mute, false);
        root.addView(hint, ui.margins(Ui.lp(-1, -2), 12, 8, 12, 8));
        c = card();
        c.addView(reset("tv_plus", L.t("Сбросить связь пульта"), v -> confirmReset(
                L.t("Сбросить связь пульта?"),
                L.t("FlingPort сделает новый ключ пульта и забудет связанные ТВ. Чтобы снова управлять телевизором, нажмите «Связать» и введите код с его экрана."),
                L.t("Сбросить"), () -> Tls.resetIdentity(this))));
        c.addView(reset("refresh", L.t("Сбросить ключ отладки"), v -> confirmReset(
                L.t("Сбросить ключ отладки?"),
                L.t("Старый ключ будет удалён. При следующем подключении ТВ снова спросит «Разрешить отладку?», а для беспроводной отладки понадобится новый код."),
                L.t("Сбросить"), () -> Adb.resetKey(this))));
        if (Samsung.hasTokens(this) || WebOs.anyKnown(this))     // only once a TV has given its "Allow"
            c.addView(reset("shield", L.t("Забыть разрешения"), v -> confirmReset(
                    L.t("Забыть разрешения телевизоров?"),
                    L.t("При следующем подключении телевизор снова спросит разрешение на своём экране."),
                    L.t("Забыть"), () -> { Samsung.forgetTokens(this); WebOs.forgetKeys(this); })));
    }

    private View reset(String icon, String name, View.OnClickListener on) {
        Ui.Row r = ui.row(name, icon, null, false, on);
        r.setIconColor(ui.redInk);
        r.title.setTextColor(ui.redInk);
        return r;
    }

    private interface Reset { void run() throws java.io.IOException; }

    private void confirmReset(String title, String message, String action, Reset reset) {
        ui.askRisky(this, title, message, null, new String[]{action, L.t("Отмена")}, new Runnable[]{() -> {
            try { reset.run(); }
            catch (java.io.IOException e) {              // nothing was changed: the repairs are on the keys' own screen
                ui.ask(this, L.t("Не получилось"), e.getMessage(), null,
                        new String[]{L.t("Открыть «Ключи телевизоров»"), L.t("Отмена")}, new Runnable[]{() -> KeysActivity.open(this), null});
                return;
            }
            // the main screen sees a new epoch and rebuilds: its sessions reconnect with the new keys
            prefs.edit().putInt("keys_epoch", prefs.getInt("keys_epoch", 0) + 1).apply();
            android.widget.Toast.makeText(this, L.t("Готово"), android.widget.Toast.LENGTH_SHORT).show();
        }, null});
    }

    // ------------------------------------------------------------ language, about

    private void buildLanguage(LinearLayout c) {
        String pref = L.lang(this);
        String trail = "auto".equals(pref) ? L.t("Как в системе") : LangPacks.nativeName(L.code());
        c.addView(line("globe", L.t("Язык"), trail, false, v -> pickLanguage()));
    }

    /** Scrollable list: As system / auto, then every supported language by native name. */
    private void pickLanguage() {
        LinearLayout col = ui.col();
        final android.app.Dialog[] dlg = new android.app.Dialog[1];
        String pref = L.lang(this);
        Runnable pickAuto = () -> {
            dlg[0].dismiss();
            if ("auto".equals(pref)) return;
            L.setLang(this, "auto");
            restyle();
        };
        // "As the system" says which language that is on this phone now: "сейчас: Русский"
        String autoMark = L.partialMark("auto");
        String autoNote = L.t("сейчас: ") + LangPacks.nativeName(L.resolve("auto")) + (autoMark.isEmpty() ? "" : " · " + autoMark);
        final View[] chosen = new View[1];
        View autoRow = langPickRow(LangPacks.flag("auto") + "  " + L.t("Как в системе"), autoNote, "auto".equals(pref), pickAuto);
        col.addView(autoRow, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        for (String code : LangPacks.ordered(L.resolve("auto"))) {
            final String pick = code;
            View row = langPickRow(LangPacks.flag(code) + "  " + LangPacks.nativeName(code), L.partialMark(code), pick.equals(pref), () -> {
                dlg[0].dismiss();
                if (pick.equals(pref)) return;
                L.setLang(this, pick);
                restyle();
            });
            if (pick.equals(pref)) chosen[0] = row;
            col.addView(row, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        }
        final View list = scrolled(col);
        // the chosen language is in sight when the list opens (31 rows)
        list.post(() -> { if (chosen[0] != null) list.scrollTo(0, Math.max(0, chosen[0].getTop() - (list.getHeight() - chosen[0].getHeight()) / 2)); });
        dlg[0] = ui.ask(this, L.t("Язык"), null, list, new String[]{L.t("Отмена")}, new Runnable[]{null});
    }

    /** A language: its name, and at the right edge a pale word when its pack is not whole. */
    private LinearLayout langPickRow(String title, String mark, boolean on, Runnable go) {
        LinearLayout b = ui.row();
        b.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        b.setBackground(ui.rippleRound(on ? ui.accA(0.16f) : ui.fgA(0.04f), 12));
        boolean under = getResources().getConfiguration().fontScale > 1.15f;          // no room beside the name
        if (under) { b.setOrientation(LinearLayout.VERTICAL); b.setGravity(Gravity.START); }
        b.addView(ui.text(title, 16, ui.fg, on), under ? Ui.lp(-1, -2) : new LinearLayout.LayoutParams(0, -2, 1f));
        if (mark != null && !mark.isEmpty()) {
            TextView m = ui.text(mark, 12, ui.fgA(0.55f), false);
            if (!under) m.setMaxLines(1);
            b.addView(m, under ? ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0) : ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
        }
        b.setSelected(on);
        b.setOnClickListener(v -> go.run());
        return b;
    }

    // ------------------------------------------------------------ the home-screen widgets

    private LinearLayout widgetsBox;

    private void buildWidgets() {
        widgetsBox = ui.col();
        root.addView(widgetsBox);
        fillWidgets();
    }

    /** The placed widgets, each with the TV it is for: a tap opens its own setup, the screen the
     *  launcher opens from the widget itself. None placed: how to place one. */
    private void fillWidgets() {
        widgetsBox.removeAllViews();
        java.util.List<int[]> placed = RemoteWidget.placedIds(this);
        final android.appwidget.AppWidgetManager am = android.appwidget.AppWidgetManager.getInstance(this);
        if (!placed.isEmpty()) placedWidgets(placed);
        else widgetsBox.addView(ui.text(L.t("Виджетов на экране пока нет."), 14, ui.mute, false), ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));

        if (!am.isRequestPinAppWidgetSupported()) {                       // this launcher takes them only from its own list
            LinearLayout c = ui.card();
            TextView how = ui.text(L.t("Чтобы добавить, подержите палец на пустом месте главного экрана и выберите «Виджеты» → FlingPort."), 14, ui.mute, false);
            how.setLineSpacing(0, 1.15f);
            c.addView(how, ui.margins(Ui.lp(-1, -2), 12, 8, 12, 8));
            widgetsBox.addView(c, Ui.lp(-1, -2));
            return;
        }
        widgetsBox.addView(ui.label(L.t("Добавить")), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
        java.util.List<View> cells = new java.util.ArrayList<>();
        for (android.appwidget.AppWidgetProviderInfo info : am.getInstalledProvidersForPackage(getPackageName(), null)) {
            final android.content.ComponentName who = info.provider;
            int kind = RemoteWidget.kindOf(who);
            if (kind < 0) continue;
            String name = RemoteWidget.kindName(this, info);
            cells.add(widget(name, null, WidgetConfigActivity.picture(this, kind, new WidgetPrefs(), 320),
                    L.t("Добавить") + ": " + name, v -> am.requestPinAppWidget(who, null, null)));
        }
        if (ui.across() == 2 && cells.size() % 2 == 1) cells.add(new android.widget.Space(this));       // the last alone keeps its half
        ui.grid(widgetsBox, cells, ui.across(), 0);
    }

    /** A widget as it looks, on a ground like a wallpaper, over its name. */
    private View widget(String name, String about, View art, String says, View.OnClickListener on) {
        LinearLayout c = ui.card();
        c.setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(12));
        FrameLayout wall = new FrameLayout(this) {
            @Override public boolean onInterceptTouchEvent(android.view.MotionEvent e) { return true; }     // a picture, not keys
        };
        wall.setBackground(WidgetConfigActivity.wallpaper(ui, 14));
        wall.setPadding(ui.dp(10), ui.dp(10), ui.dp(10), ui.dp(10));
        wall.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        if (art != null) wall.addView(new Shrunk(art), new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER));
        c.addView(wall, new LinearLayout.LayoutParams(-1, ui.dp(116), 1));
        TextView t = ui.new Fit(name, 14, ui.fg, true, 3);
        c.addView(t, ui.margins(Ui.lp(-1, -2), 4, 10, 4, 0));
        if (about != null) c.addView(ui.new Fit(about, 12, ui.mute, false, 4), ui.margins(Ui.lp(-1, -2), 4, 4, 4, 0));
        c.setForeground(ui.rippleRound(0, ui.dimDp(R.dimen.card_radius)));
        c.setContentDescription(says);
        c.setFocusable(true);
        c.setOnClickListener(on);
        return c;
    }

    private void placedWidgets(java.util.List<int[]> placed) {
        java.util.List<View> cells = new java.util.ArrayList<>();
        java.util.Map<String, String> tvs = RemoteWidget.savedTvs(this);
        android.appwidget.AppWidgetManager m = android.appwidget.AppWidgetManager.getInstance(this);
        java.util.Map<String, Integer> same = new java.util.HashMap<>();
        for (int[] w : placed) {
            final int id = w[0];
            WidgetPrefs f = RemoteWidget.cfg(this, id);
            android.appwidget.AppWidgetProviderInfo info = m.getAppWidgetInfo(id);
            String name = RemoteWidget.kindName(this, info);
            // which of them this is: its TV and what it was given of its own; two alike are numbered
            String tv = !f.pinned() ? tvs.get(prefs.getString("host", "")) : tvs.containsKey(f.host) ? tvs.get(f.host) : f.name;
            StringBuilder about = new StringBuilder(tv == null ? L.t("Выберите ТВ") : tv);
            if (!f.theme.equals("app")) about.append(" · ").append(L.t(f.theme.equals("light") ? "Светлая" : f.theme.equals("dark") ? "Тёмная" : "Системная"));
            if (!f.accent.equals("app")) about.append(" · ").append(accentName(f.accent));
            int n = same.merge(name + "\n" + about, 1, Integer::sum);
            String title = n > 1 ? name + " (" + n + ")" : name;
            cells.add(widget(title, about.toString(), WidgetConfigActivity.picture(this, w[1], f, 320), title + ", " + about,
                    v -> startActivity(new android.content.Intent(this, WidgetConfigActivity.class)
                            .putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID, id))));
        }
        if (ui.across() == 2 && cells.size() % 2 == 1) cells.add(new android.widget.Space(this));
        ui.grid(widgetsBox, cells, ui.across(), 0);
        widgetsBox.addView(new View(this), Ui.lp(-1, ui.dp(12)));
    }

    @Override protected void onResume() {
        super.onResume();
        if (widgetsBox != null) fillWidgets();                       // back from a widget's setup: its TV may be another
        if (!lookNow().equals(lookSeen)) { recreate(); return; }     // a page changed the theme, the colour or the language
        if (updater != null) updater.resumed();          // back from "Install unknown apps": offer the update again
    }

    static final String REPO_URL = "https://github.com/orfixe/flingport";
    static final String ORIGINAL_URL = "https://github.com/tatianathevisionary/fling";

    private void open(String url) {
        try { startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))); }
        catch (Exception ignored) {}
    }

    private void buildUpdates() {
        emblem(L.t("Версия") + " " + Updater.installedVersion(this), null);
        if (!BuildConfig.SELF_UPDATE) return;            // Play updates the app itself
        TextView b = ui.new Fit(L.t("Проверить обновления"), 16, ui.onAccent, true, 3);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(ui.dp(52));
        b.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
        b.setBackground(ui.rippleRound(ui.accent, 16));
        b.setOnClickListener(v -> updater.check(true));
        root.addView(b, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 12));
        LinearLayout c = card();
        c.addView(toggle("bell", L.t("Сообщать о новых версиях"), L.t("Раз в сутки."), "upd_notify", true, () -> Updater.background(this)));
        c.addView(toggle("refresh", L.t("Автообновление"), null, "upd_auto", true, null));
    }

    /** The app's icon and name in the middle, and a line or two about it. */
    private void emblem(String line, String more) {
        LinearLayout c = card();
        c.setGravity(Gravity.CENTER_HORIZONTAL);
        c.setPadding(ui.dp(16), ui.dp(22), ui.dp(16), ui.dp(20));
        android.widget.ImageView im = new android.widget.ImageView(this);
        im.setImageDrawable(getDrawable(AppIcon.now(this).icon));
        c.addView(im, Ui.lp(ui.dp(72), ui.dp(72)));
        TextView n = ui.text("FlingPort", 22, ui.fg, true);
        c.addView(n, ui.margins(Ui.lp(-2, -2), 0, 12, 0, 0));
        for (String s : new String[]{line, more}) {
            if (s == null) continue;
            TextView t = ui.text(s, s == line ? 14 : 12, ui.mute, false);
            t.setGravity(Gravity.CENTER);
            t.setLineSpacing(0, 1.15f);
            t.setTextIsSelectable(true);
            c.addView(t, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        }
    }

    private void buildHelp() {
        LinearLayout c = card();
        c.addView(line("help", L.t("Как пользоваться"), null, false, v -> Help.show(this, ui)));
        c.addView(line("tv_plus", L.t("Первые шаги"), null, false, v -> {   // shows on the main screen
            prefs.edit().putBoolean("setup_shown", false).apply();
            toMain();
        }));
        c.addView(line("chat", L.t("Показать подсказки снова"), null, false, v -> {
            prefs.edit().putBoolean("tour_again", true).apply();
            toMain();                                    // the main screen runs the tips when it comes back
        }));
    }

    /** About the project: GitHub, the licences, the report; who made it and the build, only here. */
    private void buildAbout() {
        emblem(L.t("Сборка") + " " + BuildConfig.VERSION_NAME + " (" + BuildConfig.VERSION_CODE + ")", BuildConfig.GIT_COMMIT + " · " + BuildConfig.BUILD_DATE);
        LinearLayout c = card();
        c.addView(line("github", "GitHub", "orfixe/flingport", false, v -> open(REPO_URL)));
        c.addView(line("send", L.t("Отчёт для разработчика"), null, false, v -> Diag.report(this)));
        c.addView(line("clipboard", L.t("Лицензии открытого ПО"), null, false, v -> Licences.show(this, ui)));
        TextView credit = ui.text(L.t("FlingPort — порт Fling (Damion Rashford, Tatiana). Разработка: orfixe. Лицензия MIT."), 12, ui.mute, false);
        credit.setGravity(Gravity.CENTER);
        credit.setLineSpacing(0, 1.2f);
        credit.setOnClickListener(v -> open(ORIGINAL_URL));
        root.addView(credit, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));
    }
}
