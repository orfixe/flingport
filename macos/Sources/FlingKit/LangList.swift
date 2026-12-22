// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the interface languages and the rules of choosing one, the same as the PC's
/// `fling_langs.py` and Android's `LangPacks`. No AppKit and no settings here: every language
/// picker and "As the system" go through these, and the tests check them.
public enum LangList {
    /// The codes, in the order of the languages' own names (the pickers put the Mac's language,
    /// English and Russian above the rest, see `choices`): Latin script first, then Greek,
    /// Cyrillic, Armenian, Georgian, Arabic, Devanagari, Thai, Chinese, Japanese, Korean.
    public static let all: [String] = [
        "az", "id", "cs", "de", "en", "es", "fr", "it", "hu", "nl", "uz", "pl", "pt", "ro", "sv", "vi", "tr",
        "el", "be", "ky", "kk", "ru", "uk", "hy", "ka", "ar", "hi", "th", "zh", "ja", "ko",
    ]

    /// Each language's name in itself (never translated).
    public static let natives: [String: String] = [
        "az": "Azərbaycanca", "id": "Bahasa Indonesia", "cs": "Čeština", "de": "Deutsch", "en": "English",
        "es": "Español", "fr": "Français", "it": "Italiano", "hu": "Magyar", "nl": "Nederlands",
        "uz": "Oʻzbekcha", "pl": "Polski", "pt": "Português", "ro": "Română", "sv": "Svenska",
        "vi": "Tiếng Việt", "tr": "Türkçe", "el": "Ελληνικά", "be": "Беларуская", "ky": "Кыргызча",
        "kk": "Қазақша", "ru": "Русский", "uk": "Українська", "hy": "Հայերեն", "ka": "ქართული",
        "ar": "العربية", "hi": "हिन्दी", "th": "ไทย", "zh": "中文", "ja": "日本語", "ko": "한국어",
    ]

    public static func native(_ code: String) -> String { natives[code] ?? code }

    /// What every language picker offers (the first run's welcome and Settings), in this order:
    /// nil ("As the system"), the Mac's own language, English, Russian, then the rest in the
    /// order of `all`. No language twice: on a Mac in English or Russian that line is not repeated.
    public static func choices(system: String, in codes: [String] = all) -> [String?] {
        var head: [String] = []
        for code in [system, "en", "ru"] where codes.contains(code) && !head.contains(code) { head.append(code) }
        return [nil] + head.map { Optional($0) } + codes.filter { !head.contains($0) }.map { Optional($0) }
    }

    /// A code older systems still write for a language of ours.
    private static let aliases = ["in": "id"]

    /// A language tag (`de-DE`, `pt_BR`, `zh-Hans`, `zh-Hant-HK`, `ru-CA`, `uz-Latn-UZ`) → one of
    /// `codes`, by the language alone: the script and the region never decide. Only the whole
    /// code counts: by its first two letters Konkani (kok) would be Korean.
    public static func fromTag(_ tag: String?, in codes: [String] = all) -> String? {
        guard let tag else { return nil }
        let parts = tag.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
            .split(whereSeparator: { $0 == "-" || $0 == "_" })
        guard let first = parts.first.map(String.init) else { return nil }
        let code = aliases[first] ?? first
        return codes.contains(code) ? code : nil
    }

    /// "As the system": the first of the Mac's preferred languages that FlingPort has, in the
    /// Mac's order; English when it has none of them.
    public static func system(preferred: [String], in codes: [String] = all) -> String {
        for tag in preferred {
            if let hit = fromTag(tag, in: codes) { return hit }
        }
        return "en"
    }

    /// What is stored as the choice → a code of ours, or nil ("As the system"). A code that is
    /// not in the list any more (a language taken out, a damaged setting) is no choice.
    public static func saved(_ stored: String?, in codes: [String] = all) -> String? {
        guard let stored, codes.contains(stored) else { return nil }
        return stored
    }

    /// The language the app runs in.
    public static func resolve(stored: String?, preferred: [String], in codes: [String] = all) -> String {
        saved(stored, in: codes) ?? system(preferred: preferred, in: codes)
    }

    /// The tag macOS knows the code by, where they differ.
    public static func systemTag(_ code: String) -> String {
        switch code {
        case "zh": return "zh-Hans"
        case "pt": return "pt-BR"
        default: return code
        }
    }

    /// Languages of ours that macOS has no words of its own for (AppKit ships no kk, be, uz, az,
    /// ka, hy or ky). Asked for one of them, it drew its windows in English with the dates in
    /// that language, three languages in one window on a Mac in Russian. So these are not asked
    /// for (and are not in Info.plist's CFBundleLocalizations): macOS draws its own windows in
    /// the Mac's language, whole.
    public static let notDrawnByMacOS: Set<String> = ["kk", "be", "uz", "az", "ka", "hy", "ky"]

    /// The app's own `AppleLanguages` for a stored choice, so that the windows macOS draws itself
    /// are in it: the chosen language first, then the Mac's own list without it. Where the Mac
    /// has the chosen language in its list, its own tags stand for it as they are: Chinese on a
    /// Mac in `zh-Hant-HK` keeps macOS's windows in Traditional, Portuguese on one in `pt-PT` in
    /// Portugal's. nil ("As the system", a choice that is no longer in the list, or a language
    /// macOS does not draw, `notDrawnByMacOS`): the app keeps no list of its own.
    /// `system` is the Mac's list, never the app's own earlier one: built from its own answer,
    /// the choice would stay for ever.
    public static func appleLanguages(stored: String?, system: [String], in codes: [String] = all) -> [String]? {
        guard let code = saved(stored, in: codes), !notDrawnByMacOS.contains(code) else { return nil }
        let macsOwn = system.filter { fromTag($0, in: codes) == code }
        return (macsOwn.isEmpty ? [systemTag(code)] : macsOwn) + system.filter { fromTag($0, in: codes) != code }
    }
}
