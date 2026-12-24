// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: the volume never goes up by itself, by an old number, on another scale or on another TV.
@MainActor
@Suite struct VolumeSafetyTests {
    private let a = DeviceInfo(ip: "192.0.2.1", name: "Demo TV", model: "")
    private let b = DeviceInfo(ip: "192.0.2.2", name: "Demo TV", model: "")

    private func state() -> AppState {
        let s = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()))
        s.deviceMemory = nil
        s.devices = [a, b]
        s.selectedDevice = a
        s.applyTVRemote(paired: true, isOn: true, currentApp: nil)
        return s
    }

    private func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    // MARK: - the device's own scale

    /// PC: 60 of 100 and 21 of 25 went out as 15.
    @Test func aLevelGoesOutOnTheScaleTheTVSaid() async {
        for (max, percent, want) in [(100, 60, 60), (25, 84, 21), (15, 60, 9), (100, 0, 0), (25, 100, 25)] {
            let s = state()
            s.gotTVVolume(TVVolume(level: 1, max: max, muted: false))
            #expect(await s.setMainVolume(percent))
            #expect(s.tvVolumeTarget == want)
            s.cancelTVVolumeWalk()
        }
    }

    @Test func aSliderOfAnOlderScaleSetsNothing() {
        let s = state()
        s.gotTVVolume(TVVolume(level: 3, max: 15, muted: false))
        let old = AudioChain.Hop(kind: .itself, name: "Demo TV", via: .device, level: 30, max: 100)
        s.setVolume(of: old, to: 60)
        #expect(s.tvVolumeTarget == nil, "60 of 100 is not 15 of 15")
    }

    /// Beside a walk whose TV ignores the keys (three tries, then it gives up): the one with another
    /// scale is over first, on a busy Mac too, as it tries none.
    @Test func aWalkEndsWhenTheScaleChanges() async {
        let tries = state(), changed = state(), before = TVVolume(level: 30, max: 100, muted: false)
        for s in [tries, changed] { s.gotTVVolume(before); s.setTVVolume(10) }
        changed.gotTVVolume(TVVolume(level: 15, max: 15, muted: false))
        await changed.flushTVVolume()
        #expect(changed.tvVolumeTarget == nil && tries.tvVolumeTarget == 10)
        await tries.flushTVVolume()
    }

    // MARK: - behind the box

    /// A TV behind the box over UPnP; `level` nil: it doesn't answer, `refuses`: SetVolume fails.
    private final class TV: @unchecked Sendable {
        let level: Locked<Int?>
        let sets = Locked<[Int]>([])
        let refuses = Locked(false)
        init(_ l: Int?) { level = Locked(l) }
        func answer(_ body: String) throws -> String {
            guard let l = level.get() else { throw URLError(.timedOut) }
            if let r = body.range(of: "<DesiredVolume>"), let v = Int(body[r.upperBound...].prefix { $0.isNumber }) {
                if refuses.get() { throw URLError(.timedOut) }
                sets.mutate { $0.append(v) }
                level.mutate { $0 = v }
            }
            return "<CurrentVolume>\(l)</CurrentVolume><CurrentMute>0</CurrentMute>"
        }
    }

    private func behind(_ tv: TV) async throws -> (AppState, BehindBox.Candidate) {
        let s = state()
        let d = try #require(UserDefaults(suiteName: "VolumeSafetyTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([NetTV(kind: .viera, ip: "192.0.2.20", name: "Demo Room", model: "")]), forKey: NetTVHub.knownKey)
        s.enableNetTV(NetTVHub(defaults: d, vault: nil))
        s.behindBox = BehindBoxVolume(send: { req in try tv.answer(req.body ?? "") }, findRenderer: { _ in nil },
                                      webosKeys: { [:] }, stepGap: .zero)
        var cec = CECVolume(forwarding: false)
        cec.tv = true
        cec.tvVendor = 0x008045
        s.gotTVVolume(TVVolume(level: 9, max: 15, muted: false))
        s.gotCECVolume(host: a.ip, cec)
        #expect(await until { s.mainVolume != .waiting })
        return (s, try #require(s.behindBoxFound.tv))
    }

    /// The TV's own remote turned it down an hour ago: "quieter" must not go to 38.
    @Test func aStepStartsFromTheLevelTheTVHasNow() async throws {
        let tv = TV(40)
        let (s, _) = try await behind(tv)
        tv.level.mutate { $0 = 10 }
        s.behindBox.levelsAreOld()
        await s.stepMainVolume(-1)
        #expect(await until { !tv.sets.get().isEmpty })
        #expect(tv.sets.get().allSatisfy { $0 < 10 })
    }

    @Test func threeQuickStepsAreThree() async throws {
        let tv = TV(20)
        let (s, _) = try await behind(tv)
        s.behindBox.levelsAreOld()
        async let x = s.stepMainVolume(1), y = s.stepMainVolume(1), z = s.stepMainVolume(1)
        _ = await (x, y, z)
        #expect(await until { tv.sets.get().last == 26 })
    }

    @Test func anUnknownLevelIsNotSetAndSaysSo() async throws {
        let tv = TV(nil)
        let (s, _) = try await behind(tv)
        #expect(s.mainVolume == .keys)
        #expect(await s.setMainVolume(60) == false)
        #expect(await s.stepMainVolume(1) == false)
        #expect(tv.sets.get().isEmpty)
    }

    @Test func aLevelTheTVDidNotTakeIsNotShown() async throws {
        let tv = TV(20)
        let (s, c) = try await behind(tv)
        tv.level.mutate { $0 = nil }
        s.behindBox.set(c, 70)
        #expect(await until { s.mainVolume == .level(20) || s.mainVolume == .keys }, "the wish isn't the TV's level")
    }

    // MARK: - another TV meanwhile

    /// A slow rise on one TV and another chosen: both of one name and one scale.
    @Test func aSliderTakenOnOneTVNeverMovesTheNext() async {
        let s = state()
        s.gotTVVolume(TVVolume(level: 3, max: 15, muted: false))
        let hop = s.audioChain.main!, route = s.volumeRoute(hop)
        await s.select(device: b)
        s.gotTVVolume(TVVolume(level: 3, max: 15, muted: false))
        s.setVolume(of: hop, to: 12, route: route)
        #expect(s.tvVolumeTarget == nil)
        #expect(await s.setMainVolume(80, for: a.ip) == false)
        #expect(s.tvVolumeTarget == nil)
        await s.select(device: a)                         // back: the same way again
        s.gotTVVolume(TVVolume(level: 3, max: 15, muted: false))
        s.setVolume(of: hop, to: 12, route: route)
        #expect(s.tvVolumeTarget == 12)
        s.cancelTVVolumeWalk()
    }

    @Test func aWalkEndsWhenTheSoundGoesToAnotherOutput() async {
        let s = state(), top = TVVolume(level: 15, max: 15, muted: false)
        var cec = CECVolume(forwarding: nil)
        cec.output = AudioOutput(port: .hdmi, device: "hdmi")
        s.gotCECVolume(host: a.ip, cec)
        // keys that go out while the level stays at the top take the slider away (FixedVolume): the
        // slider still there says that no key went
        s.gotTVVolume(top)
        s.setTVVolume(6)
        cec.output = AudioOutput(port: .hdmiARC, device: "hdmi_arc")
        s.gotCECVolume(host: a.ip, cec)
        await s.flushTVVolume()
        #expect(s.tvVolumeTarget == nil && s.tvVolume == top)
    }

    /// Roku has only keys: "set" isn't a success.
    @Test func aTVWithKeysAloneSaysTheLevelWasNotSet() async throws {
        let s = state()
        let d = try #require(UserDefaults(suiteName: "VolumeSafetyTests-\(UUID().uuidString)"))
        let tv = NetTV(kind: .roku, ip: "192.0.2.30", name: "Demo Roku", model: "")
        d.set(try JSONEncoder().encode([tv]), forKey: NetTVHub.knownKey)
        s.enableNetTV(NetTVHub(defaults: d, vault: nil))
        s.selectedDevice = DeviceInfo(ip: tv.ip, name: tv.name, model: "")
        #expect(s.isNetTVSelected && !s.takesVolumeLevel)
        #expect(await s.setMainVolume(60) == false)
    }

    // MARK: - a hand on the slider

    /// The TV stood at 40, its own remote made it 10: a drag to 35 is "quieter", so nothing above 10 goes out.
    @Test func aDragStartsFromTheLevelTheTVHasNow() async throws {
        let tv = TV(40)
        let (s, _) = try await behind(tv)
        let hop = try #require(s.audioChain.main), drag = VolumeDrag()
        tv.level.mutate { $0 = 10 }
        s.behindBox.levelsAreOld()
        var done = false
        func to(_ v: Int) { drag.go(to: v, shown: 40, max: hop.max, read: { await s.freshLevel(of: hop) }) { s.setVolume(of: hop, to: $0) } }
        to(35)
        drag.end { done = true }
        #expect(await until { done })
        #expect(s.behindBox.levels["192.0.2.20"]?.level == 10 && tv.sets.get().allSatisfy { $0 <= 10 })
        done = false
        to(6)
        drag.end { done = true }
        #expect(await until { done && tv.sets.get().last == 6 })
    }

    @Test func aTVThatDoesNotSayItsLevelGetsNothing() async throws {
        let tv = TV(40)
        let (s, _) = try await behind(tv)
        let hop = try #require(s.audioChain.main), drag = VolumeDrag()
        tv.level.mutate { $0 = nil }
        s.behindBox.levelsAreOld()
        var done = false, sent: [Int] = []
        drag.go(to: 20, shown: 40, max: 100, read: { await s.freshLevel(of: hop) }) { sent.append($0) }
        drag.end { done = true }
        #expect(await until { done })
        #expect(sent.isEmpty)
    }

    @Test func aDragGoesUpInSmallStepsAndDownAtOnce() async {
        let drag = VolumeDrag()
        var sent: [Int] = [], reads = 0, done = false
        func to(_ v: Int) { drag.go(to: v, shown: 20, max: 100, read: { reads += 1; return 20 }) { sent.append($0) } }
        to(32)
        #expect(sent.isEmpty, "nothing before the answer")
        #expect(await until { sent.last == 32 })
        #expect(sent == [24, 28, 32])
        to(15); to(18)
        drag.end { done = true }
        #expect(await until { done })
        #expect(Array(sent.dropFirst(3)) == [15, 18] && reads == 1, "one drag, one question")
    }

    /// The next TV isn't held up by the one before, which never answered, nor gets its level.
    @Test func aDragBelongsToOneTV() async {
        let drag = VolumeDrag()
        var sent: [String] = [], done = false
        drag.go(to: 60, of: "A", shown: 50, max: 100, read: { try? await Task.sleep(for: .milliseconds(150)); return nil }) { sent.append("A \($0)") }
        drag.go(to: 10, of: "B", shown: 30, max: 100, read: { 30 }) { sent.append("B \($0)") }
        drag.end { done = true }
        #expect(await until { done })
        try? await Task.sleep(for: .milliseconds(250))
        #expect(sent == ["B 10"])
    }

    @Test func quieterIsNeverLouder() {
        #expect(VolumeDrag.safe(35, shown: 40, real: 10) == 10)
        #expect(VolumeDrag.safe(5, shown: 40, real: 10) == 5)
        #expect(VolumeDrag.safe(45, shown: 40, real: 10) == 45, "louder was asked for: in steps from 10")
        #expect(VolumeDrag.safe(35, shown: 40, real: 60) == 35)
        for shown in stride(from: 0, through: 100, by: 10) { for real in stride(from: 0, through: 100, by: 10) { for w in 0..<shown {
            #expect(VolumeDrag.safe(w, shown: shown, real: real) <= real)
        } } }
    }

    // MARK: - "muted" is said, not guessed

    @Test func aTVThatDoesNotSayWhetherItIsMutedIsNotCalledLoud() {
        let s = state()
        s.gotTVVolume(TVVolume(level: 20, max: 100, muted: false, muteSaid: false))
        #expect(s.mainVolume == .level(20) && s.mainMuted == nil)
        s.gotTVVolume(TVVolume(level: 20, max: 100, muted: false))
        #expect(s.mainMuted == false)
        #expect(TVVolume(level: 1, max: 9, muted: true).toldMuted == true)
    }

    // MARK: - one slider for one sound

    @Test func aSetPlayingThroughASoundbarHasNoSecondSlider() {
        var f = AudioChain.Facts()
        f.selfIsTV = true; f.selfLevel = 30; f.selfMax = 100
        f.receiver = true; f.receiverActive = true
        #expect(AudioChain.decide(f).hops.map(\.kind) == [.receiver], "its keys go to the soundbar: its own level isn't heard")
    }

    @Test func aSpeakersLevelReadOverADBAloneIsNoSlider() {
        let s = state()
        var cec = CECVolume(forwarding: false)
        var o = AudioOutput(port: .bluetooth, device: "bt_a2dp", name: "Demo Speaker")
        o.level = 8; o.max = 15
        cec.output = o
        s.gotCECVolume(host: a.ip, cec)
        #expect(s.mainVolume == .keys && !s.takesVolumeLevel, "only the remote can set it")
        s.gotTVVolume(TVVolume(level: 6, max: 15, muted: false))
        #expect(s.mainVolume == .level(40))
    }
}
