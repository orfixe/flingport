// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The slider's gentle rise (VolumeRise) and "Even out" (VolumeEvenOut), AudioChain.swift.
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

    func box(_ level: Int, of max: Int = 15) -> AudioChain.Hop {
        AudioChain.Hop(kind: .box, name: "Mi Box", via: .device, level: level, max: max)
    }

    func tv(_ level: Int, via: AudioChain.Via = .network) -> AudioChain.Hop {
        AudioChain.Hop(kind: .tv, name: "Samsung", host: "192.0.2.20", via: via, level: level, max: 100)
    }

    @Test func test_even_out_lowers_the_tv_by_as_much_as_the_box_is_below_its_top() {
        #expect(VolumeEvenOut.plan(main: tv(30), box: box(10)) == .init(main: 20, box: 15))
        #expect(VolumeEvenOut.plan(main: tv(45), box: box(7)) == .init(main: 21, box: 15))
        // a change still on its way counts, not the level last read
        #expect(VolumeEvenOut.plan(main: tv(30), box: box(10), mainNow: 60) == .init(main: 40, box: 15))
    }

    @Test func test_nothing_to_even_out() {
        #expect(VolumeEvenOut.plan(main: tv(30), box: box(15)) == nil)                       // at its top
        #expect(VolumeEvenOut.plan(main: tv(30), box: box(-1)) == nil)                       // not known
        #expect(VolumeEvenOut.plan(main: tv(-1), box: box(5)) == nil)                        // main without a level
        #expect(VolumeEvenOut.plan(main: tv(30, via: .none), box: box(5)) == nil)            // only read
        let soundbar = AudioChain.Hop(kind: .speaker, name: nil, via: .device, level: 0, max: 0, fixed: true)
        #expect(VolumeEvenOut.plan(main: soundbar, box: box(5)) == nil)                      // set on the speaker
        #expect(VolumeEvenOut.plan(main: tv(30), box: tv(20)) == nil)                        // not a box
    }
}
