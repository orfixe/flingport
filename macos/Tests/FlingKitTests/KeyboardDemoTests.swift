// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// The film behind "?": it shows what the keys really do, and starts over without a jump.
@Suite struct KeyboardDemoTests {
    @Test func itEndsAsItBegan() {
        let first = KeyboardDemo.frame(at: 0), last = KeyboardDemo.frame(at: KeyboardDemo.length - 0.001)
        #expect(abs(last.column - first.column) < 1e-9 && abs(last.row - first.row) < 1e-9 && abs(last.open) < 1e-9)
        #expect(abs(last.level - first.level) < 1e-9 && abs(last.paused) < 1e-9 && last.showsLevel == 0)
        #expect(last.pressed == nil && last.flying == nil)
        #expect(KeyboardDemo.frame(at: KeyboardDemo.length) == first)
    }

    @Test func eachStepShowsItsKey() {
        func still(_ s: KeyboardDemo.Step) -> KeyboardDemo.Frame { KeyboardDemo.frame(at: KeyboardDemo.still(of: s) + 0.001) }
        #expect(KeyboardDemo.Step.allCases.allSatisfy { still($0).step == $0 })
        #expect(still(.move).column > 0.99 && still(.ok).open > 0.99 && still(.pause).paused > 0.99)
        #expect(still(.volume).level > 0.54 && still(.volume).showsLevel == 1 && abs(still(.back).open) < 0.01)
    }

    /// Nothing jumps from one picture to the next.
    @Test func itMovesSoftly() {
        var was = KeyboardDemo.frame(at: 0)
        for i in 1...Int(KeyboardDemo.length * 60) {
            let f = KeyboardDemo.frame(at: Double(i) / 60)
            for (a, b) in [(f.column, was.column), (f.row, was.row), (f.open, was.open), (f.paused, was.paused),
                           (f.level, was.level), (f.showsLevel, was.showsLevel), (f.down, was.down)] { #expect(abs(a - b) < 0.21) }
            was = f
        }
    }

    @Test func theKeysDoWhatTheFilmSays() {
        func action(_ k: KeyboardDemo.Key) -> RemoteKeyMap.Action {
            RemoteKeyMap.action(for: k.remote, shift: false, isRepeat: false, casting: true, paired: true)
        }
        #expect(action(.right) == .tvKey(ATVKeyCode.dpadRight) && action(.up) == .tvKey(ATVKeyCode.dpadUp))
        #expect(action(.ok) == .tvKey(ATVKeyCode.dpadCenter) && action(.back) == .tvKey(ATVKeyCode.back))
        #expect(action(.plus) == .tvKey(ATVKeyCode.volumeUp) && action(.minus) == .tvKey(ATVKeyCode.volumeDown))
        #expect(action(.space) == .playPause)
    }
}
