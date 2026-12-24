// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// Answers at the wrong moment, and two things at once.
@MainActor @Suite struct ReviewTests {
    /// A chunk that says it is as long as a number gets.
    @Test func aChunkLongerThanAnything() {
        for size in ["7fffffffffffffff", "7ffffffffffffffe", "ffffffffffffffffff", "-5"] {
            #expect(TVHTTP.parse(Data("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n\(size)\r\nx\r\n".utf8), whole: false) == nil, "\(size)")
        }
        #expect(TVHTTP.parse(Data("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n2;x=1\r\nde\r\n0\r\n\r\n".utf8), whole: false)?.2 == Data("abcde".utf8))
    }

    @Test func manySmallChunks() async {
        let raw = Data(("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + String(repeating: "1\r\nx\r\n", count: 100_000) + "0\r\n\r\n").utf8)
        let (count, took) = await aside(Aside.counting) {
            let t0 = Date()
            return (TVHTTP.parse(raw, whole: false)?.2.count, Date().timeIntervalSince(t0))
        }
        #expect(count == 100_000)
        #expect(took < 2, "\(took)")
    }

    /// Every layout there can be: each block goes where it is dropped or as near as it may, and the keyboard reaches the ends.
    /// Seconds of counting, so neither on the main thread nor on the shared pool: other tests' clocks run meanwhile.
    @Test func everyLayoutAndEveryDrop() async {
        let wrong = await aside(Aside.counting) { Self.wrongDrops() }
        #expect(wrong.isEmpty, "\(wrong.prefix(5))")
    }

    private nonisolated static func wrongDrops() -> [String] {
        var wrong: [String] = []
        func check(_ ok: Bool, _ what: @autoclosure () -> String) { if !ok { wrong.append(what()) } }
        var g = SystemRandomNumberGenerator()
        for _ in 0..<200 {
            let l = PanelLayout(preset: nil, order: PanelLayout.ids.shuffled(using: &g), hidden: PanelLayout.ids.filter { _ in Bool.random(using: &g) }, tiles: 0, keys: "m").normalized()
            for b in l.board {
                for i in 0..<l.board.count {
                    let n = l.placing(b, at: i)
                    check(Set(n.order) == Set(PanelLayout.ids) && n.order.count == PanelLayout.ids.count && Set(n.hidden) == Set(l.hidden), "blocks lost: \(l.board) \(b) at \(i): \(n.board)")
                    check(n.board.filter { $0 != b } == l.board.filter { $0 != b }, "others moved: \(l.board) \(b) at \(i): \(n.board)")
                    let want = l.board.filter { $0 != b }.prefix(i), got = n.board.prefix { $0 != b }
                    let others = Set(PanelLayout.ids).subtracting(PanelLayout.outside)
                    // an outer block among outer ones, a remote one among the remote's: exactly there
                    if PanelLayout.outside.contains(b), want.allSatisfy({ !others.contains($0) }) || l.board.filter({ $0 != b }).dropFirst(i).allSatisfy({ !others.contains($0) }) {
                        check(Array(want) == Array(got), "\(l.board) \(b) at \(i): \(n.board)")
                    }
                    check(n.stepping(b, by: 1).stepping(b, by: -1).board == n.board || n.stepping(b, by: 1) == n, "a step and back: \(n.board) \(b)")
                }
                var up = l
                for _ in 0..<8 { up = up.stepping(b, by: -1) }
                if PanelLayout.outside.contains(b) { check(up.board.first == b, "not at the top: \(up.board) \(b)") }
            }
        }
        return wrong
    }

    // MARK: ADB

    /// Two TVs behind one adb; `hold`: the command with this in it waits until it is let go.
    final class TVs: ProcessRunning, @unchecked Sendable {
        let log = Locked<[String]>([]), held = Locked<[String]>([]), code = Locked(TVAgent.versionCode - 1), playing = Locked(false)
        let agentPort = Locked(0)
        func hold(_ what: String) { held.mutate { $0.append(what) } }
        func letGo(_ what: String) { held.mutate { $0.removeAll { $0 == what } } }
        func count(_ what: String) -> Int { log.get().filter { $0.contains(what) }.count }
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            let all = args.joined(separator: " ")
            func out(_ s: String, _ e: Int32 = 0) -> ProcessResult { ProcessResult(exitCode: e, stdout: s, stderr: "") }
            if args.contains("devices") { return out("List of devices attached\n192.0.2.20:5555\tdevice\n192.0.2.21:5555\tdevice\n") }
            log.mutate { $0.append(all) }
            while held.get().contains(where: { all.contains($0) }) { usleep(5000) }
            if args.contains("install") { code.mutate { $0 = TVAgent.versionCode }; return out("Success") }
            if all.contains("versionCode=") { return out("    versionCode=\(code.get()) minSdk=21\n") }
            if all.contains("dumpsys media_session") {
                return out(playing.get() ? "  Sessions Stack - have 1 sessions:\n    x com.example.video/x\n      package=com.example.video\n      active=true\n      state=PlaybackState {state=3, position=1000, buffered position=0, speed=1.0, updated=1000}\n      metadata: size=1, description=Demo, x, null\n__UP__\n10.0 1.0\n" : "__UP__\n10.0 1.0\n")
            }
            if all.contains("getprop ro.product.model") { return out("model\tDemo TV\n") }
            if all.contains("forward tcp:0") { return out("\(agentPort.get())\n") }
            if all.contains("dumpsys window") { return out("  mCurrentFocus=Window{a u0 com.example.video/.Main}\n__HOME__\ncom.example.home/.Home\n") }
            return out("")
        }
    }

    private func controller(_ tv: TVs) async -> ADBController {
        let adb = ADBController(locate: { "/fake/adb" }, makeClient: {
            ADBClient(executable: $0, runner: tv, store: MemoryADBPortStore(), probe: { _, _ in true })
        })
        adb.use(ip: "192.0.2.20")
        await adb.connect()
        await adb.settle()
        #expect(adb.isConnected)
        return adb
    }
    private func until(_ ok: () -> Bool) async -> Bool {
        for _ in 0..<250 { if ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
        return ok()
    }

    /// "Close app" from TV details while an APK goes to the TV: the second one done doesn't end the first.
    @Test func closingAnAppWhileAnAPKIsInstalled() async {
        let tv = TVs(), adb = await controller(tv)
        tv.hold(" install -r ")
        let install = Task { await adb.installAPK([URL(fileURLWithPath: "/tmp/demo.apk")]) }
        #expect(await until { tv.count(" install -r ") == 1 })
        await adb.closeFrontApp()
        #expect(tv.count("force-stop") == 1 && adb.busy, "still installing")
        tv.letGo(" install -r ")
        await install.value
        #expect(!adb.busy)
    }

    /// The other TV was chosen before the first one answered: its words don't stand under the other's name.
    @Test func theWordsOfATVThatWasLeft() async {
        let tv = TVs(), adb = await controller(tv)
        tv.hold("20:5555 reboot")
        let reboot = Task { await adb.reboot(tv: "192.0.2.20") }
        #expect(await until { tv.count("reboot") == 1 })
        adb.use(ip: "192.0.2.21")
        tv.letGo("20:5555 reboot")
        await reboot.value
        #expect(adb.message == nil, "\(adb.message ?? "")")
        #expect(!adb.busy)
    }

    /// adb calls that wait, one for each thread of Swift's pool: other work goes on.
    @Test func commandsOnTheirWayLeaveThePoolFree() async {
        let tv = TVs()
        var all: [ADBController] = []
        for _ in 0..<ProcessInfo.processInfo.activeProcessorCount { all.append(await controller(tv)) }
        tv.hold("shell input text")
        let typing = all.map { adb in Task { await adb.typeText("a") } }
        #expect(await until { tv.count("shell input text") == all.count })
        let ran = Locked(false)
        Task.detached(priority: .userInitiated) { ran.mutate { $0 = true } }
        #expect(await until { ran.get() }, "everything async waited for adb")
        tv.letGo("shell input text")
        for t in typing { _ = await t.value }
    }

    // MARK: Fling Agent

    private func with(_ tv: TVs, _ body: (TVHelper, ADBController) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("review-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = "review-\(UUID().uuidString)", d = try #require(UserDefaults(suiteName: name))
        defer { try? FileManager.default.removeItem(at: dir); d.removePersistentDomain(forName: name) }
        d.set("yes", forKey: TVHelper.consentKey)
        d.set(["192.0.2.20": true, "192.0.2.21": true], forKey: TVHelper.answersKey)      // the person said yes for these TVs
        let adb = await controller(tv)
        let h = TVHelper(adb: adb, defaults: d, icons: TVIconStore(folder: dir), resource: { _, t in t == "apk" ? "/fake/tv-agent.apk" : nil }, pauses: [.seconds(60)])
        h.agentPause = .milliseconds(300)
        try await body(h, adb)
        h.tvChanged(ip: nil)
    }

    /// "Update Fling Agent" pressed while FlingPort itself is just looking whether it may: the person's yes counts.
    @Test func askedForWhileItIsBeingSetUp() async throws {
        let tv = TVs()
        try await with(tv) { h, _ in
            h.agentPause = .seconds(600)
            h.watching = { true }
            tv.hold("versionCode=")
            let own = Task { await h.connected(favorites: []) }
            #expect(await until { tv.count("versionCode=") == 1 })
            h.installAgent(favorites: [])
            try await Task.sleep(for: .milliseconds(100))
            tv.letGo("versionCode=")
            await own.value
            #expect(await until { tv.count(" install -r ") == 1 }, "asked for, not installed")
            try await Task.sleep(for: .milliseconds(200))
            #expect(tv.count(" install -r ") == 1)
        }
    }

    /// The TV that was left answers late "not now": the chosen one's own next try stays.
    @Test func aLateAnswerOfTheOtherTV() async throws {
        let tv = TVs()
        try await with(tv) { h, adb in
            let live = Locked(true)
            h.watching = { live.get() }
            tv.hold("20:5555 shell dumpsys package")
            let old = Task { await h.connected(favorites: []) }
            #expect(await until { tv.count("20:5555 shell dumpsys package") == 1 })
            adb.use(ip: "192.0.2.21")
            h.tvChanged(ip: "192.0.2.21")
            await adb.connect()
            await adb.settle()
            await h.connected(favorites: [])
            #expect(tv.count("21:5555 shell dumpsys package") == 1)
            live.mutate { $0 = false }
            tv.letGo("20:5555 shell dumpsys package")
            await old.value
            #expect(await until { tv.count("21:5555 install -r ") == 1 }, "the chosen TV was forgotten")
        }
    }

    /// The TV restarted (or slept): the old line to its agent is dead, the agent isn't.
    @Test func theDetailsAfterTheTVRestarted() async throws {
        let tv = TVs()
        let agent = try RudeTV(hello: #"{"ev":"hello","proto":1,"code":9,"features":["ping"],"perm":{}}"# + "\n") { tv, c, asked in
            tv.say(c, "{\"id\":\(asked.contains("\"id\":2") ? 2 : 1),\"ok\":true,\"rows\":[]}\n")           // and hangs up
        }
        defer { agent.stop() }
        tv.agentPort.mutate { $0 = agent.port }
        try await with(tv) { h, _ in
            #expect(try await h.report()?.agent == .fine)
            try await Task.sleep(for: .milliseconds(200))
            #expect(try await h.report()?.agent == .fine, "it is there again")
        }
    }

    // MARK: HTTP

    /// A question given up before it was asked: the system's "cancelled" can come before anybody waits for it.
    @Test func anAnswerBeforeAnybodyWaits() async throws {
        let tv = try RudeTV { tv, c, _ in tv.hush(c) }
        defer { tv.stop() }
        let taker = TVHTTP.Taker(), session = URLSession(configuration: .ephemeral, delegate: taker, delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let req = URLRequest(url: URL(string: "http://127.0.0.1:\(tv.port)/")!)
        taker.urlSession(session, task: session.dataTask(with: req), didCompleteWithError: URLError(.cancelled))
        let ended = Locked(false)
        Task { _ = try? await taker.take(req, session); ended.mutate { $0 = true } }
        #expect(await until { ended.get() })
    }
}

/// Tab walks the panel's controls with macOS's keyboard navigation on; Space then presses the one in focus.
@Suite struct ControlWalkTests {
    @Test func spaceAfterTabIsTheControls() {
        var w = ControlWalk()
        func space(_ navigation: Bool = true) -> Bool { w.takes(tab: false, space: true, navigation: navigation) }
        func press(tab: Bool, _ navigation: Bool = true) -> Bool { w.takes(tab: tab, space: false, navigation: navigation) }
        let before = space(), tab = press(tab: true), first = space(), again = space()
        #expect(!before, "no Tab yet: Space is the TV's OK")
        #expect(!tab && first && again)
        let arrow = press(tab: false), after = space()
        #expect(!arrow && !after, "an arrow drives the TV")
        let off = press(tab: true, false), offSpace = space(false)
        #expect(!off && !offSpace, "keyboard navigation is off")
    }
}

/// The desktop widget is built on its own from a short list of files (build-widget.sh); a file missing there
/// only warns, and the app ships without its widgets.
@Suite struct WidgetSourcesTests {
    @Test func theWidgetsListHasWhatDeskRemoteUses() throws {
        let macos = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let roots = [macos, macos.deletingLastPathComponent().deletingLastPathComponent()]      // the tree, or its copy in .work/fling
        let root = try #require(roots.first { FileManager.default.fileExists(atPath: $0.appendingPathComponent("build-widget.sh").path) })
        let list = try String(contentsOf: root.appendingPathComponent("build-widget.sh"), encoding: .utf8)
        let remote = try String(contentsOf: root.appendingPathComponent("Sources/FlingKit/DeskRemote.swift"), encoding: .utf8)
        if remote.contains("SafeJSON.") { #expect(list.contains("FlingKit/SafeJSON.swift")) }
        #expect(list.contains("FlingKit/DeskRemote.swift"))
    }
}
