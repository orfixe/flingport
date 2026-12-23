// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

private struct SleepNoProcesses: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

/// `flingport.sleep` for mini apps: FlingPort's one sleep timer, seen and set from a card (WidgetSleep.swift).
@MainActor @Suite struct WidgetSleepTests {
    private let tvA = DeviceInfo(ip: "192.0.2.10", name: "Bedroom", model: "Demo")
    private let tvB = DeviceInfo(ip: "192.0.2.11", name: "Living room", model: "Demo")
    typealias No = WidgetBridge.Refusal

    private func with(_ body: @MainActor (AppState, RemoteExtrasController, SleepWidgetProvider) async throws -> Void) async rethrows {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: SleepNoProcesses()))
        let name = "fling-tests-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        let c = RemoteExtrasController(state: state, store: d)
        try await body(state, c, SleepWidgetProvider(c))
    }

    private func bridge(_ p: Set<WidgetPermission>, _ provider: WidgetProvider?) -> WidgetBridge {
        let w = InstalledWidget(module: "MMM-Demo", version: "1", permissions: p, needsServer: false, hosts: [],
                                config: "{}", height: 0, enabled: true)
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("store.json")),
                             tv: FakeWidgetTV(), provider: { $0 == "sleep" ? provider : nil })
        b.active = true
        return b
    }

    private func object(_ r: WidgetBridge.Reply) -> [String: Any]? {
        guard case .json(let text) = r else { return nil }
        return WidgetJSON.object(text)
    }

    @Test func withNoTimerItSaysSo() async {
        await with { _, _, p in
            let o = object(await bridge([.sleep], p).call("sleep.get", "{}"))
            #expect(o?["until"] is NSNull)
            #expect(o?["fired"] as? Bool == false)
        }
    }

    @Test func bothCallsNeedThePermission() async {
        await with { state, c, p in
            state.selectedDevice = tvA
            let b = bridge(Set(WidgetPermission.allCases).subtracting([.sleep]), p)
            #expect(await b.call("sleep.get", "{}") == .error(No.permission))
            #expect(await b.call("sleep.set", #"{"minutes":15}"#) == .error(No.permission))
            #expect(c.sleepDeadline == nil)
        }
    }

    @Test func aCardSetsTheTimerOfTheMenuAndCancelsIt() async {
        await with { state, c, p in
            state.selectedDevice = tvA
            let b = bridge([.sleep], p)
            let before = Date().timeIntervalSince1970 * 1000
            let o = object(await b.call("sleep.set", #"{"minutes":15}"#))
            let until = try? #require(o?["until"] as? Double)
            #expect(abs((until ?? 0) - before - 15 * 60_000) < 5000)
            #expect(o?["fired"] as? Bool == false)
            #expect(c.sleepMinutesLeft == 15)                     // what the menu shows
            let off = object(await b.call("sleep.set", #"{"minutes":0}"#))
            #expect(off?["until"] is NSNull)
            #expect(c.sleepDeadline == nil)
        }
    }

    @Test func theMenusTimerIsTheCards() async {
        await with { state, c, p in
            state.selectedDevice = tvA
            c.setSleep(minutes: 30)
            let o = object(await bridge([.sleep], p).call("sleep.get", "{}"))
            let until = try? #require(o?["until"] as? Double), end = try? #require(c.sleepDeadline)
            #expect(abs((until ?? 0) / 1000 - (end?.timeIntervalSince1970 ?? 9)) < 0.01)        // whole seconds could round apart
        }
    }

    @Test(arguments: [#"{}"#, #"{"minutes":"15"}"#, #"{"minutes":1.5}"#, #"{"minutes":true}"#, #"{"minutes":-1}"#,
                      #"{"minutes":601}"#, #"{"minutes":null}"#])
    func onlyWholeMinutesFromNoneToSixHundred(_ args: String) async {
        await with { state, c, p in
            state.selectedDevice = tvA
            #expect(await bridge([.sleep], p).call("sleep.set", args) == .error(No.args))
            #expect(c.sleepDeadline == nil)
        }
    }

    @Test func theLongestAndTheShortestAreTaken() async {
        await with { state, c, p in
            state.selectedDevice = tvA
            let b = bridge([.sleep], p)
            #expect(object(await b.call("sleep.set", #"{"minutes":600}"#))?["until"] is Double)
            #expect(c.sleepMinutesLeft == 600)
            #expect(object(await b.call("sleep.set", #"{"minutes":1}"#))?["until"] is Double)
            #expect(c.sleepMinutesLeft == 1)
        }
    }

    /// The card says it itself: no line of FlingPort's own.
    @Test func withNoTVATimerIsRefusedAndNothingElseIsSaid() async {
        await with { state, c, p in
            let b = bridge([.sleep], p)
            #expect(await b.call("sleep.set", #"{"minutes":15}"#) == .error(SleepWidgetProvider.noTV))
            #expect(c.sleepDeadline == nil)
            #expect(state.lastError == nil)
            #expect(object(await b.call("sleep.set", #"{"minutes":0}"#))?["until"] is NSNull)     // nothing to cancel is no failure
        }
    }

    @Test func everyChangeIsToldWhoeverMadeIt() async {
        try? await with { state, c, p in
            state.selectedDevice = tvA
            var told: [[String: Any]] = []
            p.widgetEvent = { if let o = $0 as? [String: Any] { told.append(o) } }
            c.setSleep(minutes: 30)                               // the menu
            _ = try await p.widgetCall("set", ["minutes": 15])    // a card
            c.setSleep(minutes: nil)
            #expect(told.count == 3)
            #expect(told.prefix(2).allSatisfy { $0["until"] is Int })
            #expect(told.last?["until"] is NSNull)
            c.setSleep(minutes: nil)                              // no change, no news
            #expect(told.count == 3)
        }
    }

    private func wait(_ what: @MainActor () -> Bool) async {
        for _ in 0..<200 where !what() { try? await Task.sleep(nanoseconds: 20_000_000) }
    }

    @Test func firedOnlyWhenTheTimerTurnedTheTVOff() async {
        await with { state, c, p in
            state.selectedDevice = tvA
            var keys: [Int32] = []
            state.adbKey = { keys.append($0); return true }
            var told: [[String: Any]] = []
            p.widgetEvent = { if let o = $0 as? [String: Any] { told.append(o) } }
            c.run(for: 0.1, tv: tvA)
            await wait { c.sleepFired }
            #expect(keys == [TVKey.sleep])
            #expect(p.data["fired"] as? Bool == true)
            #expect(p.data["until"] is NSNull)
            #expect(told.last?["fired"] as? Bool == true)
            // a new timer takes the news away
            c.setSleep(minutes: 5)
            #expect(p.data["fired"] as? Bool == false)
        }
    }

    @Test func aTVThatDidNotGetTheCommandIsNotCalledOff() async {
        await with { state, c, p in
            state.selectedDevice = tvA                           // not paired, no ADB: nothing can be sent
            c.run(for: 0.05, tv: tvA)
            await wait { c.sleepDeadline == nil }
            try? await Task.sleep(nanoseconds: 100_000_000)
            #expect(p.data["fired"] as? Bool == false)
        }
    }

    @Test func firedIsForgottenWithAnotherTVACancelAndTurnOn() async {
        await with { state, c, p in
            state.adbKey = { _ in true }
            @MainActor func fire() async {
                state.selectedDevice = tvA
                c.run(for: 0.05, tv: tvA)
                await wait { c.sleepFired }
                #expect(c.sleepFired)
            }
            await fire()
            state.selectedDevice = tvB
            #expect(!c.sleepFired)
            await fire()
            c.setSleep(minutes: nil)
            #expect(!c.sleepFired)
            await fire()
            await c.turnOn()
            #expect(!c.sleepFired)
            // the same TV at a new address is still the one turned off
            await fire()
            let moved = DeviceInfo(ip: "192.0.2.99", name: tvA.name, model: tvA.model)
            state.devices = [moved]
            state.selectedDevice = moved
            #expect(c.sleepFired)
        }
    }
}

/// A mini app of FlingPort's own, added before, is brought to the version the app comes with (WidgetCenter.upgrade).
@MainActor @Suite struct WidgetUpgradeTests {
    private func package(_ version: String, _ permissions: String, js: String = "") throws -> WidgetPackage {
        let json = #"{"version":"\#(version)","flingport":{"permissions":[\#(permissions)]}}"#
        return try WidgetPackage(files: ["MMM-Demo.js": FakeModule.js + Data(js.utf8), "package.json": Data(json.utf8)])
    }

    @Test func versionsAreComparedAsNumbers() {
        #expect(BundledWidget.isNewer("1.1.0", than: "1.0.9"))
        #expect(BundledWidget.isNewer("1.10", than: "1.9"))
        #expect(BundledWidget.isNewer("1.0.0", than: ""))
        #expect(!BundledWidget.isNewer("1.1", than: "1.1.0"))
        #expect(!BundledWidget.isNewer("1.0.0", than: "1.1.0"))
        #expect(!BundledWidget.isNewer("next", than: "1.0"))
        #expect(!BundledWidget.isNewer("", than: ""))
        #expect(BundledWidget.isOwn("MMM-FlingPortSleep"))
        #expect(!BundledWidget.isOwn("MMM-FlingportWiFi"))
        #expect(!BundledWidget.isOwn("weather"))
    }

    @Test func aNewerVersionReplacesTheFilesAndKeepsWhatWasApproved() throws {
        let root = FakeModule.tempFolder()
        let center = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(center.install(try package("1.0.0", #""state""#), hosts: []))
        center.setHeight("MMM-Demo", 120)
        try center.setConfig("MMM-Demo", #"{"minutes":20}"#)
        center.setEnabled("MMM-Demo", false)
        #expect(center.upgrade(try package("1.1.0", #""state","keys""#, js: "// new")))
        let w = try #require(center.widgets.first)
        #expect(w.version == "1.1.0")
        #expect(w.permissions == [.state])                     // no new permission without the person
        #expect(w.height == 120)
        #expect(WidgetJSON.object(w.config)?["minutes"] as? Int == 20)
        #expect(!w.enabled)
        let file = center.installedFiles("MMM-Demo").appendingPathComponent("MMM-Demo.js")
        #expect(String(decoding: try Data(contentsOf: file), as: UTF8.self).hasSuffix("// new"))
    }

    @Test func theSameOrAnOlderVersionChangesNothing() throws {
        let center = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder()))
        #expect(center.install(try package("1.1.0", #""state""#), hosts: []))
        #expect(!center.upgrade(try package("1.1.0", #""state""#, js: "// other")))
        #expect(!center.upgrade(try package("1.0.0", #""state""#, js: "// other")))
        let file = center.installedFiles("MMM-Demo").appendingPathComponent("MMM-Demo.js")
        #expect(try Data(contentsOf: file) == FakeModule.js)
    }

    /// Added in 0.13.4 as MMM-Flingport…: today's files under the card's own name, unless somebody changed the copy.
    @Test func aCardWithTheOldNameGetsTodaysFilesAndKeepsItsName() throws {
        func files(_ name: String, _ version: String, _ more: String = "") throws -> WidgetPackage {
            try WidgetPackage(files: [name + ".js": Data("Module.register(\"\(name)\", {});\(more)".utf8), name + ".css": Data(".\(name) {}\r\n".utf8),
                                      "package.json": Data(#"{"version":"\#(version)"}"#.utf8)])
        }
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let center = WidgetCenter(library: WidgetLibrary(root: root))
        let was = try files("MMM-FlingportDemo", "1.0.0"), now = try files("MMM-FlingPortDemo", "1.1.0").named("MMM-FlingportDemo")
        #expect(now.digest == (try files("MMM-FlingportDemo", "1.1.0")).digest)
        #expect(center.install(was, hosts: []))
        #expect(!center.upgrade(now), "changed by somebody")
        center.shippedUnderOldName = [was.digest]
        #expect(center.upgrade(now))
        #expect(center.widgets.map(\.id) == ["MMM-FlingportDemo"] && center.widgets[0].version == "1.1.0")
        #expect(center.upgrade(try files("MMM-FlingportDemo", "1.2.0")), "and the next version too")
    }

    /// The PC's folder_digest of the same two files.
    @Test func theDigestIsThePCs() throws {
        let p = try WidgetPackage(files: ["MMM-Demo.js": FakeModule.js, "t/en.json": Data("{\r\n}".utf8)])
        #expect(p.digest == "c65abb5938a4e0d5c401d91b41d053c99d0c84b675732ad00be76e3cc2204c8d")
    }

    /// The modules in the repo (when the test runs inside it) can take an old name.
    @Test func theBundledModulesCanTakeAnOldName() throws {
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/", !FileManager.default.fileExists(atPath: dir.path + "/desktop/mm/modules/own.json") { dir.deleteLastPathComponent() }
        guard dir.path != "/" else { return }
        let modules = dir.appendingPathComponent("desktop/mm/modules")
        for name in try FileManager.default.contentsOfDirectory(atPath: modules.path) where BundledWidget.isOwn(name) {
            if name == "MMM-FlingPortTools" { continue }      // build.sh leaves it out: the Mac has no flingport.tools yet
            let p = try WidgetPackage.read(folder: modules.appendingPathComponent(name))
            let old = name.replacingOccurrences(of: "MMM-FlingPort", with: "MMM-Flingport"), q = try p.named(old)
            #expect(q.module.name == old && q.module.permissions == p.module.permissions)
            #expect(q.files.count == p.files.count && !q.files.values.contains { String(decoding: $0, as: UTF8.self).contains(name) })
        }
    }

    /// Weather left the set in 0.13.6: the card someone added in 0.13.5 is still "Погода", and it isn't offered again.
    @Test func aModuleThatLeftTheSetKeepsItsName() {
        var catalog = BundledWidget.read(catalog: Data(#"{"v":2,"modules":[{"module":"MMM-FlingPortNow","kind":"miniapp","title":{"en":"Now on TV","ru":"Сейчас на ТВ"}}]}"#.utf8), language: "ru")
        catalog.merge(BundledWidget.retired(language: "ru")) { a, _ in a }
        #expect(BundledWidget.find("weather", in: catalog)?.title == "Погода")
        #expect(BundledWidget.find("weather", in: catalog)?.notNeeded == ["api.bigdatacloud.net"])
        #expect(BundledWidget.retired(language: "en")["weather"]?.title == "Weather")
        // only the folders that came with this FlingPort are offered
        #expect(BundledWidget.offered(["MMM-FlingPortNow"], installed: [], catalog: catalog) == ["MMM-FlingPortNow"])
        #expect(BundledWidget.offered(["MMM-FlingPortNow"], installed: ["weather", "MMM-FlingPortNow"], catalog: catalog).isEmpty)
        // while the catalog still has it, the catalog's own word wins
        var both = BundledWidget.read(catalog: Data(#"{"modules":[{"module":"weather","title":{"en":"Forecast"}}]}"#.utf8), language: "en")
        both.merge(BundledWidget.retired(language: "en")) { a, _ in a }
        #expect(both["weather"]?.title == "Forecast")
    }

    @Test func aModuleThatIsNotThereIsNotAdded() throws {
        let center = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder()))
        #expect(!center.upgrade(try package("1.1.0", #""state""#)))
        #expect(center.widgets.isEmpty)
    }
}
