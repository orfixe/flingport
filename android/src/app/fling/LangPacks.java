// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.function.Function;

/** Supported UI languages and Russian→locale maps for non-ru/en.
 *  Packs live in assets/i18n/&lt;code&gt;.json and load once per language.
 *  Missing keys fall back to English in {@link L#t}. */
final class LangPacks {
    private LangPacks() {}

    /** code → native name (picker labels, never translated). */
    static final Map<String, String> NATIVE;
    /** Ordered list of supported codes (same order as NATIVE). */
    static final String[] CODES;
    /** code → “Continue in …” for the welcome screen. */
    static final Map<String, String> CONTINUE;
    private static final Map<String, Map<String, String>> BY_RU = new java.util.concurrent.ConcurrentHashMap<>();   // L.t is called from any thread
    private static volatile Function<String, String> jsonSource;

    static {
        Map<String, String> nativeNames = new LinkedHashMap<>();
        // alphabetical by the language's own name: Latin script first, then the other scripts
        nativeNames.put("az", "Azərbaycanca");
        nativeNames.put("id", "Bahasa Indonesia");
        nativeNames.put("cs", "Čeština");
        nativeNames.put("de", "Deutsch");
        nativeNames.put("en", "English");
        nativeNames.put("es", "Español");
        nativeNames.put("fr", "Français");
        nativeNames.put("it", "Italiano");
        nativeNames.put("hu", "Magyar");
        nativeNames.put("nl", "Nederlands");
        nativeNames.put("uz", "Oʻzbekcha");
        nativeNames.put("pl", "Polski");
        nativeNames.put("pt", "Português");
        nativeNames.put("ro", "Română");
        nativeNames.put("sv", "Svenska");
        nativeNames.put("vi", "Tiếng Việt");
        nativeNames.put("tr", "Türkçe");
        nativeNames.put("el", "Ελληνικά");
        nativeNames.put("be", "Беларуская");
        nativeNames.put("ky", "Кыргызча");
        nativeNames.put("kk", "Қазақша");
        nativeNames.put("ru", "Русский");
        nativeNames.put("uk", "Українська");
        nativeNames.put("hy", "Հայերեն");
        nativeNames.put("ka", "ქართული");
        nativeNames.put("ar", "العربية");
        nativeNames.put("hi", "हिन्दी");
        nativeNames.put("th", "ไทย");
        nativeNames.put("zh", "中文");
        nativeNames.put("ja", "日本語");
        nativeNames.put("ko", "한국어");
        NATIVE = Collections.unmodifiableMap(nativeNames);
        CODES = nativeNames.keySet().toArray(new String[0]);

        Map<String, String> cont = new HashMap<>();
        cont.put("en", "Continue in English");
        cont.put("ru", "Продолжить на русском");
        cont.put("uk", "Продовжити українською");
        cont.put("pl", "Kontynuuj po polsku");
        cont.put("de", "Weiter auf Deutsch");
        cont.put("fr", "Continuer en français");
        cont.put("es", "Continuar en español");
        cont.put("pt", "Continuar em português");
        cont.put("it", "Continua in italiano");
        cont.put("nl", "Doorgaan in het Nederlands");
        cont.put("cs", "Pokračovat česky");
        cont.put("tr", "Türkçe devam et");
        cont.put("sv", "Fortsätt på svenska");
        cont.put("ro", "Continuă în română");
        cont.put("hu", "Folytatás magyarul");
        cont.put("el", "Συνέχεια στα ελληνικά");
        cont.put("ar", "المتابعة بالعربية");
        cont.put("hi", "हिन्दी में जारी रखें");
        cont.put("zh", "用中文继续");
        cont.put("ja", "日本語で続ける");
        cont.put("ko", "한국어로 계속");
        cont.put("vi", "Tiếp tục bằng tiếng Việt");
        cont.put("id", "Lanjutkan dalam Bahasa Indonesia");
        cont.put("th", "ดำเนินการต่อเป็นภาษาไทย");
        cont.put("kk", "Қазақша жалғастыру");
        cont.put("be", "Працягнуць па-беларуску");
        cont.put("uz", "Oʻzbekcha davom etish");
        cont.put("az", "Azərbaycanca davam et");
        cont.put("ka", "გაგრძელება ქართულად");
        cont.put("hy", "Շարունակել հայերեն");
        cont.put("ky", "Кыргызча улантуу");
        CONTINUE = Collections.unmodifiableMap(cont);
    }

    /** App: read packs from the APK assets. Tests leave this unset and read files. */
    static void setJsonSource(Function<String, String> source) {
        jsonSource = source;
    }

    /** Same-size emoji flag for every language code (and a globe for auto). */
    static String flag(String code) {
        if (code == null) return "🌐";
        switch (code) {
            case "auto": return "🌐";
            case "en": return "🇬🇧";
            case "ru": return "🇷🇺";
            case "uk": return "🇺🇦";
            case "pl": return "🇵🇱";
            case "de": return "🇩🇪";
            case "fr": return "🇫🇷";
            case "es": return "🇪🇸";
            case "pt": return "🇧🇷";
            case "it": return "🇮🇹";
            case "nl": return "🇳🇱";
            case "cs": return "🇨🇿";
            case "tr": return "🇹🇷";
            case "sv": return "🇸🇪";
            case "ro": return "🇷🇴";
            case "hu": return "🇭🇺";
            case "el": return "🇬🇷";
            case "ar": return "🇸🇦";
            case "hi": return "🇮🇳";
            case "zh": return "🇨🇳";
            case "ja": return "🇯🇵";
            case "ko": return "🇰🇷";
            case "vi": return "🇻🇳";
            case "id": return "🇮🇩";
            case "th": return "🇹🇭";
            case "kk": return "🇰🇿";
            case "be": return "🇧🇾";
            case "uz": return "🇺🇿";
            case "az": return "🇦🇿";
            case "ka": return "🇬🇪";
            case "hy": return "🇦🇲";
            case "ky": return "🇰🇬";
            default: return "🌐";
        }
    }
    /** The list as every chooser shows it: the phone's language, English and Russian on top, the
     *  rest below in CODES' own order (by the language's own name, Latin script first). */
    static String[] ordered(String system) {
        java.util.List<String> out = new java.util.ArrayList<>();
        for (String c : new String[]{system, "en", "ru"})
            if (c != null && supported(c) && !"auto".equals(c) && !out.contains(c)) out.add(c);
        for (String c : CODES) if (!out.contains(c)) out.add(c);
        return out.toArray(new String[0]);
    }

    static boolean supported(String code) {
        return code != null && NATIVE.containsKey(code);
    }

    /** ISO language → supported code; unknown → en. */
    static String mapLanguage(String lang) {
        String code = known(lang);
        return code != null ? code : "en";
    }

    /** A language tag ("kk", "zh-Hans-CN", "pt_BR", "in") → the code of its pack, or null when
     *  FlingPort has none for it. */
    static String known(String lang) {
        if (lang == null || lang.isEmpty()) return null;
        String primary = lang.toLowerCase(Locale.ROOT).replace('-', '_');
        int u = primary.indexOf('_');
        if (u > 0) primary = primary.substring(0, u);
        if ("in".equals(primary)) return "id";             // Indonesian, as older Android names it
        // only the whole code: by its first two letters Konkani (kok) would be Korean
        return NATIVE.containsKey(primary) ? primary : null;
    }

    /** "As the system": the phone's languages in the person's order (Settings → Languages), the
     *  first one FlingPort has; none of them → English, never Russian. */
    static String fromSystem(java.util.List<String> tags) {
        if (tags != null) for (String t : tags) {
            String code = known(t);
            if (code != null) return code;
        }
        return "en";
    }

    /** What speech input listens for. Russian or English chosen in FlingPort: that language. Any
     *  other choice, and "As the system": the phone's own language, whole and as it is — also one
     *  FlingPort has no interface for (Estonian speech on an Estonian phone, not English). */
    static String speechTag(String pref, String phoneTag) {
        if ("ru".equals(pref)) return "ru-RU";
        if ("en".equals(pref)) return "en-US";
        return phoneTag;
    }

    /** The first run: the row that is already chosen is the language FlingPort detected. Tapping it
     *  changes nothing, so nothing is saved and FlingPort goes on following the phone; any other
     *  row, or a language chosen before, is saved as its code. Returns what to save, null = nothing. */
    static String firstRunChoice(String pref, String shownNow, String tapped) {
        boolean following = pref == null || pref.isEmpty() || "auto".equals(pref);
        return following && tapped != null && tapped.equals(shownNow) ? null : tapped;
    }

    static String of(String code, String russian) {
        if (code == null || russian == null) return null;
        if ("en".equals(code) || "ru".equals(code)) return null;
        Map<String, String> pack = pack(code);
        return pack == null ? null : pack.get(russian);
    }

    /** A pack that covers less than this share of the interface's texts is "partial" in the pickers. */
    static final double PARTIAL_BELOW = 0.95;

    /** Share (0..1) of the interface's texts (their Russian source strings, the packs' keys) that the
     *  pack of {@code code} translates. Russian is the source and English stands beside every source
     *  string: both are whole. */
    static double coverage(String code, java.util.Collection<String> russian) {
        if ("en".equals(code) || "ru".equals(code)) return 1.0;
        Map<String, String> pack = pack(code);
        if (pack == null || russian == null || russian.isEmpty()) return 0.0;
        java.util.Set<String> full = new java.util.HashSet<>(russian);
        int n = 0;
        for (Map.Entry<String, String> e : pack.entrySet())
            if (e.getValue() != null && !e.getValue().isEmpty() && full.contains(e.getKey())) n++;
        return (double) n / full.size();
    }

    static boolean partial(String code, java.util.Collection<String> russian) {
        return coverage(code, russian) < PARTIAL_BELOW;
    }

    static String nativeName(String code) {
        String n = NATIVE.get(code);
        return n != null ? n : code;
    }

    static String continueIn(String code) {
        String s = CONTINUE.get(code);
        return s != null ? s : CONTINUE.get("en");
    }

    /** How many keys a loaded pack has (tests). */
    static int size(String code) {
        Map<String, String> pack = pack(code);
        return pack == null ? 0 : pack.size();
    }

    private static Map<String, String> pack(String code) {
        Map<String, String> hit = BY_RU.get(code);
        if (hit != null) return hit;
        if (!supported(code) || "en".equals(code) || "ru".equals(code)) return null;
        synchronized (BY_RU) {
            hit = BY_RU.get(code);
            if (hit != null) return hit;
            String json = readJson(code);
            if (json == null && jsonSource == null) return Collections.emptyMap();   // asked before L.init: English now, the pack next time
            Map<String, String> parsed = json == null ? Collections.emptyMap() : parseByRu(json);
            BY_RU.put(code, parsed);
            return parsed;
        }
    }

    private static String readJson(String code) {
        if (jsonSource != null) {
            try { return jsonSource.apply(code); } catch (RuntimeException e) { return null; }
        }
        try {
            Path p = Path.of("assets/i18n/" + code + ".json");
            if (Files.isRegularFile(p)) return Files.readString(p, StandardCharsets.UTF_8);
        } catch (Exception ignored) {}
        return null;
    }

    /** Minimal object reader: finds "by_ru" and reads string→string pairs. */
    static Map<String, String> parseByRu(String json) {
        Map<String, String> out = new HashMap<>();
        if (json == null) return out;
        int at = json.indexOf("\"by_ru\"");
        if (at < 0) return out;
        int brace = json.indexOf('{', at);
        if (brace < 0) return out;
        int i = brace + 1;
        while (i < json.length()) {
            i = skipWs(json, i);
            if (i >= json.length()) break;
            char c = json.charAt(i);
            if (c == '}') break;
            if (c == ',') { i++; continue; }
            if (c != '"') break;
            String[] key = readString(json, i);
            if (key == null) break;
            i = skipWs(json, Integer.parseInt(key[1]));
            if (i >= json.length() || json.charAt(i) != ':') break;
            i = skipWs(json, i + 1);
            String[] val = readString(json, i);
            if (val == null) break;
            if (!key[0].isEmpty() && !val[0].isBlank()) out.put(key[0], val[0]);
            i = Integer.parseInt(val[1]);
        }
        return out;
    }

    private static int skipWs(String s, int i) {
        while (i < s.length()) {
            char c = s.charAt(i);
            if (c != ' ' && c != '\n' && c != '\r' && c != '\t') break;
            i++;
        }
        return i;
    }

    /** Returns {decoded, nextIndex} or null. */
    private static String[] readString(String s, int i) {
        if (i >= s.length() || s.charAt(i) != '"') return null;
        StringBuilder b = new StringBuilder();
        i++;
        while (i < s.length()) {
            char c = s.charAt(i++);
            if (c == '"') return new String[]{b.toString(), Integer.toString(i)};
            if (c == '\\') {
                if (i >= s.length()) return null;
                char e = s.charAt(i++);
                switch (e) {
                    case '"': case '\\': case '/': b.append(e); break;
                    case 'n': b.append('\n'); break;
                    case 'r': b.append('\r'); break;
                    case 't': b.append('\t'); break;
                    case 'u':
                        if (i + 4 > s.length()) return null;
                        try {
                            b.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
                        } catch (NumberFormatException ex) { return null; }
                        i += 4;
                        break;
                    default: b.append(e); break;
                }
            } else b.append(c);
        }
        return null;
    }
}
