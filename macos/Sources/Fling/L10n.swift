// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: UI language, matching desktop `fling_langs.py`.
///
/// The author's code stays English. At build time `localize.py` routes every
/// user-visible string (Text, Button, Menu, TextField, .help, menu items)
/// through `tr()`, which swaps it for the Russian phrase when the app runs in
/// Russian. Other codes fall back to English (optional thin `ExtraL10n` packs).
/// Strings with nothing in the table pass through unchanged.
///
/// Language: follows macOS by default (`Locale.preferredLanguages` first match);
/// the "Language" row, Settings, and the right-click menu store a choice in
/// UserDefaults `"lang"` and relaunch (absent key = follow the system).
enum Lang {
    private static let key = "lang"   // known code; absent = follow the system

    /// Codes matching desktop `fling_langs.LANGS` (order for pickers).
    static let all: [String] = ["id", "cs", "de", "en", "es", "fr", "it", "hu", "nl", "pl", "pt", "ro", "sv", "vi", "tr", "el", "ru", "uk", "ar", "hi", "th", "zh", "ja", "ko"]

    /// The languages the Mac app has words in: English, Russian and those with a pack in
    /// ExtraL10n. A language chosen in a picker that then shows the whole app in English
    /// (Arabic, Japanese… had no pack) looked broken, so only these are offered and followed.
    static let codes: [String] = all.filter { $0 == "en" || $0 == "ru" || ExtraL10n.has($0) }

    /// Native names shown in pickers (never translated), same as `fling_langs.NATIVE`.
    private static let natives: [String: String] = [
        "en": "English", "ru": "Русский", "uk": "Українська", "pl": "Polski",
        "de": "Deutsch", "fr": "Français", "es": "Español", "pt": "Português",
        "it": "Italiano", "nl": "Nederlands", "cs": "Čeština", "tr": "Türkçe",
        "sv": "Svenska", "ro": "Română", "hu": "Magyar", "el": "Ελληνικά",
        "ar": "العربية", "hi": "हिन्दी", "zh": "中文", "ja": "日本語",
        "ko": "한국어", "vi": "Tiếng Việt", "id": "Bahasa Indonesia", "th": "ไทย",
    ]

    /// Resolved language for this process (updated by `set`).
    private(set) static var current: String = resolve()


    /// Same emoji flag for every code (globe for system/auto).
    static func flag(_ code: String?) -> String {
        switch code {
        case nil, "auto": return "🌐"
        case "en": return "🇬🇧"
        case "ru": return "🇷🇺"
        case "uk": return "🇺🇦"
        case "pl": return "🇵🇱"
        case "de": return "🇩🇪"
        case "fr": return "🇫🇷"
        case "es": return "🇪🇸"
        case "pt": return "🇧🇷"
        case "it": return "🇮🇹"
        case "nl": return "🇳🇱"
        case "cs": return "🇨🇿"
        case "tr": return "🇹🇷"
        case "sv": return "🇸🇪"
        case "ro": return "🇷🇴"
        case "hu": return "🇭🇺"
        case "el": return "🇬🇷"
        case "ar": return "🇸🇦"
        case "hi": return "🇮🇳"
        case "zh": return "🇨🇳"
        case "ja": return "🇯🇵"
        case "ko": return "🇰🇷"
        case "vi": return "🇻🇳"
        case "id": return "🇮🇩"
        case "th": return "🇹🇭"
        default: return "🌐"
        }
    }
    static var isRussian: Bool { current == "ru" }

    /// What the user chose: a known code, or nil = follow the system.
    static var saved: String? {
        UserDefaults.standard.string(forKey: key).flatMap { codes.contains($0) ? $0 : nil }
    }

    static func known(_ code: String?) -> Bool {
        guard let code else { return false }
        return codes.contains(code)
    }

    static func native(_ code: String) -> String { natives[code] ?? code }

    /// Map a BCP-47 / locale tag (e.g. `de-DE`, `pt_BR`, `zh-Hans`) to a codes entry.
    static func fromTag(_ tag: String?) -> String? {
        guard var s = tag?.trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty else { return nil }
        s = s.replacingOccurrences(of: "-", with: "_").lowercased()
        let primary = s.split(separator: "_", maxSplits: 1, omittingEmptySubsequences: true)
            .first.map(String.init) ?? s
        // only the whole code: by its first two letters Konkani (kok) would be Korean
        return codes.contains(primary) ? primary : nil
    }

    /// Best match from `Locale.preferredLanguages`; English when nothing matches.
    static func systemCode() -> String {
        for pref in Locale.preferredLanguages {
            if let hit = fromTag(pref) { return hit }
        }
        return "en"
    }

    /// Saved pref (nil / unknown) → concrete code used for `tr()` and `current`.
    static func resolve() -> String {
        if let saved { return saved }
        return systemCode()
    }

    /// Port (Settings → Language): known code, nil = follow the system.
    /// Relaunches by default; pass `relaunch: false` for first-run live refresh.
    static func set(_ code: String?, relaunch: Bool = true) {
        if let code, known(code) {
            UserDefaults.standard.set(code, forKey: key)
        } else {
            UserDefaults.standard.removeObject(forKey: key)
        }
        alignSystemWindows()
        UserDefaults.standard.synchronize()
        current = resolve()
        guard relaunch else { return }
        // relaunch once this instance has quit
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", "sleep 0.7; /usr/bin/open -n \"$0\"", Bundle.main.bundlePath]
        try? p.run()
        NSApp.terminate(nil)
    }
}

/// Data (tab titles, hosts, TV, app and scene names) is never passed to `tr()`:
/// a page titled "Pause" must stay "Pause".
func tr<S: StringProtocol>(_ s: S) -> String {
    let text = PlainWords.english[String(s)] ?? String(s)   // port: L10nConnection.swift
    if Lang.isRussian, !text.isEmpty {
        let patternTables: [[(NSRegularExpression, String)]] = [
            RU.patterns,
            TailscaleRU.patterns,
            RemoteRU.patterns,
            SamsungRU.patterns,
            NetTVRU.patterns,
            MediaTVRU.patterns,
            TVHelperRU.patterns,
        ]
        for table in russianExactTables { if let ru = table[text] { return ru } }
        // port: feature tables that translate with their own logic
        let translators: [(String) -> String?] = [
            ADBRU.translate,
            ToolsRU.lookup,
        ]
        for t in translators { if let ru = t(text) { return ru } }
        for (rx, template) in patternTables.joined() {
            let range = NSRange(text.startIndex..., in: text)
            if rx.firstMatch(in: text, range: range) != nil {
                let replaced = rx.stringByReplacingMatches(in: text, range: range, withTemplate: template)
                // Only the onboarding text joins browser names into a list; other
                // patterns capture names (TVs, apps, scenes) that must stay as they are.
                return rx.pattern.hasPrefix(RU.onboarding) ? RU.fixList(replaced) : replaced
            }
        }
        return text
    }
    // Thin packs for a few non-ru codes; everything else stays English.
    if Lang.current != "en", !text.isEmpty, let hit = ExtraL10n.lookup(text, lang: Lang.current) {
        return hit
    }
    return text
}

/// The Russian tables `tr()` looks through, in order.
// port: one line per extra table (L10n+*.swift files of each feature)
private let russianExactTables: [[String: String]] = [
    RU.exact,
    TailscaleRU.exact,
    FirstRunRU.exact,
    RemoteRU.exact,
    LiveL10n.ru,
    PlainWords.russian,
    SamsungRU.exact,
    NetTVRU.exact,
    MediaTVRU.exact,
    TVHelperRU.exact,
    TVTweaksRU.exact,
    ClimateRU.exact,
    LayoutRU.exact,
    MotionRU.exact,
    PickerRU.exact,
    MiniRU.exact,
    KeysRU.exact,
    WidgetsRU.exact,
    RUCasting.exact,
    GuardL10n.ru,
    ShortcutsRU.exact,     // port: ShortcutsL10n.swift
    AboutRU.exact,         // port: AboutSettings.swift
]


extension Lang {
    /// The share of the app's phrases each language has words for, counted from the tables.
    /// The phrases are the English ones that are translated anywhere; English is what the
    /// code is written in, so it has them all.
    static let coverage: [String: Double] = {
        let russian = Set(russianExactTables.flatMap(\.keys)).union(ADBRU.exact.keys).union(ToolsRU.exact.keys)
        let phrases = all.reduce(into: russian) { $0.formUnion(ExtraL10n.phrases($1)) }
        var out: [String: Double] = ["en": 1]
        for code in all where code != "en" {
            out[code] = LangCoverage.share(translated: code == "ru" ? russian : ExtraL10n.phrases(code), of: phrases)
        }
        return out
    }()

    /// The language tag macOS knows the code by, where they differ.
    static func systemTag(_ code: String) -> String {
        switch code {
        case "zh": return "zh-Hans"
        case "pt": return "pt-BR"
        default: return code
        }
    }

    /// What macOS draws itself (the buttons of file windows and alerts: Open, Cancel, OK) follows
    /// the app's own `AppleLanguages`, not our "lang": with Russian chosen on an English Mac they
    /// stayed English. So the chosen language is put first there, before AppKit reads it (the first
    /// line of main.swift, and on a change, which restarts the app). "As the system": the key is
    /// removed and macOS decides again. Info.plist lists the languages (CFBundleLocalizations).
    static func alignSystemWindows() {
        let d = UserDefaults.standard
        let domain = Bundle.main.bundleIdentifier ?? ProcessInfo.processInfo.processName
        guard let saved else {
            if d.persistentDomain(forName: domain)?["AppleLanguages"] != nil { d.removeObject(forKey: "AppleLanguages") }
            return
        }
        // the Mac's own list comes after it, read from the global settings (ours would hide it)
        let system = d.persistentDomain(forName: UserDefaults.globalDomain)?["AppleLanguages"] as? [String] ?? []
        let tag = systemTag(saved)
        let wanted = [tag] + system.filter { fromTag($0) != saved }
        if d.persistentDomain(forName: domain)?["AppleLanguages"] as? [String] != wanted { d.set(wanted, forKey: "AppleLanguages") }
    }

    /// Only part of the app is in this language: the rest shows in English.
    static func isPartial(_ code: String) -> Bool { LangCoverage.isPartial(coverage[code] ?? 0) }

    /// A language's line in a picker: the flag, its own name and, for a partial one, a quiet
    /// "partial" in the language the app is in now. Only the look: what is saved is the code.
    static func menuTitle(_ code: String, size: CGFloat = NSFont.systemFontSize) -> NSAttributedString {
        let font = NSFont.menuFont(ofSize: size)
        let title = NSMutableAttributedString(string: "\(flag(code))  \(native(code))", attributes: [.font: font])
        if isPartial(code) {
            title.append(NSAttributedString(string: "  \(tr("partial"))",
                                            attributes: [.font: font, .foregroundColor: NSColor.secondaryLabelColor]))
        }
        return title
    }
}

private enum RU {
    static let exact: [String: String] = [
        "Allow ⌘⇧C in other apps…": "Разрешить ⌘⇧C в других приложениях…",
        "Space": "Пробел",
        // panel
        "FlingPort needs permission": "FlingPort нужно разрешение",
        "Grant access": "Дать доступ",
        "Open Settings": "Открыть Настройки",
        "FlingPort needs catt": "FlingPort нужен catt",
        "The Cast engine isn't installed. Install it once and FlingPort will find it.":
            "Движок трансляции не установлен. Установите его один раз — FlingPort его найдёт.",
        "Copy install command": "Скопировать команду установки",
        "No page open": "Нет открытой страницы",
        "Drop the widget here": "Отпустите виджет здесь",
        "Drag to the panel or back to the side window": "Перетащите в панель или обратно во второе окно",
        "Back to the side window": "Вернуть во второе окно",
        "Move to the panel": "Перенести в панель",
        "Which browser's tab to cast": "Вкладку какого браузера отправлять",
        "Not a video page": "Это не страница с видео",
        "Not a web page": "Это не веб-страница",
        "castable": "можно транслировать",
        "Casting…": "Отправляю…",
        "Cast this tab": "Отправить эту вкладку",
        "Cast this tab instead": "Отправить эту вкладку вместо",
        "Cast clipboard URL": "Отправить ссылку из буфера",
        "Open at Login": "Запускать при входе",
        "✓ Open at Login": "✓ Запускать при входе",
        "Quit FlingPort": "Выйти из FlingPort",
        "Playing": "Воспроизводится",
        "Pause": "Пауза",
        "Play": "Играть",
        "Stop casting": "Остановить трансляцию",
        "Chromecast plays media streams, not web pages. Try a video page.":
            "Chromecast показывает видео и звук, а не веб-страницы. Откройте страницу с видео.",
        "Open a tab in Chrome or Safari, then try again.":
            "Откройте вкладку в Chrome или Safari и попробуйте снова.",
        "Source": "Источник",
        "Device": "Устройство",
        "Enter the code on the TV screen": "Введите код с экрана телевизора",
        "Pair": "Связать",
        "Cancel": "Отмена",
        "No device found": "Устройство не найдено",
        "Switch": "Сменить",
        // remote
        "Contacting TV…": "Связываюсь с ТВ…",
        "Keyboard captured — keys go to the TV. Esc releases it. Click to turn capture off":
            "Клавиатура управляет ТВ. Esc — вернуть клавиатуру. Нажмите, чтобы отключить захват",
        "Keyboard captured — ← → seek, Space pauses. Esc releases it. Click to turn capture off":
            "Клавиатура управляет трансляцией: ← → перемотка, пробел — пауза. Esc — вернуть клавиатуру. Нажмите, чтобы отключить захват",
        "Keyboard capture is off — click to control the TV from the Mac keyboard":
            "Захват клавиатуры выключен — нажмите, чтобы управлять ТВ с клавиатуры Mac",
        "off": "выкл",
        "Pair once with the TV to unlock apps, the d-pad, and typing.":
            "Один раз свяжите FlingPort с ТВ — откроются приложения, стрелки и ввод текста.",
        "Turn on": "Включить",
        "Set Up Power…": "Настроить питание…",
        "ON THE TV": "НА ТВ",
        "TV is off": "ТВ выключен",
        "Power": "Питание",
        "Back": "Назад",
        "Home": "Домой",
        "or scroll anywhere to move around the TV": "или крутите колёсико / тачпад в любом месте панели",
        "WASD move · E ⏎ OK · Q ⌫ back · ± vol": "WASD ход · E ⏎ OK · Q ⌫ назад · ± громк.",
        "↑↓←→ move · ⏎ OK · ⌫ back · ± vol": "↑↓←→ ход · ⏎ OK · ⌫ назад · ± громк.",
        "space pause · ⇧A D seek · ⌘V paste · esc exit": "пробел пауза · ⇧A D перемотка · ⌘V вставить · esc выйти",
        "space pause · ⇧← → seek · ⌘V paste · esc exit": "пробел пауза · ⇧← → перемотка · ⌘V вставить · esc выйти",
        "Move with the arrow keys": "Управлять стрелками",
        "Move with W A S D (E = OK, Q = Back)": "Управлять W A S D (E = OK, Q = Назад)",
        "Arrow keys": "Стрелки",
        "arrow keys, or scroll anywhere, to move around the TV":
            "стрелки на клавиатуре или колёсико / тачпад — движение по ТВ",
        "Vol −": "Громк −",
        "Vol +": "Громк +",
        "Mute": "Без звука",
        "Hide keyboard": "Скрыть клавиатуру",
        "How the keyboard controls the TV": "Как управлять телевизором с клавиатуры",
        "Choose": "Выбрать",
        "The arrow keys move the choice on the TV": "Стрелки двигают выбор на телевизоре",
        "W A S D move the choice on the TV": "W A S D двигают выбор на телевизоре",
        "Return opens what is chosen": "Enter (⏎) открывает выбранное",
        "E or Return opens what is chosen": "E или Enter (⏎) открывает выбранное",
        "Space pauses what you cast and plays it on": "Пробел ставит трансляцию на паузу и продолжает её",
        "− and + change the volume": "− и + меняют громкость",
        "Delete goes back": "Backspace (⌫) возвращает назад",
        "Q or Delete goes back": "Q или Backspace (⌫) возвращает назад",
        "Close this help": "Закрыть подсказку",
        "Works while this panel is open": "Работает, пока открыта эта панель",
        "The Mac's keys go to the TV while this panel is open. Click to turn this off":
            "Пока панель открыта, клавиши Mac управляют телевизором. Щёлкните, чтобы отключить",
        "Off: the keys stay with the Mac. Click to control the TV from the keyboard":
            "Выключено: клавиатура работает только на Mac. Щёлкните, чтобы управлять телевизором с клавиатуры",
        "Type on the TV": "Ввести текст на ТВ",
        "Keyboard — type text": "Клавиатура — ввод текста",
        "Lands in whatever text field is focused on the TV": "Текст попадёт в поле, выбранное на ТВ",
        "Over ADB only Latin letters, digits and signs reach the TV. Pair the remote (TV keys) to type in any language.": "По ADB на ТВ доходят только латиница, цифры и знаки. Чтобы печатать на любом языке, свяжите пульт (Ключи ТВ).",
        "The text didn't reach the TV.": "Текст не дошёл до ТВ.",
        "Voice search": "Голосовой поиск",
        "Stop voice search": "Остановить голосовой поиск",
        "Listening — click the mic again when done.": "Слушаю — нажмите микрофон ещё раз, когда закончите.",
        "Keyboard — type text (right-click for options)": "Клавиатура — ввод текста (правый щелчок — настройки)",
        "Live — letters appear as you type": "Сразу — буквы появляются по мере ввода",
        "✓ Live — letters appear as you type": "✓ Сразу — буквы появляются по мере ввода",
        "Send on Return": "Отправлять по Enter",
        "✓ Send on Return": "✓ Отправлять по Enter",
        "Paste clipboard": "Вставить из буфера",
        "Paste clipboard  (⌘V)": "Вставить из буфера  (⌘V)",
        "Type text": "Введите текст",
        "Type text, Return sends": "Введите текст и нажмите Enter",
        "Live typing is on — click to send on Return instead": "Печать сразу включена — нажмите, чтобы отправлять по Enter",
        "Live typing is off — click to turn on": "Печать сразу выключена — нажмите, чтобы включить",
        "Volume": "Громкость",
        "Sound: click to mute / unmute": "Звук: щёлкните, чтобы выключить / включить",
        // errors (FlingKit)
        "Clipboard is empty": "Буфер обмена пуст",
        "No device selected": "Устройство не выбрано",
        "catt is not installed": "catt не установлен",
        "That code doesn't match — read it off the TV again.": "Код не совпадает — посмотрите на экран ТВ ещё раз.",
        "The TV rejected the pairing code. Start over.": "ТВ отклонил код. Начните заново.",
        "The TV no longer trusts this Mac — run TV power setup again.":
            "ТВ больше не доверяет этому Mac — настройте питание ТВ заново.",
        "The TV closed the connection during the handshake.": "ТВ разорвал соединение при подключении.",
        "The TV didn't answer.": "ТВ не ответил.",
        "Run TV power setup first.": "Сначала настройте питание ТВ.",
        "This TV session declined voice — use typed search instead.":
            "ТВ не принял голос — наберите запрос текстом.",
        "The TV didn't open voice search.": "ТВ не открыл голосовой поиск.",
        "The TV did not respond. Make sure it is awake, then try again.":
            "ТВ не отвечает. Убедитесь, что он включён, и попробуйте снова.",
        "catt did not finish in time and was stopped. Try again.":
            "catt не успел ответить и был остановлен. Попробуйте снова.",
    ]

    static let patterns: [(NSRegularExpression, String)] = [
        (#"^Back (\d+)s$"#, "Назад $1 с"),
        (#"^Forward (\d+)s$"#, "Вперёд $1 с"),
        (#"^Volume — (\d+)%$"#, "Громкость — $1%"),
        (#"^Now: (.+)$"#, "Сейчас: $1"),
        (#"^Resume on TV at (.+)$"#, "Возобновить на ТВ с $1"),
        (#"^Couldn't reach the TV \((.*)\)\.$"#, "Не удалось связаться с ТВ ($1)."),
        (#"^catt failed \(exit (-?\d+)\)$"#, "Ошибка catt (код $1)"),
        (#"^Another TV now answers at the address of “(.+)”\. Choose your TV\.$"#,
         "По адресу ТВ «$1» теперь отвечает другой ТВ. Выберите свой ТВ."),
        (#"^Certificate problem \((.*)\)\.$"#, "Проблема с сертификатом ($1)."),
        (#"^Turn on (.+) ▸ Develop ▸ Allow JavaScript from Apple Events to resume videos where you left off\.$"#,
         "Включите в $1 ▸ Разработка ▸ «Разрешить JavaScript из событий Apple», чтобы видео продолжалось с того же места."),
        (#"^macOS asks separately for each app\. FlingPort needs (.+) so it can read the address of your frontmost tab\.$"#,
         "macOS спрашивает отдельно для каждого приложения. FlingPort нужен доступ к $1, чтобы читать адрес открытой вкладки."),
    ].map { (try! NSRegularExpression(pattern: $0.0, options: [.dotMatchesLineSeparators]), $0.1) }

    /// How the onboarding pattern above starts.
    static let onboarding = "^macOS asks separately"

    /// Pieces the onboarding text builds its browser list from.
    static func fixList(_ s: String) -> String {
        s.replacingOccurrences(of: " and ", with: " и ")
         .replacingOccurrences(of: "your browser", with: "вашему браузеру")
    }
}
