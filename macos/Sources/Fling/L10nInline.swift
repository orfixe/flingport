// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import FlingKit

/// Port: phrases put together from parts (a name, a number, a reason) in every language, not in
/// Russian and English alone.
///
/// `trf("{1} volume: {2}%", name, percent)`: the phrase with numbered places is the key, as any
/// other phrase is; each language's table has it with the same places, in its own word order.
func trf(_ key: String, _ parts: CustomStringConvertible...) -> String {
    var text = tr(key)
    for (i, part) in parts.enumerated() {
        text = text.replacingOccurrences(of: "{\(i + 1)}", with: part.description)
    }
    return text
}

/// The Russian of the phrases that used to be written in the code as "Russian or English".
enum InlineRU {
    static let exact: [String: String] = [
        // Settings → General → Volume over HDMI-CEC (CECVolumeSetting.swift)
        "Volume over HDMI-CEC": "Громкость по HDMI-CEC",
        "For an Android TV box plugged into a TV.": "Для приставки Android TV, вставленной в телевизор.",
        "That didn't work. Check that HDMI-CEC is on in the box's settings.":
            "Не получилось. Проверьте, что HDMI-CEC включён в настройках приставки.",
        "Needs ADB: connect it in the panel.": "Нужен ADB: подключите его в панели.",
        "Asking the box…": "Спрашиваю приставку…",
        "This is a TV itself: its volume is set directly.": "Это сам телевизор: его громкость и так меняется напрямую.",
        "Samsung TVs ignore volume over HDMI-CEC. Add the TV to the devices: it is controlled over the network.":
            "Телевизоры Samsung не слушают громкость по HDMI-CEC. Добавьте телевизор в список устройств: он управляется по сети.",
        "The box passes − / + on to “{1}”. HDMI-CEC tells no level, so there is no slider.":
            "− / + приставка передаёт дальше: «{1}». Уровень по HDMI-CEC не виден, поэтому без ползунка.",
        "The box passes − / + on to the TV or receiver. HDMI-CEC tells no level, so there is no slider.":
            "− / + приставка передаёт дальше: телевизору или ресиверу. Уровень по HDMI-CEC не виден, поэтому без ползунка.",
        "− / + will change the TV's or receiver's volume, not the box's. There will be no slider.":
            "− / + будут менять громкость телевизора или ресивера, а не приставки. Ползунка не будет.",
        // the volume block (VolumeChainView.swift)
        "Sound system": "Звуковая система",
        "Box": "Приставка",
        "optical": "оптика",
        "line out": "линейный выход",
        "headphones": "наушники",
        "Bluetooth speaker": "Bluetooth-колонка",
        "USB audio": "USB-аудио",
        "Soundbar (optical)": "Саундбар (оптика)",
        "Speakers (line out)": "Колонки (линейный выход)",
        "Headphones": "Наушники",
        "Speakers": "Динамики",
        "The volume is set on {1} itself": "Громкость меняется на самом устройстве: {1}",
        "The volume is set on the speaker or soundbar itself": "Громкость меняется на самой колонке или саундбаре",
        "Even out": "Выровнять",
        "{1} is below its top, so it is quieter. Even out: {1} to its top and the main volume down by as much — the room sounds the same.":
            "{1} не на максимуме, поэтому звук тише. Выровнять: {1} на максимум, а главная громкость тише на столько же — громкость в комнате не изменится.",
        "{1} volume": "Громкость: {1}",
        "{1} volume: {2}%": "Громкость {1}: {2}%",
        "{1} volume: over the network, its own remote": "Громкость {1}: по сети, через его собственный пульт",
        "{1} volume: the keys go over HDMI-CEC": "Громкость {1}: кнопки идут через HDMI-CEC",
        "Allow control…": "Разрешить управление…",
        "The TV asks whether FlingPort may control it; after Allow its volume is set from here":
            "Телевизор спросит, можно ли FlingPort им управлять; после «Разрешить» его громкость меняется отсюда",
        "Press Allow on the TV": "Нажмите «Разрешить» на телевизоре",
        "shown": "открыто",
        "hidden": "скрыто",
        // Settings → General → Animations (Motion.swift): "off" of the animations, plural in Russian
        "Animations off": "Выключены",
    ]

    /// The actions' names (BridgeActions: shortcuts, the widgets, the bridge), English → Russian.
    static let actions: [String: String] = Dictionary(BridgeActions.all.map { ($0.en, $0.ru) }, uniquingKeysWith: { a, _ in a })

    /// An action's name: Russian is the action's own word (the tables have some of these English
    /// words with another meaning: "Up" is also "higher" in the panel's layout).
    static func action(_ a: BridgeActions.Action) -> String { Lang.isRussian ? a.ru : tr(a.en) }

    /// "TV" as a thing in the room (the volume block); the tables' "TV" is the short "ТВ".
    static var tvSet: String { Lang.isRussian ? "Телевизор" : tr("TV") }
}

/// Port: what Russian gets by rule (a pattern with a name or a number in it, "Prefix: reason"),
/// for the other languages. The key is the phrase with numbered places — "Back {1}s",
/// "Scene “{1}” didn't run: TV “{2}” wasn't found." — and their tables have it as any other.
enum RuleWords {
    /// "^Back (\d+)s$" → "Back {1}s".
    static func key(of pattern: String) -> String {
        var out = "", depth = 0, group = 0, escaped = false
        for ch in pattern {
            if escaped {
                if depth == 0 { out.append(ch) }
                escaped = false
            } else if ch == "\\" {
                escaped = true
            } else if ch == "(" {
                if depth == 0 { group += 1; out += "{\(group)}" }
                depth += 1
            } else if ch == ")" {
                depth -= 1
            } else if depth == 0, ch != "^", ch != "$" {
                out.append(ch)
            }
        }
        return out
    }

    /// Every rule's pattern with its key.
    static let patterns: [(NSRegularExpression, String)] = russianPatterns.map { ($0.0, key(of: $0.0.pattern)) }

    /// The keys the rules ask the tables for: what a language is measured against, with the rest.
    static let keys: Set<String> = Set(patterns.map(\.1))
        .union(ADBRU.prefixes.map(\.0)).union(ADBRU.suffixes.map(\.0))
        .union([ToolsRU.installPrefix, ToolsRU.serverCode])

    static func translate(_ text: String, lang: String) -> String? {
        func words(_ key: String) -> String? { ExtraL10n.lookup(key, lang: lang) }
        let whole = NSRange(text.startIndex..., in: text)
        for (rx, key) in patterns {
            guard let m = rx.firstMatch(in: text, range: whole) else { continue }
            guard var line = words(key) else { return nil }
            for g in 1..<m.numberOfRanges {
                let part = Range(m.range(at: g), in: text).map { String(text[$0]) } ?? ""
                line = line.replacingOccurrences(of: "{\(g)}", with: part)
            }
            return line
        }
        // "Prefix: rest" and "head suffix": the other part is translated on its own (a reason, a name)
        for (en, _) in ADBRU.prefixes where text.hasPrefix(en) {
            guard let p = words(en) else { return nil }
            let rest = String(text.dropFirst(en.count))
            return p + (words(rest) ?? rest)
        }
        for (en, _) in ADBRU.suffixes where text.hasSuffix(en) {
            guard let s = words(en) else { return nil }
            let head = String(text.dropLast(en.count))
            return (words(head) ?? head) + s
        }
        for en in [ToolsRU.installPrefix, ToolsRU.serverCode] where text.hasPrefix(en) {
            guard let p = words(en) else { return nil }
            let rest = String(text.dropFirst(en.count))
            return p + (words(rest) ?? rest)
        }
        return nil
    }
}
