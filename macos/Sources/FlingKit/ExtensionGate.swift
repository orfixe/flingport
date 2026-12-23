// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CryptoKit
import Foundation

/// Port (as desktop/fling_extgate.py): which browser extension may use the bridge. Any installed
/// extension with access to all sites can reach 127.0.0.1, so an unknown one is refused until the
/// person says yes, once.
///
/// What a browser sends (measured in Edge and Firefox): a POST from an extension always has its
/// Origin; a GET has none, only Sec-Fetch-Site. So a read without a name is answered only while an
/// extension is allowed and no refused one has come since, and only until FlingPort's newer extension, which
/// reads with POST, has been here. No Origin and no Sec-Fetch-*: a program
/// of this Mac, as before, unless a browser holds the connection (BrowserCaller): an extension can
/// take these headers off.
public struct ExtensionGate: Equatable, Sendable {
    /// Questions not answered with "Allow" until the next start: names are easily made up.
    public static let asks = 3
    /// An extension by its Origin, in a safe form: anything else in the header isn't one.
    public struct Caller: Equatable, Sendable {
        public enum Browser: Sendable { case chromium, firefox, safari }
        public let browser: Browser
        public let id: String
        /// What is remembered: scheme and id in lower case.
        public let key: String

        public init?(origin: String) {
            let schemes: [(String, Browser)] = [("chrome-extension://", .chromium), ("extension://", .chromium),
                                                ("moz-extension://", .firefox), ("safari-web-extension://", .safari)]
            guard let (scheme, kind) = schemes.first(where: { origin.hasPrefix($0.0) }) else { return nil }
            let name = origin.dropFirst(scheme.count)
            guard (1...64).contains(name.utf8.count), name.utf8.allSatisfy({
                (48...57).contains($0) || (65...90).contains($0) || (97...122).contains($0) || $0 == 45 || $0 == 46 || $0 == 95
            }) else { return nil }
            browser = kind
            id = name.lowercased()
            key = scheme + id
        }

        /// For the question.
        public var shownID: String { id.count > 40 ? id.prefix(40) + "…" : id }
    }

    /// What survives a restart.
    public struct Kept: Equatable, Sendable {
        public static let most = 32
        public internal(set) var allowed: [String]
        public internal(set) var denied: [String]
        /// An extension was allowed and no other has come since: reads without a name are answered.
        public internal(set) var named: Bool
        /// An allowed extension has read with POST: nobody of ours needs a read without a name any more.
        public internal(set) var posts: Bool

        public init(allowed: [String] = [], denied: [String] = [], named: Bool = false, posts: Bool = false) {
            func clean(_ l: [String]) -> [String] { Array(l.compactMap { Caller(origin: $0)?.key }.suffix(Self.most)) }
            let no = clean(denied)
            self.denied = no
            self.allowed = clean(allowed).filter { !no.contains($0) }
            self.named = named && !self.allowed.isEmpty
            self.posts = posts
        }

        public var isEmpty: Bool { allowed.isEmpty && denied.isEmpty }

        mutating func put(_ key: String, allow: Bool) {
            allowed.removeAll { $0 == key }
            denied.removeAll { $0 == key }
            if allow { allowed = (allowed + [key]).suffix(Self.most) } else { denied = (denied + [key]).suffix(Self.most) }
        }
    }

    public enum Verdict: Equatable, Sendable {
        /// On to BridgeHTTP.route, which refuses web pages itself.
        case pass
        /// /v1/ping without a name: only that FlingPort is here.
        case hello
        /// An <img>, a frame or a link of a web page.
        case page
        /// 403 not_allowed; the origin lets the extension read why.
        case refused(origin: String?)
        /// The same, and the person is asked now.
        case ask(Caller, origin: String)
    }

    public private(set) var kept: Kept
    /// The one the person is being asked about. Others are refused meanwhile and asked about
    /// when they come again: never two windows, never a queue of them.
    public private(set) var asking: Caller?
    private var othersCame = false
    private var turnedDown = 0

    public init(_ kept: Kept = Kept()) { self.kept = kept }

    /// `listed`: `bridge_extension_ids`, the only ones accepted when set (nobody is asked).
    /// `own`: the ID of the extension folder FlingPort put on this Mac (unpackedID).
    /// `fromBrowser`: a request without these headers came from a browser all the same.
    /// `saysPost`: this /v1/tab says that its sender reads with POST.
    public mutating func decide(method: String, path: String, headers: [String: String],
                                listed: Set<String> = [], fromBrowser: Bool = false, saysPost: Bool = false,
                                own: () -> String? = { nil }) -> Verdict {
        let v = verdict(method, path, headers, listed, fromBrowser, own)
        if v == .pass, method == "POST", ["/v1/status", "/v1/recent"].contains(path) || path == "/v1/tab" && saysPost,
           headers["origin"].flatMap({ Caller(origin: $0) }) != nil { kept.posts = true }
        return v
    }

    private mutating func verdict(_ method: String, _ path: String, _ headers: [String: String], _ listed: Set<String>,
                                  _ fromBrowser: Bool, _ own: () -> String?) -> Verdict {
        let origin = headers["origin"]
        guard let origin, !origin.isEmpty, origin != "null" else {
            return fromBrowser || !Self.saysNothing(headers) ? unnamed(method, path, headers, listed) : .pass
        }
        guard BridgeHTTP.extensionSchemes.contains(where: origin.hasPrefix) else { return .pass }   // a web page
        guard let c = Caller(origin: origin) else { return .refused(origin: nil) }
        // a preflight runs nothing; the request after it gets the answer the extension can read
        if method == "OPTIONS" { return .pass }
        if !listed.isEmpty {
            guard listed.contains(c.id) else { kept.named = false; return .refused(origin: nil) }
            if !kept.allowed.contains(c.key) { admit(c) }
            return .pass
        }
        if kept.allowed.contains(c.key) { return .pass }
        if !kept.denied.contains(c.key) {
            if c.browser == .chromium, let own = own(), own == c.id { admit(c); return .pass }
            kept.named = false
            if asking == nil, turnedDown < Self.asks {
                asking = c
                othersCame = false
                return .ask(c, origin: origin)
            }
        }
        if asking != c { othersCame = true }
        kept.named = false
        return .refused(origin: origin)
    }

    /// As a program of this Mac asks: nothing in the headers is a browser's.
    static func saysNothing(_ headers: [String: String]) -> Bool {
        headers["origin"] == nil && !headers.keys.contains { $0.hasPrefix("sec-fetch-") }
    }

    private func unnamed(_ method: String, _ path: String, _ headers: [String: String], _ listed: Set<String>) -> Verdict {
        // Safari sends its extensions' GET as "no-cors" with no destination (measured in WebKit, macOS 27). A page's
        // fetch can look the same, but can't read the answer, and a GET changes nothing
        let mode = headers["sec-fetch-mode"]
        if ["cross-site", "same-site"].contains(headers["sec-fetch-site"]), ["no-cors", "navigate"].contains(mode),
           mode == "navigate" || headers["sec-fetch-dest"] != "empty" { return .page }
        switch (method, path) {
        case ("GET", "/v1/ping"): return .hello
        case ("GET", "/v1/status"), ("GET", "/v1/recent"), ("GET", "/v1/actions"):
            let known = kept.allowed.contains { k in listed.isEmpty || Caller(origin: k).map { listed.contains($0.id) } == true }
            return kept.named && known && !kept.posts ? .pass : .refused(origin: nil)
        case ("POST", _): return .refused(origin: nil)      // an extension's POST has its name
        default: return .pass                               // 403, 404, 405 of BridgeHTTP.route
        }
    }

    private mutating func admit(_ c: Caller) {
        kept.put(c.key, allow: true)
        kept.named = asking == nil
    }

    public mutating func answer(_ c: Caller, allow: Bool) {
        guard asking == c else { return }
        asking = nil
        kept.put(c.key, allow: allow)
        kept.named = allow && !othersCame
        if !allow { turnedDown += 1 }
    }

    /// No question about this refused one is on the screen, and none will come.
    func isOver(_ c: Caller) -> Bool { kept.denied.contains(c.key) || asking == nil && turnedDown >= Self.asks }

    /// Settings → "Ask about extensions again".
    public mutating func forget() { kept = Kept(); turnedDown = 0 }

    /// The ID Chrome, Edge… give an extension loaded from a folder: SHA-256 of its path, the first
    /// 32 hex digits written with a–p.
    public static func unpackedID(path: String) -> String {
        let hash = SHA256.hash(data: Data(path.utf8)).prefix(16)
        return String(decoding: hash.flatMap { [97 + $0 >> 4, 97 + $0 & 15] }, as: UTF8.self)
    }

    /// The same for a folder that is there and holds an extension; nil otherwise.
    public static func unpackedID(folder: URL) -> String? {
        guard FileManager.default.fileExists(atPath: folder.appendingPathComponent("manifest.json").path),
              let real = realpath(folder.path, nil) else { return nil }
        defer { free(real) }
        return unpackedID(path: String(cString: real))
    }
}

/// The gate shared by the bridge (its own queue) and the app (the question, Settings).
public final class ExtensionDoor: @unchecked Sendable {
    private let lock = NSLock()
    private var gate: ExtensionGate
    private let own: @Sendable () -> String?
    private let save: @Sendable (ExtensionGate.Kept) -> Void
    private let ask: @Sendable (ExtensionGate.Caller) -> Void
    private let question: @Sendable () -> String?
    private let isBrowser: @Sendable (_ from: UInt16, _ to: UInt16) -> Bool
    private let whereToChange: @Sendable () -> String?

    /// `ask` must lead to `answer`; both callbacks may come on any thread.
    /// `whereToChange`: for one refused by the person, where the no can be taken back; its popup shows it.
    /// `question`: what the window asks, for one that can't be told apart yet.
    public init(kept: ExtensionGate.Kept = .init(), own: @escaping @Sendable () -> String? = { nil },
                save: @escaping @Sendable (ExtensionGate.Kept) -> Void = { _ in },
                ask: @escaping @Sendable (ExtensionGate.Caller) -> Void = { _ in },
                whereToChange: @escaping @Sendable () -> String? = { nil },
                question: @escaping @Sendable () -> String? = { nil },
                isBrowser: @escaping @Sendable (_ from: UInt16, _ to: UInt16) -> Bool = { BrowserCaller.isBrowser(port: $0, mine: $1) }) {
        gate = ExtensionGate(kept)
        self.own = own
        self.save = save
        self.ask = ask
        self.isBrowser = isBrowser
        self.whereToChange = whereToChange
        self.question = question
    }

    public var kept: ExtensionGate.Kept { lock.lock(); defer { lock.unlock() }; return gate.kept }
    public func answer(_ c: ExtensionGate.Caller, allow: Bool) { change { $0.answer(c, allow: allow) } }
    public func forget() { change { $0.forget() } }

    /// Saved under the lock: two answers can't be written in the wrong order.
    private func change<T>(_ f: (inout ExtensionGate) -> T) -> T {
        lock.lock(); defer { lock.unlock() }
        let before = gate.kept
        let out = f(&gate)
        if gate.kept != before { save(gate.kept) }
        return out
    }

    /// For a test: every request and what became of it. Set before the bridge starts.
    var onDecision: ((BridgeHTTP.Request, BridgeHTTP.Route) -> Void)?

    /// `from`: the other end's port.
    func route(_ r: BridgeHTTP.Request, from: UInt16, port: UInt16, allowedIDs: Set<String>) -> BridgeHTTP.Route {
        let out = decide(r, from: from, port: port, allowedIDs: allowedIDs)
        onDecision?(r, out)
        return out
    }

    private func decide(_ r: BridgeHTTP.Request, from: UInt16, port: UInt16, allowedIDs: Set<String>) -> BridgeHTTP.Route {
        let onward = { BridgeHTTP.route(r, port: port, allowedIDs: allowedIDs) }
        guard BridgeHTTP.hostOK(r.headers["host"], port: port) else { return onward() }
        func no(_ origin: String?) -> BridgeHTTP.Route {
            .reply(code: 403, json: r.method == "OPTIONS" ? nil : ["error": "this extension is not allowed in FlingPort",
                                                                  "code": "not_allowed"], origin: origin)
        }
        // asked before the lock, and only for a request that says nothing of itself
        let hidden = ExtensionGate.saysNothing(r.headers) && isBrowser(from, port)
        let post = r.method == "POST" && r.path == "/v1/tab" && !kept.posts
            && ((try? SafeJSON.object(with: r.body)) as? [String: Any])?["reads"] as? String == "post"
        switch change({ $0.decide(method: r.method, path: r.path, headers: r.headers, listed: allowedIDs,
                                  fromBrowser: hidden, saysPost: post, own: own) }) {
        case .pass: return onward()
        case .hello: return .hello
        case .page: return .reply(code: 403, json: ["error": "origin not allowed"], origin: nil)
        case .refused(let origin):
            if r.method == "GET", r.path == "/v1/status", r.headers["origin"] == nil, !hidden {
                let first = change { $0.asking != nil || $0.kept.isEmpty }
                return .stranger((first ? question() : whereToChange()) ?? "this extension is not allowed in FlingPort")
            }
            // nothing asks any more: without "answered" the extension says "press Allow on the screen"
            if let c = origin.flatMap({ ExtensionGate.Caller(origin: $0) }), change({ $0.isOver(c) }), let place = whereToChange() {
                return .reply(code: 403, json: ["error": place, "code": "not_allowed", "answered": "true"], origin: origin)
            }
            return no(origin)
        case .ask(let c, let origin):
            ask(c)
            return no(origin)
        }
    }
}
