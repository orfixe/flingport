// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// The one clock of the app's polls, on a clock moved by hand.
@MainActor @Suite struct BeatTests {
    private final class Hand { var t: TimeInterval = 1000 }

    /// From waking to waking for `seconds`; how many there were.
    private func pass(_ seconds: TimeInterval, _ beat: Beat, _ hand: Hand) -> Int {
        let end = hand.t + seconds
        var wakings = 0
        while let next = beat.next, next <= end { hand.t = max(next, hand.t); beat.fire(); wakings += 1 }
        hand.t = end
        return wakings
    }

    @Test func nothingWantedNoTimer() {
        let hand = Hand(), beat = Beat(now: { hand.t })
        #expect(beat.next == nil)
        var on = false, ran = 0
        beat.add("a", every: { on ? 30 : nil }) { ran += 1 }
        #expect(beat.next == nil)
        on = true; beat.look()
        #expect(beat.next == 1030)
        hand.t += 10; beat.look()
        #expect(beat.next == 1030, "looked at again, not put off")
        #expect(pass(110, beat, hand) == 4 && ran == 4)
        on = false; beat.look()
        #expect(beat.next == nil && pass(1000, beat, hand) == 0 && ran == 4)
        on = true; beat.look()
        #expect(beat.next == hand.t + 30, "wanted anew: a whole pace from now")
        beat.remove("a")
        #expect(beat.next == nil)
    }

    @Test func aFasterPaceComesAtOnce() {
        let hand = Hand(), beat = Beat(now: { hand.t })
        var open = false, ran = 0
        beat.add("tv", every: { open ? 2 : 26 }) { ran += 1 }
        hand.t += 20
        open = true; beat.look()
        #expect(pass(0.02, beat, hand) == 1 && ran == 1, "overdue at the new pace")
        #expect(pass(10, beat, hand) == 5)
    }

    /// The tray at rest: the 26 s look at the TV and ADB's, not 78 wakings a minute.
    @Test func atRestTheTVIsStillLookedAtEvery26Seconds() {
        let hand = Hand(), beat = Beat(now: { hand.t })
        var looks: [TimeInterval] = [], status = 0, adb = 0
        beat.add("online", every: { Pace.online(panelOpen: false) }) { looks.append(hand.t) }
        beat.add("status", every: { Pace.status(panelOpen: false, casting: false, queue: true) }) { status += 1 }
        beat.add("adb", every: { Pace.adb(works: true, panelOpen: false, live: false) }) { adb += 1 }
        let wakings = pass(600, beat, hand)
        #expect(looks.count == 23 && adb >= 9 && status == 0)
        #expect(zip(looks, looks.dropFirst()).allSatisfy { $1 - $0 <= 26.01 })
        #expect(wakings <= 33)
    }

    @Test func castingIsFollowedWithThePanelClosed() {
        #expect(Pace.status(panelOpen: true, casting: false, queue: false) == 2)
        #expect(Pace.status(panelOpen: false, casting: true, queue: false) == 10)
        #expect(Pace.status(panelOpen: false, casting: true, queue: true) == 2, "the next video of a queue starts at once")
        #expect(Pace.status(panelOpen: false, casting: false, queue: true) == nil)
        #expect(Pace.outside(panelOpen: false, casting: false, awaited: true) == 3)
        #expect(Pace.outside(panelOpen: false, casting: true, awaited: true) == nil, "asked once, not twice")
        #expect(Pace.outside(panelOpen: true, casting: false, awaited: true) == nil)
        #expect(Pace.online(panelOpen: true) == nil && Pace.online(panelOpen: false) == 26)
        #expect(Pace.adb(works: false, panelOpen: true, live: true) == nil)
        #expect(Pace.adb(works: true, panelOpen: true, live: true) == 3 && Pace.adb(works: true, panelOpen: false, live: true) == 10)
    }

    @Test func jobsDueTogetherShareAWaking() {
        let hand = Hand(), beat = Beat(now: { hand.t })
        var a = 0, b = 0
        beat.add("a", every: { 30 }) { a += 1 }
        hand.t += 2
        beat.add("b", every: { 30 }) { b += 1 }
        #expect(pass(300, beat, hand) == 10 && a == 10 && b >= 9)
    }

    /// A job that changes paces while it runs, and one that takes itself away.
    @Test func aJobMayChangeTheOthers() {
        let hand = Hand(), beat = Beat(now: { hand.t })
        var n = 0
        beat.add("once", every: { 5 }) { n += 1; beat.remove("once"); beat.look() }
        #expect(pass(60, beat, hand) == 1 && n == 1 && beat.next == nil)
    }

    @Test func theRealTimerFires() async {
        let beat = Beat()
        var n = 0
        beat.add("quick", every: { 0.05 }) { n += 1 }
        let end = Date(timeIntervalSinceNow: 5)
        while n < 3, Date() < end { try? await Task.sleep(for: .milliseconds(20)) }
        #expect(n >= 3)
        beat.remove("quick")
    }

    private final class Catt: ProcessRunning, @unchecked Sendable {
        let asked = Locked(0)
        let playing = Locked(true)
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            guard args.contains("status") else { return ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false) }
            asked.mutate { $0 += 1 }
            let out = playing.get() ? "Title: Demo\nTime: 00:01:00 / 02:30:00 (1%)\nState: PLAYING\nVolume: 40\nVolume muted: False\n" : "Volume: 40\nVolume muted: False\n"
            return ProcessResult(exitCode: 0, stdout: out, stderr: "", timedOut: false)
        }
    }

    /// The open panel's poll starts `catt` less often; what was asked for by hand, and what follows a command, is read at once.
    @Test func thePollAsksTheTVWhatPlaysLessOften() async {
        let catt = Catt()
        let state = AppState(catt: CattClient(executable: "/nowhere/catt", runner: catt), browsers: BrowserReader(runner: SilentRunner()))
        state.reach = { _, _ in true }
        state.devices = [DeviceInfo(ip: "192.0.2.73", name: "A", model: "")]
        state.selectedDevice = state.devices[0]
        await state.refresh()
        #expect(catt.asked.get() == 1 && state.panel == .casting)
        await state.refresh(poll: true)
        #expect(catt.asked.get() == 1)
        #expect(state.panel == .casting && state.status.title == "Demo", "what it said last stays")
        await state.refresh()
        #expect(catt.asked.get() == 2, "by hand: at once")
        await state.togglePlayPause()
        catt.playing.mutate { $0 = false }
        await state.refresh(poll: true)
        #expect(catt.asked.get() == 3 && state.panel != .casting, "after a command: at once")
    }
}
