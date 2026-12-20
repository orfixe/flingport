// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.graphics.Typeface;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** Settings → About → Open-source licences: the texts that travel inside the APK —
 *  assets/licenses/ (build.gradle.kts copies the port's LICENSE, NOTICE, CREDITS and
 *  THIRD-PARTY-NOTICES, the Apache-2.0 text, openscreen's BSD licence) and assets/mm/licenses/
 *  (the widget runtime's libraries). A list, then one text at a time, as the files are. */
final class Licences {
    private Licences() {}

    static final String DIR = "licenses", WIDGETS = "mm/licenses";

    /** The port's files in the order a reader wants them; any other file comes after, by name. */
    private static final String[] ORDER = {"LICENSE", "NOTICE", "CREDITS.md", "THIRD-PARTY-NOTICES.md",
            "Apache-2.0.txt", "openscreen-BSD-3-Clause.txt"};

    /** What a file is, in a line. */
    static String describe(String path) {
        if (path.startsWith(WIDGETS + "/")) {
            String n = path.substring(WIDGETS.length() + 1);
            if (n.endsWith(".txt")) n = n.substring(0, n.length() - 4);
            return L.t("Виджеты") + ": " + n;
        }
        switch (path.substring(path.lastIndexOf('/') + 1)) {
            case "LICENSE": return L.t("Лицензия Flingport (MIT)");
            case "NOTICE": return L.t("Уведомление об авторстве");
            case "CREDITS.md": return L.t("Авторы и благодарности");
            case "THIRD-PARTY-NOTICES.md": return L.t("Сторонние компоненты");
            case "Apache-2.0.txt": return L.t("Apache 2.0: AndroidX, Material, scrcpy-server");
            case "openscreen-BSD-3-Clause.txt": return L.t("BSD 3-Clause: корневые сертификаты Cast (openscreen)");
            default: return path.substring(path.lastIndexOf('/') + 1);
        }
    }

    /** Asset paths: the port's folder first (known names in ORDER, then the rest), then the widgets'. */
    static List<String> files(String[] port, String[] widgets) {
        List<String> out = new ArrayList<>();
        List<String> have = new ArrayList<>(Arrays.asList(port == null ? new String[0] : port));
        for (String n : ORDER) if (have.remove(n)) out.add(DIR + "/" + n);
        Collections.sort(have);
        for (String n : have) out.add(DIR + "/" + n);
        List<String> w = new ArrayList<>(Arrays.asList(widgets == null ? new String[0] : widgets));
        Collections.sort(w, String.CASE_INSENSITIVE_ORDER);
        for (String n : w) out.add(WIDGETS + "/" + n);
        return out;
    }

    private static String[] list(Activity a, String dir) {
        try { return a.getAssets().list(dir); } catch (Exception e) { return null; }
    }

    static void show(Activity a, Ui ui) {
        List<String> paths = files(list(a, DIR), list(a, WIDGETS));
        if (paths.isEmpty()) {
            ui.ask(a, L.t("Лицензии открытого ПО"), L.t("Тексты лицензий не найдены в этой сборке."), null,
                    new String[]{L.t("Закрыть")}, new Runnable[]{null});
            return;
        }
        LinearLayout col = ui.col();
        TextView intro = ui.text(L.t("Flingport распространяется по лицензии MIT и использует компоненты с открытым кодом. Нажмите на файл, чтобы прочитать его."),
                14, ui.fgA(0.7f), false);
        intro.setLineSpacing(ui.dp(2), 1f);
        col.addView(intro, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
        final android.app.Dialog[] dialog = new android.app.Dialog[1];
        for (String p : paths) {
            Ui.Row r = ui.row(describe(p), "clipboard", null, false, v -> {
                if (dialog[0] != null) dialog[0].dismiss();
                text(a, ui, p);
            });
            col.addView(r);
        }
        dialog[0] = ui.ask(a, L.t("Лицензии открытого ПО"), null, scroll(a, col), new String[]{L.t("Закрыть")}, new Runnable[]{null});
    }

    private static void text(Activity a, Ui ui, String path) {
        String name = path.substring(path.lastIndexOf('/') + 1), body;
        try (InputStream in = a.getAssets().open(path)) { body = read(in); }
        catch (Exception e) { body = L.t("Не удалось открыть файл") + ": " + name; }
        TextView t = ui.text(body, 12, ui.fgA(0.8f), false);
        t.setTypeface(Typeface.MONOSPACE);
        t.setTextIsSelectable(true);
        t.setLineSpacing(ui.dp(1), 1f);
        ui.ask(a, describe(path), null, scroll(a, t), new String[]{L.t("Назад"), L.t("Закрыть")},
                new Runnable[]{() -> show(a, ui), null});
    }

    /** Long text scrolls inside the dialog; its buttons stay on screen (as in Help). */
    private static ScrollView scroll(Activity a, android.view.View content) {
        ScrollView sv = new ScrollView(a) {
            @Override protected void onMeasure(int w, int h) {
                int max = (int) (getResources().getDisplayMetrics().heightPixels * 0.6f);
                super.onMeasure(w, MeasureSpec.makeMeasureSpec(max, MeasureSpec.AT_MOST));
            }
        };
        sv.addView(content);
        return sv;
    }

    static String read(InputStream in) throws java.io.IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
        return out.toString(StandardCharsets.UTF_8.name());
    }
}
