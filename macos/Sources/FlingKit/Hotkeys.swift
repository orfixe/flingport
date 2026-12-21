// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: a system-wide key combination for one FlingPort action (Settings → Shortcuts).
/// `keyCode` is the key's position (kVK_*), so a Russian layout works too; `modifiers` are
/// Carbon's (cmdKey, shiftKey, optionKey, controlKey) as RegisterEventHotKey takes them.
public struct KeyCombo: Codable, Hashable, Sendable {
    public var keyCode: UInt32
    public var modifiers: UInt32

    public static let command: UInt32 = 1 << 8
    public static let shift: UInt32 = 1 << 9
    public static let option: UInt32 = 1 << 11
    public static let control: UInt32 = 1 << 12
    public static let allModifiers = command | shift | option | control

    public init(keyCode: UInt32, modifiers: UInt32) {
        self.keyCode = keyCode; self.modifiers = modifiers & Self.allModifiers
    }

    /// ⌃⌥⇧⌘ and the key, as macOS menus write them.
    public var label: String {
        var s = ""
        if modifiers & Self.control != 0 { s += "⌃" }
        if modifiers & Self.option != 0 { s += "⌥" }
        if modifiers & Self.shift != 0 { s += "⇧" }
        if modifiers & Self.command != 0 { s += "⌘" }
        return s + (Self.keyNames[keyCode] ?? "#\(keyCode)")
    }

    public var isFunctionKey: Bool { Self.functionKeys.contains(keyCode) }

    /// kVK_F1…kVK_F20.
    static let functionKeys: Set<UInt32> = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111,
                                            105, 107, 113, 106, 64, 79, 80, 90]

    /// Key positions by name (US layout), as shown in Settings.
    public static let keyNames: [UInt32: String] = {
        var n: [UInt32: String] = [
            0: "A", 11: "B", 8: "C", 2: "D", 14: "E", 3: "F", 5: "G", 4: "H", 34: "I", 38: "J", 40: "K",
            37: "L", 46: "M", 45: "N", 31: "O", 35: "P", 12: "Q", 15: "R", 1: "S", 17: "T", 32: "U",
            9: "V", 13: "W", 7: "X", 16: "Y", 6: "Z",
            29: "0", 18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9",
            27: "-", 24: "=", 33: "[", 30: "]", 41: ";", 39: "'", 43: ",", 47: ".", 44: "/", 42: "\\", 50: "`",
            49: "Space", 36: "↩", 48: "⇥", 51: "⌫", 117: "⌦", 53: "⎋",
            123: "←", 124: "→", 125: "↓", 126: "↑", 115: "↖", 119: "↘", 116: "⇞", 121: "⇟",
            // the numeric keypad: its own keys, not the row above the letters
            82: "Num 0", 83: "Num 1", 84: "Num 2", 85: "Num 3", 86: "Num 4", 87: "Num 5", 88: "Num 6",
            89: "Num 7", 91: "Num 8", 92: "Num 9", 65: "Num .", 67: "Num *", 69: "Num +", 75: "Num /",
            78: "Num -", 81: "Num =", 76: "Num ↩", 71: "Num ⌧",
        ]
        let f: [UInt32] = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90]
        for (i, code) in f.enumerated() { n[code] = "F\(i + 1)" }
        return n
    }()
}

/// A shortcut held down: its action again after 0.4 s, then every 0.12 s, until the key is let go —
/// or the shortcuts change: an unregistered hot key never says it was released.
@MainActor
public final class KeyRepeater {
    private let delay: Duration
    private let every: Duration
    private var holding: (id: String, task: Task<Void, Never>)?

    public init(delay: Duration = .milliseconds(400), every: Duration = .milliseconds(120)) {
        self.delay = delay
        self.every = every
    }

    public var heldID: String? { holding?.id }

    public func hold(_ id: String, _ fire: @escaping @MainActor () -> Void) {
        stop()
        let delay = self.delay, every = self.every
        holding = (id, Task { @MainActor [weak self] in
            try? await Task.sleep(for: delay)
            while !Task.isCancelled {
                guard self != nil else { return }
                fire()
                try? await Task.sleep(for: every)
            }
        })
    }

    /// The key of `id` was let go; another one held since goes on.
    public func release(_ id: String) { if holding?.id == id { stop() } }

    public func stop() {
        holding?.task.cancel()
        holding = nil
    }
}

/// What a shortcut can do: a bridge action (BridgeActions.swift) without a parameter, or one
/// app tile / one scene. `id` is the bridge's action id, or "launch:<package>" / "scene:<name>"
/// (the key the binding is stored under); `body` is what POST /v1/action would carry.
public struct HotkeyAction: Hashable, Sendable, Identifiable {
    public let id: String
    /// English; the UI translates it. Apps and scenes carry their own name in `name`.
    public let title: String
    public var name: String?
    public let repeats: Bool

    public init(id: String, title: String, name: String? = nil, repeats: Bool = false) {
        self.id = id; self.title = title; self.name = name; self.repeats = repeats
    }

    /// The bridge request this shortcut runs.
    public var body: [String: String] {
        if id.hasPrefix("launch:") { return ["action": "launch", "pkg": String(id.dropFirst(7))] }
        if id.hasPrefix("scene:") { return ["action": "scene", "name": String(id.dropFirst(6))] }
        return ["action": id]
    }

    /// Every bridge action that needs no value.
    public static let fixed: [HotkeyAction] = BridgeActions.all.filter { $0.param == nil }
        .map { HotkeyAction(id: $0.id, title: $0.en, repeats: $0.repeats) }

    public static func app(pkg: String, name: String) -> HotkeyAction {
        HotkeyAction(id: "launch:" + pkg, title: "Open: ", name: name)
    }
    public static func scene(_ name: String) -> HotkeyAction { HotkeyAction(id: "scene:" + name, title: "Scene: ", name: name) }

    /// The list Settings shows: the fixed actions, then the panel's app tiles, then the scenes.
    public static func all(apps: [(pkg: String, name: String)], scenes: [String]) -> [HotkeyAction] {
        var seen = Set<String>()
        let extra = apps.filter { !$0.pkg.isEmpty }.map { app(pkg: $0.pkg, name: $0.name) } + scenes.map(scene)
        return fixed + extra.filter { seen.insert($0.id).inserted }
    }
}

/// Why a combination can't be used, said to the user instead of failing silently.
public enum HotkeyProblem: Equatable, Sendable {
    /// Plain keys and ⌘ / ⇧ alone would take typing and every app's own shortcuts.
    case needsModifier
    /// macOS or FlingPort itself uses it.
    case reserved(String)
    /// Another FlingPort action has it (its id).
    case usedBy(String)
}

/// The shortcuts the user set, by action id. None is set out of the box; ⌃⌥⌘C (cast the tab)
/// stays FlingPort's own, as before.
public struct HotkeyBindings: Codable, Equatable, Sendable {
    public var combos: [String: KeyCombo] = [:]

    public init(_ combos: [String: KeyCombo] = [:]) { self.combos = combos }

    public static let castTabCombo = KeyCombo(keyCode: 8, modifiers: KeyCombo.control | KeyCombo.option | KeyCombo.command)

    /// Combinations macOS, or FlingPort's built-in shortcuts, keep for themselves.
    public static let reserved: [KeyCombo: String] = {
        let c = KeyCombo.command, s = KeyCombo.shift, o = KeyCombo.option, k = KeyCombo.control
        return [
            castTabCombo: "FlingPort: cast the current tab",
            KeyCombo(keyCode: 8, modifiers: c | s): "FlingPort: cast the current tab",
            KeyCombo(keyCode: 20, modifiers: c | s): "macOS: screenshot",
            KeyCombo(keyCode: 21, modifiers: c | s): "macOS: screenshot",
            KeyCombo(keyCode: 23, modifiers: c | s): "macOS: screenshot",
            KeyCombo(keyCode: 22, modifiers: c | s): "macOS: screenshot",
            KeyCombo(keyCode: 49, modifiers: c): "macOS: Spotlight",
            KeyCombo(keyCode: 49, modifiers: c | o): "macOS: Spotlight",
            KeyCombo(keyCode: 49, modifiers: k): "macOS: input source",
            KeyCombo(keyCode: 49, modifiers: k | c): "macOS: emoji",
            KeyCombo(keyCode: 48, modifiers: c): "macOS: app switcher",
            KeyCombo(keyCode: 12, modifiers: k | c): "macOS: lock screen",
            KeyCombo(keyCode: 53, modifiers: c | o): "macOS: force quit",
            KeyCombo(keyCode: 3, modifiers: k | c): "macOS: full screen",
            KeyCombo(keyCode: 126, modifiers: k): "macOS: Mission Control",
            KeyCombo(keyCode: 125, modifiers: k): "macOS: app windows",
            KeyCombo(keyCode: 123, modifiers: k): "macOS: Spaces",
            KeyCombo(keyCode: 124, modifiers: k): "macOS: Spaces",
        ]
    }()

    /// Nil when `combo` can go to `action`.
    public func problem(_ combo: KeyCombo, for action: String) -> HotkeyProblem? {
        let strong = combo.modifiers & (KeyCombo.command | KeyCombo.option | KeyCombo.control)
        let count = [KeyCombo.command, KeyCombo.shift, KeyCombo.option, KeyCombo.control]
            .filter { combo.modifiers & $0 != 0 }.count
        // F-keys may go alone; anything else needs ⌃ or ⌥, or ⌘ with one more modifier
        if !combo.isFunctionKey {
            if strong == 0 { return .needsModifier }
            if strong == KeyCombo.command && count < 2 { return .needsModifier }
        }
        if let who = Self.reserved[combo] { return .reserved(who) }
        if let other = combos.first(where: { $0.key != action && $0.value == combo })?.key { return .usedBy(other) }
        return nil
    }

    /// Sets `combo` for `action` (nil clears it); a problem leaves the bindings as they were.
    @discardableResult
    public mutating func set(_ combo: KeyCombo?, for action: String) -> HotkeyProblem? {
        guard let combo else { combos[action] = nil; return nil }
        if let p = problem(combo, for: action) { return p }
        combos[action] = combo
        return nil
    }

    // MARK: stored

    public static let defaultsKey = "hotkeys"

    public static func load(_ d: UserDefaults = .standard) -> HotkeyBindings {
        guard let data = d.data(forKey: defaultsKey),
              let b = try? JSONDecoder().decode(HotkeyBindings.self, from: data) else { return HotkeyBindings() }
        return b
    }

    public func save(_ d: UserDefaults = .standard) {
        if let data = try? JSONEncoder().encode(self) { d.set(data, forKey: Self.defaultsKey) }
    }
}
