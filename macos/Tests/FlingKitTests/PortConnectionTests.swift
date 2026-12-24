// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: TV connection robustness — TLS refusal retries for a paired TV, the
// pairing mark, dropped presses, stopping a wait, device memory, the switch offer.
// swift-testing (not XCTest) and self-contained, so it also runs with the
// Command Line Tools alone, which ship Testing.framework but no XCTest.
import Foundation
import Network
import Testing
@testable import FlingKit

// MARK: - helpers

/// In-memory transport: scripted server frames, records what the client sent.
private final class PortFakeTransport: ATVTransporting, @unchecked Sendable {
    private let lock = NSLock()
    private var pending: [Data] = []
    private var waiter: CheckedContinuation<Data, Error>?
    private var closed = false
    private var sent: [Data] = []
    var startError: Error?

    func start() async throws { if let startError { throw startError } }

    func send(_ message: Data) async throws {
        lock.lock(); sent.append(message); lock.unlock()
    }

    func receiveMessage() async throws -> Data {
        try await withCheckedThrowingContinuation { cont in
            lock.lock()
            if !pending.isEmpty { let m = pending.removeFirst(); lock.unlock(); cont.resume(returning: m); return }
            if closed { lock.unlock(); cont.resume(throwing: ATVError.connectionClosed); return }
            waiter = cont
            lock.unlock()
        }
    }

    func push(_ m: Data) {
        lock.lock()
        if let w = waiter { waiter = nil; lock.unlock(); w.resume(returning: m); return }
        pending.append(m)
        lock.unlock()
    }

    func cancel() {
        lock.lock(); closed = true; let w = waiter; waiter = nil; lock.unlock()
        w?.resume(throwing: ATVError.connectionClosed)
    }

    var sentMessages: [Data] { lock.lock(); defer { lock.unlock() }; return sent }

    /// RemoteConfigure → RemoteSetActive → RemoteStart(on), as a TV opens a session.
    func pushHandshake() {
        var w = ProtoWriter()
        w.message(1) { c in c.varint(1, 0x26F) }
        push(w.data)
        push(ATVHex.data("1200")!)
        push(ATVHex.data("c202020801")!)
    }
}

/// Hands out transports; `refuse(n, host)` decides whether the n-th attempt
/// (0-based, all hosts) fails the TLS handshake.
private final class Transports: @unchecked Sendable {
    private let lock = NSLock()
    private var made: [(host: String, t: PortFakeTransport)] = []
    private let detail: String
    private let refuse: @Sendable (Int, String) -> Bool
    private let silent: @Sendable (Int, String) -> Bool

    /// `silent(n, host)`: the n-th attempt gets through TLS, then the TV says nothing.
    /// `detail`: what the refusal says; by default the TV's alert about this Mac's certificate.
    init(detail: String = "-9825", refuse: @escaping @Sendable (Int, String) -> Bool,
         silent: @escaping @Sendable (Int, String) -> Bool = { _, _ in false }) {
        self.detail = detail
        self.refuse = refuse
        self.silent = silent
    }

    func make(_ host: String) -> PortFakeTransport {
        let t = PortFakeTransport()
        lock.lock()
        let n = made.count
        made.append((host, t))
        lock.unlock()
        if refuse(n, host) { t.startError = ATVError.tlsHandshakeFailed(detail) } else if !silent(n, host) { t.pushHandshake() }
        return t
    }

    var all: [(host: String, t: PortFakeTransport)] { lock.lock(); defer { lock.unlock() }; return made }
    var sent: [Data] { all.flatMap { $0.t.sentMessages } }
}

private final class Flag: @unchecked Sendable {
    private let lock = NSLock()
    private var value: Bool
    init(_ v: Bool) { value = v }
    var on: Bool {
        get { lock.lock(); defer { lock.unlock() }; return value }
        set { lock.lock(); value = newValue; lock.unlock() }
    }
}

/// A clock that stands still until it is moved: how long a busy test machine takes for the
/// retries doesn't count as the TV refusing for that long.
private final class HandClock: @unchecked Sendable {
    private let lock = NSLock()
    private var time = Date()
    var now: Date { lock.lock(); defer { lock.unlock() }; return time }
    func advance(_ seconds: TimeInterval) { lock.lock(); time += seconds; lock.unlock() }
}

private func makeStore(paired: [String]) throws -> ATVCertificateStore {
    let dir = FileManager.default.temporaryDirectory
        .appendingPathComponent("fling-port-retry-\(UUID().uuidString)", isDirectory: true)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    // The identity files only need to exist: the fake transport bypasses TLS.
    try Data().write(to: dir.appendingPathComponent("atv-identity.p12"))
    try Data().write(to: dir.appendingPathComponent("atv-client-cert.der"))
    let s = ATVCertificateStore(directory: dir)
    for h in paired { s.recordPairedHost(h) }
    return s
}

private func makeFacade(_ store: ATVCertificateStore, _ transports: Transports,
                        waits: [TimeInterval] = [0.05, 0.05, 0.05],
                        memory: TimeInterval = 60,
                        keyWait: TimeInterval = AndroidTVRemote.defaultKeyWait,
                        distrustAfter: TimeInterval = 0,
                        now: @escaping @Sendable () -> Date = { Date() }) -> AndroidTVRemote {
    let remote = ATVRemoteClient(store: store, transportFactory: { host, _ in transports.make(host) })
    return AndroidTVRemote(store: store, remote: remote, retryWaits: waits, refusalMemory: memory,
                           keyWait: keyWait, distrustAfter: distrustAfter, now: now)
}

private func waitUntil(_ timeout: TimeInterval = 2, _ cond: () async -> Bool) async -> Bool {
    let start = Date()
    while Date().timeIntervalSince(start) < timeout {
        if await cond() { return true }
        try? await Task.sleep(nanoseconds: 10_000_000)
    }
    return await cond()
}

private func key(_ code: Int32) -> Data { ATVRemoteMessage.keyInject(keyCode: code) }

// MARK: - TLS refusal retries

@Suite struct PortRetryTests {

    @Test func pairedTVRefusingTwiceIsRetriedAndStaysPaired() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n < 2 }
        let atv = makeFacade(s, t)
        let waited = try await atv.connectTracked(host: "tv")
        #expect(waited, "the connect had to wait for a retry")
        #expect(t.all.count == 3)
        #expect(atv.hasPairing(host: "tv"))
    }

    @Test func tvThatReallyForgotDropsTheMarkAfterThreeRetries() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t)
        await #expect(throws: ATVError.tlsHandshakeFailed("-9825")) { try await atv.connect(host: "tv") }
        #expect(t.all.count == 4, "first try + a retry after each of the three waits")
        #expect(!atv.hasPairing(host: "tv"), "the panel must show Pair with TV")
        #expect(TVConnectionText.message(for: ATVError.tlsHandshakeFailed("x")) == TVConnectionText.forgotten)

        // No knocking again right away: it refused this Mac in the last minute.
        #expect(await atv.mayTry(host: "tv") == false)
        await #expect(throws: ATVError.notPaired) { try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv") }
        #expect(t.all.count == 4, "no new attempt")
    }

    @Test func noRetryStormForATVThatRefusedAMomentAgo() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t)
        _ = try? await atv.connect(host: "tv")
        #expect(t.all.count == 4)
        s.recordPairedHost("tv")                      // the mark is back (e.g. set by hand)
        _ = try? await atv.connect(host: "tv")
        #expect(t.all.count == 5, "one attempt, not a second round of retries")
    }

    @Test func droppedMarkGetsOneAttemptLaterAndSuccessRestoresIt() async throws {
        let s = try makeStore(paired: ["tv"])
        let refusing = Flag(true)
        let t = Transports { _, _ in refusing.on }
        let atv = makeFacade(s, t, memory: 0)        // the refusal is forgotten at once
        _ = try? await atv.connect(host: "tv")
        #expect(!atv.hasPairing(host: "tv"))
        refusing.on = false
        #expect(await atv.mayTry(host: "tv"))
        try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv")
        #expect(atv.hasPairing(host: "tv"), "the TV still trusts this Mac: mark restored")
        #expect(t.sent.contains(key(ATVKeyCode.dpadUp)))
    }

    @Test func pressDuringTheWaitIsDroppedNotDeliveredLate() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n == 0 }
        // the retry wait is longer than a key waits for it
        let remote = ATVRemoteClient(store: s, transportFactory: { host, _ in t.make(host) })
        let atv = AndroidTVRemote(store: s, remote: remote, retryWaits: [0.6], refusalMemory: 60,
                                  keyWait: 0.3, distrustAfter: 0, now: { Date() })
        let first = Task { try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv") }
        #expect(await waitUntil { await atv.waitingHost == "tv" })
        await #expect(throws: ATVError.reconnecting) { try await atv.pressKey(ATVKeyCode.dpadDown, host: "tv") }
        #expect(TVConnectionText.message(for: ATVError.reconnecting) == TVConnectionText.reconnecting)
        #expect(TVConnectionText.isProgressNote(TVConnectionText.reconnecting), "grey, not red")
        #expect(!TVConnectionText.isProgressNote(TVConnectionText.forgotten), "errors are red")

        // The press that started the connect is stale once the retry worked.
        await #expect(throws: ATVError.commandDropped) { try await first.value }
        #expect(TVConnectionText.message(for: ATVError.commandDropped) == nil, "said nothing")
        #expect(!t.sent.contains(key(ATVKeyCode.dpadUp)))
        #expect(!t.sent.contains(key(ATVKeyCode.dpadDown)))
        // the key gave up at its deadline; the connect carried on and comes up
        #expect(await waitUntil { await remote.isConnected })
        #expect(t.all.count == 2)

        // The session is up now: the next press goes through at once.
        try await atv.pressKey(ATVKeyCode.dpadLeft, host: "tv")
        #expect(t.sent.contains(key(ATVKeyCode.dpadLeft)))
    }

    @Test func stopReconnectingEndsTheWaitQuietlyAndKeepsThePairing() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t, waits: [5, 5, 5])
        let started = Date()
        let connect = Task { try await atv.connect(host: "tv") }
        #expect(await waitUntil { await atv.waitingHost == "tv" })
        await atv.stopReconnecting()
        await #expect(throws: ATVError.superseded) { _ = try await connect.value }
        #expect(Date().timeIntervalSince(started) < 3)
        #expect(atv.hasPairing(host: "tv"), "no verdict from a stopped wait")
        #expect(await atv.waitingHost == nil)
        #expect(TVConnectionText.message(for: ATVError.superseded) == nil)
    }

    @Test func switchingTVStopsTheWaitForTheOldOne() async throws {
        let s = try makeStore(paired: ["a", "b"])
        let t = Transports { _, host in host == "a" }
        let atv = makeFacade(s, t, waits: [5, 5, 5])
        let started = Date()
        let old = Task { try await atv.connect(host: "a") }
        #expect(await waitUntil { await atv.waitingHost == "a" })
        try await atv.pressKey(ATVKeyCode.home, host: "b")
        #expect(Date().timeIntervalSince(started) < 3)
        await #expect(throws: ATVError.superseded) { _ = try await old.value }
        #expect(atv.hasPairing(host: "a"))
        #expect(t.all.last?.host == "b")
        #expect(t.all.last?.t.sentMessages.contains(key(ATVKeyCode.home)) == true)
    }

    @Test func neverPairedTVIsNotKnockedOn() async throws {
        let s = try makeStore(paired: [])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t)
        await #expect(throws: ATVError.notPaired) { try await atv.connect(host: "tv") }
        #expect(t.all.isEmpty, "nothing sent to a TV that was never paired")
        #expect(TVConnectionText.message(for: ATVError.notPaired) == TVConnectionText.notPaired)
    }

    @Test func plainWordsInsteadOfRawErrors() {
        let unreachable = TVConnectionText.message(for: ATVError.connectionFailed("POSIXErrorCode(rawValue: 64): Host is down"))
        #expect(unreachable == TVConnectionText.unreachable)
        #expect(unreachable?.contains("POSIX") == false)
        #expect(TVConnectionText.message(for: ATVError.certificateFailure("openssl exited 1")) == TVConnectionText.certificate)
        #expect(TVConnectionText.message(for: ATVError.connectionTimeout) == TVConnectionText.timeout)
    }
}

// MARK: - the chosen TV and the known TVs

@Suite struct PortDeviceMemoryTests {
    let a = DeviceInfo(ip: "10.0.0.2", name: "Living room", model: "Google TV")
    let b = DeviceInfo(ip: "10.0.0.3", name: "Bedroom", model: "Chromecast")

    /// Two sets of one model and name, the chosen one off: the choice stays, it doesn't go to the other room's.
    @Test func theChoiceNeverGoesToANamesakeThatWasListedItself() {
        let off = DeviceInfo(ip: "192.0.2.10", name: "[LG] webOS TV", model: "OLED55")
        let other = DeviceInfo(ip: "192.0.2.11", name: "[LG] webOS TV", model: "OLED55")
        let r = DeviceMemory.merge(found: [other], known: [off, other], selected: off)
        #expect(r.selected == off && r.devices == [off, other])
        // a namesake at an address nobody had is still the chosen TV after a new lease
        let moved = DeviceInfo(ip: "192.0.2.40", name: "[LG] webOS TV", model: "OLED55")
        #expect(DeviceMemory.merge(found: [moved], known: [off], selected: off).selected == moved)
    }

    /// The same Cast id at the same address is the same TV under a new name.
    @Test func aRenamedDeviceStaysChosenByItsCastID() {
        let was = DeviceInfo(ip: "192.0.2.10", name: "Chromecast", model: "Chromecast")
        let now = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Chromecast")
        #expect(DeviceMemory.merge(found: [now], known: [was], selected: was).selected == nil, "by name alone it is another")
        #expect(DeviceMemory.merge(found: [now], known: [was], selected: was, stillThere: { _ in true }).selected == now)
    }

    @Test func failedSearchKeepsTheKnownTVsAndTheChoice() {
        let r = DeviceMemory.merge(found: nil, known: [a, b], selected: b)
        #expect(r.devices == [a, b])
        #expect(r.selected == b)
        #expect(DeviceMemory.merge(found: [], known: [a, b], selected: b).selected == b)
    }

    @Test func chosenTVMissingFromTheSearchStaysChosenAndListed() {
        let r = DeviceMemory.merge(found: [b], known: [a, b], selected: a)
        #expect(r.selected == a, "not swapped for the other TV")
        #expect(DeviceMemory.merge(found: [a], known: [a, b], selected: a).devices == [a, b], "an unseen TV stays listed")
        #expect(Set(r.devices) == [a, b])
    }

    @Test func chosenTVUnderANewAddressIsFollowedOnlyWhenUnambiguous() {
        let moved = DeviceInfo(ip: "10.0.0.9", name: a.name, model: a.model)
        #expect(DeviceMemory.merge(found: [moved, b], known: [a, b], selected: a).selected == moved)
        let twin = DeviceInfo(ip: "10.0.0.10", name: a.name, model: a.model)
        #expect(DeviceMemory.merge(found: [moved, twin], known: [a], selected: a).selected == a,
                "two TVs with that name: keep the chosen one")
    }

    /// Another TV on the chosen TV's old address must not silently become the chosen one
    /// and inherit its pairing (upstream PR #16).
    @Test func anotherTVOnTheOldAddressIsNotChosen() {
        let stranger = DeviceInfo(ip: a.ip, name: "Kitchen", model: a.model)
        let r = DeviceMemory.merge(found: [stranger, b], known: [a, b], selected: a)
        #expect(r.selected == nil)
        #expect(r.devices == [stranger, b])
        // the chosen TV is there too, at a new address
        let moved = DeviceInfo(ip: "10.0.0.9", name: a.name, model: a.model)
        #expect(DeviceMemory.merge(found: [stranger, moved], known: [a], selected: a).selected == moved)
        #expect(DeviceMemory.merge(found: [a, b], known: [a, b], selected: a).selected == a)
    }

    @Test func aSamsungSeenUnderItsCastNameStaysChosen() {
        let samsung = DeviceInfo(ip: a.ip, name: "Samsung Q80", model: "Samsung")
        let r = DeviceMemory.merge(found: [samsung], known: [a], selected: a, alsoSeen: [a])
        #expect(r.selected == samsung)
    }

    @Test func firstSearchPicksTheFirstTV() {
        #expect(DeviceMemory.merge(found: [b, a], known: [], selected: nil).selected == b)
    }

    @Test func choiceSurvivesARestart() throws {
        let suite = "fling-port-tests-\(UUID().uuidString)"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        DeviceMemory(defaults: defaults).save(selected: b, known: [a, b])
        let loaded = DeviceMemory(defaults: defaults).load()
        #expect(loaded.selected == b)
        #expect(loaded.known == [a, b])
    }
}

// MARK: - offline TV, one-click switch

@Suite struct PortSwitchAdvisorTests {
    let a = DeviceInfo(ip: "1", name: "Living room", model: "")
    let b = DeviceInfo(ip: "2", name: "Bedroom", model: "")
    let c = DeviceInfo(ip: "3", name: "Attic", model: "")

    @Test func offersAnotherTVAfterTwoOfflineChecks() {
        var adv = SwitchAdvisor()
        let online = ["1": false, "2": true]
        #expect(adv.suggestion(current: a, devices: [a, b], online: online) == nil, "one miss isn't enough")
        #expect(adv.suggestion(current: a, devices: [a, b], online: online) == b)
        #expect(adv.suggestion(current: a, devices: [a, b], online: ["1": true, "2": true]) == nil,
                "the TV is back: no offer")
    }

    @Test func prefersPairedThenByNameAndNeverAnOfflineOne() {
        let online = ["1": false, "2": true, "3": true]
        var byName = SwitchAdvisor()
        _ = byName.suggestion(current: a, devices: [a, b, c], online: online)
        #expect(byName.suggestion(current: a, devices: [a, b, c], online: online) == c)
        var paired = SwitchAdvisor()
        _ = paired.suggestion(current: a, devices: [a, b, c], online: online, preferred: ["2"])
        #expect(paired.suggestion(current: a, devices: [a, b, c], online: online, preferred: ["2"]) == b)
        var none = SwitchAdvisor()
        let allAway = ["1": false, "2": false]
        _ = none.suggestion(current: a, devices: [a, b], online: allAway)
        #expect(none.suggestion(current: a, devices: [a, b], online: allAway) == nil)
    }
}

@Suite struct PortReachabilityTests {
    @Test func openPortAnswersAndClosedPortDoesNot() async throws {
        let listener = try NWListener(using: .tcp, on: TestPort.next())
        listener.newConnectionHandler = { $0.cancel() }
        defer { listener.cancel() }
        // a queue of its own: the shared one is full of the other tests' work on a small Mac
        let port = try await waitForPort(listener, on: DispatchQueue(label: "test.reach"))
        #expect(await TVReachability.isReachable(host: "127.0.0.1", ports: [port], timeout: 2))
        listener.cancel()
        try await Task.sleep(nanoseconds: 300_000_000)
        #expect(await TVReachability.isReachable(host: "127.0.0.1", ports: [port], timeout: 1) == false)
    }
}

/// Upstream #6: under TLS 1.3 the TV's bad_certificate alert (-9825) arrives
/// after `.ready`, on the first read or write.
@Suite struct PortTLSAfterReadyTests {

    @Test func tlsAlertAfterReadyIsARefusal() {
        guard case .tlsHandshakeFailed(let detail) = ATVFramedConnection.transferFailure(NWError.tls(-9825), afterData: false) else {
            Issue.record("expected tlsHandshakeFailed"); return
        }
        #expect(detail.contains("9825"))
    }

    @Test func resetMidSessionIsNotARefusal() {
        let error = NWError.posix(.ECONNRESET)
        guard case .connectionFailed(let detail) = ATVFramedConnection.transferFailure(error, afterData: true) else {
            Issue.record("expected connectionFailed"); return
        }
        #expect(detail == String(describing: error))
    }

    /// Once the TV has sent anything it accepted this Mac's certificate: a later TLS error
    /// must not read as "the TV forgot this Mac" (upstream PR #16).
    @Test func tlsErrorAfterTheTVHasSpokenIsADroppedSession() {
        let error = ATVFramedConnection.transferFailure(NWError.tls(-9806), afterData: true)
        guard case .connectionFailed = error else {
            Issue.record("expected connectionFailed"); return
        }
        #expect(TVConnectionText.message(for: error) != TVConnectionText.forgotten)
        #expect(!ATVReconnector.givesUp(after: error), "the link connects again by itself")
    }

    @Test func tlsAlertAfterReadyDoesNotLatchVoiceOff() {
        let error = ATVFramedConnection.transferFailure(NWError.tls(-9825), afterData: false)
        #expect(!ATVRemoteClient.shouldRetryWithoutVoice(after: error, voiceRequested: true, tlsEstablished: true))
    }

    @Test func tlsAlertAfterReadyReadsAsForgotten() {
        let error = ATVFramedConnection.transferFailure(NWError.tls(-9825), afterData: false)
        #expect(TVConnectionText.message(for: error) == TVConnectionText.forgotten)
    }
}

// MARK: - a connect that is stopped (upstream PR #16)

@Suite struct PortStoppedConnectTests {

    /// Choosing another TV cancels a connect in progress; a TV that went silent must not keep
    /// the remote waiting on it.
    @Test func switchingTVDuringASilentConnectDoesNotHang() async throws {
        let s = try makeStore(paired: ["a", "b"])
        let t = Transports(refuse: { _, _ in false }, silent: { _, host in host == "a" })
        let atv = makeFacade(s, t, waits: [])
        let first = Task { try await atv.connect(host: "a") }
        #expect(await waitUntil { t.all.count == 1 })
        try await Task.sleep(nanoseconds: 100_000_000)       // it waits on a read now
        let done = Flag(false)
        let second = Task { try await atv.connect(host: "b"); done.on = true }
        let ok = await waitUntil(3) { done.on }
        #expect(ok, "connecting to the second TV waited on the silent first one")
        guard ok else { return }                             // without the fix both stay stuck
        try await second.value
        await #expect(throws: ATVError.superseded) { try await first.value }
        #expect(atv.hasPairing(host: "a"))
    }

    @Test func aStoppedConnectDoesNotSwitchVoiceOff() async throws {
        let s = try makeStore(paired: ["a"])
        let t = Transports(refuse: { _, _ in false }, silent: { n, _ in n == 0 })
        let remote = ATVRemoteClient(store: s, enableVoice: true, transportFactory: { host, _ in t.make(host) })
        let connect = Task { try await remote.connect(host: "a") }
        #expect(await waitUntil { t.all.count == 1 })
        try await Task.sleep(nanoseconds: 100_000_000)
        connect.cancel()
        let ended = Flag(false)
        Task { _ = try? await connect.value; ended.on = true }
        #expect(await waitUntil(3) { ended.on })
        #expect(t.all.count == 1, "no second attempt without voice")
    }

    @Test func disconnectEndsTheOldSessionAndKeepsTheNewOne() async throws {
        let s = try makeStore(paired: ["a", "b"])
        let t = Transports { _, _ in false }
        let remote = ATVRemoteClient(store: s, transportFactory: { host, _ in t.make(host) })
        let atv = AndroidTVRemote(store: s, remote: remote, retryWaits: [])
        try await atv.connect(host: "a")
        await atv.disconnect(keeping: "a")
        #expect(await remote.isConnected)
        await atv.disconnect(keeping: "b")
        #expect(await remote.isConnected == false)
        try await atv.connect(host: "a")                     // chosen again: a new session
        #expect(await remote.connectedHost == "a")
        #expect(t.all.count == 2)
    }

    @Test func aKeyWaitingForTheOldTVIsDroppedByDisconnect() async throws {
        let s = try makeStore(paired: ["a"])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t, waits: [5], keyWait: 3)
        let old = Task { try await atv.connect(host: "a") }
        #expect(await waitUntil { await atv.waitingHost == "a" })
        let keyForA = Task { try await atv.pressKey(ATVKeyCode.dpadUp, host: "a") }
        #expect(await waitUntil { await atv.waitingKeys == 1 })
        await atv.disconnect(keeping: "b")
        await #expect(throws: ATVError.commandDropped) { try await keyForA.value }
        _ = try? await old.value
        #expect(t.all.count == 1, "the old TV isn't knocked on again")
    }

    @Test func thePairingFollowsTheTVToItsNewAddress() async throws {
        let s = try makeStore(paired: ["192.0.2.10"])
        let atv = makeFacade(s, Transports { _, _ in false })
        await atv.movePairing(from: "192.0.2.10", to: "192.0.2.20")
        #expect(atv.hasPairing(host: "192.0.2.20"))
        #expect(!atv.hasPairing(host: "192.0.2.10"), "whatever gets the old address isn't paired")
        await atv.movePairing(from: "192.0.2.30", to: "192.0.2.31")
        #expect(!atv.hasPairing(host: "192.0.2.31"), "no pairing to move")
    }
}

@Suite struct PortVolumeMessageBoundsTests {
    /// A level of 2^63 from the network used to trap (upstream PR #15).
    @Test func oversizedVolumeDoesNotCrash() throws {
        // remote_set_volume_level(50){ volume_max=100, volume_level=2^63 }
        let data = try #require(ATVHex.data("92030d30643880808080808080808001"))
        let msg = try ATVRemoteMessage.parse(data)
        #expect(msg.volume?.level == Int(ATVRemoteMessage.volumeCap))
        #expect(msg.volume?.max == 100)
    }
}

// MARK: - keys during a reconnect (as on Android 0.10.8)

@Suite struct PortKeyWaitTests {

    @Test func keysPressedDuringAShortReconnectWaitAndGoThrough() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n == 0 }
        let atv = makeFacade(s, t, waits: [0.3])           // well under the 2 s a key waits
        let first = Task { try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv") }
        #expect(await waitUntil { await atv.waitingHost == "tv" })
        try await atv.pressKey(ATVKeyCode.dpadDown, host: "tv")   // no error: it waited
        try await first.value
        #expect(t.sent.contains(key(ATVKeyCode.dpadUp)))
        #expect(t.sent.contains(key(ATVKeyCode.dpadDown)))
    }

    @Test func aKeyOlderThanTheWaitIsNotSentLate() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n == 0 }
        let atv = makeFacade(s, t, waits: [0.5], keyWait: 0.2)
        await #expect(throws: ATVError.commandDropped) { try await atv.pressKey(ATVKeyCode.home, host: "tv") }
        #expect(!t.sent.contains(key(ATVKeyCode.home)))
        #expect(TVConnectionText.message(for: ATVError.commandDropped) == nil, "nothing red for it")
    }

    @Test func aKeyDoesNotWaitForASilentHandshakePastItsDeadline() async throws {
        let s = try makeStore(paired: ["tv"])
        // refused once, then the retry gets through TLS and the TV says nothing (for now)
        let t = Transports(refuse: { n, _ in n == 0 }, silent: { n, _ in n == 1 })
        let remote = ATVRemoteClient(store: s, transportFactory: { host, _ in t.make(host) })
        let atv = AndroidTVRemote(store: s, remote: remote, retryWaits: [0.1], refusalMemory: 60,
                                  keyWait: 0.5, distrustAfter: 0, now: { Date() })
        let first = Task { try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv") }
        #expect(await waitUntil { await atv.waitingHost == "tv" })
        let started = Date()
        await #expect(throws: ATVError.commandDropped) { try await atv.pressKey(ATVKeyCode.dpadDown, host: "tv") }
        #expect(Date().timeIntervalSince(started) < 2, "not the 16 s of the handshake's own timeout")
        await #expect(throws: ATVError.commandDropped) { try await first.value }
        // the shared connect was not stopped: the TV answers now and the session comes up
        #expect(t.all.count == 2)
        t.all[1].t.pushHandshake()
        #expect(await waitUntil { await remote.isConnected })
        try await atv.pressKey(ATVKeyCode.dpadLeft, host: "tv")
        #expect(t.all.count == 2, "no new connect: the late handshake was the one")
        #expect(t.sent.contains(key(ATVKeyCode.dpadLeft)))
        #expect(!t.sent.contains(key(ATVKeyCode.dpadUp)) && !t.sent.contains(key(ATVKeyCode.dpadDown)))
    }

    @Test func aKeyForTheOldTVIsDroppedOnceAnotherIsChosen() async throws {
        let s = try makeStore(paired: ["a", "b"])
        let t = Transports { _, host in host == "a" }
        let atv = makeFacade(s, t, waits: [5, 5, 5], keyWait: 2)
        let old = Task { try await atv.connect(host: "a") }
        #expect(await waitUntil { await atv.waitingHost == "a" })
        let keyForA = Task { try await atv.pressKey(ATVKeyCode.dpadUp, host: "a") }
        try? await Task.sleep(nanoseconds: 100_000_000)  // the key is waiting for A's retry
        try await atv.pressKey(ATVKeyCode.home, host: "b")   // B chosen
        await #expect(throws: ATVError.commandDropped) { try await keyForA.value }
        _ = try? await old.value
        #expect(t.all.filter { $0.host == "a" }.count == 1, "A not knocked on again")
        try await atv.pressKey(ATVKeyCode.dpadDown)       // the last TV used is still B
        #expect(t.all.last?.host == "b")
        #expect(t.all.last?.t.sentMessages.contains(key(ATVKeyCode.dpadDown)) == true)
        #expect(!t.sent.contains(key(ATVKeyCode.dpadUp)))
    }

    /// As on Android `Atv.command` (MAX_PENDING = 3): a fourth key during a reconnect is dropped.
    @Test func atMostThreeKeysWaitForAReconnect() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n == 0 }
        let atv = makeFacade(s, t, waits: [1], keyWait: 3)
        let codes = [ATVKeyCode.dpadUp, ATVKeyCode.dpadDown, ATVKeyCode.dpadLeft]
        let first = Task { try await atv.pressKey(codes[0], host: "tv") }
        #expect(await waitUntil { await atv.waitingHost == "tv" })     // refused once: the retry waits
        let waiting = [first] + codes.dropFirst().map { c in Task { try await atv.pressKey(c, host: "tv") } }
        #expect(await waitUntil { await atv.waitingKeys == 3 })
        let started = Date()
        await #expect(throws: ATVError.commandDropped) { try await atv.pressKey(ATVKeyCode.home, host: "tv") }
        #expect(Date().timeIntervalSince(started) < 0.3, "dropped at once, not after waiting")
        #expect(TVConnectionText.message(for: ATVError.commandDropped) == nil, "nothing red for it")
        for w in waiting { try await w.value }
        for c in codes { #expect(t.sent.contains(key(c))) }
        #expect(!t.sent.contains(key(ATVKeyCode.home)))
        #expect(await atv.waitingKeys == 0)
        try await atv.pressKey(ATVKeyCode.home, host: "tv")     // connected again: keys go as usual
        #expect(t.sent.contains(key(ATVKeyCode.home)))
    }

    @Test func aKeyOnAnOpenSessionGoesAtOnce() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in false }
        let atv = makeFacade(s, t)
        try await atv.pressKey(ATVKeyCode.dpadUp, host: "tv")
        #expect(t.all.count == 1, "one session, no extra connect for a key")
    }
}


/// As on Android (`Atv.rejectedLong`): the pairing is forgotten only after the TV has refused
/// this Mac for over a minute; a TV waking up refuses for a few seconds.
@Suite struct PortDistrustTests {

    @Test func refusalsForAFewSecondsKeepThePairing() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in true }
        let atv = makeFacade(s, t, distrustAfter: 60)
        await #expect(throws: ATVError.reconnecting) { try await atv.connect(host: "tv") }
        #expect(t.all.count == 4, "first try + three retries")
        #expect(atv.hasPairing(host: "tv"), "not forgotten after a few seconds")
        #expect(TVConnectionText.remoteIsDown(ATVError.reconnecting), "so the link keeps reconnecting")
    }

    @Test func refusalsForLongerThanTheLimitDropThePairing() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in true }
        let clock = HandClock()
        let atv = makeFacade(s, t, distrustAfter: 0.3, now: { clock.now })
        await #expect(throws: ATVError.reconnecting) { try await atv.connect(host: "tv") }
        clock.advance(0.4)
        await #expect(throws: ATVError.tlsHandshakeFailed("-9825")) { try await atv.connect(host: "tv") }
        #expect(!atv.hasPairing(host: "tv"), "refused for longer than the limit: Pair with TV")
    }

    /// As on Android and the PC: a reset or a handshake cut short isn't "the TV forgot this Mac".
    @Test(arguments: ["-9806: connection closed via error", "POSIXErrorCode(rawValue: 54): Connection reset by peer"])
    func onlyAnAlertAboutTheCertificateDropsThePairing(detail: String) async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports(detail: detail, refuse: { _, _ in true })
        let clock = HandClock()
        let atv = makeFacade(s, t, distrustAfter: 0.3, now: { clock.now })
        for _ in 0..<3 {
            await #expect(throws: ATVError.reconnecting) { try await atv.connect(host: "tv") }
            clock.advance(40)
        }
        #expect(t.all.count == 12, "still retried 2 / 4 / 6 s each time")
        #expect(atv.hasPairing(host: "tv"))
    }

    @Test func whichFailuresNameTheCertificate() {
        #expect(AndroidTVRemote.namesCertificate(String(describing: NWError.tls(-9825))))
        #expect(AndroidTVRemote.namesCertificate(String(describing: NWError.tls(-9829))))
        #expect(!AndroidTVRemote.namesCertificate(String(describing: NWError.tls(-9806))))
        #expect(!AndroidTVRemote.namesCertificate(String(describing: NWError.posix(.ECONNRESET))))
        #expect(!AndroidTVRemote.namesCertificate(String(describing: NWError.posix(.EPIPE))))
        #expect(!AndroidTVRemote.namesCertificate(""))
    }

    @Test func aWorkingConnectEndsTheStreak() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { n, _ in n < 4 }           // four refusals, then the TV is up
        let clock = HandClock()
        let atv = makeFacade(s, t, distrustAfter: 0.3, now: { clock.now })
        await #expect(throws: ATVError.reconnecting) { try await atv.connect(host: "tv") }
        clock.advance(0.4)
        try await atv.connect(host: "tv")
        #expect(atv.hasPairing(host: "tv"))
    }
}


/// Seen on a real Android TV box: a letter typed 0.14 s after the one before left before the
/// TV's answer (its new text-field number) and went with the old number. Now it waits.
@Suite struct PortImeOrderTests {

    /// RemoteImeShowRequest with a new field number, as the TV sends after each edit.
    static func show(_ field: UInt64) -> Data {
        var w = ProtoWriter()
        w.message(22) { s in s.varint(1, 1); s.message(2) { o in o.varint(1, field) } }
        return w.data
    }

    @Test func theNextLetterWaitsForTheTVsNewFieldNumber() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in false }
        // a long wait: a busy machine may deliver the TV's answer late
        let remote = ATVRemoteClient(store: s, imeAnswerWait: 10, transportFactory: { host, _ in t.make(host) })
        let atv = AndroidTVRemote(store: s, remote: remote, retryWaits: [0.05], refusalMemory: 60,
                                  keyWait: AndroidTVRemote.defaultKeyWait, distrustAfter: 0, now: { Date() })
        try await atv.connect(host: "tv")
        let tv = t.all[0].t
        tv.push(Self.show(249))
        #expect(await waitUntil { await remote.imeFieldCounter == 249 })
        try await atv.sendText("c", host: "tv")
        Task { try? await Task.sleep(nanoseconds: 100_000_000); tv.push(Self.show(250)) }
        try await atv.sendText("a", host: "tv")        // must not go with 249
        let edits = tv.sentMessages.filter { $0.starts(with: [0xaa, 0x01]) }
        #expect(edits.count == 2)
        #expect(edits.last.map { $0.range(of: Data([0x10, 0xfa, 0x01])) != nil } == true, "field 250 (fa 01)")
    }

    /// Port: holding ⌫ was slow: each Del waited for the TV's answer. Dels now go one after
    /// another; the text after them waits for the answers to all of them (the TV renumbers its
    /// field after each Del, and text with an older number is dropped).
    @Test func delsGoAtOnceAndTheTextWaitsForAllTheirAnswers() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in false }
        let remote = ATVRemoteClient(store: s, imeAnswerWait: 10, transportFactory: { host, _ in t.make(host) })
        let atv = AndroidTVRemote(store: s, remote: remote, retryWaits: [0.05], refusalMemory: 60,
                                  keyWait: AndroidTVRemote.defaultKeyWait, distrustAfter: 0, now: { Date() })
        try await atv.connect(host: "tv")
        let tv = t.all[0].t
        tv.push(Self.show(300))
        #expect(await waitUntil { await remote.imeFieldCounter == 300 })
        let t0 = Date()
        for _ in 0..<3 { try await atv.pressKey(67, host: "tv") }
        #expect(Date().timeIntervalSince(t0) < 1, "no wait between Dels")
        Task {
            for f in UInt64(301)...303 {
                try? await Task.sleep(nanoseconds: 60_000_000)
                tv.push(Self.show(f))
            }
        }
        try await atv.sendText("x", host: "tv")
        let edits = tv.sentMessages.filter { $0.starts(with: [0xaa, 0x01]) }
        #expect(edits.last.map { $0.range(of: Data([0x10, 0xaf, 0x02])) != nil } == true, "field 303 (af 02), after the last Del's answer")
    }

    @Test func withoutAnAnswerTheLetterStillGoesAfterTheWait() async throws {
        let s = try makeStore(paired: ["tv"])
        let t = Transports { _, _ in false }
        let atv = makeFacade(s, t)
        try await atv.connect(host: "tv")
        let tv = t.all[0].t
        tv.push(Self.show(249))
        try await Task.sleep(nanoseconds: 50_000_000)
        try await atv.sendText("c", host: "tv")
        let t0 = Date()
        try await atv.sendText("a", host: "tv")        // the TV never answers: not lost, just late
        #expect(Date().timeIntervalSince(t0) < 1)
        #expect(tv.sentMessages.filter { $0.starts(with: [0xaa, 0x01]) }.count == 2)
    }
}

@Test func testsNeverWriteTheUsersLog() {
    #expect(ATVLog.underTests)
    #expect(!ATVLog.defaultURL.path.contains("/Library/Logs/"))
}

@Suite struct RefusedConnectionTests {
    /// Upstream #27: a TV that refuses connections for a moment cost 15 s.
    @Test func aRefusedConnectionFailsAtOnce() async {
        let c = ATVFramedConnection(host: "127.0.0.1", port: 1, identity: nil)      // nothing listens there
        let began = Date()
        do {
            try await c.start(timeout: 15)
            Issue.record("connected to nothing")
        } catch ATVError.connectionFailed {
        } catch {
            Issue.record("\(error)")
        }
        #expect(Date().timeIntervalSince(began) < 10)
        #expect(!ATVReconnector.givesUp(after: ATVError.connectionFailed("refused")))      // tried again soon
    }
}

/// A moved TV is found by its network card before its name (PC 4e95b4d).
@Suite struct MovedTVByCardTests {
    let old = DeviceInfo(ip: "192.0.2.5", name: "Samsung TV", model: "")
    let other = DeviceInfo(ip: "192.0.2.6", name: "Samsung TV", model: "")
    let it = DeviceInfo(ip: "192.0.2.7", name: "Samsung TV", model: "")

    @Test func byCardOverName() {
        let cards = ["192.0.2.5": "AA:BB:CC:00:11:22", "192.0.2.6": "aa:bb:cc:99:99:99", "192.0.2.7": "aa-bb-cc-00-11-22"]
        let r = DeviceMemory.merge(found: [other, it], known: [old], selected: old, mac: { cards[$0] })
        #expect(r.selected == it)
    }

    @Test func aNamesakeWithAnotherCardIsNotIt() {
        let cards = ["192.0.2.5": "aa:bb:cc:00:11:22", "192.0.2.6": "aa:bb:cc:99:99:99"]
        let r = DeviceMemory.merge(found: [other], known: [old], selected: old, mac: { cards[$0] })
        #expect(r.selected == old, "stays chosen, shown offline")
        #expect(r.devices.contains(old))
    }

    @Test func withoutCardsTheNameStillDecides() {
        let r = DeviceMemory.merge(found: [it], known: [old], selected: old)
        #expect(r.selected == it)
        let cards = ["192.0.2.5": "aa:bb:cc:00:11:22"]          // only the old card known
        #expect(DeviceMemory.merge(found: [it], known: [old], selected: old, mac: { cards[$0] }).selected == it)
    }
}

/// A moved Cast TV is found by its Cast id (the mDNS record's id=), after the card (PC same_device).
@Suite struct MovedTVByCastIDTests {
    let old = DeviceInfo(ip: "192.0.2.5", name: "Living room TV", model: "")
    let other = DeviceInfo(ip: "192.0.2.6", name: "Living room TV", model: "")
    let it = DeviceInfo(ip: "192.0.2.7", name: "Living room TV", model: "")

    @Test func byCastIDOverName() {
        let ids = ["192.0.2.5": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "192.0.2.6": "ffffffffffffffffffffffffffffffff",
                   "192.0.2.7": "0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9"]
        let r = DeviceMemory.merge(found: [other, it], known: [old], selected: old, castID: { ids[$0] })
        #expect(r.selected == it)
    }

    @Test func aNamesakeWithAnotherCastIDIsNotIt() {
        let ids = ["192.0.2.5": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "192.0.2.6": "ffffffffffffffffffffffffffffffff"]
        let r = DeviceMemory.merge(found: [other], known: [old], selected: old, castID: { ids[$0] })
        #expect(r.selected == old)
    }

    @Test func theCardDecidesFirst() {
        let cards = ["192.0.2.5": "aa:bb:cc:00:11:22", "192.0.2.7": "aa:bb:cc:00:11:22"]
        let ids = ["192.0.2.5": "0a1b2c3d4e5f60718293a4b5c6d7e8f9", "192.0.2.7": "ffffffffffffffffffffffffffffffff"]
        let r = DeviceMemory.merge(found: [it], known: [old], selected: old,
                                   mac: { cards[$0] }, castID: { ids[$0] })
        #expect(r.selected == it)
    }

    @Test func idsAreReadAsTheyComeAndBadOnesDropped() {
        #expect(CastIDBrowse.normalized("0A1B2C3D-4E5F-6071-8293-A4B5C6D7E8F9") == "0a1b2c3d4e5f60718293a4b5c6d7e8f9")
        #expect(CastIDBrowse.normalized("") == nil)
        #expect(CastIDBrowse.normalized("Living room") == nil)
        #expect(CastIDBrowse.normalized(nil) == nil)
    }

    @Test func theBookKeepsOneAddressPerID() {
        let d = UserDefaults(suiteName: "castid-\(UUID().uuidString)")!
        let book = CastIDBook(defaults: d)
        book.learn(["192.0.2.5": "a1b2c3d4e5f6", "192.0.2.6": "b1b2c3d4e5f6"])
        book.learn(["192.0.2.7": "a1b2c3d4e5f6"])                 // the first TV moved
        #expect(book.id(for: "192.0.2.5") == nil)
        #expect(book.id(for: "192.0.2.7") == "a1b2c3d4e5f6")
        #expect(book.id(for: "192.0.2.6") == "b1b2c3d4e5f6")
    }
}
