// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.app.Activity;
import android.os.Bundle;
import android.text.format.DateFormat;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.Calendar;

/** The agent's one page on the TV, from Settings > Apps > Fling Agent > Open and from its notification: what it is
 *  in two lines, its state in one, full brightness and the hours off. For the remote's arrows and OK; silent, and it
 *  asks the network nothing. */
public final class AgentPage extends Activity {
    private static volatile AgentPage open;
    private int px;                                                  // a line of text: 1/30 of the picture's height, as Card
    private ScrollView all;
    private TextView state, undim, noHours;

    /** Something it shows changed. Any thread. */
    static void refresh() {
        AgentPage p = open;
        if (p != null) p.runOnUiThread(p::show);
    }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        try { AgentService.start(this); } catch (Throwable ignored) {}      // stopped in the TV's settings: it runs again
        DisplayMetrics m = getResources().getDisplayMetrics();
        px = Math.min(m.widthPixels, m.heightPixels) / 30;
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_VERTICAL);
        box.setPadding(m.widthPixels / 12, m.heightPixels / 14, m.widthPixels / 12, m.heightPixels / 14);
        text(box, 1.5f, 0xFFFFFFFF, 0).setText(R.string.app_name);
        text(box, 1, 0xFFB9C3D6, 0.5f).setText(R.string.what);
        text(box, 0.8f, 0xFFB9C3D6, 0.3f).setText(R.string.also);
        state = text(box, 1, 0xFFFFFFFF, 1.2f);
        undim = button(box, R.string.undim, () -> Dim.set(this, 0));
        noHours = button(box, R.string.no_hours, () -> {
            Hours h = Dim.hoursNow(this);
            Dim.setHours(this, false, h.level, h.from, h.to);
        });
        all = new ScrollView(this);
        all.setBackgroundColor(0xFF15161A);
        all.setFillViewport(true);
        all.setFocusable(false);
        all.addView(box);
        setContentView(all);
    }

    @Override protected void onResume() {
        super.onResume();
        open = this;
        show();
        Door.thread(() -> { AgentService.fresh(); refresh(); }, "fling-agent-page");
    }

    /** The arrows move the focus here and not in Android's own way, which clicks aloud. */
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int way = e.getKeyCode() == KeyEvent.KEYCODE_DPAD_UP ? View.FOCUS_UP : e.getKeyCode() == KeyEvent.KEYCODE_DPAD_DOWN ? View.FOCUS_DOWN : 0;
        if (way == 0) return super.dispatchKeyEvent(e);
        if (e.getAction() != KeyEvent.ACTION_DOWN) return true;
        View at = getCurrentFocus(), next = at == null ? null : at.focusSearch(way);
        if (next != null && next != at && next.isClickable()) next.requestFocus();
        else all.smoothScrollBy(0, way == View.FOCUS_UP ? -4 * px : 4 * px);
        return true;
    }

    @Override protected void onPause() {
        open = null;
        super.onPause();
    }

    private void show() {
        StringBuilder now = new StringBuilder();
        for (String[] r : AgentService.last) if ("problem".equals(r[0])) add(now, AgentService.words(this, r[1]));
        if (now.length() == 0) now.append(getString(R.string.fine));
        Hours h = Dim.hoursNow(this);
        int level = Dim.level();
        add(now, !Dim.allowed(this) ? getString(R.string.no_overlay)
                : level > 0 ? getString(R.string.dimmed, level + " %") : getString(R.string.bright));
        if (h.on) add(now, getString(R.string.by_hours, time(h.from), time(h.to), h.level + " %"));
        state.setText(now);
        seen(noHours, h.on);
        seen(undim, level > 0);
        if (getCurrentFocus() == null || !getCurrentFocus().isShown()) (level > 0 ? undim : noHours).requestFocus();
    }

    private static void add(StringBuilder to, String words) {
        if (words != null) to.append(to.length() > 0 ? " · " : "").append(words);
    }

    private static void seen(View v, boolean yes) { v.setVisibility(yes ? View.VISIBLE : View.GONE); }

    private String time(int minute) {
        Calendar c = Calendar.getInstance();
        c.set(2026, 0, 15, minute / 60, minute % 60);
        return DateFormat.getTimeFormat(this).format(c.getTime());
    }

    private TextView text(LinearLayout to, float size, int color, float above) {
        TextView t = new TextView(this);
        t.setTextSize(TypedValue.COMPLEX_UNIT_PX, px * size);
        t.setTextColor(color);
        t.setSoundEffectsEnabled(false);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = (int) (px * above);
        to.addView(t, lp);
        return t;
    }

    private TextView button(LinearLayout to, int words, Runnable does) {
        TextView b = text(to, 1, 0xFFFFFFFF, 0.7f);
        b.setText(words);
        b.setPadding(px, px / 2, px, px / 2);
        StateListDrawable back = new StateListDrawable();
        back.addState(new int[]{android.R.attr.state_focused}, round(0xFFE3E8F4));
        back.addState(new int[0], round(0xFF2C303A));
        b.setBackground(back);
        b.setTextColor(new android.content.res.ColorStateList(new int[][]{{android.R.attr.state_focused}, {}}, new int[]{0xFF15161A, 0xFFFFFFFF}));
        b.setFocusable(true);
        b.setClickable(true);
        b.setOnClickListener(v -> does.run());
        return b;
    }

    private GradientDrawable round(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(px * 0.7f);
        return d;
    }
}
