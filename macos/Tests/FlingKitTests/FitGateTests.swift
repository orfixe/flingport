// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
@testable import FlingKit

/// 1.1.1: with the panel closed the cards are not worked out again at every change of the TV's state.
@Suite struct FitGateTests {
    @Test func nothingIsWorkedOutWhileNobodyLooks() {
        var gate = FitGate()
        let done = (0..<50).filter { _ in gate.changed(seen: false) }.count
        #expect(done == 0, "50 changes with the panel closed: no pass")
    }

    @Test func oneCatchUpAsThePanelOpens() {
        var gate = FitGate()
        for _ in 0..<50 { _ = gate.changed(seen: false) }
        let first = gate.opening(), second = gate.opening()
        #expect(first, "what changed meanwhile is worked out once, before the panel shows")
        #expect(!second, "and not again at the next opening")
    }

    @Test func anOpenPanelIsAsBefore() {
        var gate = FitGate()
        let one = gate.changed(seen: true), two = gate.changed(seen: true), owed = gate.opening()
        #expect(one && two)
        #expect(!owed, "nothing is owed after a pass made at once")
    }

    @Test func aChangeSeenClearsWhatWasOwed() {
        var gate = FitGate()
        _ = gate.changed(seen: false)
        let now = gate.changed(seen: true), owed = gate.opening()
        #expect(now)
        #expect(!owed)
    }
}
