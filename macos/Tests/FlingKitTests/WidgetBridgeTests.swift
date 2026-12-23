// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

@MainActor
final class FakeWidgetTV: WidgetTV {
    var state = WidgetState()
    var keys: [Int32] = [], volumes: [Int] = [], links: [String] = []
    func widgetState() -> WidgetState { state }
    func widgetKey(_ code: Int32) async throws { keys.append(code) }
    func widgetVolume(_ percent: Int) async throws { volumes.append(percent) }
    func widgetLaunch(_ url: URL) async throws { links.append(url.absoluteString) }
}

@MainActor
final class FakeClimate: WidgetProvider {
    var calls: [String] = []
    var activity: [Bool] = []
    var widgetEvent: ((Any) -> Void)?
    func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        calls.append(method)
        let out: [String: Any] = ["id": args["id"] ?? NSNull(), "name": "Hall 192.0.2.9", "target": args["target"] ?? NSNull()]
        return out
    }
    func widgetsActive(_ active: Bool) { activity.append(active) }
}

final class FakeClock { var now: TimeInterval = 100 }

@MainActor
struct WidgetBridgeTests {
    let tv = FakeWidgetTV()
    let clock = FakeClock()
    let root = FakeModule.tempFolder()
    typealias No = WidgetBridge.Refusal

    private func bridge(_ p: Set<WidgetPermission>, provider: WidgetProvider? = nil, config: String = "{}") -> WidgetBridge {
        let w = InstalledWidget(module: "MMM-Demo", version: "1", permissions: p, needsServer: false, hosts: ["ok.example.com"],
                                config: config, height: 0, enabled: true)
        let store = WidgetKV(file: root.appendingPathComponent("store.json"))
        let clock = self.clock
        let b = WidgetBridge(widget: w, store: store, tv: tv, provider: { $0 == "climate" ? provider : nil },
                             clock: { clock.now })
        b.active = true
        return b
    }

    /// Every call that needs a permission is refused with all the others granted.
    @Test func eachPermissionIsItsOwn() async {
        let calls: [(String, String, WidgetPermission)] = [
            ("state", "{}", .state), ("key", #"{"key":"HOME"}"#, .keys), ("volume", #"{"level":10}"#, .volume),
            ("launch", #"{"url":"https://www.youtube.com/"}"#, .launch), ("climate.get", "{}", .climate),
            ("climate.setup", "{}", .climate), ("climate.set", #"{"id":"a","target":20}"#, .climateSet),
        ]
        let climate = FakeClimate()
        for (method, args, p) in calls {
            let others = Set(WidgetPermission.allCases).subtracting([p])
            let r = await bridge(others, provider: climate).call(method, args)
            #expect(r == .error(No.permission), "\(method)")
        }
        #expect(tv.keys.isEmpty && tv.volumes.isEmpty && tv.links.isEmpty)
        #expect(climate.calls.isEmpty)
        for (method, args, p) in calls {
            let r = await bridge([p], provider: climate).call(method, args)
            if case .error(let e) = r { Issue.record("\(method): \(e)") }
        }
        #expect(tv.keys == [3])
        #expect(tv.volumes == [10])
        #expect(tv.links == ["https://www.youtube.com/"])
        #expect(climate.calls == ["get", "setup", "set"])
    }

    @Test func unknownAndWrong() async {
        let b = bridge(Set(WidgetPermission.allCases))
        for m in ["shell", "", "adb", "climate.steal", "store.clear", "__proto__"] {
            let r = await b.call(m, "{}")
            #expect(r == .error(No.method))
        }
        let wrong = [("key", "{}"), ("key", #"{"key":3}"#), ("key", #"{"key":"SHELL"}"#), ("key", "nonsense"),
                     ("volume", #"{"level":true}"#), ("volume", #"{"level":"9"}"#), ("launch", #"{"url":"http://192.0.2.1/"}"#),
                     ("store.get", "[]"), ("resize", "{}")]
        for (m, a) in wrong {
            let r = await b.call(m, a)
            #expect(r == .error(No.args), "\(m) \(a)")
        }
        let loud = await b.call("volume", #"{"level":1000000000}"#)
        #expect(loud == .json("true"))
        #expect(tv.volumes == [100])
        #expect(tv.keys.isEmpty)
    }

    @Test func twentyKeysASecond() async {
        let b = bridge([.keys]), up = #"{"key":"UP"}"#
        var sent = 0
        for _ in 0..<60 {
            let r = await b.call("key", up)
            if r == .json("true") { sent += 1 }
        }
        #expect(sent == 20)
        #expect(tv.keys.count == 20)
        clock.now += 0.9
        let early = await b.call("key", up)
        #expect(early == .error(No.busy))
        clock.now += 0.2
        let later = await b.call("key", up)
        #expect(later == .json("true"))
    }

    @Test func closedPanelRefusesEverything() async {
        let b = bridge(Set(WidgetPermission.allCases))
        b.active = false
        for m in ["boot", "state", "key", "store.get", "climate.get"] {
            let r = await b.call(m, "{}")
            #expect(r == .error(No.paused))
        }
    }

    private func object(_ r: WidgetBridge.Reply) throws -> [String: Any] {
        guard case .json(let text) = r else { throw WidgetError("refused") }
        #expect(!text.contains("192.0.2"))
        return try #require(WidgetJSON.object(text))
    }

    /// The page itself (boot) gets the real language; `state` keeps docs/widgets-guide.md's "en" or "ru".
    @Test func theLanguageAPageIsTold() async throws {
        for (lang, state) in [("de", "en"), ("ar", "en"), ("ru", "ru"), ("en", "en")] {
            tv.state.look.lang = lang
            #expect(try object(await bridge([]).call("boot", "{}"))["lang"] as? String == lang)
            #expect(try object(await bridge([.state]).call("state", "{}"))["lang"] as? String == state)
        }
    }

    @Test func stateHasNoAddresses() async throws {
        tv.state.tvName = "192.0.2.44"
        tv.state.title = "http://192.0.2.4:8010/a.mp4"
        let o = try object(await bridge([.state]).call("state", "{}"))
        #expect(Set(o.keys) == ["tv", "app", "title", "playing", "volume", "lang", "theme", "motion"])
        let inner = try #require(o["tv"] as? [String: Any])
        #expect(Set(inner.keys) == ["name", "online"])
    }

    @Test func bootTellsNothingAboutTheTV() async throws {
        tv.state.tvName = "Living room TV"
        let o = try object(await bridge([], config: #"{"a":[1,2]}"#).call("boot", "{}"))
        #expect(Set(o.keys) == ["module", "config", "lang", "theme", "motion", "height"])
        #expect(o["module"] as? String == "MMM-Demo")
        let config = o["config"] as? [String: [Int]]
        #expect(config?["a"] == [1, 2])
    }

    @Test func store() async {
        let b = bridge([])
        let empty = await b.call("store.get", #"{"key":"a"}"#)
        #expect(empty == .json("null"))
        let saved = await b.call("store.set", #"{"key":"a","value":{"x":[1,null]}}"#)
        #expect(saved == .json("true"))
        let back = await b.call("store.get", #"{"key":"a"}"#)
        #expect(back == .json(#"{"x":[1,null]}"#))
        let big = #"{"key":"b","value":""# + String(repeating: "x", count: 65_536) + #""}"#
        let tooBig = await b.call("store.set", big)
        #expect(tooBig == .error(No.size))
        let flood = await b.call("store.set", String(repeating: " ", count: WidgetBridge.maxMessage + 1))
        #expect(flood == .error(No.size))
    }

    @Test func blockedHostsAreOnlySuggestions() async {
        let b = bridge([])
        var told: [String] = []
        b.onBlocked = { told.append($0) }
        for h in ["new.example.com", "ok.example.com", "192.168.1.1", "router.local", "a b"] {
            _ = await b.call("blocked", "{\"host\":\"\(h)\"}")
        }
        #expect(told == ["new.example.com"])
        #expect(b.widget.hosts == ["ok.example.com"])
    }

    @Test func climateWithoutAProvider() async {
        let b = bridge([.climate, .climateSet])
        let got = await b.call("climate.get", "{}")
        #expect(got == .json(#"{"configured":false,"sources":[]}"#))
        let set = await b.call("climate.set", #"{"id":"a","target":20}"#)
        #expect(set == .error(No.notSetUp))
    }

    @Test func climateProvider() async {
        let r = await bridge([.climateSet], provider: FakeClimate()).call("climate.set", #"{"id":"a","target":20}"#)
        #expect(r == .json(#"{"id":"a","name":"Hall","target":20}"#))
    }

    /// "+" and the panel closed at once: the thermostat still gets it; nothing else, and not later.
    @Test func theLastTapStillGoesWhenThePanelCloses() async {
        let b = bridge([.climate, .climateSet], provider: FakeClimate())
        b.closing()
        let set = #"{"id":"a","target":20}"#
        #expect(await b.call("climate.set", set) == .json(#"{"id":"a","name":"Hall","target":20}"#))
        #expect(await b.call("climate.get", "{}") == .error(No.paused))
        clock.now += 1.1
        #expect(await b.call("climate.set", set) == .error(No.paused))
        b.closing()                                               // closed already: no new moment
        #expect(await b.call("climate.set", set) == .error(No.paused))
    }

    @Test func providerRunsOnlyWhileAWidgetMayRead() throws {
        let center = WidgetCenter(library: WidgetLibrary(root: root))
        let climate = FakeClimate()
        center.register(climate, for: "climate")
        center.setVisible(true)
        #expect(!climate.activity.contains(true))                 // no widget: no polling
        center.setVisible(false)
        let p = try FakeModule.package(json: #"{"flingport":{"permissions":["climate"]}}"#)
        #expect(center.install(p, hosts: []))
        #expect(!climate.activity.contains(true))                 // closed panel: no polling
        center.setVisible(true)
        #expect(climate.activity.last == true)
        center.setEnabled("MMM-Demo", false)
        #expect(climate.activity.last == false)
    }

    @Test func messagesOnlyFromTheWidgetsOwnPage() {
        let key = WidgetModule.key("MMM-Demo"), other = WidgetModule.key("MMM-Other")
        #expect(WidgetMessages.accepts(mainFrame: true, scheme: "flingwidget", host: key, key: key))
        #expect(!WidgetMessages.accepts(mainFrame: false, scheme: "flingwidget", host: key, key: key))
        #expect(!WidgetMessages.accepts(mainFrame: true, scheme: "https", host: key, key: key))
        #expect(!WidgetMessages.accepts(mainFrame: true, scheme: "flingwidget", host: other, key: key))
        #expect(!WidgetMessages.accepts(mainFrame: true, scheme: "", host: "", key: key))
    }

    @Test func restartsEnd() {
        var r = WidgetRestarts()
        let first = r.again(at: 0), second = r.again(at: 1), third = r.again(at: 2), later = r.again(at: 400)
        #expect(first && second && !third && later)
    }
}
