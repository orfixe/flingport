// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// The desktop remotes: what they show and what goes over the bridge (the Android widget's rules,
/// android/test/WidgetStateCheck.java).
struct DeskRemoteTests {
    let t = Date(timeIntervalSince1970: 1_000_000)
    func tv(online: Bool? = true, seen: Double? = 0, on: Bool? = true, power: Double? = nil, showing: String? = nil,
            volume: Int? = nil, muted: Bool = false) -> DeskRemote {
        DeskRemote(tv: "TV", online: online, seenAgo: seen, on: on, powerAgo: power, showing: showing,
                   volume: volume, muted: muted)
    }

    @Test func anOldAnswerSaysNothing() {
        #expect(tv().dot(asked: t, now: t + 60) == .online)
        #expect(tv(online: false).dot(asked: t, now: t + 60) == .offline)
        #expect(tv().dot(asked: t, now: t + DeskRemote.freshFor + 1) == .unknown)
        #expect(tv(seen: DeskRemote.freshFor).dot(asked: t, now: t + 1) == .unknown)
        #expect(tv(online: nil, seen: nil).dot(asked: t, now: t) == .unknown)
        #expect(tv().dot(asked: t, now: t - 1) == .unknown)              // the clock went back
        #expect(DeskRemote(online: true, seenAgo: 0).dot(asked: t, now: t) == .unknown)   // no TV chosen
        #expect(DeskRemote.lookAgain < DeskRemote.freshFor)
        #expect(!tv(on: false).lit(asked: t, now: t))                    // standby: there, but not lit
    }

    @Test func theUsualLine() {
        #expect(tv(showing: "YouTube").line(nil, asked: t, now: t) == "YouTube")
        #expect(tv().line(nil, asked: t, now: t) == "Online")
        #expect(tv(online: false, showing: "YouTube").line(nil, asked: t, now: t) == "Not answering")
        #expect(tv(on: false, showing: "YouTube").line(nil, asked: t, now: t) == "")
        #expect(tv(showing: "YouTube").line(nil, asked: t, now: t + 3600) == "Refresh")
    }

    @Test func aPressThenTheTVsOwnAnswer() {
        let p = DeskRemote.Press(action: "power", at: t, wasOn: true)
        #expect(tv().line(p, asked: t, now: t + 1) == "Turning off…")
        #expect(tv().line(p, asked: t, now: t + 1.9) == "Online")        // the TV said nothing: nothing is claimed
        #expect(tv(on: false, power: 0).line(p, asked: t, now: t + 1) == "Off")
        #expect(tv(on: false, power: 0).line(p, asked: t, now: t + 3) == "")
        #expect(tv().line(.init(action: "vol_up", at: t, wasOn: true), asked: t, now: t) == "Online")
        #expect(tv(on: nil).line(.init(action: "power", at: t), asked: t, now: t) == "Power…")
    }

    @Test func whyAKeyDidntGo() {
        let p = DeskRemote.Press(action: "ok", at: t, wasOn: true, failure: .notPaired)
        #expect(tv(showing: "YouTube").line(p, asked: t, now: t + 5) == "Pair the TV in the app")
        #expect(tv(showing: "YouTube").line(p, asked: t, now: t + 6) == "YouTube")
        for f in [DeskRemote.Failure.noTV, .notPaired, .noNetwork, .away, .notSent] {
            #expect(BridgeActions.Failure(f.rawValue, "").http == 409)   // the app's code comes back as the same reason
            let body = Data(#"{"ok":false,"code":"\#(f.rawValue)"}"#.utf8)
            #expect(DeskRemote.failure(status: 409, body: body) == f)
        }
        #expect(DeskRemote.failure(status: 503, body: Data()) == .notSent)
        #expect(DeskRemote.failure(status: 200, body: Data()) == nil)
    }

    /// Between two entries of a timeline nothing may change: the widget wouldn't show it.
    @Test func theTimelineHasEveryChange() {
        for (s, p) in [(tv(on: false, power: 1), DeskRemote.Press(action: "power", at: t - 0.5, wasOn: true)),
                       (tv(seen: 700, showing: "YouTube"), .init(action: "ok", at: t, failure: .away)),
                       (tv(), .init(action: "power", at: t, wasOn: true))] {
            let m = s.moments(p, asked: t)
            #expect(m.first == t)
            for i in stride(from: 0.0, to: 800, by: 0.25) {
                let now = t + i, shown = m.last { $0 <= now }!
                if m.contains(where: { abs($0.timeIntervalSince(now)) < 0.1 }) { continue }
                #expect(s.line(p, asked: t, now: shown) == s.line(p, asked: t, now: now), "\(i)")
            }
        }
    }

    @Test func theLevelIsTheTVsOrNone() {
        #expect(tv(volume: 35).level == "35 %")
        #expect(tv().level == "…")
        #expect(tv(on: false, volume: 35).level == "…")
        #expect(tv(volume: 35, muted: true).level == "Muted")
    }

    @Test func aLongNameGoesToItsEndAndBack() {
        #expect(DeskRemote.slideSteps(0) == 0 && DeskRemote.slide(0, step: 3) == 0)
        for over in [1.0, 56, 57, 300] {
            let n = DeskRemote.slideSteps(over), way = (0...n).map { DeskRemote.slide(over, step: $0) }
            #expect(way.first == 0 && way.last == 0 && way.max() == over)
            #expect(way.filter { $0 == over }.count >= 2, "its end stands still long enough to be read")
            #expect(zip(way, way.dropFirst()).allSatisfy { abs($0 - $1) <= DeskRemote.slideBy })
        }
    }

    @Test func itGoesOnUntilTheNextLook() {
        for over in [40.0, 130, 900] {
            let n = DeskRemote.slideSteps(over), whole = DeskRemote.lookAgain
            let ticks = DeskRemote.slideTicks(n, for: whole)
            #expect(ticks == ticks.sorted() && ticks.count <= DeskRemote.slideMost && ticks.count >= n)
            #expect(ticks.first == DeskRemote.slideRest)
            let steps = ticks.map { DeskRemote.slideStep(n, at: $0, for: whole) }
            #expect(Array(steps.prefix(n)) == Array(1..<n) + [0], "every round goes there and back, then rests")
            #expect(DeskRemote.slideStep(n, at: 0, for: whole) == 0)
        }
        #expect(DeskRemote.slideTicks(DeskRemote.slideSteps(130), for: 600).last! > 500, "not twice and then never again")
        #expect(DeskRemote.slideTicks(0, for: 600).isEmpty && DeskRemote.slideStep(0, at: 9, for: 600) == 0)
    }

    @Test func timeThatGoesByIsNoNews() {
        let old = DeskRemote(tv: "TV", seenAgo: 1, on: true, playing: true, position: 100, length: 600)
        func now(_ at: Double?, playing: Bool = true) -> DeskRemote {
            DeskRemote(tv: "TV", seenAgo: 31, on: true, playing: playing, position: at, length: 600)
        }
        #expect(!now(130).differs(from: old, ago: 30))
        #expect(now(300).differs(from: old, ago: 30), "wound on")
        #expect(now(130, playing: false).differs(from: old, ago: 30), "paused")
        #expect(now(nil).differs(from: old, ago: 30))
        let still = now(130, playing: false)
        #expect(!still.differs(from: still, ago: 500))
        #expect(DeskRemote.clock(65) == "1:05" && DeskRemote.clock(3725.9) == "1:02:05")
        #expect(DeskRemote(on: false, position: 5).shownPosition == nil)
    }

    @Test func theOfferIsForAnUpdateAndOnce() {
        let d = UserDefaults(suiteName: "dw-\(UUID().uuidString)")!
        #expect(!DeskWidgetOffer.shows(built: true, placed: false, d), "a fresh install")
        d.set(Data(), forKey: "port.knownDevices")
        #expect(DeskWidgetOffer.shows(built: true, placed: false, d))
        #expect(!DeskWidgetOffer.shows(built: false, placed: false, d))
        #expect(!DeskWidgetOffer.shows(built: true, placed: true, d))
        DeskWidgetOffer.finish(d)
        #expect(!DeskWidgetOffer.shows(built: true, placed: false, d))
    }

    @Test func aPressThatWaitedIsDropped() {
        #expect(!DeskRemote.late(tapped: t, now: t + 1))
        #expect(DeskRemote.late(tapped: t, now: t + 3))
    }

    @Test func overTheBridge() throws {
        for s in [tv(power: 1.5, showing: "Кино", volume: 0, muted: true),
                  DeskRemote(russian: true, playing: true, setsLevel: true, position: 12.5, length: 600)] {
            #expect(DeskRemote.parse(BridgeHTTP.json(s.json)) == s)
        }
        #expect(DeskRemote.parse(Data(#"{"app":"other","muted":false}"#.utf8)) == nil)
        #expect(DeskRemote.parse(Data("<html>".utf8)) == nil)
        #expect(DeskRemote.ports.count == Int(BridgeHTTP.sparePorts))    // the app tries as many
        #expect(!DeskRemote.ports.contains { (Int(BridgeHTTP.defaultPort)..<Int(BridgeHTTP.defaultPort + BridgeHTTP.sparePorts)).contains($0) })
        #expect(DeskRemote.order(last: 47635).first == 47635 && DeskRemote.order(last: 47635).count == 10)
        #expect(DeskRemote.order(last: 0) == DeskRemote.ports)
        for a in DeskRemote.actions where a != "look" { #expect(BridgeActions.action(a) != nil, "\(a)") }
    }

    /// The widget's own requests against the real door.
    @Test func aWidgetAndItsDoor() async throws {
        let door = BrowserBridge(port: 47661, widget: { from, to in from != 0 && to >= 47661 }) { path, body in
            #expect(path == DeskRemote.path)
            guard let action = body["action"] as? String else { return DeskRemote(tv: "TV", volume: 12).json }
            guard action == "ok" else { throw BridgeActions.Failure("away", "") }
            return DeskRemote(tv: "TV").json
        }
        #expect(await door.start() == nil)
        defer { door.stop() }
        let port = Int(door.port)
        let state = try #require(await DeskRemote.ask(port: port))
        #expect(state.status == 200 && DeskRemote.parse(state.body) == DeskRemote(tv: "TV", volume: 12))
        for (key, why) in [("ok", nil), ("home", DeskRemote.Failure.away)] {
            let a = try #require(await DeskRemote.ask(port: port, action: key))
            #expect(DeskRemote.failure(status: a.status, body: a.body) == why)
        }
        #expect(await DeskRemote.ask(port: 1) == nil)
    }

    /// Any other program on this Mac is turned away, whatever it sends.
    @Test func anotherProgramIsRefused() async throws {
        let app = FileManager.default.temporaryDirectory.appendingPathComponent("fling-widget-\(UUID().uuidString).app")
        defer { try? FileManager.default.removeItem(at: app) }
        #expect(WidgetCaller(app: app) == nil, "built without the widget: no door at all")
        let dir = app.appendingPathComponent("Contents/PlugIns/FlingportWidget.appex/Contents/MacOS")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try FileManager.default.copyItem(atPath: "/usr/bin/true", toPath: dir.appendingPathComponent("FlingportWidget").path)
        let caller = try #require(WidgetCaller(app: app))
        let door = BrowserBridge(port: 47671, widget: { caller.isOurs(port: $0, mine: $1) }) { _, _ in
            Issue.record("answered another program"); return [:]
        }
        #expect(await door.start() == nil)
        defer { door.stop() }
        #expect(await DeskRemote.ask(port: Int(door.port), action: "power")?.status == 403)
    }

    /// The program inside the app's own widget is known by its running code; once the file there is
    /// another one, the same process no longer is.
    @Test func itsOwnWidgetIsKnown() async throws {
        let app = FileManager.default.temporaryDirectory.appendingPathComponent("fling-widget-\(UUID().uuidString).app")
        defer { try? FileManager.default.removeItem(at: app) }
        let appex = app.appendingPathComponent("Contents/PlugIns/FlingportWidget.appex")
        let exe = appex.appendingPathComponent("Contents/MacOS/FlingportWidget")
        func put(_ program: String) throws {
            try? FileManager.default.removeItem(at: appex)
            try FileManager.default.createDirectory(at: exe.deletingLastPathComponent(), withIntermediateDirectories: true)
            try FileManager.default.copyItem(atPath: program, toPath: exe.path)
            let info = ["CFBundleIdentifier": "app.fling.test", "CFBundleExecutable": "FlingportWidget", "CFBundlePackageType": "XPC!"]
            try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0)
                .write(to: appex.appendingPathComponent("Contents/Info.plist"))
            let sign = try Process.run(URL(fileURLWithPath: "/usr/bin/codesign"), arguments: ["--force", "-s", "-", appex.path])
            sign.waitUntilExit()
            try #require(sign.terminationStatus == 0)
        }
        try put("/usr/bin/nc")
        let caller = try #require(WidgetCaller(app: app))
        let seen = Locked<[Bool]>([])
        let door = BrowserBridge(port: 47691, widget: { from, to in
            let ours = caller.isOurs(port: from, mine: to); seen.mutate { $0.append(ours) }; return ours
        }) { _, _ in [:] }
        #expect(await door.start() == nil)
        defer { door.stop() }
        func ask() async throws {
            let before = seen.get().count
            let p = Process(), input = Pipe()
            p.executableURL = exe
            p.arguments = ["127.0.0.1", "\(door.port)"]
            p.standardInput = input; p.standardOutput = Pipe()
            try p.run()
            if before == 1 { try put("/usr/bin/true") }
            input.fileHandleForWriting.write(Data("GET \(DeskRemote.path) HTTP/1.1\r\nHost: 127.0.0.1:\(door.port)\r\nX-Fling: 1\r\n\r\n".utf8))
            for _ in 0..<200 where seen.get().count == before { try await Task.sleep(for: .milliseconds(20)) }
            p.terminate()
        }
        try await ask()
        #expect(seen.get() == [true])
        try await ask()
        #expect(seen.get() == [true, false])
    }

    /// The system's answer about a socket: this process holds its own, and only those.
    @Test func whoHoldsASocket() async throws {
        let seen = Locked<[Bool]>([])
        let me = getpid()
        let door = BrowserBridge(port: 47681, widget: { from, to in
            seen.mutate { $0 = [WidgetCaller.holds(me, local: from, remote: to), WidgetCaller.holds(me, local: from, remote: to &+ 1),
                                WidgetCaller.holds(getppid(), local: from, remote: to)] }
            return true
        }) { _, _ in [:] }
        #expect(await door.start() == nil)
        defer { door.stop() }
        _ = await DeskRemote.ask(port: Int(door.port))
        #expect(seen.get() == [true, false, false])
        #expect(WidgetCaller.processes().contains(me) && WidgetCaller.path(me) != nil)
    }

    /// The door has one path and no web page or extension; the extension's bridge doesn't know it.
    @Test func theDoorAndTheBridgeAreApart() {
        func req(_ path: String, _ more: [String: String] = [:]) -> BridgeHTTP.Request {
            .init(method: "GET", path: path, headers: ["host": "127.0.0.1:47631", "x-fling": "1"].merging(more) { $1 }, body: Data())
        }
        func refused(_ r: BridgeHTTP.Route) -> Bool { if case .reply = r { return true }; return false }
        #expect(!refused(BridgeHTTP.routeWidget(req(DeskRemote.path), port: 47631)))
        #expect(refused(BridgeHTTP.routeWidget(req("/v1/status"), port: 47631)))
        #expect(refused(BridgeHTTP.routeWidget(req("/v1/action"), port: 47631)))
        #expect(refused(BridgeHTTP.routeWidget(req(DeskRemote.path, ["origin": "chrome-extension://abc"]), port: 47631)))
        #expect(refused(BridgeHTTP.routeWidget(req(DeskRemote.path, ["host": "evil.example:47631"]), port: 47631)))
        #expect(refused(BridgeHTTP.route(req(DeskRemote.path), port: 47631)))
    }
}
