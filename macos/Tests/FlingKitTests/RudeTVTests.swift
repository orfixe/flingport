// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import CryptoKit
import Foundation
import Network
import Testing
@testable import FlingKit

/// A TV on 127.0.0.1 that answers wrongly on purpose. `manners` gets each connection once something was asked on it
/// (`hello` first, for the agent) and writes until it returns; then the connection is closed.
final class RudeTV: @unchecked Sendable {
    let port: Int
    private let fd: Int32
    private let over = Locked(false)
    var isOver: Bool { over.get() }

    init(hello: String? = nil, _ manners: @escaping @Sendable (RudeTV, Int32, String) -> Void) throws {
        let s = socket(AF_INET, SOCK_STREAM, 0)
        var addr = sockaddr_in()
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = TestPort.next().rawValue.bigEndian
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let ok = withUnsafeMutablePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(s, $0, len) == 0 && listen(s, 8) == 0 && getsockname(s, $0, &len) == 0 }
        }
        guard s >= 0, ok else { throw POSIXError(.EADDRNOTAVAIL) }
        fd = s
        port = Int(UInt16(bigEndian: addr.sin_port))
        Thread { [self] in
            var p = pollfd(fd: s, events: Int16(POLLIN), revents: 0)
            while !isOver {
                guard poll(&p, 1, 50) > 0 else { continue }
                let c = accept(s, nil, nil)
                guard c >= 0 else { continue }
                Thread { [self] in
                    var one: Int32 = 1, wait = timeval(tv_sec: 0, tv_usec: 100_000)
                    setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, 4)
                    setsockopt(c, SOL_SOCKET, SO_SNDTIMEO, &wait, socklen_t(MemoryLayout<timeval>.size))
                    if let hello { say(c, hello) }
                    var b = [UInt8](repeating: 0, count: 8192)
                    let n = recv(c, &b, b.count, 0)
                    if n > 0 { manners(self, c, String(decoding: b[0..<n], as: UTF8.self)) }
                    close(c)
                }.start()
            }
            close(s)
        }.start()
    }

    func stop() { over.mutate { $0 = true } }

    /// False: nobody listens any more.
    @discardableResult func say(_ c: Int32, _ d: Data) -> Bool {
        var at = 0
        while at < d.count, !isOver {
            let n = d.withUnsafeBytes { send(c, $0.baseAddress! + at, d.count - at, 0) }
            if n > 0 { at += n } else if errno != EAGAIN { return false }
        }
        return !isOver
    }
    @discardableResult func say(_ c: Int32, _ s: String) -> Bool { say(c, Data(s.utf8)) }

    /// Nothing at all, the line open.
    func hush(_ c: Int32) { while !isOver { usleep(20_000) } }
    /// The same piece over and over, no faster than a home network: the tests beside this one go on.
    func babble(_ c: Int32, _ piece: Data) { while say(c, piece) { usleep(2000) } }
    func babble(_ c: Int32, _ s: String) { babble(c, Data(s.utf8)) }
    func dribble(_ c: Int32, _ s: String, every ms: UInt32) { for b in s.utf8 { if !say(c, Data([b])) { return }; usleep(ms * 1000) } }
}

@Suite(.serialized) struct RudeTVTests {
    // MARK: Fling Agent

    private static let hello = #"{"ev":"hello","proto":1,"code":8,"features":["ping"],"perm":{}}"# + "\n"

    /// What a call came to, how long it took, and whether the link is still there.
    private func call(timeout: TimeInterval = 1, _ manners: @escaping @Sendable (RudeTV, Int32, String) -> Void) async throws -> (String, TimeInterval, Bool) {
        let tv = try RudeTV(hello: Self.hello, manners)
        defer { tv.stop() }
        let runner = ADBScriptRunner()
        runner.on(["forward", "tcp:0"], stdout: "\(tv.port)\n")
        let link = TVAgentLink(ip: "192.0.2.5", adb: ADBClient(executable: "/nonexistent/adb", runner: runner, store: MemoryADBPortStore(), probe: { _, _ in true }))
        return await aside {
            guard link.open() else { return ("no hello", 0, false) }
            let t0 = Date()
            var what = "ok"
            do { _ = try link.call("ping", timeout: timeout) } catch let f as TVAgentLink.Failure { what = TVAgentLink.word(f) } catch { what = "\(error)" }
            return (what, Date().timeIntervalSince(t0), link.alive)
        }
    }

    @Test func aSilentAgent() async throws {
        let (what, took, _) = try await call(timeout: 0.5) { tv, c, _ in tv.hush(c) }
        #expect(what == "timeout" && took < 2)
    }

    @Test func anAgentThatAnswersByteByByte() async throws {
        let (what, _, alive) = try await call(timeout: 5) { tv, c, _ in tv.dribble(c, "{\"id\":1,\"ok\":true}\n", every: 5); tv.hush(c) }
        #expect(what == "ok" && alive)
    }

    @Test func anAgentWhoseLineNeverEnds() async throws {
        let (what, took, alive) = try await call(timeout: 20) { tv, c, _ in tv.babble(c, String(repeating: "x", count: 65_536)) }
        #expect(what == "closed" && !alive && took < 10, "\(what) after \(took)")
    }

    @Test func anAgentThatOnlyTellsItsEvents() async throws {
        let (what, took, _) = try await call(timeout: 1) { tv, c, _ in tv.babble(c, String(repeating: "{\"ev\":\"x\"}\n", count: 100)) }
        #expect(what == "timeout" && took < 5, "\(what) after \(took)")
    }

    @Test func anAgentThatHangsUpInTheMiddle() async throws {
        let (what, took, alive) = try await call { tv, c, _ in tv.say(c, "{\"id\":1,\"ok\":tr") }
        #expect(what == "closed" && !alive && took < 1)
    }

    @Test func bracketsWithoutEndAreNoAnswer() async throws {
        for deep in [600, 200_000] {
            let s = String(repeating: "[", count: deep) + String(repeating: "]", count: deep)
            #expect(TVAgent.object("{\"id\":1,\"ok\":true,\"x\":\(s)}") == nil)
            #expect(NetTVProto.webosParse("{\"type\":\"registered\",\"id\":\"reg\",\"payload\":\(s)}") == nil)
        }
        let (what, _, alive) = try await call { tv, c, _ in
            tv.say(c, String(repeating: "{\"a\":", count: 50_000) + "\n{\"id\":1,\"ok\":true}\n"); tv.hush(c)
        }
        #expect(what == "ok" && alive, "the next line is read as usual")
    }

    @Test func onlyRealDepthCounts() throws {
        func nested(_ n: Int) -> Data { Data((String(repeating: "[", count: n) + String(repeating: "]", count: n)).utf8) }
        #expect((try? SafeJSON.object(with: nested(SafeJSON.maxDepth))) != nil)
        #expect(throws: SafeJSON.TooDeep.self) { _ = try SafeJSON.object(with: nested(SafeJSON.maxDepth + 1)) }
        // brackets in words, a quote with a backslash, many brackets side by side
        let words = String(repeating: "[{", count: 500) + "\\\"" + String(repeating: "[", count: 500)
        #expect((try SafeJSON.object(with: Data("{\"a\":\"\(words)\"}".utf8)) as? [String: String])?["a"]?.count == 1501)
        #expect((try SafeJSON.object(with: Data(("[" + Array(repeating: "[1]", count: 5000).joined(separator: ",") + "]").utf8)) as? [Any])?.count == 5000)
    }

    // MARK: HTTP (Samsung, LG, Roku, Kodi, DLNA, Cast's own page), both ways it is asked

    private func get(timeout: TimeInterval = 1, bound: Bool, _ manners: @escaping @Sendable (RudeTV, Int32, String) -> Void) async throws -> (Int?, TimeInterval) {
        let tv = try RudeTV(manners)
        defer { tv.stop() }
        let req = URLRequest(url: URL(string: "http://127.0.0.1:\(tv.port)/info")!, timeoutInterval: timeout), t0 = Date()
        let got = bound ? try? await TVHTTP.direct(req, host: "127.0.0.1", timeout: timeout) : try? await TVHTTP.data(for: req, timeout: timeout)
        return (got?.0.count, Date().timeIntervalSince(t0))
    }

    @Test(arguments: [false, true]) func rudeHTTP(bound: Bool) async throws {
        var (n, took) = try await get(bound: bound) { tv, c, _ in tv.hush(c) }
        #expect(n == nil && took < 4, "silent")
        (n, took) = try await get(timeout: 5, bound: bound) { tv, c, _ in tv.dribble(c, "HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello", every: 5) }
        #expect(n == 5, "byte by byte")
        (n, took) = try await get(timeout: 1, bound: bound) { tv, c, _ in tv.babble(c, String(repeating: "x", count: 65_536)) }
        #expect(n == nil && took < 5, "a head without end: \(took)")
        (n, took) = try await get(timeout: 20, bound: bound) { tv, c, _ in
            tv.say(c, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n"); tv.babble(c, String(repeating: "x", count: 65_536))
        }
        #expect(n == nil && took < 15, "a body without end: \(took)")
        (n, took) = try await get(timeout: 20, bound: bound) { tv, c, _ in
            tv.say(c, "HTTP/1.1 200 OK\r\nContent-Length: 99999999999\r\n\r\n"); tv.babble(c, String(repeating: "x", count: 65_536))
        }
        #expect(n == nil && took < 15, "a body too long: \(took)")
        // a list of apps as long as they get still comes
        (n, _) = try await get(timeout: 20, bound: bound) { tv, c, _ in
            tv.say(c, "HTTP/1.1 200 OK\r\nContent-Length: 2000000\r\n\r\n" + String(repeating: "x", count: 2_000_000)); tv.hush(c)
        }
        #expect(n == 2_000_000)
    }

    @Test func httpCutInTheMiddle() async throws {
        let (n, took) = try await get(timeout: 5, bound: false) { tv, c, _ in tv.say(c, "HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\nhalf") }
        #expect(n == nil && took < 3)
    }

    // MARK: WebSocket (Samsung, LG)

    private static func open(_ tv: RudeTV, _ c: Int32, _ head: String) {
        let key = head.components(separatedBy: "\r\n").first { $0.lowercased().hasPrefix("sec-websocket-key:") }?.dropFirst(18).trimmingCharacters(in: .whitespaces) ?? ""
        let accept = Data(Insecure.SHA1.hash(data: Data((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").utf8))).base64EncodedString()
        tv.say(c, "HTTP/1.1 101 x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: \(accept)\r\n\r\n")
    }
    private static func frame(_ n: Int) -> Data {
        Data([0x81, 127]) + withUnsafeBytes(of: UInt64(n).bigEndian) { Data($0) } + Data(repeating: 0x78, count: n)
    }

    /// The length of the first message, nil: the socket ended; and when.
    private func listen(wait: TimeInterval, _ manners: @escaping @Sendable (RudeTV, Int32, String) -> Void) async throws -> (String, TimeInterval) {
        let tv = try RudeTV(manners)
        defer { tv.stop() }
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", automatic: false), t0 = Date()
        s.resume()
        let got = Locked<String?>(nil)
        s.receive { r in got.mutate { $0 = (try? r.get()).map { "\($0.utf8.count)" } ?? "ended" } }
        while got.get() == nil, Date().timeIntervalSince(t0) < wait { try await Task.sleep(for: .milliseconds(20)) }
        let took = Date().timeIntervalSince(t0)
        s.cancel()
        return (got.get() ?? "still open", took)
    }

    @Test func rudeWebSockets() async throws {
        var (what, took) = try await listen(wait: 10) { tv, c, head in Self.open(tv, c, head); tv.say(c, Self.frame(2_000_000)); tv.hush(c) }
        #expect(what == "2000000", "a long list of apps")
        (what, took) = try await listen(wait: 20) { tv, c, head in Self.open(tv, c, head); tv.say(c, Self.frame(20_000_000)); tv.hush(c) }
        #expect(what == "ended" && took < 15, "too long a message")
        (what, _) = try await listen(wait: 10) { tv, c, head in Self.open(tv, c, head); tv.say(c, Self.frame(1000).prefix(300)) }
        #expect(what == "ended", "cut in the middle")
        (what, _) = try await listen(wait: 10) { tv, c, _ in tv.say(c, "HTTP/1.1 200 no\r\n\r\n") }
        #expect(what == "ended", "not a WebSocket")
        // quiet but open: "Allow?" on the TV's screen may stand there for a minute
        (what, _) = try await listen(wait: 2) { tv, c, head in Self.open(tv, c, head); tv.hush(c) }
        #expect(what == "still open")
    }

    @Test func aTVThatTalksFasterThanItIsRead() async throws {
        let tv = try RudeTV { tv, c, head in Self.open(tv, c, head); tv.babble(c, Data((0..<500).flatMap { _ in [0x81, 2, 0x68, 0x69] as [UInt8] })) }
        defer { tv.stop() }
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", automatic: false)
        s.resume()
        defer { s.cancel() }
        let n = Locked(0), ended = Locked(false)
        try await Task.sleep(for: .seconds(1))
        for _ in 0..<(TVSocket.maxWaiting + 50) where !ended.get() {
            await withCheckedContinuation { (k: CheckedContinuation<Void, Never>) in
                s.receive { r in if case .success = r { n.mutate { $0 += 1 } } else { ended.mutate { $0 = true } }; k.resume() }
            }
        }
        #expect(ended.get() && n.get() <= TVSocket.maxWaiting)
    }

    // MARK: one stuck, the others go on

    /// The first TV's adb hangs while its link is being closed; the second TV's link opens and answers meanwhile.
    @Test func aLinkStuckInClosingHoldsNoOther() async throws {
        final class Slow: ProcessRunning, @unchecked Sendable {
            let ports: [String: Int], removing = Locked(false)
            init(_ ports: [String: Int]) { self.ports = ports }
            func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
                let all = args.joined(separator: " ")
                if all.contains("192.0.2.5"), all.contains("--remove") { removing.mutate { $0 = true }; Thread.sleep(forTimeInterval: 3) }
                let port = ports.first { all.contains($0.key) }?.value ?? 0
                return ProcessResult(exitCode: 0, stdout: all.contains("tcp:0") ? "\(port)\n" : "", stderr: "")
            }
        }
        let one = try RudeTV(hello: Self.hello) { tv, c, _ in tv.hush(c) }
        let two = try RudeTV(hello: Self.hello) { tv, c, _ in tv.say(c, "{\"id\":1,\"ok\":true}\n"); tv.hush(c) }
        defer { one.stop(); two.stop() }
        let runner = Slow(["192.0.2.5:": one.port, "192.0.2.6:": two.port])
        let adb = ADBClient(executable: "/nonexistent/adb", runner: runner, store: MemoryADBPortStore(), probe: { _, _ in true })
        let a = TVAgentLink(ip: "192.0.2.5", adb: adb), b = TVAgentLink(ip: "192.0.2.6", adb: adb)
        #expect(await Task.detached { a.open() }.value)
        let closed = Locked(false)
        Thread { a.close(); closed.mutate { $0 = true } }.start()
        while !runner.removing.get() { try await Task.sleep(for: .milliseconds(10)) }
        let ok = await aside { b.open() && (try? b.call("ping", timeout: 1)) != nil }
        #expect(ok && !closed.get(), "the second answered while the first was still closing")
    }

    /// A TV that keeps the line open after it was left, and another one beside it.
    @Test func aSocketNobodyClosesHoldsNoOther() async throws {
        let one = try RudeTV { tv, c, head in Self.open(tv, c, head); tv.hush(c) }
        defer { one.stop() }
        let t0 = Date()
        for _ in 0..<5 {
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(one.port)/")!, host: "127.0.0.1", automatic: false)
            s.resume(); s.receive { _ in }
            try await Task.sleep(for: .milliseconds(50))
            s.cancel()
        }
        #expect(Date().timeIntervalSince(t0) < 2, "leaving waits for nobody")
        let (what, took) = try await listen(wait: 5) { tv, c, head in Self.open(tv, c, head); tv.say(c, Self.frame(70_000)); tv.hush(c) }
        #expect(what == "70000" && took < 3)
    }

    // MARK: Android TV's remote, adb

    @Test func androidTVFramesThatLie() {
        var b = [UInt8](repeating: 0xFF, count: 64)
        #expect(throws: (any Error).self) { _ = try ProtoFrame.next(in: &b) }          // a length without end
        b = [0xFF, 0xFF, 0xFF, 0xFF, 0x0F]
        #expect(throws: (any Error).self) { _ = try ProtoFrame.next(in: &b) }          // 4 GB
        b = [3, 1, 2]
        #expect((try? ProtoFrame.next(in: &b)) == .some(nil) && b.count == 3)          // the rest is on its way
    }

    @Test func adbThatNeverStopsTalking() async throws {
        let r = try await aside(Aside.programs) { try SystemProcessRunner().run("/usr/bin/yes", [String(repeating: "x", count: 1000)], timeout: 1) }
        #expect(r.timedOut && !r.stdout.isEmpty && r.stdout.utf8.count <= SystemProcessRunner.maxOutput)
    }
}

/// Kodi and DLNA say what they play only when asked: every 4 s while the remote is seen, five times more seldom else.
struct MediaPollTests {
    @MainActor @Test func aClosedPanelAsksSeldomAndAnOpenedOneAtOnce() async throws {
        let asked = Locked(0)
        let kodi = try RudeTV { tv, c, start in
            var request = start, b = [UInt8](repeating: 0, count: 4096)
            while !request.contains("jsonrpc\"") {                  // the body may come after the head
                let n = recv(c, &b, b.count, 0)
                guard n > 0 else { return }
                request += String(decoding: b[0..<n], as: UTF8.self)
            }
            if request.contains("GetActivePlayers") { asked.mutate { $0 += 1 } }
            let body = request.contains("Ping") ? #"{"id":1,"jsonrpc":"2.0","result":"pong"}"# : #"{"id":1,"jsonrpc":"2.0","result":[]}"#
            tv.say(c, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: \(body.utf8.count)\r\nConnection: close\r\n\r\n" + body)
        }
        defer { kodi.stop() }
        let name = "MediaPollTests-\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let hub = NetTVHub(defaults: d, vault: nil)
        hub.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        hub.media.remember(kodiPort: kodi.port, for: "127.0.0.1")
        hub.remember([NetTV(kind: .kodi, ip: "127.0.0.1", name: "Demo Kodi", model: "Kodi")])
        hub.mediaEvery = .milliseconds(600)
        var seen = false
        hub.isSeen = { seen }
        hub.select(ip: "127.0.0.1")
        defer { hub.select(ip: nil) }
        for _ in 0..<200 where asked.get() == 0 { try await Task.sleep(for: .milliseconds(20)) }
        #expect(asked.get() == 1)
        try await Task.sleep(for: .milliseconds(1500))
        #expect(asked.get() == 1, "two turns with nobody looking")
        seen = true
        hub.readMediaNow()                                          // the panel opened
        for _ in 0..<25 where asked.get() == 1 { try await Task.sleep(for: .milliseconds(20)) }
        #expect(asked.get() == 2, "at once, not at the next turn")
        for _ in 0..<200 where asked.get() < 4 { try await Task.sleep(for: .milliseconds(20)) }
        #expect(asked.get() >= 4, "and every turn while it is open")
    }
}
