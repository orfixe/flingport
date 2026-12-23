// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network
import Security

/// Port: gives the TV the files cast from this Mac. catt gets only a link: its own server hands the file to any
/// device on the network, at any path. Here the link has a random part, and nothing else is answered.
/// It listens on the one address the TV reaches this Mac by, and only while something of the queue is on the TV.
public final class CastFileServer: @unchecked Sendable {
    struct Request: Equatable, Sendable { var method: String, path: String, range: String? }
    enum Span: Equatable, Sendable { case whole, part(ClosedRange<UInt64>), none }

    private struct Item { let path: String, name: String, turn: Int }

    /// A GET for a published file: its id and who asked (this Mac itself does too: catt and yt-dlp look at the link first).
    var onServed: (@Sendable (_ id: String, _ from: String, _ ownAddress: String) -> Void)?

    private let headTime: TimeInterval
    static let maxHead = 16 * 1024, maxConnections = 8, piece = 256 * 1024

    private let starting = NSLock()                   // one listener is started at a time
    private let lock = NSLock()                       // everything below
    private var listener: NWListener?
    private var host = "", port: UInt16 = 0, token = ""
    private var items: [String: Item] = [:]
    private var last = 0, turn = 0
    private var open: [Connection] = []

    /// `headTime`: how long a connection has to say what it wants.
    init(headTime: TimeInterval = 20) { self.headTime = headTime }
    public convenience init() { self.init(headTime: 20) }

    private func locked<T>(_ body: () throws -> T) rethrows -> T {
        lock.lock()
        defer { lock.unlock() }
        return try body()
    }

    // MARK: - what the queue asks

    /// The next thing goes to the TV. What was published for the one before it stays (a picture is still on the screen,
    /// and the TV may ask for it again); older links end.
    func nextItem() {
        locked {
            turn += 1
            items = items.filter { $0.value.turn >= turn - 1 }
        }
    }

    /// The link for the TV at `tv`. Throws when the file can't be read or the TV can't reach this Mac.
    /// Waits for the listener (not for the main thread).
    func publish(_ path: String, name: String, tv: String) throws -> URL {
        try FileHandle(forReadingFrom: URL(fileURLWithPath: path)).close()
        guard let mine = Self.address(for: tv) else { throw Failure(TVSilence.otherNetwork.text) }
        try listen(on: mine)
        return try locked {
            guard listener != nil else { throw Failure("stopped") }
            last += 1
            items[String(last)] = Item(path: path, name: name, turn: turn)
            guard let url = URL(string: "http://\(host):\(port)/\(token)/\(last)/\(Self.encoded(name))") else { throw Failure("no link") }
            return url
        }
    }

    /// Every link ends, and what is being sent.
    public func stop() {
        let (l, all) = locked {
            defer { listener = nil; items = [:]; open = []; token = "" }
            return (listener, open)
        }
        l?.cancel()
        all.forEach { $0.close() }
    }

    struct Failure: LocalizedError {
        let errorDescription: String?
        init(_ text: String) { errorDescription = text }
    }

    // MARK: - listening

    /// This Mac's address as the TV sees it: on their common network, else (Tailscale, a subnet router) the one the
    /// system would talk to it from.
    static func address(for tv: String) -> String? {
        if let card = LocalNet.card(for: tv) { return LocalNet.text(card.ip) }
        let from = TVReachability.routeSource(tv)
        return LocalNet.number(from).map { $0 == 0 } == false ? from : nil
    }

    private func listen(on address: String) throws {
        starting.lock()                               // two files sent at once: the second one's listener ended the first one's link
        defer { starting.unlock() }
        if locked({ listener != nil && host == address }) { return }
        stop()                                        // another network: the old links lead nowhere
        var bytes = [UInt8](repeating: 0, count: 16)
        guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else { throw Failure("no random numbers") }
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: NWEndpoint.Host(address), port: .any)
        let l = try NWListener(using: params)
        let done = DispatchSemaphore(value: 0), up = Flag()
        l.newConnectionHandler = { [weak self, weak l] c in
            if let self, let l { self.accept(c, by: l) } else { c.cancel() }
        }
        l.stateUpdateHandler = { [weak self, weak l] st in
            switch st {
            case .ready: up.set(); done.signal()
            case .failed, .waiting, .cancelled:
                done.signal()
                if let self, let l, self.locked({ self.listener === l }) { self.stop() }
            default: break
            }
        }
        l.start(queue: DispatchQueue(label: "fling-cast-files"))
        guard done.wait(timeout: .now() + 5) == .success, up.isSet, let p = l.port else {
            l.cancel()
            throw Failure(TVSilence.otherNetwork.text)
        }
        locked {
            listener = l
            host = address
            port = p.rawValue
            token = bytes.map { String(format: "%02x", $0) }.joined()
        }
    }

    private final class Flag: @unchecked Sendable {
        private let lock = NSLock()
        private var on = false
        func set() { lock.lock(); on = true; lock.unlock() }
        var isSet: Bool { lock.lock(); defer { lock.unlock() }; return on }
    }

    private func accept(_ c: NWConnection, by l: NWListener) {
        let one = Connection(c, server: self)
        // full: one that hasn't said what it wants makes room, so that silent strangers don't keep the TV out
        let (ok, out) = locked { () -> (Bool, Connection?) in
            guard listener === l else { return (false, nil) }
            var out: Connection?
            if open.count >= Self.maxConnections {
                guard let i = open.firstIndex(where: { !$0.asked }) else { return (false, nil) }
                out = open.remove(at: i)
            }
            open.append(one)
            return (true, out)
        }
        out?.close()
        if ok { one.start(headTime: headTime) } else { c.cancel() }
    }

    fileprivate func ended(_ c: Connection) { locked { open.removeAll { $0 === c } } }
    fileprivate func began(_ c: Connection) { locked { c.asked = true } }

    /// The file a path means, nil for any other path: which part was wrong isn't told.
    private func item(_ path: String) -> (id: String, item: Item)? {
        let parts = path.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        return locked {
            guard parts.count == 4, parts[0].isEmpty, !token.isEmpty, Self.same(parts[1], token),
                  let item = items[parts[2]], parts[3].removingPercentEncoding == item.name else { return nil }
            return (parts[2], item)
        }
    }

    /// In the same time wherever they differ.
    private static func same(_ a: String, _ b: String) -> Bool {
        let x = Array(a.utf8), y = Array(b.utf8)
        guard x.count == y.count else { return false }
        return zip(x, y).reduce(UInt8(0)) { $0 | ($1.0 ^ $1.1) } == 0
    }

    // MARK: - reading a request (pure)

    /// `head`: up to and without the empty line.
    static func parse(_ head: Data) -> Request? {
        let lines = String(decoding: head, as: UTF8.self).components(separatedBy: "\r\n")
        let first = lines[0].split(separator: " ", omittingEmptySubsequences: false).map(String.init)
        guard first.count == 3, first[2].hasPrefix("HTTP/1."), first[1].hasPrefix("/") else { return nil }
        let range = lines.dropFirst().first { $0.lowercased().hasPrefix("range:") }
        return Request(method: first[0], path: String(first[1].prefix { $0 != "?" }),
                       range: range.map { $0.dropFirst(6).trimmingCharacters(in: .whitespaces) })
    }

    /// One range of bytes; several, or one that can't be read, mean the whole file.
    static func range(_ header: String?, size: UInt64) -> Span {
        guard let h = header?.lowercased(), h.hasPrefix("bytes=") else { return .whole }
        let ends = h.dropFirst(6).split(separator: "-", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
        guard ends.count == 2, ends.allSatisfy({ $0.allSatisfy { $0.isASCII && $0.isNumber } }) else { return .whole }
        if ends[0].isEmpty {
            guard let n = UInt64(ends[1]) else { return .whole }
            return n == 0 || size == 0 ? .none : .part(size - min(n, size)...size - 1)
        }
        guard let from = UInt64(ends[0]) else { return .whole }
        guard let to = ends[1].isEmpty ? UInt64.max : UInt64(ends[1]), to >= from else { return .whole }
        return from < size ? .part(from...min(to, size - 1)) : .none
    }

    static func mime(_ name: String) -> String {
        types[(name as NSString).pathExtension.lowercased()] ?? "application/octet-stream"
    }

    /// Subtitles as anything else than text/vtt would make catt start its own server for them.
    private static let types = [
        "vtt": "text/vtt",
        "mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/quicktime", "mkv": "video/x-matroska", "webm": "video/webm",
        "avi": "video/x-msvideo", "ts": "video/mp2t", "m2ts": "video/mp2t", "mts": "video/mp2t", "mpg": "video/mpeg",
        "mpeg": "video/mpeg", "ogv": "video/ogg", "3gp": "video/3gpp", "wmv": "video/x-ms-wmv", "flv": "video/x-flv",
        "mp3": "audio/mpeg", "m4a": "audio/mp4", "aac": "audio/aac", "flac": "audio/flac", "wav": "audio/wav",
        "ogg": "audio/ogg", "oga": "audio/ogg", "opus": "audio/ogg", "wma": "audio/x-ms-wma",
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp", "bmp": "image/bmp",
    ]

    static func encoded(_ name: String) -> String {
        name.addingPercentEncoding(withAllowedCharacters: CharacterSet(charactersIn:
            "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")) ?? "file"
    }

    // MARK: - one connection, on its own queue: a slow disk or TV holds up nobody else

    fileprivate final class Connection: @unchecked Sendable {
        var asked = false                             // under the server's lock
        private let c: NWConnection
        private weak var server: CastFileServer?
        private let queue = DispatchQueue(label: "fling-cast-file")
        private var head = Data()
        private var headDone = false, over = false
        private var file: FileHandle?
        private var left: UInt64 = 0

        init(_ c: NWConnection, server: CastFileServer) { self.c = c; self.server = server }

        func start(headTime: TimeInterval) {
            c.stateUpdateHandler = { [self] st in
                switch st {
                case .failed, .cancelled: end()
                default: break
                }
            }
            c.start(queue: queue)
            read()
            queue.asyncAfter(deadline: .now() + headTime) { [weak self] in
                guard let self, !self.headDone else { return }
                self.end()
            }
        }

        func close() { queue.async { [self] in end() } }

        private func end() {
            guard !over else { return }
            over = true
            try? file?.close()
            file = nil
            c.stateUpdateHandler = nil
            c.cancel()
            server?.ended(self)
        }

        private func read() {
            c.receive(minimumIncompleteLength: 1, maximumLength: CastFileServer.maxHead) { [self] data, _, done, error in
                guard !over else { return }
                if let data { head.append(data) }
                if let r = head.range(of: Data("\r\n\r\n".utf8)), r.lowerBound <= CastFileServer.maxHead {
                    headDone = true
                    server?.began(self)
                    answer(CastFileServer.parse(head[..<r.lowerBound]))
                    watch()
                } else if done || error != nil || head.count > CastFileServer.maxHead {
                    end()
                } else {
                    read()
                }
            }
        }

        /// The other side went away: found at once, also while nothing can be sent.
        private func watch() {
            c.receive(minimumIncompleteLength: 1, maximumLength: 4096) { [self] _, _, _, error in
                guard !over else { return }
                if error != nil { end() }             // the end of its half alone is no hang-up
            }
        }

        private func answer(_ r: Request?) {
            guard let r, let server else { return finish("400 Bad Request") }
            if r.method == "OPTIONS" {
                return finish("204 No Content", ["Access-Control-Allow-Methods: GET, HEAD, OPTIONS", "Access-Control-Allow-Headers: Range"])
            }
            guard r.method == "GET" || r.method == "HEAD" else { return finish("405 Method Not Allowed", ["Allow: GET, HEAD, OPTIONS"]) }
            guard let (id, item) = server.item(r.path), let f = try? FileHandle(forReadingFrom: URL(fileURLWithPath: item.path)),
                  let size = try? f.seekToEnd() else { return finish("404 Not Found") }
            file = f
            let status: String
            var extra = ["Content-Type: \(CastFileServer.mime(item.name))", "Accept-Ranges: bytes"]
            var from: UInt64 = 0
            switch CastFileServer.range(r.range, size: size) {
            case .none: return finish("416 Range Not Satisfiable", ["Content-Range: bytes */\(size)"])
            case .whole:
                status = "200 OK"
                left = size
            case .part(let p):
                status = "206 Partial Content"
                from = p.lowerBound
                left = p.upperBound - p.lowerBound + 1
                extra.append("Content-Range: bytes \(p.lowerBound)-\(p.upperBound)/\(size)")
            }
            guard (try? f.seek(toOffset: from)) != nil else { return end() }
            if r.method == "GET", case .hostPort(let who, _) = c.endpoint {
                // "192.168.1.5%en0" → without the card
                let from = "\(who)".prefix { $0 != "%" }
                server.onServed?(id, String(from), server.locked { server.host })
            }
            let length = left
            if r.method == "HEAD" { left = 0 }
            send(Self.header(status, extra, length: length)) { [self] in next() }
        }

        private static func header(_ status: String, _ extra: [String], length: UInt64) -> Data {
            Data((["HTTP/1.1 \(status)"] + extra + ["Content-Length: \(length)", "Access-Control-Allow-Origin: *",
                                                    "Connection: close"]).joined(separator: "\r\n").utf8) + Data("\r\n\r\n".utf8)
        }

        private func finish(_ status: String, _ extra: [String] = []) {
            left = 0
            send(Self.header(status, extra, length: 0)) { [self] in next() }
        }

        private func send(_ data: Data, then: @escaping @Sendable () -> Void) {
            c.send(content: data, completion: .contentProcessed { [self] error in
                guard !over else { return }
                if error == nil { then() } else { end() }
            })
        }

        /// The next piece once this one is taken: a paused TV may take nothing for hours.
        private func next() {
            guard left > 0 else {
                return c.send(content: nil, contentContext: .finalMessage, isComplete: true,
                              completion: .contentProcessed { [self] _ in end() })
            }
            // cut short while it plays: the rest isn't made up
            guard let data = autoreleasepool(invoking: { try? file?.read(upToCount: Int(min(left, UInt64(CastFileServer.piece)))) }),
                  !data.isEmpty else { return end() }
            left -= UInt64(data.count)
            send(data) { [self] in next() }
        }
    }
}
