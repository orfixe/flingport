// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Combine
import Foundation
import Testing
@testable import FlingKit

/// A bench of TVs that FlingPort knows, at addresses nobody has (RFC 5737).
/// A Cast TV that keeps the level it is given and says it when asked.
final class LevelRunner: ProcessRunning, @unchecked Sendable {
    private let level: Locked<Int>
    init(_ level: Int) { self.level = Locked(level) }
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        if let i = args.firstIndex(of: "volume"), i + 1 < args.count, let v = Int(args[i + 1]) { level.mutate { $0 = v } }
        return ProcessResult(exitCode: 0, stdout: "Volume: \(level.get())\nVolume muted: False", stderr: "")
    }
}

@MainActor enum TVBench {
    static func defaults() -> UserDefaults { UserDefaults(suiteName: "fling-bench-\(UUID().uuidString)")! }

    static func state(samsung: [SamsungTV] = [], net: [NetTV] = [], cast: Bool = false, runner: any ProcessRunning = SilentRunner(),
                      probe: @escaping (String) async -> SamsungTV? = { _ in nil }) -> AppState {
        let s = AppState(catt: cast ? CattClient(executable: "/usr/bin/catt", runner: runner) : nil,
                         browsers: BrowserReader(runner: SilentRunner()))
        s.deviceMemory = nil
        s.reach = { _, _ in true }
        let d = defaults()
        d.set(try? JSONEncoder().encode(samsung), forKey: SamsungHub.knownKey)
        d.set(try? JSONEncoder().encode(net), forKey: NetTVHub.knownKey)
        s.enableSamsung(SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens(), tlsPort: 1, plainPort: 1), defaults: d,
                                   discover: { .init(tvs: [], dlna: [:]) }, probe: probe))
        s.enableNetTV(NetTVHub(defaults: d, vault: nil))
        s.devices = samsung.map(\.device) + net.map(\.device)
        return s
    }

    static func net(_ kind: NetTVKind, ip: String = "192.0.2.30", name: String = "Den", mac: String = "", uuid: String = "") -> NetTV {
        var tv = NetTV(kind: kind, ip: ip, name: name, model: "Demo")
        tv.mac = mac; tv.uuid = uuid
        return tv
    }

    static func choose(_ s: AppState, _ tv: DeviceInfo, _ state: NetTVHub.State = .ready) {
        s.selectedDevice = tv
        s.netTV?.select(ip: tv.ip, asking: false)
        s.netTV?.state = state
    }

    static func extras(_ s: AppState) -> RemoteExtrasController { RemoteExtrasController(state: s, store: defaults()) }

    static func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }
}

/// A command for one TV never goes to another, one TV is one card, a list isn't lost, and nothing is said to have worked that didn't.
@MainActor @Suite struct WrongTVTests {
    let macA = "aa:bb:cc:00:00:01", macB = "aa:bb:cc:00:00:02"
    func samsung(_ ip: String, _ mac: String, name: String = "Samsung TV") -> SamsungTV { SamsungTV(ip: ip, name: name, model: "Q", mac: mac) }

    // MARK: one TV, one card

    private func search(_ s: AppState, _ find: @escaping @MainActor () -> [TVFound]) async {
        s.finder.sources = { [TVFindSource { report in report(await find()); return .finished }] }
        s.finder.hasNetwork = { true }
        s.finder.vpnBlocks = { false }
        await s.findTVs()
    }

    @Test func aSamsungThatMovedKeepsItsOneCard() async {
        let was = samsung("192.0.2.5", macA), now = samsung("192.0.2.7", macA, name: "Hall")
        let s = TVBench.state(samsung: [was])
        await search(s) { s.samsung?.keep(now); return [TVFound(now.device, way: .samsung)] }
        #expect(s.devices.map(\.ip) == ["192.0.2.7"])
    }

    @Test func anLGThatMovedKeepsItsOneCard() async {
        let was = TVBench.net(.webos, ip: "192.0.2.5", uuid: "uuid-a"), now = TVBench.net(.webos, ip: "192.0.2.7", name: "Hall", uuid: "uuid-a")
        let s = TVBench.state(net: [was])
        await search(s) { s.netTV?.remember([now]); return [TVFound(now.device, way: .net)] }
        #expect(s.devices.map(\.ip) == ["192.0.2.7"])
    }

    @Test func aKnownTVAddedByItsNewAddressIsNoSecondCard() async {
        let was = samsung("192.0.2.5", macA), now = samsung("192.0.2.7", macA)
        let s = TVBench.state(samsung: [was], probe: { $0 == now.ip ? now : nil })
        s.googleAt = { _ in nil }
        #expect(await s.addTV(ip: now.ip) == nil)
        #expect(s.devices.map(\.ip) == ["192.0.2.7"])
    }

    @Test func oneTVOnTheCableAndOnWiFiIsOneCard() {
        let a = DeviceInfo(ip: "192.0.2.5", name: "Den", model: ""), b = DeviceInfo(ip: "192.0.2.6", name: "Den", model: "")
        let id = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"
        #expect(DeviceMemory.merge(found: [a, b], known: [], selected: nil, castID: { _ in id }).devices == [a])
        #expect(DeviceMemory.merge(found: [a, b], known: [a, b], selected: b, castID: { _ in id }).devices == [b], "the chosen one stays")
    }

    @Test func twoTVsOfOneNameStayTwo() async {
        let a = samsung("192.0.2.5", macA), b = samsung("192.0.2.6", macB)
        let s = TVBench.state(samsung: [a])
        await search(s) { s.samsung?.keep(b); return [TVFound(a.device, way: .samsung), TVFound(b.device, way: .samsung)] }
        #expect(s.devices.map(\.ip) == ["192.0.2.5", "192.0.2.6"])
        #expect(DeviceMemory.merge(found: [a.device, b.device], known: [], selected: nil).devices.count == 2, "nothing known of either")
    }

    /// The router gave the chosen TV's address to its namesake.
    @Test func aNamesakeAtTheChosenTVsAddressIsNotChosen() async {
        let a = samsung("192.0.2.5", macA), b = samsung("192.0.2.5", macB)
        let s = TVBench.state(samsung: [a])
        s.selectedDevice = a.device
        await search(s) { s.samsung?.keep(b); return [TVFound(b.device, way: .samsung)] }
        #expect(s.selectedDevice == nil)
    }

    /// A TV that is off during a search isn't forgotten.
    @Test func anAbsentTVStays() async {
        let a = samsung("192.0.2.5", macA), b = samsung("192.0.2.6", macB, name: "Hall")
        let s = TVBench.state(samsung: [a, b])
        await search(s) { [TVFound(b.device, way: .samsung)] }
        #expect(s.devices.map(\.ip) == ["192.0.2.5", "192.0.2.6"])
    }

    @Test func anotherTVsRecordDoesntInheritTheCard() {
        let hub = NetTVHub(defaults: TVBench.defaults(), vault: nil)
        hub.remember([TVBench.net(.webos, mac: macA, uuid: "uuid-a")])
        hub.remember([TVBench.net(.webos, uuid: "uuid-b")])
        #expect(hub.tv(ip: "192.0.2.30")?.mac == "", "it would wake the other TV")
    }

    // MARK: the sleep timer

    @Test func theTimerDoesntGoOverToANamesake() async {
        let a = samsung("192.0.2.5", macA), b = samsung("192.0.2.6", macB)
        let s = TVBench.state(samsung: [a, b]), c = TVBench.extras(s)
        s.selectedDevice = a.device
        c.setSleep(minutes: 30)
        s.devices = [b.device]
        s.selectedDevice = b.device
        #expect(c.sleepDeadline == nil)
    }

    @Test func theTimerFollowsItsTVUnderAnyName() async {
        let a = samsung("192.0.2.5", macA)
        let s = TVBench.state(samsung: [a]), c = TVBench.extras(s)
        s.selectedDevice = a.device
        c.setSleep(minutes: 30)
        let now = samsung("192.0.2.7", macA, name: "Hall")
        s.samsung?.keep(now)
        s.devices = [now.device]
        s.selectedDevice = now.device
        #expect(c.sleepDeadline != nil)
    }

    @Test func aForgottenTVGetsNoLateOff() async {
        let a = samsung("192.0.2.5", macA)
        let s = TVBench.state(samsung: [a]), c = TVBench.extras(s)
        s.selectedDevice = a.device
        c.setSleep(minutes: 30)
        await s.forgetTV(ip: a.ip)
        #expect(c.sleepDeadline == nil)
    }

    /// An "off" waiting behind a slow command, and the TV is forgotten meanwhile.
    @Test func whatWaitsForAForgottenTVIsDropped() async {
        let tv = TVBench.net(.philips), s = TVBench.state(net: [tv])
        TVBench.choose(s, tv.device)
        var went = false
        s.netTV?.send(tv, { try? await Task.sleep(for: .milliseconds(200)) })
        s.netTV?.send(tv, { went = true })
        try? await Task.sleep(for: .milliseconds(50))
        await s.forgetTV(ip: tv.ip)
        try? await Task.sleep(for: .milliseconds(400))
        #expect(!went)
    }

    @Test func aTVWithoutAnOffGetsNoTimerAndNoDone() async {
        for kind in [NetTVKind.kodi, .dlna] {
            let tv = TVBench.net(kind), s = TVBench.state(net: [tv]), c = TVBench.extras(s)
            TVBench.choose(s, tv.device)
            #expect(!c.setSleep(minutes: 30) && c.sleepDeadline == nil)
            c.run(for: 0.02, tv: tv.device)
            _ = await TVBench.until { c.sleepDeadline == nil }
            try? await Task.sleep(for: .milliseconds(100))
            #expect(!c.sleepFired, "\(kind): nothing was sent")
            #expect(await !c.turnOff())
        }
    }

    @Test func aSamsungAtTheOldAddressIsNotTurnedOff() async throws {
        let sim = try await FakeSamsungRemoteServer(mode: .allow(token: nil))
        defer { sim.stop() }
        let tv = SamsungTV(ip: "127.0.0.1", name: "Sim", model: "Q", mac: macA)
        let other = SamsungTV(ip: "127.0.0.1", name: "Sim", model: "Q", mac: macB)
        let hub = SamsungHub(remote: SamsungRemote(tokens: MemorySamsungTokens(), tlsPort: 1, plainPort: Int(sim.port)),
                             defaults: TVBench.defaults(), discover: { .init(tvs: [], dlna: [:]) }, probe: { _ in other })
        hub.remote.connect(tv)
        #expect(await TVBench.until { hub.ready })
        #expect(await !hub.powerOff())
        hub.remote.close()
    }

    // MARK: scenes

    @Test func aSceneForOneOfTwoNamesakesDoesntGuess() async {
        let a = samsung("192.0.2.5", macA), b = samsung("192.0.2.6", macB)
        let s = TVBench.state(samsung: [a, b]), c = TVBench.extras(s)
        var shots = 0
        c.sceneActions.screenshot = { shots += 1 }
        c.run(TVScene(name: "Night", tv: a.name, steps: [.screenshot]))
        _ = await TVBench.until { c.runningScene == nil }
        #expect(shots == 0 && s.selectedDevice == nil)
    }

    // MARK: sent once

    /// A key over HTTPS that may have arrived isn't repeated over plain HTTP.
    @Test func aVizioKeyIsntSaidTwice() async throws {
        let http = try await FakeHTTPServer { _ in (200, "{}") }
        defer { http.stop() }
        _ = try? await NetTVNet.vizioHTTP("PUT", ip: "127.0.0.1", port: Int(http.port), path: "/key_command/", body: "{}", timeout: 1)
        #expect(http.requests.get().isEmpty)
    }

    /// Three quick clicks are three steps.
    @Test func threeQuickClicksAreThreeSteps() async {
        await threeClicks(old: false)
    }

    /// The same from a level read long ago: it is read again first, and no answer on its way undoes a click.
    @Test func threeQuickClicksFromAnOldLevelToo() async {
        await threeClicks(old: true)
    }

    /// The TV says its level when asked, as a real one: a level older than a second is asked for, not taken.
    private func threeClicks(old: Bool) async {
        let s = TVBench.state(cast: true, runner: LevelRunner(20))
        s.selectedDevice = DeviceInfo(ip: "192.0.2.9", name: "Den", model: "Chromecast")
        s.setVolume(20)
        if old { s.castVolumeAt = ("192.0.2.9", Date() - 60) }
        async let a = s.stepMainVolume(1)
        async let b = s.stepMainVolume(1)
        async let c = s.stepMainVolume(1)
        #expect(await [a, b, c] == [true, true, true])
        #expect(s.volume == 26)
    }

    // MARK: mini apps

    private func widget(_ s: AppState) -> AppStateWidgetTV { AppStateWidgetTV(state: s, look: { WidgetLook() }, cast: { _ in }) }

    @Test func aCardIsToldWhatTheTVTakes() throws {
        let tv = TVBench.net(.kodi), s = TVBench.state(net: [tv])
        TVBench.choose(s, tv.device)
        s.applyTVRemote(paired: true, isOn: nil, currentApp: nil)
        let can = try #require(widget(s).widgetState().object["can"] as? [String: Any])
        let keys = try #require(can["keys"] as? [String])
        #expect(keys.contains("HOME") && !keys.contains("POWER") && !keys.contains("INPUT"))
        #expect(can["launch"] as? String == "page" && can["volume"] as? Bool == true)
    }

    @Test func aLevelThatWasntSetIsAnError() async {
        let tv = TVBench.net(.roku), s = TVBench.state(net: [tv])
        TVBench.choose(s, tv.device)
        await #expect(throws: (any Error).self) { try await widget(s).widgetVolume(30) }
    }

    @Test func aTVThatIsAwayHasNoLevelAndNoTitle() async {
        let tv = DeviceInfo(ip: "192.0.2.9", name: "Den", model: "Chromecast")
        let s = TVBench.state(cast: true)
        s.devices = [tv]
        s.selectedDevice = tv
        s.setVolume(40)
        s.reach = { _, _ in false }
        await s.checkOnline(force: true); await s.checkOnline(force: true)
        let w = widget(s).widgetState()
        #expect(s.tvOnline[tv.ip] == false && w.volume == nil && w.app == nil)
    }

    /// The answer of the TV before, with the word about the change still on its way.
    @Test func aCleanUpOfTheTVBeforeIsNotThisOnes() async throws {
        var place = AgentWidgetProvider.Place(ip: "192.0.2.10", adb: true)
        let p = AgentWidgetProvider(changes: Empty().eraseToAnyPublisher(), place: { place }, read: { _ in AgentLook(.ok, code: 9, dim: 0) },
                                    connect: {}, bring: {},
                                    clean: { place.ip = "192.0.2.11"; return AgentClean(WrongTVTests.cleaned) }, dim: { _ in fatalError("not asked") })
        await p.refresh()
        await #expect(throws: (any Error).self) { _ = try await p.widgetCall("run", ["action": "clean"]) }
    }

    @Test func workOnTheTVBeforeDoesntShowOnThisOne() async throws {
        var place = AgentWidgetProvider.Place(ip: "192.0.2.10", adb: true)
        let p = AgentWidgetProvider(changes: Empty().eraseToAnyPublisher(), place: { place }, read: { _ in AgentLook(.ok, code: 9, dim: 0) }, connect: {},
                                    bring: {}, clean: { try? await Task.sleep(for: .milliseconds(300)); return nil }, dim: { _ in fatalError("not asked") })
        await p.refresh()
        let work = Task { try? await p.widgetCall("run", ["action": "clean"]) }
        try await Task.sleep(for: .milliseconds(50))
        #expect((try await p.widgetCall("get", [:]) as? [String: Any])?["busy"] as? String == "clean")
        place.ip = "192.0.2.11"
        #expect((try await p.widgetCall("get", [:]) as? [String: Any])?["busy"] as? String == "")
        _ = await work.value
    }

    nonisolated static let cleaned = """
    MemAvailable: 1000 kB
    /dev/x 100 50 50 50% /data
    ---
    MemAvailable: 2000 kB
    /dev/x 100 40 60 40% /data
    done
    """

    // MARK: the list of mini apps

    private func folder(_ index: String?) throws -> URL {
        let root = FakeModule.tempFolder()
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        if let index { try Data(index.utf8).write(to: root.appendingPathComponent("index.json")) }
        return root
    }
    private func set() throws -> [(package: WidgetPackage, start: BundledWidget?)] {
        [(try WidgetPackage(files: ["MMM-A.js": Data(#"Module.register("MMM-A", {});"#.utf8)]), nil)]
    }
    private let record = #"{"v":1,"module":"MMM-B","version":"1","permissions":[],"enabled":true}"#

    @Test func anEmptyListOfAnOlderVersionGetsTheFirstSetOnce() throws {
        let root = try folder("[]"), index = root.appendingPathComponent("index.json").path
        #expect(!WidgetCenter(library: WidgetLibrary(root: root)).startSet { try self.set() }, "emptied by hand in 1.0.0")
        try FileManager.default.setAttributes([.modificationDate: WidgetLibrary.released100.addingTimeInterval(-60)], ofItemAtPath: index)
        #expect(WidgetCenter(library: WidgetLibrary(root: root)).startSet { try self.set() })
        let c = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(c.widgets.map(\.id) == ["MMM-A"])
        c.remove("MMM-A")
        let again = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(!again.startSet { try self.set() } && again.widgets.isEmpty, "emptied by hand")
        #expect(again.startSet(asked: true) { try self.set() } && !again.widgets.isEmpty, "\"Restore the set\" was pressed")
        again.setEnabled("MMM-A", false)
        #expect(again.startSet(asked: true) { try self.set() } && again.widgets.map(\.enabled) == [true], "off: on again, not twice")
    }

    /// 1.0 reads the file as an array of records and skips those it doesn't know.
    @Test func anOlderFlingPortReadsTheList() throws {
        let root = try folder(nil), c = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(c.startSet { try self.set() })
        c.remove("MMM-A")
        let all = try JSONSerialization.jsonObject(with: Data(contentsOf: root.appendingPathComponent("index.json")))
        let records = try #require(all as? [[String: Any]])
        #expect(records.allSatisfy { $0["v"] as? Int != 1 })
    }

    @Test func oneBadRecordDoesntTakeTheOthers() throws {
        let root = try folder("[7,\(record)]"), lib = WidgetLibrary(root: root)
        #expect(lib.widgets.map(\.id) == ["MMM-B"])
        #expect(try FileManager.default.contentsOfDirectory(atPath: root.path).contains { $0.hasPrefix("index-damaged-") })
    }

    @Test func aNewerVersionsRecordIsKept() throws {
        let root = try folder(#"[{"v":2,"module":"MMM-C","x":5},\#(record)]"#)
        try WidgetLibrary(root: root).setEnabled("MMM-B", false)
        let text = try String(contentsOf: root.appendingPathComponent("index.json"), encoding: .utf8)
        #expect(text.contains("MMM-C") && text.contains("MMM-B"))
    }

    @Test func aFileThatCantBeReadIsNotWrittenOver() throws {
        let root = try folder("[\(record)]"), index = root.appendingPathComponent("index.json")
        try FileManager.default.setAttributes([.posixPermissions: 0], ofItemAtPath: index.path)
        let c = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(!c.startSet { try self.set() })
        #expect(c.install(try set()[0].package, hosts: []))
        let kept = try #require(try FileManager.default.contentsOfDirectory(atPath: root.path).first { $0.hasPrefix("index-damaged-") })
        let file = root.appendingPathComponent(kept)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        #expect(try String(contentsOf: file, encoding: .utf8).contains("MMM-B"))
    }
}
