// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: how long somebody who asks whether a key arrived is kept waiting (`AppState.pressTVKey(confirmed:)`).
/// Shorter than those who ask wait themselves: a mini app and a desktop remote give up after 5 s.
enum KeyWent {
    static let wait: TimeInterval = 3.5

    /// What is left until `end`, never less than nothing.
    static func seconds(to end: ContinuousClock.Instant, from now: ContinuousClock.Instant = .now) -> TimeInterval {
        let left = end - now
        return max(0, Double(left.components.seconds) + Double(left.components.attoseconds) / 1e18)
    }
}
