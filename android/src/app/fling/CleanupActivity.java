// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** "TV cleanup": the maker's ad, promo and telemetry apps found on this TV, by risk; nothing is
 *  ticked for the person; "Disable selected" asks first, "Restore all" undoes what FlingPort did. */
public class CleanupActivity extends Activity {
    private final Handler h = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "tv-cleanup");
        t.setDaemon(true);
        return t;
    });
    private Ui ui;
    private Adb adb;
    private String host;
    private int port;

    private TvCleanup.Detection det;
    private boolean busy, expertOpen;
    private final Map<String, Ui.Tick> boxes = new LinkedHashMap<>();
    private Ui.Tick animBox;
    private LinearLayout body;
    private TextView status, apply, restore;
    private View refresh;

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        ui = new Ui(this);
        adb = new Adb(this);
        host = getIntent().getStringExtra("host");
        port = getIntent().getIntExtra("port", 5555);
        build();
        load();
    }

    @Override protected void onDestroy() { io.shutdownNow(); super.onDestroy(); }

    // ================================================================ look

    private Drawable press(int base, float r) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, ui.round(Ui.blend(base, ui.accent, ui.dark ? 0.38f : 0.26f), r));
        s.addState(new int[]{}, ui.round(base, r));
        s.setExitFadeDuration(160);
        return ui.ripple(s, ui.round(0xFFFFFFFF, r));
    }

    private Drawable pressOval(int base) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, ui.oval(Ui.blend(base, ui.accent, ui.dark ? 0.38f : 0.26f)));
        s.addState(new int[]{}, ui.oval(base));
        s.setExitFadeDuration(160);
        return ui.ripple(s, ui.oval(0xFFFFFFFF));
    }

    private TextView button(String label, int textColor, int base, View.OnClickListener on) {
        TextView t = ui.new Fit(label, 14, textColor, true, 4);       // two buttons in a row: a long name on two lines, not "Оптимизац…"
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(ui.dp(48));
        t.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        t.setBackground(press(base, 14));
        t.setOnClickListener(on);
        return t;
    }

    /** A row that is picked by a tap anywhere on it. */
    private void pickable(LinearLayout r, Ui.Tick t, String name) {
        r.setBackground(ui.rippleRound(0, 12));
        r.setContentDescription(name);
        picked(r, t, false);
        r.setOnClickListener(v -> { if (!busy) { picked(r, t, !t.on); syncButtons(); } });
    }

    private void picked(View r, Ui.Tick t, boolean on) {
        t.set(on);
        r.setSelected(on);
        if (Build.VERSION.SDK_INT >= 30) r.setStateDescription(on ? L.t("Включено") : L.t("Выключено"));
    }

    private int riskColor(String risk) {
        return risk.equals(TvCleanup.SAFE) ? ui.greenInk : risk.equals(TvCleanup.CAUTION) ? ui.orangeInk : ui.redInk;
    }

    private void build() {
        Window w = getWindow();
        w.setBackgroundDrawable(new ColorDrawable(ui.page));
        w.setStatusBarColor(0);
        w.setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            w.setDecorFitsSystemWindows(false);
            w.getDecorView();
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
            }
        } else {
            int f = View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (!ui.dark) f |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            w.getDecorView().setSystemUiVisibility(f);
        }
        FrameLayout outer = new FrameLayout(this);
        outer.setBackgroundColor(ui.page);
        LinearLayout root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), 0);
        outer.addView(root, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER_HORIZONTAL));
        ui.column(root, 560);
        setContentView(outer);
        outer.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : ins.consumeSystemWindowInsets();
        });

        LinearLayout header = ui.row();
        header.setPadding(0, ui.dp(6), 0, ui.dp(8));
        View back = ui.key("left", null, 36, false, v -> finish());
        back.setBackground(pressOval(ui.tonal));
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        TextView title = ui.new Fit(L.t("Оптимизация ТВ"), 24, ui.fg, true, 2);   // was cut at the edge with no "…" at a large font
        title.setPaddingRelative(ui.dp(10), 0, ui.dp(8), 0);
        header.addView(title, Ui.lpW(1));
        refresh = ui.key("refresh", null, 36, false, v -> { if (!busy) load(); });
        refresh.setBackground(pressOval(ui.tonal));
        refresh.setContentDescription(L.t("Обновить"));
        header.addView(refresh);
        root.addView(header);
        ui.reach(root, back);
        ui.reach(root, refresh);

        status = ui.text("", 13, ui.mute, false);
        status.setPadding(ui.dp(4), 0, ui.dp(4), ui.dp(8));
        root.addView(status);

        ScrollView scroll = ui.new Page();
        scroll.setVerticalScrollBarEnabled(false);
        body = ui.col();
        body.setPadding(0, 0, 0, ui.dp(12));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout bar = ui.row();
        final android.content.res.Configuration cf = getResources().getConfiguration();
        final boolean narrow = cf.screenWidthDp / cf.fontScale < 260;        // large letters: one above the other
        if (narrow) bar.setOrientation(LinearLayout.VERTICAL);
        bar.setPadding(0, ui.dp(8), 0, ui.dp(12));
        restore = button("", ui.onTonal, ui.tonal, v -> restoreAll());
        apply = button("", ui.onAccent, ui.accent, v -> disableSelected());
        if (narrow) {
            bar.addView(restore, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
            bar.addView(apply, Ui.lp(-1, -2));
        } else {
            bar.addView(restore, ui.margins(new LinearLayout.LayoutParams(0, -1, 1), 0, 0, 8, 0));   // -1: both as tall as the taller one
            bar.addView(apply, new LinearLayout.LayoutParams(0, -1, 1.4f));
        }
        root.addView(bar);
        syncButtons();
    }

    private void say(String s, int color) { status.setText(s); status.setTextColor(color); status.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE); }

    /** A card in the list's place: there is no list, or not yet. */
    private void instead(View card) {
        say("", ui.mute);
        body.removeAllViews();
        body.addView(card, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
    }

    private void syncButtons() {
        int n = 0;
        for (Ui.Tick c : boxes.values()) if (c.on) n++;
        if (animBox != null && animBox.on) n++;
        int mine = det == null ? 0 : TvCleanup.mine(this, det.key).size() + (TvCleanup.anim(this, det.key).isEmpty() ? 0 : 1);
        apply.setText(L.t("Отключить выбранное") + (n > 0 ? " (" + n + ")" : ""));
        restore.setText(L.t("Вернуть всё") + (mine > 0 ? " (" + mine + ")" : ""));
        apply.setEnabled(!busy && n > 0);
        apply.setAlpha(apply.isEnabled() ? 1f : 0.45f);
        restore.setEnabled(!busy);
        restore.setAlpha(busy ? 0.45f : 1f);
        restore.setVisibility(mine > 0 ? View.VISIBLE : View.GONE);       // nothing changed yet: nothing to bring back
        apply.setVisibility(det == null ? View.GONE : View.VISIBLE);
    }

    // ================================================================ the TV

    /** "Повторить" when the TV wants its permission: only now does it ask on its screen, so say where to look. */
    private void again() {
        boolean asks = InstallActivity.unasked();
        if (asks) adb.promptNow(host);
        load();
        if (asks) instead(ui.state("tv_play", L.t("На ТВ: «Разрешить отладку?» → «Всегда разрешать» → «Разрешить»."), null, null));
    }

    private void load() {
        if (host == null) { instead(ui.noTv(this)); refresh.setVisibility(View.GONE); return; }
        busy = true;
        if (body.getChildCount() == 0 || det == null) instead(ui.state("tv_play", L.t("Смотрю, что установлено на ТВ…"), null, null));
        else say(L.t("Смотрю, что установлено на ТВ…"), ui.mute);
        syncButtons();
        io.execute(() -> {
            TvCleanup.Detection d;
            try {
                TvCleanup.load(this);
                try (AdbLink link = AdbLink.open(adb, host, port)) { d = TvCleanup.detect(link, host); }
            } catch (Exception e) {
                d = new TvCleanup.Detection();
                d.error = InstallActivity.why(e);
            }
            final TvCleanup.Detection got = d;
            h.post(() -> { if (!isFinishing() && !isDestroyed()) show(got); });
        });
    }

    private void show(TvCleanup.Detection d) {
        busy = false;
        boxes.clear();
        animBox = null;
        body.removeAllViews();
        if (d.error != null) {
            det = null;
            instead(ui.state("tv_play", d.error, L.t("Повторить"), this::again));
            syncButtons();
            return;
        }
        det = d;
        List<String> mine = TvCleanup.mine(this, d.key);

        // the TV, and what to know before touching anything
        LinearLayout top = ui.card();
        top.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        LinearLayout who = ui.row();
        who.addView(ui.disc("tv_play", ui.onTonal, ui.tonal), ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 0, 0, 12, 0));
        LinearLayout names = ui.col();
        names.addView(ui.text(d.title().isEmpty() ? L.t("Неизвестный ТВ") : d.title(), 16, ui.fg, true));
        String os = d.props.get("android");
        StringBuilder vend = new StringBuilder(os == null || os.isEmpty() ? "" : "Android " + os);
        for (String v : d.vendors) if (!v.equals("android")) vend.append(vend.length() > 0 ? " · " : "").append(TvCleanup.vendorTitle(v));
        if (vend.length() > 0) names.addView(ui.text(vend.toString(), 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        who.addView(names, Ui.lpW(1));
        top.addView(who);
        TextView warn = ui.text(L.t("FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё»."), 13, ui.orangeInk, false);
        warn.setLineSpacing(0, 1.15f);
        top.addView(warn, ui.margins(Ui.lp(-1, -2), 0, 12, 0, 0));
        body.addView(top, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 10));

        final List<String> back = TvCleanup.cameBack(d, mine);
        if (!back.isEmpty()) {                                      // after a firmware update: what is on again, off again with one tap
            StringBuilder apps = new StringBuilder();
            for (String p : back) apps.append(apps.length() > 0 ? ", " : "").append(d.offer(p).tweak.name);
            LinearLayout bc = ui.card();
            bc.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
            bc.addView(ui.text(L.f("ТВ включил обратно: %s", apps), 15, ui.fg, true));
            bc.addView(button(L.t("Отключить снова"), ui.onTonal, ui.tonal, v -> disable(back, false)), ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
            body.addView(bc, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 10));
        }

        int on = 0;
        for (String risk : TvCleanup.RISKS) {
            List<TvCleanup.Offer> group = new ArrayList<>();
            for (TvCleanup.Offer o : d.offers) if (o.tweak.risk.equals(risk)) group.add(o);
            if (group.isEmpty()) continue;
            for (TvCleanup.Offer o : group) if (!o.disabled) on++;
            int color = riskColor(risk);
            boolean expert = risk.equals(TvCleanup.EXPERT);
            LinearLayout card = ui.card();
            boolean keyed = !risk.equals(TvCleanup.CAUTION);        // a key in the head is tall enough by itself
            card.setPadding(ui.dp(6), ui.dp(keyed ? 2 : 12), ui.dp(6), ui.dp(6));
            LinearLayout head = ui.row();
            head.setPaddingRelative(ui.dp(8), 0, ui.dp(4), 0);
            String word = risk.equals(TvCleanup.SAFE) ? L.t("Безопасно") : risk.equals(TvCleanup.CAUTION) ? L.t("Осторожно") : L.t("Для опытных");
            head.addView(ui.icon(risk.equals(TvCleanup.SAFE) ? "shield" : expert ? "gear" : "help", color, 22), ui.margins(Ui.lp(ui.dp(22), ui.dp(22)), 0, 0, 10, 0));
            head.addView(ui.text(word + " · " + group.size(), 16, color, true), Ui.lpW(1));
            final LinearLayout rows = ui.col();
            if (expert) {                                           // folded and red
                TextView tog = small(expertOpen ? L.t("Скрыть") : L.t("Показать"));
                tog.setOnClickListener(v -> {
                    expertOpen = !expertOpen;
                    rows.setVisibility(expertOpen ? View.VISIBLE : View.GONE);
                    tog.setText(expertOpen ? L.t("Скрыть") : L.t("Показать"));
                });
                head.addView(tog);
                rows.setVisibility(expertOpen ? View.VISIBLE : View.GONE);
            }
            if (risk.equals(TvCleanup.SAFE)) {                      // the whole safe group with one tap; the others one by one
                TextView all = small(L.t("Все"));
                all.setOnClickListener(v -> {
                    if (busy) return;
                    boolean want = false;
                    for (TvCleanup.Offer o : group) if (boxes.containsKey(o.pkg)) want |= !boxes.get(o.pkg).on;
                    for (TvCleanup.Offer o : group) if (boxes.containsKey(o.pkg)) picked((View) boxes.get(o.pkg).getParent(), boxes.get(o.pkg), want);
                    syncButtons();
                });
                head.addView(all);
            }
            card.addView(head);
            String hint = risk.equals(TvCleanup.SAFE) ? L.t("Реклама, промо, телеметрия и демо-режимы: то, чем вы пользуетесь, продолжит работать.")
                    : risk.equals(TvCleanup.CAUTION) ? L.t("Какая функция пропадёт, сказано в описании.")
                    : L.t("Системные части, на которые опираются некоторые ТВ. Только если понимаете, что делаете.");
            TextView hv = ui.text(hint, 13, ui.mute, false);
            hv.setLineSpacing(0, 1.15f);
            hv.setPadding(ui.dp(8), ui.dp(keyed ? 0 : 6), ui.dp(8), ui.dp(6));
            card.addView(hv);
            for (TvCleanup.Offer o : group) rows.addView(row(o, mine.contains(o.pkg)));
            card.addView(rows);
            body.addView(card, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 10));
        }

        // animations
        Map<String, String> saved = TvCleanup.anim(this, d.key);
        LinearLayout ac = ui.card();
        ac.setPadding(ui.dp(6), ui.dp(6), ui.dp(6), ui.dp(6));
        LinearLayout ar = ui.row();
        ar.setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(8));
        ar.addView(ui.disc("bolt", ui.onTonal, ui.tonal), ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 0, 0, 12, 0));
        LinearLayout at = ui.col();
        at.addView(ui.text(L.t("Анимации быстрее (×0,5)"), 15, ui.fg, true));
        StringBuilder now = new StringBuilder();
        String[] words = {L.t("окна"), L.t("переходы"), L.t("анимации")};
        int wi = 0;
        for (String k : TvCleanup.ANIM_KEYS) now.append(now.length() > 0 ? ", " : "").append(words[wi++]).append(' ').append("null".equals(d.anim.get(k)) ? "1" : d.anim.get(k));
        TextView about = ui.text(L.t("Окна, переходы и анимации интерфейса в два раза короче. Сейчас: ") + now
                + L.t(". Прежние значения FlingPort запомнит и вернёт кнопкой «Вернуть всё»."), 13, ui.mute, false);
        at.addView(about, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        ar.addView(at, Ui.lpW(1));
        if (saved.isEmpty()) {
            animBox = ui.new Tick();
            ar.addView(animBox, ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
            pickable(ar, animBox, L.t("Анимации быстрее (×0,5)") + ". " + about.getText());
        } else at.addView(ui.text(L.t("изменено FlingPort"), 12, ui.accentInk, true), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        ac.addView(ar);
        body.addView(ac, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 10));

        TextView note = ui.text((d.vendors.contains("amazon")
                ? L.t("Это Fire OS (Amazon), а не Google TV. Часть служб Amazon защищена и не отключится, а обновление Fire OS может включить отключённое обратно.") + "\n" : "")
                + (back.isEmpty() ? L.t("После обновления прошивки ТВ может включить приложения обратно — отключите их снова.") : ""), 12, ui.mute, false);
        note.setPadding(ui.dp(6), 0, ui.dp(6), ui.dp(8));
        if (note.length() > 0) body.addView(note);
        TextView liability = ui.text(L.t("Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций."), 12, ui.mute, false);
        liability.setPadding(ui.dp(6), 0, ui.dp(6), ui.dp(8));        // said again, in red, in the question before anything changes
        body.addView(liability);

        say(d.offers.isEmpty() ? L.t("На этом ТВ нет приложений из списков FlingPort — чистить нечего.")
                : L.f("Найдено на ТВ: %d, из них включено: %d. Ничего не отмечено — выберите сами.", d.offers.size(), on), ui.mute);
        syncButtons();
    }

    private TextView small(String name) {
        TextView t = ui.text(name, 14, ui.accentInk, true);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(ui.dp(48));
        t.setMinWidth(ui.dp(48));
        t.setPadding(ui.dp(12), 0, ui.dp(12), 0);
        t.setBackground(ui.rippleRound(0, 12));
        return t;
    }

    private View row(TvCleanup.Offer o, boolean mine) {
        LinearLayout r = ui.row();
        r.setPadding(ui.dp(8), ui.dp(8), ui.dp(8), ui.dp(8));
        ImageView ic;
        Bitmap b = TvIcons.icon(this, o.pkg);
        if (b == null) ic = ui.disc("apps", ui.onSurfVar, ui.surfVar);
        else { ic = new ImageView(this); ic.setImageBitmap(b); }
        ic.setAlpha(o.disabled ? 0.45f : 1f);
        r.addView(ic, ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 0, 0, 12, 0));
        LinearLayout t = ui.col();
        t.addView(ui.text(o.tweak.name, 15, o.disabled ? ui.mute : ui.fg, true));
        if (o.tweak.risk.equals(TvCleanup.EXPERT)) t.addView(ui.text(o.pkg, 12, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        t.addView(ui.text(o.tweak.desc(), 13, ui.fgA(0.72f), false), ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        if (o.tweak.tvs > 0) t.addView(ui.text(L.f("отключают на %d ТВ", o.tweak.tvs), 12, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        if (o.disabled) t.addView(ui.text(mine ? L.t("отключено FlingPort") : L.t("уже отключено"), 12, mine ? ui.accentInk : ui.mute, true),
                ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        r.addView(t, Ui.lpW(1));
        if (!o.disabled) {
            Ui.Tick c = ui.new Tick();
            r.addView(c, ui.margins(Ui.lp(-2, -2), 10, 0, 0, 0));
            boxes.put(o.pkg, c);
            pickable(r, c, o.tweak.name + ". " + o.tweak.desc());
        }
        return r;
    }

    // ================================================================ actions

    private void disableSelected() {
        List<String> pkgs = new ArrayList<>();
        for (Map.Entry<String, Ui.Tick> e : boxes.entrySet()) if (e.getValue().on) pkgs.add(e.getKey());
        disable(pkgs, animBox != null && animBox.on);
    }

    /** Asks first, always. */
    private void disable(final List<String> pkgs, final boolean anim) {
        if (busy || det == null) return;
        final TvCleanup.Detection d = det;
        StringBuilder lines = new StringBuilder();
        int shown = 0;
        for (String p : pkgs) if (shown++ < 12) lines.append("\n• ").append(d.offer(p).tweak.name);
        if (anim && shown++ < 12) lines.append("\n• ").append(L.t("Анимации быстрее (×0,5)"));
        int total = pkgs.size() + (anim ? 1 : 0);
        if (total == 0) return;
        if (total > 12) lines.append("\n").append(L.f("…и ещё %d", total - 12));
        ui.askRisky(this, L.f("Отключить на «%s»: %d?", d.title(), total),
                L.t("FlingPort не проверялся на этом ТВ, возможны сбои. Любое изменение отменяет кнопка «Вернуть всё».") + "\n" + lines,
                ui.text(L.t("Все изменения вы вносите на свой риск. FlingPort и его авторы не несут ответственности за последствия любых ваших действий с телевизором, включая сбои в работе и потерю функций."), 13, ui.redInk, false),
                new String[]{L.t("Да, отключить"), L.t("Отмена")}, new Runnable[]{() -> {
                    busy = true;
                    syncButtons();
                    final List<String> had = TvCleanup.mine(this, d.key);
                    final boolean hadAnim = !TvCleanup.anim(this, d.key).isEmpty();
                    TvCleanup.note(this, d.key, pkgs);               // before the first change: a way back whatever happens
                    if (anim) TvCleanup.animNote(this, d);
                    io.execute(() -> {
                        List<TvCleanup.Result> res = new ArrayList<>();
                        final List<TvCleanup.Result> animRes = new ArrayList<>();
                        Set<String> now = null;
                        try (AdbLink link = AdbLink.open(adb, host, port)) {
                            int i = 0;
                            for (String p : pkgs) {
                                final String msg = L.f("Отключаю %d из %d: %s…", ++i, pkgs.size(), p);
                                h.post(() -> say(msg, ui.mute));
                                res.add(TvCleanup.disable(link, d, p));
                            }
                            if (anim) animRes.addAll(TvCleanup.animApply(link));
                            if (!pkgs.isEmpty()) now = TvCleanup.offNow(link);
                            if (now != null) res = TvCleanup.held(res, now, L.t("ТВ сразу включил обратно"));
                        } catch (Exception e) {
                            for (String p : pkgs) if (res.size() < pkgs.indexOf(p) + 1) res.add(new TvCleanup.Result(p, false, String.valueOf(e.getMessage())));
                            if (anim && animRes.isEmpty()) animRes.add(new TvCleanup.Result("", false, ""));   // no link: nothing was sent
                        }
                        boolean animOk = true;
                        for (TvCleanup.Result r : animRes) animOk &= r.ok;
                        final List<String> failed = new ArrayList<>();
                        StringBuilder bad = new StringBuilder();
                        for (TvCleanup.Result r : res) if (!r.ok) { failed.add(r.pkg); bad.append("\n✗ ").append(r.pkg).append(" — ").append(r.msg); }
                        TvCleanup.settle(this, d.key, res, animRes, had, hadAnim);
                        if (now != null) { List<String> on = new ArrayList<>(pkgs); on.removeAll(now); TvCleanup.drop(this, d.key, on); }   // on, says the TV: nothing to bring back
                        final String text = L.f("Отключено: %d из %d.", res.size() - failed.size(), res.size())
                                + (anim ? " " + (animOk ? L.t("Анимации: 0,5.") : L.t("Анимации: не вышло.")) : "")
                                + (failed.isEmpty() ? "" : "\n" + L.t("Не вышло:") + bad)
                                + "\n" + L.t("Если что-то работает не так — нажмите «Вернуть всё».");
                        h.post(() -> { if (!isFinishing() && !isDestroyed()) done(text, failed.isEmpty()); });
                    });
                }, null});
    }

    private void restoreAll() {
        if (busy || det == null) return;
        final TvCleanup.Detection d = det;
        final List<String> pkgs = TvCleanup.mine(this, d.key);
        final Map<String, String> anim = TvCleanup.anim(this, d.key);
        int n = pkgs.size() + (anim.isEmpty() ? 0 : 1);
        if (n == 0) return;
        ui.ask(this, L.f("Включить обратно всё, что FlingPort изменил на «%s» (%d)?", d.title(), n), null, null,
                new String[]{L.t("Вернуть всё"), L.t("Отмена")}, new Runnable[]{() -> {
                    busy = true;
                    syncButtons();
                    io.execute(() -> {
                        final List<String> ok = new ArrayList<>();
                        StringBuilder bad = new StringBuilder();
                        boolean animOk = false;
                        try (AdbLink link = AdbLink.open(adb, host, port)) {
                            int i = 0;
                            for (String p : pkgs) {
                                final String msg = L.f("Включаю %d из %d: %s…", ++i, pkgs.size(), p);
                                h.post(() -> say(msg, ui.mute));
                                TvCleanup.Result r = TvCleanup.enable(link, p);
                                if (r.ok) ok.add(p); else bad.append("\n✗ ").append(p).append(" — ").append(r.msg);
                            }
                            if (!anim.isEmpty()) animOk = TvCleanup.animRestore(link, anim);
                        } catch (Exception e) { bad.append("\n✗ ").append(e.getMessage()); }
                        TvCleanup.drop(this, d.key, ok);
                        if (animOk) TvCleanup.animClear(this, d.key);
                        final boolean all = ok.size() == pkgs.size() && (anim.isEmpty() || animOk);
                        final String text = L.f("Включено обратно: %d из %d.", ok.size(), pkgs.size())
                                + (anim.isEmpty() ? "" : " " + (animOk ? L.t("Анимации: как было.") : L.t("Анимации: не вышло.")))
                                + (bad.length() == 0 ? "" : "\n" + L.t("Не вышло:") + bad);
                        h.post(() -> { if (!isFinishing() && !isDestroyed()) done(text, all); });
                    });
                }, null});
    }

    /** The result stays in the status line; the list is read from the TV again. */
    private void done(String text, boolean ok) {
        final int color = ok ? ui.fgA(0.75f) : ui.orangeInk;
        io.execute(() -> {
            TvCleanup.Detection d;
            try (AdbLink link = AdbLink.open(adb, host, port)) { d = TvCleanup.detect(link, host); }
            catch (Exception e) { d = null; }
            final TvCleanup.Detection got = d;
            h.post(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (got != null && got.error == null) show(got); else { busy = false; syncButtons(); }
                say(text, color);
            });
        });
    }
}
