// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on PC and Android): the rules for the TV's power key, which toggles.
///
/// - A second press to the same TV within `settle` seconds is not sent: a box that switches the TV
///   over HDMI (CEC) is still busy, and the second press turned the TV back on.
/// - When the TV has reported its state, the press means the opposite of that state; unknown, it
///   is the raw toggle. Over the Android TV remote protocol only POWER (26) works: Google TV
///   ignores SLEEP (223) and WAKEUP (224) there, so every direction is 26 on that transport.
/// - A press is never replayed: it is counted as sent the moment it is decided, so a retry or a
///   reconnect after it is a second press and falls under `settle`.
public enum PowerKey {
    public static let settle: TimeInterval = 3

    /// What the person meant, from the state the TV reported.
    public enum Intent: Equatable, Sendable { case turnOff, turnOn, toggle }

    public static func intent(isOn: Bool?) -> Intent {
        switch isOn {
        case true?: return .turnOff
        case false?: return .turnOn
        case nil: return .toggle
        }
    }

    /// The key for `intent` on the Android TV remote protocol: always POWER (see above).
    public static func remoteCode(for intent: Intent) -> Int32 { ATVKeyCode.power }

    /// True for the keys that toggle power (only POWER: SLEEP and WAKEUP go one way).
    public static func toggles(_ code: Int32) -> Bool { code == ATVKeyCode.power }
}

/// Port: when a power press last went to each TV. One per app (`AppState.powerPresses`).
public final class PowerPresses: @unchecked Sendable {
    private var sentAt: [String: Date] = [:]
    private let lock = NSLock()
    private let now: () -> Date

    public init(now: @escaping () -> Date = Date.init) { self.now = now }

    /// True, and the press is counted, when a power press may go to `tv` now; false within
    /// `PowerKey.settle` of the last one to it. A TV with no id (none chosen) is never held back.
    public func allow(_ tv: String?) -> Bool {
        guard let tv, !tv.isEmpty else { return true }
        lock.lock(); defer { lock.unlock() }
        let t = now()
        if let last = sentAt[tv], t.timeIntervalSince(last) < PowerKey.settle, t >= last { return false }
        sentAt[tv] = t
        return true
    }
}
