// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;

/** The icon in the launcher: one drawing (Fling's own mark, CREDITS.md) in several colours. Each is a
 *  launcher entry in the manifest and one of them is on. The first keeps the name the app has always
 *  had there, so icons already on home screens stay. Never remove an entry from the manifest: whoever
 *  has it chosen would be left without an icon. */
final class AppIcon {
    static final class Look {
        final String id, entry;
        final int icon;
        Look(String id, String entry, int icon) { this.id = id; this.entry = "app.fling." + entry; this.icon = icon; }
    }

    static final Look[] ALL = {
            new Look("fling", "MainActivity", R.mipmap.ic_launcher),
            new Look("you", "IconYou", R.mipmap.ic_launcher_you),
            new Look("night", "IconNight", R.mipmap.ic_launcher_night),
            new Look("paper", "IconPaper", R.mipmap.ic_launcher_paper),
            new Look("sea", "IconSea", R.mipmap.ic_launcher_sea),
            new Look("sunset", "IconSunset", R.mipmap.ic_launcher_sunset),
            new Look("forest", "IconForest", R.mipmap.ic_launcher_forest),
            new Look("graphite", "IconGraphite", R.mipmap.ic_launcher_graphite)};

    static String name(String id) {
        switch (id) {
            case "you": return L.t("Цвета обоев");
            case "night": return L.t("Ночь");
            case "paper": return L.t("Бумага");
            case "sea": return L.t("Море");
            case "sunset": return L.t("Закат");
            case "forest": return L.t("Лес");
            case "graphite": return L.t("Графит");
            default: return L.t("Авторская");
        }
    }

    static Look now(Context c) {
        for (Look l : ALL)
            if (c.getPackageManager().getComponentEnabledSetting(of(c, l)) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED) return l;
        return ALL[0];
    }

    /** The new entry first: never a moment without one. */
    static void set(Context c, Look to) {
        PackageManager pm = c.getPackageManager();
        pm.setComponentEnabledSetting(of(c, to), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP);
        for (Look l : ALL) if (l != to)
            pm.setComponentEnabledSetting(of(c, l), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
    }

    private static ComponentName of(Context c, Look l) { return new ComponentName(c, l.entry); }
}
