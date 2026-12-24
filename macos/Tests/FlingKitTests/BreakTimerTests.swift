// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

@Suite struct BreakTimerTests {
    private let t0 = Date(timeIntervalSince1970: 1_000_000)

    @Test func itGoesByTheClockAndEndsOnce() {
        var b = BreakTimer()
        b.start(minutes: 5, now: t0)
        #expect(b.phase == .running && b.left(now: t0 + 60) == 240)
        b.tick(now: t0 + 299)
        #expect(b.phase == .running)
        b.tick(now: t0 + 4000)                 // the Mac slept meanwhile
        #expect(b.phase == .done && b.left(now: t0 + 4000) == 0)
    }

    @Test func aPauseKeepsWhatIsLeft() {
        var b = BreakTimer()
        b.start(minutes: 10, now: t0)
        b.pause(now: t0 + 90)
        #expect(b.phase == .paused && b.left(now: t0 + 9999) == 510)
        b.resume(now: t0 + 1000)
        #expect(b.phase == .running && b.left(now: t0 + 1010) == 500)
        b.stop()
        #expect(b == BreakTimer())
    }

    @Test func pausingATimeThatIsUpIsTheEnd() {
        var b = BreakTimer()
        b.start(minutes: 1, now: t0)
        b.pause(now: t0 + 61)
        #expect(b.phase == .done)
        b.resume(now: t0 + 62)
        #expect(b.phase == .done)
    }

    @Test func itLastsOverARestart() throws {
        var b = BreakTimer()
        b.start(minutes: 15, now: t0)
        #expect(try JSONDecoder().decode(BreakTimer.self, from: JSONEncoder().encode(b)) == b)
        #expect(BreakTimer.clamp(0) == 1 && BreakTimer.clamp(999) == 180)
        #expect(BreakTimer.face(599.2) == "10:00" && BreakTimer.face(61) == "1:01" && BreakTimer.face(-3) == "0:00")
    }
}
