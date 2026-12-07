// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Settings → General → Animations, as in the Windows / Linux build ("motion" in fling.json):
/// as in the system (Reduce motion), always, or off.
public enum MotionMode: String, CaseIterable, Sendable {
    case system, on, off

    public static let key = "motion"

    public static func saved(_ d: UserDefaults = .standard) -> MotionMode {
        MotionMode(rawValue: d.string(forKey: key) ?? "") ?? .system
    }

    public func save(_ d: UserDefaults = .standard) {
        if self == .system { d.removeObject(forKey: Self.key) } else { d.set(rawValue, forKey: Self.key) }
    }

    public func animates(reduceMotion: Bool) -> Bool {
        switch self {
        case .system: return !reduceMotion
        case .on: return true
        case .off: return false
        }
    }

    /// The still "working…" mark: which of its three dots is lit.
    public static func litDot(_ t: TimeInterval) -> Int {
        guard t.isFinite, t >= 0 else { return 0 }
        return Int((t / 0.6).truncatingRemainder(dividingBy: 3))
    }
}
