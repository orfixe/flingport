// SPDX-License-Identifier: BSL-1.0
// From Fling's Tests/FlingKitTests/KeyboardRemoteTests.swift
// (https://github.com/tatianathevisionary/fling) by Damion Rashford and Tatiana, Boost Software
// License 1.0 (macos/LICENSE-fling.txt), modified by orfixe and the Fling port contributors.
import Testing
@testable import FlingKit

@Suite struct PortKeyMapTests {
    private func act(_ key: RemoteKeyMap.Key, shift: Bool = false, isRepeat: Bool = false,
                     casting: Bool = false, paired: Bool = false) -> RemoteKeyMap.Action {
        RemoteKeyMap.action(for: key, shift: shift, isRepeat: isRepeat, casting: casting, paired: paired)
    }

    @Test func pairedKeysDriveTheTV() {
        #expect(act(.up, paired: true) == .tvKey(ATVKeyCode.dpadUp))
        #expect(act(.ok, paired: true) == .tvKey(ATVKeyCode.dpadCenter))
        #expect(act(.back, paired: true) == .tvKey(ATVKeyCode.back))
        #expect(act(.home, paired: true) == .tvKey(ATVKeyCode.home))
        #expect(act(.volumeDown, paired: true) == .tvKey(ATVKeyCode.volumeDown))
        #expect(act(.space, paired: true) == .tvKey(ATVKeyCode.dpadCenter))
        #expect(act(.left, casting: true, paired: true) == .tvKey(ATVKeyCode.dpadLeft))
    }

    @Test func heldArrowsAndVolumeRepeatTheRestFiresOnce() {
        #expect(act(.left, isRepeat: true, paired: true) == .tvKey(ATVKeyCode.dpadLeft))
        #expect(act(.volumeUp, isRepeat: true, paired: true) == .tvKey(ATVKeyCode.volumeUp))
        let once: [RemoteKeyMap.Key] = [.ok, .back, .home, .space]
        for key in once { #expect(act(key, isRepeat: true, paired: true) == .swallow) }
    }

    @Test func spacePausesWhileCasting() {
        #expect(act(.space, casting: true, paired: true) == .playPause)
        #expect(act(.space, casting: true) == .playPause)
    }

    /// Each seek is a `catt` process; holding the key must not start one per key repeat.
    @Test func seekingNeverRepeats() {
        #expect(act(.right, shift: true, casting: true, paired: true) == .seek(forward: true))
        #expect(act(.left, shift: true, isRepeat: true, casting: true, paired: true) == .swallow)
        #expect(act(.left, casting: true) == .seek(forward: false))
        #expect(act(.left, isRepeat: true, casting: true) == .swallow)
        #expect(act(.right, isRepeat: true, casting: true) == .swallow)
    }

    /// Port: passed on, so the panel can say "pair first".
    @Test func unpairedKeysAreStillKeys() {
        #expect(act(.up) == .tvKey(ATVKeyCode.dpadUp))
        #expect(act(.up, casting: true) == .tvKey(ATVKeyCode.dpadUp))
    }
}

@Suite struct PortFrontmostAppTests {
    private let own = "com.example.flingport"

    @Test func anotherAppInFrontIsReportedAsIs() {
        let app = FrontmostAppTracker.pick(current: "com.google.Chrome", own: own, lastOther: "com.apple.Safari")
        #expect(app == "com.google.Chrome")
    }

    /// The panel activates Flingport to take the keyboard; the browser behind it still counts.
    @Test func flingportInFrontReportsTheAppBeforeIt() {
        let app = FrontmostAppTracker.pick(current: own, own: own, lastOther: "com.apple.Safari")
        #expect(app == "com.apple.Safari")
        #expect(FrontmostAppTracker.pick(current: own, own: own, lastOther: nil) == nil)
        #expect(FrontmostAppTracker.pick(current: nil, own: own, lastOther: nil) == nil)
    }
}
