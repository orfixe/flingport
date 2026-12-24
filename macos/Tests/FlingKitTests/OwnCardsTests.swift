// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Combine
import Foundation
import JavaScriptCore
import Testing
@testable import FlingKit

/// FlingPort's own cards, the real files of desktop/mm/modules, against the Mac's bridge.
@MainActor @Suite struct OwnCardsTests {
    static let modules: URL = {
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/", !FileManager.default.fileExists(atPath: dir.path + "/desktop/mm/modules/own.json") { dir.deleteLastPathComponent() }
        return dir.appendingPathComponent("desktop/mm/modules")
    }()
    static let agent = AgentWidgetProvider.module, dim = AgentWidgetProvider.dimModule
    typealias No = WidgetBridge.Refusal

    private func package(_ name: String) throws -> WidgetPackage { try WidgetPackage.read(folder: Self.modules.appendingPathComponent(name)) }
    private func center(_ names: [String]) throws -> WidgetCenter {
        let c = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder()))
        for n in names { #expect(c.install(try package(n), hosts: [])) }
        return c
    }

    final class TV: WidgetTV {
        var state = WidgetState(), did: [String] = []
        func widgetState() -> WidgetState { state }
        func widgetKey(_ code: Int32) async throws { did.append("key \(code)") }
        func widgetVolume(_ percent: Int) async throws { did.append("volume \(percent)") }
        func widgetLaunch(_ url: URL) async throws { did.append("launch") }
    }

    /// What the card's own model makes of an answer of the bridge.
    private func read(_ module: String, _ file: String, _ model: String, _ json: String, _ what: String) throws -> Any? {
        let js = try #require(JSContext())
        js.evaluateScript(try String(contentsOf: Self.modules.appendingPathComponent(module).appendingPathComponent(file), encoding: .utf8))
        let v = js.evaluateScript("(() => { const M = globalThis.\(model), a = M.read(\(json)); return \(what); })()")
        #expect(js.exception == nil, "\(js.exception?.toString() ?? "")")
        return v?.toObject()
    }

    @Test func theDimmingCardAsItComes() async throws {
        let p = try package(Self.dim)
        #expect(Set(p.module.permissions) == [.dim])
        #expect(!BundledWidget.startSet(agent: true, climate: true).contains(Self.dim), "from the catalogue")
        let own = WidgetBridge.ownDimModule
        defer { WidgetBridge.ownDimModule = own }
        let changes = PassthroughSubject<Void, Never>(), tv = TV()
        tv.state.tvID = "one"
        var place: AgentWidgetProvider.Place? = .init(ip: "192.0.2.10", adb: true), look = AgentLook(.missing)
        var did: [String] = [], answer: Result<Int, AgentWidgetProvider.DimFailure>?
        let provider = AgentWidgetProvider(changes: changes.eraseToAnyPublisher(), place: { place }, read: { _ in look }, connect: { did.append("connect") },
                                           bring: { did.append("bring"); look = AgentLook(.ok, code: 9, dim: 0) }, clean: { did.append("clean"); return nil },
                                           dim: { did.append("dim \($0)"); return answer ?? .success($0) })
        let c = try center([Self.dim]), w = try #require(c.widgets.first)
        func call(_ m: String, _ a: String = "{}") async -> WidgetBridge.Reply {      // its own bridge: the limit is per second
            let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")), tv: tv, provider: { $0 == "agent" ? provider : nil })
            b.active = true
            return await b.call(m, a)
        }
        func card(_ what: String) async throws -> Any? {
            guard case .json(let t) = await call("agent.get") else { return nil }
            return try read(Self.dim, "dim-model.js", "FlingPortDim", t, what)
        }
        WidgetBridge.ownDimModule = { _ in false }
        #expect(await call("agent.dim", #"{"level":40}"#) == .error(No.permission), "only FlingPort's own files")
        WidgetBridge.ownDimModule = { $0.module == Self.dim }
        await provider.refresh()
        #expect(try await card("M.action(a)") as? String == "install")
        for a in ["clean", "refresh"] { #expect(await call("agent.run", #"{"action":"\#(a)"}"#) == .error(No.permission)) }
        #expect(await call("agent.run", #"{"action":"install"}"#) == .json("true"))
        #expect(try await card("[M.ready(a), a.dim, a.tv]") as? NSArray == [true, 0, "one"])
        #expect(await call("agent.dim", #"{"level":40}"#) == .json("true"))
        #expect(try await card("a.dim") as? Int == 40)
        // ADB went: the levels stay while a press may connect it
        place = .init(ip: "192.0.2.10", adb: false, again: true)
        changes.send()
        #expect(try await card("[M.ready(a), a.online]") as? NSArray == [true, false])
        #expect(await call("agent.dim", #"{"level":60}"#) == .json("true"))
        answer = .failure(.noway)
        #expect(await call("agent.dim", #"{"level":80}"#) == .error("noway"))
        answer = .failure(.overlay)
        #expect(await call("agent.dim", #"{"level":80}"#) == .error("overlay"))
        #expect(try await card("a.dim") as? Int == 60, "what didn't work isn't shown as done")
        place = .init(ip: "192.0.2.10", adb: false)                  // disconnected by the person
        changes.send()
        #expect(try await card("[M.ready(a), M.action(a)]") as? NSArray == [false, "connect"])
        #expect(await call("agent.dim", #"{"level":20}"#) == .error(ToolsWidgetProvider.notOffered))
        #expect(did == ["bring", "dim 40", "dim 60", "dim 80", "dim 80"])
        place = .init(ip: "192.0.2.10", adb: false, asking: true)
        look = AgentLook(.noadb)
        let fresh = AgentWidgetProvider(changes: changes.eraseToAnyPublisher(), place: { place }, read: { _ in nil }, connect: {}, bring: {}, clean: { nil }, dim: { _ in .failure(.failed) })
        #expect((try await fresh.widgetCall("get", [:]) as? [String: Any])?["state"] as? String == "asking")
    }

    /// A press meant for the TV the card was told of doesn't go to the next one, of the same name too.
    @Test func aPressIsForTheTVTheCardKnows() async throws {
        let tv = TV(), c = try center(["MMM-FlingPortKeys"]), w = try #require(c.widgets.first)
        tv.state.tvName = "Den"; tv.state.tvID = "one"
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")), tv: tv)
        b.active = true
        guard case .json(let t) = await b.call("state", "{}") else { Issue.record("no state"); return }
        #expect((WidgetJSON.object(t)?["tv"] as? [String: Any])?["id"] as? String == "one")
        #expect(await b.call("key", #"{"key":"HOME"}"#) == .json("true"))
        tv.state.tvID = "two"
        #expect(await b.call("key", #"{"key":"POWER"}"#) == .error("switched"))
        #expect(await b.call("volume", #"{"level":5}"#) == .error("switched"))
        #expect(await b.call("launch", #"{"url":"https://example.com/a"}"#) == .error("switched"))
        #expect(tv.did == ["key \(ATVKeyCode.home)"])
        _ = await b.call("state", "{}")
        #expect(await b.call("key", #"{"key":"HOME"}"#) == .json("true"))
    }

    @Test func aCardIsToldOnlyWhatItMayUse() throws {
        let c = try center(["MMM-FlingPortMute"]), w = try #require(c.widgets.first)
        var s = WidgetState()
        s.can = WidgetCan(keys: ["MUTE"], volume: true, launch: .yes)
        s.sound = .init(level: 7, max: 15, muted: nil, of: "Den")
        let page = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")), tv: nil).page(s)
        #expect(page["can"] as? NSDictionary == ["keys": ["MUTE"], "volume": false, "launch": false])
        #expect(page["sound"] as? NSDictionary == ["level": 7, "max": 15, "muted": NSNull(), "of": "Den"])
    }

    /// The sign tells two TVs of one name apart, holds no address, and follows a TV to its new one.
    @Test func theSignOfATV() async {
        let a = TVBench.net(.roku, ip: "192.0.2.30", name: "Den", mac: "aa:bb:cc:00:00:01"), b = TVBench.net(.roku, ip: "192.0.2.31", name: "Den", mac: "aa:bb:cc:00:00:02")
        let s = TVBench.state(net: [a, b]), tv = AppStateWidgetTV(state: s, look: { WidgetLook() }, cast: { _ in })
        TVBench.choose(s, a.device)
        let one = tv.widgetState().tvID
        TVBench.choose(s, b.device)
        let two = tv.widgetState().tvID
        TVBench.choose(s, a.device)
        #expect(one != nil && two != nil && one != two && tv.widgetState().tvID == one)
        #expect(one?.contains("192.0.2") == false)
        #expect(tv.widgetState().sound == nil && tv.widgetState().volume == nil, "a Roku tells no level")
    }

    // MARK: somebody who has the cards of 1.0.0

    private static let oldAgent = #"Module.register("MMM-FlingPortAgent", { dim (n) { flingport.agent.dim(n); } });"#

    private func old() throws -> WidgetCenter {
        let folder = FakeModule.tempFolder().appendingPathComponent(Self.agent)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data(Self.oldAgent.utf8).write(to: folder.appendingPathComponent(Self.agent + ".js"))
        try Data(#"{"name":"mmm-flingportagent","version":"1.0.0","license":"MIT","flingport":{"permissions":["agent"],"hosts":[]}}"#.utf8).write(to: folder.appendingPathComponent("package.json"))
        let c = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder()))
        #expect(c.install(try package("MMM-FlingPortNow"), hosts: []))
        #expect(c.install(try WidgetPackage.read(folder: folder), hosts: []))
        #expect(c.install(try package("MMM-FlingPortKeys"), hosts: []))
        return c
    }

    @Test func theOldAgentCardLeavesTheDimmingBesideIt() throws {
        let c = try old(), dim = try package(Self.dim)
        #expect(c.splitDim(dim))
        #expect(c.upgrade(try package(Self.agent)))
        #expect(c.widgets.map(\.module) == ["MMM-FlingPortNow", Self.agent, Self.dim, "MMM-FlingPortKeys"])
        #expect(c.widgets[2].auto && c.widgets[2].permissions == [.dim])
        c.remove(Self.dim)
        #expect(!c.splitDim(dim), "once: taken off, it stays off")
        let fresh = try center([Self.agent])
        #expect(!fresh.splitDim(dim), "today's card never dimmed")
    }

    /// A card installed before still dims, with the permission it has.
    @Test func theOldCardStillDims() async throws {
        let own = WidgetBridge.ownAgentModule
        defer { WidgetBridge.ownAgentModule = own }
        WidgetBridge.ownAgentModule = { $0.module == Self.agent }
        let p = AgentWidgetProvider(changes: Empty().eraseToAnyPublisher(), place: { .init(ip: "192.0.2.10", adb: true) }, read: { _ in AgentLook(.ok, code: 9, dim: 0) },
                                    connect: {}, bring: {}, clean: { nil }, dim: { .success($0) })
        await p.refresh()
        let w = try #require(try old().widgets.first { $0.module == Self.agent })
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")), tv: nil, provider: { _ in p })
        b.active = true
        #expect(await b.call("agent.dim", #"{"level":40}"#) == .json("true"))
    }

    /// "Now on TV" of a saved list: still there, and not shown beside the panel's own card.
    @Test func nowOnTVIsNeitherLostNorTwice() throws {
        let now = "MMM-FlingPortNow", root = FakeModule.tempFolder()
        #expect(!BundledWidget.startSet().contains(now))
        let c = WidgetCenter(library: WidgetLibrary(root: root))
        c.install(try package(now), hosts: [])
        c.install(try package("MMM-FlingPortKeys"), hosts: [])
        let next = WidgetCenter(library: WidgetLibrary(root: root))          // FlingPort started again
        #expect(next.startSet { Issue.record("the list isn't new"); return [] } == false)
        #expect(next.shown.map(\.module) == [now, "MMM-FlingPortKeys"])
        next.setCovered(PanelCards.covered(PanelNow(layout: .standard, ownNow: true)))
        #expect(next.shown.map(\.module) == ["MMM-FlingPortKeys"] && next.widgets.map(\.module) == [now, "MMM-FlingPortKeys"])
        next.move(now, by: 1)
        #expect(next.shown.map(\.module) == ["MMM-FlingPortKeys"], "a change of the list doesn't bring it back")
        next.setCovered(PanelCards.covered(PanelNow(layout: .standard)))
        #expect(next.shown.map(\.module) == ["MMM-FlingPortKeys", now])
        #expect(WidgetLibrary(root: root).widgets.count == 2)
    }
}
