// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.app.Dialog;
import android.graphics.drawable.ColorDrawable;
import android.text.InputType;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** The infrared remote's screens: adding a TV (brand → "does Power work?" → name) and the
 *  extra keys an IR TV gets on the remote (digits, channels, source). Shown only on phones
 *  with an IR emitter. */
final class IrUi {
    private IrUi() {}

    // ------------------------------------------------------------ adding a TV

    /** Full screen, like the TV chooser: brand, the Power test through its code sets, a name. */
    static void add(Activity a, Ui ui, IrRemote ir, Consumer<Discovery.Device> done) {
        Dialog dlg = new Dialog(a, android.R.style.Theme_DeviceDefault_NoActionBar);
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE);
        ScrollView sv = ui.new Page();
        sv.setFillViewport(true);
        sv.setOnApplyWindowInsetsListener((v, ins) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets b = ins.getInsets(android.view.WindowInsets.Type.systemBars()
                        | android.view.WindowInsets.Type.displayCutout() | android.view.WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });
        LinearLayout root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), ui.dp(24));
        android.widget.FrameLayout mid = new android.widget.FrameLayout(a);
        mid.addView(root, new android.widget.FrameLayout.LayoutParams(-1, -2, Gravity.CENTER_HORIZONTAL));
        ui.column(root, 560);
        sv.addView(mid);
        dlg.setContentView(sv);
        Window w = dlg.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(ui.page));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.setStatusBarColor(ui.page);
            w.setNavigationBarColor(ui.page);
            if (android.os.Build.VERSION.SDK_INT >= 30) {               // dark signs on a light page: a dialog doesn't take them from its screen
                w.getDecorView();
                android.view.WindowInsetsController c = w.getInsetsController();
                int light = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                if (c != null) c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
            } else if (!ui.dark) w.getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        }
        Flow f = new Flow(a, ui, ir, dlg, root, done);
        dlg.setOnKeyListener((d, code, e) -> {
            if (code != KeyEvent.KEYCODE_BACK || e.getAction() != KeyEvent.ACTION_UP) return code == KeyEvent.KEYCODE_BACK;
            f.back();
            return true;
        });
        if (android.os.Build.VERSION.SDK_INT >= 33)                 // predictive back: no key event any more
            dlg.getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, f::back);
        f.brands();
        dlg.show();
    }

    private static final class Flow {
        final Activity a; final Ui ui; final IrRemote ir; final Dialog dlg; final LinearLayout root;
        final Consumer<Discovery.Device> done;
        int step;                                                 // 0 brands, 1 test, 2 name
        String brand;
        int variant = 1;

        Flow(Activity a, Ui ui, IrRemote ir, Dialog dlg, LinearLayout root, Consumer<Discovery.Device> done) {
            this.a = a; this.ui = ui; this.ir = ir; this.dlg = dlg; this.root = root; this.done = done;
        }

        void back() {
            if (step == 2) test();
            else if (step == 1) brands();
            else dlg.dismiss();
        }

        private void head(String title) {
            root.removeAllViews();
            LinearLayout h = ui.row();
            h.setGravity(Gravity.CENTER_VERTICAL);
            h.setPaddingRelative(0, ui.dp(6), ui.dp(4), 0);
            View bk = ui.key("left", null, 36, false, v -> back());
            bk.setContentDescription(L.t("Назад"));
            h.addView(bk);
            TextView t = ui.text(title, 26, ui.fg, true);
            t.setPaddingRelative(ui.dp(10), 0, 0, 0);
            h.addView(t, Ui.lpW(1));
            root.addView(h, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 16));
        }

        void brands() {
            step = 0;
            head(L.t("Добавить по ИК"));
            EditText find = ui.field(L.t("Поиск"), false);          // some forty of them
            root.addView(find, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 12));
            LinearLayout grid = ui.col();
            root.addView(grid, Ui.lp(-1, -2));
            show(grid, "");
            find.addTextChangedListener(new android.text.TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int i, int c, int n) {}
                @Override public void onTextChanged(CharSequence s, int i, int c, int n) {}
                @Override public void afterTextChanged(android.text.Editable s) { show(grid, s.toString().trim().toLowerCase(java.util.Locale.ROOT)); }
            });
        }

        /** The brands with these letters, two in a line. */
        private void show(LinearLayout grid, String letters) {
            grid.removeAllViews();
            List<View> cells = new ArrayList<>();
            for (String b : IrProto.brands()) {
                if (!b.toLowerCase(java.util.Locale.ROOT).contains(letters)) continue;
                TextView n = ui.new Fit(b, 16, ui.onTonal, true, 2);
                n.setGravity(Gravity.CENTER);
                n.setMinHeight(ui.dp(60));
                n.setPadding(ui.dp(10), ui.dp(10), ui.dp(10), ui.dp(10));
                n.setBackground(ui.rippleRound(ui.tonal, 16));
                n.setOnClickListener(v -> { brand = b; variant = 1; test(); });
                cells.add(n);
            }
            if (cells.isEmpty()) {
                grid.addView(ui.text(L.t("Устройства не найдены"), 14, ui.mute, false), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 0));
                return;
            }
            if (cells.size() % 2 == 1) cells.add(new android.widget.Space(a));         // the last alone keeps its half
            ui.grid(grid, cells, 2, 0);
        }

        void test() {
            step = 1;
            IrProto.Set s = IrProto.set(brand, variant);
            int of = IrProto.variants(brand);
            head(brand);
            TextView hint = ui.text(L.t("Наведите телефон на ТВ и нажмите «Питание»"), 16, ui.fg, false);
            hint.setGravity(Gravity.CENTER);
            root.addView(hint, ui.margins(Ui.lp(-1, -2), 8, 8, 8, 20));
            View power = ui.key("power", null, 96, true, v -> ir.test(s, IrProto.POWER));
            power.setContentDescription(L.t("Питание"));
            LinearLayout pr = ui.row();
            pr.setGravity(Gravity.CENTER);
            pr.addView(power);
            root.addView(pr, Ui.lp(-1, -2));
            if (of > 1) {
                TextView vt = ui.text(L.f("Вариант %d из %d", variant, of), 14, ui.mute, false);
                vt.setGravity(Gravity.CENTER);
                root.addView(vt, ui.margins(Ui.lp(-1, -2), 0, 12, 0, 0));
            }
            root.addView(button(L.t("Сработало"), true, v -> name()), ui.margins(Ui.lp(-1, -2), 0, 28, 0, 0));
            if (of > 1) root.addView(button(L.t("Следующий вариант"), false, v -> { variant = variant % of + 1; test(); }),
                    ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        }

        void name() {
            step = 2;
            head(L.t("Название"));
            EditText e = ui.field(brand, false);
            e.setText(brand);
            e.setSelectAllOnFocus(true);
            e.setSingleLine(true);
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            root.addView(e, Ui.lp(-1, -2));
            root.addView(button(L.t("Сохранить"), true, v -> {
                String n = e.getText().toString().trim();
                Discovery.Device d = ir.add(brand, variant, n.isEmpty() ? brand : n);
                dlg.dismiss();
                done.accept(d);
            }), ui.margins(Ui.lp(-1, -2), 0, 20, 0, 0));
        }

        private TextView button(String label, boolean main, View.OnClickListener on) {
            TextView b = ui.text(label, 16, main ? ui.onAccent : ui.onTonal, true);
            b.setGravity(Gravity.CENTER);
            b.setMinHeight(ui.dp(52));
            b.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
            b.setBackground(ui.rippleRound(main ? ui.accent : ui.tonal, 16));
            b.setOnClickListener(on);
            return b;
        }
    }

    // ------------------------------------------------------------ the remote's extra keys

    /** Channels, play / pause, source, menu and digits: under the remote while an IR TV is on. */
    static final class Pad extends LinearLayout {
        private final IrRemote ir;
        private final List<View> keys = new ArrayList<>();
        private final List<Integer> codes = new ArrayList<>();

        Pad(Activity a, Ui ui, IrRemote ir, float kf, Supplier<String> host) {
            super(a);
            this.ir = ir;
            setOrientation(VERTICAL);
            setGravity(Gravity.CENTER_HORIZONTAL);
            setPadding(0, ui.dp(10), 0, ui.dp(4));
            LinearLayout r1 = ui.row();
            r1.setGravity(Gravity.CENTER);
            add(r1, ui, ui.remoteKey(null, "CH−", 48 * kf, Ui.K_KEY, null), Atv.CH_DOWN, host, 48 * kf, L.t("Канал −"));
            add(r1, ui, ui.remoteKey(null, "CH+", 48 * kf, Ui.K_KEY, null), Atv.CH_UP, host, 48 * kf, L.t("Канал +"));
            add(r1, ui, ui.remoteKey("play", null, 48 * kf, Ui.K_KEY, null), android.view.KeyEvent.KEYCODE_MEDIA_PLAY, host, 48 * kf, L.t("Воспроизвести"));
            add(r1, ui, ui.remoteKey("pause", null, 48 * kf, Ui.K_KEY, null), android.view.KeyEvent.KEYCODE_MEDIA_PAUSE, host, 48 * kf, L.t("Пауза"));
            addView(r1);
            LinearLayout r2 = ui.row();
            r2.setGravity(Gravity.CENTER);
            r2.setPadding(0, ui.dp(10), 0, ui.dp(4));
            chip(r2, ui, L.t("Источник"), Atv.INPUT, host);
            chip(r2, ui, L.t("Меню"), android.view.KeyEvent.KEYCODE_MENU, host);
            addView(r2);
            for (int row = 0; row < 2; row++) {
                LinearLayout r = ui.row();
                r.setGravity(Gravity.CENTER);
                r.setPadding(0, ui.dp(6), 0, 0);
                for (int i = 1; i <= 5; i++) {
                    int dgt = (row * 5 + i) % 10;
                    add(r, ui, ui.remoteKey(null, String.valueOf(dgt), 44 * kf, Ui.K_KEY, null), Atv.digit(dgt), host, 44 * kf, String.valueOf(dgt));
                }
                addView(r);
            }
        }

        private void add(LinearLayout r, Ui ui, View k, int code, Supplier<String> host, float size, String desc) {
            k.setOnClickListener(v -> ir.key(host.get(), code));
            k.setContentDescription(desc);
            ir.hold(k, code, host);
            LinearLayout.LayoutParams p = Ui.lp(ui.dp(size), ui.dp(size));
            p.setMargins(ui.dp(5), 0, ui.dp(5), 0);
            r.addView(k, p);
            keys.add(k); codes.add(code);
        }

        private void chip(LinearLayout r, Ui ui, String label, int code, Supplier<String> host) {
            TextView t = ui.chip(label, v -> ir.key(host.get(), code));
            t.setPadding(ui.dp(16), ui.dp(9), ui.dp(16), ui.dp(9));
            ir.hold(t, code, host);
            r.addView(t, ui.margins(Ui.lp(-2, -2), 5, 0, 5, 0));
            keys.add(t); codes.add(code);
        }

        /** Only the keys the TV's code set has. */
        void bind(String host) {
            for (int i = 0; i < keys.size(); i++) keys.get(i).setVisibility(ir.has(host, codes.get(i)) ? VISIBLE : GONE);
        }
    }
}
