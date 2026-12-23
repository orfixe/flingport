// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

private struct Quiet: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "")
    }
}

/// Port: a key, a text or an "off" meant for one TV never reaches the next one, and a held key ends when it is let go.
@MainActor
@Suite(.serialized) struct RemoteHoldTests {
    private let bedroom = DeviceInfo(ip: "192.0.2.31", name: "Bedroom", model: "Demo")
    private let kitchen = DeviceInfo(ip: "192.0.2.32", name: "Kitchen", model: "Demo")

    private func until(_ timeout: TimeInterval = 8, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if cond() { return true }
            try? await Task.sleep(for: .milliseconds(20))
        }
        return cond()
    }

    private func withDefaults<T>(_ body: (UserDefaults) async throws -> T) async rethrows -> T {
        let name = "fling.hold.tests.\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        return try await body(d)
    }

    /// Android TVs whose sessions open after `delay`; both are paired.
    private func paired(delay: TimeInterval = 0) throws -> (AppState, Locked<[(host: String, t: FakeTransport)]>, URL) {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-hold-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data().write(to: dir.appendingPathComponent("atv-identity.p12"))
        try Data().write(to: dir.appendingPathComponent("atv-client-cert.der"))
        let store = ATVCertificateStore(directory: dir)
        for tv in [bedroom, kitchen] { store.recordPairedHost(tv.ip) }
        let made = Locked<[(host: String, t: FakeTransport)]>([])
        let remote = ATVRemoteClient(store: store, transportFactory: { host, _ in
            let t = FakeTransport()
            t.startDelay = delay
            var configure = ProtoWriter()
            configure.message(1) { c in c.varint(1, 0x26F) }
            t.push(configure.data)
            t.push(Data([0x12, 0x00]))
            t.push(Data([0xc2, 0x02, 0x02, 0x08, 0x01]))        // RemoteStart, on
            made.mutate { $0.append((host, t)) }
            return t
        })
        let atv = AndroidTVRemote(store: store, remote: remote, retryWaits: [], refusalMemory: 60)
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()), atv: atv)
        state.deviceMemory = nil
        state.devices = [bedroom, kitchen]
        state.selectedDevice = bedroom
        state.applyTVRemote(paired: true, isOn: nil, currentApp: nil)
        return (state, made, dir)
    }

    private func sent(_ made: Locked<[(host: String, t: FakeTransport)]>, to host: String, _ code: Int32) -> Int {
        let key = ATVRemoteMessage.keyInject(keyCode: code)
        return made.get().filter { $0.host == host }.flatMap { $0.t.sentMessages }.filter { $0 == key }.count
    }

    // MARK: another TV in the middle of a step

    /// "Turn off" asks the TV whether it is on first; another TV chosen meanwhile stays on.
    @Test func anOffForOneTVDoesNotTurnOffTheNext() async throws {
        let (state, made, dir) = try paired(delay: 0.5)
        defer { try? FileManager.default.removeItem(at: dir) }
        defer { made.get().forEach { $0.t.close() } }
        await withDefaults { d in
            let c = RemoteExtrasController(state: state, store: d)
            async let off = c.turnOff()
            #expect(await until { !made.get().isEmpty })
            state.leaveTV()
            state.selectedDevice = kitchen
            state.applyTVRemote(paired: true, isOn: true, currentApp: nil)
            _ = await off
            #expect(sent(made, to: kitchen.ip, ATVKeyCode.power) == 0, "the kitchen's TV was on and stays on")
            #expect(state.powerPresses.allow(kitchen.ip))
        }
    }

    /// The same where ADB is asked first (SLEEP / WAKEUP): its "no" comes after the switch.
    @Test func aOneWayKeyThatADBRefusedIsNotForTheNextTV() async throws {
        let (state, made, dir) = try paired()
        defer { try? FileManager.default.removeItem(at: dir) }
        defer { made.get().forEach { $0.t.close() } }
        try await withDefaults { d in
            let c = RemoteExtrasController(state: state, store: d)
            state.applyTVRemote(paired: false, isOn: nil, currentApp: nil)
            var asked = false
            state.adbKey = { _ in asked = true; try? await Task.sleep(for: .milliseconds(300)); return false }
            async let on = c.turnOn()
            #expect(await until { asked })
            state.selectedDevice = kitchen
            let turned = await on
            #expect(!turned, "nothing was turned on")
            #expect(state.lastError == nil, "the kitchen's TV wasn't woken: \(state.lastError ?? "")")
        }
    }

    /// Text on its way over ADB when another TV is chosen isn't typed there.
    @Test func textThatADBRefusedIsNotTypedOnTheNextTV() async throws {
        let (state, made, dir) = try paired()
        defer { try? FileManager.default.removeItem(at: dir) }
        defer { made.get().forEach { $0.t.close() } }
        state.applyTVRemote(paired: false, isOn: nil, currentApp: nil)
        var asked = false
        state.adbTypeText = { _ in asked = true; try? await Task.sleep(for: .milliseconds(300)); return false }
        async let went = state.sendTVText("secret")
        #expect(await until { asked })
        state.selectedDevice = kitchen
        let told = await went
        #expect(!told)
        #expect(!made.get().contains { $0.host == kitchen.ip }, "nothing went to the kitchen")
    }

    // MARK: typing

    /// Over ADB alone Cyrillic can't be typed: rubbing it out here must not delete what the TV's field had.
    @Test func lettersADBCannotTypeAreNotDeletedFromTheTVsField() async {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        state.selectedDevice = bedroom
        var tv = "abc"
        state.adbTypeText = { text in
            if ADBText.command(text) != nil { tv += text }
            return true                                   // as ADBController.typeText: it said why itself
        }
        state.adbEditKey = { _ in tv = String(tv.dropLast()); return true }
        let typist = state.makeLiveTypist()
        typist.adopt("abc", force: true)
        for text in ["abcп", "abcпр", "abcпр😀", "abc", "abcd"] { typist.update(text) }
        await typist.flush()
        #expect(tv == "abcd" && typist.sent == "abcd")
    }

    // MARK: a key held

    /// A Kodi that takes 0.3 s for each request: the arrow stops soon after it is let go.
    @Test func aHeldArrowOnASlowTVStopsWhenItIsLetGo() async throws {
        let moves = Locked(0)
        let http = try await FakeHTTPServer { req in
            usleep(300_000)
            if req.body.contains("Input.Down") { moves.mutate { $0 += 1 } }
            return (200, #"{"jsonrpc":"2.0","id":1,"result":"OK"}"#)
        }
        defer { http.stop() }
        await withDefaults { d in
            let hub = NetTVHub(defaults: d, vault: nil, webosPorts: (1, 1))
            hub.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
            hub.media.remember(kodiPort: Int(http.port), for: "127.0.0.1")
            hub.remember([NetTV(kind: .kodi, ip: "127.0.0.1", name: "Demo", model: "Kodi")])
            let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
            state.selectedDevice = DeviceInfo(ip: "127.0.0.1", name: "Demo", model: "Kodi")
            state.enableNetTV(hub)
            hub.select(ip: "127.0.0.1", asking: false)
            state.holdTVKey(ATVKeyCode.dpadDown)
            try? await Task.sleep(for: .seconds(3))
            state.releaseTVKey()
            let atRelease = moves.get()
            try? await Task.sleep(for: .seconds(3))
            #expect(atRelease > 0)
            #expect(moves.get() - atRelease <= 1, "\(moves.get() - atRelease) more after it was let go")
            hub.select(ip: nil)
        }
    }

    /// Held while a Samsung's link comes back: a few presses go then, not the whole hold at once.
    @Test func aKeyHeldWhileASamsungIsAwayDoesNotComeAsABurst() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .silent)
        defer { sim.stop() }
        await withDefaults { d in
            let hub = SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens(), tlsPort: 1, plainPort: Int(sim.port)),
                                 defaults: d, discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil })
            hub.remote.connect(SamsungTV(ip: "127.0.0.1", name: "Sim", model: "", mac: ""))
            #expect(await until { !sim.connections.get().isEmpty })
            for _ in 0..<20 { hub.key(ATVKeyCode.volumeUp) }
            for d in [1, 1, 1, 1] { hub.key(TVKey.digit(d)); hub.key(TVKey.digit(2)) }
            for _ in 0..<5 { hub.key(LiveTyping.delKey) }
            sim.allowAll(token: "tok")
            #expect(await until { sim.received.get().filter { $0.contains("KEY_BACKSPACE") }.count == 5 })
            #expect(sim.received.get().filter { $0.contains("KEY_VOLUP") }.count == 3)
            #expect(sim.received.get().filter { $0.contains("KEY_1") || $0.contains("KEY_2") }.count == 8, "different keys all go")
            hub.remote.close()
        }
    }

    /// Volume clicks that wait for a TV that is away are dropped with the first that didn't go:
    /// they must not all come, and blast the room, once it is back.
    @Test func aVolumeClickSaysWhetherItWent() async throws {
        let (state, made, dir) = try paired()
        defer { try? FileManager.default.removeItem(at: dir) }
        state.gotTVVolume(TVVolume(level: 5, max: 20, muted: false))
        #expect(await state.stepMainVolume(1))
        #expect(sent(made, to: bedroom.ip, ATVKeyCode.volumeUp) == 1)
        made.get().forEach { $0.t.close() }
        state.selectedDevice = nil
        #expect(await state.stepMainVolume(1) == false)
        var clicks = VolumeClicks()
        clicks.add(12)
        clicks.drop()
        #expect(clicks.take() == nil)
    }

    // MARK: order, and no TV

    /// Three quick presses while the session opens arrive in the order they were pressed.
    @Test func quickPressesKeepTheirOrder() async throws {
        for _ in 0..<15 {
            let (state, made, dir) = try paired(delay: 0.05)
            defer { try? FileManager.default.removeItem(at: dir) }
            let keys = [TVKey.digit(1), TVKey.digit(2), TVKey.digit(3)]
            let presses = keys.map { k in Task { await state.pressTVKey(k) } }
            for p in presses { _ = await p.value }
            let after = (0..<20).map { k in Task { await state.pressTVKey(TVKey.digit(k % 10)) } }
            for p in after { _ = await p.value }
            let names = Dictionary(uniqueKeysWithValues: (0...9).map { (ATVRemoteMessage.keyInject(keyCode: TVKey.digit($0)), $0) })
            let got = made.get().flatMap { $0.t.sentMessages }.compactMap { names[$0] }
            #expect(got == [1, 2, 3] + (0..<20).map { $0 % 10 })
            made.get().forEach { $0.t.close() }
        }
    }

    @Test func aKeyWithNoTVChosenIsNotToldAsSent() async throws {
        let (state, made, dir) = try paired()
        defer { try? FileManager.default.removeItem(at: dir) }
        state.selectedDevice = nil
        #expect(await state.pressTVKey(ATVKeyCode.dpadUp, confirmed: true) == false)
        #expect(await state.sendTVText("Привет 👋") == false)
        #expect(state.lastError == "No device selected" && made.get().isEmpty)
    }

    /// Cyrillic, emoji and a long text go whole, in one edit.
    @Test func textGoesWhole() async throws {
        let (state, made, dir) = try paired()
        defer { try? FileManager.default.removeItem(at: dir) }
        for text in ["Привет, ёжик", "👨‍👩‍👧 🇺🇦 é", String(repeating: "длинно ", count: 1000)] {
            #expect(await state.sendTVText(text))
            #expect(made.get().last?.t.sentMessages.last?.range(of: Data(text.utf8)) != nil)
        }
        made.get().forEach { $0.t.close() }
    }
}
