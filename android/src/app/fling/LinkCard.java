// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Over LIVE and the gamepad while there is no TV behind them: a picture of what is being connected with
 *  a ring that turns, one line about it, and after a failure what to do and one button. On a low screen
 *  (a phone held sideways) the picture stands beside the words; what still doesn't fit scrolls. */
final class LinkCard extends ScrollView {
    private final Ui ui;
    private final int picture;
    private final LinearLayout box, words;
    private final FrameLayout disc;
    private final Motion.Spinner ring;
    private final TextView text, action;
    private Runnable act;
    private boolean low;

    /** picture: res/drawable */
    LinkCard(Ui ui, int picture) {
        super(ui.ctx);
        this.ui = ui;
        this.picture = picture;
        setVerticalScrollBarEnabled(false);
        GradientDrawable bg = ui.round(ui.card, 28);
        bg.setStroke(Math.max(1, ui.dp(1)), ui.fgA(0.12f));                 // black on black needs an edge
        setBackground(bg);
        setClipToOutline(true);
        setClickable(true);                                                 // touches on the card are not for what is under it
        box = ui.col();
        disc = new FrameLayout(ui.ctx);
        ring = new Motion.Spinner(ui.ctx, ui.accent);
        words = ui.col();
        text = ui.text("", 15, ui.fg, false);
        text.setLineSpacing(ui.dp(2), 1f);
        text.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        words.addView(text, Ui.lp(-2, -2));
        action = ui.text("", 15, ui.onAccent, true);
        action.setGravity(Gravity.CENTER);
        action.setMinHeight(ui.dp(48));
        action.setPadding(ui.dp(24), ui.dp(8), ui.dp(24), ui.dp(8));
        action.setBackground(ui.rippleRound(ui.accent, 24));
        action.setFocusable(true);
        action.setOnClickListener(v -> {
            v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
            if (act != null) act.run();
        });
        words.addView(action, Ui.lp(-2, -2));
        box.addView(disc);
        box.addView(words);
        addView(box, new FrameLayout.LayoutParams(-2, -2));
        lay(false);
    }

    /** Under way: the ring turns. */
    void busy(String what) { show(what, null, null); }

    /** It didn't work: why, and what the button does. */
    void failed(String why, String button, Runnable on) { show(why, button, on); }

    private void show(String what, String button, Runnable on) {
        boolean bad = button != null;
        act = on;
        disc.removeAllViews();
        disc.setBackground(ui.oval(bad ? Ui.alpha(ui.redInk, 0.16f) : ui.fgA(0.07f)));
        ImageView i = new ImageView(ui.ctx);
        i.setImageResource(picture);
        i.setImageTintList(android.content.res.ColorStateList.valueOf(bad ? ui.redInk : ui.fg));
        disc.addView(i, new FrameLayout.LayoutParams(ui.dp(26), ui.dp(26), Gravity.CENTER));
        if (!bad) disc.addView(ring, new FrameLayout.LayoutParams(-1, -1));
        if (!what.contentEquals(text.getText())) text.setText(what);
        action.setVisibility(bad ? VISIBLE : GONE);
        if (bad) { action.setText(button); action.setContentDescription(button); }
        setVisibility(VISIBLE);
    }

    private void lay(boolean low) {
        this.low = low;
        int pad = ui.dp(low ? 18 : 24), size = ui.dp(60);
        box.setOrientation(low ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        box.setGravity(low ? Gravity.CENTER_VERTICAL : Gravity.CENTER_HORIZONTAL);
        box.setPadding(pad, pad, pad, pad);
        words.setGravity(low ? Gravity.START : Gravity.CENTER_HORIZONTAL);
        text.setGravity(low ? Gravity.START : Gravity.CENTER);
        disc.setLayoutParams(Ui.lp(size, size));
        words.setLayoutParams(ui.margins(Ui.lp(-2, -2), low ? 16 : 0, low ? 0 : 16, 0, 0));
        action.setLayoutParams(ui.margins(Ui.lp(-2, -2), 0, low ? 12 : 18, 0, 0));
    }

    @Override protected void onMeasure(int w, int h) {
        boolean l = MeasureSpec.getMode(h) != MeasureSpec.UNSPECIFIED && MeasureSpec.getSize(h) < ui.dp(440)
                && MeasureSpec.getSize(w) >= ui.dp(300);
        if (l != low) lay(l);
        super.onMeasure(MeasureSpec.makeMeasureSpec(Math.min(MeasureSpec.getSize(w), ui.dp(420)), MeasureSpec.AT_MOST), h);
    }
}
