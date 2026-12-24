// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: one rule for the volume everywhere (`AppState+MainVolume`): the TV behind the box that
/// FlingPort reaches over the network, in percent, never the box. Requests are caught.
@MainActor
@Suite struct MainVolumeTests {
    private let box = DeviceInfo(ip: "192.0.2.9", name: "Demo Box", model: "")
    private let tvIP = "192.0.2.20"

    /// The Samsung behind the box: its level over UPnP, nil: it doesn't answer.
    @MainActor private final class TV {
        var level: Int?
        var sets: [Int] = []
        init(_ level: Int?) { self.level = level }
        func answer(_ body: String) throws -> String {
            guard let level else { throw URLError(.timedOut) }
            if body.contains("GetVolume") { return "<CurrentVolume>\(level)</CurrentVolume>" }
            if body.contains("GetMute") { return "<CurrentMute>0</CurrentMute>" }
            if let r = body.range(of: "<DesiredVolume>"), let v = Int(body[r.upperBound...].prefix { $0.isNumber }) {
                sets.append(v)
                self.level = v
            }
            return ""
        }
    }

    @MainActor private final class NoKeys: SamsungVolumeKeys {
        var onChange: (() -> Void)?
        func hasToken(_ tokenKey: String, host: String) -> Bool { false }
        func press(_ key: String, host: String, tokenKey: String) async -> Bool { false }
        func pair(host: String, tokenKey: String, name: String) {}
        func asking(_ host: String) -> Bool { false }
    }

    private final class Catt: ProcessRunning, @unchecked Sendable {
        let calls = Locked<[[String]]>([])
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            calls.mutate { $0.append(args) }
            return ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
        }
    }

    private func make(_ tv: TV, paired: Bool = true, catt: Catt = Catt()) throws -> AppState {
        let s = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: catt), browsers: BrowserReader(runner: SilentRunner()))
        s.deviceMemory = nil
        let d = try #require(UserDefaults(suiteName: "MainVolumeTests-\(UUID().uuidString)"))
        d.set(try JSONEncoder().encode([SamsungTV(ip: tvIP, name: "Demo Living Room", model: "QE55Q60", mac: "")]), forKey: SamsungHub.knownKey)
        s.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens()), defaults: d,
                                   discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil }))
        var r = DLNARenderer(name: "Demo Living Room", maker: "Samsung", model: "", avt: "", avtService: "")
        r.rc = "http://192.0.2.20:9197/rc"
        r.rcService = NetTVProto.upnpRC
        let renderer = r
        s.behindBox = BehindBoxVolume(send: { req in try await tv.answer(req.body ?? "") }, findRenderer: { _ in renderer },
                                      webosKeys: { [:] }, samsungKeys: NoKeys(), stepGap: .zero)
        s.devices = [box]
        s.selectedDevice = box
        s.cecAnswers = { _ in true }
        s.volumeWait = .seconds(3)
        s.applyTVRemote(paired: paired, isOn: true, currentApp: nil)
        return s
    }

    private var cec: CECVolume {
        var c = CECVolume(forwarding: false)
        c.tv = true
        c.tvName = "TV"
        c.tvVendor = 0x0000F0
        return c
    }

    private let top = TVVolume(level: 15, max: 15, muted: false)

    private func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    // MARK: - shown

    @Test func aTVFoundButNotReadYetIsDotsThenItsLevel() async throws {
        let s = try make(TV(22))
        s.gotTVVolume(top)
        s.gotCECVolume(host: box.ip, cec)
        #expect(s.audioChain.waiting && s.mainVolume == .waiting, "neither keys nor the box's 100 %")
        #expect(s.audioChain.main?.host == tvIP)
        #expect(await until { s.mainVolume == .level(22) }, "read without the panel's block on screen")
    }

    @Test func aTVThatDoesNotAnswerGetsKeysAndItsLevelWhenItDoes() async throws {
        let tv = TV(nil)
        let s = try make(tv)
        s.gotTVVolume(top)
        s.gotCECVolume(host: box.ip, cec)
        #expect(await until { s.mainVolume == .keys })
        #expect(s.audioChain.main?.host == tvIP && !s.audioChain.waiting)
        tv.level = 30
        let c = try #require(s.behindBoxFound.tv)
        await s.behindBox.refresh(c, force: true)
        #expect(s.mainVolume == .level(30))
        tv.level = nil                                   // one lost answer keeps the last level, two don't
        await s.behindBox.refresh(c, force: true)
        #expect(s.mainVolume == .level(30))
        await s.behindBox.refresh(c, force: true)
        #expect(s.mainVolume == .keys)
    }

    @Test func aReadThatHangsIsDotsOnlyForAWhile() async throws {
        let s = try make(TV(22))
        // it hangs until the test lets it go: the dots end before it, however slow the Mac is
        let hangs = Locked(true)
        defer { hangs.mutate { $0 = false } }
        s.behindBox = BehindBoxVolume(send: { _ in "" }, findRenderer: { _ in
            while hangs.get() { try? await Task.sleep(for: .milliseconds(20)) }
            return nil
        },
                                      webosKeys: { [:] }, samsungKeys: NoKeys())
        #expect(s.behindBox.answerWait == .seconds(6), "the program's own limit")
        s.behindBox.answerWait = .milliseconds(100)
        s.gotTVVolume(top)
        s.gotCECVolume(host: box.ip, cec)
        #expect(s.mainVolume == .waiting)
        #expect(await until { s.mainVolume == .keys })
    }

    @Test func aRokuSaysNoLevelSoItsKeysAreThereAtOnce() {
        let v = BehindBoxVolume(send: { _ in "" }, findRenderer: { _ in nil }, webosKeys: { [:] }, samsungKeys: NoKeys())
        #expect(!v.unread(BehindBox.Candidate(host: "192.0.2.32", name: "Demo Roku", way: .roku)))
        #expect(v.unread(BehindBox.Candidate(host: "192.0.2.31", name: "Demo Philips", way: .philips)))
    }

    // MARK: - set

    @Test func aLevelAskedBeforeItIsKnownWhoseWaitsAndGoesToTheTV() async throws {
        let tv = TV(22), catt = Catt()
        let s = try make(tv, catt: catt)
        s.gotTVVolume(top)
        #expect(s.mainVolume == .waiting)
        let older = Task { await s.setMainVolume(60) }
        let newer = Task { await s.setMainVolume(35) }
        try await Task.sleep(for: .milliseconds(150))
        #expect(s.tvVolumeTarget == nil, "the box isn't walked")
        s.gotCECVolume(host: box.ip, cec)
        let first = await older.value, second = await newer.value
        #expect(!first && second)
        #expect(await until { tv.sets.last == 35 })
        #expect(!tv.sets.contains(60) && s.tvVolumeTarget == nil)
        #expect(!catt.calls.get().contains { $0.contains("volume") })
    }

    @Test func withoutTheRemoteItIsStillTheTVNotTheCastVolume() async throws {
        let tv = TV(22), catt = Catt()
        let s = try make(tv, paired: false, catt: catt)
        s.waitForLevel()
        #expect(s.mainVolume == .waiting)
        s.gotCECVolume(host: box.ip, cec)
        #expect(await until { s.mainVolume == .level(22) })
        #expect(!s.mainIsCast)
        #expect(await s.setMainVolume(40))
        #expect(await until { tv.sets.last == 40 })
        await s.flushVolume()
        #expect(!catt.calls.get().contains { $0.contains("volume") })
    }

    @Test func aDeviceAloneKeepsItsOwnAndTheCastVolume() async throws {
        let catt = Catt()
        let s = try make(TV(nil), paired: false, catt: catt)
        s.cecAnswers = { _ in false }
        #expect(s.mainIsCast)
        #expect(await s.setMainVolume(40))
        #expect(s.mainVolume == .level(40))
        await s.flushVolume()
        #expect(catt.calls.get().contains { $0.contains("volume") && $0.contains("40") })
        s.applyTVRemote(paired: true, isOn: true, currentApp: nil)
        s.gotTVVolume(TVVolume(level: 9, max: 15, muted: false))
        #expect(!s.mainIsCast && s.mainVolume == .level(60), "15 steps, in percent")
        #expect(await s.setMainVolume(20))
        #expect(s.tvVolumeTarget == 3)
        s.cancelTVVolumeWalk()
    }

    @Test func volumeKeysGoToTheTVInSmallSteps() async throws {
        let tv = TV(22)
        let s = try make(tv, paired: false)
        s.gotCECVolume(host: box.ip, cec)
        #expect(await until { s.mainVolume == .level(22) })
        await s.pressTVKeyUnpaired(ATVKeyCode.volumeUp)
        #expect(s.mainVolume == .level(24) && s.lastError == nil)
        await s.stepMainVolume(-1)
        await s.stepMainVolume(-1)
        #expect(s.mainVolume == .level(20))
        #expect(await until { tv.sets.last == 20 })
    }

    /// A TV behind the box that counts its volume to 20: each key moves it by one of its own steps.
    @Test func aShortScaleBehindTheBoxMovesByOneOfItsSteps() async throws {
        let s = try make(TV(nil), paired: false)
        var r = DLNARenderer(name: "Demo Living Room", maker: "Samsung", model: "", avt: "", avtService: "")
        r.rc = "http://192.0.2.20:9197/rc"; r.rcService = NetTVProto.upnpRC; r.volumeMax = 20
        let renderer = r
        let raw = Locked(10)
        s.behindBox = BehindBoxVolume(send: { req in
            let body = req.body ?? ""
            if let at = body.range(of: "<DesiredVolume>"), let v = Int(body[at.upperBound...].prefix { $0.isNumber }) { raw.mutate { $0 = v } }
            return "<CurrentVolume>\(raw.get())</CurrentVolume><CurrentMute>0</CurrentMute>"
        }, findRenderer: { _ in renderer }, webosKeys: { [:] }, samsungKeys: NoKeys(), stepGap: .zero)
        s.gotCECVolume(host: box.ip, cec)
        #expect(await until { s.mainVolume == .level(50) })
        let c = try #require(s.behindBoxFound.tv)
        #expect(s.behindBox.step(c) == 5)
        await s.pressTVKeyUnpaired(ATVKeyCode.volumeUp)
        #expect(await until { raw.get() == 11 }, "one step up, not a press that rounds to nothing")
        #expect(await until { s.mainVolume == .level(55) })
        await s.pressTVKeyUnpaired(ATVKeyCode.volumeDown)
        await s.pressTVKeyUnpaired(ATVKeyCode.volumeDown)
        #expect(await until { raw.get() == 9 })
        await s.behindBox.key(c, ATVKeyCode.volumeUp)
        #expect(await until { raw.get() == 10 })
    }

    /// The Samsung itself is chosen, no box: its level is shown and set in percent.
    @Test func aChosenSamsungShowsAndTakesItsLevel() async throws {
        let tv = TV(30)
        let s = try make(tv)
        s.selectedDevice = DeviceInfo(ip: tvIP, name: "Demo Living Room", model: "")
        #expect(s.mainVolume == .waiting && !s.mainIsBehindBox && !s.mainIsCast)
        s.readMainVolume()
        #expect(await until { s.mainVolume == .level(30) })
        #expect(s.takesVolumeLevel && s.mainMuted == false)
        #expect(await s.setMainVolume(12))
        #expect(await until { tv.sets.last == 12 })
        #expect(s.mainVolume == .level(12))
        tv.level = 13                                    // a key of its own remote
        s.samsungVolumeKeySent()
        #expect(await until { s.mainVolume == .level(13) })
    }

    /// Many Samsungs refuse SetVolume: the level goes by the keys of the remote that is open.
    @Test func aChosenSamsungThatRefusesALevelIsWalkedByItsOpenRemote() async throws {
        let s = try make(TV(30))
        let tv = try #require(s.samsung?.known.first)
        var r = DLNARenderer(name: "TV", maker: "Samsung", model: "", avt: "", avtService: "")
        r.rc = "http://192.0.2.20:9197/rc"; r.rcService = NetTVProto.upnpRC
        let renderer = r
        final class Keys: SamsungVolumeKeys {
            var onChange: (() -> Void)?
            func hasToken(_ tokenKey: String, host: String) -> Bool { true }
            func press(_ key: String, host: String, tokenKey: String) async -> Bool { Issue.record("a second connection"); return false }
            func pair(host: String, tokenKey: String, name: String) {}
            func asking(_ host: String) -> Bool { false }
        }
        let level = Locked(30)
        s.behindBox = BehindBoxVolume(send: { req in
            if req.body?.contains("SetVolume") == true { throw NetTVNet.Refused(status: 500) }
            return "<CurrentVolume>\(level.get())</CurrentVolume><CurrentMute>0</CurrentMute>"
        }, findRenderer: { _ in renderer }, webosKeys: { [:] }, samsungKeys: Keys(), stepGap: .zero)
        s.behindBox.openRemote = { _, key in level.mutate { $0 += key == "KEY_VOLUP" ? 1 : -1 }; return true }
        s.selectedDevice = tv.device
        s.readMainVolume()
        #expect(await until { s.mainVolume == .level(30) })
        #expect(await s.setMainVolume(26))
        #expect(await until { level.get() == 26 })
    }

    // MARK: - scenes and widgets

    @Test func aSceneSetsTheTVNotTheBox() async throws {
        let tv = TV(22)
        let s = try make(tv)
        let name = "fling-tests-\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        s.gotTVVolume(top)
        s.gotCECVolume(host: box.ip, cec)
        let c = RemoteExtrasController(state: s, store: d)
        c.run(TVScene(name: "Evening", steps: [.volume(percent: 15)]))
        #expect(await until { c.runningScene == nil })
        #expect(await until { tv.sets.last == 15 })
        #expect(s.tvVolumeTarget == nil && s.lastError == nil)
    }

    @Test func aWidgetShowsAndSetsTheTV() async throws {
        let tv = TV(22)
        let s = try make(tv, paired: false)
        let w = AppStateWidgetTV(state: s, look: { WidgetLook() }, cast: { _ in })
        s.waitForLevel()
        #expect(w.widgetState().volume == nil, "not known yet")
        s.gotCECVolume(host: box.ip, cec)
        #expect(await until { w.widgetState().volume == 22 })
        try await w.widgetVolume(50)
        #expect(await until { tv.sets.last == 50 })
        try await w.widgetKey(ATVKeyCode.volumeDown)
        #expect(w.widgetState().volume == 48)
        await #expect(throws: (any Error).self) { try await w.widgetKey(ATVKeyCode.home) }
    }
}
