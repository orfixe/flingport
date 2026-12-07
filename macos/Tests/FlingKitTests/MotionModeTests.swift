// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: the "Animations" setting against the system's "Reduce motion" (desktop tests/test_motion.py).
struct MotionModeTests {
    @Test func settingAgainstSystem() {
        #expect(MotionMode.system.animates(reduceMotion: false))
        #expect(!MotionMode.system.animates(reduceMotion: true))
        #expect(MotionMode.on.animates(reduceMotion: false))
        #expect(MotionMode.on.animates(reduceMotion: true))
        #expect(!MotionMode.off.animates(reduceMotion: false))
        #expect(!MotionMode.off.animates(reduceMotion: true))
    }

    @Test func savedAndBroken() throws {
        let name = "fling-motion-\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        #expect(MotionMode.saved(d) == .system)
        for m in MotionMode.allCases {
            m.save(d)
            #expect(MotionMode.saved(d) == m)
        }
        d.set("sometimes", forKey: MotionMode.key)
        #expect(MotionMode.saved(d) == .system)
    }

    @Test func stillMarkGoesRound() {
        #expect(MotionMode.litDot(0) == 0)
        #expect(MotionMode.litDot(0.7) == 1)
        #expect(MotionMode.litDot(1.3) == 2)
        #expect(MotionMode.litDot(1.9) == 0)
        #expect(MotionMode.litDot(-.infinity) == 0)
    }
}
