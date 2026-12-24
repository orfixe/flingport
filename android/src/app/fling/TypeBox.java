// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The field for typing on the TV: it names the TV that gets the letters and what the TV can't take.
 *  At rest its hint says so; while one types, a small line in it does, so the name stays with text there. */
final class TypeBox extends LinearLayout {
    static final int ANY = 0, LATIN = 1, NONE = 2;

    final EditText edit;
    private final TextView label, note;
    private final int ink;
    private String says = "";
    private int kind = -1;
    private boolean secret;

    TypeBox(Ui ui, int face, int ink) {
        super(ui.ctx);
        this.ink = ink;
        setOrientation(VERTICAL);
        GradientDrawable bg = ui.round(face, 12);
        bg.setCornerRadius(ui.dim(R.dimen.field_radius));
        setBackground(bg);
        label = ui.text("", 12, Ui.alpha(ink, 0.72f), false);
        label.setMaxLines(2);
        label.setEllipsize(TextUtils.TruncateAt.END);
        // LIVE stands from the left as a whole; this box reads as the app's language does
        boolean rtl = TextUtils.getLayoutDirectionFromLocale(java.util.Locale.forLanguageTag(L.resolve(L.lang(ui.ctx)).replace('_', '-'))) == LAYOUT_DIRECTION_RTL;
        label.setGravity(rtl ? Gravity.RIGHT : Gravity.LEFT);
        label.setPadding(ui.dp(12), ui.dp(6), ui.dp(12), 0);
        label.setVisibility(GONE);
        label.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);     // the field itself says it
        addView(label, Ui.lp(-1, -2));
        edit = ui.field("", false);
        edit.setGravity((rtl ? Gravity.RIGHT : Gravity.LEFT) | Gravity.CENTER_VERTICAL);
        edit.setBackground(null);
        edit.setTextColor(ink);
        edit.setHintTextColor(Ui.alpha(ink, 0.62f));
        edit.setSaveEnabled(false);                                  // what is typed is the TV's, not kept on the phone
        edit.setImportantForAutofill(IMPORTANT_FOR_AUTOFILL_NO);
        edit.setAccessibilityDelegate(new AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View v, AccessibilityNodeInfo n) {
                super.onInitializeAccessibilityNodeInfo(v, n);
                n.setHintText(says);
            }
        });
        addView(edit, Ui.lp(-1, -2));
        note = ui.text("", 13, ink, false);
        note.setGravity(rtl ? Gravity.RIGHT : Gravity.LEFT);
        note.setPadding(ui.dp(12), 0, ui.dp(12), ui.dp(9));
        note.setVisibility(GONE);
        note.setAccessibilityLiveRegion(ACCESSIBILITY_LIVE_REGION_POLITE);
        addView(note, Ui.lp(-1, -2));
        edit.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (r - l != or - ol) edit.post(this::hint); });
        options();
    }

    /** kind: ANY text, LATIN only, NONE. False: nothing changed. */
    boolean target(int kind, String tv) {
        String s = kind == NONE ? L.t("Этот ТВ не принимает текст")
                : tv == null || tv.isEmpty() ? L.t("Введите текст")
                : L.t(kind == LATIN ? "Только латиница:" : "Печать на ТВ:") + " " + tv;
        if (kind == this.kind && s.equals(says)) return false;
        this.kind = kind;
        says = s;
        label.setText(s);
        edit.setEnabled(kind != NONE);
        hint();
        return true;
    }

    /** Someone types: the small line above the letters. */
    void typing(boolean on) {
        label.setVisibility(on ? VISIBLE : GONE);
        hint();
    }

    /** Under the letters: what Enter will do there, or why they wait. Null: nothing to say. */
    void note(String s) {
        if (s != null && !s.contentEquals(note.getText())) note.setText(s);
        note.setVisibility(s != null ? VISIBLE : GONE);
        if (s != null && edit.hasFocus()) whole();
    }

    /** Over the keyboard with its lines, too: a list brings only the letters into view by itself. */
    void whole() { post(() -> requestRectangleOnScreen(new android.graphics.Rect(0, 0, getWidth(), getHeight()), false)); }

    /** Whole words in the room there is; the name's end goes first. */
    private void hint() {
        String s = says;
        if (label.getVisibility() == VISIBLE) s = L.t("Введите текст");
        else {
            int room = edit.getWidth() - edit.getPaddingLeft() - edit.getPaddingRight();
            if (room > 0) s = TextUtils.ellipsize(s, edit.getPaint(), room, TextUtils.TruncateAt.END).toString();
        }
        if (!s.contentEquals(edit.getHint() == null ? "" : edit.getHint())) edit.setHint(s);
    }

    /** The TV's field is a password: dots here too, and the keyboard learns nothing of it. */
    void secret(boolean on) {
        if (on == secret) return;
        secret = on;
        options();
    }

    /** No suggestions: LIVE sends letters as keys, a word rewritten by the keyboard is many Dels. */
    void plain() { plain = true; options(); }
    private boolean plain;

    private void options() {
        int at = edit.getSelectionEnd();
        edit.setInputType(InputType.TYPE_CLASS_TEXT | (secret ? InputType.TYPE_TEXT_VARIATION_PASSWORD : 0)
                | (plain ? InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS : 0));
        edit.setTypeface(android.graphics.Typeface.DEFAULT);         // a password's would be monospace
        edit.setTextColor(ink);
        edit.setImeOptions(EditorInfo.IME_ACTION_GO | EditorInfo.IME_FLAG_NO_EXTRACT_UI | EditorInfo.IME_FLAG_NO_FULLSCREEN
                | (secret ? EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING : 0));
        edit.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        if (at >= 0 && at <= edit.length()) edit.setSelection(at);
    }

    /** While text may stand in the field: the list of recent apps gets no picture of it (`on`), and
     *  no screenshot either when it is a password (`password`). */
    static void cover(android.app.Activity a, boolean on, boolean password) {
        boolean old = android.os.Build.VERSION.SDK_INT < 33;
        if (!old) a.setRecentsScreenshotEnabled(!on);
        int f = android.view.WindowManager.LayoutParams.FLAG_SECURE;
        a.getWindow().setFlags(password || on && old ? f : 0, f);
    }
}
