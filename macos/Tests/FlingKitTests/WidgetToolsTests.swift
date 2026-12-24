// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Combine
import Foundation
import Testing
@testable import FlingKit

private struct ToolsNoProcesses: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
}

/// `flingport.tools` and the first set of mini apps, as on the PC.
@MainActor @Suite(.serialized) struct WidgetToolsTests {
    typealias No = WidgetBridge.Refusal

    private func card(_ module: String = ToolsWidgetProvider.module, _ p: Set<WidgetPermission> = [.tools]) -> InstalledWidget {
        InstalledWidget(module: module, version: "1", permissions: p, needsServer: false, hosts: [], config: "{}", height: 0, enabled: true)
    }

    private func bridge(_ w: InstalledWidget, _ p: WidgetProvider) -> WidgetBridge {
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("store.json")),
                             tv: FakeWidgetTV(), provider: { ["tools", "agent"].contains($0) ? p : nil })
        b.active = true
        return b
    }

    @Test func onlyFlingPortsOwnCardAndOnlyTheFixedActions() async {
        let before = WidgetBridge.ownToolsModule
        defer { WidgetBridge.ownToolsModule = before }
        var ran: [TVTool] = [], offer = TVToolOffer(actions: [.screenshot, .reboot, .connect], online: true)
        let p = ToolsWidgetProvider(changes: Empty().eraseToAnyPublisher(), offer: { offer }) { ran.append($0); return $0 != .screenshot }
        WidgetBridge.ownToolsModule = { _ in false }
        for method in ["tools.get", "tools.run"] {
            #expect(await bridge(card(), p).call(method, #"{"action":"reboot"}"#) == .error(No.permission), "a stranger under our name")
        }
        WidgetBridge.ownToolsModule = { $0.module == ToolsWidgetProvider.module }
        #expect(await bridge(card("MMM-Other"), p).call("tools.run", #"{"action":"reboot"}"#) == .error(No.permission))
        #expect(await bridge(card(ToolsWidgetProvider.module, []), p).call("tools.run", #"{"action":"reboot"}"#) == .error(No.permission))
        for bad in ["{}", #"{"action":"rm -rf"}"#, #"{"action":1}"#, #"{"action":"reboot","ip":"192.0.2.1"}"#] {
            #expect(await bridge(card(), p).call("tools.run", bad) == .error(No.args), "\(bad)")
        }
        #expect(await bridge(card(), p).call("tools.run", #"{"action":"optimize"}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(ran.isEmpty)
        #expect(await bridge(card(), p).call("tools.run", #"{"action":"reboot"}"#) == .json("true"))
        #expect(await bridge(card(), p).call("tools.run", #"{"action":"screenshot"}"#) == .error(No.failed))
        offer.online = false
        #expect(await bridge(card(), p).call("tools.run", #"{"action":"reboot"}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(await bridge(card(), p).call("tools.run", #"{"action":"connect"}"#) == .json("true"), "a window of FlingPort's")
        #expect(ran == [.reboot, .screenshot, .connect])
    }

    @Test func theCardHearsOfAChangeAndHidesWithNothingToDo() {
        let changes = PassthroughSubject<Void, Never>()
        var offer = TVToolOffer(), told = 0, empty: [Bool] = []
        let p = ToolsWidgetProvider(changes: changes.eraseToAnyPublisher(), offer: { offer }) { _ in true }
        p.widgetEvent = { _ in told += 1 }
        p.onEmpty = { empty.append($0) }
        changes.send()
        #expect(told == 0 && empty == [true])
        offer = TVToolOffer(actions: [.input], online: true)
        changes.send(); changes.send()
        #expect(told == 1 && empty == [true, false])
    }

    @Test func whatIsOfferedFollowsTheTV() {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: ToolsNoProcesses()))
        #expect(TVToolOffer(state: state, adb: nil) == TVToolOffer(), "no TV")
        state.selectedDevice = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Demo")
        #expect(TVToolOffer(state: state, adb: nil).actions == [.connect])
        #expect(TVToolOffer(state: state, adb: "192.0.2.11").actions == [.connect], "ADB to another TV")
        let linked = TVToolOffer(state: state, adb: "192.0.2.10")
        #expect(linked.actions == [.screenshot, .settings, .optimize, .reboot] && linked.online)
    }

    private func package(_ name: String) throws -> WidgetPackage {
        try WidgetPackage(files: [name + ".js": Data(#"Module.register("\#(name)", {});"#.utf8)])
    }

    @Test func theFirstSetIsOnlyForWhoeverNeverHadAList() throws {
        let set = { [(package: try self.package("MMM-A"), start: nil as BundledWidget?), (package: try self.package("MMM-B"), start: nil)] }
        let root = FakeModule.tempFolder().appendingPathComponent("widgets")
        let c = WidgetCenter(library: WidgetLibrary(root: root))
        struct Missing: Error {}
        #expect(!c.startSet { throw Missing() } && WidgetLibrary(root: root).isNew, "a module missing: the next start does it")
        #expect(c.startSet(set) && c.widgets.map(\.id) == ["MMM-A", "MMM-B"] && c.shown.count == 2)
        #expect(WidgetLibrary(root: root).widgets.map(\.id) == ["MMM-A", "MMM-B"])
        c.setIdle("MMM-B", true)
        #expect(c.shown.map(\.id) == ["MMM-A"] && c.widgets.count == 2)
        c.remove("MMM-A"); c.remove("MMM-B")
        let again = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(!again.startSet(set) && again.widgets.isEmpty, "taken off stays off")

        let broken = FakeModule.tempFolder().appendingPathComponent("widgets")
        try FileManager.default.createDirectory(at: broken, withIntermediateDirectories: true)
        try Data("{oops".utf8).write(to: broken.appendingPathComponent("index.json"))
        #expect(!WidgetCenter(library: WidgetLibrary(root: broken)).startSet(set))
        #expect(!WidgetCenter(library: WidgetLibrary(root: broken)).startSet(set), "the next start too")
    }

    /// "Fill with the TV's apps": the usual set goes, what the person added or renamed stays.
    @Test func theTilesAreFilledFromTheTV() {
        let usual = FavoriteApps.defaults
        var renamed = usual[0]; renamed.name = "Mine"
        let mine = FavoriteApp(package: "org.example.mine")
        let many = (0..<20).map { "org.example.app\($0)" }
        let listed = ["com.google.android.tvlauncher", usual[0].package] + many + [mine.package, many[0]]
        let out = FavoriteApps.filled([renamed, usual[1], mine], listed: listed) { $0 == many[0] ? "Zero" : nil }
        #expect(out.count == FavoriteApps.maxCount && out.first?.name == "Mine" && out[1].name == "Zero")
        #expect(out.last?.package == mine.package && !out.contains { $0.id == usual[1].id })
        #expect(FavoriteApps.offersFill([renamed, usual[1], mine], listed: listed))
        #expect(!FavoriteApps.offersFill([mine], listed: listed), "a set of the person's own")
        #expect(!FavoriteApps.offersFill([usual[0]], listed: [usual[0].package]), "nothing else there")
    }

    static let cleaned = """
        MemAvailable:     500000 kB\r
        /dev/block/dm-5  5000000 4000000   900000  82% /data\r
        ---\r
        MemAvailable:     500100 kB\r
        /dev/block/dm-5  5000000 3999998   900002  82% /data\r
        done\r

        """

    /// What "Free up memory" freed, and the plain numbers of the TV's state.
    @Test func theAgentsNumbers() {
        #expect(AgentClean(Self.cleaned).map { [$0.ram, $0.disk] } == [100 * 1024, 2 * 1024])
        #expect(AgentClean(Self.cleaned.replacingOccurrences(of: "500100", with: "400000"))?.ram == 0, "never less than nothing")
        for cut in ["done", "---", "500100 kB", "900002"] { #expect(AgentClean(Self.cleaned.replacingOccurrences(of: cut, with: "")) == nil) }
        #expect(AgentClean("") == nil && AgentClean("done") == nil)
        let f = AgentLook.facts(["ram_free": "734003200", "disk_total": "oops", "temp_c": "47.6", "wifi_rssi": "-58", "network": "wifi",
                                 "ram_total": "nan", "disk_free": "1e300", "uptime": "5"])
        #expect(f == .init(numbers: ["ramFree": 734_003_200, "temp": 48, "rssi": -58]))
        #expect(AgentLook.facts(["network": "ethernet"]).wired && AgentLook.facts([:]) == .init())
    }

    /// °C or °F: written into the config beside what is there, and an unknown one is the default.
    @Test func theUnitsOfTheCards() {
        let climate = "MMM-FlingPortClimate", agent = AgentWidgetProvider.module
        #expect(WidgetUnits.read("{}", climate) == "source" && WidgetUnits.read("{}", agent) == "C")
        #expect(WidgetUnits.read(#"{"units":"K"}"#, agent) == "C" && WidgetUnits.read(#"{"units":"source"}"#, agent) == "C")
        #expect(WidgetUnits.read("{oops", climate) == nil && WidgetUnits.write("F", "{oops") == "{oops")
        let out = WidgetUnits.write("F", #"{"showMode":false,"units":"C"}"#)
        #expect(WidgetUnits.read(out, climate) == "F" && WidgetJSON.object(out)?["showMode"] as? Bool == false)
        #expect(WidgetUnits.choices("MMM-FlingPortNow").isEmpty)
    }

    /// `flingport.agent`: each action only in the state it is for, and only for FlingPort's own card.
    @Test func theAgentsCard() async {
        let before = WidgetBridge.ownAgentModule
        defer { WidgetBridge.ownAgentModule = before }
        let changes = PassthroughSubject<Void, Never>()
        var place: AgentWidgetProvider.Place? = .init(ip: "192.0.2.10", adb: false), look = AgentLook(.missing)
        var did: [String] = [], empty: [Bool] = [], brings = true, fresh: [Bool] = [], freed: AgentClean?
        let p = AgentWidgetProvider(changes: changes.eraseToAnyPublisher(), place: { place }, read: { fresh.append($0); return look }, connect: { did.append("connect") },
                                    bring: { did.append("bring"); if brings { look = AgentLook(.ok, code: 9, dim: 0) } },
                                    clean: { did.append("clean"); return freed },
                                    dim: { did.append("dim \($0)"); return .success($0 == 80 ? 0 : $0) })
        p.onEmpty = { empty.append($0) }
        let b = bridge(card(AgentWidgetProvider.module, [.agent]), p)
        WidgetBridge.ownAgentModule = { _ in false }
        for m in ["agent.get", "agent.run", "agent.dim"] { #expect(await b.call(m, #"{"action":"install"}"#) == .error(No.permission)) }
        WidgetBridge.ownAgentModule = { $0.module == AgentWidgetProvider.module }
        func state() async -> String? {
            guard case .json(let t) = await b.call("agent.get", "{}") else { return nil }
            return WidgetJSON.object(t)?["state"] as? String
        }
        func got() async -> String {
            guard case .json(let t) = await bridge(card(AgentWidgetProvider.module, [.agent]), p).call("agent.get", "{}") else { return "" }
            return t
        }
        func call(_ m: String, _ a: String) async -> WidgetBridge.Reply {      // a bridge of its own: its limit is per second
            await bridge(card(AgentWidgetProvider.module, [.agent]), p).call(m, a)
        }
        #expect(await state() == "noadb")
        #expect(await call("agent.run", #"{"action":"install"}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(await call("agent.run", #"{"action":"connect"}"#) == .json("true"))
        place?.adb = true
        changes.send()
        #expect(await state() == "checking")
        await p.refresh()
        #expect(await state() == "missing")
        for bad in [#"{"action":"uninstall"}"#, #"{"action":"install","ip":"x"}"#, "{}"] { #expect(await call("agent.run", bad) == .error(No.args)) }
        #expect(await call("agent.run", #"{"action":"start"}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(await call("agent.dim", #"{"level":20}"#) == .error(ToolsWidgetProvider.notOffered))
        brings = false
        #expect(await call("agent.run", #"{"action":"install"}"#) == .error(No.failed), "refused on the TV")
        #expect(await state() == "missing")
        brings = true
        #expect(await call("agent.run", #"{"action":"install"}"#) == .json("true"))
        #expect(await state() == "ok")
        for bad in ["30", "true", "100", #""20""#] { #expect(await call("agent.dim", #"{"level":\#(bad)}"#) == .error(No.args)) }
        #expect(await call("agent.dim", #"{"level":40}"#) == .json("true"))
        #expect(await call("agent.dim", #"{"level":80}"#) == .error(No.failed), "the TV didn't let it")
        #expect(did == ["connect", "bring", "bring", "dim 40", "dim 80"])
        #expect(await call("agent.run", #"{"action":"clean"}"#) == .error(No.failed), "it didn't get to the end")
        freed = AgentClean(Self.cleaned)
        look.facts = AgentLook.facts(["ram_free": "1000", "network": "ethernet"])
        fresh = []
        #expect(await call("agent.run", #"{"action":"clean"}"#) == .json(#"{"disk":2048,"ram":102400}"#))
        #expect(fresh == [true] && did.last == "clean", "read again, now")
        #expect(WidgetJSON.object(await got())?["facts"] as? NSDictionary == ["ramFree": 500_100 * 1024, "diskFree": 900_002 * 1024, "wired": true], "the command's own numbers")
        look.state = .silent
        #expect(await call("agent.run", #"{"action":"refresh"}"#) == .json("true"))
        #expect(WidgetJSON.object(await got())?["facts"] == nil, "nobody there to say them")
        #expect(await call("agent.run", #"{"action":"clean"}"#) != .error(ToolsWidgetProvider.notOffered))
        look.state = .missing
        await p.refresh()
        #expect(await call("agent.run", #"{"action":"clean"}"#) == .error(ToolsWidgetProvider.notOffered))
        look.state = .ok
        await p.refresh()
        place?.adb = false
        changes.send()
        #expect(await state() == "ok", "asleep: what was known stays")
        #expect(await call("agent.dim", #"{"level":40}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(await call("agent.run", #"{"action":"refresh"}"#) == .error(ToolsWidgetProvider.notOffered))
        place = .init(ip: "192.0.2.11", adb: true)
        changes.send()
        #expect(await state() == "checking", "another TV")
        place = nil
        changes.send()
        #expect(empty == [false, true])
    }
}
