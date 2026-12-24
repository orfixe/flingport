// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: which cards to hide (nothing to do on this TV, or the panel has their keys) is worked out only while somebody
/// can see cards. With the panel closed every change of the TV's state asked for it again, for nobody (1.1.0: up to 30%
/// more work with the panel closed than 1.0.0). A change that came meanwhile is remembered: the panel works it out
/// once as it opens, before it is on screen.
public struct FitGate: Sendable {
    public private(set) var stale = false
    public init() {}

    /// Something changed. True: work it out now. False: nobody sees the cards, later.
    public mutating func changed(seen: Bool) -> Bool {
        stale = !seen
        return seen
    }

    /// The cards are about to be seen. True: something changed since they were last worked out.
    public mutating func opening() -> Bool {
        defer { stale = false }
        return stale
    }
}
