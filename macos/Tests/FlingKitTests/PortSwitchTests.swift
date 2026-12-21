// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: what happens to the previous TV's session, pairing, volume and typing when another TV
// is chosen or the router moves one (the fixes of upstream PRs #15 and #16).
import Foundation
import Testing
@testable import FlingKit

/// Silent. Records the calls.
private final class ScanRunner: ProcessRunning, @unchecked Sendable {
    private let lock = NSLock()
    private var calls: [[String]] = []

    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        lock.lock(); calls.append(args); lock.unlock()
        return ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
    var all: [[String]] { lock.lock(); defer { lock.unlock() }; return calls }
}

private final class Typed: @unchecked Sendable {
    private let lock = NSLock()
    private var texts: [String] = []
    func add(_ s: String) { lock.lock(); texts.append(s); lock.unlock() }
    var all: [String] { lock.lock(); defer { lock.unlock() }; return texts }
}

/// The transports the remote opened, newest last.
private final class Opened: @unchecked Sendable {
    private let lock = NSLock()
    private var list: [FakeTransport] = []
    func add(_ t: FakeTransport) { lock.lock(); list.append(t); lock.unlock() }
    var last: FakeTransport? { lock.lock(); defer { lock.unlock() }; return list.last }
}

@MainActor @Suite struct PortSwitchTests {
    let bedroom = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Demo")
    let kitchen = DeviceInfo(ip: "192.0.2.11", name: "Kitchen", model: "Demo")

    private func makeStore(paired: [String]) throws -> (ATVCertificateStore, URL) {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("fling-port-switch-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data().write(to: dir.appendingPathComponent("atv-identity.p12"))
        try Data().write(to: dir.appendingPathComponent("atv-client-cert.der"))
        let store = ATVCertificateStore(directory: dir)
        for host in paired { store.recordPairedHost(host) }
        return (store, dir)
    }

    private func makeState(_ runner: ScanRunner, _ store: ATVCertificateStore,
                           _ opened: Opened = Opened()) -> (AppState, ATVRemoteClient) {
        let remote = ATVRemoteClient(store: store, transportFactory: { _, _ in
            let transport = FakeTransport()
            opened.add(transport)
            var configure = ProtoWriter()
            configure.message(1) { c in c.varint(1, 0x26F) }
            transport.push(configure.data)
            transport.push(Data([0x12, 0x00]))                      // RemoteSetActive
            transport.push(Data([0xc2, 0x02, 0x02, 0x08, 0x01]))    // RemoteStart, on
            return transport
        })
        let atv = AndroidTVRemote(store: store, remote: remote, retryWaits: [])
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                             browsers: BrowserReader(runner: runner), atv: atv)
        return (state, remote)
    }

    private func finds(_ state: AppState, _ tvs: [DeviceInfo]) {
        state.finder.sources = { [TVFindSource { report in report(tvs.map { TVFound($0, way: .cast) }); return .finished }] }
        state.finder.hasNetwork = { true }
        state.reach = { _, _ in true }
    }

    /// The TV turns off and on until the panel hears of it (it may subscribe after the handshake).
    private func hearsPower(_ state: AppState, _ opened: Opened) async -> Bool {
        for i in 0..<200 where state.tvIsOn == nil {
            let on: UInt8 = i % 2 == 0 ? 0 : 1
            opened.last?.push(Data([0xc2, 0x02, 0x02, 0x08, on]))
            try? await Task.sleep(nanoseconds: 20_000_000)
        }
        return state.tvIsOn != nil
    }

    @Test func thePreviousTVsSessionAndStateEndWithTheSwitch() async throws {
        let (store, dir) = try makeStore(paired: [bedroom.ip, kitchen.ip])
        defer { try? FileManager.default.removeItem(at: dir) }
        let opened = Opened()
        let (state, remote) = makeState(ScanRunner(), store, opened)
        state.selectedDevice = bedroom
        state.applyTVRemote(paired: true, isOn: nil, currentApp: "com.example.app")
        await state.connectTV()
        #expect(await remote.connectedHost == bedroom.ip)
        let heard = await hearsPower(state, opened)
        #expect(heard)

        await state.select(device: kitchen)
        #expect(await remote.isConnected == false)
        #expect(state.tvIsOn == nil)
        #expect(state.tvCurrentApp == nil)
        #expect(state.tvLinkPhase == .idle, "the old session's end is no drop of the new TV's")
        #expect(state.tvPaired)

        await state.connectTV()
        #expect(await remote.connectedHost == kitchen.ip)
        let heardNew = await hearsPower(state, opened)
        #expect(heardNew, "its own events arrive")
    }

    @Test func aPendingCastVolumeDoesNotReachTheNextTV() async throws {
        let (store, dir) = try makeStore(paired: [])
        defer { try? FileManager.default.removeItem(at: dir) }
        let runner = ScanRunner()
        let (state, _) = makeState(runner, store)
        state.selectedDevice = bedroom
        state.setVolume(70)
        await state.select(device: kitchen)
        try await Task.sleep(for: .milliseconds(400))
        #expect(!runner.all.contains { $0.contains("volume") })
    }

    @Test func thePairingFollowsTheChosenTVToItsNewAddress() async throws {
        let (store, dir) = try makeStore(paired: [bedroom.ip])
        defer { try? FileManager.default.removeItem(at: dir) }
        let (state, _) = makeState(ScanRunner(), store)
        finds(state, [DeviceInfo(ip: "192.0.2.20", name: "Bedroom", model: "Demo"),
                      DeviceInfo(ip: "192.0.2.10", name: "Kitchen", model: "Demo")])
        state.devices = [bedroom]
        state.selectedDevice = bedroom
        let ports = MemoryADBPortStore()
        ports.setPort(5555, for: bedroom.ip)
        state.adbPorts = ports
        await state.findTVs()
        #expect(state.selectedDevice?.ip == "192.0.2.20")
        #expect(ports.port(for: "192.0.2.20") == 5555, "ADB finds it there without Connect")
        #expect(state.tvPaired)
        #expect(store.pairedHosts() == ["192.0.2.20"], "the TV at the old address isn't paired")
    }

    @Test func anotherTVOnTheOldAddressIsLeftToTheUser() async throws {
        let (store, dir) = try makeStore(paired: [bedroom.ip])
        defer { try? FileManager.default.removeItem(at: dir) }
        let (state, _) = makeState(ScanRunner(), store)
        finds(state, [DeviceInfo(ip: "192.0.2.10", name: "Kitchen", model: "Demo")])
        state.devices = [bedroom]
        state.selectedDevice = bedroom
        state.applyTVRemote(paired: true, isOn: true, currentApp: "com.example.app")
        await state.findTVs()
        #expect(state.selectedDevice == nil)
        #expect(!state.tvPaired)
        #expect(state.tvIsOn == nil)
        #expect(state.tvCurrentApp == nil)
        #expect(state.lastError == TVConnectionText.addressTaken("Bedroom"))
        #expect(state.errorFix == .chooseTV)
        // choosing the TV that has the address now doesn't make it a paired one
        #expect(store.pairedHosts().isEmpty)
    }

    @Test func textTypedForOneTVIsNotSentToAnother() async throws {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: ScanRunner()))
        let typed = Typed()
        state.adbTypeText = { text in typed.add(text); return true }
        state.selectedDevice = bedroom
        let typist = state.makeLiveTypist()
        typist.update("he")
        await typist.flush()
        #expect(typed.all == ["he"])
        state.selectedDevice = kitchen
        typist.update("hello")
        await typist.flush()
        #expect(typed.all == ["he"])
        #expect(typist.sent == "he")
    }
}

@Suite struct PortVolumeWalkTests {
    @Test func pressesTowardTheTargetAndStopsOnIt() {
        #expect(TVVolumeWalk.next(now: 10, target: 15, previousUp: nil) == .press(up: true))
        #expect(TVVolumeWalk.next(now: 15, target: 10, previousUp: false) == .press(up: false))
        #expect(TVVolumeWalk.next(now: 12, target: 12, previousUp: true) == .done)
    }

    /// A TV that moves 2 per press goes 10 → 12 → 14 toward 13; turning back would bounce
    /// between 12 and 14 until the press limit.
    @Test func stopsWhereACoarseStepCrossedTheTarget() {
        #expect(TVVolumeWalk.next(now: 14, target: 13, previousUp: true) == .done)
        #expect(TVVolumeWalk.next(now: 12, target: 13, previousUp: false) == .done)
    }
}
