// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.graphics.drawable.AdaptiveIconDrawable;
import android.graphics.drawable.AnimatedVectorDrawable;
import android.os.Build;
import android.widget.ImageView;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;

/** The icon in the launcher: one drawing (Fling's own mark, CREDITS.md) in several colours. Each is a
 *  launcher entry in the manifest and one of them is on. The first keeps the name the app has always
 *  had there, so icons already on home screens stay. Never remove an entry from the manifest: whoever
 *  has it chosen would be left without an icon. */
final class AppIcon {
    static final class Look {
        final String id, entry, theme, accent;
        final boolean black;
        final int icon, animation, splash, still;
        Look(String id, String theme, String accent, String entry, int icon, int animation, int splash, int still) {
            this.theme = theme;
            this.accent = accent;
            this.black = "night".equals(id);
            this.id = id;
            this.entry = "app.fling." + entry;
            this.icon = icon;
            this.animation = animation;
            this.splash = splash;
            this.still = still;
        }

        boolean matches(Context c) {
            return theme.equals(Ui.theme(c)) && accent.equals(Ui.accentId(c)) && black == Ui.amoled(c);
        }
    }

    static final Look[] ALL = {
            new Look("fling", "system", "blue", "MainActivity", R.mipmap.ic_launcher,
                    R.drawable.ic_fling_splash, R.style.FlingSplashFling, R.style.FlingSplashFlingStill),
            new Look("you", "system", "you", "IconYou", R.mipmap.ic_launcher_you,
                    R.drawable.ic_fling_splash_you, R.style.FlingSplashYou, R.style.FlingSplashYouStill),
            new Look("night", "dark", "purple", "IconNight", R.mipmap.ic_launcher_night,
                    R.drawable.ic_fling_splash_night, R.style.FlingSplashNight, R.style.FlingSplashNightStill),
            new Look("paper", "light", "blue", "IconPaper", R.mipmap.ic_launcher_paper,
                    R.drawable.ic_fling_splash_paper, R.style.FlingSplashPaper, R.style.FlingSplashPaperStill),
            new Look("sea", "system", "teal", "IconSea", R.mipmap.ic_launcher_sea,
                    R.drawable.ic_fling_splash_sea, R.style.FlingSplashSea, R.style.FlingSplashSeaStill),
            new Look("sunset", "light", "pink", "IconSunset", R.mipmap.ic_launcher_sunset,
                    R.drawable.ic_fling_splash_sunset, R.style.FlingSplashSunset, R.style.FlingSplashSunsetStill),
            new Look("forest", "dark", "green", "IconForest", R.mipmap.ic_launcher_forest,
                    R.drawable.ic_fling_splash_forest, R.style.FlingSplashForest, R.style.FlingSplashForestStill),
            new Look("graphite", "system", "graphite", "IconGraphite", R.mipmap.ic_launcher_graphite,
                    R.drawable.ic_fling_splash_graphite, R.style.FlingSplashGraphite, R.style.FlingSplashGraphiteStill)};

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
        String want = c.getSharedPreferences("fling", Context.MODE_PRIVATE).getString("icon_want", null);
        if (want != null) for (Look l : ALL) if (l.id.equals(want)) return l;
        return shown(c);
    }

    /** The entry the launcher has now. */
    private static Look shown(Context c) {
        for (Look l : ALL)
            if (c.getPackageManager().getComponentEnabledSetting(of(c, l)) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED) return l;
        return ALL[0];
    }

    /** Chosen now, switched in the launcher once the app is off the screen: Android closes an app
     *  whose launcher entry is turned off, and the settings must not vanish under the finger. */
    static void set(Context c, Look to) {
        c.getSharedPreferences("fling", Context.MODE_PRIVATE).edit().putString("icon_want", to.id).apply();
    }

    private static int onScreen;
    private static boolean watching;

    /** Once per process: count the app's screens, and switch the icon when the last one is gone. */
    static void watch(final android.app.Application app) {
        if (watching) return;
        watching = true;
        final android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
        final Runnable gone = () -> { if (onScreen == 0) apply(app); };
        app.registerActivityLifecycleCallbacks(new android.app.Application.ActivityLifecycleCallbacks() {
            public void onActivityStarted(Activity a) { onScreen++; main.removeCallbacks(gone); }
            public void onActivityStopped(Activity a) {
                if (onScreen > 0) onScreen--;
                if (onScreen == 0 && !a.isChangingConfigurations()) main.postDelayed(gone, 700);   // not between two screens
            }
            public void onActivityCreated(Activity a, android.os.Bundle b) {}
            public void onActivityResumed(Activity a) {}
            public void onActivityPaused(Activity a) {}
            public void onActivitySaveInstanceState(Activity a, android.os.Bundle b) {}
            public void onActivityDestroyed(Activity a) {}
        });
    }

    /** The new entry first: never a moment without one. */
    static void apply(Context c) {
        android.content.SharedPreferences prefs = c.getSharedPreferences("fling", Context.MODE_PRIVATE);
        String want = prefs.getString("icon_want", null);
        if (want == null) return;
        Look to = null;
        for (Look l : ALL) if (l.id.equals(want)) to = l;
        prefs.edit().remove("icon_want").commit();
        if (to == null || to == shown(c)) return;
        PackageManager pm = c.getPackageManager();
        pm.setComponentEnabledSetting(of(c, to), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP);
        for (Look l : ALL) if (l != to)
            pm.setComponentEnabledSetting(of(c, l), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
    }

    // Android remembers the theme name across launches. Also migrate existing icon choices.
    static void syncSplash(Activity activity) {
        if (Build.VERSION.SDK_INT < 31) return;
        Look look = now(activity);
        boolean still = !Motion.on(activity);
        String key = look.id + (still ? ":still" : ":motion");
        android.content.SharedPreferences prefs = activity.getSharedPreferences("fling", Context.MODE_PRIVATE);
        if (key.equals(prefs.getString("splash_v2", null))) return;
        try {
            activity.getSplashScreen().setSplashScreenTheme(still ? look.still : look.splash);
            prefs.edit().putString("splash_v2", key).apply();
        } catch (RuntimeException unavailable) {
            android.util.Log.w("FlingPort", "Cannot persist splash theme", unavailable);
        }
    }

    // Same 108-unit layers and system mask as the launcher. Stop when a row is replaced.
    static void show(ImageView view, Look look, boolean repeat) {
        Context c = view.getContext();
        if (!Motion.on(c)) {
            view.setImageResource(look.icon);
            return;
        }
        AnimatedVectorDrawable avd = (AnimatedVectorDrawable) c.getDrawable(look.animation).mutate();
        view.setImageDrawable(new AdaptiveIconDrawable(null, avd));
        Runnable play = () -> {
            if (view.isAttachedToWindow() && Motion.on(c)) avd.start();
        };
        if (repeat) avd.registerAnimationCallback(new android.graphics.drawable.Animatable2.AnimationCallback() {
            @Override public void onAnimationEnd(android.graphics.drawable.Drawable d) {
                if (view.isAttachedToWindow()) view.postDelayed(play, 2600);
            }
        });
        view.addOnAttachStateChangeListener(new android.view.View.OnAttachStateChangeListener() {
            private boolean shown;
            @Override public void onViewAttachedToWindow(android.view.View v) {
                if (!shown || repeat) v.post(play);
                shown = true;
            }
            @Override public void onViewDetachedFromWindow(android.view.View v) {
                avd.stop();
                v.removeCallbacks(play);
            }
        });
    }

    private static ComponentName of(Context c, Look l) { return new ComponentName(c, l.entry); }
}
