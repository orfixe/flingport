// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.FrameLayout;

/** The d-pad as one ring around OK, like a TV remote's: the arrows are chevrons on it, and the
 *  whole quarter of the ring is the arrow (DpadQuarter). The quarter under a mouse or with the
 *  keyboard's focus lights up, the one held takes the accent.
 *
 *  Each arrow is still a view of its own under its chevron — the content description, the click,
 *  FastKeys' hold — that draws nothing; a touch anywhere in its quarter is handed to it (kept
 *  inside its bounds, so it stays a press). OK is an ordinary key in the middle. */
final class DpadRing extends FrameLayout {
    private final Ui ui;
    private final float kf;
    private final Spot[] arrows = new Spot[4];
    private final float[] hov = new float[4], prs = new float[4];
    private final Motion.Run[] hovRun = new Motion.Run[4], prsRun = new Motion.Run[4];
    private final Ui.Glyph[] glyphs = new Ui.Glyph[4];
    private final int[] glyphInk = new int[4];
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path quarter = new Path();
    private float okR;
    private int target = -1, hover = -1;

    private static final String[] NAMES = {"up", "right", "down", "left"};
    private static final int[] GRAVITY = {Gravity.TOP | Gravity.CENTER_HORIZONTAL, Gravity.END | Gravity.CENTER_VERTICAL,
            Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL, Gravity.START | Gravity.CENTER_VERTICAL};

    /** `kf`: the key size factor the ring is built at (its inner gap and padding follow it). */
    DpadRing(Context c, Ui ui, float kf) {
        super(c);
        this.ui = ui;
        this.kf = kf;
        setBackground(ui.ringFace());
        setWillNotDraw(false);
        fill.setStyle(Paint.Style.FILL);
    }

    /** The arrow of quarter `q` (DpadQuarter.UP…): a `sizePx` square under its chevron, `inPx`
     *  in from the rim. Returns its view, for FastKeys.hold. */
    View arrow(int q, int sizePx, int inPx, String says, View.OnClickListener on) {
        Spot s = new Spot(getContext(), q);
        s.setContentDescription(says);
        s.setOnClickListener(on);
        s.setHapticFeedbackEnabled(Ui.haptics);
        LayoutParams lp = new LayoutParams(sizePx, sizePx, GRAVITY[q]);
        lp.setMargins(inPx, inPx, inPx, inPx);
        addView(s, lp);
        arrows[q] = s;
        return s;
    }

    /** OK in the middle, `sizePx` across. */
    void ok(View ok, int sizePx) {
        addView(ok, new LayoutParams(sizePx, sizePx, Gravity.CENTER));
        okR = sizePx / 2f;
    }

    // ------------------------------------------------------------ touch

    private int quarterAt(float x, float y) {
        float dx = x - getWidth() / 2f, dy = y - getHeight() / 2f;
        if (!DpadQuarter.inside(ui.keyShape, dx, dy, Math.min(getWidth(), getHeight()) / 2f)) return -1;
        return DpadQuarter.at(ui.keyShape, dx, dy, okR);
    }

    /** The finger that holds an arrow; SWALLOW once it has lifted while others are still down. */
    private int finger = -1;
    private static final int SWALLOW = -2;

    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        int a = e.getActionMasked();
        if (a == MotionEvent.ACTION_DOWN) {
            int q = quarterAt(e.getX(), e.getY());
            target = q >= 0 && arrows[q] != null && arrows[q].isEnabled() ? q : -1;
            finger = e.getPointerId(0);
        }
        if (target == SWALLOW) {                                        // the rest of a gesture whose arrow is released
            if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) target = -1;
            return true;
        }
        if (target < 0) return super.dispatchTouchEvent(e);
        // The arrow follows one finger only. A second finger is not its business, and when its
        // own finger lifts the press ends, though other fingers are still on the screen (the
        // arrow would repeat on the TV until the last of them left).
        int act;
        switch (a) {
            case MotionEvent.ACTION_DOWN: case MotionEvent.ACTION_MOVE:
            case MotionEvent.ACTION_UP: case MotionEvent.ACTION_CANCEL: act = a; break;
            case MotionEvent.ACTION_POINTER_UP:
                if (e.getPointerId(e.getActionIndex()) != finger) return true;
                act = MotionEvent.ACTION_UP; break;
            default: return true;
        }
        int i = e.findPointerIndex(finger);
        if (i < 0) { i = 0; act = MotionEvent.ACTION_CANCEL; }
        View v = arrows[target];
        // into the arrow's own bounds: anywhere in its quarter is a press on it, and sliding
        // along the ring doesn't take the press off it (as on the desktop: the quarter it began in)
        MotionEvent m = MotionEvent.obtain(e.getDownTime(), e.getEventTime(), act,
                Math.max(0, Math.min(v.getWidth() - 1, e.getX(i) - v.getLeft())),
                Math.max(0, Math.min(v.getHeight() - 1, e.getY(i) - v.getTop())), e.getMetaState());
        m.setSource(e.getSource());
        boolean took = v.dispatchTouchEvent(m);
        m.recycle();
        if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) target = -1;
        else if (act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL) target = SWALLOW;
        return took || target == SWALLOW;
    }

    /** ViewGroup passes this up only when its own flag changes, and the ring's flag is never
     *  reset: its gestures bypass ViewGroup's dispatch. Without this the page's ScrollView took
     *  the second hold of an arrow as a scroll. */
    @Override public void requestDisallowInterceptTouchEvent(boolean disallow) {
        super.requestDisallowInterceptTouchEvent(disallow);
        android.view.ViewParent p = getParent();
        if (p != null) p.requestDisallowInterceptTouchEvent(disallow);
    }

    @Override public boolean dispatchHoverEvent(MotionEvent e) {
        if (e.isFromSource(InputDevice.SOURCE_MOUSE)) {                 // not TalkBack's explore-by-touch
            int a = e.getActionMasked();
            setHover(a == MotionEvent.ACTION_HOVER_EXIT ? -1 : quarterAt(e.getX(), e.getY()));
        }
        return super.dispatchHoverEvent(e);
    }

    private void setHover(int q) {
        if (q == hover) return;
        int was = hover;
        hover = q;
        if (was >= 0) lit(was, arrows[was] != null && arrows[was].isFocused());
        if (q >= 0) ease(hov, hovRun, q, 1f, 120);
    }

    private void pressed(int q, boolean down) {
        if (down) {                                                     // at once, as a key takes the press
            if (prsRun[q] != null) prsRun[q].cancel();
            prs[q] = 1f;
            invalidate();
        } else ease(prs, prsRun, q, 0f, 180);
    }

    private void lit(int q, boolean on) { ease(hov, hovRun, q, on || q == hover ? 1f : 0f, 120); }

    private void ease(float[] v, Motion.Run[] runs, int q, float to, long ms) {
        if (runs[q] != null) runs[q].cancel();
        final float from = v[q];
        if (from == to) return;
        runs[q] = Motion.run(getContext(), ms, null, f -> { v[q] = from + (to - from) * f; invalidate(); });
    }

    @Override protected void onDetachedFromWindow() {
        for (int q = 0; q < 4; q++) {
            if (hovRun[q] != null) hovRun[q].cancel();
            if (prsRun[q] != null) prsRun[q].cancel();
            hov[q] = prs[q] = 0;
        }
        hover = target = -1;
        super.onDetachedFromWindow();
    }

    // ------------------------------------------------------------ drawing

    /** The quarter's fill: the text colour at 7 % under the mouse, the accent at 28 % held. */
    int quarterFill(int q) {
        int c = Ui.alpha(ui.fg, 0.07f * hov[q]);
        return prs[q] > 0 ? mix(c, ui.accA(0.28f), prs[q]) : c;
    }

    /** The chevron's colour: the text colour a little faded at rest, full lit, the accent held. */
    int chevronInk(int q) {
        int c = mix(ui.fgA(0.66f), ui.fg, hov[q]);
        return prs[q] > 0 ? mix(c, ui.accent, prs[q]) : c;
    }

    @Override protected void onDraw(Canvas c) {
        super.onDraw(c);
        float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f;
        float gap = ui.dp(2.5f * kf);
        boolean motion = Motion.on(getContext());
        for (int q = 0; q < 4; q++) {
            int f = quarterFill(q);
            if ((f >>> 24) > 0) {
                sector(quarter, q, cx, cy, Math.min(w, h) / 2f, gap, ui.dp(3 * kf));
                fill.setColor(f);
                c.drawPath(quarter, fill);
            }
            Spot s = arrows[q];
            if (s == null) continue;
            int ink = chevronInk(q);
            if (!isEnabled()) ink = Ui.alpha(ink, (ink >>> 24) / 255f * 0.45f);
            if (glyphs[q] == null || glyphInk[q] != ink) {
                glyphs[q] = new Ui.Glyph(NAMES[q], ink, 2.0f);
                glyphInk[q] = ink;
            }
            float g = s.getWidth() * 0.46f * (motion ? 1 - 0.12f * prs[q] : 1f);   // the old key's icon size
            float gx = s.getLeft() + s.getWidth() / 2f, gy = s.getTop() + s.getHeight() / 2f;
            glyphs[q].setBounds(Math.round(gx - g / 2), Math.round(gy - g / 2), Math.round(gx + g / 2), Math.round(gy + g / 2));
            glyphs[q].draw(c);
        }
    }

    /** Quarter `q` as a sector of the ring: out along the rim `gap` in, in around OK `gap` out
     *  (both in the keys' shape), radial sides GAP degrees off the quarter's ends, corners rounded
     *  by `corner` — the desktop's ring_sector. */
    private void sector(Path p, int q, float cx, float cy, float half, float gap, float corner) {
        String sh = ui.keyShape;
        float a0 = DpadQuarter.ANGLE[q] - 45 + DpadQuarter.GAP, a1 = DpadQuarter.ANGLE[q] + 45 - DpadQuarter.GAP;
        float o0 = DpadQuarter.rim(sh, a0, half) - gap, i0 = DpadQuarter.rim(sh, a0, okR) + gap;
        float o1 = DpadQuarter.rim(sh, a1, half) - gap, i1 = DpadQuarter.rim(sh, a1, okR) + gap;
        float rc = Math.max(0, Math.min(corner, (o0 - i0) / 3));
        float dOut = (float) Math.toDegrees(rc / o0), dIn = (float) Math.toDegrees(rc / i0);
        int n = 40;
        p.reset();
        moveTo(p, cx, cy, a0, o0 - rc, false);
        quad(p, cx, cy, a0, o0, a0 + dOut, DpadQuarter.rim(sh, a0 + dOut, half) - gap);
        for (int i = 1; i <= n; i++) {
            float a = a0 + dOut + (a1 - a0 - 2 * dOut) * i / n;
            moveTo(p, cx, cy, a, DpadQuarter.rim(sh, a, half) - gap, true);
        }
        quad(p, cx, cy, a1, o1, a1, o1 - rc);
        moveTo(p, cx, cy, a1, i1 + rc, true);
        quad(p, cx, cy, a1, i1, a1 - dIn, DpadQuarter.rim(sh, a1 - dIn, okR) + gap);
        for (int i = 1; i <= n; i++) {
            float a = a1 - dIn - (a1 - a0 - 2 * dIn) * i / n;
            moveTo(p, cx, cy, a, DpadQuarter.rim(sh, a, okR) + gap, true);
        }
        quad(p, cx, cy, a0, i0, a0, i0 + rc);
        p.close();
    }

    private static void moveTo(Path p, float cx, float cy, float deg, float r, boolean line) {
        double t = Math.toRadians(deg);
        float x = cx + (float) (r * Math.cos(t)), y = cy + (float) (r * Math.sin(t));
        if (line) p.lineTo(x, y); else p.moveTo(x, y);
    }

    private static void quad(Path p, float cx, float cy, float ca, float cr, float ea, float er) {
        double t = Math.toRadians(ca), u = Math.toRadians(ea);
        p.quadTo(cx + (float) (cr * Math.cos(t)), cy + (float) (cr * Math.sin(t)),
                cx + (float) (er * Math.cos(u)), cy + (float) (er * Math.sin(u)));
    }

    private static int mix(int a, int b, float t) {
        int r = 0;
        for (int sh = 0; sh <= 24; sh += 8) {
            int x = (a >>> sh) & 0xFF, y = (b >>> sh) & 0xFF;
            r |= Math.round(x + (y - x) * t) << sh;
        }
        return r;
    }

    /** An arrow: no look of its own (the ring draws it), its press and focus light its quarter. */
    private final class Spot extends View {
        private final int q;

        Spot(Context c, int q) {
            super(c);
            this.q = q;
            setClickable(true);
            setFocusable(true);
            setDefaultFocusHighlightEnabled(false);                    // the quarter lights instead
        }

        @Override public void setPressed(boolean p) {
            boolean was = isPressed();
            super.setPressed(p);
            if (p != was) pressed(q, p);
        }

        @Override protected void onFocusChanged(boolean f, int dir, android.graphics.Rect prev) {
            super.onFocusChanged(f, dir, prev);
            lit(q, f);                                                 // the keyboard's place on the ring
        }

        @Override public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
            super.onInitializeAccessibilityNodeInfo(info);
            info.setClassName(android.widget.Button.class.getName());
        }
    }
}
