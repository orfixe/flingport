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
        build();
    }

    /** Theme, accent and language apply at once: the screen is rebuilt in the new look. */
    private void restyle() {
        RemoteWidget.refresh(getApplicationContext());
        recreate();
    }

    private void build() {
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
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(ui.page);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), ui.dp(24));
        FrameLayout center = new FrameLayout(this);
        center.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        scroll.addView(center);
        ui.column(root, 480);
        setContentView(scroll);
        scroll.setOnApplyWindowInsetsListener((v, ins) -> {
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
        header.setPadding(0, ui.dp(6), ui.dp(4), ui.dp(14));
        View back = ui.key("left", null, 36, false, v -> finish());
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        final String page = getIntent().getStringExtra("page");      // null: the list of categories; else one of them
        TextView title = ui.text(page == null ? L.t("Настройки") : pageTitle(page), 26, ui.fg, true);
        title.setPadding(ui.dp(10), 0, 0, 0);
        header.addView(title, Ui.lpW(1));
        root.addView(header);

        if (page == null) {                                          // the categories, and the language (one tap)
            LinearLayout c = card();
            c.addView(ui.row(pageTitle("look"), "moon", null, false, v -> page("look")));
            buildLanguage(c);
            c = card();
            c.addView(ui.row(pageTitle("remote"), "grip", null, false, v -> page("remote")));
            c.addView(ui.row(pageTitle("tv"), "tv_play", null, false, v -> page("tv")));
            c.addView(ui.row(pageTitle("keys"), "pin", null, false, v -> page("keys")));
            c = card();
            if (BuildConfig.SELF_UPDATE)
                c.addView(ui.row(pageTitle("updates"), "refresh", Updater.installedVersion(this), false, v -> page("updates")));
            c.addView(ui.row(pageTitle("help"), "help", null, false, v -> page("help")));
            c.addView(ui.row(pageTitle("about"), "github", BuildConfig.SELF_UPDATE ? null : Updater.installedVersion(this),
                    false, v -> page("about")));
            return;
        }
        switch (page) {
            case "look": buildLook(); buildAccent(); buildMotion(); buildLookLinks(); break;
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

    private static String pageTitle(String page) {
        switch (page) {
            case "look": return L.t("Внешний вид");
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
            default: return L.t("О проекте");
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
        // Auto | Light | Dark in one control, as the system settings do; pure black is a switch
        // of its own below, for whenever the theme ends up dark (Auto at night too)
        String cur = Ui.theme(this);
        String[] names = {L.t("Авто"), L.t("Светлая"), L.t("Тёмная")};
        LinearLayout seg = ui.segmentedCompact(names, java.util.Arrays.asList(Ui.THEMES).indexOf(cur), idx -> {
            String id = Ui.THEMES[idx];
            if (id.equals(Ui.theme(this))) return;
            prefs.edit().putString("theme", id).apply();
            restyle();
        });
        AppIcon.Look current = AppIcon.now(this);
        c.addView(ui.row(L.t("Наборы"), "edit", current.matches(this) ? (current.id.equals("you") ? L.t("Системная") : AppIcon.name(current.id)) : null,
                false, v -> page("preset")));
        c.addView(ui.iconRow("moon", L.t("Тема"), seg));
        if (ui.dark) c.addView(toggle("AMOLED", null, "amoled", false, this::restyle));
    }

    private void buildLookLinks() {
        LinearLayout c = card();
        c.addView(ui.row(L.t("Вид панели"), "grip", null, false, v -> page("panel")));
        c.addView(ui.row(L.t("Карточка плеера"), "tv_play", null, false, v -> page("card")));
        c.addView(ui.row(L.t("Значок приложения"), "phone", null, false, v -> page("icon")));
        c.addView(ui.row(L.t("Виджеты"), "devices", null, false, v -> page("widgets")));
    }

    private void buildMotion() {
        LinearLayout c = card();
        LinearLayout mv = ui.segmentedCompact(new String[]{L.t("Авто"), L.t("Всегда"), L.t("Выключены")},
                MotionRule.index(Motion.mode(this)), idx -> {
            prefs.edit().putString("motion", MotionRule.MODES[idx]).apply();
            AppIcon.syncSplash(this);
            motionText();
        });
        c.addView(ui.iconRow("play", L.t("Анимации"), mv));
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
            p.setShader(new android.graphics.LinearGradient(0, 0, w, h, Ui.blend(col, 0xFF000000, 0.25f), Ui.blend(col, 0xFF000000, 0.7f),
                    android.graphics.Shader.TileMode.CLAMP));
            cv.drawRoundRect(0, 0, w, h, r, r, p);
            p.setShader(null);
            p.setColor(0xFFFFFFFF);
            p.setTextSize(android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, 15, getResources().getDisplayMetrics()));
            p.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
            cv.drawText(L.t("Название ролика") + " · YouTube", ui.dp(22), ui.dp(36), p);
            float y = ui.dp(62), x1 = w - ui.dp(22);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeWidth(ui.dp(4));
            p.setColor(0x55FFFFFF);
            cv.drawLine(ui.dp(24), y, x1, y, p);
            p.setColor(0xFFFFFFFF);
            cv.drawLine(ui.dp(24), y, w * 0.35f, y, p);
            cv.drawCircle(w * 0.35f, y, ui.dp(7), p);
            String[] s = l.now(false, Build.VERSION.SDK_INT < 33);
            String[] line = {s[CardLook.C], s[CardLook.LEFT], "pause", s[CardLook.RIGHT], s[CardLook.D]};
            float d = Math.min(ui.dp(52), (w - ui.dp(28)) / 5.6f), step = Math.min(d * 1.25f, (w - ui.dp(28)) / 5f), cy = h - ui.dp(48);
            for (int i = 0; i < line.length; i++) {
                if (line[i].equals(CardLook.NONE)) continue;
                float cx = w / 2 + (i - 2) * step;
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

    /** Chips, three in a row, under a small heading. */
    private void chips(LinearLayout col, String head, java.util.List<String> names, String now, java.util.function.IntConsumer on) {
        TextView h = ui.label(head);
        h.setPadding(ui.dp(4), ui.dp(12), 0, ui.dp(6));
        col.addView(h);
        LinearLayout row = null;
        for (int i = 0; i < (names.size() + 2) / 3 * 3; i++) {
            if (i % 3 == 0) { row = ui.row(); col.addView(row, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6)); }
            final int at = i;
            View v = new View(this);
            if (i < names.size()) {
                TextView t = ui.chip(names.get(i), x -> on.accept(at));
                if (names.get(i).equals(now)) ui.setChipActive(t, true);
                ui.reach(col, t);
                v = t;
            }
            row.addView(v, ui.margins(Ui.lpW(1), 3, 0, 3, 0));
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
        int columns = preset ? 2 : getResources().getConfiguration().screenWidthDp < 360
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
            final String title = preset && k.id.equals("you") ? L.t("Системная") : AppIcon.name(k.id);
            TextView t = ui.text(title, 12, on ? ui.accentInk : ui.fgA(0.7f), on);
            t.setGravity(Gravity.CENTER);
            t.setMaxLines(2);
            cell.addView(t, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
            String description = title;
            if (preset) {
                String detail = L.t("system".equals(k.theme) ? "Авто" : "light".equals(k.theme) ? "Светлая" : "Тёмная");
                if (k.black) detail += " AMOLED";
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
        for (; i % columns != 0; i++) row.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
    }

    // ------------------------------------------------------------ the main screen's layout

    /** The PC's "Вид панели": a preset, the keys' size, style and shape, tiles per row, and which
     *  blocks of the remote show in what order. Saved at once (prefs "remote_layout", the same the
     *  pencil on the main screen edits); the main screen takes it on return. */
    private LinearLayout panelBox;
    private String panelFocus;                                         // after a move: the block's row keeps TalkBack's focus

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
        c.addView(keyPreview(RemoteLayout.SIZE[l.size]), Ui.lp(-1, -2));
        c.addView(ui.separator());
        final String[] presets = {"compact", "classic", "large"};
        String[] pn = new String[presets.length];
        for (int i = 0; i < presets.length; i++) pn[i] = MainActivity.presetName(presets[i]);
        c.addView(lookRow(L.t("Шаблон"), pn, java.util.Arrays.asList(presets).indexOf(l.preset),
                idx -> replacePanel(l, L.f("Заменить на «%s»?", pn[idx]), L.t("Заменить"), RemoteLayout.preset(presets[idx]))));
        c.addView(lookRow(L.t("Размер кнопок"), new String[]{"S", "M", "L"}, l.size, idx -> { l.setSize(idx); savePanel(l); }));
        int ci = 0;
        for (int i = 0; i < RemoteLayout.COLS.length; i++) if (RemoteLayout.COLS[i] == l.cols) ci = i;
        c.addView(lookRow(L.t("Плиток в ряд"), new String[]{L.t("Авто"), "3", "4", "5"}, ci,
                idx -> { l.setCols(RemoteLayout.COLS[idx]); savePanel(l); }));
        String[] styles = {L.t("Тональные"), L.t("Залитые"), L.t("Контур"), L.t("Без фона")};
        c.addView(lookRow(L.t("Стиль кнопок"), styles, java.util.Arrays.asList(Ui.KEY_STYLES).indexOf(ui.keyStyle), idx -> {
            ui.keyStyle = Ui.KEY_STYLES[idx];
            prefs.edit().putString("keys_style", ui.keyStyle).apply();
            fillPanel();
        }));
        String[] shapes = {L.t("Круг"), L.t("Скруглённые"), L.t("Квадрат")};
        c.addView(lookRow(L.t("Форма кнопок"), shapes, java.util.Arrays.asList(Ui.KEY_SHAPES).indexOf(ui.keyShape), idx -> {
            ui.keyShape = Ui.KEY_SHAPES[idx];
            prefs.edit().putString("keys_shape", ui.keyShape).apply();
            fillPanel();
        }));
        c.addView(ui.separator());
        TextView bl = ui.text(L.t("Блоки"), 16, ui.fg, false);
        c.addView(bl, ui.margins(Ui.lp(-1, -2), 12, 10, 12, 2));
        for (int i = 0; i < l.order.size(); i++) c.addView(blockRow(l, l.order.get(i), i));
        c.addView(blockRow(l, "link", -1));
        TextView hint = ui.text(L.t("Блоки можно перетаскивать и на главном экране: карандаш над пультом."), 13, ui.mute, false);
        hint.setLineSpacing(0, 1.15f);
        c.addView(hint, ui.margins(Ui.lp(-1, -2), 12, 6, 12, 8));
        if (!l.same(new RemoteLayout())) {
            c.addView(ui.separator());
            c.addView(ui.row(L.t("Сбросить вид панели"), null, null, false,
                    v -> replacePanel(l, L.t("Сбросить вид панели?"), L.t("Сбросить"), new RemoteLayout())));
        }
    }

    /** A block: its name, ↑ ↓ (not for the link card) and shown. */
    private View blockRow(RemoteLayout l, String id, int at) {
        String name = MainActivity.blockName(id);
        boolean shown = !l.hides(id);
        LinearLayout r = ui.row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setMinimumHeight(ui.dp(52));
        r.setPadding(ui.dp(12), 0, ui.dp(8), 0);
        TextView t = ui.text(name, 15, shown ? ui.fg : ui.mute, false);
        t.setMaxLines(2);
        r.addView(t, Ui.lpW(1));
        if (at >= 0) {
            for (int dir = -1; dir <= 1; dir += 2) {
                final int d = dir;
                View k = ui.key(d < 0 ? "up" : "down", null, 40, false, v -> {
                    if (!l.move(id, d)) return;
                    panelFocus = id + d;
                    savePanel(l);
                });
                k.setContentDescription(L.t(d < 0 ? "Выше" : "Ниже") + ": " + name);
                boolean can = d < 0 ? at > 0 : at < l.order.size() - 1;
                k.setEnabled(can);
                r.addView(k, ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 4, 0, 0, 0));
                if (can && (id + d).equals(panelFocus)) {
                    panelFocus = null;
                    k.post(() -> k.performAccessibilityAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
                }
            }
        }
        Ui.M3Switch sw = ui.new M3Switch(shown);
        sw.setContentDescription(name);
        sw.onChange = () -> { l.setHidden(id, !sw.on); savePanel(l); };
        r.addView(sw, ui.margins(Ui.lp(-2, -2), 12, 0, 0, 0));
        return r;
    }

    /** A name over a segmented control at the card's width (four words don't fit beside a name). */
    private View lookRow(String name, String[] items, int sel, java.util.function.IntConsumer on) {
        LinearLayout r = ui.col();
        r.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        r.addView(ui.text(name, 16, ui.fg, false));
        r.addView(ui.segmented(items, sel, on), ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));
        return r;
    }

    /** A small remote in the chosen look: power, the ring with OK, volume, Back / Home, a digit. */
    private View keyPreview(float kf) {
        LinearLayout p = ui.row();
        p.setGravity(Gravity.CENTER);
        p.setPadding(ui.dp(10), ui.dp(14), ui.dp(10), ui.dp(14));
        View.OnClickListener none = v -> {};
        int sw = getResources().getConfiguration().screenWidthDp;
        final float ks = sw <= 0 ? kf : Math.min(kf, (sw - 84) / 268f);   // the chosen size, as far as the card is wide
        DpadRing ring = new DpadRing(this, ui, ks);                     // the remote's own ring, smaller
        int in = ui.dp(4 * ks), a = ui.dp(34 * ks);
        for (int q = 0; q < 4; q++) {
            View k = ring.arrow(q, a, in, "", none);
            k.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            k.setFocusable(false);
        }
        View ok = ui.remoteKey(null, "OK", 50 * ks, Ui.K_MAIN, none);
        ok.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        ring.ok(ok, ui.dp(50 * ks));
        p.addView(ring, Ui.lp(ui.dp(132 * ks), ui.dp(132 * ks)));

        LinearLayout side = ui.col();
        side.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout top = ui.row();
        top.setGravity(Gravity.CENTER);
        String[][] row1 = {{"power", null}, {"spk_minus", null}, {"spk_plus", null}};
        for (int i = 0; i < row1.length; i++) {
            View k = ui.remoteKey(row1[i][0], null, 40 * ks, i == 0 ? Ui.K_POWER : Ui.K_KEY, none);
            k.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            top.addView(k, ui.margins(Ui.lp(ui.dp(40 * ks), ui.dp(40 * ks)), i == 0 ? 0 : 8, 0, 0, 0));
        }
        side.addView(top);
        LinearLayout wide = ui.row();                                  // Back as under the real ring: a wide named key
        wide.setGravity(Gravity.CENTER);
        wide.setBackground(ui.keyFace(Ui.K_KEY));
        android.widget.ImageView bi = new android.widget.ImageView(this);
        bi.setImageDrawable(new Ui.Glyph("back", ui.keyInk(Ui.K_KEY), 2.0f));
        wide.addView(bi, Ui.lp(ui.dp(16 * ks), ui.dp(16 * ks)));
        TextView bt = ui.text(L.t("Назад"), 13 * Math.min(1f, ks), ui.keyInk(Ui.K_KEY), true);
        bt.setPadding(ui.dp(6), 0, 0, 0);
        bt.setSingleLine(true);
        wide.addView(bt);
        wide.setClickable(true);
        wide.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        side.addView(wide, ui.margins(Ui.lp(ui.dp(136 * ks), ui.dp(40 * ks)), 0, 10, 0, 0));
        LinearLayout digits = ui.row();
        digits.setGravity(Gravity.CENTER);
        for (int i = 1; i <= 3; i++) {
            View k = ui.remoteKey(null, String.valueOf(i), 40 * ks, Ui.K_KEY, none);
            k.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            digits.addView(k, ui.margins(Ui.lp(ui.dp(40 * ks), ui.dp(40 * ks)), i == 1 ? 0 : 8, 0, 0, 0));
        }
        side.addView(digits, ui.margins(Ui.lp(-2, -2), 0, 10, 0, 0));
        p.addView(side, ui.margins(Ui.lp(-2, -2), 16, 0, 0, 0));
        p.setContentDescription(L.t("Так будут выглядеть кнопки пульта"));
        return p;
    }

    // ------------------------------------------------------------ behaviour

    private void buildBehaviour() {
        LinearLayout c = card();
        c.addView(toggle(L.t("Аналоговый пульт"), L.t("Круг вместо кнопок-стрелок."), "analog_pad", false));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Быстрые кнопки"), L.t("Без задержки, через отладку."), "fast_keys", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Кнопки громкости телефона"), null, "volKeys", true));

        c.addView(ui.separator());
        {   // one speed for the touchpad and the mouse: 0.5x to 2x, the middle is 1x
            LinearLayout r = ui.col();
            r.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(8));
            LinearLayout top = ui.row();
            top.addView(ui.text(L.t("Чувствительность"), 16, ui.fg, false), Ui.lpW(1));
            TextView num = ui.text("", 14, ui.mute, false);
            top.addView(num);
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
        c = card();
        c.addView(toggle(L.t("Вибрация"), null, "haptics", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Сообщать о нажатиях"), L.t("Короткое сообщение, когда кнопка ушла на ТВ."), "say_sent", false));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Уведомление с кнопками"), null, "notify", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Не гасить экран"), null, "keepOn", false));
    }

    private void buildBehaviourMore() {
        LinearLayout c = card();
        if (TvAudio.seenBox(this)) {                                    // only where a box sits on a TV FlingPort can drive
            c.addView(toggle(L.t("Громкость — на ТВ за приставкой"), L.t("Громкость меняет сам телевизор."), "tv_behind", true));
            c.addView(ui.separator());
        }
        {
            final boolean on = TvIcons.allowed(this);
            prefs.edit().putBoolean("tv_helper_on", on).apply();
            c.addView(toggle(L.t("Помощник"), L.t("Названия и иконки приложений ТВ."), "tv_helper_on", on,
                    () -> prefs.edit().putString("tv_helper", prefs.getBoolean("tv_helper_on", true) ? "yes" : "no").apply()));
            c.addView(ui.separator());
        }
        c.addView(toggle(L.t("Чёткий LIVE"), L.t("Чётче, но менее плавно."), "live_sharp", false));
    }

    private View toggle(String title, String hint, String key, boolean def) { return toggle(title, hint, key, def, null); }

    private View toggle(String title, String hint, String key, boolean def, Runnable after) {
        LinearLayout r = ui.row();
        r.setMinimumHeight(ui.dp(48));
        r.setPadding(ui.dp(12), ui.dp(7), ui.dp(8), ui.dp(7));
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
        box.setPadding(ui.dp(12), ui.dp(12), ui.dp(12), ui.dp(6));
        box.addView(ui.segmented(new String[]{L.t("Кнопками ±30 с"), L.t("Точно, по коду")}, exact ? 1 : 0, idx -> {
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
        c.addView(ui.row(L.t("Ключи телевизоров"), "tv_play", null, false, v -> KeysActivity.open(this)));   // the list, forget one, to a file and back
        c.addView(ui.separator());
        c.addView(ui.row(L.t("Сбросить связь пульта"), "tv_plus", null, false, v -> confirmReset(
                L.t("Сбросить связь пульта?"),
                L.t("FlingPort сделает новый ключ пульта и забудет связанные ТВ. Чтобы снова управлять телевизором, нажмите «Связать» и введите код с его экрана."),
                L.t("Сбросить"), () -> Tls.resetIdentity(this))));
        c.addView(ui.separator());
        c.addView(ui.row(L.t("Новый ключ ADB"), "refresh", null, false, v -> confirmReset(
                L.t("Сделать новый ключ ADB?"),
                L.t("Старый ключ будет удалён. При следующем подключении ТВ снова спросит «Разрешить отладку?», а для беспроводной отладки понадобится новый код."),
                L.t("Сделать"), () -> Adb.resetKey(this))));
        if (Samsung.hasTokens(this) || WebOs.anyKnown(this)) {   // only once a TV has given its "Allow"
            c.addView(ui.separator());
            c.addView(ui.row(L.t("Забыть разрешения"), "tv_play", null, false, v -> confirmReset(
                    L.t("Забыть разрешения телевизоров?"),
                    L.t("При следующем подключении телевизор снова спросит разрешение на своём экране."),
                    L.t("Забыть"), () -> { Samsung.forgetTokens(this); WebOs.forgetKeys(this); })));
        }
        TextView hint = ui.text(L.t("Если ТВ перестал слушаться."), 13, ui.mute, false);
        hint.setLineSpacing(0, 1.15f);
        hint.setPadding(ui.dp(12), ui.dp(4), ui.dp(12), ui.dp(10));
        c.addView(hint);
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
        c.addView(ui.row(L.t("Язык"), "globe", trail, false, v -> pickLanguage()));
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
        b.addView(ui.text(title, 16, ui.fg, on), new LinearLayout.LayoutParams(0, -2, 1f));
        if (mark != null && !mark.isEmpty()) {
            TextView m = ui.text(mark, 12, ui.fgA(0.55f), false);
            m.setMaxLines(1);
            b.addView(m, ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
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
        LinearLayout c = ui.card();
        widgetsBox.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 12));
        java.util.List<int[]> placed = RemoteWidget.placedIds(this);
        if (placed.isEmpty()) {
            c.addView(ui.text(L.t("Виджетов на экране пока нет."), 16, ui.fg, false), ui.margins(Ui.lp(-1, -2), 12, 8, 12, 0));
            TextView how = ui.text(L.t("Чтобы добавить, подержите палец на пустом месте главного экрана и выберите «Виджеты» → FlingPort."), 14, ui.mute, false);
            how.setLineSpacing(0, 1.15f);
            c.addView(how, ui.margins(Ui.lp(-1, -2), 12, 6, 12, 8));
            return;
        }
        java.util.Map<String, String> tvs = RemoteWidget.savedTvs(this);
        android.appwidget.AppWidgetManager m = android.appwidget.AppWidgetManager.getInstance(this);
        for (int[] w : placed) {
            final int id = w[0];
            WidgetPrefs f = RemoteWidget.cfg(this, id);
            android.appwidget.AppWidgetProviderInfo info = m.getAppWidgetInfo(id);
            String name = RemoteWidget.kindName(this, info);
            String tv = !f.pinned() ? L.t("Как в приложении") : tvs.containsKey(f.host) ? tvs.get(f.host) : f.name;
            c.addView(ui.row(name, null, tv, false, v -> startActivity(new android.content.Intent(this, WidgetConfigActivity.class)
                    .putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID, id))));
        }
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
        LinearLayout c = card();
        if (BuildConfig.SELF_UPDATE) {                   // the GitHub build; Play updates the app itself
            c.addView(ui.row(L.t("Проверить обновления"), "refresh", Updater.installedVersion(this), false, v -> updater.check(true)));
            c.addView(toggle(L.t("Сообщать о новых версиях"), L.t("Раз в сутки."), "upd_notify", true, () -> Updater.background(this)));
            c.addView(toggle(L.t("Автообновление"), null, "upd_auto", true));
        } else {
            c.addView(ui.row(L.t("Версия"), "refresh", Updater.installedVersion(this), false, null));
        }
    }

    private void buildHelp() {
        LinearLayout c = card();
        c.addView(ui.row(L.t("Как пользоваться"), "help", null, false, v -> Help.show(this, ui)));
        c.addView(ui.row(L.t("Первые шаги"), "gear", null, false, v -> {   // shows on the main screen
            prefs.edit().putBoolean("setup_shown", false).apply();
            toMain();
        }));
        c.addView(ui.row(L.t("Показать подсказки снова"), "refresh", null, false, v -> {
            prefs.edit().putBoolean("tour_again", true).remove("live_tour").apply();   // LIVE's own at its next start
            toMain();                                    // the main screen runs the tips when it comes back
        }));
    }

    /** About the project: GitHub, the licences, the report; who made it and the build, only here. */
    private void buildAbout() {
        LinearLayout c = card();
        c.addView(ui.row("GitHub", "github", "orfixe/flingport", false, v -> open(REPO_URL)));
        c.addView(ui.row(L.t("Лицензии открытого ПО"), "clipboard", null, false, v -> Licences.show(this, ui)));
        c.addView(ui.row(L.t("Отчёт для разработчика"), "send", null, false, v -> Diag.report(this)));
        String build = L.t("Сборка") + " " + BuildConfig.VERSION_NAME + " (" + BuildConfig.VERSION_CODE + ") · "
                + BuildConfig.GIT_COMMIT + " · " + BuildConfig.BUILD_DATE;
        TextView bi = ui.text(build, 12, ui.mute, false);
        bi.setGravity(Gravity.CENTER);
        bi.setTextIsSelectable(true);
        root.addView(bi, ui.margins(Ui.lp(-1, -2), 12, 10, 12, 0));
        TextView credit = ui.text(L.t("FlingPort — порт Fling (Damion Rashford, Tatiana). Разработка: orfixe. Лицензия MIT."), 12, ui.mute, false);
        credit.setGravity(Gravity.CENTER);
        credit.setLineSpacing(0, 1.2f);
        credit.setOnClickListener(v -> open(ORIGINAL_URL));
        root.addView(credit, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));
    }
}
