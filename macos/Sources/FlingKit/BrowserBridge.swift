// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Network

/// Port (desktop/fling_bridge.py): the local bridge between the FlingPort browser extension
/// (Chrome, Edge, Brave, Opera, Vivaldi, Firefox, Safari) and the app — the same protocol as
/// on Windows / Linux, so the one extension works with every build.
///
/// A tiny HTTP server on 127.0.0.1 only. It accepts browser *extensions* and local tools,
/// never web pages:
/// * the Host header must be 127.0.0.1:<port> / localhost:<port> / [::1]:<port> (DNS rebinding);
/// * a request with an Origin must come from an extension origin;
/// * POST needs `X-Fling: 1` and a JSON object body, so a web page can't send even a
///   "simple" cross-site request without a preflight — and web-origin preflights are refused;
/// * an extension the person hasn't allowed is refused (ExtensionGate);
/// * optionally (`allowedIDs`) only the listed extension IDs are accepted.
public enum BridgeHTTP {
    public static let defaultPort: UInt16 = 47613
    /// 47613…47622: the extension looks for FlingPort on the same range (PC SPARE_PORTS).
    public static let sparePorts: UInt16 = 10
    public static let maxBody = 64 * 1024
    static let extensionSchemes = ["chrome-extension://", "moz-extension://", "safari-web-extension://", "extension://"]

    public struct Request: Equatable, Sendable {
        public let method: String
        public let path: String
        /// Lower-cased names.
        public let headers: [String: String]
        public let body: Data
    }

    public enum Parsed: Equatable, Sendable {
        case incomplete
        case bad(code: Int)
        case request(Request)
    }

    /// Bytes read so far → a whole request, more needed, or junk.
    public static func parse(_ data: Data) -> Parsed {
        guard let end = data.range(of: Data("\r\n\r\n".utf8)) else {
            return data.count > 16 * 1024 ? .bad(code: 431) : .incomplete
        }
        let head = String(decoding: data[data.startIndex..<end.lowerBound], as: UTF8.self)
        var lines = head.components(separatedBy: "\r\n")
        let first = lines.removeFirst().split(separator: " ")
        guard first.count >= 2 else { return .bad(code: 400) }
        var headers: [String: String] = [:]
        for l in lines {
            guard let colon = l.firstIndex(of: ":") else { continue }
            headers[l[..<colon].trimmingCharacters(in: .whitespaces).lowercased()] =
                l[l.index(after: colon)...].trimmingCharacters(in: .whitespaces)
        }
        let length: Int
        if let raw = headers["content-length"] {
            guard let n = Int(raw), n >= 0 else { return .bad(code: 400) }
            length = n
        } else { length = 0 }
        if length > maxBody { return .bad(code: 413) }
        let bodyStart = end.upperBound
        guard data.count - (bodyStart - data.startIndex) >= length else { return .incomplete }
        let body = data[bodyStart..<(bodyStart + length)]
        let path = String(first[1]).split(separator: "?", maxSplits: 1).first.map(String.init) ?? "/"
        return .request(Request(method: String(first[0]).uppercased(), path: path, headers: headers, body: Data(body)))
    }

    public static func hostOK(_ host: String?, port: UInt16) -> Bool {
        let h = (host ?? "").lowercased()
        return ["127.0.0.1:\(port)", "localhost:\(port)", "[::1]:\(port)"].contains(h)
    }

    /// (accepted, the origin to echo in CORS headers).
    public static func originOK(_ origin: String?, allowedIDs: Set<String>) -> (Bool, String?) {
        guard let origin, origin != "null", !origin.isEmpty else { return (true, nil) }   // curl, local tools
        guard extensionSchemes.contains(where: origin.hasPrefix) else { return (false, origin) }
        if !allowedIDs.isEmpty {
            let id = origin.components(separatedBy: "://")[1].split(separator: "/").first.map { $0.lowercased() } ?? ""
            if !allowedIDs.contains(id) { return (false, origin) }
        }
        return (true, origin)
    }

    /// What to do with a request, before the app is asked.
    public enum Route: Equatable {
        case reply(code: Int, json: [String: String]?, origin: String?)
        case preflight(origin: String)
        /// /v1/ping of a browser that doesn't say who asks (ExtensionGate).
        case hello
        /// Its /v1/status: nothing of the TV, and how to be let in. FlingPort 0.13.6's extension takes any refusal
        /// for "FlingPort isn't running".
        case stranger(String)
        /// Ask the app: `path` with the JSON body (empty for GET).
        case dispatch(path: String, body: Data, origin: String?)
    }

    public static func route(_ r: Request, port: UInt16, allowedIDs: Set<String> = []) -> Route {
        guard hostOK(r.headers["host"], port: port) else {
            return .reply(code: 403, json: r.method == "OPTIONS" ? nil : ["ok": "false", "error": "bad host"], origin: nil)
        }
        let (ok, origin) = originOK(r.headers["origin"], allowedIDs: allowedIDs)
        switch r.method {
        case "OPTIONS":
            guard ok, let origin else { return .reply(code: 403, json: nil, origin: nil) }
            return .preflight(origin: origin)
        case "GET":
            guard ok else { return .reply(code: 403, json: ["error": "origin not allowed"], origin: nil) }
            guard ["/v1/ping", "/v1/status", "/v1/actions"].contains(r.path) else {
                return .reply(code: 404, json: ["error": "not found"], origin: origin)
            }
            return .dispatch(path: r.path, body: Data(), origin: origin)
        case "POST":
            guard ok else { return .reply(code: 403, json: ["error": "origin not allowed"], origin: nil) }
            guard r.headers["x-fling"] == "1" else {
                return .reply(code: 403, json: ["error": "missing X-Fling header"], origin: origin)
            }
            let obj = r.body.isEmpty ? [:] : (try? SafeJSON.object(with: r.body)) as? [String: Any]
            guard obj != nil else { return .reply(code: 400, json: ["error": "JSON object expected"], origin: origin) }
            // status by POST: only a POST carries the extension's name
            guard ["/v1/action", "/v1/tab", "/v1/status"].contains(r.path) else {
                return .reply(code: 404, json: ["error": "not found"], origin: origin)
            }
            return .dispatch(path: r.path, body: r.body, origin: origin)
        default:
            return .reply(code: 405, json: ["error": "method not allowed"], origin: origin)
        }
    }

    /// The desktop remotes' own door (DeskRemotes): one path, no browser of any kind.
    public static func routeWidget(_ r: Request, port: UInt16) -> Route {
        guard hostOK(r.headers["host"], port: port), r.headers["origin"] == nil, r.headers["x-fling"] == "1",
              r.path == DeskRemote.path, ["GET", "POST"].contains(r.method) else {
            return .reply(code: 403, json: ["error": "not the widget"], origin: nil)
        }
        return .dispatch(path: r.path, body: r.method == "GET" ? Data() : r.body, origin: nil)
    }

    static let reasons = [200: "OK", 204: "No Content", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
                          409: "Conflict", 429: "Too Many Requests",
                          405: "Method Not Allowed", 413: "Payload Too Large", 431: "Request Header Fields Too Large",
                          500: "Internal Server Error", 503: "Service Unavailable"]

    public static func response(code: Int, body: Data?, origin: String?, preflight: Bool = false) -> Data {
        var h = "HTTP/1.1 \(code) \(reasons[code] ?? "Status")\r\nServer: Fling\r\nConnection: close\r\n"
        if let origin {
            h += "Access-Control-Allow-Origin: \(origin)\r\nVary: Origin\r\n"
        }
        if preflight {
            h += "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
            h += "Access-Control-Allow-Headers: Content-Type, X-Fling\r\n"
            h += "Access-Control-Allow-Private-Network: true\r\nAccess-Control-Max-Age: 600\r\n"
        }
        h += "Cache-Control: no-store\r\n"
        if body != nil { h += "Content-Type: application/json; charset=utf-8\r\n" }
        h += "Content-Length: \(body?.count ?? 0)\r\n\r\n"
        return Data(h.utf8) + (body ?? Data())
    }

    public static func json(_ obj: Any) -> Data {
        (try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])) ?? Data("{}".utf8)
    }

    static func errorJSON(_ fields: [String: String]?) -> Data? {
        guard let fields else { return nil }
        var o: [String: Any] = ["ok": false]
        if let e = fields["error"] { o["error"] = e }
        if let c = fields["code"] { o["code"] = c }
        if fields["answered"] != nil { o["answered"] = true }
        return json(o)
    }
}

/// The server. `handler(path, body)` runs on the main actor and returns the JSON reply.
public final class BrowserBridge: @unchecked Sendable {
    public typealias Handler = @MainActor (String, [String: Any]) async throws -> [String: Any]

    private let lock = NSLock()
    private var _port: UInt16
    private var _listener: NWListener?
    /// The port asked for; after `start()` the one in use.
    public var port: UInt16 { lock.lock(); defer { lock.unlock() }; return _port }
    /// A port set by hand: that one or none.
    private let fixed: Bool
    private let allowedIDs: Set<String>
    private let handler: Handler
    private let door: ExtensionDoor
    /// Set for the desktop remotes: is the program at the other end (its TCP port) FlingPort's own widget?
    private let widget: (@Sendable (_ from: UInt16, _ to: UInt16) -> Bool)?
    private let queue = DispatchQueue(label: "fling-bridge")
    /// The bridge was listening and stopped (called on the main actor, with the reason).
    public var onLost: (@MainActor @Sendable (String) -> Void)?

    public init(port: UInt16 = BridgeHTTP.defaultPort, fixed: Bool = false, allowedIDs: Set<String> = [],
                door: ExtensionDoor = ExtensionDoor(),
                widget: (@Sendable (_ from: UInt16, _ to: UInt16) -> Bool)? = nil, handler: @escaping Handler) {
        self.widget = widget
        self.door = door
        _port = port
        self.fixed = fixed
        self.allowedIDs = Set(allowedIDs.map { $0.lowercased() })
        self.handler = handler
    }

    /// Listens on the port, or on the next free one of `sparePorts` when another program has it
    /// (as on the PC). nil once it really listens, else why not.
    public func start() async -> String? {
        let first = port
        let last = fixed ? first : UInt16(min(UInt32(UInt16.max), UInt32(first) + UInt32(BridgeHTTP.sparePorts) - 1))
        var busy: [String] = []
        for p in first...last {
            // a program listening on every address leaves 127.0.0.1 free to bind: asked first
            if await TVReachability.knock(host: "127.0.0.1", port: p, timeout: 0.5) {
                busy.append("\(p): another program listens there")
                continue
            }
            do {
                try await listen(p)
                NSLog("bridge: listening on 127.0.0.1:%d", Int(p))
                return nil
            } catch {
                busy.append("\(p): \(error)")
            }
        }
        let why = busy.joined(separator: "; ")
        NSLog("bridge: %@", why)
        return why
    }

    private func listen(_ p: UInt16) async throws {
        guard let nwPort = NWEndpoint.Port(rawValue: p) else { throw BridgeError("no such port") }
        let params = NWParameters.tcp
        params.allowLocalEndpointReuse = false
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: nwPort)
        let l = try NWListener(using: params)
        l.newConnectionHandler = { [weak self] c in self?.accept(c) }
        try await withCheckedThrowingContinuation { (cont: CheckedContinuation<Void, Error>) in
            let waiting = Waiting(cont)
            l.stateUpdateHandler = { [weak self, weak l] st in
                switch st {
                case .ready:
                    if let self, let l { self.keep(l, on: p) }
                    waiting.take()?.resume()
                case .failed(let e), .waiting(let e):
                    if let w = waiting.take() {
                        l?.cancel()
                        w.resume(throwing: e)
                    } else if case .failed = st {
                        NSLog("bridge: %@", "\(e)")
                        let lost = self?.onLost
                        Task { @MainActor in lost?("\(p): \(e)") }
                    }
                case .cancelled:
                    waiting.take()?.resume(throwing: BridgeError("stopped"))
                default: break
                }
            }
            l.start(queue: queue)
        }
    }

    /// `start()` waiting for the listener's first word.
    private final class Waiting: @unchecked Sendable {
        private let lock = NSLock()
        private var cont: CheckedContinuation<Void, Error>?
        init(_ c: CheckedContinuation<Void, Error>) { cont = c }
        func take() -> CheckedContinuation<Void, Error>? {
            lock.lock(); defer { lock.unlock() }
            defer { cont = nil }
            return cont
        }
    }

    private func keep(_ l: NWListener, on p: UInt16) { lock.lock(); _listener = l; _port = p; lock.unlock() }

    public func stop() {
        lock.lock()
        let l = _listener
        _listener = nil
        lock.unlock()
        l?.cancel()
    }

    private func accept(_ c: NWConnection) {
        c.start(queue: queue)
        receive(c, Data())
        // a client that never finishes its request is dropped
        queue.asyncAfter(deadline: .now() + 10) { if c.state != .cancelled { c.cancel() } }
    }

    private func receive(_ c: NWConnection, _ got: Data) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, done, err in
            guard let self else { c.cancel(); return }
            var buf = got
            if let data { buf.append(data) }
            switch BridgeHTTP.parse(buf) {
            case .incomplete:
                if done || err != nil { c.cancel() } else { self.receive(c, buf) }
            case .bad(let code):
                self.send(c, BridgeHTTP.response(code: code, body: BridgeHTTP.errorJSON(["error": "bad request"]), origin: nil))
            case .request(let r):
                self.handle(c, r)
            }
        }
    }

    private func handle(_ c: NWConnection, _ r: BridgeHTTP.Request) {
        var from: UInt16 = 0
        if case .hostPort(_, let p) = c.endpoint { from = p.rawValue }
        if let widget {
            guard from != 0, widget(from, port) else {
                send(c, BridgeHTTP.response(code: 403, body: BridgeHTTP.errorJSON(["error": "not the widget"]), origin: nil))
                return
            }
        }
        switch widget == nil ? door.route(r, from: from, port: port, allowedIDs: allowedIDs) : BridgeHTTP.routeWidget(r, port: port) {
        case .reply(let code, let fields, let origin):
            send(c, BridgeHTTP.response(code: code, body: BridgeHTTP.errorJSON(fields), origin: origin))
        case .preflight(let origin):
            send(c, BridgeHTTP.response(code: 204, body: nil, origin: origin, preflight: true))
        case .hello:
            send(c, BridgeHTTP.response(code: 200, body: BridgeHTTP.json(["ok": true, "app": "fling"]), origin: nil))
        case .stranger(let why):
            let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
            send(c, BridgeHTTP.response(code: 200, body: BridgeHTTP.json([
                "ok": true, "app": "fling", "os": "macOS", "version": version, "code": "not_allowed", "error": why,
                "device": NSNull(), "devices": [String](), "scanning": true] as [String: Any]), origin: nil))
        case .dispatch(let path, let body, let origin):
            let obj = (body.isEmpty ? [:] : (try? SafeJSON.object(with: body)) as? [String: Any]) ?? [:]
            let handler = self.handler
            let box = ReplyOnce { [weak self] data in self?.send(c, data) }
            Task { @MainActor in
                do {
                    let result = try await handler(path, obj)
                    box.reply(BridgeHTTP.response(code: 200, body: BridgeHTTP.json(result), origin: origin))
                } catch let f as BridgeActions.Failure {
                    // port (protocol 2): a bad request is the client's, not a crash here
                    box.reply(BridgeHTTP.response(code: f.http, body: BridgeHTTP.json(["ok": false, "error": f.description,
                                                                                    "code": f.code]), origin: origin))
                } catch {
                    box.reply(BridgeHTTP.response(code: 500, body: BridgeHTTP.json(["ok": false, "error": "\(error)"]),
                                                  origin: origin))
                }
            }
            queue.asyncAfter(deadline: .now() + 4) {
                box.reply(BridgeHTTP.response(code: 503, body: BridgeHTTP.json(["ok": false, "error": "FlingPort is busy"]),
                                              origin: origin))
            }
        }
    }

    private func send(_ c: NWConnection, _ data: Data) {
        c.send(content: data, contentContext: .finalMessage, isComplete: true, completion: .contentProcessed { _ in
            c.cancel()
        })
    }

    /// The handler's answer or the busy timeout, whichever comes first.
    private final class ReplyOnce: @unchecked Sendable {
        private let lock = NSLock()
        private var sent = false
        private let out: (Data) -> Void
        init(_ out: @escaping (Data) -> Void) { self.out = out }
        func reply(_ d: Data) {
            lock.lock(); let first = !sent; sent = true; lock.unlock()
            if first { out(d) }
        }
    }
}

/// Errors the bridge handler throws for a bad request (reported to the extension).
public struct BridgeError: Error, CustomStringConvertible {
    public let description: String
    public init(_ d: String) { description = d }
}
