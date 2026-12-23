// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.AnimationUtils;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** First launch: pick a language (all supported codes), then the regular first-run tips (Tour).
 *  FlingPort is already in the phone's language: "As in the system" stands first and is the chosen
 *  one, it saves nothing. A language's own row saves its code (LangPacks.firstRunChoice).
 *  Covers the screen once (prefs "welcome_done"); Settings → About replays the tips. */
final class Welcome {
    private Welcome() {}

    static void show(Activity a, Ui ui, Runnable done) {
        ViewGroup decor = (ViewGroup) a.getWindow().getDecorView();
        FrameLayout overlay = new FrameLayout(a);
        overlay.setClickable(true);
        overlay.setBackgroundColor(ui.page);

        LinearLayout col = ui.col();
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(ui.dp(28), ui.dp(24), ui.dp(28), ui.dp(24));

        FrameLayout logoBox = new FrameLayout(a);
        Rings rings = new Rings(a, ui);
        logoBox.addView(rings, new FrameLayout.LayoutParams(-1, -1));
        ImageView logo = new ImageView(a);
        AppIcon.show(logo, AppIcon.now(a), true);
        logoBox.addView(logo, new FrameLayout.LayoutParams(ui.dp(96), ui.dp(96), Gravity.CENTER));
        col.addView(logoBox, new LinearLayout.LayoutParams(ui.dp(240), ui.dp(180)));

        TextView title = ui.text("FlingPort", 28, ui.fg, true);
        title.setGravity(Gravity.CENTER);
        col.addView(title, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 8));

        TextView hint = ui.text(L.t("Язык"), 14, ui.mute, false);
        hint.setGravity(Gravity.CENTER);
        col.addView(hint, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 12));

        final boolean[] closing = {false};
        Runnable[] finish = new Runnable[1];
        String current = L.code();

        ScrollView scroll = new ScrollView(a);
        scroll.setFillViewport(false);
        scroll.setVerticalScrollBarEnabled(true);
        LinearLayout list = ui.col();
        list.setPadding(0, 0, 0, ui.dp(8));

        final View[] chosen = new View[1];
        final boolean following = LangPacks.follows(L.lang(a));
        java.util.List<String> codes = new java.util.ArrayList<>();
        codes.add("auto");
        java.util.Collections.addAll(codes, LangPacks.ordered(L.resolve("auto")));
        for (String code : codes) {
            boolean auto = code.equals("auto"), on = auto ? following : !following && code.equals(current);
            LinearLayout b = ui.col();
            b.setGravity(Gravity.CENTER);
            b.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
            b.setBackground(ui.rippleRound(on ? ui.accA(0.16f) : ui.fgA(0.06f), 14));
            b.addView(ui.text(LangPacks.flag(code) + "  " + (auto ? L.t("Как в системе") : LangPacks.nativeName(code)), 17, ui.fg, true));
            String mark = L.partialMark(auto ? L.resolve("auto") : code);              // pale, in the language shown now
            b.addView(ui.text((auto ? L.t("сейчас: ") + LangPacks.nativeName(L.resolve("auto")) : LangPacks.continueIn(code))
                    + (mark.isEmpty() ? "" : " · " + mark), 12, ui.mute, false));
            b.setMinimumHeight(ui.dp(48));
            b.setClickable(true);
            b.setFocusable(true);
            b.setOnClickListener(v -> {
                if (closing[0]) return;
                closing[0] = true;
                String save = LangPacks.firstRunChoice(L.lang(a), code);
                if (save != null) L.setLang(a, save);
                finish[0].run();
            });
            b.setSelected(on);
            if (on) chosen[0] = b;
            list.addView(b, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
        }
        scroll.addView(list, new FrameLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, 0, 1f);
        col.addView(scroll, sp);
        // the chosen language is in sight: "Русский" is the 22nd of 31 rows
        scroll.post(() -> { if (chosen[0] != null) scroll.scrollTo(0, Math.max(0, chosen[0].getTop() - (scroll.getHeight() - chosen[0].getHeight()) / 2)); });

        FrameLayout.LayoutParams cp = new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER);
        cp.topMargin = ui.dp(8);
        cp.bottomMargin = ui.dp(8);
        overlay.addView(col, cp);
        overlay.setOnApplyWindowInsetsListener((v, ins) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(android.view.WindowInsets.Type.systemBars()
                        | android.view.WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(),
                        ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });
        // TalkBack stays in the languages: the main screen under them is not there yet
        final View under = a.findViewById(android.R.id.content);
        if (under != null) under.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        decor.addView(overlay, new FrameLayout.LayoutParams(-1, -1));

        col.setAlpha(0f);
        col.setTranslationY(ui.dp(24));
        Motion.of(col).alpha(1f).translationY(0).ms(420)
                .ease(AnimationUtils.loadInterpolator(a, android.R.interpolator.linear_out_slow_in)).start();

        finish[0] = () -> Motion.of(overlay).alpha(0f).ms(220)
                .ease(AnimationUtils.loadInterpolator(a, android.R.interpolator.fast_out_linear_in))
                .end(() -> {
                    decor.removeView(overlay);
                    if (under != null) under.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
                    done.run();
                }).start();
    }

    private static final class Rings extends View {
        private final Ui ui;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

        Rings(Context c, Ui ui) {
            super(c);
            this.ui = ui;
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(ui.dp(2));
        }

        @Override protected void onDraw(Canvas c) {
            float cx = getWidth() / 2f, cy = getHeight() / 2f;
            float min = ui.dp(52), max = Math.min(cx, cy);
            boolean moving = Motion.on(getContext());
            float t = moving ? android.os.SystemClock.uptimeMillis() % 2400 / 2400f : 0.15f;
            Motion.next(this, moving);
            for (int i = 0; i < 3; i++) {
                float k = (t + i / 3f) % 1f;
                p.setColor(ui.accA((1f - k) * 0.55f));
                c.drawCircle(cx, cy, min + (max - min) * k, p);
            }
        }
    }
}
