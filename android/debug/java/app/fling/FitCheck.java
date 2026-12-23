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
 *    adb shell am broadcast -n app.fling.debug/app.fling.FitCheck [--es widgets 1] */
public class FitCheck extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        StringBuilder out = new StringBuilder();
        if (i.hasExtra("page")) {                                         // a settings page, from the main screen in front
            c.startActivity(new Intent(c, SettingsActivity.class).putExtra("page", i.getStringExtra("page")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("screen")) {
            c.startActivity(new Intent().setClassName(c, "app.fling." + i.getStringExtra("screen")).putExtras(i).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("setup")) {                                 // a widget's setup; first: adb shell appwidget grantbind --package app.fling.debug
            android.appwidget.AppWidgetHost host = new android.appwidget.AppWidgetHost(c, 7);
            int id = host.allocateAppWidgetId();
            boolean ok = android.appwidget.AppWidgetManager.getInstance(c).bindAppWidgetIdIfAllowed(id, new android.content.ComponentName(c, "app.fling." + i.getStringExtra("setup")));
            out.append("bound ").append(ok);
            c.startActivity(new Intent(c, WidgetConfigActivity.class).putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID, id).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (i.hasExtra("widgets")) widgets(c, out);
        else if (Build.VERSION.SDK_INT >= 29) for (View v : WindowInspector.getGlobalWindowViews()) walk(v, v, out);
        setResultData(out.length() == 0 ? "fits" : out.toString());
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
