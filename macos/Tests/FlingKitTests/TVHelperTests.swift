// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: Fling Agent's control link and the TV app-icon reader, against the agent's own lines
/// (android/tvagent/Link.java) and the helper's output (android/tvtool/Icons.java) — no TV needed.
struct TVHelperTests {

    // MARK: agent

    @Test func installedCode() {
        #expect(TVAgent.installedCode("    versionCode=7 minSdk=21 targetSdk=35\n") == 7)
        #expect(TVAgent.installedCode("versionCode=12") == 12)
        #expect(TVAgent.installedCode("") == 0)
        #expect(TVAgent.installedCode("Unable to find package: app.fling.tv") == 0)
    }

    @Test func grants() {
        let c = TVAgent.grantCommands(sdk: 34)
        #expect(c.first == "pm grant app.fling.tv android.permission.WRITE_SECURE_SETTINGS")
        #expect(c.contains("appops set app.fling.tv SYSTEM_ALERT_WINDOW allow"))
        #expect(c.contains("cmd notification allow_listener app.fling.tv/app.fling.tv.MediaListener"))
        #expect(c.contains("pm grant app.fling.tv android.permission.POST_NOTIFICATIONS"))
        #expect(c.last == "am start-foreground-service -n app.fling.tv/.AgentService")
        let old = TVAgent.grantCommands(sdk: 23)
        #expect(!old.contains { $0.contains("POST_NOTIFICATIONS") || $0.contains("allow_listener") })
        #expect(old.last == "am startservice -n app.fling.tv/.AgentService")
    }

    @Test func requestLines() {
        #expect(TVAgent.requestLine(id: 3, op: "dim", args: ["level": 40]) == #"{"id":3,"level":40,"op":"dim"}"# + "\n")
        #expect(TVAgent.requestLine(id: 1, op: "ping") == #"{"id":1,"op":"ping"}"# + "\n")
        #expect(TVAgent.requestLine(id: 2, op: "launch", args: ["pkg": "com.example.tv"])
                == #"{"id":2,"op":"launch","pkg":"com.example.tv"}"# + "\n")
    }

    @Test func hello() throws {
        let h = try #require(TVAgent.hello(#"{"ev":"hello","proto":1,"code":7,"version":"0.10.0","features":["ping","launch","dim"],"perm":{"overlay":true,"media":false}}"#))
        #expect(h.code == 7)
        #expect(h.has("dim") && h.has("launch") && !h.has("sub"))
        #expect(h.perm["overlay"] == true && h.perm["media"] == false)
        #expect(TVAgent.hello(#"{"ev":"fg","pkg":"x.y"}"#) == nil)
        #expect(TVAgent.hello(#"{"ev":"hello","proto":0}"#) == nil)
        #expect(TVAgent.hello("not json") == nil)
        #expect(TVAgent.hello("") == nil)
    }

    @Test func replies() throws {
        let ok = try #require(TVAgent.reply(#"{"id":4,"ok":true,"dim":40,"max":80}"#))
        #expect(ok.id == 4 && ok.ok && ok.err == nil)
        #expect((ok.body["dim"] as? NSNumber)?.intValue == 40)
        let bad = try #require(TVAgent.reply(#"{"id":5,"ok":false,"err":"overlay"}"#))
        #expect(!bad.ok && bad.err == "overlay")
        #expect(TVAgent.reply(#"{"ev":"volume","level":5}"#) == nil)      // an event, not a reply
    }

    @Test func healthRows() {
        let body: [String: Any] = ["rows": [["disk_free", "348 MB"], ["problem", "disk_low\t348 MB"],
                                            ["fixed", "wifi_sleeps"], ["broken"], [1, 2]]]
        let h = TVAgent.health(body)
        #expect(h.values == ["disk_free": "348 MB"])
        #expect(h.problems.count == 1 && h.problems[0].code == "disk_low" && h.problems[0].detail == "348 MB")
        #expect(h.fixed == ["wifi_sleeps"])
    }

    @Test func linkWords() {
        #expect(TVAgentLink.word(.closed) == "closed")
        #expect(TVAgentLink.word(.timeout) == "timeout")
        #expect(TVAgentLink.word(.agent("missing")) == "missing")
    }

    // MARK: icons

    static let png = Data([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 1, 2, 3])

    @Test func packages() {
        #expect(TVIcons.isPackage("com.example.tv"))
        #expect(TVIcons.isPackage("org.videolan.vlc"))
        #expect(!TVIcons.isPackage("vlc"))
        #expect(!TVIcons.isPackage("com.example;rm -rf /"))
        #expect(!TVIcons.isPackage("1com.example"))
        #expect(!TVIcons.isPackage("com..example"))
    }

    @Test func parseOutput() {
        let b64 = Self.png.base64EncodedString()
        let out = "com.example.video\tDemo Video\t\(b64)\r\n"
            + "com.example.music\t\t\(b64)\n"                   // no label: still an icon
            + "com.example.empty\tEmpty\t\n"                    // no icon
            + "bad package\tX\t\(b64)\n"
            + "com.example.text\tText\t\(Data("hello".utf8).base64EncodedString())\n"   // not a PNG
            + "garbage line\n"
        let all = TVIcons.parse(out)
        #expect(all.map(\.package) == ["com.example.video", "com.example.music"])
        #expect(all[0].label == "Demo Video" && all[0].png == Self.png)
        #expect(all[1].label.isEmpty)
        #expect(TVIcons.parse(out, only: ["com.example.music"]).map(\.package) == ["com.example.music"])
    }

    @Test func iconStore() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tvicons-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let store = TVIconStore(folder: dir)
        #expect(store.missing(["com.example.video", "com.example.video", "bad"]) == ["com.example.video"])
        let saved = store.save([TVIcons.Entry(package: "com.example.video", label: "Demo Video", png: Self.png)])
        #expect(saved == ["com.example.video"])
        #expect(store.label("com.example.video") == "Demo Video")
        #expect(store.iconURL("com.example.video") != nil)
        #expect(store.missing(["com.example.video"]).isEmpty)
        // a new store reads the names back from disk
        #expect(TVIconStore(folder: dir).label("com.example.video") == "Demo Video")
    }

    @MainActor @Test func consentIsRemembered() {
        let d = UserDefaults(suiteName: "tvhelper-\(UUID().uuidString)")!
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tvhelper-\(UUID().uuidString)")
        let h = TVHelper(adb: ADBController(locate: { nil }), defaults: d, icons: TVIconStore(folder: dir), resource: { _, _ in nil })
        #expect(h.consent == nil)
        h.setConsent(false)
        #expect(TVHelper(adb: ADBController(locate: { nil }), defaults: d, icons: TVIconStore(folder: dir),
                         resource: { _, _ in nil }).consent == .no)
    }
}

/// Reading the icons through a fake adb: what is asked, when, and what happens after a failure.
@MainActor @Suite struct TVHelperIconsTests {
    /// The TVs behind the fake adb. `answer` gives the helper's output for its arguments.
    final class TV: ProcessRunning, @unchecked Sendable {
        let runs = Locked<[String]>([])                    // "ip args"
        let pushes = Locked(0)
        let installs = Locked(0)
        let answer: @Sendable (_ ip: String, _ args: String, _ nth: Int) -> ProcessResult
        let install: @Sendable () -> ProcessResult
        init(install: @escaping @Sendable () -> ProcessResult = { ProcessResult(exitCode: 0, stdout: "Success", stderr: "") },
             answer: @escaping @Sendable (String, String, Int) -> ProcessResult) { self.install = install; self.answer = answer }

        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            let all = args.joined(separator: " ")
            func ok(_ s: String) -> ProcessResult { ProcessResult(exitCode: 0, stdout: s, stderr: "") }
            if args.contains("devices") { return ok("List of devices attached\n192.0.2.20:5555\tdevice\n192.0.2.21:5555\tdevice\n") }
            if args.contains("push") { pushes.mutate { $0 += 1 }; return ok("1 file pushed") }
            if args.contains("install") { installs.mutate { $0 += 1 }; return install() }
            if let r = all.range(of: "app.fling.tv.Icons ") {
                let ip = all.contains("192.0.2.21") ? "192.0.2.21" : "192.0.2.20", what = String(all[r.upperBound...])
                var nth = 0
                runs.mutate { $0.append(ip + " " + what); nth = $0.count }
                return answer(ip, what, nth)
            }
            return ok("")
        }
    }

    private nonisolated static func lines(_ packages: String...) -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: packages.map { "\($0)\tName\t\(TVHelperTests.png.base64EncodedString())\n" }.joined(), stderr: "")
    }

    private func with(_ tv: TV, pauses: [Duration] = [.milliseconds(50)],
                      _ body: (TVHelper, ADBController, TVIconStore) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tvhelper-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = "tvhelper-\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { try? FileManager.default.removeItem(at: dir); d.removePersistentDomain(forName: name) }
        d.set("yes", forKey: TVHelper.consentKey)
        d.set(["192.0.2.20": true, "192.0.2.21": true], forKey: TVHelper.answersKey)      // the person said yes for these TVs
        let file = dir.appendingPathComponent("helper.bin").path
        try Data("x".utf8).write(to: URL(fileURLWithPath: file))
        let adb = ADBController(locate: { "/fake/adb" }, makeClient: {
            ADBClient(executable: $0, runner: tv, store: MemoryADBPortStore(), probe: { _, _ in true })
        })
        let store = TVIconStore(folder: dir.appendingPathComponent("icons"))
        let h = TVHelper(adb: adb, defaults: d, icons: store, resource: { _, _ in file }, pauses: pauses)
        adb.use(ip: "192.0.2.20")
        await adb.connect()
        #expect(adb.isConnected)
        try await body(h, adb, store)
        h.tvChanged(ip: nil)
    }

    private func until(_ ok: () -> Bool) async -> Bool {
        for _ in 0..<250 { if ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
        return false
    }

    /// The TV was half asleep: asked again by itself, nobody has to reconnect.
    @Test func aFailedReadIsTriedAgain() async throws {
        let tv = TV { _, what, nth in
            nth <= 2 ? ProcessResult(exitCode: 1, stdout: "", stderr: "error: closed") : Self.lines("com.example.video", "com.example.music")
        }
        try await with(tv) { h, _, store in
            await h.connected(favorites: ["com.example.video"])
            #expect(store.iconURL("com.example.video") == nil)
            #expect(await until { !h.tvApps.isEmpty })
            #expect(store.iconURL("com.example.video") != nil && h.tvApps == ["com.example.video", "com.example.music"])
            let n = tv.runs.get().count
            try await Task.sleep(for: .milliseconds(200))
            #expect(tv.runs.get().count == n, "all there: nothing more is asked")
        }
    }

    /// A slow or refused install of the agent (a question on the TV) doesn't hold the icons back.
    @Test func theIconsDoNotWaitForTheAgent() async throws {
        let gate = DispatchSemaphore(value: 0)
        let tv = TV(install: {
            _ = gate.wait(timeout: .now() + 10)
            return ProcessResult(exitCode: 1, stdout: "", stderr: "Failure [INSTALL_FAILED_USER_RESTRICTED]")
        }) { _, _, _ in Self.lines("com.example.video") }
        try await with(tv) { h, _, store in
            var said: [String] = []
            h.onMessage = { said.append($0) }
            let all = Task { await h.connected(favorites: ["com.example.video"]) }
            #expect(await until { tv.installs.get() == 1 })
            #expect(store.iconURL("com.example.video") != nil && h.tvApps == ["com.example.video"])
            #expect(said.isEmpty)
            gate.signal()
            await all.value
            #expect(said.count == 1)
            await h.connected(favorites: ["com.example.video"])
            #expect(tv.installs.get() == 1, "a refused install never loops")
        }
    }

    @Test func anAppAddedLaterIsAskedForAndAMissingOneOnce() async throws {
        let tv = TV { _, what, _ in
            if what.hasPrefix("apps") { return Self.lines("com.example.video") }
            return what.contains("com.example.late") ? Self.lines("com.example.late") : Self.lines()
        }
        try await with(tv) { h, _, store in
            await h.connected(favorites: [])
            await h.connected(favorites: ["com.example.video", "com.example.late", "com.example.none"])
            #expect(store.iconURL("com.example.late") != nil)
            let n = tv.runs.get().count
            await h.connected(favorites: ["com.example.video", "com.example.late", "com.example.none"])
            try await Task.sleep(for: .milliseconds(150))
            #expect(tv.runs.get().count == n, "the TV has no icon of it")
        }
    }

    /// Another TV chosen while the first one is being read.
    @Test func theTVChosenMeanwhileIsReadToo() async throws {
        let gate = DispatchSemaphore(value: 0)
        let tv = TV { ip, _, _ in
            if ip == "192.0.2.20" { _ = gate.wait(timeout: .now() + 10) }
            return Self.lines(ip == "192.0.2.20" ? "com.example.one" : "com.example.two")
        }
        try await with(tv) { h, adb, store in
            let first = Task { await h.connected(favorites: []) }
            #expect(await until { tv.runs.get().count == 1 })
            adb.use(ip: "192.0.2.21")
            h.tvChanged(ip: "192.0.2.21")
            await adb.connect()
            await h.connected(favorites: [])
            gate.signal()
            await first.value
            #expect(await until { h.tvApps == ["com.example.two"] })
            #expect(store.iconURL("com.example.one") != nil && store.iconURL("com.example.two") != nil)
        }
    }

    /// Killed at the time limit: the whole lines count, the rest is asked for again.
    @Test func aReadThatWasCutKeepsWhatCame() async throws {
        let whole = Self.lines("com.example.video").stdout, cut = "com.example.music\tName\t" + TVHelperTests.png.base64EncodedString().prefix(12)
        let tv = TV { _, _, nth in
            nth == 1 ? ProcessResult(exitCode: 15, stdout: whole + cut, stderr: "", timedOut: true) : Self.lines("com.example.video", "com.example.music")
        }
        try await with(tv, pauses: [.milliseconds(300)]) { h, _, store in
            await h.connected(favorites: ["com.example.video"])
            #expect(store.iconURL("com.example.video") != nil && store.iconURL("com.example.music") == nil && h.tvApps.isEmpty)
            #expect(await until { h.tvApps.count == 2 })
        }
    }

    /// The program went away on the TV (it empties /data/local/tmp): put there again, once.
    @Test func aMissingProgramIsPushedAgain() async throws {
        for text in ["java.lang.ClassNotFoundException: app.fling.tv.Icons", "app_process: inaccessible or not found"] {
            let tv = TV { _, _, nth in nth == 1 ? ProcessResult(exitCode: 1, stdout: "", stderr: text) : Self.lines("com.example.video") }
            try await with(tv, pauses: [.seconds(60)]) { h, _, _ in
                await h.connected(favorites: [])
                #expect(h.tvApps == ["com.example.video"] && tv.pushes.get() == 2)
            }
        }
    }

    @Test func oneBrokenByteDoesNotEmptyTheOutput() throws {
        let r = try SystemProcessRunner().run("/usr/bin/printf", ["one\\ntwo \\320"], timeout: 10)
        #expect(r.stdout.hasPrefix("one\ntwo "))
    }

    // MARK: "TV details"

    private nonisolated static let info = "manufacturer\tDemo\nmodel\tTV Stick 4K\nandroid\t14\nsecurity\t2026-10-01\nscreen\t3840x2160\nrefresh\t60\n"
        + "ram_total\t2000\nram_free\t900\ndisk_total\t5000\ndisk_free\t300\nuptime\t90061\napps\t142\n"

    @Test func theDetailsAreWhatTheTVSaid() {
        let d = TVDetails.parse(Self.info)
        #expect(d.name == "Demo TV Stick 4K" && d.android == "14" && d.patch == "2026-10-01")
        #expect(d.width == 3840 && d.height == 2160 && d.refresh == 60 && d.uptime == 90061 && d.apps == 142)
        #expect(d.memory == .init(free: 900, total: 2000) && d.memory?.low == false)
        #expect(d.storage?.low == true, "6 % free")
    }

    @Test func whatTheTVDidNotSayIsNotMadeUp() {
        #expect(TVDetails.parse("") == TVDetails())
        let d = TVDetails.parse("screen\t0x0\nrefresh\t0\nram_total\t0\nram_free\t0\ndisk_total\t100\ndisk_free\t200\nuptime\t-5\napps\tmany\nmodel\t\n")
        #expect(d == TVDetails())
        #expect(TVDetails.parse("disk_total\t100").storage == nil, "how much is free isn't known")
        #expect(TVDetails.parse("disk_total\t100\ndisk_free\t0").storage?.used == 1)
        #expect(TVDetails.parse("model\t\u{1B}[31mX\u{7}").model == "[31mX")
        #expect(TVDetails.parse("manufacturer\tDemo\nmodel\tdemo 4K").name == "demo 4K")
    }

    @Test func theReportSaysThatTheAgentIsMissing() async throws {
        let tv = TV { _, what, _ in ProcessResult(exitCode: 0, stdout: what == "info" ? Self.info : "", stderr: "") }
        try await with(tv) { h, _, _ in
            let r = try #require(try await h.report())
            #expect(r.details == TVDetails.parse(Self.info) && r.agent == .missing && !r.agentIsOld)
            #expect(tv.runs.get() == ["192.0.2.20 info"])
        }
    }

    @Test func aTVThatDoesNotAnswerIsAnError() async throws {
        let tv = TV { _, _, _ in ProcessResult(exitCode: 1, stdout: "", stderr: "error: closed") }
        try await with(tv) { h, _, _ in
            await #expect(throws: TVAgentError.self) { _ = try await h.report() }
        }
    }

    /// Without the person's yes nothing is put on the TV.
    @Test func withoutTheHelperNothingIsPushed() async throws {
        let tv = TV { _, _, _ in ProcessResult(exitCode: 0, stdout: Self.info, stderr: "") }
        try await with(tv) { h, _, _ in
            h.setConsent(false)
            await #expect(throws: TVAgentError.self) { _ = try await h.report() }          // this fake says nothing to getprop
            #expect(tv.pushes.get() == 0 && tv.runs.get().isEmpty && tv.installs.get() == 0)
        }
    }

    /// FlingPort sees to the standby settings itself; the rest is for the person.
    @Test func theAgentsProblemsForThePerson() {
        var h = TVAgent.Health()
        h.problems = [(code: "wifi_sleeps", detail: "x")]
        #expect(TVReport.agent(h) == .fine)
        h.problems.append((code: "disk_low", detail: "348 MB"))
        #expect(TVReport.agent(h) == .problems([.init(code: "disk_low", detail: "348 MB")]))
    }

    /// A TV is set up once in a run, and again when the person presses the tile.
    @Test func installAgentAsksAgain() async throws {
        let tv = TV { _, _, _ in Self.lines("com.example.video") }
        try await with(tv) { h, _, _ in
            await h.connected(favorites: [])
            await h.connected(favorites: [])
            #expect(tv.installs.get() == 1)
            h.installAgent(favorites: [])
            #expect(await until { tv.installs.get() == 2 })
        }
    }
}

/// Setting the agent up through a fake adb that behaves like a TV: what is installed, removed, granted and when.
@MainActor @Suite struct TVAgentSetUpTests {
    final class TV: ProcessRunning, @unchecked Sendable {
        let code: Locked<Int>, playing = Locked(false), answers: Locked<[String]>, log = Locked<[String]>([]), deaf = Locked(false)
        /// `answers`: what adb prints to each install, "Success" after them.
        init(has code: Int, answers: [String] = []) { self.code = Locked(code); self.answers = Locked(answers) }
        func count(_ what: String) -> Int { log.get().filter { $0.contains(what) }.count }
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            let all = args.joined(separator: " ")
            func out(_ s: String, _ e: Int32 = 0) -> ProcessResult { ProcessResult(exitCode: e, stdout: s, stderr: "") }
            if args.contains("devices") { return out("List of devices attached\n192.0.2.20:5555\tdevice\n") }
            log.mutate { $0.append(all) }
            if args.contains("uninstall") || all.contains("pm uninstall") { code.mutate { $0 = 0 }; return out("Success") }
            if args.contains("install") {
                var a = "Success"
                answers.mutate { if !$0.isEmpty { a = $0.removeFirst() } }
                if a == "silence" { return ProcessResult(exitCode: 15, stdout: "", stderr: "", timedOut: true) }
                if a == "Success" { code.mutate { $0 = TVAgent.versionCode } }
                return ProcessResult(exitCode: a == "Success" ? 0 : 1, stdout: a, stderr: "")
            }
            if all.contains("versionCode=") {
                if deaf.get() { return ProcessResult(exitCode: 1, stdout: "", stderr: "error: device offline") }
                return code.get() > 0 ? out("    versionCode=\(code.get()) minSdk=21\n") : out("", 1)
            }
            if all.contains("dumpsys media_session") {
                return out(playing.get() ? "  Sessions Stack - have 1 sessions:\n    x com.example.video/x\n      package=com.example.video\n      active=true\n      state=PlaybackState {state=3, position=1000, buffered position=0, speed=1.0, updated=1000}\n      metadata: size=1, description=Demo, x, null\n__UP__\n10.0 1.0\n" : "__UP__\n10.0 1.0\n")
            }
            if all.contains("ro.build.version.sdk") { return out("34\n") }
            return out("")
        }
    }

    /// `body` gets a maker of helpers: another one is FlingPort started again.
    private func with(_ tv: TV, asked: Bool = true, names: Bool? = true, dex: Bool = false, _ body: (() -> TVHelper) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("tvagent-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = "tvagent-\(UUID().uuidString)", d = try #require(UserDefaults(suiteName: name))
        defer { try? FileManager.default.removeItem(at: dir); d.removePersistentDomain(forName: name) }
        if let names { d.set(names ? "yes" : "no", forKey: TVHelper.consentKey) }
        if asked { d.set(["192.0.2.20": true, "192.0.2.21": true], forKey: TVHelper.answersKey) }      // the person said yes for these TVs
        let adb = ADBController(locate: { "/fake/adb" }, makeClient: {
            ADBClient(executable: $0, runner: tv, store: MemoryADBPortStore(), probe: { _, _ in true })
        })
        adb.use(ip: "192.0.2.20")
        await adb.connect()
        #expect(adb.isConnected)
        let dexFile = dir.appendingPathComponent("tv-icons.dex").path
        if dex { try Data("x".utf8).write(to: URL(fileURLWithPath: dexFile)) }
        var all: [TVHelper] = []
        try await body {
            let h = TVHelper(adb: adb, defaults: d, icons: TVIconStore(folder: dir), resource: { _, t in t == "apk" ? "/fake/tv-agent.apk" : dex ? dexFile : nil }, pauses: [.seconds(60)])
            all.append(h)
            return h
        }
        all.forEach { $0.tvChanged(ip: nil) }
    }

    /// A TV the person wasn't asked about gets nothing by itself; it is offered once, and "Not needed" is kept for that TV.
    @Test func offeredOnceForEachTV() async throws {
        let tv = TV(has: 0)
        try await with(tv, asked: false) { make in
            let h = make(), ip = "192.0.2.20"
            await h.connected(favorites: [])
            #expect(tv.count(" install ") == 0 && h.offers(ip))
            h.decline(ip)
            #expect(!h.offers(ip) && !make().offers(ip), "also after a restart")
            await h.connected(favorites: [])
            #expect(tv.count(" install ") == 0)
            await h.bringAgent(favorites: [])                    // "Install" in the settings
            #expect(tv.count(" install ") == 1 && !h.offers(ip))
        }
    }

    /// Two answers, all four pairs, on a TV without Fling Agent: each does its own thing only.
    @Test(arguments: [(true, true), (true, false), (false, true), (false, false)]) func twoAnswers(names: Bool, agent: Bool) async throws {
        let tv = TV(has: 0)
        try await with(tv, asked: false, names: nil, dex: true) { make in
            let h = make(), ip = "192.0.2.20"
            await h.connected(favorites: ["com.example.video"])
            #expect(h.consent == nil && h.offers(ip) && tv.count(" install ") == 0 && tv.count("app.fling.tv.Icons") == 0, "nothing before an answer")
            if agent { await h.bringAgent(favorites: ["com.example.video"]) } else { h.decline(ip) }
            #expect(h.consent == nil, "Install switches nothing else on")
            h.setConsent(names, favorites: ["com.example.video"])
            for _ in 0..<20 { try await Task.sleep(for: .milliseconds(20)) }
            let again = make()                                   // FlingPort started again
            await again.connected(favorites: ["com.example.video"])
            #expect((tv.count(" install ") > 0) == agent && (tv.count("app.fling.tv.Icons") > 0) == names, "names \(names), agent \(agent)")
            #expect(again.consent == (names ? .yes : .no) && !again.offers(ip))
        }
    }

    /// From 1.0.0, where one answer was for both. Yes: the names stay on, Fling Agent stays and is updated, and isn't put on a TV without it unasked.
    @Test(arguments: [true, false]) func fromOneAnswer(yes: Bool) async throws {
        let old = TV(has: TVAgent.versionCode - 1)
        try await with(old, asked: false, names: yes) { make in
            let h = make()
            await h.connected(favorites: [])
            #expect(old.count(" install -r ") == (yes ? 1 : 0) && h.consent == (yes ? .yes : .no) && !h.offers("192.0.2.20"))
            #expect(old.count("pm grant") == 0 || yes, "a no: only looked at")
        }
        let without = TV(has: 0)
        try await with(without, asked: false, names: yes) { make in
            let h = make()
            await h.connected(favorites: [])
            #expect(without.count(" install ") == 0 && h.offers("192.0.2.20"), "offered once, also after a no")
            h.decline("192.0.2.20")
            #expect(!make().offers("192.0.2.20"))
        }
    }

    /// A yes to the names given in this version isn't the old one for both.
    @Test func aNewYesIsForTheNamesOnly() async throws {
        let tv = TV(has: TVAgent.versionCode - 1)
        try await with(tv, asked: false, names: nil) { make in
            make().setConsent(true)
            await make().connected(favorites: [])
            #expect(tv.count(" install ") == 0 && tv.count("pm grant") == 0)
        }
    }

    @Test func oneThatIsThereIsNotOffered() async throws {
        let tv = TV(has: TVAgent.versionCode)
        try await with(tv, asked: false) { make in
            let h = make()
            await h.connected(favorites: [])
            #expect(!h.offers("192.0.2.20") && tv.count(" install ") == 0)
        }
    }

    @Test func removedIsRemovedAndStaysAway() async throws {
        let tv = TV(has: TVAgent.versionCode)
        try await with(tv) { make in
            let h = make()
            await h.connected(favorites: [])
            #expect(await h.removeAgent() == nil)
            #expect(tv.code.get() == 0 && tv.count("pm uninstall app.fling.tv") == 1 && tv.count("uninstall") == 1)
            await h.connected(favorites: [])
            await make().connected(favorites: [])
            #expect(tv.count(" install ") == 0 && !h.offers("192.0.2.20"))
        }
    }

    /// Removed on the TV itself, by its settings: that is a no as well, also after a restart.
    @Test func removedOnTheTVStaysAway() async throws {
        let tv = TV(has: TVAgent.versionCode)
        try await with(tv) { make in
            await make().connected(favorites: [])
            tv.code.mutate { $0 = 0 }
            let h = make()
            await h.connected(favorites: [])
            await make().connected(favorites: [])
            #expect(tv.count(" install ") == 0 && !h.offers("192.0.2.20"))
            await h.bringAgent(favorites: [])
            #expect(tv.count(" install ") == 1, "asked for again")
        }
    }

    /// The router gave the address to another TV: the yes of the one before isn't its own. The old one at a new address keeps its answer.
    @Test func anAnswerBelongsToTheTVNotToItsAddress() async throws {
        let ip = "192.0.2.20", a = TVIdentity(macs: ["aa:bb:cc:00:00:01"]), b = TVIdentity(macs: ["aa:bb:cc:00:00:02"])
        let tv = TV(has: 0)
        try await with(tv, asked: false) { make in
            var at = [ip: a]
            @MainActor func helper() -> TVHelper { let h = make(); h.identity = { at[$0] ?? TVIdentity() }; return h }
            await helper().bringAgent(favorites: [])
            #expect(tv.count(" install ") == 1)
            tv.code.mutate { $0 = 0 }
            at = [ip: b, "192.0.2.9": a]
            let h = helper()
            await h.connected(favorites: [])
            #expect(tv.count(" install ") == 1 && h.offers(ip), "another TV is asked for itself")
            h.decline(ip)
            #expect(!helper().offers(ip))
        }
    }

    @Test func anOlderAgentIsUpdatedInPlace() async throws {
        let tv = TV(has: TVAgent.versionCode - 1)
        try await with(tv) { make in
            await make().connected(favorites: [])
            #expect(tv.count(" install -r ") == 1 && tv.count("uninstall") == 0)
            let log = tv.log.get(), i = log.firstIndex { $0.contains(" install -r ") } ?? .max
            for c in TVAgent.grantCommands(sdk: 34) { #expect((log.lastIndex { $0.contains(c) } ?? -1) > i, "granted again after it: \(c)") }
            await make().connected(favorites: [])
            #expect(tv.count(" install -r ") == 1, "it is there now")
        }
    }

    @Test func aNewerAgentStays() async throws {
        for tv in [TV(has: TVAgent.versionCode + 1), TV(has: TVAgent.versionCode - 1, answers: ["Failure [INSTALL_FAILED_VERSION_DOWNGRADE]"])] {
            try await with(tv) { make in
                let h = make()
                var said: [String] = []
                h.onMessage = { said.append($0) }
                await h.connected(favorites: [])
                #expect(said.isEmpty && tv.count("uninstall") == 0)
            }
        }
    }

    @Test func onlyAForeignSignatureIsRemoved() async throws {
        let foreign = TV(has: TVAgent.versionCode - 1, answers: ["Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Package app.fling.tv signatures do not match]"])
        try await with(foreign) { make in
            await make().connected(favorites: [])
            #expect(foreign.count("uninstall") == 1 && foreign.count(" install -r ") == 2 && foreign.code.get() == TVAgent.versionCode)
        }
        for why in ["Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]", "Existing package signatures do not match", "Failure [INSTALL_FAILED_VERIFICATION_FAILURE]",
                    "Failure [INSTALL_PARSE_FAILED_NO_CERTIFICATES]", "error: closed", "silence"] {
            let tv = TV(has: TVAgent.versionCode - 1, answers: [why])
            try await with(tv) { make in
                await make().connected(favorites: [])
                #expect(tv.count("uninstall") == 0 && tv.code.get() == TVAgent.versionCode - 1, "\(why)")
                #expect(tv.count("am start-foreground-service") == 1, "the old one goes on: \(why)")
            }
        }
    }

    /// Refused, or nobody answered the TV's question: not again for a day, also after a restart; at once when asked for.
    @Test(arguments: ["Failure [INSTALL_FAILED_USER_RESTRICTED]", "silence"]) func aRefusalHoldsForADay(_ why: String) async throws {
        let tv = TV(has: TVAgent.versionCode - 1, answers: [why, why, why])
        try await with(tv) { make in
            let t0 = Date(), first = make()
            var said: [String] = []
            first.onMessage = { said.append($0) }
            for _ in 0..<3 { await first.connected(favorites: []) }                 // the Mac woke up, the TV came back
            #expect(tv.count(" install -r ") == 1 && said.count == 1)
            let again = make()
            again.now = { t0 + 23 * 3600 }
            await again.connected(favorites: [])
            #expect(tv.count(" install -r ") == 1)
            again.now = { t0 + 25 * 3600 }
            await again.connected(favorites: [])
            #expect(tv.count(" install -r ") == 2)
            again.installAgent(favorites: [])
            for _ in 0..<150 where tv.count(" install -r ") < 3 { try await Task.sleep(for: .milliseconds(20)) }
            #expect(tv.count(" install -r ") == 3, "the person asked")
        }
    }

    @Test func notWhileSomebodyWatches() async throws {
        let tv = TV(has: TVAgent.versionCode - 1)
        try await with(tv) { make in
            let h = make()
            let live = Locked(true)
            h.watching = { live.get() }
            h.agentPause = .milliseconds(60)
            await h.connected(favorites: [])
            #expect(tv.count(" install -r ") == 0)
            tv.playing.mutate { $0 = true }
            live.mutate { $0 = false }
            try await Task.sleep(for: .milliseconds(400))
            #expect(tv.count(" install -r ") == 0, "a film on the TV itself")
            tv.playing.mutate { $0 = false }
            for _ in 0..<150 where tv.count(" install -r ") == 0 { try await Task.sleep(for: .milliseconds(20)) }
            #expect(tv.count(" install -r ") == 1, "by itself, once it is over")
        }
    }

    /// The link broke at the question which agent is there: that isn't "none".
    @Test func anUnknownAgentIsNotInstalledOver() async throws {
        let tv = TV(has: TVAgent.versionCode)
        tv.deaf.mutate { $0 = true }
        try await with(tv) { make in
            await make().connected(favorites: [])
            #expect(tv.count(" install -r ") == 0)
        }
    }
}
