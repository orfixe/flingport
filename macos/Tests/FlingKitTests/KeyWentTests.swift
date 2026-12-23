// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// Port: "sent" for a mini app and a desktop remote means that the TV has it (AppState.pressTVKey(confirmed:)).
/// The LG side is in AuditFixesTests, the socket's own part in TVSocketTests. Simulators on 127.0.0.1 only.
@MainActor
@Suite(.serialized) struct KeyWentTests {
    private func until(_ timeout: TimeInterval = 6, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if cond() { return true }
            try? await Task.sleep(for: .milliseconds(20))
        }
        return cond()
    }

    private func withDefaults<T>(_ body: (UserDefaults) async throws -> T) async rethrows -> T {
        let name = "fling.keywent.tests.\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        return try await body(d)
    }

    private let tv = SamsungTV(ip: "127.0.0.1", name: "Sim", model: "", mac: "")

    /// The app with this Samsung chosen; its TLS port is closed, `port` is the plain one.
    private func app(_ d: UserDefaults, port: Int, tokens: MemorySamsungTokens = MemorySamsungTokens()) throws -> (AppState, SamsungHub) {
        d.set(try JSONEncoder().encode([tv]), forKey: SamsungHub.knownKey)
        let hub = SamsungHub(remote: SamsungRemote(tokens: tokens, tlsPort: 1, plainPort: port), defaults: d,
                             discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil })
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner), browsers: BrowserReader(runner: runner))
        state.devices = [tv.device]
        state.selectedDevice = tv.device
        state.enableSamsung(hub)
        return (state, hub)
    }

    @Test func aMiniAppsKeyIsThereWhenItIsToldSo() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .allow(token: "tok"))
        defer { sim.stop() }
        try await withDefaults { d in
            let (state, hub) = try app(d, port: Int(sim.port))
            hub.remote.connect(tv)
            #expect(await until { state.tvPaired })
            let mini = AppStateWidgetTV(state: state, look: { WidgetLook() }, cast: { _ in })
            try await mini.widgetKey(ATVKeyCode.dpadLeft)
            #expect(await until(1) { sim.received.get().contains { $0.contains("KEY_LEFT") } })
            sim.stop()
            #expect(await until { !hub.ready })
            await #expect(throws: (any Error).self) { try await mini.widgetKey(ATVKeyCode.dpadLeft) }
            hub.remote.close()
        }
    }

    /// The key itself brings the link back; one that couldn't go is not kept to go later.
    @Test func aKeyThatWaitedForTheLink() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .allow(token: "tok"))
        defer { sim.stop() }
        try await withDefaults { d in
            let (state, hub) = try app(d, port: Int(sim.port))
            hub.remote.connect(tv)
            #expect(await until { hub.ready })
            hub.remote.close()
            #expect(await state.pressTVKey(ATVKeyCode.dpadLeft, confirmed: true))
            #expect(await until(1) { sim.received.get().contains { $0.contains("KEY_LEFT") } })
            hub.remote.close()
        }
        try await withDefaults { d in
            let (state, hub) = try app(d, port: 1)       // nobody there
            hub.remote.connect(tv)
            #expect(await until { hub.remote.state == .error })
            #expect(await state.pressTVKey(ATVKeyCode.dpadLeft, confirmed: true) == false)
            #expect(hub.held.isEmpty)
            #expect(await state.pressTVKey(ATVKeyCode.dpadLeft), "the panel's own keys wait for nothing")
            hub.remote.close()
        }
    }

    /// The key that gave up takes only itself away: the same one pressed in the panel meanwhile still goes.
    @Test func thePanelsSameKeyStaysWhenAMiniAppsGivesUp() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .silent)       // "Allow?" stays on its screen
        defer { sim.stop() }
        try await withDefaults { d in
            let (_, hub) = try app(d, port: Int(sim.port))
            hub.remote.connect(tv)
            async let mini = hub.pressed(ATVKeyCode.dpadLeft, within: 0.4)
            #expect(await until { hub.held.count == 1 })
            hub.key(ATVKeyCode.dpadLeft)
            #expect(hub.held.count == 2)
            let told = await mini
            #expect(!told)
            #expect(hub.held.map(\.what) == [.key(ATVKeyCode.dpadLeft)])
            sim.allowAll(token: "tok")
            #expect(await until { sim.received.get().filter { $0.contains("KEY_LEFT") }.count == 1 })
            try await Task.sleep(for: .milliseconds(200))
            #expect(sim.received.get().filter { $0.contains("KEY_LEFT") }.count == 1)
            hub.remote.close()
        }
    }

    /// "This TV has no such key" is no "sent": a renderer without volume, and a key Kodi, DLNA and Fire TV don't have.
    @Test func whatTheTVDoesNotHaveIsNotToldAsSent() async throws {
        await withDefaults { d in
            let h = NetTVHub(defaults: d, vault: nil, webosPorts: (1, 1))
            h.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })      // not the Keychain
            var said: [String] = []
            h.onMessage = { if let m = $0 { said.append(m) } }
            h.media.remember(renderer: DLNARenderer(name: "Demo", maker: "", model: "", avt: "http://127.0.0.1:1/avt", avtService: ""), for: "127.0.0.1")
            for kind in [NetTVKind.dlna, .kodi, .firetv] {
                h.remember([NetTV(kind: kind, ip: "127.0.0.1", name: "Demo", model: "")])
                h.select(ip: "127.0.0.1", asking: false)
                #expect(await h.pressed(9999) == false, "\(kind)")
                if kind == .dlna {
                    #expect(await until { h.state != .connecting })
                    try? await Task.sleep(for: .seconds(3.1))    // one that has just not answered takes nothing for 3 s
                    #expect(await h.pressed(ATVKeyCode.volumeUp) == false)
                    #expect(said.contains(MediaTVText.noVolume))
                }
                h.select(ip: nil)
                h.forget(ip: "127.0.0.1")
            }
        }
    }

    /// Roku and the others over HTTP: the TV's answer to the request decides.
    @Test func aRokuThatIsNotThere() async throws {
        await withDefaults { d in
            let h = NetTVHub(defaults: d, vault: nil, webosPorts: (1, 1))
            #expect(await h.pressed(19) == false, "none is chosen")
            h.remember([NetTV(kind: .roku, ip: "127.0.0.1", name: "Demo Roku", model: "Roku")])
            h.select(ip: "127.0.0.1", asking: false)
            #expect(await h.pressed(19) == false)
            let start = ContinuousClock.now
            #expect(await h.pressed(19) == false)
            #expect(ContinuousClock.now - start < .seconds(1), "it has just not answered: no second wait")
            h.select(ip: nil)
        }
    }

    @Test func whatIsLeftOfTheWait() {
        let now = ContinuousClock.now
        #expect(abs(KeyWent.seconds(to: now + .milliseconds(1500), from: now) - 1.5) < 0.001)
        #expect(KeyWent.seconds(to: now - .seconds(2), from: now) == 0)
        #expect(KeyWent.wait < 5, "a mini app and a desktop remote give up after 5 s")
    }
}
