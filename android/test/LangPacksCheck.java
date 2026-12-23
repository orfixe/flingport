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
        check("31 language codes", LangPacks.CODES.length == 31);
        // one list for every chooser, in one order: by the language's own name, Latin script first
        check("the order of the list", String.join(" ", LangPacks.CODES).equals(
                "az id cs de en es fr it hu nl uz pl pt ro sv vi tr el be ky kk ru uk hy ka ar hi th zh ja ko"));
        check("the names are in that order", String.join("|", LangPacks.NATIVE.values()).equals(
                "Azərbaycanca|Bahasa Indonesia|Čeština|Deutsch|English|Español|Français|Italiano|Magyar|Nederlands|Oʻzbekcha|Polski|"
                        + "Português|Română|Svenska|Tiếng Việt|Türkçe|Ελληνικά|Беларуская|Кыргызча|Қазақша|Русский|Українська|Հայերեն|ქართული|"
                        + "العربية|हिन्दी|ไทย|中文|日本語|한국어"));
        java.text.Collator byName = java.text.Collator.getInstance(java.util.Locale.ROOT);
        byName.setStrength(java.text.Collator.PRIMARY);
        for (int i = 1; i < 17; i++)                                        // the Latin part reads as an alphabet
            check("alphabetical: " + LangPacks.nativeName(LangPacks.CODES[i - 1]) + " < " + LangPacks.nativeName(LangPacks.CODES[i]),
                    byName.compare(LangPacks.nativeName(LangPacks.CODES[i - 1]), LangPacks.nativeName(LangPacks.CODES[i])) < 0);
        check("no auto in the list", !java.util.Arrays.asList(LangPacks.CODES).contains("auto"));
        // what a chooser shows: the phone's language, English, Russian, then the list above
        check("a Kazakh phone", String.join(" ", LangPacks.ordered("kk")).startsWith("kk en ru az id cs de es fr "));
        check("an English phone", String.join(" ", LangPacks.ordered("en")).startsWith("en ru az id cs de es fr "));
        check("a Russian phone", String.join(" ", LangPacks.ordered("ru")).startsWith("ru en az id cs de es fr "));
        check("an unknown language", String.join(" ", LangPacks.ordered("xx")).startsWith("en ru az "));
        for (String system : LangPacks.CODES) {
            java.util.List<String> expected = new java.util.ArrayList<>(java.util.Arrays.asList(LangPacks.CODES));
            for (String first : new String[]{"ru", "en", system}) {
                expected.remove(first);
                expected.add(0, first);
            }
            check("complete chooser order for " + system, expected.equals(java.util.Arrays.asList(LangPacks.ordered(system))));
        }
        check("nothing lost or doubled", LangPacks.ordered("kk").length == 31 && new java.util.HashSet<>(java.util.Arrays.asList(LangPacks.ordered("kk"))).size() == 31);
        for (String c : new String[]{"kk", "be", "uz", "az", "ka", "hy", "ky"}) {
            check(c + " is supported", LangPacks.supported(c) && c.equals(LangPacks.mapLanguage(c)));
            check(c + " has its own flag", !"🌐".equals(LangPacks.flag(c)));
            check(c + " has its own first-run line", !LangPacks.continueIn(c).equals(LangPacks.continueIn("en")));
        }
        // "As the system": the phone's list of languages, the first one FlingPort has
        java.util.function.Function<String, String> sys = t -> LangPacks.fromSystem(java.util.Arrays.asList(t.split(" ")));
        for (String c : LangPacks.CODES) {
            check("the system's " + c, c.equals(sys.apply(c)));
            check("the system's " + c + " with a country", c.equals(sys.apply(c + "-XX")) && c.equals(sys.apply(c + "_XX")));
        }
        check("kk-KZ", "kk".equals(sys.apply("kk-KZ")));
        check("be-BY", "be".equals(sys.apply("be-BY")));
        check("uz-Latn-UZ", "uz".equals(sys.apply("uz-Latn-UZ")));
        check("uz-Cyrl-UZ has the Uzbek pack too", "uz".equals(sys.apply("uz-Cyrl-UZ")));
        check("az-Latn-AZ", "az".equals(sys.apply("az-Latn-AZ")));
        check("ka-GE", "ka".equals(sys.apply("ka-GE")));
        check("hy-AM", "hy".equals(sys.apply("hy-AM")));
        check("ky-KG", "ky".equals(sys.apply("ky-KG")));
        check("zh-Hans-CN", "zh".equals(sys.apply("zh-Hans-CN")));
        check("zh-Hant-TW", "zh".equals(sys.apply("zh-Hant-TW")));
        check("zh-HK", "zh".equals(sys.apply("zh-HK")));
        check("pt-PT", "pt".equals(sys.apply("pt-PT")));
        check("in-ID is Indonesian", "id".equals(sys.apply("in-ID")));
        check("an unknown language is English", "en".equals(sys.apply("et-EE")));
        check("an unknown language is never Russian", !"ru".equals(sys.apply("tg-TJ")) && !"ru".equals(sys.apply("mn-MN")));
        check("no language at all is English", "en".equals(LangPacks.fromSystem(null))
                && "en".equals(LangPacks.fromSystem(new java.util.ArrayList<String>())) && "en".equals(sys.apply("")));
        check("the next language of the phone when the first has no pack", "ru".equals(sys.apply("et-EE ru-RU en-US")));
        check("the first language wins when it has a pack", "kk".equals(sys.apply("kk-KZ ru-RU")));
        check("three letters are not two", "en".equals(sys.apply("kok-IN")) && "en".equals(sys.apply("kaa-UZ")) && "en".equals(sys.apply("hye")));
        check("known() tells no pack from English", LangPacks.known("et") == null && "en".equals(LangPacks.known("en-GB")));
        // speech input: the phone's own language, also one outside the list
        check("speech: as the system, a language outside the list stays", "et-EE".equals(LangPacks.speechTag("auto", "et-EE")));
        check("speech: as the system, the phone's own", "kk-KZ".equals(LangPacks.speechTag("auto", "kk-KZ")));
        check("speech: another interface language, still the phone's own", "et-EE".equals(LangPacks.speechTag("de", "et-EE"))
                && "ru-RU".equals(LangPacks.speechTag("kk", "ru-RU")));
        check("speech: Russian chosen", "ru-RU".equals(LangPacks.speechTag("ru", "et-EE")));
        check("speech: English chosen", "en-US".equals(LangPacks.speechTag("en", "ru-RU")));
        check("speech: nothing saved is the phone's own", "fi-FI".equals(LangPacks.speechTag(null, "fi-FI")));
        // the first run: "As in the system" is the chosen row and saves nothing, a language's row its code
        check("first run: as in the system saves nothing", LangPacks.firstRunChoice("auto", "auto") == null
                && LangPacks.firstRunChoice(null, "auto") == null && LangPacks.firstRunChoice("", "auto") == null);
        check("first run: a language's row saves its code, the phone's own too", "de".equals(LangPacks.firstRunChoice("auto", "de"))
                && "ru".equals(LangPacks.firstRunChoice(null, "ru")));
        check("first run: a language chosen before, then as in the system", "auto".equals(LangPacks.firstRunChoice("ru", "auto"))
                && "ru".equals(LangPacks.firstRunChoice("ru", "ru")));
        check("only a chosen language stops following the phone", LangPacks.follows(null) && LangPacks.follows("auto") && !LangPacks.follows("en"));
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
        check("missing pack key is null (English fallback)", LangPacks.of("de", "___no_such_key___") == null);
        check("German Language", "Sprache".equals(LangPacks.of("de", "Язык")));
        check("English has no pack row", LangPacks.of("en", "Язык") == null);
        check("Russian has no pack row", LangPacks.of("ru", "Язык") == null);
        check("continueIn falls back to English", LangPacks.continueIn("xx").equals(LangPacks.continueIn("en")));
        check("Link and Pair are different keys",
                LangPacks.of("de", "Ссылка") != null && LangPacks.of("de", "Подключить") != null
                        && !LangPacks.of("de", "Ссылка").equals(LangPacks.of("de", "Подключить")));

        Path ljava = Path.of("src/app/fling/L.java");
        check("L.java is readable", Files.isRegularFile(ljava));
        String src = Files.readString(ljava, StandardCharsets.UTF_8).replaceAll("\"\\s*\\+\\s*\"", "");     // a phrase over several lines is one
        Set<String> russian = new HashSet<>();
        Set<String> english = new HashSet<>();
        Matcher em = E.matcher(src);
        while (em.find()) {
            russian.add(unescape(em.group(1)));
            english.add(unescape(em.group(2)));
        }
        check("L.java Russian strings loaded", russian.size() > 100);
        check("L.java English strings loaded", english.size() > 100);

        Path dir = Path.of("assets/i18n");
        check("i18n dir exists", Files.isDirectory(dir));

        // "partial" is counted from the pack against every text of the interface (its Russian source)
        check("English is whole", !LangPacks.partial("en", russian) && LangPacks.coverage("en", russian) == 1.0);
        check("Russian is whole", !LangPacks.partial("ru", russian) && LangPacks.coverage("ru", russian) == 1.0);
        check("the mark's word is in L.java", english.contains("partial"));
        for (String code : LangPacks.CODES) {
            if ("en".equals(code) || "ru".equals(code)) continue;
            double c = LangPacks.coverage(code, russian);
            check(code + " is counted: " + c, c > 0.05 && c <= 1.0);
            check(code + " is whole: " + c, !LangPacks.partial(code, russian));   // the packs cover the app since 0.13.6
        }
        Set<String> few = new HashSet<>(java.util.Arrays.asList("Язык", "Ссылка"));
        check("a pack with every text is whole", LangPacks.coverage("de", few) == 1.0 && !LangPacks.partial("de", few));
        few.add("___no_such_key___");
        check("two of three is partial", LangPacks.partial("de", few) && Math.abs(LangPacks.coverage("de", few) - 2 / 3.0) < 1e-9);
        check("an unknown code has nothing", LangPacks.coverage("xx", russian) == 0.0);
        check("nothing to count is not whole", LangPacks.partial("de", new HashSet<String>()));
        for (String code : LangPacks.CODES)
            check("the name has no mark " + code, !LangPacks.nativeName(code).toLowerCase().contains("partial"));

        for (String code : LangPacks.CODES) {
            check("native name " + code, LangPacks.nativeName(code) != null && !LangPacks.nativeName(code).isBlank());
            check("continue " + code, LangPacks.continueIn(code) != null && !LangPacks.continueIn(code).isBlank());
            check("flag " + code, LangPacks.flag(code) != null && !LangPacks.flag(code).isBlank());
            if ("en".equals(code) || "ru".equals(code)) continue;
            Path json = dir.resolve(code + ".json");
            check(code + " pack file", Files.isRegularFile(json));
            check(code + " pack loads", LangPacks.size(code) > 100);
            String raw = Files.readString(json, StandardCharsets.UTF_8);
            var parsed = LangPacks.parseByRu(raw);
            check(code + " parse size matches", parsed.size() == LangPacks.size(code));
            for (var e : parsed.entrySet()) {
                String key = e.getKey();
                String tr = e.getValue();
                check(code + " key in L.java: " + key, russian.contains(key));
                check(code + " non-empty " + key, tr != null && !tr.isBlank());
                if (tr != null) {
                    check(code + " placeholders " + key, placeholders(key).equals(placeholders(tr)));
                }
            }
        }
        check("auto flag", "🌐".equals(LangPacks.flag("auto")));
        check("0.13.4 pref en stays en", LangPacks.supported("en"));
        check("0.13.4 pref ru stays ru", LangPacks.supported("ru"));
        check("German pack covers L.java", LangPacks.size("de") >= russian.size() - 5);
        // the words beside a language in the lists are translated in every pack
        for (String code : LangPacks.CODES) {
            if ("en".equals(code) || "ru".equals(code)) continue;
            check(code + " says \"partial\"", LangPacks.of(code, "частично") != null);
            String now = LangPacks.of(code, "сейчас: ");
            check(code + " says \"now: \"", now != null && (now.endsWith(": ") || now.endsWith("\u00a0: ") || now.endsWith("：")
                    || now.endsWith("\u055d ")));          // Armenian writes its own mark here: «հիմա՝ »
        }
        // script: no Russian left by accident, Latin where the language is written in Latin
        java.util.regex.Pattern cyr = Pattern.compile("[\\u0400-\\u04FF]");
        for (String code : new String[]{"uz", "az", "ka", "hy"})
            for (var e : LangPacks.parseByRu(Files.readString(dir.resolve(code + ".json"), StandardCharsets.UTF_8)).entrySet())
                check(code + " has no Cyrillic: " + e.getKey(), !cyr.matcher(e.getValue()).find());
        java.util.Map<String, String> own = new java.util.HashMap<>();
        own.put("kk", "[әғқңөұүһі]"); own.put("ky", "[ңөү]"); own.put("be", "[ўі]");
        for (var o : own.entrySet()) {
            int with = 0, same = 0, all = 0;
            for (var e : LangPacks.parseByRu(Files.readString(dir.resolve(o.getKey() + ".json"), StandardCharsets.UTF_8)).entrySet()) {
                if (e.getKey().length() < 12 || !cyr.matcher(e.getKey()).find()) continue;
                all++;
                if (Pattern.compile(o.getValue(), Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE).matcher(e.getValue()).find()) with++;
                if (e.getValue().equals(e.getKey())) same++;
            }
            check(o.getKey() + " reads as itself, not Russian: " + with + " of " + all + ", the same as Russian " + same,
                    all > 300 && with > all * 0.5 && same < all * 0.03);   // Kyrgyz has only ң ө ү: about half of its lines carry one
            check(o.getKey() + " keeps no Russian line as it is: " + same, same <= 3);
        }
    }
}
