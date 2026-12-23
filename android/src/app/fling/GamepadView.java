// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.MotionEvent;
import android.view.View;

/** LIVE's gamepad: the phone's screen as a game controller for the TV, multi-touch. The TV
 *  sees a wired gamepad (a HID device made by scrcpy-server over UHID, see ScrcpyProto); each
 *  change of the controls is one 15-byte input report:
 *  left x, y, right x, y (u16, centre 0x8000), L2, R2 (0..32767), buttons (u16), hat (0..8). */
final class GamepadView extends View {
    interface Listener {
        void report(byte[] r);
        void close();
        /** A button went down (hold = false), or has been held for a moment (hold = true). */
        void haptic(boolean hold);
        /** The gear under the pad: FlingPort's settings. */
        default void settings() {}
    }

    // button bits of the report (the usual layout of a wired pad)
    static final int A = 0x0001, B = 0x0002, X = 0x0008, Y = 0x0010, LB = 0x0040, RB = 0x0080,
            BACK = 0x0400, START = 0x0800, GUIDE = 0x1000, LS = 0x2000, RS = 0x4000;
    private static final int C_BUTTON = 1, C_STICK_L = 2, C_STICK_R = 3, C_DPAD = 4, C_LT = 5, C_RT = 6, C_CLOSE = 7, C_SETTINGS = 8;

    private static final class Ctl {
        final int kind, bit;
        final String label;
        float cx, cy, r;                         // circles; shoulders are drawn as rounded bars
        Ctl(int kind, int bit, String label) { this.kind = kind; this.bit = bit; this.label = label; }
    }

    private final Ctl[] ctls = {
            new Ctl(C_STICK_L, LS, ""), new Ctl(C_STICK_R, RS, ""), new Ctl(C_DPAD, 0, ""),
            new Ctl(C_BUTTON, A, "A"), new Ctl(C_BUTTON, B, "B"), new Ctl(C_BUTTON, X, "X"), new Ctl(C_BUTTON, Y, "Y"),
            new Ctl(C_BUTTON, LB, "LB"), new Ctl(C_LT, 0, "LT"), new Ctl(C_BUTTON, RB, "RB"), new Ctl(C_RT, 0, "RT"),
            new Ctl(C_BUTTON, BACK, "SELECT"), new Ctl(C_BUTTON, GUIDE, "HOME"), new Ctl(C_BUTTON, START, "START"),
            new Ctl(C_CLOSE, 0, ""), new Ctl(C_BUTTON, LS, "LTS"), new Ctl(C_BUTTON, RS, "RTS"),
            new Ctl(C_SETTINGS, 0, "")};

    private final Listener l;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float dp;
    /** Which control each finger holds (pointer id → index in ctls, -1 none). */
    private final int[] held = new int[16];
    private final boolean[] pressed = new boolean[ctls.length];
    private float lx, ly, rx, ry;                // -1..1
    private int hat;                             // 0 none, 1 up … 8 up-left
    private byte[] last;
    /** Per finger: the "still held" buzz waiting to fire. */
    private final Runnable[] holdBuzz = new Runnable[16];
    private static final long HOLD_MS = 450;

    private final Ui ui;

    GamepadView(Context c, Ui ui, Listener l) {
        super(c);
        this.l = l;
        this.ui = ui;
        androidx.core.view.ViewCompat.addAccessibilityAction(this, L.t("Закрыть"), (v, x) -> { l.close(); return true; });
        dp = c.getResources().getDisplayMetrics().density;
        java.util.Arrays.fill(held, -1);
        setHapticFeedbackEnabled(true);
        setContentDescription(L.t("Геймпад"));
    }

    @Override public void setPadding(int l, int t, int r, int b) {
        super.setPadding(l, t, r, b);
        lay();
        invalidate();
    }

    @Override protected void onSizeChanged(int w, int h, int ow, int oh) { lay(); }

    /** How far the keys nearest to an edge stand from it on the picture below: a cutout up to there covers none. */
    private static final float SIDE = 78, TOP = 30, LOW = 36;
    private float x0, y0;

    private void lay() {
        // laid out as the owner's picture (1560 x 720), scaled to this screen held sideways. The keys give
        // way to a cutout or a bar only when it would cover one.
        float w = getWidth(), h = getHeight();
        if (w <= 0 || h <= 0) return;
        float left = Math.max(0, getPaddingLeft() - SIDE * w / 1560), right = Math.max(0, getPaddingRight() - SIDE * w / 1560),
                top = Math.max(0, getPaddingTop() - TOP * h / 720), low = Math.max(0, getPaddingBottom() - LOW * h / 720);
        float wide = w - left - right, high = h - top - low, most = high > wide ? wide * 0.55f : high;
        x0 = left;
        y0 = top + Math.max(0, high - most);                            // a tablet held upright: the pad keeps its shape, under the thumbs
        float fx = wide / 1560f, fy = Math.min(high, most) / 720f, f = Math.min(fx, fy);
        place(0, 232 * fx, 277 * fy, 137 * f);                    // left stick
        place(1, 1105 * fx, 545 * fy, 137 * f);                   // right stick
        place(2, 454 * fx, 545 * fy, 137 * f);                    // d-pad
        place(3, 1327 * fx, 363 * fy, 57 * f);                    // A
        place(4, 1413 * fx, 277 * fy, 57 * f);                    // B
        place(5, 1241 * fx, 277 * fy, 57 * f);                    // X
        place(6, 1327 * fx, 191 * fy, 57 * f);                    // Y
        place(7, 153 * fx, 72 * fy, 57 * f);                      // LB
        place(8, 311 * fx, 72 * fy, 57 * f);                      // LT
        place(9, 1406 * fx, 72 * fy, 57 * f);                     // RB
        place(10, 1248 * fx, 72 * fy, 57 * f);                    // RT
        place(11, 644 * fx, 353 * fy, 57 * f);                    // select
        place(12, 780 * fx, 353 * fy, 57 * f);                    // home
        place(13, 916 * fx, 353 * fy, 57 * f);                    // start
        place(14, 865 * fx, 651 * fy, 26 * f);                    // close the gamepad
        place(15, 652 * fx, 478 * fy, 43 * f);                    // left stick click
        place(16, 906 * fx, 478 * fy, 43 * f);                    // right stick click
        place(17, 695 * fx, 651 * fy, 26 * f);                    // settings
    }

    private void place(int i, float x, float y, float r) { ctls[i].cx = x0 + x; ctls[i].cy = y0 + y; ctls[i].r = r; }

    /** Every finger is off as far as the game knows (the screen was left, the pad plugged in again);
     *  a finger still down counts again from its next touch. */
    void reset() {
        java.util.Arrays.fill(held, -1);
        java.util.Arrays.fill(pressed, false);
        for (int k = 0; k < holdBuzz.length; k++) cancelBuzz(k);
        lx = ly = rx = ry = 0;
        hat = 0;
        last = null;
        invalidate();
    }

    /** The TV has just got the pad: what is held now, since the reports before went nowhere. */
    void resend() { if (last != null) l.report(last); }

    // ------------------------------------------------------------ touch

    @Override public boolean onTouchEvent(MotionEvent e) {
        int a = e.getActionMasked();
        if (a == MotionEvent.ACTION_DOWN || a == MotionEvent.ACTION_POINTER_DOWN) {
            int i = e.getActionIndex(), id = e.getPointerId(i);
            if (id < held.length) {
                int c = hit(e.getX(i), e.getY(i));
                held[id] = c;
                if (c >= 0) {
                    if (ctls[c].kind == C_CLOSE) { held[id] = -1; l.close(); return true; }
                    if (ctls[c].kind == C_SETTINGS) { held[id] = -1; l.settings(); return true; }
                    int k = ctls[c].kind;
                    if (k != C_STICK_L && k != C_STICK_R) {         // sticks move freely, no buzz
                        l.haptic(false);
                        final int pid = id;
                        Runnable r = () -> { if (held[pid] >= 0) l.haptic(true); };
                        holdBuzz[id] = r;
                        postDelayed(r, HOLD_MS);
                    }
                }
            }
        } else if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_POINTER_UP || a == MotionEvent.ACTION_CANCEL) {
            if (a == MotionEvent.ACTION_CANCEL) {
                java.util.Arrays.fill(held, -1);
                for (int k = 0; k < holdBuzz.length; k++) cancelBuzz(k);
            } else {
                int id = e.getPointerId(e.getActionIndex());
                if (id < held.length) { held[id] = -1; cancelBuzz(id); }
            }
        }
        update(e, a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_POINTER_UP ? e.getActionIndex() : -1);
        return true;
    }

    private void cancelBuzz(int id) {
        if (holdBuzz[id] != null) { removeCallbacks(holdBuzz[id]); holdBuzz[id] = null; }
    }

    /** The control under (x, y): the nearest one within reach (a bit beyond its circle). */
    private int hit(float x, float y) {
        int best = -1;
        float bestD = Float.MAX_VALUE;
        for (int i = 0; i < ctls.length; i++) {
            Ctl c = ctls[i];
            float reach = c.kind == C_STICK_L || c.kind == C_STICK_R || c.kind == C_DPAD ? c.r * 1.5f : c.r * 1.35f;
            if (c.kind == C_CLOSE || c.kind == C_SETTINGS) reach = Math.max(reach, 24 * dp);   // small to look at, not to hit
            float d = (float) Math.hypot(x - c.cx, y - c.cy);
            if (d < reach && d / reach < bestD) { bestD = d / reach; best = i; }
        }
        return best;
    }

    /** Rebuilds the whole state from the fingers down now; sends a report when it changed. */
    private void update(MotionEvent e, int lifted) {
        java.util.Arrays.fill(pressed, false);
        float nlx = 0, nly = 0, nrx = 0, nry = 0;
        int nhat = 0;
        for (int k = 0; k < e.getPointerCount(); k++) {
            if (k == lifted) continue;
            int id = e.getPointerId(k);
            if (id >= held.length || held[id] < 0) continue;
            int i = held[id];
            Ctl c = ctls[i];
            float dx = (e.getX(k) - c.cx) / c.r, dy = (e.getY(k) - c.cy) / c.r;
            pressed[i] = true;
            if (c.kind == C_STICK_L || c.kind == C_STICK_R) {
                float m = (float) Math.hypot(dx, dy);
                if (m > 1) { dx /= m; dy /= m; }
                if (c.kind == C_STICK_L) { nlx = dx; nly = dy; } else { nrx = dx; nry = dy; }
                pressed[i] = false;              // a stick is not a click (that's a double tap below)
            } else if (c.kind == C_DPAD) {
                nhat = direction(dx, dy);
            }
        }
        boolean moved = nlx != lx || nly != ly || nrx != rx || nry != ry || nhat != hat;
        lx = nlx; ly = nly; rx = nrx; ry = nry; hat = nhat;
        byte[] r = report();
        if (last == null || !java.util.Arrays.equals(r, last)) {
            last = r;
            l.report(r);
            invalidate();
        } else if (moved) invalidate();
    }

    /** 8-way: 1 up, 2 up-right … 8 up-left; 0 in the dead middle. */
    private static int direction(float dx, float dy) {
        if (Math.hypot(dx, dy) < 0.3) return 0;
        double ang = Math.toDegrees(Math.atan2(dx, -dy));          // 0 = up, clockwise
        if (ang < 0) ang += 360;
        return 1 + (int) Math.round(ang / 45.0) % 8;
    }

    private byte[] report() {
        int buttons = 0, lt = 0, rt = 0;
        for (int i = 0; i < ctls.length; i++) {
            if (!pressed[i]) continue;
            if (ctls[i].kind == C_BUTTON) buttons |= ctls[i].bit;
            else if (ctls[i].kind == C_LT) lt = 32767;
            else if (ctls[i].kind == C_RT) rt = 32767;
        }
        byte[] b = new byte[15];
        put(b, 0, axis(lx)); put(b, 2, axis(ly)); put(b, 4, axis(rx)); put(b, 6, axis(ry));
        put(b, 8, lt); put(b, 10, rt); put(b, 12, buttons);
        b[14] = (byte) hat;
        return b;
    }

    /** The neutral report: everything released. */
    static byte[] neutral() {
        byte[] b = new byte[15];
        put(b, 0, 0x8000); put(b, 2, 0x8000); put(b, 4, 0x8000); put(b, 6, 0x8000);
        return b;
    }

    private static int axis(float v) { return Math.max(0, Math.min(65535, Math.round(v * 32767f) + 0x8000)); }

    private static void put(byte[] b, int at, int v) { b[at] = (byte) v; b[at + 1] = (byte) (v >> 8); }

    // ------------------------------------------------------------ drawing

    private final Path path = new Path();
    private final RectF box = new RectF();

    /** The letters' own colours, as on the pads people know: green A, red B, blue X, yellow Y. */
    private int letter(int bit) {
        switch (bit) {
            case A: return ui.dark ? 0xFF7BD88F : 0xFF1B6E33;
            case B: return ui.dark ? 0xFFFF8A80 : 0xFFB3261E;
            case X: return ui.dark ? 0xFF82B1FF : 0xFF1A56B0;
            case Y: return ui.dark ? 0xFFFFD54F : 0xFF7A5600;
            default: return 0;
        }
    }

    @Override protected void onDraw(Canvas c) {
        p.setTextAlign(Paint.Align.CENTER);
        p.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        for (int i = 0; i < ctls.length; i++) {
            Ctl k = ctls[i];
            switch (k.kind) {
                case C_STICK_L: stick(c, k, lx, ly); break;
                case C_STICK_R: stick(c, k, rx, ry); break;
                case C_DPAD: cross(c, k); break;
                case C_CLOSE:
                case C_SETTINGS: {                                      // quiet: not keys of the game
                    Ui.Glyph g = new Ui.Glyph(k.kind == C_CLOSE ? "close" : "gear", ui.fgA(0.7f), 1.3f);
                    disc(c, k.cx, k.cy, k.r * 1.2f, ui.fgA(0.07f));
                    int s = Math.round(k.r * (k.kind == C_CLOSE ? 0.72f : 0.66f));
                    g.setBounds(Math.round(k.cx) - s, Math.round(k.cy) - s, Math.round(k.cx) + s, Math.round(k.cy) + s);
                    g.draw(c);
                    break;
                }
                default: button(c, k, pressed[i]);
            }
        }
    }

    /** The well, an arc on the side it is pushed to, and the cap with its grip rings. */
    private void stick(Canvas c, Ctl k, float dx, float dy) {
        disc(c, k.cx, k.cy, k.r, ui.fgA(ui.dark ? 0.05f : 0.06f));
        line(c, k.cx, k.cy, k.r - dp, 1.5f * dp, ui.fgA(0.14f));
        float push = Math.min(1, (float) Math.hypot(dx, dy));
        if (push > 0.05f) {
            float at = (float) Math.toDegrees(Math.atan2(dy, dx)), w = 4 * dp;
            box.set(k.cx - k.r + w, k.cy - k.r + w, k.cx + k.r - w, k.cy + k.r - w);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(w);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setColor(Ui.alpha(ui.accent, 0.3f + 0.7f * push));
            c.drawArc(box, at - 32, 64, false, p);
        }
        float r = k.r * 0.56f, x = k.cx + dx * k.r * 0.4f, y = k.cy + dy * k.r * 0.4f;
        disc(c, x, y + 3 * dp, r, 0x33000000);                          // lifted over the well
        disc(c, x, y, r, push > 0 ? ui.accent : ui.tonal);
        int in = push > 0 ? ui.onAccent : ui.onTonal;
        line(c, x, y, r * 0.8f, 1.5f * dp, Ui.alpha(in, 0.28f));
        disc(c, x, y, r * 0.6f, Ui.alpha(in, 0.1f));
    }

    /** One cross with four arrows; the arm that is pressed lights up (both on a diagonal). */
    private void cross(Canvas c, Ctl k) {
        disc(c, k.cx, k.cy, k.r, ui.fgA(ui.dark ? 0.05f : 0.06f));
        line(c, k.cx, k.cy, k.r - dp, 1.5f * dp, ui.fgA(0.14f));
        float len = k.r * 0.8f, a = k.r * 0.27f, round = a * 0.42f;
        path.reset();
        path.addRoundRect(k.cx - a, k.cy - len, k.cx + a, k.cy + len, round, round, Path.Direction.CW);
        Path flat = new Path();
        flat.addRoundRect(k.cx - len, k.cy - a, k.cx + len, k.cy + a, round, round, Path.Direction.CW);
        path.op(flat, Path.Op.UNION);
        p.setStyle(Paint.Style.FILL);
        p.setColor(ui.tonal);
        c.drawPath(path, p);
        c.save();
        c.clipPath(path);
        for (int d = 0; d < 4; d++) {                                   // up, right, down, left: hat 1, 3, 5, 7
            boolean on = hat != 0 && ((hat - (2 * d + 1) + 8) % 8 <= 1 || (2 * d + 1 - hat + 8) % 8 <= 1);
            c.save();
            c.rotate(90 * d, k.cx, k.cy);
            p.setStyle(Paint.Style.FILL);
            if (on) {
                p.setColor(ui.accent);
                c.drawRect(k.cx - a, k.cy - len, k.cx + a, k.cy - a, p);
            }
            float s = a * 0.42f, y = k.cy - len * 0.68f;
            Path tip = new Path();
            tip.moveTo(k.cx, y - s); tip.lineTo(k.cx + s, y + s * 0.7f); tip.lineTo(k.cx - s, y + s * 0.7f); tip.close();
            p.setColor(on ? ui.onAccent : Ui.alpha(ui.onTonal, 0.75f));
            c.drawPath(tip, p);
            c.restore();
        }
        c.restore();
        disc(c, k.cx, k.cy, a * 0.5f, ui.fgA(0.1f));
    }

    private void button(Canvas c, Ctl k, boolean on) {
        int own = k.kind == C_BUTTON ? letter(k.bit) : 0;
        if (own != 0) {                                                 // A B X Y: held, the key takes its letter's colour
            disc(c, k.cx, k.cy, k.r, on ? own : ui.tonal);
            line(c, k.cx, k.cy, k.r - dp, 2 * dp, Ui.alpha(own, on ? 1f : 0.55f));
            label(c, k.label, k.cx, k.cy, k.r * 0.8f, on ? (ui.dark ? 0xFF101215 : 0xFFFFFFFF) : own);
            return;
        }
        int fill = on ? ui.accent : ui.tonal, ink = on ? ui.onAccent : ui.onTonal;
        boolean shoulder = k.kind != C_BUTTON || k.bit == LB || k.bit == RB;
        if (shoulder) {                                                 // the outer top corner bends round as on a real pad; a trigger is the deeper one
            boolean left = k.cx < getWidth() / 2f, trigger = k.kind != C_BUTTON;
            float hw = k.r * 1.25f, hh = k.r * 0.63f, big = hh * (trigger ? 1.5f : 1.1f), small = hh * 0.36f;
            float tl = left ? big : small, tr = left ? small : big;
            box.set(k.cx - hw, k.cy - hh, k.cx + hw, k.cy + hh);
            path.reset();
            path.addRoundRect(box, new float[]{tl, tl, tr, tr, small, small, small, small}, Path.Direction.CW);
            p.setStyle(Paint.Style.FILL);
            p.setColor(fill);
            c.drawPath(path, p);
            label(c, k.label, k.cx, k.cy, k.r * 0.48f, ink);
        } else if (k.bit == LS || k.bit == RS) {
            disc(c, k.cx, k.cy, k.r, on ? fill : 0);
            line(c, k.cx, k.cy, k.r - dp, 2 * dp, on ? ui.accent : ui.keyOutline());
            label(c, k.label, k.cx, k.cy, k.r * 0.5f, on ? ink : ui.fg);
        } else {                                                        // SELECT, HOME, START: capsules
            float hw = k.r * 1.1f, hh = k.r * 0.48f;
            box.set(k.cx - hw, k.cy - hh, k.cx + hw, k.cy + hh);
            p.setStyle(Paint.Style.FILL);
            p.setColor(on ? fill : k.bit == GUIDE ? ui.primC : ui.fgA(0.1f));
            c.drawRoundRect(box, hh, hh, p);
            p.setTextSize(100);                                         // at least 9 dp on a small phone, as far as the capsule has room
            float size = Math.max(k.r * 0.33f, Math.min(9 * dp, hw * 1.75f / p.measureText(k.label) * 100));
            label(c, k.label, k.cx, k.cy, size, on ? ink : k.bit == GUIDE ? ui.onPrimC : ui.fg);
        }
    }

    private void label(Canvas c, String s, float x, float y, float size, int color) {
        p.setStyle(Paint.Style.FILL);
        p.setColor(color);
        p.setTextSize(size);
        Paint.FontMetrics fm = p.getFontMetrics();
        c.drawText(s, x, y - (fm.ascent + fm.descent) / 2, p);
    }

    private void disc(Canvas c, float x, float y, float r, int color) {
        p.setStyle(Paint.Style.FILL);
        p.setColor(color);
        c.drawCircle(x, y, r, p);
    }

    private void line(Canvas c, float x, float y, float r, float width, int color) {
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(width);
        p.setColor(color);
        c.drawCircle(x, y, r, p);
    }
}
