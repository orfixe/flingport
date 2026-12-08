// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// The position of a video whose app dates its reports by a clock of its own. The numbers are those of
/// a Google TV box with YouTube, as in desktop/tests/test_app_clocks.py.
@Suite struct AppClocksTests {
    static let long = 2_079_360.0

    static func at(_ c: inout AppClocks, _ pos: Double, _ upd: Double, _ now: Double, _ seen: Double,
                   length: Double? = long, playing: Bool = true) -> Double? {
        c.position(ip: "192.0.2.10", package: "com.google.android.youtube.tv",
                   report: .init(position: pos, updated: upd, speed: playing ? 1 : 0, uptime: now),
                   length: length, playing: playing, seen: seen)
    }

    static func near(_ got: Double?, _ want: Double) -> Bool { got.map { abs($0 - want) <= 1500 } ?? false }

    @Test func test_the_tvs_own_clock() {
        var c = AppClocks()
        #expect(Self.at(&c, 60000, 100000, 130000, 0) == 90000)
        #expect(Self.at(&c, 500000, 133000, 134000, 4000) == 501000)
        #expect(Self.at(&c, 700000, 1134000, 1234000, 1104000) == 800000)
    }

    @Test func test_youtubes_clock_is_learnt_from_a_new_report() {
        var c = AppClocks()
        #expect(Self.at(&c, 68882, 85818858, 246525190, 0) == nil)
        #expect(Self.at(&c, 68882, 85818858, 246526000, 800) == nil)
        #expect(Self.at(&c, 1602425, 87352397, 246526510, 1300, playing: false) == 1602425)
        #expect(Self.near(Self.at(&c, 1603224, 87355017, 246528790, 3600), 1603224))
        #expect(Self.near(Self.at(&c, 1603224, 87355017, 246544110, 18900), 1603224 + 15320))
        #expect(Self.near(Self.at(&c, 100000, 87955017, 247138790, 613600), 110000))
        #expect(Self.at(&c, 100000, 87955017, 257138790, 10613600) == nil)      // the box slept again
        #expect(Self.at(&c, 5000, 88000000, 258000000, 11500000) == nil)
    }

    @Test func test_without_the_length() {
        var c = AppClocks()
        #expect(Self.at(&c, 68882, 85818858, 246525190, 0, length: nil) == nil)
    }
}
