// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: no false 100 % (a box's own top) or 50 % (the Cast slider's start) before the TV answers.
@MainActor
@Suite struct VolumeWaitTests {
    private let box = DeviceInfo(ip: "192.0.2.9", name: "Demo Box", model: "")
    private let top = TVVolume(level: 15, max: 15, muted: false)

    private func make(asks: Bool = true, wait: Duration = .seconds(30)) -> AppState {
        let runner = SilentRunner()
        let s = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner), browsers: BrowserReader(runner: runner))
        s.deviceMemory = nil
        s.devices = [box]
        s.selectedDevice = box
        s.cecAnswers = { _ in asks }
        s.volumeWait = wait
        return s
    }

    private var onATV: CECVolume {
        var c = CECVolume(forwarding: true)
        c.tv = true
        c.tvVendor = 0x00E091
        return c
    }

    private var aTVItself: CECVolume {
        var c = CECVolume(forwarding: false)
        c.selfIsTV = true
        return c
    }

    private func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<150 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    // MARK: - the remote's slider

    @Test func aBoxAtItsTopShowsNoNumberUntilItSaysWhatIsBehindIt() {
        let s = make()
        s.gotTVVolume(top)
        #expect(s.audioChain.waiting && s.audioChain.main?.known == false, "no 100 %")
        s.gotCECVolume(host: box.ip, onATV)
        #expect(!s.audioChain.waiting)
        #expect(s.audioChain.main?.kind == .tv)
    }

    @Test func aTVsOwn100PercentIsShown() {
        let s = make()
        s.gotTVVolume(TVVolume(level: 100, max: 100, muted: false))
        #expect(s.audioChain.waiting)
        s.gotCECVolume(host: box.ip, aTVItself)
        #expect(!s.audioChain.waiting && s.audioChain.main?.percent == 100)
    }

    @Test func withNobodyToAskTheLevelIsShownAtOnce() {
        let s = make(asks: false)
        s.gotTVVolume(top)
        #expect(!s.audioChain.waiting && s.audioChain.main?.percent == 100)
    }

    @Test func aFailedQuestionOrTheLimitEndsTheWait() async {
        let s = make()
        s.gotTVVolume(top)
        s.gotCECVolume(host: "192.0.2.8", nil)
        #expect(s.audioChain.waiting, "another box's silence")
        s.gotCECVolume(host: box.ip, nil)
        #expect(!s.audioChain.waiting && s.audioChain.main?.percent == 100)

        let t = make(wait: .milliseconds(50))
        t.gotTVVolume(top)
        #expect(t.audioChain.waiting)
        #expect(await until { !t.audioChain.waiting })
        t.panelIsOpen = true
        #expect(t.audioChain.waiting, "a wait that ran out with the panel closed starts again")
    }

    @Test func whatTheBoxSaidStaysOverALostReadAndAnotherTV() async {
        let s = make()
        s.gotTVVolume(top)
        s.gotCECVolume(host: box.ip, onATV)
        s.gotCECVolume(host: box.ip, nil)
        #expect(s.audioChain.main?.kind == .tv, "one lost read doesn't bring the box's 100 % back")
        await s.select(device: DeviceInfo(ip: "192.0.2.8", name: "Other", model: ""))
        #expect(s.cecVolume == nil)
        await s.select(device: box)
        s.gotTVVolume(top)
        #expect(!s.audioChain.waiting && s.audioChain.main?.kind == .tv, "known: no \"…\"")
    }

    // MARK: - the Cast slider

    @Test func theCastSliderWaitsForTheFirstStatusOnly() {
        let s = make()
        #expect(!s.castVolumeKnown)
        s.panelIsOpen = true
        #expect(s.castVolumeWaiting, "not the 50 it starts with")
        let status = CastStatus(title: nil, elapsed: nil, duration: nil, volume: 30, muted: false)
        s.apply(tab: nil, status: status)
        s.castAnswered(status)
        #expect(!s.castVolumeWaiting && s.castVolumeKnown && s.volume == 30)
        s.panelIsOpen = false
        s.panelIsOpen = true
        #expect(!s.castVolumeWaiting && s.volume == 30, "the last level, at once")
    }

    @Test func aFailedStatusEndsItAndEachTVKeepsItsOwnLevel() {
        let s = make()
        s.waitForCastVolume()
        s.castAnswered(nil)
        #expect(!s.castVolumeWaiting && !s.castVolumeKnown)
        s.setVolume(70)
        #expect(s.castVolumeKnown)
        s.selectedDevice = DeviceInfo(ip: "192.0.2.8", name: "Other", model: "")
        s.waitForCastVolume()
        #expect(s.castVolumeWaiting && !s.castVolumeKnown, "not the other TV's 70")
    }

    // MARK: - who is asked

    @Test func onlyABoxThatWorkedOverADBIsWaitedFor() async {
        let r = ADBScriptRunner()
        r.on(["dumpsys media_session"], stdout: "")
        r.on(["cmd hdmi_control"], stdout: "", exit: 1)
        let store = MemoryADBPortStore()
        let c = ADBController(locate: { "adb" },
                              makeClient: { ADBClient(executable: $0, runner: r, store: store, probe: { _, _ in true }) })
        c.use(ip: "192.0.2.7")
        #expect(!c.asksCEC("192.0.2.7"), "ADB was never on")
        store.ports[box.ip] = 5555
        var silent = 0
        c.onCECVolume = { _, cec in if cec == nil { silent += 1 } }
        c.use(ip: box.ip)
        #expect(c.asksCEC(box.ip) && !c.asksCEC("192.0.2.7"))
        await c.settle()
        #expect(silent == 1)
        #expect(!c.asksCEC(box.ip), "it didn't say: no \"…\" for it each time the panel opens")
    }
}
