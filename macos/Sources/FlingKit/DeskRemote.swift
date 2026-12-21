// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the remotes on the Mac's desktop and in Notification Center (macos/DesktopWidget). This
/// file is what both sides share, compiled into the app and into the widget: what a widget shows,
/// and what it asks the app on 127.0.0.1. Only Foundation here: the widget is
/// a small sandboxed program without FlingKit.
///
/// A widget asks the app, never the TV: what isn't known stays unknown.
public struct DeskRemote: Equatable, Sendable {
    /// GET: what the widgets show. POST {"action"}: a key; the answer waits for it and says how it went.
    public static let path = "/v1/widget"
    /// The app listens on the first free one, only while a widget is placed, and answers only its own
    /// widget (WidgetCaller). Not the browser extension's bridge.
    public static let ports: [Int] = Array(47631...47640)
    /// A widget that finds nobody posts this (a Darwin notification, no data): the app looks whether
    /// one is placed, and listens.
    public static let knock = "app.orfixe.flingport.widget.knock"

    /// What a widget may ask for; "look": is the TV there?
    public static let actions: Set<String> = ["power", "play_pause", "vol_up", "vol_down", "up", "down", "left", "right",
                                              "ok", "back", "home", "look", "volume"]

    public var tv: String?
    /// The TV answered the last look; nil: not looked at yet.
    public var online: Bool?
    /// Seconds since that look.
    public var seenAgo: Double?
    public var on: Bool?
    /// Seconds since the TV itself said it went on or off; nil: it hasn't.
    public var powerAgo: Double?
    /// The app or the title on the screen.
    public var showing: String?
    public var volume: Int?
    public var muted = false
    public var russian = false
    /// Something plays on it now: the dot blinks.
    public var playing = false
    /// Something is there and stands still. Neither: it isn't known.
    public var paused = false
    /// The TV takes a level, not only "louder" and "quieter": the bar can be clicked.
    public var setsLevel = false
    /// Where what plays is, and how long it is, in seconds; nil: the TV doesn't say.
    public var position: Double?, length: Double?

    public init(tv: String? = nil, online: Bool? = nil, seenAgo: Double? = nil, on: Bool? = nil, powerAgo: Double? = nil,
                showing: String? = nil, volume: Int? = nil, muted: Bool = false, russian: Bool = false,
                playing: Bool = false, paused: Bool = false, setsLevel: Bool = false,
                position: Double? = nil, length: Double? = nil) {
        self.position = position; self.length = length
        self.playing = playing; self.paused = paused; self.setsLevel = setsLevel
        self.tv = tv; self.online = online; self.seenAgo = seenAgo; self.on = on; self.powerAgo = powerAgo
        self.showing = showing; self.volume = volume; self.muted = muted; self.russian = russian
    }

    // MARK: - between the two

    public var json: [String: Any] {
        var o: [String: Any] = ["ok": true, "app": "fling", "lang": russian ? "ru" : "en", "muted": muted,
                                "playing": playing, "paused": paused, "sets_level": setsLevel]
        o["tv"] = tv; o["online"] = online; o["seen_ago"] = seenAgo; o["on"] = on; o["power_ago"] = powerAgo
        o["showing"] = showing; o["volume"] = volume; o["position"] = position; o["length"] = length
        return o
    }

    /// nil when it isn't FlingPort that answered.
    public static func parse(_ data: Data) -> DeskRemote? {
        guard let o = try? JSONSerialization.jsonObject(with: data) as? [String: Any], o["app"] as? String == "fling",
              o["muted"] != nil else { return nil }
        return DeskRemote(tv: o["tv"] as? String, online: o["online"] as? Bool,
                          seenAgo: o["seen_ago"] as? Double, on: o["on"] as? Bool,
                          powerAgo: o["power_ago"] as? Double, showing: o["showing"] as? String,
                          volume: o["volume"] as? Int, muted: o["muted"] as? Bool ?? false,
                          russian: o["lang"] as? String == "ru",
                          playing: o["playing"] as? Bool ?? false, paused: o["paused"] as? Bool ?? false,
                          setsLevel: o["sets_level"] as? Bool ?? false,
                          position: o["position"] as? Double, length: o["length"] as? Double)
    }

    /// The port that worked last time first.
    public static func order(last: Int) -> [Int] {
        ports.contains(last) ? [last] + ports.filter { $0 != last } : ports
    }

    /// One request over a plain socket: the app looks that socket up to see who asks, and URLSession
    /// may use something that isn't one. nil: nobody there, or no whole answer in time.
    public static func ask(port: Int, action: String? = nil, level: Int? = nil) async -> (status: Int, body: Data)? {
        await withCheckedContinuation { c in
            DispatchQueue.global(qos: .userInitiated).async { c.resume(returning: askNow(port: port, action: action, level: level)) }
        }
    }

    static func askNow(port: Int, action: String?, level: Int?) -> (status: Int, body: Data)? {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        defer { close(fd) }
        var on: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout<Int32>.size))
        var wait = timeval(tv_sec: action == nil ? 2 : 5, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &wait, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &wait, socklen_t(MemoryLayout<timeval>.size))
        var to = sockaddr_in()
        to.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        to.sin_family = sa_family_t(AF_INET)
        to.sin_port = in_port_t(UInt16(port)).bigEndian
        to.sin_addr.s_addr = inet_addr("127.0.0.1")
        let up = withUnsafePointer(to: &to) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) }
        }
        guard up == 0 else { return nil }
        var order: [String: Any] = [:]
        order["action"] = action; order["level"] = level
        let body = action == nil ? Data() : (try? JSONSerialization.data(withJSONObject: order)) ?? Data()
        let head = "\(action == nil ? "GET" : "POST") \(path) HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\nX-Fling: 1\r\n"
            + "Content-Length: \(body.count)\r\nConnection: close\r\n\r\n"
        let out = [UInt8](Data(head.utf8) + body)
        guard send(fd, out, out.count, 0) == out.count else { return nil }
        var got = Data(), piece = [UInt8](repeating: 0, count: 8192)
        while got.count < 65536 {
            let n = recv(fd, &piece, piece.count, 0)
            if n < 0 { return nil }
            if n == 0 { break }
            got.append(contentsOf: piece[0..<n])
        }
        guard let end = got.range(of: Data("\r\n\r\n".utf8)) else { return nil }
        let first = String(decoding: got[..<end.lowerBound], as: UTF8.self).split(separator: " ", maxSplits: 2)
        guard first.count > 1, let status = Int(first[1]) else { return nil }
        return (status, Data(got[end.upperBound...]))
    }

    // MARK: - why a key didn't go

    public enum Failure: String, Sendable {
        case closed, noTV = "no_device", notPaired = "not_paired", noNetwork = "no_network", away, notSent = "not_sent"

        public func text(russian ru: Bool) -> String {
            switch self {
            case .closed: return ru ? "Откройте FlingPort" : "Open FlingPort"
            case .noTV: return ru ? "Выберите ТВ в приложении" : "Choose a TV in the app"
            case .notPaired: return ru ? "Свяжите ТВ в приложении" : "Pair the TV in the app"
            case .noNetwork: return ru ? "Нет Wi-Fi" : "No Wi-Fi"
            case .away: return ru ? "Не отвечает" : "Not answering"
            case .notSent: return ru ? "Не отправлено" : "Not sent"
            }
        }
    }

    /// The app's answer to a key: nil when it went.
    public static func failure(status: Int, body: Data) -> Failure? {
        if status == 200 { return nil }
        let o = try? JSONSerialization.jsonObject(with: body) as? [String: Any]
        return (o?["code"] as? String).flatMap(Failure.init) ?? .notSent
    }

    // MARK: - what is worth saying (WidgetState.java, the Android widget's rules)

    public enum Dot: Equatable, Sendable { case unknown, online, offline }

    /// An answer older than this says nothing any more; the next look comes before that.
    public static let freshFor = 12 * 60.0, lookAgain = 10 * 60.0
    /// A press that waited longer than this for the ones before it is dropped.
    public static let lateAfter = 2.0
    public static func late(tapped: Date, now: Date) -> Bool { now.timeIntervalSince(tapped) > lateAfter }

    /// `asked`: when the app said all this.
    public func dot(asked: Date, now: Date) -> Dot {
        guard tv != nil, let online, let seenAgo, now >= asked,
              seenAgo + now.timeIntervalSince(asked) <= Self.freshFor else { return .unknown }
        return online ? .online : .offline
    }

    /// Green only for a TV that is on: on standby it is there, but not lit.
    public func lit(asked: Date, now: Date) -> Bool { dot(asked: asked, now: now) == .online && on != false }

    /// The last key pressed on a widget, kept by the widget.
    public struct Press: Equatable, Sendable {
        public var action: String
        public var at: Date
        public var wasOn: Bool?
        public var failure: Failure?
        public init(action: String, at: Date, wasOn: Bool? = nil, failure: Failure? = nil) {
            self.action = action; self.at = at; self.wasOn = wasOn; self.failure = failure
        }
    }

    /// Why a key didn't go; a power press; "On" / "Off" from the TV: seconds in the status line.
    static let failureFor = 6.0, pressFor = 1.8, stateFor = 3.0

    /// The passing line: nil when there is nothing to say for a moment.
    public func passing(_ press: Press?, asked: Date, now: Date) -> String? {
        let ago = press.map { now.timeIntervalSince($0.at) } ?? .infinity
        if let f = press?.failure, ago < Self.failureFor { return f.text(russian: russian) }
        if let powerAgo, let on, powerAgo + now.timeIntervalSince(asked) < Self.stateFor {
            return on ? (russian ? "Включён" : "On") : (russian ? "Выключен" : "Off")
        }
        guard let press, press.action == "power", press.failure == nil, ago < Self.pressFor, press.wasOn == on else { return nil }
        switch press.wasOn {
        case true?: return russian ? "Выключаю…" : "Turning off…"
        case false?: return russian ? "Включаю…" : "Turning on…"
        case nil: return russian ? "Питание…" : "Power…"
        }
    }

    /// The line under the TV's name.
    public func line(_ press: Press?, asked: Date, now: Date) -> String {
        if let p = passing(press, asked: asked, now: now) { return p }
        guard tv != nil else { return "" }
        switch dot(asked: asked, now: now) {
        case .offline: return Failure.away.text(russian: russian)
        case .unknown: return russian ? "Обновить" : "Refresh"
        case .online:
            if on == false { return "" }                     // "Off" was said when it went off; the grey dot stays
            return showing.flatMap { $0.isEmpty ? nil : $0 } ?? (russian ? "В сети" : "Online")
        }
    }

    /// When that line or the dot changes by itself: a widget's timeline is made of these moments.
    /// Each a little after the change: a Date is rounded, and a moment too early would show the old line for good.
    public func moments(_ press: Press?, asked: Date) -> [Date] {
        var out = [asked]
        if let press { out.append(press.at + (press.failure == nil ? Self.pressFor : Self.failureFor)) }
        if let powerAgo { out.append(asked + (Self.stateFor - powerAgo)) }
        if let seenAgo { out.append(asked + (Self.freshFor - seenAgo)) }
        return [asked] + Set(out.dropFirst().map { $0 + 0.05 }.filter { $0 > asked }).sorted()
    }

    // MARK: - play and pause

    /// What the play key does now, as its sign: pause while it plays, play while it stands still, both
    /// when the TV doesn't say.
    public enum PlayKey: Equatable, Sendable { case play, pause, either }
    public var playKey: PlayKey { on == false ? .either : playing ? .pause : paused ? .play : .either }

    /// The play key went, and the TV hasn't said yet what came of it: the widget turns at once.
    public struct Turn: Sendable {
        public let playing: Bool, position: Double?, at: Date
        /// nil when it isn't known what played: then there is nothing to turn.
        public init?(_ s: DeskRemote, at: Date) {
            guard s.playKey != .either else { return nil }
            playing = !s.playing; position = s.position; self.at = at
        }
    }
    public mutating func apply(_ t: Turn, now: Date) {
        playing = t.playing; paused = !t.playing
        position = t.position.map { $0 + (t.playing ? max(0, now.timeIntervalSince(t.at)) : 0) }
    }

    // MARK: - the time

    /// Worth showing: something is on, and the TV said where it is.
    public var shownPosition: Double? { on == false ? nil : position.flatMap { $0 >= 0 && $0.isFinite ? $0 : nil } }
    public static func clock(_ t: Double) -> String {
        let s = Int(max(0, t)), h = s / 3600
        return h > 0 ? String(format: "%d:%02d:%02d", h, s % 3600 / 60, s % 60) : String(format: "%d:%02d", s / 60, s % 60)
    }

    /// Would a widget that was told `old` `ago` seconds ago show something else now? Time that simply
    /// went by is no news: the widget counts it itself.
    public func differs(from old: DeskRemote, ago: Double) -> Bool {
        var a = self, b = old
        a.seenAgo = nil; a.powerAgo = nil; a.position = nil
        b.seenAgo = nil; b.powerAgo = nil; b.position = nil
        if a != b || (position == nil) != (old.position == nil) { return true }
        guard let position, let was = old.position else { return false }
        return abs(position - (playing ? was + ago : was)) > 4
    }

    /// The level only as the TV said it; off, it says nothing.
    public var knownVolume: Int? { on == false ? nil : volume }
    public var level: String {
        knownVolume.map { muted ? (russian ? "Без звука" : "Muted") : "\($0) %" } ?? "…"
    }
}
