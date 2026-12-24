// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (bridge protocol 2, the same on the PC): the actions other software can run through
/// 127.0.0.1:47613 — POST /v1/action {"action": id, param: value} — and that Settings → Shortcuts
/// binds to keys. GET /v1/actions lists them. Not listed on purpose: APKs, adb, files, text,
/// casting a link, choosing a TV.
public enum BridgeActions {
    public static let proto = 2

    public enum Param: Equatable, Sendable {
        case int(name: String, min: Int, max: Int)
        /// The values come from the app (the panel's app tiles, the scenes).
        case choice(name: String)

        public var name: String {
            switch self { case .int(let n, _, _), .choice(let n): return n }
        }
    }

    public struct Action: Equatable, Sendable, Identifiable {
        public let id: String
        public let en: String
        public let ru: String
        public let group: String
        public var param: Param?
        /// Power actions: clients show them apart.
        public var notable: Bool { ["power", "tv_on", "tv_off"].contains(id) }
        /// Held down as a shortcut, it repeats.
        public var repeats: Bool { ["vol_up", "vol_down", "up", "down", "left", "right", "rewind", "ffwd"].contains(id) }

        init(_ id: String, _ en: String, _ ru: String, _ group: String, _ param: Param? = nil) {
            self.id = id; self.en = en; self.ru = ru; self.group = group; self.param = param
        }
    }

    public static let all: [Action] = [
        Action("play_pause", "Play / Pause", "Пауза / воспроизведение", "media"),
        Action("stop", "Stop", "Стоп", "media"),
        Action("next", "Next", "Следующее", "media"),
        Action("prev", "Previous", "Предыдущее", "media"),
        Action("rewind", "Rewind", "Перемотка назад", "media"),
        Action("ffwd", "Fast forward", "Перемотка вперёд", "media"),
        Action("vol_up", "Volume up", "Громче", "volume"),
        Action("vol_down", "Volume down", "Тише", "volume"),
        Action("mute", "Mute", "Без звука", "volume"),
        Action("volume", "Volume", "Громкость", "volume", .int(name: "level", min: 0, max: 100)),
        Action("volume_step", "Volume step", "Шаг громкости", "volume", .int(name: "delta", min: -10, max: 10)),
        Action("up", "Up", "Вверх", "keys"),
        Action("down", "Down", "Вниз", "keys"),
        Action("left", "Left", "Влево", "keys"),
        Action("right", "Right", "Вправо", "keys"),
        Action("ok", "OK", "OK", "keys"),
        Action("back", "Back", "Назад", "keys"),
        Action("home", "Home", "Домой", "keys"),
        Action("settings", "Settings", "Настройки", "keys"),
        Action("power", "Power", "Питание", "power"),
        Action("tv_on", "Turn on", "Включить", "power"),
        Action("tv_off", "Turn off", "Выключить", "power"),
        Action("sleep_timer", "Sleep timer", "Таймер сна", "power", .int(name: "minutes", min: 0, max: 600)),
        Action("launch", "Open an app", "Открыть приложение", "apps", .choice(name: "pkg")),
        Action("scene", "Scene", "Сцена", "scenes", .choice(name: "name")),
        Action("dim", "Dim", "Затемнение", "picture", .int(name: "level", min: 0, max: 100)),
        Action("open_panel", "Open the panel", "Открыть панель", "app"),
        Action("toggle_panel", "Show / hide the panel", "Показать / скрыть панель", "app"),
        Action("cast_tab", "Cast the current tab", "Отправить текущую вкладку", "app"),
    ]

    public static func action(_ id: String) -> Action? { all.first { $0.id == id } }

    /// What the bridge says it can do ("features" in the status reply).
    public static let features = ["actions", "volume_step", "keys_as_actions", "scene", "dim", "sleep_timer",
                                  "tv_power", "toggle_panel", "cast_tab", "for_tv"]

    /// Actions that are for no TV, or say themselves for which: "tv" is not looked at (docs/bridge.md).
    static let forAnyTV: Set<String> = ["open_panel", "toggle_panel", "cast_tab", "scene", "scene_stop",
        "select_device", "rescan", "refresh", "open_setup", "recent_clear", "notify_track"]

    /// "tv": the address of the TV the other program showed when its button was pressed. Another one may
    /// have been chosen since: then nothing is done, rather than to the wrong TV. No "tv" (an older
    /// extension): the chosen one.
    public static func check(_ body: [String: Any], chosen: String?) throws {
        let action = body["action"] as? String ?? ""
        guard let tv = body["tv"], !(tv is NSNull), tv as? String != "",
              !forAnyTV.contains(action), !action.hasPrefix("group_") else { return }
        guard let chosen else { throw Failure("no_device", "no TV is chosen") }
        guard tv as? String == chosen else { throw Failure("other_tv", "another TV is chosen in FlingPort now") }
    }

    /// A request that can't run: {"ok": false, "error", "code"} with the HTTP status `http`.
    /// unknown_action, bad_param: 400; no_device (no TV chosen), unavailable (the TV takes no
    /// keys now): 409; too_fast (over 60 volume steps a second): 429.
    public struct Failure: Error, Equatable, CustomStringConvertible {
        public let code: String
        public let description: String
        public init(_ code: String, _ description: String) { self.code = code; self.description = description }
        public var http: Int {
            switch code {
            case "no_device", "other_tv", "unavailable", "not_paired", "no_network", "away", "not_sent": return 409
            case "too_fast": return 429
            default: return 400
            }
        }
    }

    /// Actions that need no TV: the panel's own.
    public static let withoutTV: Set<String> = ["open_panel", "toggle_panel", "cast_tab"]
    /// Remote keys: they need a TV that takes keys now.
    public static let remoteKeys: Set<String> = ["up", "down", "left", "right", "ok", "back", "home", "settings",
                                                 "power", "mute", "key"]

    /// The number a param of type int carries, inside its range; a Failure otherwise.
    public static func int(_ body: [String: Any], for action: Action) throws -> Int {
        guard case .int(let name, let lo, let hi)? = action.param else { return 0 }
        let raw = body[name]
        let n: Int?
        if let i = raw as? Int { n = i }
        else if let d = raw as? Double, d == d.rounded() { n = Int(exactly: d) }   // 1e300 is whole too: Int(d) would trap
        else if let s = raw as? String { n = Int(s) }
        else { n = nil }
        guard let n, n >= lo, n <= hi else { throw Failure("bad_param", "\(name) must be \(lo)…\(hi)") }
        if action.id == "volume_step" && n == 0 { throw Failure("bad_param", "delta must not be 0") }
        return n
    }

    /// The value among `values` a choice param names (a scene's name in any case); a Failure
    /// when absent or gone.
    public static func choice(_ body: [String: Any], for action: Action, values: [String]) throws -> String {
        guard case .choice(let name)? = action.param else { return "" }
        guard let v = body[name] as? String, !v.isEmpty else { throw Failure("bad_param", "\(name) is missing") }
        if let hit = values.first(where: { $0 == v }) { return hit }
        if action.id == "scene", let hit = values.first(where: { $0.caseInsensitiveCompare(v) == .orderedSame }) { return hit }
        throw Failure("bad_param", "unknown \(name) \(v)")
    }

    /// GET /v1/actions. `apps`: (package, name) of the panel's tiles; `scenes`: their names.
    public static func list(apps: [(pkg: String, name: String)], scenes: [String]) -> [String: Any] {
        let items: [[String: Any]] = all.map { a in
            var o: [String: Any] = ["id": a.id, "ru": a.ru, "en": a.en, "group": a.group, "body": ["action": a.id]]
            if a.notable { o["notable"] = true }
            switch a.param {
            case .int(let name, let lo, let hi)?:
                o["param"] = ["name": name, "type": "int", "min": lo, "max": hi]
            case .choice(let name)?:
                let values: [[String: Any]] = a.id == "launch"
                    ? apps.map { ["value": $0.pkg, "ru": $0.name, "en": $0.name] }
                    : scenes.map { ["value": $0, "ru": $0, "en": $0] }
                o["param"] = ["name": name, "type": "choice", "values": values]
            case nil: break
            }
            return o
        }
        return ["ok": true, "protocol": proto, "actions": items]
    }
}

/// Port: `volume_step` clicks waiting to go out. Clicks add up; at most 30 one way are
/// queued, and a click the other way takes one off first.
public struct VolumeClicks: Equatable, Sendable {
    public private(set) var pending = 0
    /// The TV the waiting clicks are for: another one never gets them.
    private var tv: String?
    public static let cap = 30
    /// More than this many requests within a second is too_fast.
    public static let perSecond = 60
    private var recent: [Date] = []
    public init() {}

    /// Notes a request at `now`; false when it is one too many this second.
    public mutating func allow(now: Date = Date()) -> Bool {
        recent = recent.filter { now.timeIntervalSince($0) < 1 }
        guard recent.count < Self.perSecond else { return false }
        recent.append(now)
        return true
    }

    public mutating func add(_ delta: Int, for tv: String? = nil) {
        if tv != self.tv { pending = 0; self.tv = tv }
        pending = max(-Self.cap, min(Self.cap, pending + delta))
    }

    /// Forgets the clicks that wait for this TV.
    public mutating func drop(for tv: String? = nil) { if tv == self.tv { pending = 0 } }

    /// The next click to send: +1, −1, or nil when none is left.
    public mutating func take(for tv: String? = nil) -> Int? {
        if tv != self.tv { pending = 0 }
        guard pending != 0 else { return nil }
        let one = pending > 0 ? 1 : -1
        pending -= one
        return one
    }
}
