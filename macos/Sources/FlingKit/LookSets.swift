// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

// Port (0.13.6, the same ids as the PC and Android apps): the app's look is three choices, each
// made by itself: the theme (the windows' colours), the accent and the icon. A set picks all
// three at once; changing one of them afterwards just leaves no set marked.
// Pure data: Fling/LookUI.swift turns it into colours, windows and pictures.

/// The windows' colours. `system`, `light` and `dark` are macOS's own; the others put their
/// background under macOS's light or dark controls (the PC's presets of the same names).
public enum LookTheme: String, CaseIterable, Sendable {
    case system, light, dark, midnight, forest, frost, paper, latte

    /// nil: as the Mac is now.
    public var dark: Bool? {
        switch self {
        case .system: return nil
        case .dark, .midnight, .forest: return true
        case .light, .frost, .paper, .latte: return false
        }
    }

    /// The window's background, "#rrggbb"; nil: macOS's own.
    public var background: String? {
        switch self {
        case .system, .light, .dark: return nil
        case .midnight: return "#151b28"
        case .forest: return "#17211b"
        case .frost: return "#edf2f8"
        case .paper: return "#f5efe3"
        case .latte: return "#eff1f5"
        }
    }

    public var title: String {
        switch self {
        case .system: return "As the system"
        case .light: return "Light"
        case .dark: return "Dark"
        case .midnight: return "Midnight"
        case .forest: return "Forest"
        case .frost: return "Frost"
        case .paper: return "Paper"
        case .latte: return "Latte"
        }
    }
}

/// The colour of what is chosen, pressed or switched on. `system`: the Mac's own accent.
public enum LookAccent: String, CaseIterable, Sendable {
    case system, blue, teal, green, pink, purple, amber, graphite

    /// "#rrggbb" on a dark and on a light window; nil for the Mac's own.
    public func hex(dark: Bool) -> String? {
        switch self {
        case .system: return nil
        case .blue: return dark ? "#0a84ff" : "#007aff"
        case .teal: return dark ? "#40c8e0" : "#0a7f99"
        case .green: return dark ? "#30d158" : "#1e8e3e"
        case .pink: return dark ? "#ff375f" : "#d6204e"
        case .purple: return dark ? "#bf5af2" : "#8e44ad"
        case .amber: return dark ? "#ff9f0a" : "#c25e00"
        case .graphite: return dark ? "#a1a1a6" : "#6e6e73"
        }
    }

    public var title: String {
        switch self {
        case .system: return "As the system"
        case .blue: return "Blue"
        case .teal: return "Teal"
        case .green: return "Green"
        case .pink: return "Pink"
        case .purple: return "Purple"
        case .amber: return "Amber"
        case .graphite: return "Grey"
        }
    }
}

/// The app's icon: the same sign on a plate of its own colours.
public enum LookIcon: String, CaseIterable, Sendable {
    case fling, system, night, paper, sea, sunset, forest, graphite

    /// The plate's gradient (top left → bottom right) and the sign's colour. nil for `system`:
    /// that plate is painted with the Mac's accent (`systemPlate`).
    public var colours: (from: String, to: String, sign: String)? {
        switch self {
        case .fling: return ("#3E8BFF", "#5B4DFF", "#FFFFFF")
        case .system: return nil
        case .night: return ("#292D46", "#10111D", "#FFFFFF")
        case .paper: return ("#FFFFFF", "#E6EBFF", "#3655CF")
        case .sea: return ("#0DB6AC", "#09698D", "#FFFFFF")
        case .sunset: return ("#FF8A4C", "#D43A78", "#FFFFFF")
        case .forest: return ("#5DAA5A", "#1F6B4A", "#FFFFFF")
        case .graphite: return ("#70747B", "#373B42", "#FFFFFF")
        }
    }

    /// The `system` icon's plate from the Mac's accent (r, g, b in 0…1): 15 % lighter → 25 %
    /// darker, under a white sign. A very light accent is first brought down to a brightness of
    /// about 45 %, so that the white sign stays readable.
    public static func systemPlate(r: Double, g: Double, b: Double) -> (from: [Double], to: [Double]) {
        var c = [r, g, b].map { min(1, max(0, $0)) }
        let luma = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        if luma > 0.6 { c = c.map { $0 * 0.45 / luma } }
        return (c.map { $0 + (1 - $0) * 0.15 }, c.map { $0 * 0.75 })
    }

    public var title: String {
        switch self {
        case .fling: return "Signature"
        case .system: return "System"
        case .night: return "Night"
        case .paper: return "Paper"
        case .sea: return "Sea"
        case .sunset: return "Sunset"
        case .forest: return "Forest"
        case .graphite: return "Graphite"
        }
    }
}

/// What is chosen now. The default is the Signature set; only what differs from it is stored,
/// so settings written before 0.13.6 (none of these keys) read as that set.
public struct LookChoice: Equatable, Sendable {
    public var theme: LookTheme
    public var accent: LookAccent
    public var icon: LookIcon

    public init(theme: LookTheme = .system, accent: LookAccent = .blue, icon: LookIcon = .fling) {
        self.theme = theme; self.accent = accent; self.icon = icon
    }

    public static let standard = LookChoice()
    static let themeKey = "lookTheme", accentKey = "lookAccent", iconKey = "lookIcon"

    /// Unknown stored values (a newer version's, a damaged setting) → the default of that part.
    public static func load(_ d: UserDefaults = .standard) -> LookChoice {
        LookChoice(theme: d.string(forKey: themeKey).flatMap(LookTheme.init(rawValue:)) ?? standard.theme,
                   accent: d.string(forKey: accentKey).flatMap(LookAccent.init(rawValue:)) ?? standard.accent,
                   icon: d.string(forKey: iconKey).flatMap(LookIcon.init(rawValue:)) ?? standard.icon)
    }

    public func save(_ d: UserDefaults = .standard) {
        func put(_ value: String, _ key: String, _ isDefault: Bool) {
            if isDefault { d.removeObject(forKey: key) } else { d.set(value, forKey: key) }
        }
        put(theme.rawValue, Self.themeKey, theme == Self.standard.theme)
        put(accent.rawValue, Self.accentKey, accent == Self.standard.accent)
        put(icon.rawValue, Self.iconKey, icon == Self.standard.icon)
    }

    /// The set these three make together, nil when they are a mix of the person's own.
    public var set: LookSet? { LookSet.allCases.first { $0.choice == self } }
}

/// The eight sets: a quick choice of theme, accent and icon at once.
public enum LookSet: String, CaseIterable, Sendable {
    case fling, system, night, paper, sea, sunset, forest, graphite

    public var choice: LookChoice {
        switch self {
        case .fling: return LookChoice(theme: .system, accent: .blue, icon: .fling)
        case .system: return LookChoice(theme: .system, accent: .system, icon: .system)
        case .night: return LookChoice(theme: .midnight, accent: .purple, icon: .night)
        case .paper: return LookChoice(theme: .paper, accent: .blue, icon: .paper)
        case .sea: return LookChoice(theme: .frost, accent: .teal, icon: .sea)
        case .sunset: return LookChoice(theme: .latte, accent: .pink, icon: .sunset)
        case .forest: return LookChoice(theme: .forest, accent: .green, icon: .forest)
        case .graphite: return LookChoice(theme: .dark, accent: .graphite, icon: .graphite)
        }
    }

    public var title: String { LookIcon(rawValue: rawValue)?.title ?? rawValue }
}

/// "#rrggbb" → r, g, b in 0…1; nil for anything else.
public func lookRGB(_ hex: String) -> (r: Double, g: Double, b: Double)? {
    let s = hex.hasPrefix("#") ? String(hex.dropFirst()) : hex
    guard s.count == 6, let v = UInt32(s, radix: 16) else { return nil }
    return (Double((v >> 16) & 0xff) / 255, Double((v >> 8) & 0xff) / 255, Double(v & 0xff) / 255)
}

/// WCAG contrast of two colours (1…21).
public func lookContrast(_ a: (r: Double, g: Double, b: Double), _ b: (r: Double, g: Double, b: Double)) -> Double {
    func lum(_ c: (r: Double, g: Double, b: Double)) -> Double {
        func lin(_ v: Double) -> Double { v <= 0.04045 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4) }
        return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b)
    }
    let (x, y) = (lum(a), lum(b))
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)
}
