// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network
import Testing
@testable import FlingKit

/// The server for files cast from this Mac, asked over 127.0.0.1.
@Suite struct CastFileServerTests {
    private static func folder() throws -> URL {
        let d = FileManager.default.temporaryDirectory.appendingPathComponent("fling-files-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }

    /// A plain socket: what the server really sends, byte for byte.
    final class Raw: @unchecked Sendable {
        let fd: Int32
        init(_ port: Int) throws {
            fd = socket(AF_INET, SOCK_STREAM, 0)
            var a = sockaddr_in()
            a.sin_family = sa_family_t(AF_INET)
            a.sin_port = in_port_t(port).bigEndian
            inet_pton(AF_INET, "127.0.0.1", &a.sin_addr)
            let ok = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
            guard ok == 0 else { Darwin.close(fd); throw POSIXError(.ECONNREFUSED) }
            var t = timeval(tv_sec: 10, tv_usec: 0), one: Int32 = 1
            setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &t, socklen_t(MemoryLayout<timeval>.size))
            setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, socklen_t(MemoryLayout<Int32>.size))
        }
        func say(_ s: String) { _ = s.withCString { Darwin.send(fd, $0, strlen($0), 0) } }
        /// Up to `n` bytes; nil: nothing more (closed or 10 s of silence).
        func some(_ n: Int = 65_536) -> Data? {
            var b = [UInt8](repeating: 0, count: n)
            let got = recv(fd, &b, n, 0)
            return got > 0 ? Data(b[..<got]) : nil
        }
        func all() -> Data { var d = Data(); while let x = some() { d.append(x) }; return d }
        func close() { Darwin.close(fd) }
    }

    private func ask(_ url: URL, method: String = "GET", path: String? = nil, _ headers: String...) throws -> (status: Int, head: String, body: Data) {
        let r = try Raw(url.port!)
        defer { r.close() }
        r.say("\(method) \(path ?? url.path(percentEncoded: true)) HTTP/1.1\r\nHost: x\r\n" + headers.map { $0 + "\r\n" }.joined() + "\r\n")
        let all = r.all()
        let cut = try #require(all.range(of: Data("\r\n\r\n".utf8)))
        let head = String(decoding: all[..<cut.lowerBound], as: UTF8.self)
        return (Int(head.split(separator: " ")[1]) ?? 0, head, Data(all[cut.upperBound...]))
    }

    @Test func requestsAreRead() {
        let r = CastFileServer.parse(Data("GET /t/1/a.mp4?x=1 HTTP/1.1\r\nHost: x\r\nrange: bytes=5-9".utf8))
        #expect(r == .init(method: "GET", path: "/t/1/a.mp4", range: "bytes=5-9"))
        for bad in ["", "GET", "GET /", "GET http://x/ HTTP/1.1", "GET  / HTTP/1.1", "GET / SPDY"] {
            #expect(CastFileServer.parse(Data(bad.utf8)) == nil, "\(bad)")
        }
    }

    @Test func ranges() {
        let table: [(String?, CastFileServer.Span)] = [
            (nil, .whole), ("bytes=0-", .part(0...99)), ("bytes=10-19", .part(10...19)), ("bytes=99-", .part(99...99)),
            ("bytes=90-500", .part(90...99)), ("bytes=-10", .part(90...99)), ("bytes=-500", .part(0...99)),
            ("bytes=100-", .none), ("bytes=-0", .none), ("bytes=0-1,5-6", .whole), ("bytes=9-5", .whole), ("bytes=a-b", .whole),
            ("bytes=-", .whole), ("bytes=5", .whole), ("chars=0-5", .whole), ("Bytes=1-2", .part(1...2)),
            ("bytes=99999999999999999999-", .whole),
        ]
        for (h, want) in table { #expect(CastFileServer.range(h, size: 100) == want, "\(h ?? "none")") }
        #expect(CastFileServer.range("bytes=0-", size: 0) == .none)
        #expect(CastFileServer.range(nil, size: 0) == .whole)
    }

    @Test func types() {
        #expect(CastFileServer.mime("subs.vtt") == "text/vtt", "anything else makes catt start its own server")
        for e in MediaFiles.video { #expect(CastFileServer.mime("a.\(e)").hasPrefix("video/")) }
        for e in MediaFiles.audio { #expect(CastFileServer.mime("a.\(e)").hasPrefix("audio/")) }
        for e in MediaFiles.image { #expect(CastFileServer.mime("a.\(e.uppercased())").hasPrefix("image/")) }
    }

    @Test func aFileInWholeAndInParts() throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let bytes = Data((0..<600_000).map { UInt8(truncatingIfNeeded: $0 &* 31) })
        for name in ["Film.mp4", "Мой фильм #1 100% \"так\"?.mp4"] {
            let file = dir.appendingPathComponent(name)
            try bytes.write(to: file)
            let s = CastFileServer()
            defer { s.stop() }
            let served = Locked<[String]>([])
            s.onServed = { id, from, own in served.mutate { $0.append("\(id) \(from) \(own)") } }
            let url = try s.publish(file.path, name: name, tv: "127.0.0.1")
            #expect(url.host == "127.0.0.1" && !url.absoluteString.contains(dir.lastPathComponent) && !url.absoluteString.contains(NSUserName()))
            let whole = try ask(url)
            #expect(whole.status == 200 && whole.body == bytes)
            #expect(whole.head.contains("Content-Type: video/mp4") && whole.head.contains("Access-Control-Allow-Origin: *")
                    && whole.head.contains("Accept-Ranges: bytes") && whole.head.contains("Content-Length: 600000"))
            let mid = try ask(url, "Range: bytes=300000-300009")
            #expect(mid.status == 206 && mid.body == bytes[300_000...300_009] && mid.head.contains("Content-Range: bytes 300000-300009/600000"))
            #expect(try ask(url, "Range: bytes=-5").body == bytes.suffix(5))
            #expect(try ask(url, "Range: bytes=0-").status == 206)
            let past = try ask(url, "Range: bytes=600000-")
            #expect(past.status == 416 && past.head.contains("Content-Range: bytes */600000") && past.body.isEmpty)
            let head = try ask(url, method: "HEAD")
            #expect(head.status == 200 && head.body.isEmpty && head.head.contains("Content-Length: 600000"))
            #expect(try ask(url, method: "OPTIONS").status == 204)
            #expect(try ask(url, method: "POST").status == 405)
            #expect(served.get().allSatisfy { $0 == "1 127.0.0.1 127.0.0.1" } && served.get().count == 4)
        }
    }

    @Test func everyOtherAddressIsTheSame404() throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.mp4")
        try Data("secret".utf8).write(to: file)
        let s = CastFileServer()
        defer { s.stop() }
        let url = try s.publish(file.path, name: "a.mp4", tv: "127.0.0.1")
        let token = url.pathComponents[1]
        #expect(token.count == 32)
        var heads: Set<String> = []
        for path in ["/", "/a.mp4", "/\(token)", "/\(token)/", "/\(token)/1", "/\(token)/1/", "/\(token)/1/b.mp4", "/\(token)/2/a.mp4",
                     "/\(token)/1/a.mp4/", "/\(token)/1/../1/a.mp4", "/\(String(token.reversed()))x/1/a.mp4", "/\(token.dropLast())/1/a.mp4",
                     "//1/a.mp4", file.path, "/\(token)/1/..%2Fa.mp4", "/\(token)/..\(file.path)"] {
            let r = try ask(url, path: path)
            #expect(r.status == 404 && r.body.isEmpty, "\(path)")
            heads.insert(r.head)
        }
        #expect(heads.count == 1)
    }

    @Test func aLinkLivesForItsItemAndTheOneAfter() throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.jpg")
        try Data("x".utf8).write(to: file)
        let s = CastFileServer()
        s.nextItem()
        let one = try s.publish(file.path, name: "a.jpg", tv: "127.0.0.1")
        s.nextItem()
        let two = try s.publish(file.path, name: "a.jpg", tv: "127.0.0.1")
        #expect(try ask(one).status == 200 && ask(two).status == 200)
        s.nextItem()
        #expect(try ask(one).status == 404 && ask(two).status == 200)
        s.stop()
        var refused = false                                        // the port closes a moment later
        for _ in 0..<200 where !refused {
            if let r = try? Raw(two.port!) { #expect(r.some() == nil); r.close(); usleep(20_000) } else { refused = true }
        }
        #expect(refused)
        let again = try s.publish(file.path, name: "a.jpg", tv: "127.0.0.1")
        #expect(again.pathComponents[1] != two.pathComponents[1])
        #expect(try ask(again, path: two.path).status == 404)
        s.stop()
        #expect(throws: (any Error).self) { try s.publish(dir.appendingPathComponent("none.jpg").path, name: "none.jpg", tv: "127.0.0.1") }
    }

    @Test func aSilentConnectionIsCutAndASlowTVIsNot() async throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.mp4")
        let bytes = Data(repeating: 7, count: 12_000_000)
        try bytes.write(to: file)
        let s = CastFileServer(headTime: 0.6)
        defer { s.stop() }
        let url = try s.publish(file.path, name: "a.mp4", tv: "127.0.0.1")
        let silent = try Raw(url.port!), slow = try Raw(url.port!)
        defer { silent.close(); slow.close() }
        silent.say("GET /")
        slow.say("GET \(url.path) HTTP/1.1\r\n\r\n")
        #expect(try ask(url, "Range: bytes=0-3").status == 206, "answered meanwhile")
        let start = ContinuousClock.now
        #expect(silent.some() == nil)
        #expect(ContinuousClock.now - start < .seconds(5))
        try await Task.sleep(for: .seconds(1.5))                   // the "TV" is paused for longer than that
        let t0 = ContinuousClock.now
        #expect(try ask(url, "Range: bytes=0-3").status == 206, "and the others are answered all the while")
        #expect(ContinuousClock.now - t0 < .seconds(1))
        let got = slow.all()
        #expect(got.count > bytes.count && got.suffix(1000) == bytes.suffix(1000))
        let long = try Raw(url.port!)
        defer { long.close() }
        long.say("GET /" + String(repeating: "a", count: 20_000))
        #expect(long.some() == nil, "a head without an end")
    }

    /// Eight at once; silent ones make room for the TV, those that are being served don't.
    @Test func strangersDoNotKeepTheTVOut() async throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.mp4")
        try Data(repeating: 7, count: 12_000_000).write(to: file)
        let s = CastFileServer()
        defer { s.stop() }
        let url = try s.publish(file.path, name: "a.mp4", tv: "127.0.0.1")
        let silent = try (0..<12).map { _ in try Raw(url.port!) }
        #expect(try ask(url, "Range: bytes=0-3").status == 206)
        silent.forEach { $0.close() }
        let busy = try (0..<CastFileServer.maxConnections).map { _ in try Raw(url.port!) }
        defer { busy.forEach { $0.close() } }
        for b in busy { b.say("GET \(url.path) HTTP/1.1\r\n\r\n"); #expect(b.some(16) != nil) }
        let ninth = try Raw(url.port!)
        defer { ninth.close() }
        ninth.say("GET \(url.path) HTTP/1.1\r\n\r\n")
        #expect(ninth.some() == nil)
    }

    private static func memory() -> Int {
        var info = task_vm_info_data_t()
        var n = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<integer_t>.size)
        let ok = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(n)) { task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &n) }
        }
        return ok == KERN_SUCCESS ? Int(info.phys_footprint) : 0
    }

    /// Only pieces of the file are in memory, also for a TV that takes nothing. (The tests that run beside this one
    /// take memory too: hence a file far bigger than all of them. It takes no room on the disk.)
    @Test func aBigFileIsNotReadIntoMemory() async throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("big.mp4")
        #expect(FileManager.default.createFile(atPath: file.path, contents: nil))
        let h = try FileHandle(forWritingTo: file)
        try h.truncate(atOffset: 4_000_000_000)
        try h.close()
        let s = CastFileServer()
        defer { s.stop() }
        let url = try s.publish(file.path, name: "big.mp4", tv: "127.0.0.1")
        let r = try Raw(url.port!)
        defer { r.close() }
        let before = Self.memory()
        var got = 0, most = 0
        r.say("GET \(url.path) HTTP/1.1\r\n\r\n")
        for _ in 0..<10 { try await Task.sleep(for: .milliseconds(50)); most = max(most, Self.memory() - before) }
        while got < 300_000_000, let d = r.some(1 << 20) { got += d.count; most = max(most, Self.memory() - before) }
        #expect(got >= 300_000_000 && most < 1_000_000_000, "\(most)")
    }

    @Test func aFileCutWhileItPlaysEndsTheConnection() throws {
        let dir = try Self.folder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.mp4")
        try Data(repeating: 7, count: 30_000_000).write(to: file)
        let s = CastFileServer()
        defer { s.stop() }
        let url = try s.publish(file.path, name: "a.mp4", tv: "127.0.0.1")
        let r = try Raw(url.port!)
        defer { r.close() }
        r.say("GET \(url.path) HTTP/1.1\r\n\r\n")
        #expect(r.some(16) != nil)
        let h = try FileHandle(forWritingTo: file)
        try h.truncate(atOffset: 1000)
        try h.close()
        #expect(r.all().count < 30_000_000)
        try FileManager.default.removeItem(at: file)
        #expect(try ask(url).status == 404)
    }

    @Test func noProxyKeepsWhatWasThere() {
        let e = SystemQueueLauncher.environment(["NO_PROXY": "a.example", "PATH": "/bin"], direct: "192.0.2.5")
        #expect(e == ["NO_PROXY": "a.example,192.0.2.5", "no_proxy": "a.example,192.0.2.5", "PATH": "/bin"])
        #expect(SystemQueueLauncher.environment([:], direct: "192.0.2.5")["NO_PROXY"] == "192.0.2.5")
    }
}

/// The queue with the server: catt is a fake that is told lines, the TV a request from another address.
@MainActor @Suite struct MediaQueueFilesTests {
    final class Catt: QueueLaunching, @unchecked Sendable {
        final class Child: QueueProcess { func kill() {} }
        let runs = Locked<[(args: [String], direct: String?, line: @Sendable (String) -> Void, exit: @Sendable (Int32) -> Void)]>([])
        func launch(_ executable: String, _ args: [String], direct: String?, onLine: @escaping @Sendable (String) -> Void,
                    onExit: @escaping @Sendable (Int32) -> Void) throws -> QueueProcess {
            runs.mutate { $0.append((args, direct, onLine, onExit)) }
            return Child()
        }
    }

    private func until(_ ok: () -> Bool) async -> Bool {
        for _ in 0..<250 { if ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
        return false
    }

    private func queue(_ files: [String], wait: Duration = .seconds(30),
                       _ body: (MediaQueue, Catt, CastFileServer, [String]) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-queue-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let name = "fling-queue-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { try? FileManager.default.removeItem(at: dir); d.removePersistentDomain(forName: name) }
        let paths = files.map { dir.appendingPathComponent($0).path }
        for p in paths { try Data("x".utf8).write(to: URL(fileURLWithPath: p)) }
        let catt = Catt(), server = CastFileServer()
        let q = MediaQueue(launcher: catt, settings: PortSettings(defaults: d), files: server, fetchWait: wait)
        q.executable = "/fake/catt"
        q.device = { "127.0.0.1" }
        defer { q.stop() }
        try await body(q, catt, server, paths)
    }

    private func status(_ link: String) async -> Int? {
        let c = URLSessionConfiguration.ephemeral
        c.connectionProxyDictionary = [:]
        c.timeoutIntervalForRequest = 5
        return ((try? await URLSession(configuration: c).data(from: URL(string: link)!))?.1 as? HTTPURLResponse)?.statusCode
    }

    @Test func aFilePlaysOnceTheTVHasComeForIt() async throws {
        try await queue(["a.mp4", "b.mp4"]) { q, catt, server, paths in
            q.play(paths.map { MediaItem(src: $0, subtitles: "off") })
            #expect(await until { catt.runs.get().count == 1 })
            let run = catt.runs.get()[0]
            #expect(run.direct == "127.0.0.1")
            let link = try #require(run.args.last)
            #expect(await status(link) == 200)                     // yt-dlp's look, from this Mac
            run.line("Playing \"a\" on \"Demo\"...")
            try await Task.sleep(for: .milliseconds(150))
            #expect(q.phase == .loading)
            server.onServed?(URL(string: link)!.pathComponents[2], "192.0.2.7", "127.0.0.1")
            #expect(await until { q.phase == .playing })
            q.next()
            #expect(await until { catt.runs.get().count == 2 })
            server.onServed?(URL(string: link)!.pathComponents[2], "192.0.2.7", "127.0.0.1")       // still the one before
            catt.runs.get()[1].line("Playing \"b\" on \"Demo\"...")
            try await Task.sleep(for: .milliseconds(150))
            #expect(q.phase == .loading)
            let last = try #require(catt.runs.get()[1].args.last)
            q.stop()
            #expect(await status(last) == nil, "nobody listens any more")
        }
    }

    @Test func aTVThatNeverComesIsToldOnce() async throws {
        try await queue(["a.mp4"], wait: .milliseconds(200)) { q, catt, _, paths in
            var said: [String] = []
            q.error = { said.append($0) }
            q.play([MediaItem(src: paths[0], subtitles: "off")])
            #expect(await until { catt.runs.get().count == 1 })
            catt.runs.get()[0].line("Playing \"a\" on \"Demo\"...")
            #expect(await until { said == [MediaQueue.notFetched] })
            try await Task.sleep(for: .milliseconds(400))
            #expect(said.count == 1 && q.phase == .loading)
        }
    }

    @Test func anotherCastEndsTheLinks() async throws {
        try await queue(["a.jpg", "b.jpg"]) { q, catt, _, paths in
            q.play(paths.map { MediaItem(src: $0) })
            #expect(await until { catt.runs.get().count == 1 })
            let run = catt.runs.get()[0], link = try #require(run.args.last)
            run.exit(0)                                            // a picture: catt goes, the TV may ask again
            #expect(await until { q.phase == .showing })
            #expect(await status(link) == 200)
            q.beforeOtherCast()
            #expect(q.phase == .stopped)
            #expect(await status(link) == nil)
        }
    }

    @Test func aFileThatIsGoneIsSaid() async throws {
        try await queue([]) { q, catt, _, _ in
            var said: [String] = []
            q.error = { said.append($0) }
            q.play([MediaItem(src: "/nowhere/Film.mp4", subtitles: "off")])
            #expect(await until { said.count == 1 })
            #expect(catt.runs.get().isEmpty && q.phase == .idle)
        }
    }
}
