// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// An Android TV's remote session that says at once whether the TV is on, and then nothing.
private final class SessionTV: ATVTransporting, @unchecked Sendable {
    let sent = Locked<[Data]>([])
    let ended = Locked(false)
    let deaf = Locked(false)
    private let lock = NSLock()
    private var frames: [Data]
    private var waiter: CheckedContinuation<Data, Error>?

    private let drops: Bool

    /// `drops`: hangs up as soon as it has let this Mac in.
    init(on: Bool, drops: Bool = false) {
        self.drops = drops
        var w = ProtoWriter()
        w.message(1) { c in c.varint(1, 0x26F) }
        frames = [w.data, ATVHex.data("1200")!, ATVHex.data(on ? "c202020801" : "c202020800")!]
    }
    func start() async throws {}
    func send(_ message: Data) async throws {
        if deaf.get() { throw ATVError.connectionFailed("gone") }
        sent.mutate { $0.append(message) }
    }
    func receiveMessage() async throws -> Data {
        try await withCheckedThrowingContinuation { c in
            lock.lock(); defer { lock.unlock() }
            if ended.get() { c.resume(throwing: ATVError.connectionClosed) }
            else if frames.isEmpty, drops { c.resume(throwing: ATVError.connectionClosed) }
            else if frames.isEmpty { waiter = c } else { c.resume(returning: frames.removeFirst()) }
        }
    }
    func cancel() {
        ended.mutate { $0 = true }
        lock.lock(); let w = waiter; waiter = nil; lock.unlock()
        w?.resume(throwing: ATVError.connectionClosed)
    }
    var powerKeys: Int { sent.get().filter { $0 == ATVRemoteMessage.keyInject(keyCode: ATVKeyCode.power) }.count }
}

/// The Mac slept, its clock was set, the link has to be made again.
@MainActor @Suite(.serialized) struct MacSleepTests {
    private let tv = DeviceInfo(ip: "192.0.2.61", name: "Demo TV", model: "")

    private func until(_ timeout: TimeInterval = 10, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while !cond(), Date() < end { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    /// The app with this TV chosen, its remote up. `on`: what each new session says.
    private func app(_ on: Locked<Bool>, _ body: @MainActor (AppState, RemoteExtrasController, Locked<[SessionTV]>) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-sleep-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["atv-identity.p12", "atv-client-cert.der"] { try Data().write(to: dir.appendingPathComponent(name)) }
        let store = ATVCertificateStore(directory: dir)
        store.recordPairedHost(tv.ip)
        let sessions = Locked<[SessionTV]>([])
        let client = ATVRemoteClient(store: store, transportFactory: { _, _ in
            let s = SessionTV(on: on.get()); sessions.mutate { $0.append(s) }; return s
        })
        let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()), atv: AndroidTVRemote(store: store, remote: client))
        state.devices = [tv]
        state.selectedDevice = tv
        state.refreshTVPairedState()
        state.reach = { _, _ in true }
        state.watchATVEvents()
        try await Task.sleep(for: .milliseconds(100))
        await state.connectTV()
        #expect(await until { state.tvLinkPhase == .up && state.tvIsOn == on.get() })
        let name = "fling-tests-\(UUID().uuidString)", d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        try await body(state, RemoteExtrasController(state: state, store: d), sessions)
        state.leaveTV()
    }

    /// A socket from before the sleep is dead and nothing says so: keys went nowhere for up to 16 s.
    @Test func afterWakingTheRemoteIsConnectedAnew() async throws {
        try await app(Locked(true)) { state, _, sessions in
            state.macWakes()
            #expect(await until(6) { sessions.get().count == 2 && state.tvLinkPhase == .up })
            #expect(sessions.get().first?.ended.get() == true)
            try await Task.sleep(for: .milliseconds(300))
            #expect(sessions.get().count == 2, "once")
        }
    }

    @Test func afterWakingASamsungAndAnLGAreConnectedAnew() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .allow(token: "tok"))
        defer { sim.stop() }
        let name = "fling-tests-\(UUID().uuidString)", d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        let set = SamsungTV(ip: "127.0.0.1", name: "Sim", model: "", mac: "")
        d.set(try JSONEncoder().encode([set]), forKey: SamsungHub.knownKey)
        let hub = SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens(), tlsPort: 1, plainPort: Int(sim.port)), defaults: d,
                             discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil })
        let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()))
        state.devices = [set.device]
        state.selectedDevice = set.device
        state.reach = { _, _ in true }
        state.enableSamsung(hub)
        hub.remote.connect(set)
        #expect(await until { hub.ready })
        state.macWakes()
        #expect(await until(6) { sim.connections.get().count == 2 && hub.ready })
        hub.remote.close()

        let lg = try await FakeLG()
        defer { lg.stop() }
        d.set(["127.0.0.1": "k1"], forKey: NetTVHub.keysKey)
        let net = NetTVHub(defaults: d, vault: nil, webosPorts: (1, Int(lg.port)))
        net.remember([NetTV(kind: .webos, ip: "127.0.0.1", name: "Demo LG", model: "LG")])
        let other = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()))
        other.enableNetTV(net)
        other.devices = [DeviceInfo(ip: "127.0.0.1", name: "Demo LG", model: "LG")]
        other.selectedDevice = other.devices[0]
        other.reach = { _, _ in true }
        net.select(ip: "127.0.0.1")
        #expect(await until { net.ready })
        func registered() -> Int { lg.requests.get().filter { $0["type"] as? String == "register" }.count }
        let before = registered()
        other.macWakes()
        #expect(await until(6) { registered() == before + 1 && net.ready })
        net.select(ip: nil)
    }

    // MARK: - the sleep timer

    /// The Mac slept over the end of the timer for two minutes; meanwhile the TV was turned off by hand.
    /// The key toggles: sent on what the TV said before the sleep, it would turn the TV on.
    @Test func aTimerDueInAShortSleepAsksTheTVFirst() async throws {
        let on = Locked(true), slept = Locked(0.0)
        try await app(on) { state, c, sessions in
            c.uptime = { ProcessInfo.processInfo.systemUptime + slept.get() }
            c.run(for: 0.3, tv: tv)
            slept.mutate { $0 = 120 }
            on.mutate { $0 = false }
            state.macWakes()
            #expect(await until { sessions.get().count == 2 && c.sleepDeadline == nil })
            try await Task.sleep(for: .milliseconds(500))
            #expect(sessions.get().map(\.powerKeys) == [0, 0])
        }
    }

    @Test func aTimerDueInAShortSleepStillTurnsTheTVOff() async throws {
        let slept = Locked(0.0)
        try await app(Locked(true)) { state, c, sessions in
            c.uptime = { ProcessInfo.processInfo.systemUptime + slept.get() }
            c.run(for: 0.3, tv: tv)
            slept.mutate { $0 = 120 }
            state.macWakes()
            #expect(await until { c.sleepFired })
            #expect(sessions.get().map(\.powerKeys) == [0, 1], "over the new session, not the dead one")
        }
    }

    /// Last night's timer doesn't turn the TV off in the morning (as on the PC).
    @Test func aTimerDueLongAgoIsCancelledAndSaysSo() async throws {
        let slept = Locked(0.0)
        try await app(Locked(true)) { state, c, sessions in
            c.uptime = { ProcessInfo.processInfo.systemUptime + slept.get() }
            c.run(for: 0.2, tv: tv)
            slept.mutate { $0 = 8 * 3600 }
            #expect(await until { c.sleepDeadline == nil })
            try await Task.sleep(for: .milliseconds(300))
            #expect(sessions.get().first?.powerKeys == 0 && !c.sleepFired)
            #expect(state.lastError == "Sleep timer cancelled: the computer was asleep.")
        }
    }

    /// The Mac's clock was set 10 minutes back: the timer keeps its length, the time shown follows.
    @Test func settingTheClockDoesNotMoveTheTimer() async throws {
        try await app(Locked(true)) { _, c, _ in
            let gone = Locked(0.0)
            c.uptime = { ProcessInfo.processInfo.systemUptime + gone.get() }
            c.sleepCheck = 0.1
            c.run(for: 3600, tv: tv)
            gone.mutate { $0 = 600 }
            #expect(await until(3) { c.sleepMinutesLeft == 50 })
            c.setSleep(minutes: nil)
        }
    }

    @Test func aTVThatDidNotGetTheKeyIsNotCalledOff() async throws {
        try await app(Locked(true)) { state, c, sessions in
            sessions.get().first?.deaf.mutate { $0 = true }
            c.run(for: 0.05, tv: tv)
            #expect(await until { c.sleepDeadline == nil && state.lastError != nil })
            try await Task.sleep(for: .milliseconds(200))
            #expect(!c.sleepFired)
        }
    }

    // MARK: - how often

    /// "Connected" is never left standing over a session that is already gone.
    @Test func aSessionDroppedAtOnceIsNotCalledUp() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-sleep-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["atv-identity.p12", "atv-client-cert.der"] { try Data().write(to: dir.appendingPathComponent(name)) }
        let store = ATVCertificateStore(directory: dir)
        store.recordPairedHost(tv.ip)
        for _ in 0..<30 {
            let client = ATVRemoteClient(store: store, transportFactory: { _, _ in SessionTV(on: true, drops: true) })
            let atv = AndroidTVRemote(store: store, remote: client)
            let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()), atv: atv)
            state.selectedDevice = tv
            state.refreshTVPairedState()
            state.watchATVEvents()
            try await Task.sleep(for: .milliseconds(30))
            state.remoteBack()
            try await Task.sleep(for: .milliseconds(150))
            let up = await client.isConnected
            #expect(up || state.tvLinkPhase != .up)
            state.leaveTV()
        }
    }

    /// A TV that lets this Mac in and drops it at once was knocked on every second, for ever.
    @Test func aSessionThatNeverLastsIsTriedLessAndLess() async {
        let waits = Locked<[TimeInterval]>([]), clock = Locked(Date())
        let r = ATVReconnector(sleep: { w in waits.mutate { $0.append(w) } }, now: { clock.get() })
        r.connected(host: tv.ip)
        for _ in 0..<7 {
            clock.mutate { $0 += 2 }
            r.dropped(host: tv.ip) {}
            #expect(await until { r.phase == .up })
        }
        #expect(waits.get() == [1, 2, 4, 8, 16, 30, 30])
        clock.mutate { $0 += 60 }                        // this one lasted
        r.dropped(host: tv.ip) {}
        #expect(await until { r.phase == .up })
        #expect(waits.get().last == 1)
    }

    /// The Mac's clock was wrong and went back a day: checks don't wait for the old time to come again.
    @Test func aClockSetBackStopsNoChecks() async throws {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()))
        state.devices = [tv]
        state.reach = { _, _ in true }
        state.lastOnlineCheck = Date().addingTimeInterval(86_400)
        await state.checkOnline()
        #expect(state.onlineChecks == 1)

        let r = ADBScriptRunner()
        r.on(["dumpsys"], stdout: "__UP__\n1 1\n")
        let ports = MemoryADBPortStore(); ports.ports[tv.ip] = 5555
        let adb = ADBController(locate: { "/nowhere/adb" }, makeClient: { ADBClient(executable: $0, runner: r, store: ports, probe: { _, _ in true }) })
        adb.use(ip: tv.ip)
        await adb.settle()
        let n = r.calls.count
        adb.tick(now: Date().addingTimeInterval(-86_400))
        await adb.settle()
        #expect(r.calls.count > n)
    }

    /// "Again each time ADB comes up" (TVKeepAwake): also when it comes up by itself, as at every start.
    @Test func aBoxIsKeptOnTheNetworkWhenADBComesUpByItself() async throws {
        let r = ADBScriptRunner()
        r.on(["dumpsys"], stdout: "__UP__\n1 1\n")
        let ports = MemoryADBPortStore(); ports.ports[tv.ip] = 5555
        let adb = ADBController(locate: { "/nowhere/adb" }, makeClient: { ADBClient(executable: $0, runner: r, store: ports, probe: { _, _ in true }) },
                                keepAnswers: MemoryTVKeepAnswers([tv.ip: true]), keepMaster: { true })       // 1.1.1: only a TV that was asked about and got a "yes"
        func kept() -> Int { r.calls.filter { $0.joined(separator: " ").contains(TVKeepAwake.commands[1]) }.count }
        adb.use(ip: tv.ip)
        #expect(await until(4) { kept() == 1 })
        await adb.settle()
        adb.tick(now: Date().addingTimeInterval(61))
        await adb.settle()
        #expect(kept() == 1, "not at every poll")
    }
}
