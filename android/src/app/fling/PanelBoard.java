// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;

import androidx.core.view.ViewCompat;
import androidx.core.view.accessibility.AccessibilityNodeInfoCompat;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.IntConsumer;
import java.util.function.IntFunction;

/** The remote as a picture to arrange (Settings → "Вид панели" and the pencil on the main screen): each
 *  block is drawn as it looks, is dragged to its place by its dots or by holding it, and leaves with its
 *  minus. The main screen also gives what is inside two of them, the app tiles and the person's own keys:
 *  a tap on such a block opens it in its place. */
final class PanelBoard extends LinearLayout {
    private final Ui ui;
    private final RemoteLayout lay;
    private final Consumer<String> changed;                           // the block it was about; the page is drawn anew
    private final List<Strip> strips = new ArrayList<>();             // from top to bottom, as they stand now
    private Strip drag;
    private float grab, lastY;                                        // where in the strip the finger holds it; its last place on the screen
    private boolean settling;
    private final Map<String, View> inside;                           // block → its real views, to change them here
    private final String open;                                        // the one of them that is open, or null
    private final Consumer<String> toggled;

    PanelBoard(Activity a, Ui ui, RemoteLayout lay, Consumer<String> changed) { this(a, ui, lay, changed, new HashMap<>(), null, null); }

    PanelBoard(Activity a, Ui ui, RemoteLayout lay, Consumer<String> changed, Map<String, View> inside, String open, Consumer<String> toggled) {
        super(a);
        this.inside = inside;
        this.open = open;
        this.toggled = toggled;
        this.ui = ui;
        this.lay = lay;
        this.changed = changed;
        setOrientation(VERTICAL);
        setClipChildren(false);
        for (String id : lay.visible()) {
            Strip s = new Strip(a, id);
            strips.add(s);
            addView(s, ui.margins(Ui.lp(-1, -2), 0, 3, 0, 3));
        }
    }

    /** TalkBack's focus back on this block after the page was drawn anew. */
    void focus(String id) {
        for (Strip s : strips) if (s.id.equals(id)) {
            s.post(() -> s.performAccessibilityAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
        }
    }

    private final class Strip extends LinearLayout {
        final String id;
        private boolean down;

        Strip(Activity a, String id) {
            super(a);
            this.id = id;
            String name = MainActivity.blockName(id);
            final View real = inside.get(id);
            final boolean opened = real != null && id.equals(open);
            setOrientation(VERTICAL);
            LinearLayout line = ui.row();
            line.setMinimumHeight(ui.dp(48));
            addView(line, Ui.lp(-1, -2));
            setBackground(ui.round(ui.surfVar, 14));
            setFocusable(true);
            setContentDescription(name);

            FrameLayout grip = new FrameLayout(a);
            grip.addView(ui.icon("grip", ui.onSurfVar, 18), new FrameLayout.LayoutParams(ui.dp(18), ui.dp(18), Gravity.CENTER));
            grip.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);    // the actions below do the same
            grip.setOnTouchListener((v, e) -> {
                if (e.getActionMasked() == MotionEvent.ACTION_DOWN) return start(this, e.getRawY());
                return follow(this, e);
            });
            line.addView(grip, Ui.lp(ui.dp(48), -1));

            LinearLayout mid = ui.col();
            mid.setPadding(0, ui.dp(7), 0, ui.dp(9));
            Ui.Fit t = ui.new Fit(name, 12, ui.onSurfVar, false, 3);
            t.setGravity(Gravity.CENTER);
            t.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
            if (real == null) mid.addView(t, Ui.lp(-1, -2));
            else {                                                    // its name with an arrow: there is something inside
                LinearLayout head = ui.row();
                head.setGravity(Gravity.CENTER);
                head.addView(t, Ui.lp(-2, -2));
                head.addView(ui.icon(opened ? "up" : "down", ui.onSurfVar, 14), ui.margins(Ui.lp(ui.dp(14), ui.dp(14)), 6, 0, 0, 0));
                mid.addView(head, Ui.lp(-1, -2));
            }
            if (!opened) mid.addView(new Picture(a), ui.margins(Ui.lp(-1, ui.dp(height(lay, id))), 0, 6, 0, 0));
            line.addView(mid, Ui.lpW(1));

            FrameLayout off = new FrameLayout(a);
            android.widget.ImageView minus = ui.icon("minus", ui.fg, 24);
            minus.setPadding(ui.dp(5), ui.dp(5), ui.dp(5), ui.dp(5));
            minus.setBackground(ui.oval(ui.fgA(0.12f)));
            off.addView(minus, new FrameLayout.LayoutParams(ui.dp(24), ui.dp(24), Gravity.CENTER));
            off.setBackground(ui.rippleRound(0, 14));
            off.setContentDescription(L.f("Убрать %s", name));
            off.setFocusable(true);
            off.setOnClickListener(v -> {
                if (drag != null || settling) return;
                lay.setHidden(id, true);
                changed.accept(id);
            });
            line.addView(off, Ui.lp(ui.dp(48), -1));
            if (real != null) {
                if (real.getParent() != null) ((ViewGroup) real.getParent()).removeView(real);
                if (opened) addView(real, Ui.lp(-1, -2));
                setOnClickListener(v -> { if (drag == null && !settling) toggled.accept(id); });
                ViewCompat.replaceAccessibilityAction(this, opened ? AccessibilityNodeInfoCompat.AccessibilityActionCompat.ACTION_COLLAPSE
                        : AccessibilityNodeInfoCompat.AccessibilityActionCompat.ACTION_EXPAND, null, (v, x) -> performClick());
            }

            setOnTouchListener((v, e) -> {
                if (e.getActionMasked() == MotionEvent.ACTION_DOWN) { down = true; lastY = e.getRawY(); }
                else if (drag == this) return follow(this, e);
                else if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL) down = false;
                else lastY = e.getRawY();
                return false;
            });
            setOnLongClickListener(v -> down && start(this, lastY));
            // dragging needs sight and a steady finger: TalkBack gets the same as actions, a keyboard Ctrl with the arrows
            ViewCompat.addAccessibilityAction(this, L.t("Выше"), (v, x) -> step(this, -1));
            ViewCompat.addAccessibilityAction(this, L.t("Ниже"), (v, x) -> step(this, 1));
            setOnKeyListener((v, code, e) -> e.isCtrlPressed() && (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN)
                    && (e.getAction() != KeyEvent.ACTION_DOWN || step(this, code == KeyEvent.KEYCODE_DPAD_UP ? -1 : 1)));
        }

        private final class Picture extends View {
            Picture(Activity a) { super(a); }

            @Override protected void onDraw(Canvas c) {
                float w = Math.min(getWidth(), ui.dp(230));
                float x = (getWidth() - w) / 2;
                sketch(c, ui, lay, id, new RectF(x, 0, x + w, getHeight()), ui.dp(1));
            }
        }
    }

    // ------------------------------------------------------------ moving

    /** Where a block may stand: the link card first or last, the others between. */
    private int allowed(Strip s, int to) {
        int n = strips.size(), link = -1;
        for (int i = 0; i < n; i++) if (strips.get(i).id.equals("link")) link = i;
        if (s.id.equals("link")) return to * 2 < n - 1 ? 0 : n - 1;
        int lo = link == 0 ? 1 : 0, hi = link == n - 1 && n > 1 ? n - 2 : n - 1;
        return Math.max(lo, Math.min(hi, to));
    }

    private boolean step(Strip s, int dir) {
        if (drag != null || settling) return false;
        int at = strips.indexOf(s);
        int to = s.id.equals("link") ? (dir < 0 ? 0 : strips.size() - 1) : allowed(s, at + dir);
        if (to == at) return false;
        strips.remove(at);
        strips.add(to, s);
        save(s);
        return true;
    }

    private void save(Strip s) {
        List<String> now = new ArrayList<>();
        for (Strip x : strips) now.add(x.id);
        lay.arrange(now);
        changed.accept(s.id);
    }

    private boolean start(Strip s, float rawY) {
        if (drag != null || settling) return false;
        drag = s;
        int[] at = new int[2];
        s.getLocationOnScreen(at);
        grab = rawY - at[1];
        lastY = rawY;
        getParent().requestDisallowInterceptTouchEvent(true);
        s.setTranslationZ(ui.dp(8));
        android.graphics.drawable.GradientDrawable held = ui.round(ui.surfVar, 14);   // not ui.tonal: the keys drawn on it are that
        held.setStroke(ui.dp(2), ui.accent);
        s.setBackground(held);
        s.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        postOnAnimation(edge);
        return true;
    }

    private boolean follow(Strip s, MotionEvent e) {
        if (drag != s) return false;
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_MOVE: lastY = e.getRawY(); move(); break;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL: drop(); break;
            default:
        }
        return true;
    }

    /** Where a strip belongs in the order as it stands: the strips differ in height. */
    private float place(Strip s) {
        float y = 0;
        for (Strip x : strips) {
            if (x == s) break;
            y += x.getHeight() + ui.dp(6);
        }
        return y + ui.dp(3);
    }

    private void move() {
        Strip s = drag;
        if (s == null) return;
        int[] at = new int[2];
        getLocationOnScreen(at);
        float y = Math.max(0, Math.min(getHeight() - s.getHeight(), lastY - grab - at[1]));
        s.setTranslationY(y - s.getTop());
        float mid = y + s.getHeight() / 2f;
        int from = strips.indexOf(s), to = 0;                         // before it: every strip whose middle is above
        for (Strip x : strips) if (x != s && place(x) + x.getHeight() / 2f < mid) to++;
        to = allowed(s, to);
        if (to == from) return;
        strips.remove(from);
        strips.add(to, s);
        s.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
        for (Strip x : strips) if (x != s) Motion.of(x).translationY(place(x) - x.getTop()).ms(140).start();
    }

    /** Near the edge of the screen the page moves along under the finger. */
    private final Runnable edge = new Runnable() {
        @Override public void run() {
            if (drag == null || !isAttachedToWindow()) return;
            ViewParent p = getParent();
            while (p != null && !(p instanceof ScrollView)) p = p.getParent();
            if (p != null) {
                ScrollView sv = (ScrollView) p;
                int[] at = new int[2];
                sv.getLocationOnScreen(at);
                float zone = ui.dp(72), top = at[1] + sv.getPaddingTop() + zone - lastY, low = lastY - (at[1] + sv.getHeight() - sv.getPaddingBottom() - zone);
                int by = top > 0 ? -Math.round(Math.min(1, top / zone) * ui.dp(9)) : low > 0 ? Math.round(Math.min(1, low / zone) * ui.dp(9)) : 0;
                int was = sv.getScrollY();
                if (by != 0) sv.scrollBy(0, by);
                if (sv.getScrollY() != was) move();
            }
            postOnAnimation(this);
        }
    };

    private void drop() {
        final Strip s = drag;
        drag = null;
        settling = true;
        List<String> was = lay.visible();
        Motion.of(s).translationY(place(s) - s.getTop()).ms(140).end(() -> {
            settling = false;
            s.setTranslationZ(0);
            s.setBackground(ui.round(ui.surfVar, 14));
            if (strips.indexOf(s) != was.indexOf(s.id)) save(s);
        }).start();
    }

    // ------------------------------------------------------------ around the board

    /** The blocks not on the remote, each a "+" that brings it back; null when all are there. */
    static View absent(Ui ui, RemoteLayout l, Consumer<String> add) {
        if (l.hidden.isEmpty()) return null;
        LinearLayout c = ui.col();
        c.addView(ui.text(L.t("Добавить"), 14, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 0, 0, 6));
        Ui.Wrap w = ui.new Wrap(false);
        for (String id : RemoteLayout.HIDABLE) {
            if (!l.hides(id)) continue;
            LinearLayout p = ui.pill("plus", MainActivity.blockName(id), v -> { l.setHidden(id, false); add.accept(id); });
            p.setPaddingRelative(ui.dp(12), ui.dp(12), ui.dp(14), ui.dp(12));
            p.setMinimumHeight(ui.dp(48));
            p.setContentDescription(L.t("Добавить") + ": " + MainActivity.blockName(id));
            w.addView(p);
        }
        c.addView(w, Ui.lp(-1, -2));
        return c;
    }

    /** Pictures to choose from side by side, each with its word; the chosen one in a frame. */
    static View choice(Ui ui, String name, String[] labels, int sel, IntFunction<View> art, IntConsumer on) {
        int wide = Math.min(ui.ctx.getResources().getConfiguration().screenWidthDp, 480);
        int cols = labels.length == 3 && Ui.Fit.tooLong(ui, java.util.Arrays.asList(labels), (wide - 56) / 3f - 12) ? 2 : labels.length;     // long words can't stand three side by side whole
        LinearLayout all = ui.col(), r = null;
        for (int i = 0; i < labels.length; i++) {
            final int idx = i;
            boolean chosen = i == sel;
            if (i % cols == 0) {
                r = ui.row();
                r.setGravity(Gravity.TOP);
                all.addView(r, ui.margins(Ui.lp(-1, -2), 0, i == 0 ? 0 : 4, 0, 0));
            }
            LinearLayout cell = ui.col();
            cell.setGravity(Gravity.CENTER_HORIZONTAL);
            cell.setPadding(ui.dp(4), ui.dp(8), ui.dp(4), ui.dp(8));
            android.graphics.drawable.GradientDrawable edge = ui.round(chosen ? ui.accA(0.07f) : 0, 14);
            if (chosen) edge.setStroke(ui.dp(2), ui.accent);
            cell.setBackground(ui.ripple(edge, ui.round(0xFFFFFFFF, 14)));
            FrameLayout room = new FrameLayout(ui.ctx);
            View p = art.apply(i);
            p.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            ViewGroup.LayoutParams size = p.getLayoutParams();
            room.addView(p, new FrameLayout.LayoutParams(size.width, size.height, Gravity.CENTER));
            cell.addView(room, Ui.lp(-1, Math.max(size.height, ui.dp(52))));
            Ui.Fit t = ui.new Fit(labels[i], 12, chosen ? ui.accentInk : ui.fgA(0.7f), chosen, 2);
            t.setGravity(Gravity.CENTER);
            cell.addView(t, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
            cell.setContentDescription(name + ": " + labels[i]);
            cell.setSelected(chosen);
            cell.setFocusable(true);
            cell.setOnClickListener(v -> on.accept(idx));
            r.addView(cell, ui.margins(new LayoutParams(0, LayoutParams.MATCH_PARENT, 1), i % cols == 0 ? 0 : 4, 0, 0, 0));
        }
        if (labels.length % cols != 0) r.addView(new android.widget.Space(ui.ctx), ui.margins(new LayoutParams(0, LayoutParams.MATCH_PARENT, 1), 4, 0, 0, 0));
        return all;
    }

    // ------------------------------------------------------------ drawing

    /** A preset, whole: the same pictures on a small screen. */
    static final class Thumb extends View {
        private final Ui ui;
        private final RemoteLayout l;

        Thumb(Activity a, Ui ui, RemoteLayout l) {
            super(a);
            this.ui = ui;
            this.l = l;
            setLayoutParams(new FrameLayout.LayoutParams(ui.dp(78), ui.dp(132)));
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight(), pad = ui.dp(6);
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            p.setColor(ui.surfVar);
            c.drawRoundRect(0, 0, w, h, ui.dp(12), ui.dp(12), p);
            float all = 0;
            List<String> ids = l.visible();
            for (String id : ids) all += height(l, id) + 9;
            float u = Math.min((w - 2 * pad) / 150f, (h - 2 * pad) / (all - 9));
            float y = pad;
            for (String id : ids) {
                float k = height(l, id) * u;
                sketch(c, ui, l, id, new RectF(pad, y, w - pad, y + k), u);
                y += k + 9 * u;
            }
        }
    }

    /** How tall a block's picture is, in dp. */
    static float height(RemoteLayout l, String id) {
        float k = RemoteLayout.SIZE[l.size];
        switch (id) {
            case "pad": return 84 * k;
            case "volume": case "custom": return 30 * k;
            case "apps": return 30;
            case "sliders": return 14;
            case "sleep": return 20;
            default: return 24;
        }
    }

    /** A block as it looks, inside `r`; `u` = one dp of the picture. */
    static void sketch(Canvas c, Ui ui, RemoteLayout l, String id, RectF r, float u) {
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        float h = r.height(), cx = r.centerX(), cy = r.centerY(), round = 7 * u;
        switch (id) {
            case "apps": {
                int n = l.cols == 0 ? 4 : l.cols;
                float gap = 6 * u, w = (r.width() - gap * (n - 1)) / n;
                p.setColor(ui.tonal);
                for (int i = 0; i < n; i++) c.drawRoundRect(r.left + i * (w + gap), r.top, r.left + i * (w + gap) + w, r.bottom, round, round, p);
                p.setColor(Ui.alpha(ui.onTonal, 0.6f));
                for (int i = 0; i < n; i++) c.drawCircle(r.left + i * (w + gap) + w / 2, cy, 5 * u, p);
                break;
            }
            case "modes": {
                p.setColor(ui.fgA(0.08f));
                c.drawRoundRect(r, h / 2, h / 2, p);
                float w = r.width() / 3;
                p.setColor(ui.primC);
                c.drawRoundRect(r.left, r.top, r.left + w, r.bottom, h / 2, h / 2, p);
                for (int i = 0; i < 3; i++) {
                    p.setColor(i == 0 ? ui.onPrimC : ui.fgA(0.45f));
                    float x = r.left + w * (i + 0.5f);
                    c.drawRoundRect(x - w * 0.24f, cy - 2 * u, x + w * 0.24f, cy + 2 * u, 2 * u, 2 * u, p);
                }
                break;
            }
            case "pad": {
                face(c, ui.ringFace(), cx, cy, h);
                float d = h * 0.36f;
                String[] a = {"up", "down", "left", "right"};
                for (int i = 0; i < 4; i++) {
                    float x = i < 2 ? 0 : i == 2 ? -d : d, y = i > 1 ? 0 : i == 0 ? -d : d;
                    face(c, new Ui.Glyph(a[i], ui.keyInk(Ui.K_ARROW), 2f), cx + x, cy + y, h * 0.17f);
                }
                key(c, ui, null, Ui.K_MAIN, cx, cy, h * 0.4f);
                p.setColor(ui.keyInk(Ui.K_MAIN));
                p.setTextSize(h * 0.14f);
                p.setTextAlign(Paint.Align.CENTER);
                p.setFakeBoldText(true);
                c.drawText("OK", cx, cy + h * 0.05f, p);
                break;
            }
            case "volume":
                key(c, ui, "spk_minus", Ui.K_KEY, cx - h * 1.4f, cy, h);
                key(c, ui, "spk_slash", Ui.K_KEY, cx, cy, h);
                key(c, ui, "spk_plus", Ui.K_KEY, cx + h * 1.4f, cy, h);
                break;
            case "custom":
                key(c, ui, null, Ui.K_KEY, cx - h * 1.4f, cy, h);
                key(c, ui, null, Ui.K_KEY, cx, cy, h);
                key(c, ui, null, Ui.K_KEY, cx + h * 1.4f, cy, h);
                face(c, res(ui, R.drawable.ic_n_star, ui.keyInk(Ui.K_KEY)), cx - h * 1.4f, cy, h * 0.52f);
                face(c, res(ui, R.drawable.ic_n_heart, ui.keyInk(Ui.K_KEY)), cx, cy, h * 0.52f);
                face(c, res(ui, R.drawable.ic_n_bolt, ui.keyInk(Ui.K_KEY)), cx + h * 1.4f, cy, h * 0.52f);
                break;
            case "sliders": {
                float to = r.left + r.width() * 0.62f, w = 2 * u;
                p.setColor(ui.fgA(0.18f));
                c.drawRoundRect(r.left, cy - w, r.right, cy + w, w, w, p);
                p.setColor(ui.accent);
                c.drawRoundRect(r.left, cy - w, to, cy + w, w, w, p);
                c.drawCircle(to, cy, 6 * u, p);
                break;
            }
            case "sleep": {
                face(c, new Ui.Glyph("moon", ui.onSurfVar, 1.3f), r.left + h / 2, cy, h * 0.9f);
                float x0 = r.left + h + 8 * u, gap = 6 * u, w = (r.right - x0 - 2 * gap) / 3;
                p.setColor(ui.tonal);
                for (int i = 0; i < 3; i++) c.drawRoundRect(x0 + i * (w + gap), r.top, x0 + i * (w + gap) + w, r.bottom, h / 2, h / 2, p);
                break;
            }
            default: {                                                // a field: text for the TV, or a link
                p.setColor(ui.fgA(0.08f));
                c.drawRoundRect(r, round, round, p);
                face(c, id.equals("link") ? new Ui.Glyph("globe", ui.onSurfVar, 1.3f) : res(ui, R.drawable.ic_live_keyboard, ui.onSurfVar), r.left + h * 0.6f, cy, h * 0.62f);
                p.setColor(ui.fgA(0.35f));
                c.drawRoundRect(r.left + h * 1.2f, cy - 2 * u, r.left + r.width() * 0.62f, cy + 2 * u, 2 * u, 2 * u, p);
                p.setColor(ui.accent);
                c.drawRoundRect(r.right - h * 1.3f, r.top + 4 * u, r.right - 4 * u, r.bottom - 4 * u, round * 0.7f, round * 0.7f, p);
            }
        }
    }

    private static void key(Canvas c, Ui ui, String glyph, int role, float x, float y, float size) {
        face(c, new Ui.KeyFace(ui.keyShape, ui.keyFill(role), ui.keyLine(role), Math.max(1f, size * 0.04f)), x, y, size);
        if (glyph != null) face(c, new Ui.Glyph(glyph, ui.keyInk(role), 1.3f), x, y, size * 0.52f);
    }

    private static Drawable res(Ui ui, int id, int color) {
        Drawable d = ui.ctx.getDrawable(id).mutate();
        d.setTint(color);
        return d;
    }

    private static void face(Canvas c, Drawable d, float x, float y, float size) {
        int s = Math.round(size / 2);
        d.setBounds(Math.round(x) - s, Math.round(y) - s, Math.round(x) + s, Math.round(y) + s);
        d.draw(c);
    }
}
