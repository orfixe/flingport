// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network
import Testing
@testable import FlingKit

/// A way of searching the test drives: it answers when told, and ends when told.
private final class Way: @unchecked Sendable {
    private let events: AsyncStream<Step>
    private let feed: AsyncStream<Step>.Continuation
    let runs = Locked(0)
    private enum Step { case found([TVFound]), over(TVFindSource.Outcome) }
    init() { (events, feed) = AsyncStream.makeStream(of: Step.self) }

    var source: TVFindSource {
        TVFindSource { [self] report in
            runs.mutate { $0 += 1 }
            for await s in events {
                switch s {
                case .found(let t): report(t)
                case .over(let o): return o
                }
            }
            return .failed
        }
    }
    func sees(_ tvs: DeviceInfo..., way: TVFound.Way = .cast, id: String? = nil) {
        feed.yield(.found(tvs.map { TVFound($0, way: way, castID: id) }))
    }
    func ends(_ o: TVFindSource.Outcome = .finished) { feed.yield(.over(o)) }
}

@MainActor @Suite struct TVFinderTests {
    let bedroom = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Demo")
    let kitchen = DeviceInfo(ip: "192.0.2.11", name: "Kitchen", model: "Demo")
    let den = DeviceInfo(ip: "192.0.2.12", name: "Den", model: "Demo")

    private func make(_ ways: Way..., catt: Bool = true) -> AppState {
        let runner = SilentRunner()
        let s = AppState(catt: catt ? CattClient(executable: "/usr/bin/catt", runner: runner) : nil,
                         browsers: BrowserReader(runner: runner))
        s.finder.sources = { ways.map(\.source) }
        s.finder.hasNetwork = { true }
        s.finder.vpnBlocks = { false }
        s.finder.batch = .milliseconds(20)
        s.reach = { _, _ in true }
        s.devices = []
        s.selectedDevice = nil
        return s
    }

    private func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    // MARK: the search and the list

    @Test func tvsAppearAsTheyAnswerNotAfterTheSlowest() async {
        let fast = Way(), slow = Way()
        let s = make(fast, slow)
        s.startFinding()
        #expect(s.tvSearch == .searching)
        fast.sees(bedroom)
        fast.ends()
        let shown = await until { s.devices == [bedroom] }
        #expect(shown)
        #expect(s.tvSearch == .searching, "the other way still looks")
        slow.sees(kitchen)
        slow.ends()
        await s.findTVs()
        #expect(s.devices == [bedroom, kitchen])
        #expect(s.tvSearch == .done)
    }

    @Test func aSecondSearchAfterASuccessfulOneFindsANewTV() async {
        let w = Way()
        let s = make(w)
        w.sees(bedroom); w.ends()
        await s.findTVs()
        w.sees(kitchen, bedroom); w.ends()
        await s.findTVs()
        #expect(w.runs.get() == 2)
        #expect(s.devices == [bedroom, kitchen], "the order stays")
        #expect(s.selectedDevice == bedroom)
    }

    @Test func choosingATVDuringTheSearchKeepsWhatItFinds() async {
        let w = Way()
        let s = make(w)
        s.devices = [bedroom]
        s.selectedDevice = bedroom
        s.startFinding()
        w.sees(kitchen)
        let shown = await until { s.devices.contains(kitchen) }
        #expect(shown)
        await s.select(device: kitchen)
        w.sees(den); w.ends()
        await s.findTVs()
        #expect(s.selectedDevice == kitchen)
        #expect(s.devices == [bedroom, kitchen, den])
    }

    @Test func aFailedCastSearchDropsNoCastTVs() async {
        let cast = Way(), net = Way()
        let s = make(cast, net)
        let lg = DeviceInfo(ip: "192.0.2.20", name: "LG", model: "LG")
        s.devices = [bedroom, kitchen, lg]
        s.selectedDevice = lg
        cast.ends(.failed)
        net.sees(lg, way: .net); net.ends()
        await s.findTVs()
        #expect(s.devices == [bedroom, kitchen, lg])
        #expect(s.selectedDevice == lg)
    }

    @Test func theSearchDoesntHoldTheRefresh() async {
        let w = Way()
        let s = make(w)
        s.startFinding()
        await s.refresh()                                  // ends although the search hasn't
        #expect(s.tvSearch == .searching)
        w.ends()
        await s.findTVs()
    }

    @Test func closingTheListEndsTheSearchAndKeepsWhatWasFound() async {
        let w = Way()
        let s = make(w)
        s.startFinding()
        w.sees(bedroom)
        let shown = await until { s.devices == [bedroom] }
        #expect(shown)
        s.cancelFinding()
        #expect(s.tvSearch == .idle)
        w.sees(kitchen); w.ends()
        try? await Task.sleep(for: .milliseconds(150))
        #expect(s.devices == [bedroom])
        #expect(s.tvSearch == .idle)
    }

    @Test func aWayThatNeverEndsIsCutOff() async {
        let w = Way()
        let s = make(w)
        s.finder.limit = .milliseconds(150)
        w.sees(bedroom)
        await s.findTVs()
        #expect(s.tvSearch == .done)
        #expect(s.devices == [bedroom])
    }

    @Test func aTVSeenTwoWaysIsListedOnceAsItself() async {
        let cast = Way(), net = Way()
        let s = make(cast, net)
        let lg = DeviceInfo(ip: bedroom.ip, name: "LG", model: "LG OLED")
        net.sees(lg, way: .net); net.ends()
        cast.sees(bedroom); cast.ends()
        await s.findTVs()
        #expect(s.devices == [lg])
    }

    @Test func aForgottenTVLeavesTheList() async {
        let s = make()
        s.devices = [bedroom, kitchen]
        s.selectedDevice = bedroom
        await s.forgetTV(ip: kitchen.ip)
        #expect(s.devices == [bedroom] && s.selectedDevice == bedroom)
        await s.forgetTV(ip: bedroom.ip)
        #expect(s.devices.isEmpty && s.selectedDevice == nil)
    }

    /// The chosen TV removed by hand: no other takes its place, now or by the next search; the person chooses.
    @Test func afterTheChosenTVIsForgottenNoOtherIsChosenByItself() async {
        let w = Way()
        let s = make(w)
        s.devices = [bedroom, kitchen]
        s.selectedDevice = bedroom
        await s.forgetTV(ip: bedroom.ip)
        #expect(s.devices == [kitchen] && s.selectedDevice == nil)
        w.sees(kitchen); w.sees(bedroom); w.ends()
        await s.findTVs()
        #expect(s.selectedDevice == nil, "the search lists them and chooses none")
        #expect(Set(s.devices) == [kitchen, bedroom])
        await s.select(device: kitchen)
        #expect(s.selectedDevice == kitchen && !s.choiceRemoved)
    }

    /// The same after a restart; a first start, with nothing ever chosen, still takes the first TV.
    @Test func theRemovedChoiceIsRememberedOverARestart() throws {
        let name = "fling.tests.\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let memory = DeviceMemory(defaults: d)
        memory.save(selected: nil, known: [kitchen])
        #expect(!memory.choiceRemoved)
        #expect(DeviceMemory.merge(found: [kitchen], known: [], selected: nil).selected == kitchen, "a first start")
        memory.save(selected: bedroom, known: [bedroom, kitchen])
        memory.forget(ip: bedroom.ip)
        #expect(memory.choiceRemoved && memory.load().selected == nil && memory.load().known == [kitchen])
        #expect(DeviceMemory.merge(found: [kitchen], known: [kitchen], selected: nil, chooses: false).selected == nil)
        #expect(DeviceMemory.merge(found: nil, known: [kitchen], selected: nil, chooses: false).selected == nil)
        memory.save(selected: kitchen, known: [kitchen])
        #expect(!memory.choiceRemoved)
    }

    // MARK: why there is nothing

    @Test func thePhasesSayWhyNothingWasFound() async {
        let w = Way()
        let s = make(w)
        w.ends()
        await s.findTVs()
        #expect(s.tvSearch == .empty)
        w.ends(.denied)
        await s.findTVs()
        #expect(s.tvSearch == .noPermission)
        s.finder.vpnBlocks = { true }
        w.ends()
        await s.findTVs()
        #expect(s.tvSearch == .vpnBlocks)
        w.sees(bedroom); w.ends()
        await s.findTVs()
        #expect(s.tvSearch == .done, "a VPN that lets the TV answer is no trouble")
        s.finder.hasNetwork = { false }
        await s.findTVs()
        #expect(s.tvSearch == .noNetwork)
        #expect(s.devices == [bedroom])
    }

    @Test func fakeAddressesOfAVPNAreNotListed() async {
        let w = Way()
        let s = make(w)
        w.sees(DeviceInfo(ip: "198.18.0.7", name: "Ghost", model: "")); w.ends()
        await s.findTVs()
        #expect(s.devices.isEmpty)
        #expect(LocalNet.isFake("198.19.255.1") && !LocalNet.isFake("198.20.0.1") && !LocalNet.isFake("192.168.1.5"))
        #expect(AppState.parseTVAddress("198.18.0.7").why == NetTVText.noSuchTVAddress)
    }

    @Test func itLooksAgainByItselfOnlyWithAReason() async {
        let w = Way()
        let s = make(w)
        w.sees(bedroom); w.ends()
        await s.findTVs()
        let later = Date().addingTimeInterval(600)
        s.autoFind(now: later)
        #expect(!s.finder.running)
        s.reach = { _, _ in false }
        _ = await until { s.tvOnline[bedroom.ip] == true }       // the search's own check is over
        for _ in 0..<2 { await s.checkOnline(force: true) }
        #expect(s.tvOnline[bedroom.ip] == false)
        s.autoFind(now: Date())
        #expect(!s.finder.running, "not at once")
        s.autoFind(now: later)
        #expect(s.finder.running)
        s.cancelFinding()
    }

    // MARK: by address

    @Test func aChromecastIsAddedByItsAddressFast() async {
        let s = make()
        let tv = bedroom
        s.googleAt = { ip in ip == tv.ip ? .init(tv: TVFound(tv, way: .cast), remote: false) : nil }
        #expect(await s.addTV(ip: "192.0.2.10") == nil)
        #expect(s.devices == [bedroom])
        #expect(s.selectedDevice == bedroom)
    }

    @Test func anAddressThatNeverAnswersIsGivenUpInTime() async {
        let s = make()
        #expect(s.addLimit == .seconds(4), "the program's own limit")
        s.addLimit = .milliseconds(200)
        // told by the order of events: a clock counts the other tests' work too
        let waitedOut = Locked(false), stopped = Locked(false)
        s.googleAt = { _ in
            do { try await Task.sleep(for: .seconds(20)); waitedOut.mutate { $0 = true } } catch { stopped.mutate { $0 = true } }
            return nil
        }
        #expect(await s.addTV(ip: "192.0.2.10") == NetTVText.nothingAt("192.0.2.10"))
        #expect(!waitedOut.get(), "given up at its own limit")
        #expect(await until { stopped.get() }, "and the question is stopped")
        #expect(!waitedOut.get())
        #expect(s.devices.isEmpty)
    }

    /// A VPN's tunnel: every port opens, nothing ever answers.
    @Test func anOpenPortIsNotATV() async throws {
        let listener = try NWListener(using: .tcp, on: TestPort.next())
        let kept = Locked<[NWConnection]>([])
        // a queue of its own: the shared one is full of the other tests' work on a small Mac
        let queue = DispatchQueue(label: "test.finder")
        listener.newConnectionHandler = { c in kept.mutate { $0.append(c) }; c.start(queue: queue) }
        defer { listener.cancel() }
        let port = try await waitForPort(listener, on: queue)
        #expect(await TVReachability.knock(host: "127.0.0.1", port: port, timeout: 2))
        #expect(await LocalNet.certificate("127.0.0.1", port: port, timeout: 0.5) == nil)
        #expect(await TVReachability.answersItself(host: "127.0.0.1", port: port, timeout: 0.5) == false)
        #expect(await TailnetProbe.answers("127.0.0.1", port: port, timeout: 0.5) == false)
    }

    @Test func aTVShowsItsCertificate() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-finder-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let identity = try await aside(Aside.programs) { try ATVCertificateStore(directory: dir).loadIdentity() }     // openssl: not on the main thread
        let tls = NWProtocolTLS.Options()
        sec_protocol_options_set_local_identity(tls.securityProtocolOptions, try #require(sec_identity_create(identity)))
        let listener = try NWListener(using: NWParameters(tls: tls), on: TestPort.next())
        let kept = Locked<[NWConnection]>([])
        // a queue of its own: the shared one is full of the other tests' work on a small Mac
        let queue = DispatchQueue(label: "test.finder")
        listener.newConnectionHandler = { c in kept.mutate { $0.append(c) }; c.start(queue: queue) }
        defer { listener.cancel() }
        let port = try await waitForPort(listener, on: queue)
        #expect(await LocalNet.certificate("127.0.0.1", port: port, timeout: 5) != nil)
        #expect(await TailnetProbe.answers("127.0.0.1", port: port))
    }

    // MARK: what is read

    @Test func castDescribesItself() {
        let json = #"{"name":"Den","device_info":{"model_name":"Chromecast Ultra","ssdp_udn":"0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9"}}"#
        #expect(GoogleTVProbe.about(Data(json.utf8)) == .init(name: "Den", model: "Chromecast Ultra", id: "0a1b2c3d4e5f60718293a4b5c6d7e8f9"))
        #expect(GoogleTVProbe.about(Data(#"{"name":"router"}"#.utf8)) == nil)
        #expect(GoogleTVProbe.about(Data("<html>".utf8)) == nil)
        #expect(GoogleTVProbe.name(inSubject: "atvremote/a/b/Living room/AA:BB:CC:DD:EE:FF") == "Living room")
        #expect(GoogleTVProbe.name(inSubject: "atvremote") == nil)
    }

    @Test func mdnsRecords() {
        let r = CastBrowse.record(service: "x-1", txt: ["fn": "Den", "md": "Chromecast", "id": "0a1b2c3d4e5f60718293a4b5c6d7e8f9"])
        #expect(r?.name == "Den" && r?.model == "Chromecast" && r?.id == "0a1b2c3d4e5f60718293a4b5c6d7e8f9")
        #expect(CastBrowse.record(service: "x-1", txt: [:])?.name == "x-1")
        #expect(CastBrowse.record(service: "g", txt: ["md": "Google Cast Group"]) == nil)
    }

    @Test func httpAnswersAreReadWhole() throws {
        func p(_ s: String, _ whole: Bool = false) -> (Int, [String: String], Data)? { TVHTTP.parse(Data(s.utf8), whole: whole) }
        #expect(p("HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhel") == nil)
        #expect(p("HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello").map { String(decoding: $0.2, as: UTF8.self) } == "hello")
        #expect(p("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2\r\nde\r\n") == nil)
        #expect(p("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n").map { String(decoding: $0.2, as: UTF8.self) } == "abcde")
        #expect(p("HTTP/1.0 401 No\r\nWWW-Authenticate: Basic\r\n\r\nx", true)?.0 == 401)
        #expect(p("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n-1\r\nabc\r\n", true) == nil)
        #expect(p("junk", true) == nil)
    }

    @Test func aRequestOverTheMacsOwnCard() async throws {
        let http = try await FakeHTTPServer { req in (200, "\(req.method) \(req.path) \(req.body)") }
        defer { http.stop() }
        var req = URLRequest(url: URL(string: "http://127.0.0.1:\(http.port)/a?b=1")!)
        req.httpMethod = "POST"
        req.httpBody = Data("hey".utf8)
        let (data, resp) = try await TVHTTP.direct(req, host: "127.0.0.1", timeout: 5)
        #expect(resp.statusCode == 200)
        #expect(String(decoding: data, as: UTF8.self) == "POST /a?b=1 hey")
    }

    @Test func vpnIsBlamedOnlyWithASign() {
        func n(_ s: String) -> UInt32 { LocalNet.number(s)! }
        let wifi = LocalNet.Card(name: "en0", index: 4, ip: n("192.0.2.8"), mask: n("255.255.255.0"))
        #expect(LocalNet.card(for: "192.0.2.200", among: [wifi]) == wifi)
        #expect(LocalNet.card(for: "100.101.5.7", among: [wifi]) == nil)
        #expect(!LocalNet.vpnBlocks(cards: [wifi], route: { _ in "10.8.0.2" }, tunnels: []), "no tunnel")
        #expect(!LocalNet.vpnBlocks(cards: [wifi], route: { _ in "192.0.2.8" }, tunnels: ["10.8.0.2"]), "home goes past the VPN")
        #expect(LocalNet.vpnBlocks(cards: [wifi], route: { _ in "10.8.0.2" }, tunnels: ["10.8.0.2"]))
        #expect(LocalNet.vpnBlocks(cards: [wifi], route: { _ in "" }, tunnels: ["10.8.0.2"]))
        #expect(!LocalNet.vpnBlocks(cards: [], route: { _ in "10.8.0.2" }, tunnels: ["10.8.0.2"]))
    }

    @Test func cattsModelIsTheSameTV() {
        let old = DeviceInfo(ip: "192.0.2.5", name: "Den", model: "Google Inc. Chromecast")
        let now = DeviceInfo(ip: "192.0.2.9", name: "Den", model: "Chromecast")
        #expect(DeviceMemory.merge(found: [now, bedroom], known: [kitchen, old], selected: kitchen).devices == [kitchen, now, bedroom],
                "a moved TV keeps its place")
        let same = DeviceInfo(ip: old.ip, name: "Den", model: "Chromecast")
        #expect(DeviceMemory.merge(found: [same], known: [old], selected: old).devices == [old])
    }
}
