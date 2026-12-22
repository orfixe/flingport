// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** JVM self-check of LangPacks: keys exist in L.java, placeholders match, missing keys fall back.
 *    cd android && javac -encoding UTF-8 -d build/check src/app/fling/LangPacks.java test/LangPacksCheck.java \
 *      && java -ea -cp build/check app.fling.LangPacksCheck */
public final class LangPacksCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() ->
                System.out.println("CHECKS LangPacksCheck " + LangPacksCheck.checks + " " + LangPacksCheck.failures)));
    }

    private static int failures, checks;
    private static final Pattern PH = Pattern.compile("\\{[^}]+\\}|%\\d+\\$[sdif]|%[sdif]");
    private static final Pattern E = Pattern.compile(
            "e\\(\\s*\"((?:[^\"\\\\]|\\\\.)*)\"\\s*,\\s*\"((?:[^\"\\\\]|\\\\.)*)\"", Pattern.DOTALL);

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) {
            failures++;
            System.out.println("FAILED: " + what);
        }
    }

    private static String unescape(String s) {
        return s.replace("\\n", "\n").replace("\\\"", "\"").replace("\\\\", "\\");
    }

    private static Set<String> placeholders(String s) {
        Set<String> out = new HashSet<>();
        Matcher m = PH.matcher(s);
        while (m.find()) out.add(m.group());
        return out;
    }

    public static void main(String[] a) throws Exception {
        check("24 language codes", LangPacks.CODES.length == 24);
        check("en and ru stay built-in", LangPacks.supported("en") && LangPacks.supported("ru"));
        check("German is supported", LangPacks.supported("de"));
        check("unknown is not supported", !LangPacks.supported("xx"));
        check("pt-BR maps to pt", "pt".equals(LangPacks.mapLanguage("pt-BR")));
        check("empty maps to en", "en".equals(LangPacks.mapLanguage("")));
        check("zh-Hans-CN maps to zh", "zh".equals(LangPacks.mapLanguage("zh-Hans-CN")));
        check("in is Indonesian", "id".equals(LangPacks.mapLanguage("in")));
        check("kok is not Korean", "en".equals(LangPacks.mapLanguage("kok")));
        check("arn is not Arabic", "en".equals(LangPacks.mapLanguage("arn")));
        check("et is English", "en".equals(LangPacks.mapLanguage("et")));
        check("Link has two meanings and stays English", LangPacks.of("de", "Link") == null);
        check("missing pack key is null (English fallback)", LangPacks.of("de", "___no_such_key___") == null);
        check("German Language", "Sprache".equals(LangPacks.of("de", "Language")));
        check("English has no pack row", LangPacks.of("en", "Language") == null);
        check("Russian has no pack row", LangPacks.of("ru", "Language") == null);
        check("continueIn falls back to English", LangPacks.continueIn("xx").equals(LangPacks.continueIn("en")));

        Path ljava = Path.of("src/app/fling/L.java");
        check("L.java is readable", Files.isRegularFile(ljava));
        String src = Files.readString(ljava, StandardCharsets.UTF_8);
        Set<String> english = new HashSet<>();
        Matcher em = E.matcher(src);
        while (em.find()) english.add(unescape(em.group(2)));
        check("L.java English strings loaded", english.size() > 100);

        Path packs = Path.of("src/app/fling/LangPacks.java");
        String lp = Files.readString(packs, StandardCharsets.UTF_8);
        int keysAt = lp.indexOf("private static final String[] KEYS");
        int keysEnd = lp.indexOf("};", keysAt);
        check("KEYS block found", keysAt > 0 && keysEnd > keysAt);
        Matcher km = Pattern.compile("\"((?:[^\"\\\\]|\\\\.)*)\"").matcher(lp.substring(keysAt, keysEnd));
        int nKeys = 0;
        while (km.find()) {
            String key = unescape(km.group(1));
            nKeys++;
            boolean inL = english.contains(key) || "Continue…".equals(key);
            check("KEYS entry in L.java: " + key, inL);
            if ("Link".equals(key)) continue;               // dropped on purpose, see LangPacks.pack
            for (String code : LangPacks.CODES) {
                if ("en".equals(code) || "ru".equals(code)) continue;
                String tr = LangPacks.of(code, key);
                check(code + " has " + key, tr != null && !tr.isBlank());
                if (tr != null) {
                    check(code + " placeholders " + key, placeholders(key).equals(placeholders(tr)));
                }
            }
        }
        check("KEYS is not empty", nKeys >= 90);

        for (String code : LangPacks.CODES) {
            check("native name " + code, LangPacks.nativeName(code) != null && !LangPacks.nativeName(code).isBlank());
            check("continue " + code, LangPacks.continueIn(code) != null && !LangPacks.continueIn(code).isBlank());
            check("flag " + code, LangPacks.flag(code) != null && !LangPacks.flag(code).isBlank());
        }
        check("auto flag", "🌐".equals(LangPacks.flag("auto")));
        check("0.13.4 pref en stays en", LangPacks.supported("en"));
        check("0.13.4 pref ru stays ru", LangPacks.supported("ru"));
    }
}
