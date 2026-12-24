// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//
// Port: the panel as a person walks through it: a TV removed, moved, woken, paired, chosen among namesakes.
import Foundation
import Network
import Testing
@testable import FlingKit

/// catt whose `status` takes a while, as with a TV that is off.
private final class SlowCatt: ProcessRunning, @unchecked Sendable {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        if args.contains("status") { Thread.sleep(forTimeInterval: 1.5) }
        return ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
}

@MainActor @Suite struct TVWalkthroughTests {
    let bedroom = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Demo")
    let kitchen = DeviceInfo(ip: "192.0.2.11", name: "Kitchen", model: "Demo")
    let playing = CastStatus(title: "A film", elapsed: 10, duration: 100, volume: nil, muted: false, state: .playing)

    private func make(_ runner: ProcessRunning = SilentRunner(), atv: AndroidTVRemote? = nil) -> AppState {
        let s = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                         browsers: BrowserReader(runner: SilentRunner()), atv: atv)
        s.finder.hasNetwork = { true }
        s.finder.vpnBlocks = { false }
        s.reach = { _, _ in true }
        s.silenceOf = { _ in nil }
        s.devices = [bedroom, kitchen]
        s.selectedDevice = bedroom
        return s
    }

    private func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    // MARK: nothing of the TV before stays

    @Test func aRemovedTVTakesItsErrorItsFilmAndItsFieldAlong() async {
        let s = make()
        s.apply(tab: nil, status: playing)
        #expect(s.panel == .casting)
        s.lastError = TVConnectionText.unreachable
        s.tvTextField = TVTextFieldState(field: 1, text: "abc", password: false)
        await s.forgetTV(ip: bedroom.ip)
        #expect(s.selectedDevice == nil)
        #expect(s.lastError == nil)
        #expect(s.panel != .casting)
        #expect(s.tvTextField == nil)
    }

    @Test func theFilmOfTheTVBeforeIsNotShownForTheNextOne() async {
        let s = make(SlowCatt())
        s.apply(tab: nil, status: playing)
        s.tvTextField = TVTextFieldState(field: 1, text: "abc", password: false)
        let choice = Task { await s.select(device: kitchen) }
        #expect(await until { s.selectedDevice == kitchen })
        try? await Task.sleep(for: .milliseconds(200))              // catt still asks
        #expect(s.panel != .casting)
        #expect(s.tvTextField == nil)
        await choice.value
    }

    @Test func aTVFoundAtItsNewAddressIsNoLongerSaidToBeOff() async {
        let s = make()
        s.devices = [bedroom]
        s.lastError = TVConnectionText.unreachable
        let now = DeviceInfo(ip: "192.0.2.20", name: "Bedroom", model: "Demo")
        s.finder.sources = { [TVFindSource { $0([TVFound(now, way: .cast)]); return .finished }] }
        await s.findTVs()
        #expect(s.selectedDevice == now)
        #expect(s.lastError == nil)
    }

    // MARK: buttons that did nothing

    @Test func wakeSaysWhyItCannot() async {
        let s = make()
        s.reach = { _, _ in false }
        for _ in 0..<2 { await s.checkOnline(force: true) }
        #expect(s.tvOnline[bedroom.ip] == false)
        await s.wakeTV()
        #expect(s.lastError == SamsungText.noMAC)
        #expect(s.errorFix == .retry)
        s.reach = { _, _ in true }
        await s.checkOnline(force: true)
        #expect(s.lastError == nil, "it was turned on: the line goes")
    }

    @Test func turningOnGivesUp() async throws {
        let name = "fling.tests.\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let hub = NetTVHub(defaults: d, vault: nil)
        hub.remember([NetTV(kind: .philips, ip: "127.0.0.1", name: "Philips", model: "Philips")])
        hub.select(ip: "127.0.0.1", asking: false)
        #expect(await until { hub.state == .error })
        var line: String?
        hub.onMessage = { line = $0 }
        hub.wake = { _ in true }
        hub.wakeLook = .milliseconds(1)
        hub.powerOn()
        #expect(line == "Turning the TV on…")
        #expect(await until { line != "Turning the TV on…" })
        #expect(line == NetTVText.noAnswer)
    }

    @Test func aChromecastIsNotToldToPair() async {
        let s = make(atv: AndroidTVRemote(store: ATVCertificateStore(directory: FileManager.default.temporaryDirectory
            .appendingPathComponent("fling-walk-\(UUID().uuidString)"))))
        await s.pressTVKeyUnpaired(ATVKeyCode.dpadUp)
        #expect(s.lastError == TVConnectionText.notPaired)
        s.hasRemotePort[bedroom.ip] = false
        await s.pressTVKeyUnpaired(ATVKeyCode.dpadUp)
        #expect(s.lastError == NoSuchKey.line)
        #expect(s.errorFix == nil)
    }

    /// "Allow?" on a Samsung wasn't answered: the TV is on, so it is not "off or on another network". Off later, it is.
    @Test func aSamsungNobodyAllowedIsNotSaidToBeOff() async throws {
        let name = "fling.tests.\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let sim = try await FakeSamsungRemoteServer(mode: .silent)
        defer { sim.stop() }
        let tv = SamsungTV(ip: "127.0.0.1", name: "Sim TV", model: "QE55", mac: "aa:bb:cc:dd:ee:ff")
        d.set(try JSONEncoder().encode([tv]), forKey: SamsungHub.knownKey)
        let hub = SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens(), tlsPort: 1, plainPort: Int(sim.port),
                                                   waitAfterOpen: .milliseconds(100), waitForAllow: .milliseconds(100)),
                             defaults: d, discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in nil })
        let s = make()
        s.vpnTakes = { _ in false }
        s.devices = [tv.device]
        s.selectedDevice = tv.device
        s.enableSamsung(hub)
        await s.checkOnline(force: true)
        await s.startTVPairing()
        #expect(await until { hub.remote.state == .error })
        #expect(s.lastError == NetTVText.remoteOffNote)
        #expect(s.samsungStatus == NetTVText.remoteOff("Samsung"))
        #expect(s.errorFix == .retry)
        s.reach = { _, _ in false }
        for _ in 0..<2 { await s.checkOnline(force: true) }
        #expect(s.lastError == NetTVText.noAnswer)
    }

    // MARK: the list

    @Test func namesakesAreToldApart() {
        let s = make()
        let twin = DeviceInfo(ip: "192.0.2.12", name: "Bedroom", model: "Demo")
        #expect(s.chooserLabel(bedroom) == "Bedroom — Chromecast")
        s.devices.append(twin)
        #expect(s.chooserLabel(bedroom) == "Bedroom — Chromecast · 192.0.2.10")
        #expect(s.chooserLabel(twin) == "Bedroom — Chromecast · 192.0.2.12")
        #expect(s.chooserLabel(kitchen) == "Kitchen — Chromecast")
    }

    @Test func theFootSaysItIsStillLooking() async {
        let s = make()
        s.selectedDevice = nil
        #expect(s.noTVLine == "Choose TV")
        s.devices = []
        s.finder.sources = { [TVFindSource { _ in try? await Task.sleep(for: .milliseconds(200)); return .finished }] }
        s.startFinding()
        #expect(s.noTVLine == TVFindText.searching)
        await s.findTVs()
        #expect(s.noTVLine == "No device found")
    }
}

// MARK: - pairing with a fake TV on this Mac

/// An Android TV's pairing port: shows a code, then takes it or closes the connection.
private final class FakePairing: @unchecked Sendable {
    let listener: NWListener
    private let kept = Locked<[NWConnection]>([])
    private let hangsUp: Bool

    init(_ identity: SecIdentity, hangsUp: Bool) throws {
        self.hangsUp = hangsUp
        let tls = NWProtocolTLS.Options()
        sec_protocol_options_set_local_identity(tls.securityProtocolOptions, try #require(sec_identity_create(identity)))
        let p = NWParameters(tls: tls)
        p.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: 6467)
        p.allowLocalEndpointReuse = true
        listener = try NWListener(using: p)
        let queue = DispatchQueue(label: "test.pairing")       // not the shared one: the other tests' work fills it
        listener.newConnectionHandler = { [weak self] c in
            self?.kept.mutate { $0.append(c) }
            c.start(queue: queue)
            self?.answer(c, 0)
        }
        listener.start(queue: queue)
    }

    private func answer(_ c: NWConnection, _ step: Int) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, _, _ in
            guard let self, data?.isEmpty == false else { return }
            if step == 3, self.hangsUp { c.cancel(); return }
            var w = ProtoWriter()
            w.varint(1, 2)
            w.varint(2, 200)
            w.message([11, 20, 31, 41][min(step, 3)]) { _ in }
            c.send(content: ProtoFrame.encode(w.data), completion: .contentProcessed { _ in })
            self.answer(c, step + 1)
        }
    }

    func stop() { listener.cancel(); kept.get().forEach { $0.cancel() } }
}

@MainActor @Suite(.serialized) struct TVPairingWalkTests {
    /// Pairs with the fake TV and types the right code.
    private func pair(hangsUp: Bool, _ check: (AppState) -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-walk-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let store = ATVCertificateStore(directory: dir)
        let identity = try await aside(Aside.programs) { try store.loadIdentity() }      // openssl: not on the main thread
        let tv = try FakePairing(identity, hangsUp: hangsUp)
        defer { tv.stop() }
        let s = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()), atv: AndroidTVRemote(store: store))
        s.selectedDevice = DeviceInfo(ip: "127.0.0.1", name: "Bedroom", model: "Demo")
        s.lastError = TVConnectionText.forgotten
        for _ in 0..<100 where tv.listener.state != .ready { try await Task.sleep(for: .milliseconds(20)) }
        await s.startTVPairing()
        #expect(s.tvPairing == .waitingForPIN)
        let mine = try store.clientPublicNumbers()                  // the fake TV shows the same certificate
        let code = try #require((0..<256).lazy.map { String(format: "%02X1234", $0) }
            .first { (try? ATVPairingSecret.compute(client: mine, server: mine, pin: $0)) != nil })
        await s.submitTVPIN(code)
        check(s)
    }

    @Test func pairedTheAdviceToPairGoes() async throws {
        try await pair(hangsUp: false) { s in
            #expect(s.tvPairing == .idle)
            #expect(s.tvPaired)
            #expect(s.lastError == nil)
        }
    }

    /// Nothing connects again by itself while pairing: the line must not say so.
    @Test func aTVThatHangsUpWhilePairingIsNotSaidToBeConnectingAgain() async throws {
        try await pair(hangsUp: true) { s in
            #expect(s.tvPairing == .failed(TVConnectionText.generic))
            #expect(!s.tvPaired)
        }
    }
}
