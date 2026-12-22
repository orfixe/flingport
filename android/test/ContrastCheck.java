// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** JVM self-check of text contrast (WCAG 4.5:1) from the widget colour files and the
 *  hardcoded FlingPort theme colours, light and dark, no phone needed:
 *    cd android && javac -d build/check test/ContrastCheck.java \
 *      && java -ea -cp build/check app.fling.ContrastCheck */
public final class ContrastCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS ContrastCheck " + ContrastCheck.checks + " " + ContrastCheck.failures)));
    }

    private static int failures, checks;

    public static void main(String[] a) throws Exception {
        Path light = Path.of("res/values/widget.xml");
        Path dark = Path.of("res/values-night/widget.xml");
        String L = Files.readString(light, StandardCharsets.UTF_8);
        String D = Files.readString(dark, StandardCharsets.UTF_8);

        text("light widget fg on bg", color(L, "widget_fg"), color(L, "widget_bg"));
        text("light widget fg on card", color(L, "widget_fg"), color(L, "widget_card"));
        text("light widget dim on bg", color(L, "widget_dim"), color(L, "widget_bg"));
        text("light widget dim on card", color(L, "widget_dim"), color(L, "widget_card"));
        graphic("light widget unknown on bg", color(L, "widget_unknown"), color(L, "widget_bg"));
        graphic("light widget unknown on card", color(L, "widget_unknown"), color(L, "widget_card"));
        text("light widget power white on red", 0xFFFFFFFF, color(L, "widget_power"));

        text("dark widget fg on bg", color(D, "widget_fg"), color(D, "widget_bg"));
        text("dark widget fg on card", color(D, "widget_fg"), color(D, "widget_card"));
        text("dark widget dim on bg", color(D, "widget_dim"), color(D, "widget_bg"));
        text("dark widget dim on card", color(D, "widget_dim"), color(D, "widget_card"));
        graphic("dark widget unknown on bg", color(D, "widget_unknown"), color(D, "widget_bg"));
        graphic("dark widget unknown on card", color(D, "widget_unknown"), color(D, "widget_card"));

        int lightPage = 0xFFF2F2F7, lightCard = 0xFFFFFFFF, lightFg = 0xFF1C1C1E;
        int darkPage = 0xFF000000, darkFg = 0xFFFFFFFF;
        text("light mute 0.64 on page", blend(lightFg, lightPage, 0.64f), lightPage);
        text("light mute 0.64 on card", blend(lightFg, lightCard, 0.64f), lightCard);
        text("dark mute 0.64 on black", blend(darkFg, darkPage, 0.64f), darkPage);
        check("old mute 0.6 fails on light page", contrast(blend(lightFg, lightPage, 0.6f), lightPage) < 4.5f);

        text("light greenInk on page", 0xFF1B7A32, lightPage);
        text("light orangeInk on page", 0xFF8A5200, lightPage);
        text("light redInk on page", 0xFFC62828, lightPage);
        text("light greenInk on card", 0xFF1B7A32, lightCard);
        text("light orangeInk on card", 0xFF8A5200, lightCard);
        text("light redInk on card", 0xFFC62828, lightCard);
        text("dark green on black", 0xFF30D158, darkPage);
        text("dark orange on black", 0xFFFF9F0A, darkPage);
        text("dark red on black", 0xFFFF453A, darkPage);

        check("light fill green is not text-safe", contrast(0xFF28C840, lightPage) < 4.5f);
        check("light fill orange is not text-safe", contrast(0xFFE08600, lightPage) < 4.5f);
        check("light fill red is not text-safe", contrast(0xFFFF3B30, lightPage) < 4.5f);
        check("default blue accent on light page needs ink", contrast(0xFF1A73E8, lightPage) < 4.5f);
        text("default blue darkened two steps", 0xFF1667D1, lightPage);

        if (failures > 0) System.exit(1);
    }

    private static int color(String xml, String name) {
        Matcher m = Pattern.compile("<color name=\"" + name + "\">#([0-9A-Fa-f]{6})</color>").matcher(xml);
        if (!m.find()) { check("missing colour " + name, false); return 0; }
        return 0xFF000000 | Integer.parseInt(m.group(1), 16);
    }

    private static void text(String what, int fg, int bg) {
        check(what + " " + String.format("%.2f", contrast(fg, bg)), contrast(fg, bg) >= 4.5f);
    }

    private static void graphic(String what, int fg, int bg) {
        check(what + " " + String.format("%.2f", contrast(fg, bg)), contrast(fg, bg) >= 3.0f);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    static float contrast(int a, int b) {
        float la = lum(a), lb = lum(b);
        if (la < lb) { float t = la; la = lb; lb = t; }
        return (la + 0.05f) / (lb + 0.05f);
    }

    private static float lum(int c) {
        return 0.2126f * lin((c >> 16) & 255) + 0.7152f * lin((c >> 8) & 255) + 0.0722f * lin(c & 255);
    }

    private static float lin(int v) {
        float c = v / 255f;
        return c <= 0.04045f ? c / 12.92f : (float) Math.pow((c + 0.055) / 1.055, 2.4);
    }

    private static int blend(int fg, int bg, float a) {
        int r = Math.round(((fg >> 16) & 255) * a + ((bg >> 16) & 255) * (1 - a));
        int g = Math.round(((fg >> 8) & 255) * a + ((bg >> 8) & 255) * (1 - a));
        int b = Math.round((fg & 255) * a + (bg & 255) * (1 - a));
        return 0xFF000000 | (r << 16) | (g << 8) | b;
    }
}
