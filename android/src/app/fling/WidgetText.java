// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;
import android.graphics.Typeface;
import android.os.Build;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;

/** The largest letters some words fit in. A widget is laid out in the launcher, where nothing can be
 *  asked: what fits is measured here, with the same fonts, before it is sent. All sizes in dp. */
final class WidgetText {
    private WidgetText() {}

    /** Smaller than this can't be read at all: the words are cut then. */
    private static final float LEAST = 7;

    static boolean fits(Context c, String text, boolean bold, int lines, float wide, float tall, float size) {
        final float d = c.getResources().getDisplayMetrics().density;
        TextPaint p = paint(c, bold, size);
        for (String word : text.split(" ")) if (p.measureText(word) > wide * d) return false;       // never a word in two
        Layout l = layout(text, p, (int) (wide * d * 0.97f));             // the launcher may round a pixel away
        return l.getLineCount() <= lines && l.getHeight() <= tall * d;
    }

    /** At most `most`; LEAST when nothing fits. */
    static float size(Context c, String text, boolean bold, int lines, float wide, float tall, float most) {
        for (float s = most; s > LEAST; s -= 0.5f) if (fits(c, text, bold, lines, wide, tall, s)) return s;
        return LEAST;
    }

    static float width(Context c, String text, boolean bold, float size) {
        return paint(c, bold, size).measureText(text) / c.getResources().getDisplayMetrics().density;
    }

    /** Of one line. */
    static float height(Context c, String text, boolean bold, float size) {
        return layout(text, paint(c, bold, size), Integer.MAX_VALUE / 4).getHeight() / c.getResources().getDisplayMetrics().density;
    }

    private static TextPaint paint(Context c, boolean bold, float size) {
        TextPaint p = new TextPaint(TextPaint.ANTI_ALIAS_FLAG);
        p.setTypeface(Typeface.create(bold ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
        p.setTextSize(size * c.getResources().getDisplayMetrics().density);
        return p;
    }

    private static Layout layout(String text, TextPaint p, int width) {
        StaticLayout.Builder b = StaticLayout.Builder.obtain(text, 0, text.length(), p, Math.max(1, width)).setIncludePad(false)
                .setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY);                     // a TextView's own
        if (Build.VERSION.SDK_INT >= 28) b.setUseLineSpacingFromFallbacks(true);          // as a TextView does: Thai and Arabic are taller
        return b.build();
    }
}
