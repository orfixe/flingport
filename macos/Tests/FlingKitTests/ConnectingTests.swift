// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// A TV that lets this Mac in once `gate` opens, whatever was cancelled meanwhile.
private final class GatedTV: ATVTransporting, @unchecked Sendable {
    private let gate: Locked<Bool>
    private let frames: Locked<[Data]>
    private let hangs: Bool, ended = Locked(false)
    /// `hangs`: never lets it in, and stops waiting when cancelled, as a real connection does.
    init(_ gate: Locked<Bool>, hangs: Bool) {
        self.gate = gate
        self.hangs = hangs
        var w = ProtoWriter()
        w.message(1) { c in c.varint(1, 0x26F) }
        frames = Locked([w.data, ATVHex.data("1200")!, ATVHex.data("c202020801")!])
    }
    func start() async throws {
        while !gate.get() {
            if hangs, ended.get() { throw ATVError.connectionClosed }
            try? await Task.sleep(nanoseconds: 2_000_000); await Task.yield()
        }
    }
    func send(_ message: Data) async throws {}
    func receiveMessage() async throws -> Data {
        var next: Data?
        frames.mutate { if !$0.isEmpty { next = $0.removeFirst() } }
        if let next { return next }
        try await Task.sleep(for: .seconds(30))
        throw ATVError.connectionClosed
    }
    func cancel() { ended.mutate { $0 = true } }
}

/// "Connecting to the TV…": it ends, one way or another, and is about the TV chosen now.
@MainActor @Suite(.serialized) struct ConnectingTests {
    private let a = DeviceInfo(ip: "192.0.2.71", name: "A", model: ""), b = DeviceInfo(ip: "192.0.2.72", name: "B", model: "")

    private func until(_ timeout: TimeInterval = 5, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while !cond(), Date() < end { try? await Task.sleep(for: .milliseconds(10)) }
        return cond()
    }

    private let made = Locked(0)

    private func app(_ gate: Locked<Bool>, hangs: Bool = false, _ body: @MainActor (AppState) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-connecting-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["atv-identity.p12", "atv-client-cert.der"] { try Data().write(to: dir.appendingPathComponent(name)) }
        let store = ATVCertificateStore(directory: dir)
        store.recordPairedHost(a.ip); store.recordPairedHost(b.ip)
        let client = ATVRemoteClient(store: store, transportFactory: { [made] _, _ in made.mutate { $0 += 1 }; return GatedTV(gate, hangs: hangs) })
        let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()), atv: AndroidTVRemote(store: store, remote: client))
        state.devices = [a, b]
        state.selectedDevice = a
        state.refreshTVPairedState()
        state.reach = { _, _ in true }
        try await body(state)
        state.leaveTV()
    }

    /// The session to A came up just as B was chosen: B isn't "Online" for it, for good.
    @Test func theTVLeftDoesNotMakeTheNextOneConnected() async throws {
        let gate = Locked(false)
        try await app(gate) { state in
            await state.reconnectTV()
            #expect(state.tvLink == .connecting)
            try await Task.sleep(for: .milliseconds(100))
            state.leaveTV()                     // as select(device:), before the old session is told to end
            state.selectedDevice = b
            gate.mutate { $0 = true }
            try await Task.sleep(for: .milliseconds(400))
            #expect(state.tvLinkPhase == .idle)
        }
    }

    /// Not a whole minute of "Connecting…" under a remote that never answers: said so, tried on.
    @Test func connectingEndsAndTheTryingGoesOn() async {
        let late = Locked(false), answers = Locked(false)
        let r = ATVReconnector(sleep: { _ in try await Task.sleep(for: .milliseconds(5)) },
                               limit: { while !late.get() { try await Task.sleep(for: .milliseconds(5)) } })
        var tries = 0
        r.dropped(host: a.ip) { tries += 1; if !answers.get() { throw ATVError.connectionClosed } }
        #expect(await until { tries > 3 })
        if case .connecting = r.phase {} else { Issue.record("too soon: \(r.phase)") }
        late.mutate { $0 = true }
        #expect(await until { r.phase == .stalled })
        let before = tries
        #expect(await until { tries > before + 2 } && r.phase == .stalled, "still tried, quietly")
        r.dropped(host: a.ip) {}
        #expect(r.phase == .stalled, "a key pressed meanwhile doesn't start the words over")
        answers.mutate { $0 = true }
        #expect(await until { r.phase == .up })
        r.stop()
        #expect(r.phase == .idle)
    }

    @Test func aPressStartsTheWordsAnewAndAnEndStopsTheirClock() async {
        let r = ATVReconnector(sleep: { _ in try await Task.sleep(for: .seconds(60)) }, limit: { try await Task.sleep(for: .milliseconds(60)) })
        r.dropped(host: a.ip) {}
        #expect(await until { r.phase == .stalled })
        r.reconnectNow(host: a.ip) { try await Task.sleep(for: .seconds(60)) }
        if case .connecting = r.phase {} else { Issue.record("\(r.phase)") }
        r.stop()
        try? await Task.sleep(for: .milliseconds(150))
        #expect(r.phase == .idle)
        r.dropped(host: a.ip) {}
        r.connected(host: a.ip)
        try? await Task.sleep(for: .milliseconds(150))
        #expect(r.phase == .up)
        r.stop()
    }

    @Test func stalledIsNeitherOnlineNorOffline() {
        func link(_ online: Bool?) -> TVLinkState { .resolve(hasTV: true, remoteSession: true, phase: .stalled, online: online) }
        #expect(link(true) == .stalled && link(nil) == .stalled && link(false) == .offline)
        #expect(TVLinkState.stalled.title == TVLinkState.offlineText)
        #expect(TVConnectionText.fix(for: TVLinkState.stalled.dotHelp, hasDevice: true) == .retry)
    }

    /// "Reconnect" while an attempt hangs: a new one, not the same one waited for.
    @Test func reconnectLetsGoOfAHungAttempt() async throws {
        try await app(Locked(false), hangs: true) { state in
            await state.reconnectTV()
            #expect(await until { made.get() == 1 })
            await state.reconnectTV()
            #expect(await until { made.get() == 2 })
            #expect(state.tvLink == .connecting)
        }
    }

    /// The TV went and came back while the panel said "Connecting…"; and A → B → A.
    @Test func thereAndBackAgainEndsOnTheTVChosen() async throws {
        let gate = Locked(false)
        try await app(gate) { state in
            await state.reconnectTV()
            for tv in [b, a, b, a] { await state.select(device: tv) }
            #expect(state.tvLinkPhase == .idle && state.lastError == nil)
            gate.mutate { $0 = true }
            await state.reconnectTV()
            #expect(await until { state.tvLinkPhase == .up })
            #expect(state.selectedDevice?.ip == a.ip && state.tvLink == .up)
        }
    }
}
