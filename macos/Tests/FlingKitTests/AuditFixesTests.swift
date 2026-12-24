// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// The macOS audit of 2026-12-21: commands to an LG whose socket is down, the remote coming back by
// itself, a dropped pairing mark after a restart, checks around the Mac's sleep, the bridge's spare
// ports, folders read off the main thread. Local simulators only, never a real TV.
import Foundation
import Network
import Testing
@testable import FlingKit

private func until(_ timeout: TimeInterval = 6, _ cond: @MainActor () -> Bool) async -> Bool {
    let end = Date().addingTimeInterval(timeout)
    while Date() < end {
        if await cond() { return true }
        try? await Task.sleep(for: .milliseconds(20))
    }
    return await cond()
}

private func withDefaults<T>(_ body: (UserDefaults) async throws -> T) async rethrows -> T {
    let name = "fling.audit.tests.\(UUID().uuidString)"
    let d = UserDefaults(suiteName: name)!
    defer { d.removePersistentDomain(forName: name) }
    return try await body(d)
}

private struct Silent: ProcessRunning {
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

// MARK: - an LG on 127.0.0.1

/// Takes connections and never says a word.
private final class BlackHole: @unchecked Sendable {
    let port: UInt16
    private let listener: NWListener
    private let taken = Locked<[NWConnection]>([])
    var count: Int { taken.get().count }

    init() async throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        let l = try NWListener(using: params), queue = DispatchQueue(label: "black-hole"), taken = self.taken
        l.newConnectionHandler = { c in taken.mutate { $0.append(c) }; c.start(queue: queue) }
        l.start(queue: queue)
        var p: UInt16 = 0
        for _ in 0..<250 where p == 0 {
            try await Task.sleep(for: .milliseconds(20))
            p = l.port?.rawValue ?? 0
        }
        listener = l
        port = p
    }
    func stop() { listener.cancel(); taken.get().forEach { $0.cancel() } }
}

/// ws:// side of an LG: takes the client key "k1", asks on its screen without it.
final class FakeLG: @unchecked Sendable {
    let port: UInt16
    /// Whether it says where its buttons go (this same server), and the buttons it got.
    let pointer = Locked(false)
    /// Another port for them, the pings answered, a socket closed as soon as it brings a button, "registered" held back.
    let pointerPort = Locked<UInt16?>(nil)
    let pongs = Locked(true)
    let pings = Locked(0)
    let dropsOnButton = Locked(false)
    let waits = Locked(false)
    private let kept = Locked<[([String: Any], NWConnection)]>([])
    func letIn() {
        waits.mutate { $0 = false }
        for (m, c) in kept.get() { answer(m, on: c) }
        kept.mutate { $0 = [] }
    }
    /// Only the buttons' socket (the second one) drops.
    func dropPointer() { connections.get().last?.cancel() }
    let buttons = Locked<[String]>([])
    let requests = Locked<[[String: Any]]>([])
    let connections = Locked<[NWConnection]>([])
    let powerState = Locked<String?>("Active")
    private let listener: NWListener
    private let queue = DispatchQueue(label: "fake-lg")

    init() async throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        params.defaultProtocolStack.applicationProtocols.insert(NWProtocolWebSocket.Options(), at: 0)
        let l = try NWListener(using: params)
        listener = l
        let me = Locked<FakeLG?>(nil)
        l.newConnectionHandler = { me.get()?.accept($0) }
        l.start(queue: queue)
        var p: UInt16 = 0
        for _ in 0..<250 where p == 0 {
            try await Task.sleep(for: .milliseconds(20))
            p = l.port?.rawValue ?? 0
        }
        port = p
        me.mutate { $0 = self }
    }

    private func accept(_ c: NWConnection) {
        connections.mutate { $0.append(c) }
        c.start(queue: queue)
        read(c)
    }

    private func read(_ c: NWConnection) {
        c.receiveMessage { [weak self] data, context, _, error in
            guard let self, error == nil else { return }
            let meta = context?.protocolMetadata(definition: NWProtocolWebSocket.definition) as? NWProtocolWebSocket.Metadata
            if meta?.opcode == .ping {
                self.pings.mutate { $0 += 1 }
                if self.pongs.get() {
                    let pong = NWConnection.ContentContext(identifier: "pong", metadata: [NWProtocolWebSocket.Metadata(opcode: .pong)])
                    c.send(content: data, contentContext: pong, isComplete: true, completion: .idempotent)
                }
            } else if let data, let m = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
                self.requests.mutate { $0.append(m) }
                self.answer(m, on: c)
            } else if let data, case let s = String(decoding: data, as: UTF8.self), s.hasPrefix("type:button") {
                self.buttons.mutate { $0.append(s) }
                if self.dropsOnButton.get() { c.cancel(); return }
            }
            self.read(c)
        }
    }

    private func answer(_ m: [String: Any], on c: NWConnection) {
        let id = m["id"] as? String ?? ""
        if m["type"] as? String == "register" {
            if waits.get() { kept.mutate { $0.append((m, c)) }; return }
            let key = (m["payload"] as? [String: Any])?["client-key"] as? String
            if key == "k1" { say(["type": "registered", "id": id, "payload": ["client-key": "k1"]], on: c) }
            else { say(["type": "response", "id": id, "payload": ["pairingType": "PROMPT"]], on: c) }
        } else if m["uri"] as? String == NetTVProto.uriPointer, pointer.get() {
            say(["type": "response", "id": id, "payload": ["socketPath": "ws://127.0.0.1:\(pointerPort.get() ?? port)/ptr"]], on: c)
        } else if m["uri"] as? String == NetTVProto.uriPowerState {
            if let s = powerState.get() { say(["type": "response", "id": id, "payload": ["state": s]], on: c) }
            else { say(["type": "error", "id": id, "error": "404 no such service or method"], on: c) }
        }
    }

    private func say(_ obj: [String: Any], on c: NWConnection) {
        let ctx = NWConnection.ContentContext(identifier: "text", metadata: [NWProtocolWebSocket.Metadata(opcode: .text)])
        c.send(content: try! JSONSerialization.data(withJSONObject: obj), contentContext: ctx, isComplete: true,
               completion: .contentProcessed { _ in })
    }

    var uris: [String] { requests.get().compactMap { $0["uri"] as? String } }
    func payloads(_ uri: String) -> [[String: Any]] {
        requests.get().filter { $0["uri"] as? String == uri }.map { $0["payload"] as? [String: Any] ?? [:] }
    }
    /// The socket drops, the TV stays.
    func dropAll() { connections.get().forEach { $0.cancel() }; connections.mutate { $0 = [] } }
    func stop() { listener.cancel(); dropAll() }
}

@MainActor
@Suite(.serialized)
struct LGLinkDownTests {
    private let ip = "127.0.0.1"

    private func hub(_ d: UserDefaults, port: Int, key: String? = "k1") -> NetTVHub {
        if let key { d.set([ip: key], forKey: NetTVHub.keysKey) }
        let h = NetTVHub(defaults: d, vault: nil, webosPorts: (1, port))
        h.remember([NetTV(kind: .webos, ip: ip, name: "Demo LG", model: "LG")])
        return h
    }

    /// Up, then the TV drops the socket.
    private func dropped(_ h: NetTVHub, _ tv: FakeLG) async {
        h.select(ip: ip)
        #expect(await until { h.ready })
        tv.dropAll()
        #expect(await until { h.state == .error })
        tv.requests.mutate { $0 = [] }
    }

    @Test func textVolumeAndEnterConnectAndArriveInOrder() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            h.text("a")
            h.text("b")
            h.setVolume(10)
            h.setVolume(12)
            h.key(66)
            #expect(await until { tv.uris.contains(NetTVProto.uriEnter) })
            #expect(tv.payloads(NetTVProto.uriText).compactMap { $0["text"] as? String } == ["a", "b"])
            #expect(tv.payloads(NetTVProto.uriSetVolume).compactMap { $0["volume"] as? Int } == [12], "the newest level only")
        }
    }

    @Test func offConnectsAndTurnsOffATVThatIsOn() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            h.powerOff()
            #expect(await until { tv.uris.contains(NetTVProto.uriOff) })
        }
    }

    @Test func offNeverGoesToATVThatSleeps() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            tv.powerState.mutate { $0 = "Active Standby" }
            h.powerOff()
            #expect(await until { tv.uris.contains(NetTVProto.uriPowerState) })
            try await Task.sleep(for: .milliseconds(300))
            #expect(!tv.uris.contains(NetTVProto.uriOff), "it would turn it on")
        }
    }

    @Test func offGoesToAnOlderTVThatDoesNotSay() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            tv.powerState.mutate { $0 = nil }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            h.powerOff()
            #expect(await until { tv.uris.contains(NetTVProto.uriOff) })
        }
    }

    /// An "off" that never reached the TV doesn't hold back the next one for 15 s.
    @Test func anOffThatDidNotGoIsNotCounted() async throws {
        try await withDefaults { d in
            let h = hub(d, port: 1)                      // nobody there
            h.select(ip: ip)
            #expect(await until { h.state == .error })
            h.powerOff()
            #expect(h.state == .connecting)
            #expect(await until { h.state == .error })
            h.powerOff()
            #expect(h.state == .connecting, "tried again, not swallowed")
        }
    }

    @Test func withoutAKeyNothingIsAskedOnTheTV() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port), key: nil)
            h.select(ip: ip)                             // chosen by the person: it asks
            #expect(await until { h.state == .waiting })
            tv.dropAll()
            #expect(await until { h.state == .error })
            tv.requests.mutate { $0 = [] }
            h.text("a"); h.setVolume(5); h.key(19); h.powerOff()
            #expect(!h.linkUpAgain())
            try await Task.sleep(for: .milliseconds(300))
            #expect(tv.requests.get().isEmpty && h.state == .error)
        }
    }

    @Test func theTVBackOnTheNetworkBringsTheRemoteBack() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()))
            state.enableNetTV(h)
            state.selectedDevice = DeviceInfo(ip: ip, name: "Demo LG", model: "LG")
            await dropped(h, tv)
            state.remoteBack()
            #expect(await until { h.ready })
            tv.dropAll()
            #expect(await until { h.state == .error })
            await state.pressTVKeyUnpaired(19)           // the key itself brings it back too
            #expect(state.lastError != TVConnectionText.notPaired)
            #expect(await until { h.ready })
        }
    }

    /// An LG that answers all along and whose remote dropped (a socket found dead): back by itself, not at every check.
    @Test func aDroppedRemoteComesBackWhileTheTVAnswers() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            #expect(!h.linkDroppedAgain(), "none is chosen")
            await dropped(h, tv)
            let t = Date()
            #expect(h.linkDroppedAgain(now: t))
            #expect(!h.linkDroppedAgain(now: t.addingTimeInterval(1)), "one at a time")
            #expect(await until { h.ready })
            tv.dropAll()                                 // let in and dropped at once: still not at every check
            #expect(await until { h.state == .error })
            #expect(!h.linkDroppedAgain(now: t.addingTimeInterval(10)))
            #expect(h.linkDroppedAgain(now: t.addingTimeInterval(31)))
            #expect(await until { h.ready })
        }
        try await withDefaults { d in
            let h = hub(d, port: 1)                      // it was never up: nothing to bring back
            h.select(ip: ip)
            #expect(await until { h.state == .error })
            #expect(!h.linkDroppedAgain())
        }
    }

    /// Mini apps and the desktop remotes hear whether the key arrived.
    @Test func aKeyWaitedForSaysWhetherItArrived() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            #expect(await h.pressed(66), "the link came back for it")
            #expect(await until { tv.uris.contains(NetTVProto.uriEnter) })
            // this one never says where its buttons go: no "sent" for them, and none kept for later
            #expect(await h.pressed(19, within: 0.4) == false)
            tv.stop()
            #expect(await until { h.state == .error })
            #expect(await h.pressed(66, within: 0.6) == false)
        }
    }

    /// Two buttons while the link is down: only the newest goes, and only that one is told "sent".
    @Test func aButtonReplacedByANewerOneIsNotToldAsSent() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            tv.pointer.mutate { $0 = true }
            let h = hub(d, port: Int(tv.port))
            await dropped(h, tv)
            async let first = h.pressed(19)
            while h.state != .connecting && h.state != .ready { await Task.yield() }
            async let second = h.pressed(20)
            let told = await [first, second]
            #expect(told == [false, true])
            #expect(await until { !tv.buttons.get().isEmpty })
            #expect(tv.buttons.get() == [NetTVProto.webosButton("DOWN")])
            #expect(await h.pressed(21))                 // the link is up now
            #expect(await until { tv.buttons.get().last == NetTVProto.webosButton("LEFT") })
            #expect(await h.pressed(9999) == false, "no such button on an LG")
        }
    }

    /// The buttons' socket is lost while the TV stays: a button that didn't go waits for the next one...
    @Test func aButtonAfterItsSocketIsGoneGoesByTheNextOne() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            tv.pointer.mutate { $0 = true }
            let h = hub(d, port: Int(tv.port))
            h.select(ip: ip)
            #expect(await until { h.ready && tv.pings.get() >= 2 })
            tv.dropPointer()
            try await Task.sleep(for: .milliseconds(200))
            #expect(await h.pressed(19))
            #expect(await until { tv.buttons.get() == [NetTVProto.webosButton("UP")] })
        }
    }

    /// ... and one that did go is told as unknown ("not sent"), not given twice.
    @Test func aButtonWhoseSocketClosedOnItIsNotGivenTwice() async throws {
        try await withDefaults { d in
            let tv = try await FakeLG()
            defer { tv.stop() }
            tv.pointer.mutate { $0 = true }
            let h = hub(d, port: Int(tv.port))
            h.select(ip: ip)
            #expect(await until { h.ready && tv.pings.get() >= 2 })
            try await Task.sleep(for: .milliseconds(200))        // its answers are here
            tv.pongs.mutate { $0 = false }
            tv.dropsOnButton.mutate { $0 = true }
            let start = ContinuousClock.now
            #expect(await h.pressed(19) == false)
            #expect(ContinuousClock.now - start < .seconds(2), "the closed socket tells, not the time limit")
            tv.dropsOnButton.mutate { $0 = false }
            try await Task.sleep(for: .seconds(2.5))             // the TV may be asked for a new socket by now
            #expect(tv.buttons.get() == [NetTVProto.webosButton("UP")])
        }
    }

    /// A button stuck in a socket that never opened: after "not sent" it doesn't go by the next one. The panel's own does.
    @Test func aButtonThatFailedLateDoesNotComeBack() async throws {
        for panel in [false, true] {
            try await withDefaults { d in
                let tv = try await FakeLG(), hole = try await BlackHole()
                defer { tv.stop(); hole.stop() }
                tv.pointer.mutate { $0 = true }
                tv.pointerPort.mutate { $0 = hole.port }
                let h = hub(d, port: Int(tv.port))
                h.select(ip: ip)
                #expect(await until { h.ready && hole.count > 0 })
                if panel { h.key(19) } else { #expect(await h.pressed(19, within: 0.3) == false) }
                try await Task.sleep(for: .seconds(2.1))         // a socket is asked for at most every 2 s
                tv.pointerPort.mutate { $0 = nil }
                hole.stop()                                      // only now the button fails
                if panel {
                    #expect(await until { tv.buttons.get() == [NetTVProto.webosButton("UP")] })
                } else {
                    try await Task.sleep(for: .milliseconds(700))
                    #expect(tv.buttons.get().isEmpty)
                    #expect(await h.pressed(20))
                    #expect(await until { tv.buttons.get() == [NetTVProto.webosButton("DOWN")] })
                }
            }
        }
    }

    /// Enter that gave up takes only itself away: the panel's Enter still goes.
    @Test func thePanelsEnterStaysWhenAMiniAppsGivesUp() async throws {
        for (code, uri) in [(Int32(66), NetTVProto.uriEnter), (67, NetTVProto.uriDelete)] {
            try await withDefaults { d in
                let tv = try await FakeLG()
                defer { tv.stop() }
                tv.waits.mutate { $0 = true }
                let h = hub(d, port: Int(tv.port))
                h.select(ip: ip)
                #expect(await until { !tv.requests.get().isEmpty })
                async let mini = h.pressed(code, within: 0.4)
                try await Task.sleep(for: .milliseconds(100))
                h.key(code)
                let told = await mini
                #expect(!told)
                tv.letIn()
                #expect(await until { tv.uris.contains(uri) })
                try await Task.sleep(for: .milliseconds(200))
                #expect(tv.uris.filter { $0 == uri }.count == 1)
            }
        }
    }

    /// HTTP TVs: a key whose turn came too late doesn't go after "not sent"; what is read after a key isn't waited for.
    @Test func aKeyBehindASlowCommand() async throws {
        try await withDefaults { d in
            let h = NetTVHub(defaults: d, vault: nil, webosPorts: (1, 1))
            let roku = NetTV(kind: .roku, ip: ip, name: "Demo Roku", model: "Roku")
            h.remember([roku])
            h.select(ip: ip, asking: false)
            #expect(await until { h.state == .error })   // nobody there
            try await Task.sleep(for: .seconds(3.1))     // a TV that has just not answered takes nothing for 3 s
            #expect(h.send(roku) { try await Task.sleep(for: .milliseconds(600)) })
            #expect(await h.pressed(19, within: 0.2) == false)
            await h.flushSending(ip)
            #expect(h.ready, "the key would have found nobody and taken the remote down")

            let start = ContinuousClock.now
            #expect(h.send(roku, {}, then: { try? await Task.sleep(for: .seconds(2)) }))
            #expect(try await h.lastSent?.value == true)
            #expect(ContinuousClock.now - start < .seconds(1.5))
            h.select(ip: nil)
        }
    }

    @Test func whichTVsConnectByThemselves() async {
        await withDefaults { d in
            let h = NetTVHub(defaults: d, vault: nil, webosPorts: (1, 1))
            for (kind, asksNothing) in [(NetTVKind.webos, false), (.firetv, false), (.dlna, true), (.kodi, true),
                                        (.roku, true), (.philips, true), (.viera, true)] {
                h.remember([NetTV(kind: kind, ip: ip, name: "TV", model: "")])
                h.select(ip: ip)
                #expect(h.asksNothing == asksNothing, "\(kind)")
                h.forget(ip: ip)
            }
        }
    }

    @Test func offThatMayHaveArrivedStillCounts() {
        #expect(NetTVHub.neverArrived(URLError(.cannotConnectToHost)))
        #expect(NetTVHub.neverArrived(NetTVNet.Refused(status: 403)))
        #expect(!NetTVHub.neverArrived(URLError(.timedOut)))
        #expect(!NetTVHub.neverArrived(URLError(.networkConnectionLost)))
    }
}

// MARK: - the pairing mark

/// Holds a connection until the test lets it go: no clock, so a slow machine changes nothing.
private actor Hold {
    private var waiting: [CheckedContinuation<Void, Never>] = []
    private var free = 0
    func wait() async {
        if free > 0 { free -= 1; return }
        await withCheckedContinuation { waiting.append($0) }
    }
    /// One connection: the one that waits, else the next one.
    func letGo() { if waiting.isEmpty { free += 1 } else { waiting.removeFirst().resume() } }
}

/// A TV that takes this Mac's certificate (`.accepts`), refuses it, or doesn't answer.
private final class OneTV: ATVTransporting, @unchecked Sendable {
    enum Mode { case accepts, refuses, silent, silentAfter(Hold) }
    private let mode: Mode
    private var frames: [Data]
    private let lock = NSLock()
    private var waiter: CheckedContinuation<Data, Error>?

    init(_ mode: Mode) {
        self.mode = mode
        var w = ProtoWriter()
        w.message(1) { c in c.varint(1, 0x26F) }
        frames = [w.data, ATVHex.data("1200")!, ATVHex.data("c202020801")!]
    }
    func start() async throws {
        switch mode {
        case .accepts: return
        case .refuses: throw ATVError.tlsHandshakeFailed("-9825: misc. bad certificate")
        case .silent: throw ATVError.connectionTimeout
        case .silentAfter(let hold):
            await hold.wait()
            throw ATVError.connectionTimeout
        }
    }
    func send(_ message: Data) async throws {}
    func receiveMessage() async throws -> Data {
        try await withCheckedThrowingContinuation { c in
            lock.lock(); defer { lock.unlock() }
            if frames.isEmpty { waiter = c } else { c.resume(returning: frames.removeFirst()) }
        }
    }
    func cancel() {
        lock.lock(); let w = waiter; waiter = nil; lock.unlock()
        w?.resume(throwing: ATVError.connectionClosed)
    }
}

@MainActor
@Suite struct DroppedMarkTests {
    private func folder() throws -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-audit-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        for name in ["atv-identity.p12", "atv-client-cert.der"] { try Data().write(to: dir.appendingPathComponent(name)) }
        return dir
    }

    /// As after a restart: a new store and remote on the same folder.
    private func restarted(_ dir: URL, _ mode: OneTV.Mode, tries: Locked<Int>) -> AppState {
        let store = ATVCertificateStore(directory: dir, vault: KeyVault(directory: dir))
        let client = ATVRemoteClient(store: store, transportFactory: { _, _ in tries.mutate { $0 += 1 }; return OneTV(mode) })
        let atv = AndroidTVRemote(store: store, remote: client, retryWaits: [0.01], refusalMemory: 0)
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()), atv: atv)
        state.selectedDevice = DeviceInfo(ip: "192.0.2.10", name: "Demo Box", model: "")
        state.refreshTVPairedState()
        return state
    }

    @Test func aRestartStillFindsOutThatTheTVTrustsThisMac() async throws {
        let dir = try folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let vault = KeyVault(directory: dir)
        vault.setPaired("192.0.2.10", true)
        vault.setPaired("192.0.2.10", false)
        let tries = Locked(0)
        let state = restarted(dir, .accepts, tries: tries)
        #expect(!state.tvPaired)
        state.tryDroppedPairing("192.0.2.10")
        #expect(await until { state.tvPaired })
        #expect(KeyVault(directory: dir).pairedHosts() == ["192.0.2.10"])
    }

    @Test func aTVThatStillRefusesIsAskedOnceAndQuietly() async throws {
        let dir = try folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let vault = KeyVault(directory: dir)
        vault.setPaired("192.0.2.10", true)
        vault.setPaired("192.0.2.10", false)
        let tries = Locked(0)
        let state = restarted(dir, .refuses, tries: tries)
        for _ in 0..<3 {
            state.tryDroppedPairing("192.0.2.10")
            try await Task.sleep(for: .milliseconds(150))
        }
        #expect(await until { state.quietTries["192.0.2.10"] == AppState.maxQuietTries }, "its no is remembered")
        #expect(tries.get() == 1)
        #expect(state.lastError == nil && !state.tvPaired)
    }

    /// Two checks close together: the second one neither starts nor counts another attempt.
    @Test func oneQuietAttemptAtATime() async throws {
        let dir = try folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let vault = KeyVault(directory: dir)
        vault.setPaired("192.0.2.10", true)
        vault.setPaired("192.0.2.10", false)
        let tries = Locked(0), hold = Hold()
        let state = restarted(dir, .silentAfter(hold), tries: tries)
        for _ in 0..<3 { state.tryDroppedPairing("192.0.2.10") }
        #expect(await until { tries.get() == 1 })
        state.tryDroppedPairing("192.0.2.10")
        try await Task.sleep(for: .milliseconds(100))
        #expect(state.quietTries["192.0.2.10"] == 1)
        #expect(tries.get() == 1)
        // it ended without an answer: the next check may try again, once
        await hold.letGo()
        #expect(await until { state.tryDroppedPairing("192.0.2.10"); return tries.get() == 2 })
        #expect(state.quietTries["192.0.2.10"] == 2)
        await hold.letGo()
    }

    @Test func aTVNeverPairedIsNotKnockedOn() async throws {
        let dir = try folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let tries = Locked(0)
        let state = restarted(dir, .accepts, tries: tries)
        state.tryDroppedPairing("192.0.2.10")
        try await Task.sleep(for: .milliseconds(100))
        #expect(tries.get() == 0)
    }

    @Test func onlyATVsNoTakesTheTailnetMarkAway() {
        #expect(AppState.saysNothingAboutPairing(ATVError.connectionTimeout))
        #expect(AppState.saysNothingAboutPairing(ATVError.connectionFailed("x")))
        #expect(!AppState.saysNothingAboutPairing(ATVError.tlsHandshakeFailed("-9825")))
        #expect(!AppState.saysNothingAboutPairing(ATVError.reconnecting))
        #expect(!AppState.saysNothingAboutPairing(ATVError.notPaired))
    }

    @Test func aRemovedTVDoesNotComeBackAfterARestart() async throws {
        try await withDefaults { d in
            let memory = DeviceMemory(defaults: d)
            let tv = DeviceInfo(ip: "100.64.0.9", name: "Away", model: "Tailscale")
            let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()))
            state.deviceMemory = memory
            state.devices = [tv]
            state.selectedDevice = tv
            state.saveDeviceMemory()
            #expect(memory.load().selected?.ip == tv.ip)
            state.removeTailnetTV(ip: tv.ip)             // the only TV: none is chosen after it
            #expect(memory.load().selected == nil && memory.load().known.isEmpty)
        }
    }
}

// MARK: - checks and the Mac's sleep

@Suite struct CheckGateTests {
    @Test func missesAroundASleepDoNotCount() {
        var g = CheckGate()
        #expect(g.missesCount(now: 100))
        let before = g.epoch
        g.sleeps(now: 100)
        #expect(!g.missesCount(now: 101))
        #expect(g.missesCount(now: 161), "a sleep that never came doesn't silence it for good")
        g.wakes(now: 102)
        #expect(!g.missesCount(now: 111) && g.missesCount(now: 112))
        #expect(g.epoch != before, "a check begun before the sleep is void")
    }

    @Test func withoutTheMacsNetworkNothingCounts() {
        var g = CheckGate()
        let same = g.network(up: true, now: 0), lost = g.network(up: false, now: 0)
        #expect(!same && lost)
        #expect(!g.missesCount(now: 1_000))
        let back = g.network(up: true, now: 1_000)
        #expect(back)
        #expect(!g.missesCount(now: 1_005) && g.missesCount(now: 1_010))
    }

    @Test func aCheckThatSaysNothingStartsTheCountOver() {
        var w = TVLinkWatch()
        _ = w.observe(host: "tv", online: true)
        #expect(w.observe(host: "tv", online: false) == nil)
        #expect(w.observe(host: "tv", online: nil) == nil)
        #expect(w.observe(host: "tv", online: false) == nil, "one miss before the sleep, one after")
        #expect(w.link == .up)
        #expect(w.observe(host: "tv", online: false) == .lost)
    }

    @MainActor private func away() -> (AppState, String) {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()))
        let tv = DeviceInfo(ip: "192.0.2.44", name: "TV", model: "")
        state.devices = [tv]
        state.selectedDevice = tv
        state.reach = { _, _ in false }
        return (state, tv.ip)
    }

    @MainActor @Test func aTVMissedRightAfterWakingIsNotAway() async {
        #expect(CheckGate.settle == 10, "the program's own quiet time")
        var (state, ip) = away(), inTime = false
        for _ in 0..<20 where !inTime {                 // a Mac too busy for two checks in the quiet time: once more
            (state, ip) = away()
            let woke = CheckGate.uptime
            state.checkGate.wakes()
            await state.checkOnline(force: true)
            await state.checkOnline(force: true)
            inTime = CheckGate.uptime - woke < 10
        }
        #expect(inTime && state.tvOnline[ip] == nil && state.lastCheck[ip] == nil)
        state.checkGate = CheckGate()
        await state.checkOnline(force: true)
        await state.checkOnline(force: true)
        #expect(state.tvOnline[ip] == false && state.lastCheck[ip] == false)
    }

    @MainActor @Test func aCheckTheMacSleptThroughIsVoid() async {
        let (state, ip) = away()
        state.reach = { _, _ in try? await Task.sleep(for: .milliseconds(200)); return false }
        let check = Task { await state.checkOnline(force: true) }
        try? await Task.sleep(for: .milliseconds(50))
        state.checkGate.sleeps()
        state.checkGate = CheckGate()                    // even with nothing left of the grace…
        state.checkGate.sleeps(now: -100)                // …the epoch has moved on
        state.checkGate.wakes(now: -100)
        await check.value
        #expect(state.lastCheck[ip] == nil && state.onlineChecks == 0)
    }

    @MainActor @Test func withoutTheMacsNetworkTheTVIsAwayButNotLost() async {
        let (state, ip) = away()
        state.macNetwork(up: false)
        await state.checkOnline(force: true)
        #expect(state.tvOnline[ip] == false, "the dot is honest")
        #expect(state.lastCheck[ip] == nil, "no notification from it")
    }

    /// The remote's session is up: it hears from the TV every few seconds, a lost knock isn't "away".
    @MainActor @Test func aTVWithALiveSessionIsNotAway() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-audit-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        for name in ["atv-identity.p12", "atv-client-cert.der"] { try Data().write(to: dir.appendingPathComponent(name)) }
        let store = ATVCertificateStore(directory: dir)
        store.recordPairedHost("192.0.2.44")
        let client = ATVRemoteClient(store: store, transportFactory: { _, _ in OneTV(.accepts) })
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()), atv: AndroidTVRemote(store: store, remote: client))
        let tv = DeviceInfo(ip: "192.0.2.44", name: "TV", model: "")
        state.devices = [tv]
        state.selectedDevice = tv
        state.refreshTVPairedState()
        state.reach = { _, _ in false }
        state.watchATVEvents()
        try await Task.sleep(for: .milliseconds(100))    // subscribed: this TV answers at once, a real one doesn't
        await state.connectTV()
        #expect(await until { state.tvLinkPhase == .up })
        await state.checkOnline(force: true)
        await state.checkOnline(force: true)
        #expect(state.tvOnline[tv.ip] == true && state.lastCheck[tv.ip] == true)
        state.atvLink.stop()
        await state.checkOnline(force: true)
        await state.checkOnline(force: true)
        #expect(state.tvOnline[tv.ip] == false)
    }

    @Test func oneLostKnockIsNotNoRemote() {
        var g = RemotePortGuess()
        g.heard(.silent, tvAnswers: true, now: 0)
        g.heard(.silent, tvAnswers: true, now: 2)
        #expect(g.has == nil && g.wantsKnock(now: 2))
        g.heard(.silent, tvAnswers: true, now: 4)
        #expect(g.has == false && !g.wantsKnock(now: 10) && g.wantsKnock(now: 64))
        g.heard(.open, tvAnswers: true, now: 64)
        #expect(g.has == true && !g.wantsKnock(now: 1_000))
        var c = RemotePortGuess()                        // a Chromecast
        c.heard(.refused, tvAnswers: true, now: 0)
        #expect(c.has == false)
        var off = RemotePortGuess()
        for i in 0..<5 { off.heard(.silent, tvAnswers: false, now: Double(i)) }
        #expect(off.has == nil, "off: it says nothing about what it has")
    }

    @Test func aClosedPortIsRefusedNotSilent() async {
        #expect(await TVReachability.ask(host: "127.0.0.1", port: 1, timeout: 1) == .refused)
    }
}

// MARK: - keys, the queue, the bridge

@Suite struct AuditKeysTests {
    @Test func aKeyTheTVCannotDoStaysTheMacs() {
        #expect(!MediaKey.next.works(remote: false, queue: false) && !MediaKey.previous.works(remote: false, queue: false))
        #expect(MediaKey.next.works(remote: false, queue: true) && MediaKey.next.works(remote: true, queue: false))
        #expect(!MediaKey.mute.works(remote: false, queue: true) && MediaKey.mute.works(remote: true, queue: false))
        #expect(MediaKey.volumeUp.works(remote: false, queue: false) && MediaKey.playPause.works(remote: false, queue: false))
        var r = MediaKeyRouter()
        let down = MediaKeyEvent(key: .mute, down: true, isRepeat: false), up = MediaKeyEvent(key: .mute, down: false, isRepeat: false)
        #expect(r.decide(down, enabled: true, tvChosen: true, works: false, modifiers: false, now: 0) == .passThrough)
        #expect(r.decide(up, enabled: true, tvChosen: true, works: false, modifiers: false, now: 0.1) == .passThrough)
    }

    @MainActor @Test func aHeldShortcutStopsWhenTheShortcutsChange() async throws {
        let k = KeyRepeater(delay: .milliseconds(10), every: .milliseconds(10))
        let fired = Locked(0)
        k.hold("vol_up") { fired.mutate { $0 += 1 } }
        #expect(await until { fired.get() >= 2 })
        k.release("vol_down")
        #expect(k.heldID == "vol_up", "another key's release")
        k.stop()
        try await Task.sleep(for: .milliseconds(30))
        let after = fired.get()
        try await Task.sleep(for: .milliseconds(150))
        #expect(fired.get() == after)
    }

    private final class NoCatt: QueueLaunching {
        final class Child: QueueProcess { func kill() {} }
        func launch(_ executable: String, _ args: [String], direct: String?, onLine: @escaping @Sendable (String) -> Void,
                    onExit: @escaping @Sendable (Int32) -> Void) throws -> QueueProcess { Child() }
    }

    @MainActor @Test func foldersAreReadOffTheMainThreadAndTheLastPickWins() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-audit-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        for sub in ["a", "b"] {
            try FileManager.default.createDirectory(at: dir.appendingPathComponent(sub), withIntermediateDirectories: true)
            for i in 1...3 { try Data().write(to: dir.appendingPathComponent("\(sub)/\(sub)\(i).jpg")) }
        }
        let q = MediaQueue(launcher: NoCatt())
        let tv = Locked<String?>("192.0.2.1")
        q.device = { tv.get() }
        q.send(paths: [dir.appendingPathComponent("a").path])
        #expect(q.count == 0, "returns before the folder is read")
        q.startSlideshow(folder: dir.appendingPathComponent("b").path)
        await q.flushScan()
        #expect(q.items.map { ($0.src as NSString).lastPathComponent } == ["b1.jpg", "b2.jpg", "b3.jpg"])
        #expect(q.isSlideshow)
        q.stop()
        q.send(paths: [dir.appendingPathComponent("a").path])
        q.stop()
        try await Task.sleep(for: .milliseconds(200))
        #expect(q.count == 0, "stopped while the folder was being read")
        q.send(paths: [dir.appendingPathComponent("a").path])
        tv.mutate { $0 = "192.0.2.2" }
        await q.flushScan()
        #expect(q.count == 0, "another TV was chosen meanwhile")
    }
}

@Suite(.serialized) struct BridgePortTests {
    private func bridge(_ port: UInt16, fixed: Bool = false) -> BrowserBridge {
        BrowserBridge(port: port, fixed: fixed) { _, _ in ["ok": true] }
    }

    @Test func aBusyPortMovesTheBridgeToTheNextOne() async throws {
        let first = bridge(47_640), second = bridge(47_640)
        #expect(await first.start() == nil)
        defer { first.stop(); second.stop() }
        #expect(first.port == 47_640)
        #expect(await second.start() == nil)
        #expect(second.port == 47_641)
        // it answers under its own port (the Host check follows it)
        let (_, r) = try await URLSession.shared.data(from: URL(string: "http://127.0.0.1:47641/v1/ping")!)
        #expect((r as? HTTPURLResponse)?.statusCode == 200)
    }

    @Test func aPortSetByHandIsUsedAloneAndABusyOneIsSaid() async throws {
        let first = bridge(47_655), second = bridge(47_655, fixed: true)
        #expect(await first.start() == nil)
        defer { first.stop(); second.stop() }
        let why = try #require(await second.start())
        #expect(why.contains("47655"))
        #expect(second.port == 47_655)
    }
}
