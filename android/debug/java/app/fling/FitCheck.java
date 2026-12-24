// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.os.Build;
import android.text.Layout;
import android.view.View;
import android.view.ViewGroup;
import android.view.inspector.WindowInspector;
import android.widget.FrameLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Debug builds only: which words don't fit. Everything in the app's windows now (what is below the fold too),
 *  or with --es widgets 1 every widget kind at its smallest size, in the language, font and screen that are set
 *  (--es page look, --es screen KeysActivity open what adb may not; the rest goes along: --es screen LiveActivity --es host 127.0.0.1):
 *    adb shell am broadcast -n app.fling.debug/app.fling.FitCheck [--es widgets 1]
 *  --es tv 10.0.2.2: that TV is chosen in the app in front, while a finger or letters are still on the last one.
 *  --es off 10.0.2.2: the sleep timer runs out for that TV now.
 *  --es touch 1: what takes touches from less than 48 dp (with the reach Ui.Reach gives it), lies under another
 *  thing to tap, or has no name for TalkBack. */
public class FitCheck extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        StringBuilder out = new StringBuilder();
        if (i.hasExtra("page")) {                                         // a settings page, from the main screen in front
            c.startActivity(new Intent(c, SettingsActivity.class).putExtra("page", i.getStringExtra("page")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("screen")) {
            c.startActivity(new Intent().setClassName(c, "app.fling." + i.getStringExtra("screen")).putExtras(i).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("off")) SleepTimer.set(c, i.getStringExtra("off"), 0, null);
        else if (i.hasExtra("tv")) {
            for (View v : WindowInspector.getGlobalWindowViews()) for (Context x = v.findViewById(android.R.id.content) == null ? null
                    : ((ViewGroup) v.findViewById(android.R.id.content)).getChildAt(0).getContext(); x instanceof android.content.ContextWrapper; x = ((android.content.ContextWrapper) x).getBaseContext())
                if (x instanceof MainActivity && out.length() == 0) try {
                    java.lang.reflect.Method m = MainActivity.class.getDeclaredMethod("selectHost", String.class, String.class);
                    m.setAccessible(true);
                    m.invoke(x, i.getStringExtra("tv"), i.getStringExtra("tv"));
                    out.append("chosen");
                } catch (Exception e) { out.append(e); }
        } else if (i.hasExtra("setup")) {                                 // a widget's setup; first: adb shell appwidget grantbind --package app.fling.debug
            android.appwidget.AppWidgetHost host = new android.appwidget.AppWidgetHost(c, 7);
            int id = host.allocateAppWidgetId();
            boolean ok = android.appwidget.AppWidgetManager.getInstance(c).bindAppWidgetIdIfAllowed(id, new android.content.ComponentName(c, "app.fling." + i.getStringExtra("setup")));
            out.append("bound ").append(ok);
            c.startActivity(new Intent(c, WidgetConfigActivity.class).putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID, id).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("widgets")) widgets(c, out);
        else if (i.hasExtra("touch")) {
            java.util.List<View> all = WindowInspector.getGlobalWindowViews(), keys = new java.util.ArrayList<>();
            keys(all.get(all.size() - 1), keys);                          // the window in front
            touch(keys, out);
        }
        else if (Build.VERSION.SDK_INT >= 29) for (View v : WindowInspector.getGlobalWindowViews()) walk(v, v, out);
        setResultData(out.length() == 0 ? "fits" : out.toString());
    }

    private static void keys(View v, java.util.List<View> out) {
        if (v.getVisibility() != View.VISIBLE || v.getWidth() == 0 || v.getHeight() == 0) return;
        if (v.isClickable() && v.isEnabled()) out.add(v);
        if (v instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++) keys(((ViewGroup) v).getChildAt(i), out);
    }

    private static android.graphics.Rect place(View v) {
        int[] p = new int[2];
        v.getLocationInWindow(p);
        return new android.graphics.Rect(p[0], p[1], p[0] + v.getWidth(), p[1] + v.getHeight());
    }

    /** Where a touch still reaches it: its own place, or up to 48 dp inside a box with Ui.Reach. */
    private static android.graphics.Rect reach(View v) {
        android.graphics.Rect own = place(v), best = own;
        int min = Math.round(48 * v.getResources().getDisplayMetrics().density);
        boolean near = true;
        for (android.view.ViewParent p = v.getParent(); p instanceof ViewGroup; p = p.getParent(), near = false) {
            if (!(((ViewGroup) p).getTouchDelegate() instanceof Ui.Reach)) continue;
            if (!near) try {
                java.lang.reflect.Field f = Ui.Reach.class.getDeclaredField("inside");
                f.setAccessible(true);
                View row = (View) v.getParent();                          // a segment's row reaches for all its segments
                java.util.List<?> its = (java.util.List<?>) f.get(((ViewGroup) p).getTouchDelegate());
                if (!its.contains(v) && !its.contains(row) && row.getParent() != p) continue;
            } catch (Exception e) { continue; }
            android.graphics.Rect r = new android.graphics.Rect(own), box = place((View) p);
            r.inset(-Math.max(0, (min - own.width() + 1) / 2), -Math.max(0, (min - own.height() + 1) / 2));
            if (r.intersect(box) && r.width() * r.height() > best.width() * best.height()) best = r;
        }
        return best;
    }

    private static void touch(java.util.List<View> keys, StringBuilder out) {
        for (int i = 0; i < keys.size(); i++) {
            View v = keys.get(i);
            float d = v.getResources().getDisplayMetrics().density;
            android.graphics.Rect r = reach(v), own = place(v);
            if (Math.min(r.width(), r.height()) < 47.4f * d) out.append(Math.round(r.width() / d)).append('x').append(Math.round(r.height() / d)).append(" dp: ").append(name(v)).append('\n');
            if (name(v).startsWith("?")) out.append("no name: ").append(name(v)).append('\n');
            for (int k = i + 1; k < keys.size(); k++) {
                View w = keys.get(k);
                boolean inside = false;
                for (android.view.ViewParent p = w.getParent(); p != null; p = p.getParent()) if (p == v) inside = true;
                android.graphics.Rect both = new android.graphics.Rect(own);
                if (!inside && both.intersect(place(w)) && both.width() > 2 * d && both.height() > 2 * d)
                    out.append("over each other ").append(Math.round(both.width() / d)).append('x').append(Math.round(both.height() / d)).append(" dp: ").append(name(v)).append(" / ").append(name(w)).append('\n');
            }
        }
    }

    private static String name(View v) {
        if (v.getContentDescription() != null && v.getContentDescription().length() > 0) return v.getContentDescription().toString();
        StringBuilder s = new StringBuilder();
        words(v, s);
        if (s.length() > 0) return s.toString();
        return "?" + v.getClass().getSimpleName() + " " + place(v).toShortString();
    }

    private static void words(View v, StringBuilder s) {
        if (v instanceof TextView) {
            CharSequence t = ((TextView) v).getText().length() > 0 ? ((TextView) v).getText() : ((TextView) v).getHint();
            if (t != null) s.append(t).append(' ');
        }
        if (v instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++) {
            View c = ((ViewGroup) v).getChildAt(i);
            if (c.getVisibility() == View.VISIBLE && c.getContentDescription() != null) s.append(c.getContentDescription()).append(' ');
            else if (c.getVisibility() == View.VISIBLE) words(c, s);
        }
    }

    private static void walk(View v, View window, StringBuilder out) {
        if (v.getVisibility() != View.VISIBLE || v.getWidth() == 0 && v.getHeight() == 0 && !(v instanceof TextView)) return;
        if (v instanceof TextView && ((TextView) v).getText().length() > 0) text((TextView) v, window, out);
        if (v instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++) walk(((ViewGroup) v).getChildAt(i), window, out);
    }

    private static void text(TextView t, View window, StringBuilder out) {
        Layout l = t.getLayout();
        String why = null;
        if (l == null) why = "no layout";
        else {
            int lines = Math.min(l.getLineCount(), t.getMaxLines() > 0 ? t.getMaxLines() : l.getLineCount());
            for (int k = 0; k < l.getLineCount(); k++) if (l.getEllipsisCount(k) > 0) why = "cut with an ellipsis";
            if (lines < l.getLineCount()) why = "lines missing";
            int room = t.getHeight() - t.getCompoundPaddingTop() - t.getCompoundPaddingBottom(), tall = l.getLineTop(lines);
            if (why == null && tall > room + 2) why = "too low: " + room + " of " + tall + " px";
            int wide = t.getWidth() - t.getCompoundPaddingLeft() - t.getCompoundPaddingRight();
            for (int k = 0; k < lines && why == null; k++) {
                if (l.getLineMax(k) > wide + 2 && l.getEllipsisCount(k) == 0) why = "too narrow: " + wide + " of " + Math.round(l.getLineMax(k)) + " px";
                int end = l.getLineEnd(k);
                CharSequence s = l.getText();
                if (k < lines - 1 && end > 0 && end < s.length() && Character.isAlphabetic(s.charAt(end - 1)) && Character.isAlphabetic(s.charAt(end))
                        && Character.UnicodeBlock.of(s.charAt(end)) != Character.UnicodeBlock.THAI && !Character.isIdeographic(s.charAt(end))
                        ) why = "a word broken in two";
            }
        }
        // pushed out of a parent that doesn't scroll
        int x = 0, y = 0;
        View at = t;
        while (why == null && at != window && at.getParent() instanceof View) {
            x += at.getLeft() - (at == t ? 0 : at.getScrollX());        // a single centred line scrolls inside itself
            y += at.getTop() - (at == t ? 0 : at.getScrollY());
            ViewGroup p = (ViewGroup) at.getParent();
            if (p instanceof android.widget.HorizontalScrollView) break;
            boolean scrolls = p instanceof ScrollView || p instanceof android.widget.AbsListView;
            if (x < -2 || x + t.getWidth() > p.getWidth() + 2) why = "out of its place sideways";
            else if (!scrolls && (y < -2 || y + t.getHeight() > p.getHeight() + 2)) why = "out of its place up or down";
            if (scrolls) break;
            at = p;
        }
        if (why != null) out.append(why).append(" (").append(Math.round(t.getTextSize() / t.getResources().getDisplayMetrics().density * 10) / 10f).append(" dp, ").append(t.getWidth()).append('x').append(t.getHeight()).append(l == null ? "" : ", " + l.getLineCount() + " lines, " + l.getHeight()).append(')').append(": ").append(t.getText().toString().replace('\n', ' ')).append('\n');
    }

    /** {kind, width, height}: the smallest size each appwidget-provider allows. */
    private static void widgets(Context c, StringBuilder out) {
        L.init(c);
        Context t = c.createConfigurationContext(new Configuration(c.getResources().getConfiguration()));
        t.setTheme(android.R.style.Theme_DeviceDefault_DayNight);
        for (int k = 0; RemoteWidget.has(k); k++) {
            final int layout = RemoteWidget.layoutOf(k);
            final String name = c.getResources().getResourceEntryName(layout);
            int[] least = least(c, c.getResources().getIdentifier(name, "xml", c.getPackageName()));
            for (int state = 0; state < 5; state++) {
                RemoteWidget.Shown s = new RemoteWidget.Shown();
                s.host = state == 3 ? null : "192.0.2.10";
                s.name = state == 3 ? L.t("Откройте FlingPort") : L.t("ТВ");
                s.dot = state == 1 ? WidgetState.OFFLINE : WidgetState.ONLINE;
                s.power = state == 0 ? 1 : -1;
                s.vol = state == 0 ? 25 : -1;
                s.max = 25;
                s.muted = false;
                if (state == 2) { s.vol = 3; s.power = 1; s.muted = true; }
                if (state == 4) s.line = L.t("Свяжите ТВ в приложении");
                if (layout == R.layout.widget_apps && state == 0) for (int a = 0; a < 4; a++) s.tiles.add(TvApps.TV_APPS[a]);
                for (int[] more : new int[][]{{0, 0}, {70, 0}, {70, 40}, {160, 0}, {160, 60}}) {       // and the sizes a little above it
                    int w = least[0] + more[0], h = least[1] + more[1];
                    draw(t, layout, w, h, s, name + " " + w + "x" + h + " state " + state, out);
                }
            }
        }
    }

    private static int[] least(Context c, int xml) {
        int w = 0, h = 0;
        try (android.content.res.XmlResourceParser p = c.getResources().getXml(xml)) {
            while (p.next() != org.xmlpull.v1.XmlPullParser.START_TAG) { }
            String ns = "http://schemas.android.com/apk/res/android";
            String a = p.getAttributeValue(ns, "minResizeWidth"), b = p.getAttributeValue(ns, "minResizeHeight");
            if (a == null) a = p.getAttributeValue(ns, "minWidth");
            if (b == null) b = p.getAttributeValue(ns, "minHeight");
            w = Math.round(Float.parseFloat(a.replaceAll("[^0-9.]", "")));
            h = Math.round(Float.parseFloat(b.replaceAll("[^0-9.]", "")));
        } catch (Exception e) { Diag.log("widget", "size: " + e); }
        return new int[]{w, h};
    }

    private static void draw(Context c, int layout, int w, int h, RemoteWidget.Shown s, String what, StringBuilder out) {
        float d = c.getResources().getDisplayMetrics().density;
        int pw = Math.round(w * d), ph = Math.round(h * d);
        FrameLayout box = new FrameLayout(c);
        View v = RemoteWidget.views(c, layout, w, h, s).apply(c, box);
        box.addView(v, new FrameLayout.LayoutParams(pw, ph));
        box.measure(View.MeasureSpec.makeMeasureSpec(pw, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(ph, View.MeasureSpec.EXACTLY));
        box.layout(0, 0, pw, ph);
        StringBuilder one = new StringBuilder();
        walk(box, box, one);
        if (one.length() > 0) out.append("[").append(what).append("] ").append(one);
    }
}
