// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: an unknown browser extension gets nothing from the bridge until the person allows it.
import Foundation
import Network
import Testing
@testable import FlingKit

private let ours = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
private let other = "chrome-extension://ponmlkjihgfedcbaponmlkjihgfedcba"

@Suite struct ExtensionGateTests {
    private typealias Gate = ExtensionGate

    private func ask(_ g: inout Gate, _ method: String, _ path: String, _ origin: String?,
                     _ more: [String: String] = [:], listed: Set<String> = [], own: String? = nil) -> Gate.Verdict {
        var h = more
        h["origin"] = origin
        return g.decide(method: method, path: path, headers: h, listed: listed, own: { own })
    }
    private func ask(_ g: inout Gate, _ origin: String, listed: Set<String> = [], own: String? = nil) -> Gate.Verdict {
        ask(&g, "POST", "/v1/action", origin, listed: listed, own: own)
    }
    private func caller(_ o: String) throws -> Gate.Caller { try #require(Gate.Caller(origin: o)) }
    private let nameless = ["sec-fetch-site": "none", "sec-fetch-mode": "cors"]

    @Test func anUnknownExtensionIsRefusedAndAskedAboutOnce() throws {
        var g = Gate()
        #expect(ask(&g, ours) == .ask(try caller(ours), origin: ours))
        for method in ["GET", "POST", "PUT"] { #expect(ask(&g, method, "/v1/action", ours) == .refused(origin: ours)) }
        #expect(ask(&g, "GET", "/v1/ping", ours) == .refused(origin: ours))
        g.answer(try caller(ours), allow: true)
        #expect(ask(&g, ours) == .pass)
        #expect(g.kept.allowed == [ours])
    }

    @Test func noIsKeptAndForgottenOnlyWhenAsked() throws {
        var g = Gate()
        _ = ask(&g, ours)
        g.answer(try caller(ours), allow: false)
        #expect(ask(&g, ours) == .refused(origin: ours))
        var later = Gate(.init(allowed: g.kept.allowed, denied: g.kept.denied, named: g.kept.named))
        #expect(ask(&later, ours, own: "abcdefghijklmnopabcdefghijklmnop") == .refused(origin: ours), "a no is stronger than the folder")
        later.forget()
        #expect(ask(&later, ours) == .ask(try caller(ours), origin: ours))
    }

    @Test func anotherOneWaitsForTheFirstAnswer() throws {
        var g = Gate()
        _ = ask(&g, ours)
        #expect(ask(&g, other) == .refused(origin: other))
        g.answer(try caller(other), allow: true)              // nobody was asked about it
        #expect(g.kept.isEmpty)
        g.answer(try caller(ours), allow: true)
        #expect(!g.kept.named, "the other one came meanwhile")
        #expect(ask(&g, other) == .ask(try caller(other), origin: other))
    }

    @Test func readsWithoutANameNeedAnAllowedExtensionAndNoNewOne() throws {
        var g = Gate()
        for site in ["none", "same-origin"] {
            #expect(ask(&g, "GET", "/v1/ping", nil, ["sec-fetch-site": site]) == .hello)
            for p in ["/v1/status", "/v1/recent", "/v1/actions"] {
                #expect(ask(&g, "GET", p, nil, ["sec-fetch-site": site]) == .refused(origin: nil))
            }
        }
        _ = ask(&g, ours)
        g.answer(try caller(ours), allow: true)
        #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .pass)
        #expect(ask(&g, "GET", "/v1/ping", nil, nameless) == .hello)
        #expect(ask(&g, "POST", "/v1/action", nil, nameless) == .refused(origin: nil))
        _ = ask(&g, other)
        #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .refused(origin: nil))
        g.answer(try caller(other), allow: false)
        #expect(ask(&g, ours) == .pass)
        #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .refused(origin: nil), "the refused one is still there")
        #expect(ask(&g, "GET", "/v1/status", nil) == .pass, "a program of this Mac")
        // "null" and an empty name come from a browser too
        for o in ["null", ""] {
            #expect(ask(&g, "GET", "/v1/status", o) == .refused(origin: nil))
            #expect(ask(&g, "POST", "/v1/action", o) == .refused(origin: nil))
        }
    }

    /// The extension of 0.13.6 reads with GET, today's with POST: once that one has been here, a GET isn't ours.
    @Test func readsWithoutANameEndWhenTheNewerExtensionComes() throws {
        for (path, says) in [("/v1/status", false), ("/v1/recent", false), ("/v1/tab", true)] {
            var g = Gate(.init(allowed: [ours], named: true))
            for p in ["/v1/tab", "/v1/action"] { #expect(ask(&g, "POST", p, ours) == .pass) }        // the older one does these
            _ = ask(&g, "GET", "/v1/status", ours)
            _ = ask(&g, "OPTIONS", path, ours)
            _ = g.decide(method: "POST", path: path, headers: ["origin": other], saysPost: says)      // not let in: it closes nothing for good
            _ = g.decide(method: "POST", path: path, headers: [:], saysPost: says)                    // a program of this Mac
            _ = g.decide(method: "POST", path: path, headers: ["origin": "https://evil.example"], saysPost: says)
            #expect(!g.kept.posts)
            g = Gate(.init(allowed: [ours], named: true))
            #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .pass)
            #expect(g.decide(method: "POST", path: path, headers: ["origin": ours], saysPost: says) == .pass)
            var later = Gate(g.kept)
            for p in ["/v1/status", "/v1/recent", "/v1/actions"] {
                #expect(ask(&g, "GET", p, nil, nameless) == .refused(origin: nil))
                #expect(ask(&later, "GET", p, nil, nameless) == .refused(origin: nil), "after a restart too")
                #expect(ask(&later, "GET", p, nil, nameless, listed: ["abcdefghijklmnopabcdefghijklmnop"]) == .refused(origin: nil))
                #expect(ask(&later, "GET", p, nil) == .pass, "a program of this Mac")
            }
            #expect(ask(&later, "GET", "/v1/ping", nil, nameless) == .hello)
            #expect(ask(&later, "GET", "/v1/status", ours) == .pass)
            later.forget()
            #expect(!later.kept.posts)
        }
    }

    @Test func madeUpNamesBringAFewQuestionsOnly() throws {
        var g = Gate(.init(allowed: [ours], named: true))
        var asked = 0
        for i in 0..<50 {
            let o = "chrome-extension://madeup\(i)", c = try caller(o)
            #expect(g.isOver(c) == (i >= Gate.asks))
            if ask(&g, o) == .ask(c, origin: o) {
                asked += 1
                #expect(!g.isOver(c), "the question is on the screen")
                g.answer(c, allow: false)
                #expect(g.isOver(c))
            }
        }
        #expect(asked == Gate.asks && g.asking == nil)
        #expect(ask(&g, ours) == .pass)
        #expect(ask(&g, other, own: "ponmlkjihgfedcbaponmlkjihgfedcba") == .pass, "the one FlingPort put here itself")
        var later = Gate(g.kept)
        let new = "chrome-extension://new"
        #expect(ask(&g, new) == .refused(origin: new))
        #expect(ask(&later, new) == .ask(try caller(new), origin: new))
        g.forget()
        #expect(ask(&g, new) == .ask(try caller(new), origin: new))
        g.answer(try caller(new), allow: true)
        for i in 0..<5 {                                      // a yes is no reason to stop asking
            let o = "moz-extension://yes\(i)"
            #expect(ask(&g, o) == .ask(try caller(o), origin: o))
            g.answer(try caller(o), allow: true)
        }
    }

    @Test func aRefusedOneComingBackClosesTheNamelessReads() throws {
        var g = Gate(.init(allowed: [ours], denied: [other], named: true))
        #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .pass)
        _ = ask(&g, other)
        #expect(ask(&g, "GET", "/v1/status", nil, nameless) == .refused(origin: nil))
    }

    @Test func webPagesAndTheirPicturesAreNotAskedAbout() {
        var g = Gate(.init(allowed: [ours], named: true))
        #expect(ask(&g, "https://evil.example") == .pass)     // BridgeHTTP.route refuses it
        for mode in ["no-cors", "navigate"] {
            #expect(ask(&g, "GET", "/v1/status", nil, ["sec-fetch-site": "cross-site", "sec-fetch-mode": mode]) == .page)
        }
        #expect(g.asking == nil)
        #expect(g.kept.named)
    }

    @Test func safarisExtensionIsNotTakenForAPicture() throws {
        let safari = ["sec-fetch-site": "cross-site", "sec-fetch-mode": "no-cors", "sec-fetch-dest": "empty"]
        let name = "safari-web-extension://0a1b2c3d-1111-2222-3333-444455556666"
        var g = Gate()
        #expect(ask(&g, "GET", "/v1/ping", nil, safari) == .hello)
        #expect(ask(&g, "GET", "/v1/status", nil, safari) == .refused(origin: nil))
        #expect(ask(&g, "POST", "/v1/status", nil, safari) == .refused(origin: nil))
        #expect(ask(&g, "POST", "/v1/status", name, safari) == .ask(try caller(name), origin: name))
        for (mode, dest) in [("no-cors", "image"), ("no-cors", "script"), ("navigate", "document"), ("navigate", "iframe"), ("navigate", "empty")] {
            for p in ["/v1/ping", "/v1/status"] {
                #expect(ask(&g, "GET", p, nil, ["sec-fetch-site": "cross-site", "sec-fetch-mode": mode, "sec-fetch-dest": dest]) == .page)
            }
        }
    }

    @Test func aPreflightChangesNothing() {
        var g = Gate(.init(allowed: [ours], named: true))
        #expect(ask(&g, "OPTIONS", "/v1/action", other) == .pass)
        #expect(g.asking == nil && g.kept.named)
    }

    @Test func hostileNamesAreRefusedWithoutAQuestion() throws {
        var g = Gate()
        for bad in ["", "a/b", "a b", "a\nSet-Cookie: x", "a\r", "a\u{202E}b", "é", "%00", "a\u{0}", "a:1", String(repeating: "a", count: 65)] {
            #expect(ask(&g, "chrome-extension://" + bad) == .refused(origin: nil))
        }
        #expect(g.asking == nil)
        let long = try caller("moz-extension://" + String(repeating: "A", count: 64))
        #expect(long.shownID.count == 41)
        #expect(long.key == "moz-extension://" + String(repeating: "a", count: 64))
        #expect(try caller("safari-web-extension://0A-1").browser == .safari)
    }

    @Test func ownFolderIsKnownByItsID() throws {
        // echo -n /Users/demo/ext | shasum -a 256
        #expect(Gate.unpackedID(path: "/Users/demo/ext") == "bebchgaaimcjebffdmkjknemmninhomj")
        var g = Gate()
        let id = "abcdefghijklmnopabcdefghijklmnop"
        #expect(ask(&g, ours, own: id) == .pass)
        #expect(g.kept == .init(allowed: [ours], named: true))
        // only a Chrome ID says which folder it is
        #expect(ask(&g, "moz-extension://" + id, own: id) == .ask(try caller("moz-extension://" + id), origin: "moz-extension://" + id))
    }

    @Test func noFolderNoOwnID() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("ext-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: dir) }
        #expect(Gate.unpackedID(folder: dir) == nil)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        #expect(Gate.unpackedID(folder: dir) == nil)
        try Data("{}".utf8).write(to: dir.appendingPathComponent("manifest.json"))
        #expect(Gate.unpackedID(folder: dir)?.count == 32)
    }

    @Test func listedIDsAreTheOnlyOnesAndNobodyIsAsked() {
        var g = Gate(.init(allowed: [other], named: true))
        let list: Set = ["abcdefghijklmnopabcdefghijklmnop"]
        #expect(ask(&g, "GET", "/v1/status", nil, nameless, listed: list) == .refused(origin: nil))
        #expect(ask(&g, other, listed: list) == .refused(origin: nil))
        #expect(ask(&g, ours, listed: list) == .pass)
        #expect(ask(&g, "GET", "/v1/status", nil, nameless, listed: list) == .pass)
        #expect(ask(&g, other, listed: list) == .refused(origin: nil))
        #expect(ask(&g, "GET", "/v1/status", nil, nameless, listed: list) == .refused(origin: nil))
        #expect(g.asking == nil)
    }

    @Test func theListsStayShortAndClean() throws {
        var g = Gate()
        for i in 0..<100 {
            g = Gate(g.kept)                                  // another start: only a few questions in one
            let o = "moz-extension://id\(i)"
            _ = ask(&g, o)
            g.answer(try caller(o), allow: i % 2 == 0)
        }
        #expect(g.kept.allowed.count == Gate.Kept.most && g.kept.denied.count == Gate.Kept.most)
        #expect(g.kept.allowed.last == "moz-extension://id98")
        let k = Gate.Kept(allowed: ["junk", "https://a.example", ours, other], denied: [other.uppercased(), other], named: true)
        #expect(k.allowed == [ours] && k.denied == [other])
        #expect(!Gate.Kept(allowed: ["junk"], named: true).named)
    }
}

/// The same through a real bridge on 127.0.0.1 (never the installed app's 47613…47622).
@Suite(.serialized) struct ExtensionBridgeTests {
    private final class Log<T: Sendable>: @unchecked Sendable {
        private let lock = NSLock()
        private var items: [T] = []
        func add(_ t: T) { lock.lock(); items.append(t); lock.unlock() }
        var all: [T] { lock.lock(); defer { lock.unlock() }; return items }
    }
    private struct Setup {
        let bridge: BrowserBridge, door: ExtensionDoor
        let calls = Log<String>(), asked = Log<ExtensionGate.Caller>(), saved = Log<ExtensionGate.Kept>()

        init(_ kept: ExtensionGate.Kept = .init(),
             isBrowser: @escaping @Sendable (UInt16, UInt16) -> Bool = { BrowserCaller.isBrowser(port: $0, mine: $1) }) async throws {
            let (calls, asked, saved) = (calls, asked, saved)
            door = ExtensionDoor(kept: kept, save: { saved.add($0) }, ask: { asked.add($0) }, whereToChange: { "Settings → Ask" },
                                 question: { "Let it in?" },
                                 isBrowser: isBrowser)
            bridge = BrowserBridge(port: 47_720, door: door) { path, _ in calls.add(path); return ["ok": true, "secret": "film"] }
            let why = await bridge.start()
            try #require(why == nil)
        }

        /// The bytes as a browser would send them: URLSession has its own mind about some headers.
        func send(_ method: String, _ path: String, _ headers: [String: String] = [:], body json: String = "{}") async throws -> String {
            var h = headers
            var body = ""
            if method == "POST" { body = json; h["X-Fling"] = "1"; h["Content-Length"] = "\(json.utf8.count)" }
            let raw = "\(method) \(path) HTTP/1.1\r\nHost: 127.0.0.1:\(bridge.port)\r\n"
                + h.map { "\($0): \($1)\r\n" }.joined() + "\r\n" + body
            let c = NWConnection(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: bridge.port)!, using: .tcp)
            defer { c.cancel() }
            c.start(queue: .global())
            return try await withCheckedThrowingContinuation { cont in
                c.send(content: Data(raw.utf8), completion: .contentProcessed { _ in })
                func more(_ got: Data) {
                    c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { d, _, done, err in
                        let all = got + (d ?? Data())
                        if done || err != nil { cont.resume(returning: String(decoding: all, as: UTF8.self)) } else { more(all) }
                    }
                }
                more(Data())
            }
        }
    }

    private func refused(_ r: String, _ origin: String?) -> Bool {
        r.hasPrefix("HTTP/1.1 403 ") && r.contains("\"code\":\"not_allowed\"") && r.contains("\"ok\":false") && !r.contains("film")
            && (origin.map { r.contains("Access-Control-Allow-Origin: \($0)\r\n") } ?? !r.contains("Access-Control"))
    }

    /// /v1/status without a name: 200 for the older extension's sake, and nothing in it but how to be let in.
    private func stranger(_ r: String, _ why: String) throws -> Bool {
        let body = try #require(r.range(of: "\r\n\r\n")).upperBound
        let o = try #require(try JSONSerialization.jsonObject(with: Data(r[body...].utf8)) as? [String: Any])
        return r.hasPrefix("HTTP/1.1 200 ") && !r.contains("Access-Control") && o["code"] as? String == "not_allowed" && o["error"] as? String == why
            && o["device"] is NSNull && (o["devices"] as? [Any])?.isEmpty == true
            && Set(o.keys) == ["ok", "app", "os", "version", "code", "error", "device", "devices", "scanning"]
    }

    @Test func anUnknownExtensionReachesNothingAndIsAskedAboutOnce() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        for _ in 0..<5 {
            for (m, p) in [("GET", "/v1/ping"), ("GET", "/v1/status"), ("GET", "/v1/actions"), ("POST", "/v1/action"),
                           ("POST", "/v1/tab"), ("POST", "/v1/status")] {
                #expect(refused(try await s.send(m, p, ["Origin": ours]), ours))
            }
        }
        #expect(s.calls.all.isEmpty)
        #expect(s.asked.all.map(\.key) == [ours])

        s.door.answer(try #require(s.asked.all.first), allow: true)
        for (m, p) in [("GET", "/v1/status"), ("POST", "/v1/status"), ("POST", "/v1/action")] {
            #expect(try await s.send(m, p, ["Origin": ours]).contains("film"))
        }
        #expect(try await s.send("POST", "/v1/recent", ["Origin": ours]).hasPrefix("HTTP/1.1 404 "))
        #expect(s.calls.all == ["/v1/status", "/v1/status", "/v1/action"])
        #expect(s.asked.all.count == 1)
    }

    @Test func manyAtOnceAreOneQuestion() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        try await withThrowingTaskGroup(of: Bool.self) { g in
            for i in 0..<30 {
                let who = i % 2 == 0 ? ours : other
                g.addTask { refused(try await s.send("POST", "/v1/action", ["Origin": who]), who) }
            }
            for try await no in g { #expect(no) }
        }
        #expect(s.asked.all.count == 1)
        #expect(s.calls.all.isEmpty)
    }

    @Test func aNoOutlivesARestart() async throws {
        let first = try await Setup()
        _ = try await first.send("POST", "/v1/tab", ["Origin": ours])
        first.door.answer(try #require(first.asked.all.first), allow: false)
        first.bridge.stop()
        let s = try await Setup(try #require(first.saved.all.last))
        defer { s.bridge.stop() }
        #expect(refused(try await s.send("POST", "/v1/tab", ["Origin": ours]), ours))
        #expect(s.asked.all.isEmpty && s.calls.all.isEmpty)
        s.door.forget()
        _ = try await s.send("POST", "/v1/tab", ["Origin": ours])
        #expect(s.asked.all.count == 1)
    }

    /// The extension says "press Allow on the screen" unless it reads "answered": true.
    @Test func afterANoTheExtensionIsToldWhereToChangeIt() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        let open = try await s.send("POST", "/v1/status", ["Origin": ours])
        #expect(refused(open, ours) && !open.contains("answered"), "the question is on the screen")
        s.door.answer(try #require(s.asked.all.first), allow: false)
        let no = try await s.send("POST", "/v1/status", ["Origin": ours])
        #expect(refused(no, ours) && no.contains("\"answered\":true") && no.contains("Settings → Ask"), "\(no)")
        s.door.forget()
        #expect(!(try await s.send("POST", "/v1/status", ["Origin": ours])).contains("answered"))
    }

    @Test func whenNobodyAsksAnyMoreTheExtensionIsToldSo() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        for i in 0..<ExtensionGate.asks {
            #expect(!(try await s.send("POST", "/v1/status", ["Origin": "chrome-extension://x\(i)"])).contains("answered"))
            s.door.answer(try #require(s.asked.all.last), allow: false)
        }
        let r = try await s.send("POST", "/v1/status", ["Origin": ours])
        #expect(refused(r, ours) && r.contains("\"answered\":true") && r.contains("Settings → Ask"), "\(r)")
        #expect(s.asked.all.count == ExtensionGate.asks && s.calls.all.isEmpty)
        s.door.forget()
        #expect(!(try await s.send("POST", "/v1/status", ["Origin": ours])).contains("answered"))
        #expect(s.asked.all.count == ExtensionGate.asks + 1)
    }

    /// Extension 1.0 as it is: its first tab says how it reads; the older one's doesn't.
    @Test func theNewerExtensionEndsReadsWithoutAName() async throws {
        let web = ["Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors"], name = ["Origin": ours]
        let s = try await Setup(.init(allowed: [ours], named: true))
        defer { s.bridge.stop() }
        for body in ["{}", #"{"reads":"get"}"#, #"{"reads":["post"]}"#, "[1]", "junk"] {
            _ = try await s.send("POST", "/v1/tab", name, body: body)
        }
        _ = try await s.send("POST", "/v1/tab", ["Origin": other], body: #"{"reads":"post"}"#)
        #expect(!s.door.kept.posts)
        let t = try await Setup(.init(allowed: [ours], named: true))
        defer { t.bridge.stop() }
        #expect(try await t.send("GET", "/v1/status", web).contains("film"))
        #expect(try await t.send("POST", "/v1/tab", name, body: #"{"url":"https://a.example","reads":"post"}"#).contains("film"))
        #expect(try stranger(try await t.send("GET", "/v1/status", web), "Settings → Ask"))
        #expect(refused(try await t.send("GET", "/v1/actions", web), nil))
        #expect(try await t.send("POST", "/v1/status", name).contains("film"))
        #expect(try await t.send("GET", "/v1/status").contains("film"), "a program of this Mac")
        #expect(try #require(t.saved.all.last).posts, "kept for the next start")
    }

    @Test func aBrowserWithoutANameLearnsOnlyThatFlingPortIsHere() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        let web = ["Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors"]
        let ping = try await s.send("GET", "/v1/ping", web)
        #expect(ping.hasPrefix("HTTP/1.1 200 ") && ping.hasSuffix("\r\n\r\n{\"app\":\"fling\",\"ok\":true}"))
        #expect(try stranger(try await s.send("GET", "/v1/status", web), "Let it in?"))
        for (m, p) in [("GET", "/v1/actions"), ("GET", "/v1/recent"), ("POST", "/v1/status"), ("POST", "/v1/action")] {
            #expect(refused(try await s.send(m, p, web), nil))
        }
        #expect(refused(try await s.send("GET", "/v1/status", web.merging(["Origin": "null"]) { a, _ in a }), nil))
        #expect(s.calls.all.isEmpty && s.asked.all.isEmpty)
        _ = try await s.send("POST", "/v1/tab", ["Origin": ours])
        s.door.answer(try #require(s.asked.all.first), allow: true)
        #expect(try await s.send("GET", "/v1/status", web).contains("film"))
        _ = try await s.send("POST", "/v1/tab", ["Origin": other])
        #expect(try stranger(try await s.send("GET", "/v1/status", web), "Let it in?"), "the question about the other one")
        s.door.answer(try #require(s.asked.all.last), allow: false)
        #expect(try stranger(try await s.send("GET", "/v1/status", web), "Settings → Ask"))
    }

    @Test func programsOfThisMacWorkAndWebPagesDoNot() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        #expect(try await s.send("GET", "/v1/status").contains("film"))
        #expect(try await s.send("POST", "/v1/action").contains("film"))
        let before = s.calls.all.count
        for (m, p) in [("GET", "/v1/status"), ("POST", "/v1/action"), ("OPTIONS", "/v1/action")] {
            let r = try await s.send(m, p, ["Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"])
            #expect(r.hasPrefix("HTTP/1.1 403 ") && !r.contains("Access-Control"))
        }
        let picture = try await s.send("GET", "/v1/ping", ["Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"])
        #expect(picture.hasPrefix("HTTP/1.1 403 "))
        #expect(s.calls.all.count == before && s.asked.all.isEmpty)
    }

    @Test func aPreflightLetsTheRefusalBeReadAndRunsNothing() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        let r = try await s.send("OPTIONS", "/v1/action", ["Origin": ours, "Access-Control-Request-Method": "POST"])
        #expect(r.hasPrefix("HTTP/1.1 204 ") && r.contains("Access-Control-Allow-Origin: \(ours)\r\n"))
        #expect(s.calls.all.isEmpty && s.asked.all.isEmpty)
        #expect(refused(try await s.send("POST", "/v1/action", ["Origin": ours]), ours))
    }

    @Test func hostileHeadersAreNotEchoed() async throws {
        let s = try await Setup()
        defer { s.bridge.stop() }
        for bad in ["a\nX-Evil: 1", "a\u{0}b", "a/../b", "\u{202E}abc", String(repeating: "a", count: 5000), ""] {
            for m in ["GET", "POST", "OPTIONS"] {
                let r = try await s.send(m, "/v1/status", ["Origin": "chrome-extension://" + bad])
                #expect(r.hasPrefix("HTTP/1.1 403 ") && !r.contains("Access-Control") && !r.contains("Evil"))
            }
        }
        #expect(s.calls.all.isEmpty && s.asked.all.isEmpty)
    }

    /// An extension can take Origin and every Sec-Fetch-* off its requests (declarativeNetRequest):
    /// the system still knows that a browser sent them.
    @Test func aBrowserWithoutAnyHeadersIsKnownByItsProcess() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-browser-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        /// nc inside "<name>.app", its own bundle in there too, as a browser's network process.
        func put(_ name: String, schemes: [String]) throws -> URL {
            let app = dir.appendingPathComponent("\(name).app")
            let inner = app.appendingPathComponent("Contents/Frameworks/Net.app")
            let exe = inner.appendingPathComponent("Contents/MacOS/Net")
            try FileManager.default.createDirectory(at: exe.deletingLastPathComponent(), withIntermediateDirectories: true)
            try FileManager.default.copyItem(atPath: "/usr/bin/nc", toPath: exe.path)
            for (bundle, more) in [(app, ["CFBundleURLTypes": [["CFBundleURLSchemes": schemes]]] as [String: Any]),
                                   (inner, ["CFBundleExecutable": "Net", "CFBundlePackageType": "APPL"])] {
                let info = more.merging(["CFBundleIdentifier": "app.fling.test"]) { a, _ in a }
                try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0)
                    .write(to: bundle.appendingPathComponent("Contents/Info.plist"))
            }
            let sign = try Process.run(URL(fileURLWithPath: "/usr/bin/codesign"), arguments: ["--force", "-s", "-", inner.path])
            sign.waitUntilExit()
            try #require(sign.terminationStatus == 0)
            return exe
        }
        let s = try await Setup(.init(allowed: [ours]))
        defer { s.bridge.stop() }
        func post(_ exe: URL) async throws -> String {
            let p = Process(), input = Pipe(), output = Pipe()
            p.executableURL = exe
            p.arguments = ["127.0.0.1", "\(s.bridge.port)"]
            p.standardInput = input; p.standardOutput = output
            try p.run()
            _ = fcntl(input.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1)
            try input.fileHandleForWriting.write(contentsOf: Data(("POST /v1/action HTTP/1.1\r\nHost: 127.0.0.1:\(s.bridge.port)\r\n"
                + "X-Fling: 1\r\nContent-Length: 2\r\n\r\n{}").utf8))
            let stop = Task { try await Task.sleep(for: .seconds(8)); p.terminate() }
            defer { stop.cancel(); if p.isRunning { p.terminate() } }
            return await withCheckedContinuation { c in
                DispatchQueue.global().async {
                    c.resume(returning: String(decoding: output.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self))
                }
            }
        }
        let browser = try await post(put("Renamed Beta", schemes: ["HTTP", "https"]))
        #expect(refused(browser, nil), "\(browser)")
        #expect(s.calls.all.isEmpty)
        #expect(try await post(put("Tool", schemes: ["tool"])).contains("film"))
        #expect(try await post(URL(fileURLWithPath: "/usr/bin/nc")).contains("film"))
    }

    /// Whatever it takes off or makes up, short of an allowed extension's own name.
    @Test func headersTakenOffOrMadeUpGainNothing() async throws {
        let looked = Log<UInt16>()
        let s = try await Setup(.init(allowed: [ours]), isBrowser: { from, _ in looked.add(from); return true })
        defer { s.bridge.stop() }
        for h in [[:], ["User-Agent": "curl/8.0"]] {
            for (m, p) in [("POST", "/v1/action"), ("POST", "/v1/tab"), ("POST", "/v1/status"), ("GET", "/v1/status"), ("GET", "/v1/actions")] {
                #expect(refused(try await s.send(m, p, h), nil))
            }
            #expect(try await s.send("GET", "/v1/ping", h).hasSuffix("{\"app\":\"fling\",\"ok\":true}"))
            #expect(try await s.send("OPTIONS", "/v1/action", h).hasPrefix("HTTP/1.1 403 "))
        }
        #expect(looked.all.count == 14 && !looked.all.contains(0))
        for h in [["sec-fetch-site": "none"], ["SEC-FETCH-DEST": "empty"], ["Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors"],
                  ["Origin": "null"], ["oRiGiN": ""]] {
            #expect(refused(try await s.send("POST", "/v1/action", h), nil))
            let r = try await s.send("GET", "/v1/status?a=1", h)
            if h.keys.contains(where: { $0.lowercased() == "origin" }) { #expect(refused(r, nil)) } else { #expect(try stranger(r, "Settings → Ask")) }
        }
        _ = try await s.send("POST", "/v1/action", ["Origin": ours])
        #expect(looked.all.count == 14, "a request that names itself isn't looked up")
        #expect(s.calls.all == ["/v1/action"])
    }

    @Test func aBrowserIsKnownByTheBundlesAroundIt() throws {
        let sys = "/System/Library/Frameworks/WebKit.framework/Versions/A/XPCServices/com.apple.WebKit.Networking.xpc"
        #expect(BrowserCaller.isBrowser(program: sys + "/Contents/MacOS/com.apple.WebKit.Networking"))
        #expect(BrowserCaller.isBrowser(program: "/nowhere/X.app/Contents/Frameworks/X Helper.app/Contents/MacOS/X Helper"))
        #expect(BrowserCaller.isBrowser(program: "/nowhere/Gone.app/Contents/MacOS/Gone"))
        for p in ["/usr/bin/curl", "/usr/bin/python3", "/System/Applications/Shortcuts.app/Contents/MacOS/Shortcuts"] {
            #expect(!BrowserCaller.isBrowser(program: p))
        }
        #expect(BrowserCaller.isBrowser(port: 1, mine: 47_720), "nobody holds it: not a program")
    }

    /// Chromium inside an app that opens no links (Electron…): its network process, not its Node ones.
    @Test func chromiumInsideAnotherAppIsKnownByItsHelper() throws {
        let app = FileManager.default.temporaryDirectory.appendingPathComponent("fling-electron-\(UUID().uuidString).app")
        defer { try? FileManager.default.removeItem(at: app) }
        func helper(_ name: String) throws -> String {
            let inner = app.appendingPathComponent("Contents/Frameworks/\(name).app")
            for b in [app, inner] {
                try FileManager.default.createDirectory(at: b.appendingPathComponent("Contents"), withIntermediateDirectories: true)
                try PropertyListSerialization.data(fromPropertyList: ["CFBundleIdentifier": "app.fling.test"], format: .xml, options: 0)
                    .write(to: b.appendingPathComponent("Contents/Info.plist"))
            }
            return inner.appendingPathComponent("Contents/MacOS/\(name)").path
        }
        #expect(BrowserCaller.isBrowser(program: try helper("X Helper")))
        #expect(BrowserCaller.isBrowser(program: try helper("X Helper (Aperitif)")))    // Chrome 159
        #expect(!BrowserCaller.isBrowser(program: try helper("X Helper (Plugin)")))
        #expect(!BrowserCaller.isBrowser(program: app.path + "/Contents/MacOS/X"))
    }
}

/// By hand, against a real browser: a bridge that only writes down what it would do.
///   FLING_BRIDGE_PORT=47730 swift test --skip-build --filter ExtensionLiveBridge
/// FLING_BRIDGE_ANSWER=allow or deny answers the question; without it nobody does.
/// FLING_BRIDGE_SECONDS: 40.
@Suite struct ExtensionLiveBridge {
    private static let env = ProcessInfo.processInfo.environment

    @Test(.enabled(if: env["FLING_BRIDGE_PORT"] != nil)) func waitsForABrowser() async throws {
        let port = try #require(Self.env["FLING_BRIDGE_PORT"].flatMap { UInt16($0) })
        try #require(port >= 1024 && !(47613...47622).contains(port), "the installed app's ports")
        @Sendable func say(_ s: String) { FileHandle.standardError.write(Data("BRIDGE \(s)\n".utf8)) }
        let asked = AsyncStream<ExtensionGate.Caller>.makeStream()
        let door = ExtensionDoor(save: { say("kept: allowed \($0.allowed) denied \($0.denied) named \($0.named)") },
                                 ask: { say("QUESTION \($0.key)"); asked.continuation.yield($0) },
                                 isBrowser: { from, to in
            let owners = WidgetCaller.processes().filter { WidgetCaller.holds($0, local: from, remote: to) }
            let yes = BrowserCaller.isBrowser(port: from, mine: to)
            say("no headers, owner \(owners.map { WidgetCaller.path($0) ?? "?" }) -> \(yes ? "browser" : "program")")
            return yes
        })
        door.onDecision = { r, out in
            let h = r.headers.filter { $0.key == "origin" || $0.key == "x-fling" || $0.key.hasPrefix("sec-fetch-") }
            let what: String
            switch out {
            case .reply(let code, let json, _): what = "\(code) \(json?["code"] ?? json?["error"] ?? "")"
            case .preflight: what = "204 preflight"
            case .hello: what = "200 only ok/app"
            case .stranger: what = "200 not_allowed"
            case .dispatch: what = "LET IN"
            }
            say("\(r.method) \(r.path) \(h.sorted { $0.key < $1.key }.map { "\($0.key)=\($0.value)" }) -> \(what)")
        }
        // the ping of a FlingPort, so that its own extension goes on; nothing is run
        let bridge = BrowserBridge(port: port, fixed: true, door: door) { path, body in
            say("handler \(path) \(body["action"] ?? "")")
            return ["ok": true, "app": "fling", "test": true]
        }
        let why = await bridge.start()
        try #require(why == nil, "\(why ?? "")")
        defer { bridge.stop() }
        let answers = Task {
            for await c in asked.stream {
                guard let a = Self.env["FLING_BRIDGE_ANSWER"], ["allow", "deny"].contains(a) else { continue }
                try? await Task.sleep(for: .seconds(1))
                door.answer(c, allow: a == "allow")
            }
        }
        defer { answers.cancel() }
        say("listening on 127.0.0.1:\(port)")
        try await Task.sleep(for: .seconds(Self.env["FLING_BRIDGE_SECONDS"].flatMap { Double($0) } ?? 40))
        say("done")
    }
}
