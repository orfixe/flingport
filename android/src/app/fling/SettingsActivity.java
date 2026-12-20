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
        ui = new Ui(this);
        prefs = getSharedPreferences("fling", MODE_PRIVATE);
        updater = new Updater(this, ui, prefs);
        build();
    }

    /** Theme, accent and language apply at once: the screen is rebuilt in the new look. */
    private void restyle() {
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
        root.setPadding(ui.dp(14), ui.dp(10), ui.dp(14), ui.dp(24));
        FrameLayout center = new FrameLayout(this);
        center.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        scroll.addView(center);
        root.addOnLayoutChangeListener((v, l, t, r, bt, ol, ot, or, ob) -> {   // tablets: a centred column, like the main screen
            int max = ui.dp(480);
            if (r - l > max && v.getLayoutParams().width != max) { v.getLayoutParams().width = max; v.requestLayout(); }
        });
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
        TextView title = ui.text(L.t("Настройки"), 26, ui.fg, true);
        title.setPadding(ui.dp(10), 0, 0, 0);
        header.addView(title, Ui.lpW(1));
        root.addView(header);

        buildLook();
        buildAccent();
        buildPanel();
        buildBehaviour();
        buildYoutube();
        buildWidgets();
        buildClimate();
        buildKeys();
        buildLanguage();
        buildAbout();
    }

    private void section(String name) {
        root.addView(ui.label(name), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
    }

    private LinearLayout card() {
        LinearLayout c = ui.card();
        root.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 18));
        return c;
    }

    // ------------------------------------------------------------ appearance

    private void buildLook() {
        section(L.t("Оформление"));
        LinearLayout c = card();
        c.addView(preview());
        c.addView(ui.separator());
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
        c.addView(ui.iconRow("moon", L.t("Тема"), seg));
        {
            View amoled = toggle("AMOLED", ui.dark ? null : L.t("Только в тёмной теме."), "amoled", false, this::restyle);
            if (ui.dark) c.addView(amoled);
            else {
                android.widget.FrameLayout off = new android.widget.FrameLayout(this) {
                    @Override public boolean onInterceptTouchEvent(android.view.MotionEvent e) { return true; }
                };
                off.setAlpha(0.45f);
                off.addView(amoled);
                c.addView(off);
            }
        }
        c.addView(ui.separator());
        LinearLayout mv = ui.segmentedCompact(new String[]{L.t("Как в системе"), L.t("Всегда"), L.t("Выключены")},
                MotionRule.index(Motion.mode(this)), idx -> {
            prefs.edit().putString("motion", MotionRule.MODES[idx]).apply();          // works at once
            motionText();
        });
        c.addView(ui.iconRow("play", L.t("Анимации"), mv));
        for (int i = 0; i < mv.getChildCount(); i++) mv.getChildAt(i).getLayoutParams().height = -1;   // one name takes two lines
        motionNote = ui.text("", 13, ui.fgA(0.5f), false);
        motionNote.setLineSpacing(0, 1.15f);
        c.addView(motionNote, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));
        motionText();
    }

    private void motionText() {
        if (motionNote == null) return;
        String m = Motion.mode(this);
        motionNote.setText(m.equals("on") ? L.t("Flingport анимирует, даже если в системе анимации выключены. Круги от касания, окна и переходы между экранами рисует система — они как в ней.")
                : m.equals("off") ? L.t("Всё меняется сразу, без движения. Окна и переходы между экранами рисует система — они как в ней.")
                : Motion.system(this) > 0 ? L.t("Сейчас в системе анимации включены.")
                : L.t("Сейчас в системе анимации выключены, поэтому Flingport тоже не анимирует."));
    }

    /** Back from the notification shade or the system's settings: its switch may have changed. */
    @Override public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) motionText();
    }

    /** A small "now playing" card in the chosen colours. */
    private View preview() {
        LinearLayout p = ui.row();
        p.setPadding(ui.dp(10), ui.dp(8), ui.dp(10), ui.dp(10));
        View art = new View(this) {
            final Paint pt = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override protected void onDraw(Canvas cv) {
                pt.setColor(Ui.alpha(ui.accent, 0.22f));
                float r = ui.dp(10);
                cv.drawRoundRect(0, 0, getWidth(), getHeight(), r, r, pt);
                Ui.Glyph g = new Ui.Glyph("tv_play", ui.accent, 1.8f);
                int s = getWidth() / 2;
                g.setBounds(s / 2, s / 2, s / 2 + s, s / 2 + s);
                g.draw(cv);
            }
        };
        p.addView(art, Ui.lp(ui.dp(56), ui.dp(56)));
        LinearLayout t = ui.col();
        t.setPadding(ui.dp(12), 0, ui.dp(10), 0);
        TextView a = ui.text(L.t("Пример видео"), 16, ui.fg, true);
        a.setSingleLine(true);
        t.addView(a);
        TextView b = ui.text(L.t("Так будет выглядеть Flingport"), 13, ui.fgA(0.5f), false);
        b.setPadding(0, ui.dp(4), 0, ui.dp(8));
        t.addView(b);
        Ui.Progress pr = ui.new Progress();
        pr.set(0.4f);
        t.addView(pr, Ui.lp(-1, ui.dp(4)));
        p.addView(t, Ui.lpW(1));
        p.addView(ui.key("pause", null, 44, true, v -> {}));
        return p;
    }

    private void buildAccent() {
        section(L.t("Цвет акцента"));
        LinearLayout c = card();
        c.setPadding(ui.dp(8), ui.dp(14), ui.dp(8), ui.dp(12));
        String cur = Ui.accentId(this);
        java.util.List<String> ids = new java.util.ArrayList<>();
        for (String id : Ui.ACCENTS) if (!id.equals("you") || Ui.dynamicAvailable()) ids.add(id);
        LinearLayout row = null;
        for (int i = 0; i < ids.size(); i++) {
            if (i % 4 == 0) { row = ui.row(); c.addView(row, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 0 : 10, 0, 0)); }
            final String id = ids.get(i);
            row.addView(swatch(id, id.equals(cur)), Ui.lpW(1));
        }
        for (int i = ids.size(); i % 4 != 0; i++) row.addView(new View(this), Ui.lpW(1));   // keep the last row on the grid
        TextView name = ui.text(accentName(cur), 14, ui.fgA(0.6f), false);
        name.setGravity(Gravity.CENTER);
        c.addView(name, ui.margins(Ui.lp(-1, -2), 8, 12, 8, 0));
        if (!Ui.dynamicAvailable()) {
            TextView n = ui.text(L.t("Monet (цвета обоев) доступен с Android 12."), 12, ui.fgA(0.4f), false);
            n.setGravity(Gravity.CENTER);
            c.addView(n, ui.margins(Ui.lp(-1, -2), 8, 6, 8, 0));
        }
    }

    private View swatch(String id, boolean on) {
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
        v.setMinimumHeight(ui.dp(46));
        v.setContentDescription(accentName(id));
        v.setBackground(ui.rippleOval(0));
        v.setOnClickListener(x -> {
            if (id.equals(Ui.accentId(this))) return;
            prefs.edit().putString("accent", id).apply();
            restyle();
        });
        return v;
    }

    private static String accentName(String id) {
        switch (id) {
            case "you": return L.t("Monet — цвета обоев");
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

    // ------------------------------------------------------------ the main screen's layout

    /** The PC's "Вид панели": a preset, the keys' size, style and shape, tiles per row, and which
     *  blocks of the remote show in what order. Saved at once (prefs "remote_layout", the same the
     *  pencil on the main screen edits); the main screen takes it on return. */
    private LinearLayout panelBox;
    private String panelFocus;                                         // after a move: the block's row keeps TalkBack's focus

    private void buildPanel() {
        section(L.t("Вид панели"));
        panelBox = card();
        fillPanel();
    }

    private void savePanel(RemoteLayout l) {
        prefs.edit().putString("remote_layout", l.toString()).apply();
        fillPanel();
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
                idx -> savePanel(RemoteLayout.preset(presets[idx]))));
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
        TextView hint = ui.text(L.t("Блоки можно перетаскивать и на главном экране: карандаш над пультом."), 13, ui.fgA(0.5f), false);
        hint.setLineSpacing(0, 1.15f);
        c.addView(hint, ui.margins(Ui.lp(-1, -2), 12, 6, 12, 8));
        if (!l.same(new RemoteLayout())) {
            c.addView(ui.separator());
            c.addView(ui.row(L.t("Сбросить вид панели"), null, null, false, v -> savePanel(new RemoteLayout())));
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
        TextView t = ui.text(name, 15, shown ? ui.fg : ui.fgA(0.45f), false);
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
        FrameLayout ring = new FrameLayout(this);
        ring.setBackground(ui.ringFace());
        String[] names = {"up", "left", "right", "down"};
        int[] grav = {Gravity.TOP | Gravity.CENTER_HORIZONTAL, Gravity.START | Gravity.CENTER_VERTICAL,
                Gravity.END | Gravity.CENTER_VERTICAL, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL};
        int in = ui.dp(4 * ks), a = ui.dp(34 * ks);
        for (int i = 0; i < 4; i++) {
            FrameLayout.LayoutParams kp = new FrameLayout.LayoutParams(a, a, grav[i]);
            kp.setMargins(in, in, in, in);
            View k = ui.remoteKey(names[i], null, 34 * ks, Ui.K_ARROW, none);
            k.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            ring.addView(k, kp);
        }
        View ok = ui.remoteKey(null, "OK", 50 * ks, Ui.K_MAIN, none);
        ok.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        ring.addView(ok, new FrameLayout.LayoutParams(ui.dp(50 * ks), ui.dp(50 * ks), Gravity.CENTER));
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
        section(L.t("Пульт и трансляция"));
        LinearLayout c = card();
        c.addView(toggle(L.t("Уведомление с кнопками"), L.t("Пауза, перемотка и громкость на экране блокировки."), "notify", true));
        c.addView(ui.separator());
        if (TvAudio.seenBox(this)) {                                    // only where a box sits on a TV Flingport can drive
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
        c.addView(toggle(L.t("Чёткий LIVE"), L.t("1280 точек вместо 800: чётче, но менее плавно."), "live_sharp", false));
        c.addView(ui.separator());
        {   // one speed for the touchpad and the mouse: 0.5x to 2x, the middle is 1x
            LinearLayout r = ui.col();
            r.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(8));
            LinearLayout top = ui.row();
            top.addView(ui.text(L.t("Скорость стика, тачпада и мыши"), 16, ui.fg, false), Ui.lpW(1));
            TextView num = ui.text("", 14, ui.fgA(0.55f), false);
            top.addView(num);
            r.addView(top);
            Ui.Slider s = ui.new Slider();
            int v0 = prefs.getInt("pointer_sens", MainActivity.SENS_DEFAULT);
            num.setText(String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v0)));
            s.format = v -> String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v));
            s.set(v0);
            s.listener = (v, user) -> {
                num.setText(String.format(java.util.Locale.ROOT, "%.1f×", MainActivity.sensOf(v)));
                if (user) prefs.edit().putInt("pointer_sens", v).apply();
            };
            r.addView(s, ui.margins(Ui.lp(-1, ui.dp(36)), 0, 4, 0, 0));
            c.addView(r);
            c.addView(ui.separator());
        }
        c.addView(toggle(L.t("Аналоговый пульт"), L.t("Круг вместо кнопок-стрелок."), "analog_pad", false));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Быстрые кнопки"), L.t("Через отладку: кнопки без задержки."), "fast_keys", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Вибрация"), L.t("Отклик кнопок пульта и геймпада."), "haptics", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Кнопки громкости телефона"), L.t("Пока Flingport открыт."), "volKeys", true));
        c.addView(ui.separator());
        c.addView(toggle(L.t("Не отключать экран, пока открыт Flingport"), L.t("Телефон не уйдёт в спящий режим, пока вы пользуетесь пультом."), "keepOn", false));
    }

    private View toggle(String title, String hint, String key, boolean def) { return toggle(title, hint, key, def, null); }

    private View toggle(String title, String hint, String key, boolean def, Runnable after) {
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(12), ui.dp(10), ui.dp(8), ui.dp(10));
        LinearLayout t = ui.col();
        t.addView(ui.text(title, 16, ui.fg, false));
        if (hint != null && !hint.isEmpty()) {
            TextView h = ui.text(hint, 13, ui.fgA(0.5f), false);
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

    /** Seeking YouTube on the TV: with keys (nothing to set up), or exactly — Flingport linked to the
     *  TV's YouTube with its code (the Lounge API: seek to a second, speed, next / previous). */
    private void buildYoutube() {
        section("YouTube");
        LinearLayout c = card();
        YtLounge yt = new YtLounge(this);
        boolean exact = "lounge".equals(prefs.getString("yt_seek", "keys")) && yt.paired()
                && yt.here(prefs.getString("host", null), prefs.getString("name", null));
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
                    new Runnable[]{() -> new Thread(() -> {
                        try {
                            yt.pair(code.getText().toString());
                            yt.linkedOn(tv, tvName);
                            prefs.edit().putString("yt_seek", "lounge").apply();
                            runOnUiThread(this::restyle);
                        } catch (Exception e) {
                            runOnUiThread(() -> android.widget.Toast.makeText(this, L.t("Не получилось: ") + e.getMessage(), android.widget.Toast.LENGTH_LONG).show());
                        }
                    }).start(), this::restyle});
        }), Ui.lp(-1, -2));
        c.addView(box);
        TextView hint = ui.text(exact
                ? L.f("Подключено: %s. Перемотка на секунду, скорость, следующее и предыдущее видео.", yt.screenName() == null ? "YouTube" : yt.screenName())
                : L.t("Точно — перемотка до секунды и скорость."), 13, ui.fgA(0.5f), false);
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

    // ------------------------------------------------------------ climate

    private void buildClimate() {
        section(L.t("Климат"));
        card().addView(ui.row(L.t("Термостат и температура"), "gear", "Home Assistant", false, v -> ClimateActivity.open(this)));
    }

    // ------------------------------------------------------------ widgets

    private WidgetSettings widgets;

    private void buildWidgets() {
        section(L.t("Виджеты"));
        widgets = new WidgetSettings(this, ui, card());
        String one = getIntent().getStringExtra("widget");           // from the card's menu
        getIntent().removeExtra("widget");
        if (one != null) root.post(() -> widgets.edit(one));
    }

    @Override protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        if (req == WidgetSettings.REQ_FILE && res == RESULT_OK && data != null) widgets.picked(data.getData());
    }

    // ------------------------------------------------------------ keys and permissions

    /** Pairing keys, each reset on its own: the rest of Flingport (TVs, tiles, settings) stays. */
    private void buildKeys() {
        section(L.t("Ключи и разрешения"));
        LinearLayout c = card();
        c.addView(ui.row(L.t("Ключи телевизоров"), "tv_play", null, false, v -> KeysActivity.open(this)));   // the list, forget one, to a file and back
        c.addView(ui.separator());
        c.addView(ui.row(L.t("Сбросить связь пульта"), "tv_plus", null, false, v -> confirmReset(
                L.t("Сбросить связь пульта?"),
                L.t("Flingport сделает новый ключ пульта и забудет связанные ТВ. Чтобы снова управлять телевизором, нажмите «Связать» и введите код с его экрана."),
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
        TextView hint = ui.text(L.t("Если ТВ перестал принимать команды. Список ТВ, плитки и настройки сохранятся."), 13, ui.fgA(0.5f), false);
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

    private void buildLanguage() {
        section(L.t("Язык"));
        LinearLayout c = card();
        LinearLayout seg = ui.segmentedCompact(new String[]{"RU", "EN"}, L.english() ? 1 : 0, idx -> {
            boolean en = idx == 1, was = L.english();
            L.setLang(this, en ? "en" : "ru");
            if (en != was) restyle();
        });
        c.addView(ui.iconRow("globe", L.english() ? "Language" : "Язык", seg));
    }

    @Override protected void onResume() {
        super.onResume();
        if (updater != null) updater.resumed();          // back from "Install unknown apps": offer the update again
    }

    static final String REPO_URL = "https://github.com/orfixe/flingport";
    static final String ORIGINAL_URL = "https://github.com/tatianathevisionary/fling";

    private void open(String url) {
        try { startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))); }
        catch (Exception ignored) {}
    }

    /** About the project: the version and updates, GitHub, help; who made it and the build, only here. */
    private void buildAbout() {
        section(L.t("О проекте"));
        LinearLayout c = card();
        if (BuildConfig.SELF_UPDATE) {                   // the GitHub build; Play updates the app itself
            c.addView(ui.row(L.t("Проверить обновления"), "refresh", Updater.installedVersion(this), false, v -> updater.check(true)));
            c.addView(toggle(L.t("Сообщать о новых версиях"), L.t("Проверка раз в сутки, в том числе когда приложение закрыто."),
                    "upd_notify", true, () -> Updater.background(this)));
            c.addView(toggle(L.t("Устанавливать обновления автоматически"), L.t("Скачивает и ставит новую версию, когда приложение закрыто. Android может один раз попросить подтверждение."),
                    "upd_auto", true));
        } else {
            c.addView(ui.row(L.t("Версия"), "refresh", Updater.installedVersion(this), false, null));
        }
        c.addView(ui.row("GitHub", "github", "orfixe/flingport", false, v -> open(REPO_URL)));
        c.addView(ui.row(L.t("Как пользоваться"), "help", null, false, v -> Help.show(this, ui)));
        c.addView(ui.row(L.t("Первые шаги"), "gear", null, false, v -> {   // shows on the main screen
            prefs.edit().putBoolean("setup_shown", false).apply();
            finish();
        }));
        c.addView(ui.row(L.t("Лицензии открытого ПО"), "clipboard", null, false, v -> Licences.show(this, ui)));
        c.addView(ui.row(L.t("Отчёт для разработчика"), "send", null, false, v -> Diag.report(this)));
        c.addView(ui.row(L.t("Показать подсказки снова"), "refresh", null, false, v -> {
            getSharedPreferences("fling", MODE_PRIVATE).edit().putBoolean("help_seen", false).apply();
            finish();                                    // the main screen runs the tips when it comes back
        }));
        String build = L.t("Сборка") + " " + BuildConfig.VERSION_NAME + " (" + BuildConfig.VERSION_CODE + ") · "
                + BuildConfig.GIT_COMMIT + " · " + BuildConfig.BUILD_DATE;
        TextView bi = ui.text(build, 12, ui.fgA(0.45f), false);
        bi.setGravity(Gravity.CENTER);
        bi.setTextIsSelectable(true);
        root.addView(bi, ui.margins(Ui.lp(-1, -2), 12, 10, 12, 0));
        TextView credit = ui.text(L.t("Flingport — порт Fling (Damion Rashford, Tatiana). Разработка: orfixe. Лицензия MIT."), 12, ui.fgA(0.45f), false);
        credit.setGravity(Gravity.CENTER);
        credit.setLineSpacing(0, 1.2f);
        credit.setOnClickListener(v -> open(ORIGINAL_URL));
        root.addView(credit, ui.margins(Ui.lp(-1, -2), 12, 0, 12, 12));
    }
}
