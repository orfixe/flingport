// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The slider's gentle rise (VolumeRise), AudioChain.swift.
// swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

@Suite struct VolumeGentleTests {
    @Test func test_louder_goes_in_steps_of_four_percent_quieter_at_once() {
        #expect(VolumeRise.next(sent: 20, target: 80, max: 100) == 24)
        #expect(VolumeRise.next(sent: 78, target: 80, max: 100) == 80)          // never past the target
        #expect(VolumeRise.next(sent: 80, target: 30, max: 100) == 30)          // quieter: at once
        #expect(VolumeRise.next(sent: 30, target: 30, max: 100) == 30)
        #expect(VolumeRise.next(sent: 3, target: 15, max: 15) == 4)             // a 0…15 TV: one unit
        #expect(VolumeRise.next(sent: 10, target: 60, max: 60) == 12)
        // about a second from 20 % to 80 %
        var s = 20, n = 0
        while s < 80 { s = VolumeRise.next(sent: s, target: 80, max: 100); n += 1 }
        #expect(n == 15)
    }
}
