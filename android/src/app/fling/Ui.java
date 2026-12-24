// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.GestureDetector;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.Window;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Theme, drawn icons and the small custom widgets of the FlingPort look. */
final class Ui {
    final Context ctx;
    final boolean dark, black;
    final int page, card, fg, accent, green, orange, red, hairline;
    /** Secondary text: at least 4.5:1 on the page and the card in both themes. */
    final int mute;
    /** Green / orange / red as text: the fill colours stay for dots and keys. */
    final int greenInk, orangeInk, redInk;
    /** Accent as text: the brand fill stays; a light accent is darkened until 4.5:1 on the page. */
    final int accentInk;
    /** Material 3 tonal buttons: the secondary container and its content colour — from the
     *  wallpaper with Monet, a tint of the accent otherwise (they were neutral grey). */
    final int tonal, onTonal;
    /** Text and icons on a filled accent button: dark on a light accent, white on a deep one. */
    final int onAccent;
    /** M3 primary container (OK, the main key), surface variant (fields, segmented, mic) and
     *  its content colour (row icons) — wallpaper tones with Monet, accent-tinted otherwise. */
    final int primC, onPrimC, surfVar, onSurfVar;

    // ------------------------------------------------------------ themes (Settings → Appearance)

    /** Theme modes, stored in prefs "fling" → "theme"; "amoled" (boolean) makes dark pure black. */
    static final String[] THEMES = {"system", "light", "dark"};
    /** Accent ids, stored in "accent"; each has a colour R.color.acc_<id> and a style R.style.Accent_<id>. */
    static final String[] ACCENTS = {"you", "blue", "teal", "green", "amber", "pink", "purple", "graphite"};

    /** Seed colours: each grows into a whole Material 3 scheme, as Monet does from the wallpaper. */
    private static int seed(String id) {
        switch (id) {
            case "teal": return 0xFF00897B;
            case "green": return 0xFF2E7D32;
            case "amber": return 0xFFFFB300;
            case "pink": return 0xFFD81B60;
            case "purple": return 0xFF6750A4;
            case "graphite": return 0xFF6B6B6B;
            default: return 0xFF1A73E8;
        }
    }

    /** The Material 3 scheme of an accent (tonal spot; graphite: monochrome). */
    static com.google.android.material.color.utilities.DynamicScheme scheme(String id, boolean dark) {
        com.google.android.material.color.utilities.Hct h = com.google.android.material.color.utilities.Hct.fromInt(seed(id));
        return id.equals("graphite") ? new com.google.android.material.color.utilities.SchemeMonochrome(h, dark, 0.0)
                : new com.google.android.material.color.utilities.SchemeTonalSpot(h, dark, 0.0);
    }

    /** primary, secondary, tertiary of an accent: the three tones its swatch shows. */
    static int[] tones(Context c, String id, boolean dark) {
        if (id.equals("you") && dynamicAvailable()) return new int[]{
                c.getColor(dark ? android.R.color.system_accent1_200 : android.R.color.system_accent1_600),
                c.getColor(dark ? android.R.color.system_accent2_200 : android.R.color.system_accent2_600),
                c.getColor(dark ? android.R.color.system_accent3_200 : android.R.color.system_accent3_600)};
        com.google.android.material.color.utilities.DynamicScheme s = scheme(id, dark);
        com.google.android.material.color.utilities.MaterialDynamicColors m = new com.google.android.material.color.utilities.MaterialDynamicColors();
        return new int[]{m.primary().getArgb(s), m.secondary().getArgb(s), m.tertiary().getArgb(s)};
    }

    static String theme(Context c) {
        android.content.SharedPreferences p = c.getSharedPreferences("fling", Context.MODE_PRIVATE);
        String t = p.getString("theme", "system");
        if (t.equals("black")) {                    // up to 0.5.0 black was a fourth theme: now dark + AMOLED
            p.edit().putString("theme", "dark").putBoolean("amoled", true).apply();
            return "dark";
        }
        return java.util.Arrays.asList(THEMES).contains(t) ? t : "system";
    }

    /** Dark theme in pure black (pixels off on AMOLED), whenever the theme ends up dark. */
    static boolean amoled(Context c) {
        theme(c);                                   // moves an old "black" over first
        return c.getSharedPreferences("fling", Context.MODE_PRIVATE).getBoolean("amoled", false);
    }

    static String accentId(Context c) {
        String a = c.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("accent", "blue");
        if (a.equals("you") && android.os.Build.VERSION.SDK_INT < 31) return "blue";   // no wallpaper colours before Android 12
        return java.util.Arrays.asList(ACCENTS).contains(a) ? a : "blue";
    }

    static boolean dynamicAvailable() { return android.os.Build.VERSION.SDK_INT >= 31; }

    /** Call from Activity.attachBaseContext (after super): a light/dark choice that differs from the
     *  system's becomes an override of the activity's configuration, so resources and system dialogs
     *  follow it too. */
    static void applyNight(android.app.Activity a, Context base) {
        String t = theme(base);
        Configuration c = new Configuration();   // a delta: only the direction of the chosen language and uiMode are overridden
        c.setLayoutDirection(java.util.Locale.forLanguageTag(L.resolve(L.lang(base)).replace('_', '-')));
        if (t.equals("system")) { a.applyOverrideConfiguration(c); return; }
        int night = t.equals("light") ? Configuration.UI_MODE_NIGHT_NO : Configuration.UI_MODE_NIGHT_YES;
        c.uiMode = (base.getResources().getConfiguration().uiMode & ~Configuration.UI_MODE_NIGHT_MASK) | night;
        a.applyOverrideConfiguration(c);
    }

    /** Call from Activity.onCreate before any view exists: tints the system widgets and dialogs. */
    static void applyAccent(android.app.Activity a) {
        a.getTheme().applyStyle(accentRes(accentId(a))[1], true);
    }

    static int accentColor(Context c, String id) {
        if (id.equals("you")) return c.getColor(accentRes(id)[0]);
        boolean dark = (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        return tones(c, id, dark)[0];
    }

    /** {colour, style} resources of an accent id. */
    private static int[] accentRes(String id) {
        switch (id) {
            case "you": return new int[]{R.color.acc_you, R.style.Accent_you};
            case "indigo": return new int[]{R.color.acc_indigo, R.style.Accent_indigo};
            case "purple": return new int[]{R.color.acc_purple, R.style.Accent_purple};
            case "pink": return new int[]{R.color.acc_pink, R.style.Accent_pink};
            case "teal": return new int[]{R.color.acc_teal, R.style.Accent_teal};
            case "green": return new int[]{R.color.acc_green, R.style.Accent_green};
            case "graphite": return new int[]{R.color.acc_graphite, R.style.Accent_graphite};
            case "amber": return new int[]{R.color.acc_amber, R.style.Accent_amber};
            default: return new int[]{R.color.acc_blue, R.style.Accent_blue};
        }
    }

    Ui(Context ctx) { this(ctx, accentId(ctx)); }

    /** The same look in another accent: a home-screen widget set up in a colour of its own. */
    Ui(Context ctx, String acc) {
        this.ctx = ctx;
        dark = (ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        black = dark && amoled(ctx);
        if (!java.util.Arrays.asList(ACCENTS).contains(acc) || acc.equals("you") && !dynamicAvailable()) acc = "blue";
        boolean you = acc.equals("you");
        // every accent is a whole Material 3 scheme: Monet's from the wallpaper, or one grown from a seed
        com.google.android.material.color.utilities.DynamicScheme sc = you ? null : scheme(acc, dark);
        com.google.android.material.color.utilities.MaterialDynamicColors md = new com.google.android.material.color.utilities.MaterialDynamicColors();
        if (black) { page = 0xFF000000; card = 0xFF000000; }   // AMOLED: pixels off; cards get a hairline instead
        else if (you) {   // Material You: page and cards take the wallpaper's neutral tones too
            page = ctx.getColor(dark ? android.R.color.system_neutral1_900 : android.R.color.system_neutral1_50);
            card = ctx.getColor(dark ? android.R.color.system_neutral1_800 : android.R.color.system_neutral1_10);
        } else {
            page = md.surfaceContainerLow().getArgb(sc);
            card = md.surfaceContainer().getArgb(sc);
        }
        fg = dark ? 0xFFFFFFFF : 0xFF1C1C1E;
        accent = you ? accentColor(ctx, acc) : md.primary().getArgb(sc);
        onAccent = you ? (Color.luminance(accent) > 0.45f ? 0xFF1C1B1F : 0xFFFFFFFF) : md.onPrimary().getArgb(sc);
        green = dark ? 0xFF30D158 : 0xFF28C840;
        orange = dark ? 0xFFFF9F0A : 0xFFE08600;
        red = dark ? 0xFFFF453A : 0xFFFF3B30;
        greenInk = dark ? green : 0xFF1B7A32;
        orangeInk = dark ? orange : 0xFF8A5200;
        redInk = dark ? red : 0xFFC62828;
        hairline = fgA(0.12f);
        mute = fgA(0.64f);
        accentInk = inkOn(accent, page);
        keyStyle = keyStyle(ctx);
        keyShape = keyShape(ctx);
        if (you) {
            tonal = ctx.getColor(dark ? android.R.color.system_accent2_800 : android.R.color.system_accent2_100);
            onTonal = ctx.getColor(dark ? android.R.color.system_accent2_100 : android.R.color.system_accent2_900);
            primC = ctx.getColor(dark ? android.R.color.system_accent1_700 : android.R.color.system_accent1_200);
            onPrimC = ctx.getColor(dark ? android.R.color.system_accent1_100 : android.R.color.system_accent1_900);
            surfVar = black ? ctx.getColor(android.R.color.system_neutral2_900)
                    : ctx.getColor(dark ? android.R.color.system_neutral2_700 : android.R.color.system_neutral2_100);
            onSurfVar = ctx.getColor(dark ? android.R.color.system_neutral2_200 : android.R.color.system_neutral2_700);
        } else {
            tonal = md.secondaryContainer().getArgb(sc);
            onTonal = md.onSecondaryContainer().getArgb(sc);
            primC = md.primaryContainer().getArgb(sc);
            onPrimC = md.onPrimaryContainer().getArgb(sc);
            surfVar = black ? md.surfaceContainerLow().getArgb(sc) : md.surfaceContainerHighest().getArgb(sc);
            onSurfVar = md.onSurfaceVariant().getArgb(sc);
        }
    }

    int dp(float v) { return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, ctx.getResources().getDisplayMetrics())); }
    int dim(int id) { return ctx.getResources().getDimensionPixelSize(id); }
    float dimDp(int id) { return dim(id) / ctx.getResources().getDisplayMetrics().density; }
    static int alpha(int c, float a) { return (c & 0x00FFFFFF) | (Math.round(a * 255) << 24); }
    int fgA(float a) { return alpha(fg, a); }
    int accA(float a) { return alpha(accent, a); }

    /** WCAG contrast of two opaque colours. */
    static float contrast(int a, int b) {
        float la = relLum(a), lb = relLum(b);
        if (la < lb) { float t = la; la = lb; lb = t; }
        return (la + 0.05f) / (lb + 0.05f);
    }

    private static float relLum(int c) {
        return 0.2126f * lin((c >> 16) & 255) + 0.7152f * lin((c >> 8) & 255) + 0.0722f * lin(c & 255);
    }

    private static float lin(int v) {
        float c = v / 255f;
        return c <= 0.04045f ? c / 12.92f : (float) Math.pow((c + 0.055f) / 1.055f, 2.4);
    }

    /** `color` as text on `bg`: darkened on a light ground, lightened on a dark one, until 4.5:1. */
    static int inkOn(int color, int bg) {
        if (contrast(color, bg) >= 4.5f) return color | 0xFF000000;
        int toward = Color.luminance(bg) > 0.5f ? 0xFF000000 : 0xFFFFFFFF;
        int c = color | 0xFF000000;
        for (int i = 0; i < 24 && contrast(c, bg) < 4.5f; i++) c = blend(c, toward, 0.12f);
        return c;
    }

    // ------------------------------------------------------------ backgrounds

    GradientDrawable round(int color, float radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radiusDp));
        return g;
    }

    GradientDrawable oval(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(color);
        return g;
    }

    Drawable ripple(Drawable content, Drawable mask) {
        return Motion.ripple(ctx, accA(0.22f), content, mask);
    }

    Drawable rippleRound(int color, float r) { return ripple(ringed(round(color, r), round(0, r)), round(0xFFFFFFFF, r)); }
    Drawable rippleOval(int color) { return ripple(ringed(oval(color), oval(0)), oval(0xFFFFFFFF)); }

    /** With a ring while a keyboard or a switch stands on it: the shade of a pressed key alone is hard to find. */
    private Drawable ringed(Drawable face, GradientDrawable ring) {
        ring.setStroke(dp(2), accentInk);
        android.graphics.drawable.StateListDrawable s = new android.graphics.drawable.StateListDrawable();
        s.addState(new int[]{android.R.attr.state_focused}, ring);
        s.addState(new int[0], new android.graphics.drawable.ColorDrawable(0));
        return new android.graphics.drawable.LayerDrawable(new Drawable[]{face, s});
    }

    // ------------------------------------------------------------ text

    TextView text(String s, float sp, int color, boolean bold) {
        TextView t = new Fit(s, sp, color, bold, Integer.MAX_VALUE);     // no word is ever cut in two
        t.setEllipsize(null);
        return t;
    }

    TextView label(String s) {
        TextView t = text(s, 11, mute, true);
        t.setLetterSpacing(0.08f);
        t.setAllCaps(!"ka".equals(L.code()));   // Georgian capitals (Mtavruli) are missing from many phones' fonts: boxes instead of letters
        return t;
    }

    // ------------------------------------------------------------ words that fit their place

    /** The least a text may get smaller to make room for a whole word: under this it is hard to read. */
    private static final float FIT_MIN = 0.8f;
    /** With a large system font the letters may give back more of what it added, down to this many dp. */
    private static final int FIT_LEAST = 12;

    /** Scripts written without spaces: a line may end between words that only a dictionary knows. Pieces
     *  this long stand for them. (After a hyphen Android doesn't always break: such a word counts whole.) */
    private static final Pattern PIECES = Pattern.compile("[\\p{IsThai}\\p{IsHan}\\p{IsHiragana}\\p{IsKatakana}]{1,10}|[^\\s\\u200B\\p{IsThai}\\p{IsHan}\\p{IsHiragana}\\p{IsKatakana}]+");
    private static final Pattern HYPHEN = Pattern.compile("(?<=\\p{L}{3}-)(?=\\p{L}{3})");

    /** The widest word of the text as the view draws it, in px: the width under which a word is cut in two. */
    static float widestWord(TextView t) {
        CharSequence cs = t.getText();
        if (t.getTransformationMethod() != null) cs = t.getTransformationMethod().getTransformation(cs, t);   // ALL CAPS are wider
        if (cs == null) return 0;
        android.text.TextPaint p = new android.text.TextPaint(t.getPaint());
        float w = 0;
        for (Matcher m = PIECES.matcher(cs); m.find(); ) w = Math.max(w, p.measureText(m.group()));
        return w;
    }

    /** A button's or a title's text that keeps its words whole on a narrow screen and at a large font:
     *  when the widest word (with one line: the whole text) is wider than the place, the text gets
     *  smaller, to 80 % at most; then it wraps at spaces up to `lines` lines, then ends with "…". */
    final class Fit extends TextView {
        /** Can't every word of these stand whole in `room` dp, even in the smallest letters? Then fewer go side by side. */
        static boolean tooLong(Ui ui, java.util.List<String> labels, float room) {
            float word = 0;
            for (String s : labels) word = Math.max(word, widestWord(ui.text(s, 12, ui.fg, true)));
            return word * Math.min(0.8f, 1 / ui.ctx.getResources().getConfiguration().fontScale) > ui.dp(room);
        }

        private float basePx;                // the size asked for
        private boolean fitting;
        private int lines;

        Fit(String s, float sp, int color, boolean bold, int lines) {
            super(ctx);
            setText(s);
            setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
            setTextColor(color);
            setTypeface(Typeface.create("sans-serif" + (bold ? "-medium" : ""), Typeface.NORMAL));
            setIncludeFontPadding(false);
            if (rtl()) setGravity(Gravity.TOP | start());
            setMaxLines(lines);
            setEllipsize(TextUtils.TruncateAt.END);
        }

        @Override public void setTextSize(int unit, float size) {
            super.setTextSize(unit, size);
            if (!fitting) basePx = getTextSize();
        }

        @Override public void setMaxLines(int n) { super.setMaxLines(n); lines = n; }

        /** The width its text needs at the full size: the whole text on one line, else the widest word. */
        float need() { return (lines == 1 ? getPaint().measureText(getText().toString()) : widestWord(this)) * basePx / getTextSize(); }

        @Override protected void onMeasure(int w, int h) {
            if (MeasureSpec.getMode(w) != MeasureSpec.UNSPECIFIED) {
                int wide = getMaxWidth() > 0 ? Math.min(getMaxWidth(), MeasureSpec.getSize(w)) : MeasureSpec.getSize(w);
                float room = wide - getPaddingLeft() - getPaddingRight();
                if (lines > 1 && need() * 1.02f > room && HYPHEN.matcher(getText()).find()) {     // a compound word: it may end the line at its own hyphen
                    fitting = true;
                    setText(HYPHEN.matcher(getText()).replaceAll("\u200B"));
                    fitting = false;
                }
                float need = need() * (lines == 1 ? 1 : 1.02f);         // letters are rounded to whole pixels on a coarse screen
                float px = need > room && room > 0 ? Math.max(Math.min(basePx * FIT_MIN, dp(FIT_LEAST)), (float) Math.floor(basePx * room / need)) : basePx;
                if (Math.abs(px - getTextSize()) >= 1f) {
                    fitting = true;
                    setTextSize(TypedValue.COMPLEX_UNIT_PX, px);
                    fitting = false;
                }
            }
            super.onMeasure(w, h);
        }
    }

    /** `first` and, at the end of the same line, `second` (a button, a row of keys). When the words
     *  of `first` would be cut beside it — a narrow screen, a large font — `second` goes under it. */
    final class Beside extends LinearLayout {
        private final View first, second;
        private final TextView[] words;
        private final int fixed;
        private final float share;
        private final boolean end;
        private boolean stacked;

        /** `words`: the texts of `first` whose words must stay whole; `fixedDp`: what else `first` holds
         *  beside them (a key, its padding); `share`: the part of the line `first` keeps when its text
         *  is longer than that (0: only whole words count); `end`: under, `second` stays at the end. */
        Beside(View first, TextView[] words, float fixedDp, View second, float share, boolean end) {
            super(ctx);
            this.first = first; this.second = second; this.words = words; this.fixed = dp(fixedDp); this.share = share; this.end = end;
            setGravity(Gravity.CENTER_VERTICAL);
            addView(first, new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f));
            addView(second, new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT));
        }

        @Override protected void onMeasure(int w, int h) {
            if (stacked && second.getVisibility() == GONE) {             // alone again: a line, as at first
                stacked = false;
                setOrientation(HORIZONTAL);
                setGravity(Gravity.CENTER_VERTICAL);
                first.setLayoutParams(new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f));
            }
            if (MeasureSpec.getMode(w) != MeasureSpec.UNSPECIFIED && second.getVisibility() != GONE) {
                int any = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
                second.measure(any, any);
                int line = MeasureSpec.getSize(w) - getPaddingLeft() - getPaddingRight();
                int room = line - second.getMeasuredWidth();
                float need = 0, whole = 0;
                for (TextView t : words) {
                    if (t.getVisibility() == GONE) continue;
                    need = Math.max(need, widestWord(t) + t.getPaddingLeft() + t.getPaddingRight());
                    whole = Math.max(whole, t.getPaint().measureText(t.getText().toString()) + t.getPaddingLeft() + t.getPaddingRight());
                }
                boolean stack = room < fixed + Math.max(need, Math.min(whole, share * line));
                if (stack != stacked) {
                    stacked = stack;
                    setOrientation(stack ? VERTICAL : HORIZONTAL);
                    setGravity(stack ? Gravity.START : Gravity.CENTER_VERTICAL);
                    first.setLayoutParams(stack ? new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT)
                            : new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f));
                    LayoutParams p = new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
                    if (stack) { p.topMargin = dp(8); p.gravity = end ? Gravity.END : Gravity.START; }
                    second.setLayoutParams(p);
                }
            }
            super.onMeasure(w, h);
        }
    }

    /** A few buttons at the end of a line; wider than the place: one under another. */
    final class Ends extends LinearLayout {
        Ends() { super(ctx); setGravity(Gravity.CENTER_VERTICAL | Gravity.END); }

        @Override protected void onMeasure(int w, int h) {
            int any = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED), line = getPaddingLeft() + getPaddingRight();
            for (int i = 0; i < getChildCount(); i++) {
                View c = getChildAt(i);
                LayoutParams p = (LayoutParams) c.getLayoutParams();
                c.measure(any, any);
                line += c.getMeasuredWidth() + p.leftMargin + p.rightMargin;
            }
            boolean asked = MeasureSpec.getMode(w) == MeasureSpec.UNSPECIFIED;      // how wide would one line be?
            if (!asked) {
                int to = line > MeasureSpec.getSize(w) ? VERTICAL : HORIZONTAL;
                if (to != getOrientation()) setOrientation(to);
            }
            super.onMeasure(w, h);
            if (asked) setMeasuredDimension(line, getMeasuredHeight());
        }
    }

    EditText field(String hint, boolean mono) {
        EditText e = new EditText(ctx);
        e.setHint(hint);
        e.setSingleLine(true);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        e.setTextColor(fg);
        e.setHintTextColor(fgA(0.5f));           // a hint stays fainter than what was typed
        if (mono) e.setTypeface(Typeface.MONOSPACE);
        GradientDrawable bg = round(surfVar, 12);
        bg.setCornerRadius(dim(R.dimen.field_radius));
        e.setBackground(bg);
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        e.setInputType(InputType.TYPE_CLASS_TEXT);
        return e;
    }

    boolean rtl() { return ctx.getResources().getConfiguration().getLayoutDirection() == View.LAYOUT_DIRECTION_RTL; }

    /** Where a line begins. In Arabic on the right for "YouTube" too: START alone looks at the letters. */
    int start() { return rtl() ? Gravity.RIGHT : Gravity.START; }

    /** Never mirrored: the arrows, louder and quieter, back and forward in a film stand as on any TV remote. */
    static <T extends View> T ltr(T v) { v.setLayoutDirection(View.LAYOUT_DIRECTION_LTR); return v; }

    static LinearLayout.LayoutParams lp(int w, int h) { return new LinearLayout.LayoutParams(w, h); }
    static LinearLayout.LayoutParams lpW(float weight) { return new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, weight); }
    LinearLayout.LayoutParams margins(LinearLayout.LayoutParams p, float l, float t, float r, float b) {
        p.setMargins(dp(l), dp(t), dp(r), dp(b));
        p.setMarginStart(dp(l));                             // the first is where a line begins: on the right in Arabic
        p.setMarginEnd(dp(r));
        return p;
    }

    LinearLayout col() { LinearLayout l = new LinearLayout(ctx); l.setOrientation(LinearLayout.VERTICAL); return l; }
    LinearLayout row() {
        LinearLayout l = new LinearLayout(ctx);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    LinearLayout card() {
        LinearLayout c = col();
        GradientDrawable bg = round(card, 18);
        bg.setCornerRadius(dim(R.dimen.card_radius));
        if (black) bg.setStroke(Math.max(1, dp(1)), fgA(0.16f));
        c.setBackground(bg);
        c.setPadding(dim(R.dimen.card_pad_h), dim(R.dimen.card_pad_v), dim(R.dimen.card_pad_h), dim(R.dimen.card_pad_v));
        c.setElevation(dark ? 0 : dp(1));
        return c;
    }

    View separator() {
        View v = new View(ctx);
        v.setBackgroundColor(hairline);
        LinearLayout.LayoutParams p = lp(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(0.7f)));
        p.setMargins(dp(12), dp(6), dp(12), dp(6));
        v.setLayoutParams(p);
        return v;
    }

    View spacer() {
        View v = new View(ctx);
        v.setLayoutParams(new LinearLayout.LayoutParams(0, 1, 1f));
        return v;
    }

    ImageView icon(String name, int color, float sizeDp) {
        ImageView i = new ImageView(ctx);
        i.setImageDrawable(new Glyph(name, color, 1.8f));
        i.setLayoutParams(lp(dp(sizeDp), dp(sizeDp)));
        return i;
    }

    // ------------------------------------------------------------ menu row (MenuRow in PanelRows.swift)

    final class Row extends LinearLayout {
        final ImageView ic;
        final TextView title, trailing;
        private boolean accented;
        private final String iconName;
        private Integer iconColor;          // fixed icon colour (e.g. green "Pair"), else follows the row

        Row(String t, String iconName, String trail, boolean accented) {
            super(ctx);
            this.iconName = iconName;
            setOrientation(HORIZONTAL);
            setGravity(Gravity.CENTER_VERTICAL);
            setPadding(dp(12), dp(6), dp(12), dp(6));
            setMinimumHeight(dim(R.dimen.tap));
            setBackground(rippleRound(0x00000000, dimDp(R.dimen.row_radius)));
            ic = new ImageView(ctx);
            LinearLayout.LayoutParams ip = lp(dp(20), dp(20));
            ip.setMarginEnd(dp(12));
            ic.setLayoutParams(ip);
            ic.setVisibility(iconName == null ? GONE : VISIBLE);
            title = text(t, 16, fg, false);
            title.setMaxLines(5);                            // a long name at a large font: more lines, not "…"
            title.setEllipsize(TextUtils.TruncateAt.END);
            trailing = text(trail == null ? "" : trail, 14, mute, false);
            trailing.setPaddingRelative(dp(8), 0, 0, 0);
            trailing.setMaxLines(3);                         // a long value ("Home Assistant") takes a second line: the name keeps its room
            trailing.setGravity(Gravity.END);
            trailing.setEllipsize(TextUtils.TruncateAt.END);
            addView(ic);
            addView(title, new LinearLayout.LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f));
            addView(trailing);
            setAccented(accented);
        }

        @Override protected void onMeasure(int w, int h) {
            if (MeasureSpec.getMode(w) != MeasureSpec.UNSPECIFIED) {    // beside a short title the value has all the rest
                int all = MeasureSpec.getSize(w), icon = ic.getVisibility() == GONE ? 0 : dp(32);
                int rest = all - getPaddingLeft() - getPaddingRight() - icon - (int) Math.ceil(title.getPaint().measureText(title.getText().toString())) - dp(4);
                trailing.setMaxWidth(Math.max(Math.round(all * 0.36f), rest));
            }
            super.onMeasure(w, h);
        }

        void setAccented(boolean a) {
            accented = a;
            refreshColors();
        }

        void setIconColor(int color) {
            iconColor = color;
            refreshColors();
        }

        @Override public void setEnabled(boolean en) {
            super.setEnabled(en);
            refreshColors();
        }

        private void refreshColors() {
            boolean en = isEnabled();
            int c = !en ? fgA(0.3f) : accented ? accentInk : fg;
            title.setTextColor(c);
            title.setTypeface(Typeface.create(accented ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
            int ico = !en ? fgA(0.3f) : iconColor != null ? iconColor : accented ? accent : onSurfVar;
            if (iconName != null) ic.setImageDrawable(new Glyph(iconName, ico, 1.8f));
        }
    }

    Row row(String t, String icon, String trail, boolean accented, View.OnClickListener on) {
        Row r = new Row(t, icon, trail, accented);
        r.setOnClickListener(on);
        return r;
    }

    // ------------------------------------------------------------ keys, chips, pills

    /** Settings → "Вибрация". */
    static boolean haptics = true;

    View key(String glyph, String label, float sizeDp, boolean accented, View.OnClickListener on) {
        FrameLayout f = new FrameLayout(ctx) {
            @Override public void setEnabled(boolean e) {          // disabled: the whole key fades, icon too
                super.setEnabled(e);
                setAlpha(e ? 1f : 0.45f);
            }
        };
        f.setBackground(rippleOval(accented ? primC : tonal));
        int s = dp(sizeDp);
        f.setLayoutParams(lp(s, s));
        if (glyph != null) {
            ImageView i = new ImageView(ctx);
            // the d-pad and Back keep their bold strokes; every other key a lighter, Material-like line
            boolean bold = glyph.equals("up") || glyph.equals("down") || glyph.equals("left") || glyph.equals("right") || glyph.equals("back");
            i.setImageDrawable(new Glyph(glyph, accented ? onPrimC : onTonal, bold ? 2.0f : 1.3f));
            if (glyph.equals("left") && rtl()) i.setRotation(180);   // the way back points the other way there
            int is = Math.round(s * 0.46f);
            f.addView(i, new FrameLayout.LayoutParams(is, is, Gravity.CENTER));
        } else {
            TextView t = text(label, sizeDp * 0.28f, accented ? onPrimC : onTonal, true);
            f.addView(t, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        }
        f.setClickable(true);
        f.setFocusable(true);
        if (label != null) f.setContentDescription(label);
        f.setOnClickListener(on);
        f.setHapticFeedbackEnabled(haptics);
        if (sizeDp < 48) f.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View v) { Reach.on(v, dim(R.dimen.tap)); }
            @Override public void onViewDetachedFromWindow(View v) {}
        });
        return f;
    }

    // ------------------------------------------------------------ the remote keys' look

    /** Settings → "Вид панели": prefs "fling" → "keys_style" / "keys_shape", the same names as
     *  the desktop app's fling.json (the first value is the default, the look up to 0.x). */
    static final String[] KEY_STYLES = {"tonal", "filled", "outline", "ghost"};
    static final String[] KEY_SHAPES = {"round", "squircle", "square"};
    /** What a key is on the remote: its colours follow from it and the style. */
    static final int K_KEY = 0, K_MAIN = 1, K_ARROW = 2, K_POWER = 3;

    /** The look the remote keys are drawn in; Settings changes them for its live preview. */
    String keyStyle = KEY_STYLES[0], keyShape = KEY_SHAPES[0];

    static String keyStyle(Context c) {
        String v = c.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("keys_style", KEY_STYLES[0]);
        return java.util.Arrays.asList(KEY_STYLES).contains(v) ? v : KEY_STYLES[0];
    }

    static String keyShape(Context c) {
        String v = c.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("keys_shape", KEY_SHAPES[0]);
        return java.util.Arrays.asList(KEY_SHAPES).contains(v) ? v : KEY_SHAPES[0];
    }

    /** The outline of an outlined key: 3:1 against the card in both themes (non-text contrast). */
    int keyOutline() { return fgA(dark ? 0.5f : 0.45f); }

    /** A key's fill (0 = none). Filled: every key in the accent but the arrows, which stay tonal
     *  so OK stands out (as on the desktop). Ghost: only OK keeps a tonal disc to aim at. */
    int keyFill(int role) {
        boolean main = role == K_MAIN;
        if (role == K_POWER) {
            switch (keyStyle) {
                case "filled": return red;
                case "tonal": return alpha(red, dark ? 0.16f : 0.1f);
                default: return 0;
            }
        }
        switch (keyStyle) {
            case "filled": return role == K_ARROW ? tonal : accent;
            case "outline": return 0;
            case "ghost": return main ? tonal : 0;
            default: return main ? primC : tonal;
        }
    }

    /** The icon / text colour on that fill: the Material 3 "on" pair, or the accent / text colour on none. */
    int keyInk(int role) {
        if (role == K_POWER) return "filled".equals(keyStyle) ? 0xFFFFFFFF : red;
        switch (keyStyle) {
            case "filled": return role == K_ARROW ? onTonal : onAccent;
            case "outline": return role == K_MAIN ? accent : fg;
            case "ghost": return role == K_MAIN ? accent : fg;
            default: return role == K_MAIN ? onPrimC : onTonal;
        }
    }

    /** The outline (0 = none): only the outline style has one, the accent around OK. */
    int keyLine(int role) {
        if (!"outline".equals(keyStyle)) return 0;
        return role == K_MAIN ? accent : role == K_POWER ? alpha(red, 0.7f) : keyOutline();
    }

    /** A key's body in the chosen shape and style, with the touch ripple clipped to it. */
    Drawable keyFace(int role) {
        int fill = keyFill(role), line = keyLine(role);
        float lw = dp(role == K_MAIN ? 2f : 1.5f);
        // on the accent itself the accent ripple disappears: the ripple is the key's ink there
        int rip = "filled".equals(keyStyle) && role != K_ARROW ? alpha(keyInk(role), 0.28f) : accA(0.22f);
        return Motion.ripple(ctx, rip, new KeyFace(keyShape, fill, line, lw), new KeyFace(keyShape, 0xFFFFFFFF, 0, 0));
    }

    /** The ring behind the d-pad arrows, in the keys' shape: a soft disc, a line, or for "ghost" a
     *  faint disc (the lit quarters need something to sit on). */
    Drawable ringFace() {
        switch (keyStyle) {
            case "ghost": return new KeyFace(keyShape, fgA(0.04f), 0, 0);
            case "outline": return new KeyFace(keyShape, 0, keyOutline(), dp(1.5f));
            default: return new KeyFace(keyShape, fgA(dark ? 0.06f : 0.05f), 0, 0);
        }
    }

    /** A remote key (d-pad, OK, volume, digits, media, power) in the chosen look. The screen's own
     *  keys (settings, pin, ⋯, back in a header) stay {@link #key}. */
    View remoteKey(String glyph, String label, float sizeDp, int role, View.OnClickListener on) {
        View v = key(glyph, label, sizeDp, role == K_MAIN, on);
        styleKey((FrameLayout) v, glyph, role);
        return v;
    }

    /** Repaints a key made by {@link #key} / {@link #remoteKey} in the chosen look. */
    void styleKey(FrameLayout f, String glyph, int role) {
        f.setBackground(keyFace(role));
        int ink = keyInk(role);
        View c = f.getChildAt(0);
        if (c instanceof ImageView && glyph != null) {
            boolean bold = glyph.equals("up") || glyph.equals("down") || glyph.equals("left") || glyph.equals("right") || glyph.equals("back");
            ((ImageView) c).setImageDrawable(new Glyph(glyph, ink, role == K_POWER ? 1.5f : bold ? 2.0f : 1.3f));
        } else if (c instanceof TextView) ((TextView) c).setTextColor(ink);
    }

    /** A key's body: a circle (a capsule when wide), a squircle (|x|⁴+|y|⁴=1; rounded corners
     *  when wide) or a square with small corners — the desktop's key_path — filled, outlined or both. */
    static final class KeyFace extends Drawable {
        private final String shape;
        private final int fill, line;
        private final float lw;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private int alpha = 255;

        KeyFace(String shape, int fill, int line, float lw) {
            this.shape = shape;
            this.fill = fill;
            this.line = line;
            this.lw = lw;
        }

        private void shape(RectF r) { outline(path, shape, r); }

        /** The key's outline in `shape` within `r`, into `path` (the d-pad ring cuts its quarters with it). */
        static void outline(Path path, String shape, RectF r) {
            path.reset();
            float w = r.width(), h = r.height(), m = Math.min(w, h);
            if (shape.equals("squircle") && Math.abs(w - h) < 1) {
                float cx = r.centerX(), cy = r.centerY();
                for (int i = 0; i < 72; i++) {
                    double a = i * Math.PI / 36, c = Math.cos(a), s = Math.sin(a);
                    float x = (float) (Math.copySign(Math.sqrt(Math.abs(c)), c) * m / 2);
                    float y = (float) (Math.copySign(Math.sqrt(Math.abs(s)), s) * m / 2);
                    if (i == 0) path.moveTo(cx + x, cy + y); else path.lineTo(cx + x, cy + y);
                }
                path.close();
            } else {
                float rad = shape.equals("squircle") ? m * 0.34f : shape.equals("square") ? m * 0.14f : m / 2;
                path.addRoundRect(r, rad, rad, Path.Direction.CW);
            }
        }

        @Override public void draw(Canvas c) {
            RectF r = new RectF(getBounds());
            if (Color.alpha(fill) > 0) {
                shape(r);
                p.setStyle(Paint.Style.FILL);
                p.setColor(fill);
                p.setAlpha(Color.alpha(fill) * alpha / 255);
                c.drawPath(path, p);
            }
            if (Color.alpha(line) > 0 && lw > 0) {
                r.inset(lw / 2, lw / 2);
                shape(r);
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(lw);
                p.setColor(line);
                p.setAlpha(Color.alpha(line) * alpha / 255);
                c.drawPath(path, p);
            }
        }

        @Override public void getOutline(Outline o) {
            float m = Math.min(getBounds().width(), getBounds().height());   // the shadow / clip: close enough for a squircle
            o.setRoundRect(getBounds(), shape.equals("square") ? m * 0.14f : shape.equals("squircle") ? m * 0.34f : m / 2);
        }

        @Override public void setAlpha(int a) { alpha = a; invalidateSelf(); }
        @Override public void setColorFilter(ColorFilter cf) { p.setColorFilter(cf); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** A key drawn smaller than 48 dp takes touches from a 48 dp place around it, as far as its
     *  row reaches and no other view is there; the look stays. One per row, for all its keys. */
    static final class Reach extends android.view.TouchDelegate {
        private final ViewGroup box;
        private final int min;
        private View to;
        private float dx, dy;

        private final java.util.List<View> inside = new java.util.ArrayList<>();
        private final android.graphics.Rect at = new android.graphics.Rect();

        private Reach(ViewGroup box, int min) {
            super(new android.graphics.Rect(), box);
            this.box = box;
            this.min = min;
        }

        /** Rows of small things to tap that are not clickable themselves (a segmented control). */
        private static final java.util.Set<View> rows = java.util.Collections.newSetFromMap(new java.util.WeakHashMap<>());

        static void row(View v, int min) {
            rows.add(v);
            v.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View w) { on(w, min); }
                @Override public void onViewDetachedFromWindow(View w) {}
            });
        }

        static void on(View key, int min) {
            if (!(key.getParent() instanceof ViewGroup)) return;
            ViewGroup p = (ViewGroup) key.getParent();
            if (p.getTouchDelegate() == null) p.setTouchDelegate(new Reach(p, min));
        }

        /** A key whose own row is no higher than it: `box`, further out, has the room around it. */
        static void in(ViewGroup box, View key, int min) {
            if (!(box.getTouchDelegate() instanceof Reach)) box.setTouchDelegate(new Reach(box, min));
            ((Reach) box.getTouchDelegate()).inside.add(key);
        }

        private boolean holds(View v) {
            android.view.ViewParent p = v.getParent();
            while (p != null && p != box) p = p.getParent();
            return p == box;
        }

        private float best;

        /** The key nearest to the touch, when its 48 dp reach there. */
        private void offer(View c, float x, float y) {
            if (c.getVisibility() != View.VISIBLE || !c.isEnabled() || !(c.isClickable() || rows.contains(c))) return;
            float gx = Math.max(0, (min - c.getWidth()) / 2f), gy = Math.max(0, (min - c.getHeight()) / 2f);
            if (gx == 0 && gy == 0) return;
            at.set(0, 0, c.getWidth(), c.getHeight());
            box.offsetDescendantRectToMyCoords(c, at);
            if (x < at.left - gx || x >= at.right + gx || y < at.top - gy || y >= at.bottom + gy) return;
            float mx = Math.max(0, Math.min(c.getWidth() - 1, x - at.left)), my = Math.max(0, Math.min(c.getHeight() - 1, y - at.top));
            float far = (float) Math.hypot(x - at.left - mx, y - at.top - my);
            if (to != null && far >= best) return;
            to = c;                                          // the touch, moved to the nearest point of the key
            best = far;
            dx = mx - x;
            dy = my - y;
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            int act = e.getActionMasked();
            if (act == MotionEvent.ACTION_DOWN) {
                to = null;
                float x = e.getX(), y = e.getY();
                for (int i = 0; i < box.getChildCount(); i++) offer(box.getChildAt(i), x, y);
                inside.removeIf(v -> !holds(v));             // rebuilt since
                for (View v : inside) if (v.isShown()) offer(v, x, y);
            }
            if (to == null) return false;
            MotionEvent m = MotionEvent.obtain(e);
            m.offsetLocation(dx, dy);
            boolean took = to.dispatchTouchEvent(m);
            m.recycle();
            if (act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL) to = null;
            return took;
        }
    }

    /** Touches up to 48 dp around `key` are its own, as far as `box` (any view around it) goes. */
    void reach(ViewGroup box, View key) { Reach.in(box, key, dim(R.dimen.tap)); }

    /** A screen that scrolls. What scrolls away goes under the clock and the icons: covered there, their words ran into each other. */
    final class Page extends android.widget.ScrollView {
        private final Paint cover = new Paint();

        Page() { super(ctx); cover.setColor(page); }

        @Override protected void dispatchDraw(Canvas c) {
            super.dispatchDraw(c);
            if (getPaddingTop() > 0) c.drawRect(0, getScrollY(), getWidth(), getScrollY() + getPaddingTop(), cover);
        }
    }

    /** Keys side by side, as many as the line holds, the rest on the next line. `fill`: each line to its end. */
    final class Wrap extends ViewGroup {
        private final int gap = dp(6);
        private final boolean fill;

        Wrap(boolean fill) { super(ctx); this.fill = fill; }

        @Override protected void onMeasure(int w, int h) {
            final int room = MeasureSpec.getMode(w) == MeasureSpec.UNSPECIFIED ? Integer.MAX_VALUE / 2 : MeasureSpec.getSize(w) - getPaddingLeft() - getPaddingRight();
            int any = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED), widest = 0, y = 0;
            for (int from = 0, to; from < getChildCount(); from = to) {
                int line = 0, tall = 0;
                for (to = from; to < getChildCount(); to++) {
                    View c = getChildAt(to);
                    c.measure(any, any);
                    int more = c.getMeasuredWidth() + (to > from ? gap : 0);
                    if (to > from && line + more > room) break;
                    line += more;
                }
                int spare = fill && room > line && room < Integer.MAX_VALUE / 2 ? (room - line) / (to - from) : 0;
                for (int i = from; i < to; i++) {
                    View c = getChildAt(i);
                    c.measure(MeasureSpec.makeMeasureSpec(Math.min(room, c.getMeasuredWidth() + spare), MeasureSpec.EXACTLY), any);
                    tall = Math.max(tall, c.getMeasuredHeight());
                }
                for (int i = from; i < to; i++) {                    // as tall as the tallest of the line
                    View c = getChildAt(i);
                    c.measure(MeasureSpec.makeMeasureSpec(c.getMeasuredWidth(), MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(tall, MeasureSpec.EXACTLY));
                }
                widest = Math.max(widest, Math.min(room, line));
                y += tall + (to < getChildCount() ? gap : 0);
            }
            setMeasuredDimension(MeasureSpec.getMode(w) == MeasureSpec.EXACTLY ? MeasureSpec.getSize(w) : widest + getPaddingLeft() + getPaddingRight(),
                    y + getPaddingTop() + getPaddingBottom());
        }

        @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
            final boolean rtl = getLayoutDirection() == LAYOUT_DIRECTION_RTL;
            final int room = r - l - getPaddingLeft() - getPaddingRight();
            int x = 0, y = getPaddingTop(), tall = 0;
            for (int i = 0; i < getChildCount(); i++) {
                View c = getChildAt(i);
                int cw = c.getMeasuredWidth(), ch = c.getMeasuredHeight();
                if (x > 0 && x + cw > room) { x = 0; y += tall + gap; tall = 0; }
                int at = getPaddingLeft() + (rtl ? room - x - cw : x);
                c.layout(at, y, at + cw, y + ch);
                x += cw + gap;
                tall = Math.max(tall, ch);
            }
        }
    }

    /** Equal chips in one row; when a word of one would be cut even at the smallest size (three
     *  long names on a narrow screen), the chips go one under another, each the full width. */
    final class Chips extends LinearLayout {
        private Boolean stacked;                                  // null: not laid out yet

        Chips() { super(ctx); setGravity(Gravity.CENTER_VERTICAL); }

        void add(Fit chip) { addView(chip, new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f)); }

        @Override protected void onMeasure(int w, int h) {
            int n = getChildCount(), gap = dp(6);
            if (MeasureSpec.getMode(w) != MeasureSpec.UNSPECIFIED && n > 0) {
                float room = (MeasureSpec.getSize(w) - getPaddingLeft() - getPaddingRight() - gap * (n - 1)) / (float) n;
                boolean stack = false;
                for (int i = 0; i < n; i++) {
                    Fit c = (Fit) getChildAt(i);
                    if (c.need() * FIT_MIN > room - c.getPaddingLeft() - c.getPaddingRight()) stack = true;
                }
                if (stacked == null || stack != stacked) {
                    stacked = stack;
                    setOrientation(stack ? VERTICAL : HORIZONTAL);
                    for (int i = 0; i < n; i++) {
                        LayoutParams p = stack ? new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT) : new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f);
                        if (i > 0) { if (stack) p.topMargin = gap; else p.setMarginStart(gap); }
                        getChildAt(i).setLayoutParams(p);
                    }
                }
            }
            super.onMeasure(w, h);
        }
    }

    Fit chip(String name, View.OnClickListener on) {
        Fit t = new Fit(name, 13, fg, false, 1);                  // a name a little too long gets smaller before it gets "…"
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(4), dp(9), dp(4), dp(9));
        t.setOnClickListener(on);
        setChipActive(t, false);
        t.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {   // looks as it did; touches reach 48 dp
            @Override public void onViewAttachedToWindow(View v) { Reach.on(v, dim(R.dimen.tap)); }
            @Override public void onViewDetachedFromWindow(View v) {}
        });
        return t;
    }

    void setChipActive(TextView t, boolean a) {
        t.setBackground(rippleRound(a ? accA(0.3f) : tonal, dimDp(R.dimen.chip_radius)));
        t.setTextColor(a ? accentInk : onTonal);
        t.setTypeface(Typeface.create(a ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
    }

    LinearLayout pill(String glyph, String label, View.OnClickListener on) {
        LinearLayout r = row();
        r.setGravity(Gravity.CENTER);
        r.setPadding(dp(6), dp(10), dp(6), dp(10));
        r.setBackground(rippleRound(tonal, dimDp(R.dimen.chip_radius)));
        ImageView i = icon(glyph, onTonal, 16);
        r.addView(i);
        TextView t = text(label, 13, onTonal, false);
        t.setPaddingRelative(dp(6), 0, 0, 0);
        r.addView(t);
        r.setOnClickListener(on);
        r.setFocusable(true);
        return r;
    }

    // ------------------------------------------------------------ Material 3 switch

    /** A Material Design 3 switch: a 52×32 dp track — outlined with a small grey thumb when off,
     *  filled with the accent and a large thumb carrying a check mark when on — animated. */
    final class M3Switch extends View {
        boolean on;
        private float t;                                   // 0 off … 1 on, animated
        Runnable onChange;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private Motion.Run run;
        private final android.graphics.Path check = new android.graphics.Path();

        M3Switch(boolean on) {
            super(ctx);
            this.on = on;
            t = on ? 1 : 0;
            setClickable(true);
            setOnClickListener(v -> toggle());
            describe();
            addOnAttachStateChangeListener(new OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View v) { Reach.on(v, dim(R.dimen.tap)); }
                @Override public void onViewDetachedFromWindow(View v) {}
            });
        }

        void toggle() { set(!on, true); }

        void set(boolean v, boolean user) {
            if (v == on) return;
            on = v;
            if (run != null) run.cancel();
            final float from = t, to = on ? 1 : 0;
            run = Motion.run(ctx, 170, null, f -> { t = from + (to - from) * f; invalidate(); });
            describe();
            if (user) performHapticFeedback(android.view.HapticFeedbackConstants.CLOCK_TICK);
            if (user && onChange != null) onChange.run();
        }

        private void describe() {
            if (android.os.Build.VERSION.SDK_INT >= 30) setStateDescription(on ? L.t("Включено") : L.t("Выключено"));
        }

        @Override public void onInitializeAccessibilityNodeInfo(android.view.accessibility.AccessibilityNodeInfo info) {
            super.onInitializeAccessibilityNodeInfo(info);
            info.setClassName("android.widget.Switch");
            info.setCheckable(true);
            info.setChecked(on);
        }

        @Override protected void onMeasure(int w, int h) { setMeasuredDimension(dp(52), dp(32)); }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight(), r = h / 2f, sw = dp(2);
            int onC = accent;
            boolean lightAccent = Color.luminance(accent) > 0.5f;
            int onAccent = lightAccent ? 0xFF1C1B1F : 0xFFFFFFFF;
            // track: outline when off, accent fill when on
            RectF tr = new RectF(sw / 2, sw / 2, w - sw / 2, h - sw / 2);
            p.setStyle(Paint.Style.FILL);
            p.setColor(alpha(fg, 0.08f * (1 - t)));
            c.drawRoundRect(tr, r, r, p);
            if (t > 0) { p.setColor(alpha(onC, t)); c.drawRoundRect(tr, r, r, p); }
            if (t < 1) {
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(sw);
                p.setColor(alpha(fg, 0.45f * (1 - t)));
                c.drawRoundRect(tr, r, r, p);
            }
            // thumb: 16 dp grey → 24 dp on the accent's contrast colour
            float tr2 = dp(8) + (dp(12) - dp(8)) * t;
            float cx = r + (w - 2 * r) * t, cy = h / 2f;
            p.setStyle(Paint.Style.FILL);
            int off = alpha(fg, 0.55f);
            p.setColor(blend(off, onAccent, t));
            c.drawCircle(cx, cy, tr2, p);
            if (t > 0.6f) {                                    // the check mark
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(dp(2));
                p.setStrokeCap(Paint.Cap.ROUND);
                p.setStrokeJoin(Paint.Join.ROUND);
                p.setColor(alpha(onC, (t - 0.6f) / 0.4f));
                float k = dp(5);
                check.reset();
                check.moveTo(cx - k, cy);
                check.lineTo(cx - k * 0.3f, cy + k * 0.7f);
                check.lineTo(cx + k, cy - k * 0.6f);
                c.drawPath(check, p);
            }
        }
    }

    static int blend(int a, int b, float t) {
        int ar = (a >> 16) & 255, ag = (a >> 8) & 255, ab = a & 255, aa = (a >>> 24);
        int br = (b >> 16) & 255, bg = (b >> 8) & 255, bb = b & 255, ba = (b >>> 24);
        return ((int) (aa + (ba - aa) * t) << 24) | ((int) (ar + (br - ar) * t) << 16)
                | ((int) (ag + (bg - ag) * t) << 8) | (int) (ab + (bb - ab) * t);
    }

    // ------------------------------------------------------------ questions

    /** A question in FlingPort's own look: a rounded card in the page colours, the main answer filled,
     *  the others beside or below it; many alike as a menu; closing is a ✕ where there is more than a yes and a no. The system AlertDialog under
     *  this app's platform theme is Android 5's — square, ALL-CAPS buttons, system colours.
     *  labels[0] is the main answer; a null action just closes. `extra` (a field) goes under the text. */
    Dialog ask(Activity a, String title, String message, View extra, String[] labels, Runnable[] actions) {
        return ask(a, title, message, extra, labels, actions, false);
    }

    /** The height for a dialog's list: a part of the screen, and never more than the dialog has left for it. */
    static int listHeight(View v, float share, int given) {
        int max = (int) (v.getResources().getDisplayMetrics().heightPixels * share);
        if (View.MeasureSpec.getMode(given) != View.MeasureSpec.UNSPECIFIED) max = Math.min(max, View.MeasureSpec.getSize(given));
        return View.MeasureSpec.makeMeasureSpec(max, View.MeasureSpec.AT_MOST);
    }

    /** A dialog's card: words that scroll when the window is too low for them (large font, many rows, the
     *  keyboard), and the buttons under them, always there. So many buttons that no words would be left:
     *  the buttons scroll with the words. */
    private final class Sheet extends LinearLayout {
        private final LinearLayout words, keys;
        private final android.widget.ScrollView scroll;               // null: `list` scrolls by itself

        Sheet(LinearLayout words, View list, LinearLayout keys) {
            super(ctx);
            this.words = words; this.keys = keys;
            setOrientation(VERTICAL);
            LayoutParams p = new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, 1f);   // the one that gives way
            if (list == null) {
                scroll = new android.widget.ScrollView(ctx);
                scroll.addView(words, new FrameLayout.LayoutParams(-1, -2));
                scroll.setPaddingRelative(0, 0, dp(12), 0);              // the scroll bar in the margin, not over the words
                scroll.setScrollBarStyle(View.SCROLLBARS_OUTSIDE_OVERLAY);
                scroll.setDefaultFocusHighlightEnabled(false);           // with a keyboard it greyed the whole text
                p.setMarginEnd(-dp(12));
                addView(scroll, p);
            } else {
                scroll = null;
                p.topMargin = dp(16);
                addView(words, lp(-1, -2));
                addView(list, p);
            }
            addView(keys, lp(-1, -2));
        }

        @Override protected void onMeasure(int w, int h) {
            if (scroll != null && MeasureSpec.getMode(h) != MeasureSpec.UNSPECIFIED) {
                int line = MeasureSpec.makeMeasureSpec(MeasureSpec.getSize(w) - getPaddingLeft() - getPaddingRight(), MeasureSpec.EXACTLY);
                int any = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
                boolean under = keys.getParent() == this;
                keys.measure(line, any);
                words.measure(line, any);
                int text = words.getMeasuredHeight() - (under ? 0 : keys.getMeasuredHeight());
                int left = MeasureSpec.getSize(h) - getPaddingTop() - getPaddingBottom() - keys.getMeasuredHeight();
                boolean fits = left >= Math.min(text, dp(160));
                if (fits != under) {
                    ((ViewGroup) keys.getParent()).removeView(keys);
                    (fits ? this : words).addView(keys, lp(-1, -2));
                }
            }
            super.onMeasure(w, h);
        }
    }

    /** The first button deletes, resets or turns something off: red, and not drawn as the main one. */
    Dialog askRisky(Activity a, String title, String message, View extra, String[] labels, Runnable[] actions) {
        return ask(a, title, message, extra, labels, actions, true);
    }

    private Dialog ask(Activity a, String title, String message, View extra, String[] labels, Runnable[] actions, boolean risky) {
        Dialog d = new Dialog(a);
        d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout words = col(), keys = col();
        boolean own = extra instanceof android.widget.ScrollView;        // a long list scrolls by itself, under the title
        Sheet box = new Sheet(words, own ? extra : null, keys);
        GradientDrawable bg = round(card, 28);
        bg.setCornerRadius(dim(R.dimen.dialog_radius));
        if (card == page) bg.setStroke(Math.max(1, dp(1)), fgA(0.16f));   // AMOLED: black on black needs an edge
        box.setBackground(bg);
        box.setPadding(dp(24), dp(24), dp(24), dp(16));
        int n = labels.length;
        // the answer that only closes is a ✕ on top: under a list, and beside two answers or more
        boolean shut = title != null && n > 0 && (n == 1 ? extra != null && actions[0] == null
                : (n > 2 || own) && (labels[n - 1].equals(L.t("Отмена")) || labels[n - 1].equals(L.t("Закрыть"))));
        if (title != null) {                                              // null: `extra` has its own head
            d.setTitle(title);                                            // not drawn: TalkBack says it as the window opens
            TextView t = text(title, 20, fg, true);
            if (shut) words.addView(head(t, d, actions[--n])); else words.addView(t);
        }
        if (message != null && !message.isEmpty()) {
            TextView m = text(message, 15, fgA(0.72f), false);
            m.setLineSpacing(dp(3), 1f);
            words.addView(m, margins(lp(-1, -2), 0, shut ? 4 : 12, 0, 0));
        }
        if (extra != null && !own) words.addView(extra, margins(lp(-1, -2), 0, title == null ? 0 : shut ? 8 : 16, 0, 0));
        if (own) {                                                        // its scroll bar in the dialog's margin, not over the rows
            extra.setPaddingRelative(0, 0, dp(12), 0);
            extra.setDefaultFocusHighlightEnabled(false);
            extra.setScrollBarStyle(View.SCROLLBARS_OUTSIDE_OVERLAY);
            ((LinearLayout.LayoutParams) extra.getLayoutParams()).setMarginEnd(-dp(12));
            if (shut) ((LinearLayout.LayoutParams) extra.getLayoutParams()).topMargin = dp(8);
        }
        int wide = Math.min(ctx.getResources().getDisplayMetrics().widthPixels - dp(32), dp(420)) - 2 * dp(24);
        if (n > 4 || n > 2 && shut && extra == null) choices(d, keys, labels, actions, n, risky);
        else if (n > 0) answers(d, keys, labels, actions, n, risky, wide);
        d.setContentView(box);
        Window w = d.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(0));
            int screen = ctx.getResources().getDisplayMetrics().widthPixels;
            w.setLayout(Math.min(screen - dp(32), dp(420)), ViewGroup.LayoutParams.WRAP_CONTENT);
        }
        d.show();
        return d;
    }

    /** A dialog's title (or its own head) with the ✕ at the end; `act`: what "Cancel" would do, or null. */
    LinearLayout head(View title, Dialog d, Runnable act) {
        LinearLayout h = row();
        h.setGravity(Gravity.TOP);
        h.addView(title, margins(lpW(1), 0, title instanceof TextView ? 8 : 0, 8, 0));
        View x = key("close", null, 48, false, v -> { d.dismiss(); if (act != null) act.run(); });
        x.setContentDescription(L.t("Закрыть"));
        h.addView(x);
        return h;
    }

    /** One to four answers: the main one filled; two that fit stand side by side, the main one at the end. */
    private void answers(Dialog d, LinearLayout keys, String[] labels, Runnable[] actions, int n, boolean risky, int wide) {
        TextView[] b = new TextView[n];
        for (int i = 0; i < n; i++) {
            final Runnable act = actions[i];
            boolean main = i == 0, warn = main && risky;
            b[i] = new Fit(labels[i], 15, warn ? redInk : main ? onAccent : n > 2 ? accentInk : onTonal, main, 5);
            b[i].setGravity(Gravity.CENTER);
            b[i].setMinHeight(dim(R.dimen.tap));
            b[i].setPadding(dp(12), dp(12), dp(12), dp(12));
            b[i].setBackground(rippleRound(warn ? alpha(red, dark ? 0.16f : 0.1f) : main ? accent : n > 2 ? 0 : tonal, dimDp(R.dimen.btn_radius)));
            b[i].setOnClickListener(v -> { d.dismiss(); if (act != null) act.run(); });
        }
        int from = n == 3 ? 1 : 0;                                        // the main one of three has a line of its own
        boolean pair = n > 1 && n < 4;
        for (int i = from; i < n && pair; i++) pair = b[i].getPaint().measureText(labels[i]) + dp(26) <= (wide - dp(8)) / 2f;
        if (!pair || from == 1) keys.addView(b[0], margins(lp(-1, -2), 0, 20, 0, 0));
        if (pair) {
            LinearLayout line = row();
            line.addView(b[from + 1], lpW(1));
            line.addView(b[from], margins(lpW(1), 8, 0, 0, 0));
            keys.addView(line, margins(lp(-1, -2), 0, from == 1 ? 4 : 20, 0, 0));
        } else for (int i = 1; i < n; i++) keys.addView(b[i], margins(lp(-1, -2), 0, n > 2 ? 4 : 8, 0, 0));
    }

    /** Many answers alike: short ones as a grid, the others as a menu. A dangerous first one stands apart at the end. */
    private void choices(Dialog d, LinearLayout keys, String[] labels, Runnable[] actions, int n, boolean risky) {
        boolean tiny = true;
        for (int i = risky ? 1 : 0; i < n; i++) tiny &= labels[i].length() < 7;
        java.util.List<View> cells = new java.util.ArrayList<>();
        LinearLayout menu = col();
        menu.setBackground(round(fgA(0.05f), 16));
        for (int i = 0; i < n; i++) {
            final Runnable act = actions[i];
            View.OnClickListener on = v -> { d.dismiss(); if (act != null) act.run(); };
            if (i == 0 && risky) continue;
            if (tiny) {
                TextView t = new Fit(labels[i], 16, onTonal, true, 1);
                t.setGravity(Gravity.CENTER);
                t.setMinHeight(dp(56));
                t.setBackground(rippleRound(tonal, 16));
                t.setOnClickListener(on);
                cells.add(t);
            } else menu.addView(row(labels[i], null, null, false, on));
        }
        if (tiny) grid(keys, cells, 3, 20); else keys.addView(menu, margins(lp(-1, -2), 0, 16, 0, 0));
        if (risky) keys.addView(danger(labels[0], v -> { d.dismiss(); if (actions[0] != null) actions[0].run(); }), margins(lp(-1, -2), 0, 10, 0, 0));
        keys.setPadding(0, 0, 0, dp(8));
    }

    // ------------------------------------------------------------ tiles and facts

    /** Two cells in a line where their words fit. */
    int across() {
        Configuration f = ctx.getResources().getConfiguration();
        return f.fontScale > 1.3f || f.screenWidthDp < 300 ? 1 : 2;
    }

    /** Cells side by side, a line as tall as its tallest; an odd last one takes the whole line. */
    void grid(LinearLayout into, java.util.List<? extends View> cells, int across, float top) {
        for (int i = 0; i < cells.size(); i += across) {
            LinearLayout line = row();
            for (int k = i; k < Math.min(i + across, cells.size()); k++)
                line.addView(cells.get(k), margins(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1), k == i ? 0 : 8, 0, 0, 0));
            into.addView(line, margins(lp(-1, -2), 0, i == 0 ? top : 8, 0, 0));
        }
    }

    /** Something to do: its picture over its name. `main`: the one mostly wanted. */
    LinearLayout tile(String glyph, String name, boolean main, View.OnClickListener on) {
        LinearLayout c = col();
        c.setGravity(Gravity.CENTER);
        c.setMinimumHeight(dp(72));
        c.setPadding(dp(8), dp(10), dp(8), dp(10));
        c.setBackground(rippleRound(main ? accent : tonal, 16));
        c.addView(icon(glyph, main ? onAccent : onTonal, 22), lp(dp(22), dp(22)));
        Fit t = new Fit(name, 13, main ? onAccent : onTonal, main, 3);
        t.setGravity(Gravity.CENTER);
        c.addView(t, margins(lp(-1, -2), 0, 6, 0, 0));
        c.setFocusable(true);
        c.setContentDescription(name);
        c.setOnClickListener(on);
        return c;
    }

    /** Instead of a list there is nothing to show in: a picture, what happened, and what to do about it (null: nothing, it goes on by itself). */
    LinearLayout state(String glyph, String words, String action, Runnable go) {
        LinearLayout c = card();
        c.setGravity(Gravity.CENTER_HORIZONTAL);
        c.setPadding(dp(20), dp(28), dp(20), dp(20));
        ImageView i = icon(glyph, onTonal, 64);
        i.setBackground(oval(tonal));
        i.setPadding(dp(17), dp(17), dp(17), dp(17));
        c.addView(i, lp(dp(64), dp(64)));
        TextView t = text(words, 16, fg, false);
        t.setGravity(Gravity.CENTER);
        t.setLineSpacing(0, 1.15f);
        c.addView(t, margins(lp(-1, -2), 0, 16, 0, action == null ? 8 : 20));
        if (action == null) return c;
        TextView b = new Fit(action, 15, onAccent, true, 3);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dim(R.dimen.tap));
        b.setPadding(dp(16), dp(12), dp(16), dp(12));
        b.setBackground(rippleRound(accent, dimDp(R.dimen.btn_radius)));
        b.setOnClickListener(v -> go.run());
        c.addView(b, lp(-1, -2));
        return c;
    }

    /** The same with a second way out, quieter, under the first. */
    LinearLayout state(String glyph, String words, String action, Runnable go, String other, Runnable goOther) {
        LinearLayout c = state(glyph, words, action, go);
        TextView b = new Fit(other, 15, accentInk, true, 3);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dim(R.dimen.tap));
        b.setPadding(dp(16), dp(12), dp(16), dp(12));
        b.setBackground(rippleRound(0, dimDp(R.dimen.btn_radius)));
        b.setOnClickListener(v -> goOther.run());
        c.addView(b, margins(lp(-1, -2), 0, 4, 0, 0));
        return c;
    }

    /** No TV chosen: the main screen is where one is. */
    LinearLayout noTv(Activity a) {
        return state("tv_play", L.t("ТВ не выбран"), L.t("Выберите ТВ"), () -> {
            a.startActivity(new android.content.Intent(a, Flingport.class)
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP | android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP));
            a.finish();
        });
    }

    /** The one dangerous action: apart from the others, in red. */
    TextView danger(String name, View.OnClickListener on) {
        TextView t = new Fit(name, 15, redInk, true, 3);
        t.setGravity(Gravity.CENTER);
        t.setMinHeight(dim(R.dimen.tap));
        t.setPadding(dp(16), dp(10), dp(16), dp(10));
        t.setBackground(rippleRound(0, 16));
        t.setFocusable(true);
        t.setOnClickListener(on);
        return t;
    }

    /** A fact: its name over it. */
    LinearLayout fact(String name, String value) {
        LinearLayout c = col();
        c.setBackground(round(surfVar, 16));
        c.setPadding(dp(12), dp(9), dp(12), dp(10));
        c.addView(new Fit(name, 12, onSurfVar, false, 2), lp(-1, -2));
        c.addView(new Fit(value, 14, fg, false, 4), margins(lp(-1, -2), 0, 4, 0, 0));
        c.setFocusable(true);
        c.setContentDescription(name + ": " + value);
        return c;
    }

    /** An icon on a soft round ground, at the start of a row. */
    ImageView disc(String glyph, int ink, int ground) {
        ImageView i = icon(glyph, ink, 40);
        i.setBackground(oval(ground));
        i.setPadding(dp(10), dp(10), dp(10), dp(10));
        return i;
    }

    /** A round tick: this one is picked. */
    final class Tick extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        boolean on;

        Tick() { super(ctx); setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO); }

        void set(boolean v) { on = v; invalidate(); }

        @Override protected void onMeasure(int w, int h) { setMeasuredDimension(dp(24), dp(24)); }

        @Override protected void onDraw(Canvas c) {
            float m = getWidth() / 2f, r = dp(11);
            p.setStrokeWidth(dp(2));
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
            p.setColor(on ? accent : fgA(isEnabled() ? 0.45f : 0.2f));
            p.setStyle(on ? Paint.Style.FILL : Paint.Style.STROKE);
            c.drawCircle(m, m, on ? r : r - dp(1), p);
            if (!on) return;
            p.setStyle(Paint.Style.STROKE);
            p.setColor(onAccent);
            Path k = new Path();
            k.moveTo(m - dp(4.5f), m + dp(0.5f));
            k.lineTo(m - dp(1.2f), m + dp(3.6f));
            k.lineTo(m + dp(4.8f), m - dp(3f));
            c.drawPath(k, p);
        }
    }

    // ------------------------------------------------------------ drawn icons (SF-Symbols-like)

    static final class Glyph extends Drawable {
        private final String name;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float weight;
        private final int color;

        Glyph(String name, int color, float weight) {
            this.name = name;
            this.color = color;
            this.weight = weight;
            p.setColor(color);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override public void draw(Canvas c) {
            float s = Math.min(getBounds().width(), getBounds().height());
            c.save();
            c.translate(getBounds().left, getBounds().top);
            p.setStrokeWidth(weight * s / 14f);
            p.setStyle(Paint.Style.STROKE);
            float m = s / 2;
            switch (name) {
                case "up": poly(c, false, s, .28f, .62f, .5f, .36f, .72f, .62f); break;
                case "plus": poly(c, false, s, .5f, .22f, .5f, .78f); poly(c, false, s, .22f, .5f, .78f, .5f); break;
                case "down": poly(c, false, s, .28f, .38f, .5f, .64f, .72f, .38f); break;
                case "left": poly(c, false, s, .62f, .28f, .36f, .5f, .62f, .72f); break;
                case "right": poly(c, false, s, .38f, .28f, .64f, .5f, .38f, .72f); break;
                case "more": {                      // ⋯ : three dots
                    p.setStyle(Paint.Style.FILL);
                    float r = s * .07f;
                    c.drawCircle(s * .26f, m, r, p);
                    c.drawCircle(m, m, r, p);
                    c.drawCircle(s * .74f, m, r, p);
                    break;
                }
                case "grip": {
                    p.setStyle(Paint.Style.FILL);
                    float r = s * .065f;
                    for (float x : new float[]{.38f, .62f})
                        for (float y : new float[]{.26f, .5f, .74f}) c.drawCircle(s * x, s * y, r, p);
                    break;
                }
                case "power":
                    c.drawArc(new RectF(s * .2f, s * .22f, s * .8f, s * .82f), -60, 300, false, p);
                    c.drawLine(m, s * .14f, m, s * .5f, p);
                    break;
                case "home":
                    poly(c, false, s, .2f, .5f, .5f, .2f, .8f, .5f);
                    poly(c, false, s, .28f, .44f, .28f, .82f, .72f, .82f, .72f, .44f);
                    poly(c, false, s, .43f, .82f, .43f, .62f, .57f, .62f, .57f, .82f);
                    break;
                case "back": {
                    Path a = new Path();
                    a.moveTo(s * .3f, s * .38f);
                    a.lineTo(s * .62f, s * .38f);
                    a.arcTo(new RectF(s * .44f, s * .38f, s * .8f, s * .74f), -90, 180);
                    a.lineTo(s * .4f, s * .74f);
                    c.drawPath(a, p);
                    poly(c, false, s, .42f, .24f, .28f, .38f, .42f, .52f);
                    break;
                }
                case "play": fill(c, s, .32f, .2f, .32f, .8f, .8f, .5f); break;
                case "pause": {
                    p.setStyle(Paint.Style.FILL);
                    float r = s * .05f;
                    c.drawRoundRect(new RectF(s * .27f, s * .2f, s * .43f, s * .8f), r, r, p);
                    c.drawRoundRect(new RectF(s * .57f, s * .2f, s * .73f, s * .8f), r, r, p);
                    break;
                }
                case "playpause": {                 // one key for both, while what the TV does isn't known
                    fill(c, s, .14f, .24f, .14f, .76f, .5f, .5f);
                    p.setStyle(Paint.Style.FILL);
                    float r = s * .04f;
                    c.drawRoundRect(new RectF(s * .56f, s * .24f, s * .67f, s * .76f), r, r, p);
                    c.drawRoundRect(new RectF(s * .77f, s * .24f, s * .88f, s * .76f), r, r, p);
                    break;
                }
                case "input":                       // what the TV shows: an arrow into a socket
                    poly(c, false, s, .46f, .18f, .84f, .18f, .84f, .82f, .46f, .82f);
                    poly(c, false, s, .12f, .5f, .6f, .5f);
                    poly(c, false, s, .42f, .32f, .6f, .5f, .42f, .68f);
                    break;
                case "stop": {
                    p.setStyle(Paint.Style.FILL);
                    c.drawRoundRect(new RectF(s * .26f, s * .26f, s * .74f, s * .74f), s * .06f, s * .06f, p);
                    break;
                }
                case "back30": case "fwd30": {
                    boolean fwd = name.equals("fwd30");
                    RectF r = new RectF(s * .14f, s * .14f, s * .86f, s * .86f);
                    if (fwd) c.drawArc(r, -60, 300, false, p); else c.drawArc(r, -120, -300, false, p);
                    float ax = fwd ? s * .68f : s * .32f;
                    poly(c, false, s, ax / s - (fwd ? .1f : -.1f), .08f, ax / s, .19f, ax / s - (fwd ? .1f : -.1f), .3f);
                    Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
                    tp.setColor(color);
                    tp.setTextSize(s * .3f);
                    tp.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
                    tp.setTextAlign(Paint.Align.CENTER);
                    c.drawText("30", m, m + s * .11f, tp);
                    break;
                }
                case "spk": case "spk_minus": case "spk_plus": case "spk_slash": case "spk_wave": {
                    poly(c, true, s, .14f, .4f, .3f, .4f, .5f, .22f, .5f, .78f, .3f, .6f, .14f, .6f);
                    if (name.equals("spk_minus")) c.drawLine(s * .64f, m, s * .88f, m, p);
                    else if (name.equals("spk_plus")) { c.drawLine(s * .64f, m, s * .88f, m, p); c.drawLine(s * .76f, s * .38f, s * .76f, s * .62f, p); }
                    else if (name.equals("spk_slash")) { c.drawLine(s * .62f, s * .38f, s * .86f, s * .62f, p); c.drawLine(s * .86f, s * .38f, s * .62f, s * .62f, p); }
                    else if (name.equals("spk_wave")) {
                        c.drawArc(new RectF(s * .42f, s * .32f, s * .72f, s * .68f), -50, 100, false, p);
                        c.drawArc(new RectF(s * .42f, s * .2f, s * .88f, s * .8f), -50, 100, false, p);
                    }
                    break;
                }
                case "mic": case "mic_fill": {
                    RectF body = new RectF(s * .38f, s * .12f, s * .62f, s * .58f);
                    if (name.equals("mic_fill")) { p.setStyle(Paint.Style.FILL); c.drawRoundRect(body, s * .12f, s * .12f, p); p.setStyle(Paint.Style.STROKE); }
                    else c.drawRoundRect(body, s * .12f, s * .12f, p);
                    c.drawArc(new RectF(s * .26f, s * .3f, s * .74f, s * .72f), 0, 180, false, p);
                    c.drawLine(m, s * .72f, m, s * .86f, p);
                    break;
                }
                case "tv_play":
                    c.drawRoundRect(new RectF(s * .12f, s * .22f, s * .88f, s * .74f), s * .08f, s * .08f, p);
                    fill(c, s, .43f, .36f, .43f, .6f, .62f, .48f);
                    break;
                case "clipboard":
                    c.drawRoundRect(new RectF(s * .24f, s * .2f, s * .76f, s * .86f), s * .07f, s * .07f, p);
                    c.drawRoundRect(new RectF(s * .38f, s * .12f, s * .62f, s * .26f), s * .04f, s * .04f, p);
                    break;
                case "tv_plus":                     // a TV with a plus: connect to a TV
                    c.drawRoundRect(new RectF(s * .08f, s * .18f, s * .74f, s * .66f), s * .07f, s * .07f, p);
                    poly(c, false, s, .26f, .82f, .56f, .82f);
                    poly(c, false, s, .82f, .56f, .82f, .92f);
                    poly(c, false, s, .64f, .74f, 1f, .74f);
                    break;
                case "camera":
                    c.drawRoundRect(new RectF(s * .12f, s * .3f, s * .88f, s * .82f), s * .08f, s * .08f, p);
                    poly(c, false, s, .36f, .3f, .42f, .18f, .58f, .18f, .64f, .3f);
                    c.drawCircle(m, s * .56f, s * .14f, p);
                    break;
                case "waves":
                    c.drawCircle(m, m, s * .06f, p);
                    c.drawArc(new RectF(s * .28f, s * .28f, s * .72f, s * .72f), -45, 90, false, p);
                    c.drawArc(new RectF(s * .28f, s * .28f, s * .72f, s * .72f), 135, 90, false, p);
                    c.drawArc(new RectF(s * .12f, s * .12f, s * .88f, s * .88f), -45, 90, false, p);
                    c.drawArc(new RectF(s * .12f, s * .12f, s * .88f, s * .88f), 135, 90, false, p);
                    break;
                case "clock":
                    c.drawCircle(m, m, s * .36f, p);
                    poly(c, false, s, .5f, .3f, .5f, .5f, .64f, .6f);
                    break;
                case "refresh":
                    c.drawArc(new RectF(s * .2f, s * .2f, s * .8f, s * .8f), -80, 300, false, p);
                    poly(c, false, s, .5f, .08f, .62f, .2f, .5f, .32f);
                    break;
                case "send":
                    poly(c, true, s, .14f, .5f, .86f, .18f, .62f, .86f, .48f, .56f);
                    break;
                case "prev":
                    fill(c, s, .74f, .24f, .74f, .76f, .36f, .5f);
                    c.drawLine(s * .28f, s * .26f, s * .28f, s * .74f, p);
                    break;
                case "next":
                    fill(c, s, .26f, .24f, .26f, .76f, .64f, .5f);
                    c.drawLine(s * .72f, s * .26f, s * .72f, s * .74f, p);
                    break;
                case "phone":                       // a phone with a small play mark: a file from this phone
                    c.drawRoundRect(new RectF(s * .28f, s * .1f, s * .72f, s * .9f), s * .08f, s * .08f, p);
                    fill(c, s, .44f, .38f, .44f, .62f, .62f, .5f);
                    break;
                case "devices": {                   // a screen with a phone before it: a device not yet known to be either
                    RectF ph = new RectF(s * .58f, s * .4f, s * .9f, s * .88f);
                    c.save();
                    c.clipOutRect(ph.left - s * .07f, ph.top - s * .07f, s, s);   // the screen stops short of the phone
                    c.drawRoundRect(new RectF(s * .08f, s * .18f, s * .78f, s * .66f), s * .07f, s * .07f, p);
                    poly(c, false, s, .24f, .82f, .5f, .82f);
                    c.restore();
                    c.drawRoundRect(ph, s * .06f, s * .06f, p);
                    break;
                }
                case "globe": {                     // language: Material Icons "language" (Apache-2.0)
                    if (langPath == null) langPath = androidx.core.graphics.PathParser.createPathFromPathData(LANGUAGE);
                    c.save();
                    c.scale(s / 24f, s / 24f);
                    p.setStyle(Paint.Style.FILL);
                    c.drawPath(langPath, p);
                    p.setStyle(Paint.Style.STROKE);
                    c.restore();
                    break;
                }
                case "pin":                         // a push pin: outline (page scrolls) / filled (pinned)
                case "pin_fill": {
                    Path a = new Path();
                    float u = s / 24f;
                    a.moveTo(8 * u, 3 * u); a.lineTo(16 * u, 3 * u); a.lineTo(16 * u, 5 * u); a.lineTo(15 * u, 5 * u);
                    a.lineTo(15 * u, 10 * u); a.lineTo(18 * u, 13 * u); a.lineTo(18 * u, 15 * u); a.lineTo(13 * u, 15 * u);
                    a.lineTo(12 * u, 21.5f * u); a.lineTo(11 * u, 15 * u); a.lineTo(6 * u, 15 * u); a.lineTo(6 * u, 13 * u);
                    a.lineTo(9 * u, 10 * u); a.lineTo(9 * u, 5 * u); a.lineTo(8 * u, 5 * u); a.close();
                    if (name.equals("pin_fill")) { p.setStyle(Paint.Style.FILL); c.drawPath(a, p); p.setStyle(Paint.Style.STROKE); }
                    else c.drawPath(a, p);
                    break;
                }
                case "minus": poly(c, false, s, .22f, .5f, .78f, .5f); break;
                case "close": poly(c, false, s, .27f, .27f, .73f, .73f); poly(c, false, s, .73f, .27f, .27f, .73f); break;
                case "apps":                        // four tiles
                    for (float x : new float[]{.2f, .56f}) for (float y : new float[]{.2f, .56f})
                        c.drawRoundRect(s * x, s * y, s * (x + .24f), s * (y + .24f), s * .06f, s * .06f, p);
                    break;
                case "broom":                       // clear the cache
                    c.drawLine(s * .78f, s * .18f, s * .54f, s * .44f, p);
                    poly(c, true, s, .43f, .37f, .63f, .55f, .5f, .82f, .18f, .62f);
                    c.drawLine(s * .34f, s * .72f, s * .42f, s * .62f, p);
                    break;
                case "edit": {                      // a pencil: arrange the remote
                    poly(c, true, s, .2f, .8f, .25f, .61f, .63f, .23f, .77f, .37f, .39f, .75f);
                    c.drawLine(s * .55f, s * .31f, s * .69f, s * .45f, p);
                    break;
                }
                case "trash":
                    poly(c, false, s, .2f, .28f, .8f, .28f);
                    poly(c, false, s, .4f, .28f, .4f, .17f, .6f, .17f, .6f, .28f);
                    poly(c, false, s, .28f, .28f, .32f, .84f, .68f, .84f, .72f, .28f);
                    break;
                case "download": case "upload": {
                    boolean in = name.equals("download");
                    c.drawLine(m, s * .16f, m, s * .62f, p);
                    if (in) poly(c, false, s, .32f, .45f, .5f, .63f, .68f, .45f);
                    else poly(c, false, s, .32f, .33f, .5f, .15f, .68f, .33f);
                    poly(c, false, s, .2f, .68f, .2f, .83f, .8f, .83f, .8f, .68f);
                    break;
                }
                case "shield": {                    // permissions
                    Path a = new Path();
                    a.moveTo(m, s * .14f);
                    a.lineTo(s * .78f, s * .25f);
                    a.lineTo(s * .78f, s * .48f);
                    a.quadTo(s * .76f, s * .74f, m, s * .87f);
                    a.quadTo(s * .24f, s * .74f, s * .22f, s * .48f);
                    a.lineTo(s * .22f, s * .25f);
                    a.close();
                    c.drawPath(a, p);
                    poly(c, false, s, .38f, .5f, .47f, .59f, .63f, .41f);
                    break;
                }
                case "off":                         // switched off: a barred circle
                    c.drawCircle(m, m, s * .34f, p);
                    c.drawLine(s * .26f, s * .26f, s * .74f, s * .74f, p);
                    break;
                case "key":
                    c.drawCircle(s * .33f, s * .67f, s * .17f, p);
                    c.drawLine(s * .45f, s * .55f, s * .82f, s * .18f, p);
                    poly(c, false, s, .66f, .34f, .78f, .46f);
                    break;
                case "bell": {
                    Path a = new Path();
                    a.moveTo(s * .2f, s * .7f);
                    a.quadTo(s * .3f, s * .6f, s * .3f, s * .44f);
                    a.cubicTo(s * .3f, s * .1f, s * .7f, s * .1f, s * .7f, s * .44f);
                    a.quadTo(s * .7f, s * .6f, s * .8f, s * .7f);
                    a.close();
                    c.drawPath(a, p);
                    c.drawArc(new RectF(s * .41f, s * .7f, s * .59f, s * .88f), 0, 180, false, p);
                    break;
                }
                case "sun":
                    c.drawCircle(m, m, s * .15f, p);
                    for (int i = 0; i < 8; i++) {
                        double a = i * Math.PI / 4;
                        float x = (float) Math.cos(a), y = (float) Math.sin(a);
                        c.drawLine(m + x * s * .33f, m + y * s * .33f, m + x * s * .4f, m + y * s * .4f, p);
                    }
                    break;
                case "bolt": poly(c, true, s, .56f, .12f, .24f, .56f, .46f, .56f, .42f, .88f, .76f, .42f, .53f, .42f); break;
                case "chat":
                    poly(c, true, s, .16f, .2f, .84f, .2f, .84f, .68f, .46f, .68f, .3f, .84f, .3f, .68f, .16f, .68f);
                    break;
                case "buzz":                        // the phone vibrates
                    c.drawRoundRect(new RectF(s * .34f, s * .18f, s * .66f, s * .82f), s * .07f, s * .07f, p);
                    c.drawLine(s * .21f, s * .34f, s * .21f, s * .66f, p);
                    c.drawLine(s * .79f, s * .34f, s * .79f, s * .66f, p);
                    c.drawLine(s * .09f, s * .43f, s * .09f, s * .57f, p);
                    c.drawLine(s * .91f, s * .43f, s * .91f, s * .57f, p);
                    break;
                case "sort":
                    poly(c, false, s, .18f, .3f, .82f, .3f);
                    poly(c, false, s, .3f, .5f, .7f, .5f);
                    poly(c, false, s, .42f, .7f, .58f, .7f);
                    break;
                case "moon": {                      // sleep timer
                    Path a = new Path();
                    a.addCircle(m, m, s * .32f, Path.Direction.CW);
                    Path cut = new Path();
                    cut.addCircle(s * .66f, s * .36f, s * .28f, Path.Direction.CW);
                    a.op(cut, Path.Op.DIFFERENCE);
                    c.drawPath(a, p);
                    break;
                }
                case "help": {                      // a question mark in a circle
                    c.drawCircle(m, m, s * .38f, p);
                    Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
                    tp.setColor(color);
                    tp.setTextSize(s * .5f);
                    tp.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
                    tp.setTextAlign(Paint.Align.CENTER);
                    c.drawText("?", m, m + s * .18f, tp);
                    break;
                }
                case "github": {                    // the GitHub mark: Octicons "mark-github" (MIT)
                    if (githubPath == null) githubPath = androidx.core.graphics.PathParser.createPathFromPathData(GITHUB);
                    c.save();
                    c.scale(s / 24f, s / 24f);
                    p.setStyle(Paint.Style.FILL);
                    c.drawPath(githubPath, p);
                    p.setStyle(Paint.Style.STROKE);
                    c.restore();
                    break;
                }
                case "gear": {                      // settings: Material Icons "settings" (outlined), Apache-2.0
                    if (gearPath == null) gearPath = androidx.core.graphics.PathParser.createPathFromPathData(GEAR);
                    c.save();
                    c.scale(s / 24f, s / 24f);
                    p.setStyle(Paint.Style.FILL);
                    c.drawPath(gearPath, p);
                    p.setStyle(Paint.Style.STROKE);
                    c.restore();
                    break;
                }
            }
            c.restore();
        }

        /** Material Icons "settings", outlined (github.com/google/material-design-icons, Apache License 2.0). */
        private static final String GEAR = "M19.43 12.98c.04-.32.07-.64.07-.98 0-.34-.03-.66-.07-.98l2.11-1.65c.19-.15.24-.42.12-.64l-2-3.46c-.09-.16-.26-.25-.44-.25-.06 0-.12.01-.17.03l-2.49 1c-.52-.4-1.08-.73-1.69-.98l-.38-2.65C14.46 2.18 14.25 2 14 2h-4c-.25 0-.46.18-.49.42l-.38 2.65c-.61.25-1.17.59-1.69.98l-2.49-1c-.06-.02-.12-.03-.18-.03-.17 0-.34.09-.43.25l-2 3.46c-.13.22-.07.49.12.64l2.11 1.65c-.04.32-.07.65-.07.98 0 .33.03.66.07.98l-2.11 1.65c-.19.15-.24.42-.12.64l2 3.46c.09.16.26.25.44.25.06 0 .12-.01.17-.03l2.49-1c.52.4 1.08.73 1.69.98l.38 2.65c.03.24.24.42.49.42h4c.25 0 .46-.18.49-.42l.38-2.65c.61-.25 1.17-.59 1.69-.98l2.49 1c.06.02.12.03.18.03.17 0 .34-.09.43-.25l2-3.46c.12-.22.07-.49-.12-.64l-2.11-1.65zm-1.98-1.71c.04.31.05.52.05.73 0 .21-.02.43-.05.73l-.14 1.13.89.7 1.08.84-.7 1.21-1.27-.51-1.04-.42-.9.68c-.43.32-.84.56-1.25.73l-1.06.43-.16 1.13-.2 1.35h-1.4l-.19-1.35-.16-1.13-1.06-.43c-.43-.18-.83-.41-1.23-.71l-.91-.7-1.06.43-1.27.51-.7-1.21 1.08-.84.89-.7-.14-1.13c-.03-.31-.05-.54-.05-.74s.02-.43.05-.73l.14-1.13-.89-.7-1.08-.84.7-1.21 1.27.51 1.04.42.9-.68c.43-.32.84-.56 1.25-.73l1.06-.43.16-1.13.2-1.35h1.39l.19 1.35.16 1.13 1.06.43c.43.18.83.41 1.23.71l.91.7 1.06-.43 1.27-.51.7 1.21-1.07.85-.89.7.14 1.13zM12 8c-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4-1.79-4-4-4zm0 6c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2z";
        private static Path gearPath;
        /** Octicons "mark-github", 24 px (github.com/primer/octicons, MIT License). */
        private static final String GITHUB = "M12 1C5.923 1 1 5.923 1 12c0 4.867 3.149 8.979 7.521 10.436.55.096.756-.233.756-.522 0-.262-.013-1.128-.013-2.049-2.764.509-3.479-.674-3.699-1.292-.124-.317-.66-1.293-1.127-1.554-.385-.207-.936-.715-.014-.729.866-.014 1.485.797 1.691 1.128.99 1.663 2.571 1.196 3.204.907.096-.715.385-1.196.701-1.471-2.448-.275-5.005-1.224-5.005-5.432 0-1.196.426-2.186 1.128-2.956-.111-.275-.496-1.402.11-2.915 0 0 .921-.288 3.024 1.128a10.193 10.193 0 0 1 2.75-.371c.936 0 1.871.123 2.75.371 2.104-1.43 3.025-1.128 3.025-1.128.605 1.513.221 2.64.111 2.915.701.77 1.127 1.747 1.127 2.956 0 4.222-2.571 5.157-5.019 5.432.399.344.743 1.004.743 2.035 0 1.471-.014 2.654-.014 3.025 0 .289.206.632.756.522C19.851 20.979 23 16.854 23 12c0-6.077-4.922-11-11-11Z";
        private static Path githubPath;
        /** Material Icons "language" (github.com/google/material-design-icons, Apache License 2.0). */
        private static final String LANGUAGE = "M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zm6.93 6h-2.95c-.32-1.25-.78-2.45-1.38-3.56 1.84.63 3.37 1.91 4.33 3.56zM12 4.04c.83 1.2 1.48 2.53 1.91 3.96h-3.82c.43-1.43 1.08-2.76 1.91-3.96zM4.26 14C4.1 13.36 4 12.69 4 12s.1-1.36.26-2h3.38c-.08.66-.14 1.32-.14 2 0 .68.06 1.34.14 2H4.26zm.82 2h2.95c.32 1.25.78 2.45 1.38 3.56-1.84-.63-3.37-1.9-4.33-3.56zm2.95-8H5.08c.96-1.66 2.49-2.93 4.33-3.56C8.81 5.55 8.35 6.75 8.03 8zM12 19.96c-.83-1.2-1.48-2.53-1.91-3.96h3.82c-.43 1.43-1.08 2.76-1.91 3.96zM14.34 14H9.66c-.09-.66-.16-1.32-.16-2 0-.68.07-1.35.16-2h4.68c.09.65.16 1.32.16 2 0 .68-.07 1.34-.16 2zm.25 5.56c.6-1.11 1.06-2.31 1.38-3.56h2.95c-.96 1.65-2.49 2.93-4.33 3.56zM16.36 14c.08-.66.14-1.32.14-2 0-.68-.06-1.34-.14-2h3.38c.16.64.26 1.31.26 2s-.1 1.36-.26 2h-3.38z";
        private static Path langPath;

        private void poly(Canvas c, boolean close, float s, float... pts) {
            Path a = new Path();
            a.moveTo(pts[0] * s, pts[1] * s);
            for (int i = 2; i < pts.length; i += 2) a.lineTo(pts[i] * s, pts[i + 1] * s);
            if (close) a.close();
            c.drawPath(a, p);
        }

        private void fill(Canvas c, float s, float... pts) {
            p.setStyle(Paint.Style.FILL);
            poly(c, true, s, pts);
            p.setStyle(Paint.Style.STROKE);
        }

        @Override public void setAlpha(int a) { p.setAlpha(a); }
        @Override public void setColorFilter(ColorFilter f) { p.setColorFilter(f); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
        @Override public int getIntrinsicWidth() { return 48; }
        @Override public int getIntrinsicHeight() { return 48; }
    }

    // ------------------------------------------------------------ artwork

    final class Artwork extends View {
        private Bitmap bmp;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        String url;

        Artwork() {
            super(ctx);
            setOutlineProvider(new ViewOutlineProvider() {
                @Override public void getOutline(View v, Outline o) { o.setRoundRect(0, 0, v.getWidth(), v.getHeight(), dp(14)); }
            });
            setClipToOutline(true);
        }

        void setBitmap(Bitmap b) { bmp = b; invalidate(); }

        @Override protected void onMeasure(int w, int h) {
            int width = MeasureSpec.getSize(w);
            setMeasuredDimension(width, Math.round(width * 9f / 16f));
        }

        @Override protected void onDraw(Canvas c) {
            int w = getWidth(), h = getHeight();
            paint.setColor(Color.BLACK);   // opaque: the placeholder leaves a translucent colour behind
            if (bmp != null) {
                float sc = Math.max(w / (float) bmp.getWidth(), h / (float) bmp.getHeight());
                Matrix mx = new Matrix();
                mx.setScale(sc, sc);
                mx.postTranslate((w - bmp.getWidth() * sc) / 2, (h - bmp.getHeight() * sc) / 2);
                BitmapShader sh = new BitmapShader(bmp, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
                sh.setLocalMatrix(mx);
                paint.setShader(sh);
                c.drawRect(0, 0, w, h, paint);
                paint.setShader(null);
            } else {
                paint.setShader(new LinearGradient(0, 0, w, h, Color.rgb(46, 59, 82), Color.rgb(74, 51, 82), Shader.TileMode.CLAMP));
                c.drawRect(0, 0, w, h, paint);
                paint.setShader(null);
                paint.setColor(0x5AFFFFFF);
                float cx = w / 2f, cy = h / 2f, s = dp(16);
                Path t = new Path();
                t.moveTo(cx - s * .6f, cy - s);
                t.lineTo(cx - s * .6f, cy + s);
                t.lineTo(cx + s, cy);
                t.close();
                c.drawPath(t, paint);
            }
        }
    }

    // ------------------------------------------------------------ refresh button on artwork

    /** 30dp translucent disc with a white circular arrow; spins while refreshing (motion off: three dots). */
    final class RefreshButton extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private static final int TURN = 600;
        private long t0, least, stop = -1;                  // the first turn's start; not over before; over at (-1: busy)
        private boolean busy;

        RefreshButton(Runnable onTap) {
            super(ctx);
            setClickable(true);
            setContentDescription(L.t("Обновить данные"));
            setOutlineProvider(ViewOutlineProvider.BACKGROUND);
            setBackground(Motion.ripple(ctx, 0x55FFFFFF, null, oval(0xFFFFFFFF)));
            setOnClickListener(v -> { spin(); onTap.run(); });
        }

        void spin() {
            long now = android.os.SystemClock.uptimeMillis();
            least = now + TURN;
            stop = -1;
            if (!busy) { busy = true; t0 = now; }
            invalidate();
        }

        /** Stops after the current turn, never before 600 ms have passed. */
        void done() {
            if (!busy) return;
            long end = Math.max(android.os.SystemClock.uptimeMillis(), least);
            stop = t0 + (end - t0 + TURN - 1) / TURN * TURN;
            invalidate();
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) Motion.of(this).scale(0.88f).ms(90).start();
            else if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL)
                Motion.of(this).scale(1f).ms(160).start();
            return super.onTouchEvent(e);
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), r = w / 2f;
            p.setStyle(Paint.Style.FILL);
            p.setColor(0x73000000);
            c.drawCircle(r, r, r, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(dp(1));
            p.setColor(0x40FFFFFF);
            c.drawCircle(r, r, r - dp(0.5f), p);
            long now = android.os.SystemClock.uptimeMillis();
            if (busy && stop >= 0 && now >= stop) busy = false;
            boolean moving = busy && Motion.on(ctx);
            if (busy) Motion.next(this, moving);
            if (busy && !moving) { Motion.dots(c, p, r, r, w * 0.2f, w * 0.065f, Color.WHITE, now - t0); return; }
            c.save();
            c.rotate(moving ? (now - t0) % TURN * 360f / TURN : 0, r, r);
            float ir = w * 0.24f;
            p.setColor(Color.WHITE);
            p.setStrokeWidth(dp(1.8f));
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
            c.drawArc(new RectF(r - ir, r - ir, r + ir, r + ir), -60, 300, false, p);
            // arrowhead at the arc's end (-60°)
            double a = Math.toRadians(-60);
            float ex = r + (float) (ir * Math.cos(a)), ey = r + (float) (ir * Math.sin(a));
            float h = w * 0.13f;
            Path ar = new Path();
            ar.moveTo(ex - h, ey - h * 0.15f);
            ar.lineTo(ex + h * 0.15f, ey - h * 0.1f);
            ar.lineTo(ex + h * 0.05f, ey + h);
            c.drawPath(ar, p);
            c.restore();
        }
    }

    /** Artwork with the refresh disc in its top-right corner. */
    FrameLayout artFrame(Artwork art, RefreshButton btn) {
        FrameLayout f = new FrameLayout(ctx);
        f.addView(art, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        FrameLayout.LayoutParams bp = new FrameLayout.LayoutParams(dp(30), dp(30), Gravity.TOP | Gravity.END);
        bp.setMargins(0, dp(8), 0, 0);
        bp.setMarginEnd(dp(8));
        btn.setElevation(dp(2));
        f.addView(btn, bp);
        reach(f, btn);
        return f;
    }

    // ------------------------------------------------------------ slim progress + slider

    final class Progress extends View {
        float value;
        Progress() { super(ctx); setLayoutParams(lp(ViewGroup.LayoutParams.MATCH_PARENT, dp(4))); }
        void set(float v) { value = Math.max(0, Math.min(1, v)); invalidate(); }
        @Override protected void onDraw(Canvas c) {
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            float h = getHeight(), w = getWidth(), r = h / 2;
            p.setColor(fgA(0.15f));
            c.drawRoundRect(new RectF(0, 0, w, h), r, r, p);
            p.setColor(accent);
            c.drawRoundRect(new RectF(0, 0, Math.max(h, w * value), h), r, r, p);
        }
    }

    interface OnValue { void onValue(int v, boolean fromUser); }

    /** A thick Material 3 (Expressive) slider, like the Android 15/16 volume panel: a 16 dp track
     *  in a 48 dp touch area, the active part in the accent, the rest tonal with a stop dot at its
     *  end; the thumb is an upright bar with a gap cut into the track on both sides (it narrows
     *  while held) and a bubble over it shows the value while it is dragged. A tick of vibration
     *  every 5 and at the ends; TalkBack and the d-pad move it by 5. */
    final class Slider extends View {
        int value = 50;
        boolean dragging;
        OnValue listener;
        /** The bubble's and TalkBack's text for a value (default: the number itself). */
        java.util.function.IntFunction<String> format;

        private static final int STEP = 5;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();
        private final Path path = new Path();
        private final float[] radii = new float[8];
        private float press;                                // 0 at rest → 1 held: the thumb narrows, the bubble shows
        private Motion.Run anim;
        private final Bubble bubble = new Bubble();
        private boolean bubbleOn;

        Slider() {
            super(ctx);
            ltr(this);                                       // drawn from the left
            setLayoutParams(new LinearLayout.LayoutParams(0, dp(48), 1f));
            tp.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            tp.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 13, ctx.getResources().getDisplayMetrics()));
            tp.setFontFeatureSettings("tnum");
            tp.setTextAlign(Paint.Align.CENTER);
            setFocusable(true);
            setDefaultFocusHighlightEnabled(false);              // its own ring round the thumb instead
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
            state();
        }

        void set(int v) { if (!dragging) { value = v; state(); invalidate(); } }

        /** What it shows is of another TV now: a finger still on it moves nothing until it is put down anew. */
        void drop() {
            pending = false;
            if (!dragging) return;
            dragging = false;
            showBubble(false);
        }

        private String label(int v) { return format != null ? format.apply(v) : String.valueOf(v); }

        private void state() {
            if (android.os.Build.VERSION.SDK_INT >= 30)
                setStateDescription(format != null ? format.apply(value) : value + "%");
        }

        /** Never shorter than the 48 dp touch target, whatever height the row gives it. */
        @Override protected void onMeasure(int ws, int hs) {
            super.onMeasure(ws, hs);
            if (getMeasuredHeight() < dp(48)) setMeasuredDimension(getMeasuredWidth(), dp(48));
        }

        // geometry: the thumb's centre runs from the track's start to its end
        private float half() { return dp(2); }
        private float left() { return getPaddingLeft(); }
        private float right() { return getWidth() - getPaddingRight(); }
        private float xOf(int v) { float h = half(); return left() + h + (right() - left() - 2 * h) * v / 100f; }
        private int valueAt(float x) {
            float h = half(), w = right() - left() - 2 * h;
            return Math.round(Math.max(0, Math.min(1, (x - left() - h) / w)) * 100);
        }

        private void seg(Canvas c, float a, float b, float cy, float th, boolean roundLeft, boolean roundRight) {
            if (b - a < dp(1)) return;
            float full = Math.min(th / 2, (b - a) / 2), inner = Math.min(dp(2), (b - a) / 2);
            float rl = roundLeft ? full : inner, rr = roundRight ? full : inner;
            radii[0] = radii[1] = radii[6] = radii[7] = rl;   // top-left, bottom-left
            radii[2] = radii[3] = radii[4] = radii[5] = rr;   // top-right, bottom-right
            r.set(a, cy - th / 2, b, cy + th / 2);
            path.reset();
            path.addRoundRect(r, radii, Path.Direction.CW);
            c.drawPath(path, p);
        }

        @Override protected void onDraw(Canvas c) {
            float cy = getHeight() / 2f, th = dp(16), gap = dp(6), h = half();
            float x = xOf(value), L = left(), R = right();
            float barH = Math.min(dp(44), getHeight() - dp(4));
            int alpha = isEnabled() ? 255 : 97;
            p.setStyle(Paint.Style.FILL);
            p.setColor(accent);
            p.setAlpha(alpha);
            seg(c, L, x - h - gap, cy, th, true, false);                    // active
            p.setColor(tonal);
            p.setAlpha(alpha);
            float ia = x + h + gap;
            seg(c, ia, R, cy, th, false, true);                             // inactive
            if (R - ia > th) {                                              // the stop dot at the end
                p.setColor(accent);
                p.setAlpha(alpha);
                c.drawCircle(R - th / 2, cy, dp(2), p);
            }
            float bw = dp(4) - dp(1.5f) * press;                           // the thumb: narrower while held
            p.setColor(accent);
            p.setAlpha(alpha);
            r.set(x - bw / 2, cy - barH / 2, x + bw / 2, cy + barH / 2);
            c.drawRoundRect(r, bw / 2, bw / 2, p);
            if (isFocused()) {                                              // d-pad focus: a ring round the thumb
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(dp(2));
                p.setColor(fg);
                r.set(x - bw / 2 - dp(4), cy - barH / 2 - dp(2), x + bw / 2 + dp(4), cy + barH / 2 + dp(2));
                c.drawRoundRect(r, dp(5), dp(5), p);
                p.setStyle(Paint.Style.FILL);
            }
            if (bubbleOn) placeBubble();
        }

        // ---- the value bubble: drawn in the window's overlay, so no parent clips it

        private final class Bubble extends Drawable {
            final RectF b = new RectF();
            float ax, ay;                                   // the thumb's top centre, in the root's coordinates
            @Override public void draw(Canvas c) {
                if (press <= 0.01f) return;
                String s = label(value);
                float w = Math.max(dp(40), tp.measureText(s) + dp(20)), hh = dp(30);
                float rw = getRootView().getWidth();
                float cx = Math.max(w / 2 + dp(4), Math.min(rw - w / 2 - dp(4), ax));
                float lift = dp(6) * press;
                b.set(cx - w / 2, ay - dp(6) - hh + (dp(6) - lift), cx + w / 2, ay - dp(6) + (dp(6) - lift));
                int a = Math.round(255 * press);
                bp.setColor(dark ? 0xFFE6E1E5 : 0xFF313033);
                bp.setAlpha(a);
                c.drawRoundRect(b, hh / 2, hh / 2, bp);
                tp.setColor(dark ? 0xFF313033 : 0xFFF4EFF4);
                tp.setAlpha(a);
                c.drawText(s, b.centerX(), b.centerY() - (tp.descent() + tp.ascent()) / 2, tp);
            }
            final Paint bp = new Paint(Paint.ANTI_ALIAS_FLAG);
            @Override public void setAlpha(int a) { }
            @Override public void setColorFilter(ColorFilter f) { }
            @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
        }

        private final int[] loc = new int[2], rootLoc = new int[2];

        private void placeBubble() {
            View root = getRootView();
            getLocationInWindow(loc);
            root.getLocationInWindow(rootLoc);
            float barH = Math.min(dp(44), getHeight() - dp(4));
            bubble.ax = loc[0] - rootLoc[0] + xOf(value);
            bubble.ay = loc[1] - rootLoc[1] + getHeight() / 2f - barH / 2;
            bubble.setBounds(0, 0, root.getWidth(), root.getHeight());
            bubble.invalidateSelf();
        }

        private void showBubble(boolean on) {
            if (on && !bubbleOn && isAttachedToWindow()) {
                getRootView().getOverlay().add(bubble);
                bubbleOn = true;
                placeBubble();
            }
            animatePress(on ? 1 : 0);
        }

        private void hideBubbleNow() {
            if (bubbleOn) { getRootView().getOverlay().remove(bubble); bubbleOn = false; }
        }

        private void animatePress(float to) {
            if (anim != null) anim.cancel();
            final float from = press;
            anim = Motion.run(ctx, 100, null, f -> {
                press = from + (to - from) * f;
                invalidate();
                if (bubbleOn) placeBubble();
                if (press <= 0f && to == 0) hideBubbleNow();
            });
        }

        @Override protected void onDetachedFromWindow() {
            if (anim != null) anim.cancel();
            press = 0;
            hideBubbleNow();
            super.onDetachedFromWindow();
        }

        @Override protected void onFocusChanged(boolean f, int dir, android.graphics.Rect prev) {
            super.onFocusChanged(f, dir, prev);
            invalidate();
        }

        // ---- touch

        private float downX, downY;
        private boolean pending;                           // touched; not yet clear: a drag, a scroll or a tap

        /** As the system SeekBar in a scrolling page: the touch itself takes nothing. A finger that
         *  goes sideways first drags the slider; one that goes up or down scrolls the page (the
         *  page takes the touch over). A tap moves the value one step (5) toward the finger, never
         *  more (a stray tap must not blast the volume); on the thumb itself it does nothing. Inside
         *  a row that scrolls sideways the slider takes the touch at once, as before (both would move). */
        @Override public boolean onTouchEvent(MotionEvent e) {
            if (!isEnabled()) return false;
            int v = valueAt(e.getX());
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    downX = e.getX();
                    downY = e.getY();
                    pending = !inSidewaysScroll();
                    if (!pending) {
                        dragging = true;
                        getParent().requestDisallowInterceptTouchEvent(true);
                        showBubble(true);
                        apply(v);
                    }
                    return true;
                case MotionEvent.ACTION_MOVE:
                    if (pending) {
                        int slop = android.view.ViewConfiguration.get(getContext()).getScaledTouchSlop();
                        float dx = Math.abs(e.getX() - downX), dy = Math.abs(e.getY() - downY);
                        if (dx < slop && dy < slop) return true;
                        pending = false;
                        if (dy > dx) return true;                // up or down: the page takes it (CANCEL follows)
                        dragging = true;
                        getParent().requestDisallowInterceptTouchEvent(true);
                        showBubble(true);
                    }
                    if (dragging) apply(v);
                    return true;
                case MotionEvent.ACTION_UP:
                    // a flick so quick that no move was told: sideways it is a drag, as above, not a tap
                    float fx = Math.abs(e.getX() - downX), fy = Math.abs(e.getY() - downY);
                    if (pending && fx >= android.view.ViewConfiguration.get(getContext()).getScaledTouchSlop()) {
                        if (fx >= fy) apply(v);
                    } else if (pending && Math.abs(e.getX() - xOf(value)) > dp(24))   // a tap away from the thumb: one step
                        apply(stepped(e.getX() > xOf(value) ? 1 : -1));
                    else if (dragging) apply(v);                      // where the finger left: a quick one tells no move there
                    // fallthrough
                case MotionEvent.ACTION_CANCEL:
                    pending = false;
                    if (dragging) showBubble(false);
                    dragging = false;
                    getParent().requestDisallowInterceptTouchEvent(false);
                    return true;
            }
            return false;
        }

        /** The next multiple of 5 up or down (37 → 40 or 35). */
        private int stepped(int dir) {
            int n = dir > 0 ? (value / STEP + 1) * STEP : ((value + STEP - 1) / STEP - 1) * STEP;
            return Math.max(0, Math.min(100, n));
        }

        private void apply(int v) {
            if (v == value) return;
            int old = value;
            value = v;
            if (v / STEP != old / STEP || v == 0 || v == 100) {      // a tick per step of 5 and at the ends
                setHapticFeedbackEnabled(haptics);
                performHapticFeedback(android.view.HapticFeedbackConstants.CLOCK_TICK);
            }
            state();
            invalidate();
            if (listener != null) listener.onValue(v, true);
        }

        private boolean inSidewaysScroll() {
            for (android.view.ViewParent p = getParent(); p != null; p = p.getParent())
                if (p instanceof android.widget.HorizontalScrollView) return true;
            return false;
        }

        // ---- the d-pad and TalkBack: steps of 5

        @Override public boolean onKeyDown(int code, android.view.KeyEvent e) {
            if (isEnabled() && (code == android.view.KeyEvent.KEYCODE_DPAD_LEFT || code == android.view.KeyEvent.KEYCODE_DPAD_RIGHT)) {
                boolean up = (code == android.view.KeyEvent.KEYCODE_DPAD_RIGHT) != (getLayoutDirection() == LAYOUT_DIRECTION_RTL);
                int n = stepped(up ? 1 : -1);
                if (n != value) apply(n);
                return true;
            }
            return super.onKeyDown(code, e);
        }

        @Override public void onInitializeAccessibilityNodeInfo(android.view.accessibility.AccessibilityNodeInfo info) {
            super.onInitializeAccessibilityNodeInfo(info);
            info.setClassName("android.widget.SeekBar");
            info.setRangeInfo(android.view.accessibility.AccessibilityNodeInfo.RangeInfo.obtain(
                    android.view.accessibility.AccessibilityNodeInfo.RangeInfo.RANGE_TYPE_INT, 0, 100, value));
            if (!isEnabled()) return;
            if (value > 0) info.addAction(android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_BACKWARD);
            if (value < 100) info.addAction(android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_FORWARD);
            info.addAction(android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction.ACTION_SET_PROGRESS);
        }

        @Override public boolean performAccessibilityAction(int action, android.os.Bundle args) {
            if (super.performAccessibilityAction(action, args)) return true;
            if (!isEnabled()) return false;
            if (action == android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                    || action == android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD) {
                int n = stepped(action == android.view.accessibility.AccessibilityNodeInfo.ACTION_SCROLL_FORWARD ? 1 : -1);
                if (n == value) return false;
                apply(n);
                return true;
            }
            if (action == android.R.id.accessibilityActionSetProgress && args != null) {
                float f = args.getFloat(android.view.accessibility.AccessibilityNodeInfo.ACTION_ARGUMENT_PROGRESS_VALUE, value);
                apply(Math.max(0, Math.min(100, Math.round(f))));
                return true;
            }
            return false;
        }
    }

    // ------------------------------------------------------------ touchpad (swipe → d-pad, tap → OK)

    interface OnPad { void key(int code); }

    /** Touchpad speed, 0.5–2: finger travel per arrow step is divided by it. */
    static volatile float padSens = 1f;

    final class Touchpad extends View {
        private final GestureDetector gd;
        private float accX, accY;
        private long lastEmit;
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private float rippleX = -1, rippleY, rippleR;
        private boolean spot;

        Touchpad(OnPad pad) {
            super(ctx);
            setLayoutParams(margins(lp(ViewGroup.LayoutParams.MATCH_PARENT, dp(210)), 12, 4, 12, 4));
            setBackground(round(fgA(dark ? 0.08f : 0.045f), 18));
            gd = new GestureDetector(ctx, new GestureDetector.SimpleOnGestureListener() {
                @Override public boolean onDown(MotionEvent e) { accX = accY = 0; return true; }
                @Override public boolean onSingleTapUp(MotionEvent e) { flash(e); pad.key(Atv.OK); return true; }
                @Override public void onLongPress(MotionEvent e) { flash(e); pad.key(Atv.BACK); performHapticFeedback(0); }
                @Override public boolean onScroll(MotionEvent a, MotionEvent b, float dx, float dy) {
                    accX -= dx; accY -= dy;
                    float step = dp(42) / padSens;
                    long now = System.currentTimeMillis();
                    if (Math.abs(accX) > Math.abs(accY)) accY = 0; else accX = 0;
                    if (Math.max(Math.abs(accX), Math.abs(accY)) >= step && now - lastEmit > 70) {
                        if (Math.abs(accX) > Math.abs(accY)) { pad.key(accX > 0 ? Atv.RIGHT : Atv.LEFT); accX -= Math.signum(accX) * step; }
                        else { pad.key(accY > 0 ? Atv.DOWN : Atv.UP); accY -= Math.signum(accY) * step; }
                        lastEmit = now;
                        performHapticFeedback(1 /* VIRTUAL_KEY */);
                    }
                    return true;
                }
            });
        }

        private void flash(MotionEvent e) {
            rippleX = e.getX(); rippleY = e.getY(); rippleR = dp(10);
            postInvalidateOnAnimation();
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            getParent().requestDisallowInterceptTouchEvent(e.getActionMasked() != MotionEvent.ACTION_UP);
            return gd.onTouchEvent(e) || super.onTouchEvent(e);
        }

        @Override protected void onDraw(Canvas c) {
            p.setColor(mute);
            p.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 13, ctx.getResources().getDisplayMetrics()));
            p.setTextAlign(Paint.Align.CENTER);
            c.drawText(L.t("Свайп — стрелки · касание — OK"), getWidth() / 2f, getHeight() / 2f, p);
            p.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 11, ctx.getResources().getDisplayMetrics()));
            p.setColor(fgA(0.5f));
            c.drawText(L.t("долгое нажатие — назад"), getWidth() / 2f, getHeight() / 2f + dp(18), p);
            if (rippleX >= 0) {
                p.setColor(accA(Math.max(0, 0.35f - rippleR / dp(160))));
                if (Motion.on(ctx)) {
                    c.drawCircle(rippleX, rippleY, rippleR, p);
                    rippleR += dp(6);
                    if (rippleR >= dp(60)) rippleX = -1;
                    postInvalidateOnAnimation();
                } else {                                        // a spot that is there, then gone
                    c.drawCircle(rippleX, rippleY, dp(28), p);
                    if (!spot) { spot = true; postDelayed(() -> { spot = false; rippleX = -1; invalidate(); }, 150); }
                }
            }
        }
    }

    // ------------------------------------------------------------ segmented control

    /** A settings row: an icon, its name, and a control at the end (a switch, a compact segmented). */
    LinearLayout iconRow(String glyph, String title, View control) {
        LinearLayout r = row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(12), dp(10), dp(12), dp(10));
        r.addView(icon(glyph, onSurfVar, 20), lp(dp(22), dp(22)));
        TextView t = text(title, 16, fg, false);
        t.setPaddingRelative(dp(14), 0, dp(10), 0);
        t.setMaxLines(5);
        t.setEllipsize(TextUtils.TruncateAt.END);
        r.addView(t, lpW(1));
        // a narrow phone or large text (the Settings column: screen − 28 dp page − 12 card − 24 row − 22 icon):
        // the control goes under the name at full width instead of squeezing the name letter by letter
        int sw = Math.min(ctx.getResources().getConfiguration().screenWidthDp, 480);
        int room = dp(sw - 28 - 12 - 24 - 22);
        int any = View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED);
        t.measure(any, any);
        control.measure(any, any);
        if (t.getMeasuredWidth() + control.getMeasuredWidth() <= room) {
            r.addView(control, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            return r;
        }
        r.setPadding(dp(12), dp(10), dp(12), dp(6));
        if (control instanceof LinearLayout)                     // a segmented control: equal segments across
            for (int i = 0; i < ((LinearLayout) control).getChildCount(); i++)
                ((LinearLayout) control).getChildAt(i).setLayoutParams(lpW(1));
        LinearLayout box = col();
        box.addView(r);
        box.addView(control, margins(lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT), 12, 0, 12, 10));
        return box;
    }

    /** The segmented control sized to its words (for the end of a row). */
    LinearLayout segmentedCompact(String[] items, int selected, java.util.function.IntConsumer on) {
        LinearLayout box = segmented(items, selected, on);
        for (int i = 0; i < box.getChildCount(); i++) {
            View v = box.getChildAt(i);
            v.setLayoutParams(lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            v.setPadding(dp(12), dp(6), dp(12), dp(6));
        }
        return box;
    }

    /** The segmented control's row at a set width. Equal segments while every word fits in its share;
     *  on a narrow screen or at a large font each segment is as wide as its words need, the padding
     *  gets tighter, then the text smaller (to 80 %) — a word is not cut in two ("Кноп-ки"). */
    private final class Segments extends LinearLayout {
        private float basePx;

        Segments() { super(ctx); setOrientation(HORIZONTAL); setGravity(Gravity.CENTER_VERTICAL); }

        @Override protected void onMeasure(int w, int h) {
            int n = getChildCount();
            if (MeasureSpec.getMode(w) == MeasureSpec.EXACTLY && n > 0) {
                int room = MeasureSpec.getSize(w) - getPaddingLeft() - getPaddingRight();
                float[] need = new float[n];
                float sum = 0, widest = 0;
                Typeface medium = Typeface.create("sans-serif-medium", Typeface.NORMAL);
                for (int i = 0; i < n; i++) {
                    TextView t = (TextView) getChildAt(i);
                    Typeface own = t.getTypeface();
                    t.getPaint().setTypeface(medium);                    // the chosen segment is drawn in medium, mostly the wider of the two
                    float word = widestWord(t);
                    t.getPaint().setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));      // on a coarse screen letters are rounded to whole pixels
                    word = Math.max(word, widestWord(t));
                    t.getPaint().setTypeface(own);
                    need[i] = (float) Math.ceil(word * basePx / t.getTextSize() * 1.02f) + 1;
                    sum += need[i];
                    widest = Math.max(widest, need[i]);
                }
                int pad = dp(14);
                float scale = 1;
                boolean equal = widest + 2 * pad <= room / n, under = false;
                if (!equal) {
                    pad = (int) Math.max(dp(4), Math.min(dp(14), (room - sum) / (2f * n)));
                    if (sum + 2 * n * pad > room) {
                        scale = (room - 2f * n * pad) / sum;
                        float least = Math.min(FIT_MIN, dp(FIT_LEAST) / basePx);
                        under = scale < least;                          // words would be cut in two: one under another
                        if (under) { scale = 1; equal = false; pad = dp(14); }
                    }
                }
                setOrientation(under ? VERTICAL : HORIZONTAL);
                int spare = equal ? 0 : (int) Math.max(0, (room - sum * scale - 2 * n * pad) / n);
                for (int i = 0; i < n; i++) {
                    TextView t = (TextView) getChildAt(i);
                    if (t.getPaddingLeft() != pad) t.setPadding(pad, t.getPaddingTop(), pad, t.getPaddingBottom());
                    if (Math.abs(t.getTextSize() - basePx * scale) >= 1f) t.setTextSize(TypedValue.COMPLEX_UNIT_PX, basePx * scale);
                    LayoutParams p = (LayoutParams) t.getLayoutParams();
                    p.width = under ? LayoutParams.MATCH_PARENT : equal ? 0 : (int) (need[i] * scale) + 2 * pad + spare;
                    p.weight = equal ? 1 : 0;
                }
            }
            super.onMeasure(w, h);
        }
    }

    LinearLayout segmented(String[] items, int selected, java.util.function.IntConsumer on) {
        Segments box = new Segments();
        box.setBackground(round(surfVar, dimDp(R.dimen.row_radius)));
        box.setPadding(dp(2), dp(2), dp(2), dp(2));
        TextView[] tv = new TextView[items.length];
        for (int i = 0; i < items.length; i++) {
            final int idx = i;
            TextView t = text(items[i], 13, fg, false);
            t.setGravity(Gravity.CENTER);
            t.setPadding(dp(14), dp(6), dp(14), dp(6));
            tv[i] = t;
            box.basePx = t.getTextSize();
            t.setOnClickListener(v -> {
                for (int j = 0; j < tv.length; j++) styleSeg(tv[j], j == idx);
                on.accept(idx);
            });
            t.setFocusable(true);
            t.setClickable(true);
            box.addView(t, lpW(1));
        }
        for (int j = 0; j < tv.length; j++) styleSeg(tv[j], j == selected);
        Reach.row(box, dim(R.dimen.tap));
        return box;
    }

    private void styleSeg(TextView t, boolean on) {
        t.setBackground(on ? rippleRound(primC, dimDp(R.dimen.chip_radius)) : rippleRound(0, dimDp(R.dimen.chip_radius)));   // M3: the chosen segment in the primary container
        t.setTextColor(on ? onPrimC : onSurfVar);
        t.setElevation(0);
        t.setSelected(on);                                           // TalkBack: "selected"
        t.setTypeface(Typeface.create(on ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
    }

    /** Room for two columns side by side: a tablet held sideways, a large one held upright, a desktop
     *  window. A phone never, however it is held. */
    static boolean wide(Context c) {
        Configuration f = c.getResources().getConfiguration();
        return f.screenWidthDp >= 840 && f.smallestScreenWidthDp >= 600;
    }

    /** Tablets and landscape: a centred column no wider than `maxDp`; the full width again when there is less. */
    void column(View v, int maxDp) {
        v.addOnLayoutChangeListener((x, l, t, r, b, ol, ot, or, ob) -> {
            int max = dp(maxDp), room = ((View) x.getParent()).getWidth();
            int want = room > max ? max : ViewGroup.LayoutParams.MATCH_PARENT;
            if (x.getLayoutParams().width == want) return;
            x.getLayoutParams().width = want;
            x.post(x::requestLayout);
        });
    }
}
