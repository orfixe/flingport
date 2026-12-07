// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.drawable.AnimatedImageDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Choreographer;
import android.view.View;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.view.animation.Interpolator;
import android.widget.ImageView;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.HashMap;
import java.util.Map;

/** Everything in Flingport that moves goes through here: the "Animations" setting over the system's
 *  animator scale (MotionRule). Android's own animators know only the system's scale, and an app has
 *  no public way to give them another, so "Always" needs an animator of our own, on Choreographer.
 *  Both settings are asked each time something starts: a change works at once. The system's setting
 *  is only read. Main thread only. */
final class Motion {
    private Motion() {}

    static String mode(Context c) {
        return MotionRule.MODES[MotionRule.index(c.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("motion", ""))];
    }

    /** The system's animator speed: 0 = off ("Remove animations", developer options, battery saver). */
    static float system(Context c) {
        if (!ValueAnimator.areAnimatorsEnabled()) return 0;                   // battery saver too: not in Settings.Global
        if (Build.VERSION.SDK_INT >= 33) return ValueAnimator.getDurationScale();
        return Settings.Global.getFloat(c.getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
    }

    static float scale(Context c) { return MotionRule.scale(mode(c), system(c)); }
    static boolean on(Context c) { return scale(c) > 0; }

    // ------------------------------------------------------------ one run

    interface Step { void at(float f); }

    /** 0 → 1 over some time. With motion off: 1 at once. `end` always comes (after the last step,
     *  with motion off from the message queue) unless the run is cancelled. */
    static final class Run implements Choreographer.FrameCallback {
        private static final Handler MAIN = new Handler(Looper.getMainLooper());
        private final long delay, duration;
        private final float scale;
        private final Interpolator in;
        private final Step step;
        private final Runnable end, finish = this::finish;
        private long t0 = -1;
        private boolean over;

        Run(Context c, long delay, long duration, Interpolator in, Step step, Runnable end) {
            this.delay = delay; this.duration = duration; this.step = step; this.end = end;
            this.in = in == null ? new AccelerateDecelerateInterpolator() : in;
            scale = Motion.scale(c);
        }

        Run start() {
            if (scale <= 0) { step.at(1); MAIN.post(finish); }
            else { step.at(in.getInterpolation(0)); Choreographer.getInstance().postFrameCallback(this); }
            return this;
        }

        void cancel() {
            over = true;
            MAIN.removeCallbacks(finish);
            Choreographer.getInstance().removeFrameCallback(this);
        }

        boolean isRunning() { return !over; }

        @Override public void doFrame(long ns) {
            if (over) return;
            long now = ns / 1000000;
            if (t0 < 0) t0 = now;
            float f = MotionRule.at(now - t0, delay, duration, scale);
            step.at(f >= 1 ? 1 : in.getInterpolation(f));
            if (over) return;                                                // cancelled by its own step
            if (f >= 1) finish(); else Choreographer.getInstance().postFrameCallback(this);
        }

        private void finish() {
            if (over) return;
            over = true;
            if (end != null) end.run();
        }
    }

    static Run run(Context c, long ms, Interpolator in, Step step) { return new Run(c, 0, ms, in, step, null).start(); }

    // ------------------------------------------------------------ a view's properties (as View.animate())

    private static final Map<View, Run> RUNNING = new HashMap<>();            // an entry lives as long as its run

    static Props of(View v) { return new Props(v); }

    static void cancel(View v) {
        Run r = RUNNING.remove(v);
        if (r != null) r.cancel();
    }

    /** start() takes over from the view's run before it, whose end then never comes. */
    static final class Props {
        private final View v;
        private Float alpha, ty, scale;
        private long delay, ms = 300;
        private Interpolator in;
        private Runnable end;

        Props(View v) { this.v = v; }
        Props alpha(float x) { alpha = x; return this; }
        Props translationY(float x) { ty = x; return this; }
        Props scale(float x) { scale = x; return this; }
        Props delay(long x) { delay = x; return this; }
        Props ms(long x) { ms = x; return this; }
        Props ease(Interpolator x) { in = x; return this; }
        Props end(Runnable x) { end = x; return this; }

        void start() {
            cancel(v);
            final float a = v.getAlpha(), y = v.getTranslationY(), s = v.getScaleX();
            final Run[] me = new Run[1];
            me[0] = new Run(v.getContext(), delay, ms, in, f -> {
                if (alpha != null) v.setAlpha(a + (alpha - a) * f);
                if (ty != null) v.setTranslationY(y + (ty - y) * f);
                if (scale != null) { float k = s + (scale - s) * f; v.setScaleX(k); v.setScaleY(k); }
            }, () -> {
                RUNNING.remove(v, me[0]);
                if (end != null) end.run();
            });
            RUNNING.put(v, me[0]);
            me[0].start();
        }
    }

    // ------------------------------------------------------------ what Android animates itself

    static void scrollTo(ScrollView s, int y) {
        if (on(s.getContext())) s.smoothScrollTo(0, y); else s.scrollTo(0, y);
    }

    /** One line that runs when it is too long; cut with "…" while motion is off. Call it again now and then. */
    static void marquee(TextView t) {
        TextUtils.TruncateAt want = on(t.getContext()) ? TextUtils.TruncateAt.MARQUEE : TextUtils.TruncateAt.END;
        if (t.getEllipsize() == want) return;
        boolean run = want == TextUtils.TruncateAt.MARQUEE;
        t.setSelected(false);                                                // stops the one that runs
        t.setHorizontallyScrolling(run);
        t.setEllipsize(want);
        t.setMarqueeRepeatLimit(-1);
        t.setSelected(run);
    }

    /** A ripple; with motion off the whole shape is tinted while pressed, and the ripple never hears of the
     *  press (jumpToCurrentState() doesn't help: it starts at the next draw). "Always" cannot make it move
     *  when the system's animations are off: the system draws it. */
    static Drawable ripple(Context c, int color, Drawable content, Drawable mask) {
        final Paint tint = new Paint();
        tint.setColorFilter(new android.graphics.PorterDuffColorFilter(color, android.graphics.PorterDuff.Mode.SRC_IN));
        return new RippleDrawable(ColorStateList.valueOf(color), content, mask) {
            private boolean flat;

            @Override protected boolean onStateChange(int[] state) {
                boolean was = flat, pressed = false;
                for (int s : state) if (s == android.R.attr.state_pressed) pressed = true;
                flat = pressed && !on(c);
                if (flat) {
                    state = state.clone();
                    for (int i = 0; i < state.length; i++) if (state[i] == android.R.attr.state_pressed) state[i] = -android.R.attr.state_pressed;
                }
                boolean r = super.onStateChange(state);
                if (flat != was) invalidateSelf();
                return r || flat != was;
            }

            @Override public void draw(Canvas cv) {
                super.draw(cv);
                if (!flat || mask == null) return;
                cv.saveLayer(new android.graphics.RectF(getBounds()), tint);
                mask.draw(cv);
                cv.restore();
            }
        };
    }

    /** A picture that explains something by moving. With motion off it stands and has a ▶: a tap plays it. */
    static void picture(ImageView v, Drawable d) {
        v.setImageDrawable(d);
        if (Build.VERSION.SDK_INT < 28 || !(d instanceof AnimatedImageDrawable)) return;
        AnimatedImageDrawable a = (AnimatedImageDrawable) d;
        if (on(v.getContext())) { a.start(); return; }
        float density = v.getResources().getDisplayMetrics().density;
        v.setForeground(new PlayMark(density));
        v.setContentDescription(L.t("Показать анимацию"));
        v.setOnClickListener(x -> {
            if (a.isRunning()) { a.stop(); v.setForeground(new PlayMark(density)); }
            else { a.start(); v.setForeground(null); }
        });
    }

    private static final class PlayMark extends Drawable {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float d;
        PlayMark(float density) { d = density; }
        @Override public void draw(Canvas c) {
            float x = getBounds().exactCenterX(), y = getBounds().exactCenterY();
            p.setColor(0xA6000000);
            c.drawCircle(x, y, 26 * d, p);
            p.setColor(0xFFFFFFFF);
            android.graphics.Path t = new android.graphics.Path();
            t.moveTo(x - 7 * d, y - 11 * d); t.lineTo(x + 12 * d, y); t.lineTo(x - 7 * d, y + 11 * d); t.close();
            c.drawPath(t, p);
        }
        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(android.graphics.ColorFilter f) {}
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    // ------------------------------------------------------------ "working…" marks

    /** Asks for a "working…" mark's next picture: the next frame, or with motion off a little later
     *  (its parts are lit in turn, so it still says that work goes on). Call it from onDraw. */
    static void next(View v, boolean moving) {
        if (moving) v.postInvalidateOnAnimation(); else v.postInvalidateDelayed(200);
    }

    static void dots(Canvas c, Paint p, float x, float y, float gap, float r, int color, long ms) {
        p.setStyle(Paint.Style.FILL);
        for (int i = 0; i < 3; i++) {
            p.setColor(Ui.alpha(color, i == MotionRule.lit(ms) ? 1f : 0.35f));
            c.drawCircle(x + (i - 1) * gap, y, r, p);
        }
    }

    /** A turning arc; three dots with motion off. Android's ProgressBar stands still when the system's
     *  animations are off, and cannot be stopped when only ours are. */
    static final class Spinner extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int color;

        Spinner(Context c, int color) { super(c); this.color = color; }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), m = w / 2f, y = getHeight() / 2f;
            long t = SystemClock.uptimeMillis();
            boolean moving = on(getContext());
            if (moving) {
                float sw = w * .11f, r = m - sw;
                p.setStyle(Paint.Style.STROKE);
                p.setStrokeWidth(sw);
                p.setStrokeCap(Paint.Cap.ROUND);
                p.setColor(color);
                c.drawArc(m - r, y - r, m + r, y + r, t % 1000 * .36f, 270, false, p);
            } else dots(c, p, m, y, w * .34f, w * .11f, color, t);
            next(this, moving);
        }
    }

    /** A bar with a share done, or only "working": a piece that runs along it (motion off: thirds lit in turn). */
    static final class Bar extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int color, max;
        private int done;
        private boolean busy;

        Bar(Context c, int color, int max) { super(c); this.color = color; this.max = max; }

        void busy() { busy = true; invalidate(); }
        void done(int n) { busy = false; done = n; invalidate(); }

        private void piece(Canvas c, float from, float to) {
            float w = getWidth(), h = getHeight(), r = h / 2f;
            from = Math.max(0, from) * w; to = Math.min(1, to) * w;
            if (to > from) c.drawRoundRect(from, 0, to, h, r, r, p);
        }

        @Override protected void onDraw(Canvas c) {
            p.setColor(Ui.alpha(color, 0.2f));
            piece(c, 0, 1);
            p.setColor(color);
            if (!busy) { piece(c, 0, done / (float) max); return; }
            long t = SystemClock.uptimeMillis();
            boolean moving = on(getContext());
            if (moving) {
                float f = t % 1400 / 1400f * 1.35f;
                piece(c, f - .35f, f);
            } else {
                int i = MotionRule.lit(t);
                piece(c, i / 3f, (i + 1) / 3f);
            }
            next(this, moving);
        }
    }
}
