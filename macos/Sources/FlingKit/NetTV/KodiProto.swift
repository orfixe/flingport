// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Kodi (LibreELEC, OSMC, a PC) over its JSON-RPC web server, port 8080 by default — the
/// same requests as desktop/fling_nettv.py (kodi_*). Nothing here touches the network:
/// MediaTVDriver sends what these build and hands back what Kodi answered.
public enum KodiProto {
    public static let defaultPort = 8080
    public static let youtubePlugin = "plugin://plugin.video.youtube/play/?video_id="

    public enum Failure: Error, Equatable {
        /// Not a JSON-RPC answer at all (another web server on the port).
        case notJSONRPC
        /// Kodi answered with an error object.
        case error(String)
    }

    // MARK: - requests

    /// One JSON-RPC 2.0 request (keys sorted, so equal calls give equal text).
    public static func request(_ method: String, _ params: [String: Any] = [:], id: Int = 1) -> String {
        NetTVProto.jsonText(["jsonrpc": "2.0", "id": id, "method": method, "params": params])
    }

    /// `Authorization` for Kodi's web server login; nil without one.
    public static func authorization(user: String, password: String) -> String? {
        guard !user.isEmpty || !password.isEmpty else { return nil }
        return "Basic " + Data("\(user):\(password)".utf8).base64EncodedString()
    }

    // MARK: - answers

    /// The `result` of an answer. Throws `.notJSONRPC` for anything else, `.error` for Kodi's error.
    public static func result(_ text: String) throws -> Any {
        guard let m = NetTVProto.json(text) as? [String: Any], m["result"] != nil || m["error"] != nil else {
            throw Failure.notJSONRPC
        }
        if let e = m["error"], !(e is NSNull) {
            let msg = (e as? [String: Any]).map { NetTVProto.str($0, "message") } ?? "\(e)"
            throw Failure.error(msg.isEmpty ? "error" : msg)
        }
        return m["result"] ?? NSNull()
    }

    public enum Probe: Equatable, Sendable {
        /// JSONRPC.Ping answered "pong".
        case pong
        /// Kodi's web server wants its login (HTTP 401 with Kodi's realm).
        case login
    }

    /// What a JSONRPC.Ping got back: Kodi, Kodi asking for a login, or not Kodi (nil).
    public static func probe(status: Int, wwwAuthenticate: String?, body: String) -> Probe? {
        if status == 401 {
            let realm = (wwwAuthenticate ?? "").lowercased()
            return realm.contains("kodi") || realm.contains("xbmc") ? .login : nil
        }
        guard (200..<300).contains(status), let r = try? result(body) as? String else { return nil }
        return r == "pong" ? .pong : nil
    }

    /// (name, model) from Application.GetProperties [name, version] and XBMC.GetInfoLabels
    /// [System.FriendlyName]; "Kodi" when it says nothing.
    public static func names(properties: Any?, labels: Any?) -> (name: String, model: String) {
        let p = NetTVProto.obj(properties)
        var model = "Kodi"
        if !p.isEmpty {
            let v = NetTVProto.obj(p["version"])
            let app = NetTVProto.str(p, "name").trimmingCharacters(in: .whitespaces)
            let ver = [NetTVProto.str(v, "major"), NetTVProto.str(v, "minor")].filter { !$0.isEmpty }.joined(separator: ".")
            model = [app.isEmpty ? "Kodi" : app, ver].filter { !$0.isEmpty }.joined(separator: " ")
        }
        let friendly = NetTVProto.str(NetTVProto.obj(labels), "System.FriendlyName").trimmingCharacters(in: .whitespaces)
        return (friendly.isEmpty ? "Kodi" : friendly, model)
    }

    // MARK: - remote

    /// The panel's key (Android key code) → the call, nil when Kodi has no such key.
    /// Play / pause go through `playPause` (they need the active player).
    public static func key(_ code: Int32) -> (method: String, params: [String: Any])? {
        switch code {
        case 19: return ("Input.Up", [:])
        case 20: return ("Input.Down", [:])
        case 21: return ("Input.Left", [:])
        case 22: return ("Input.Right", [:])
        case 23, 66: return ("Input.Select", [:])
        case 4, 111: return ("Input.Back", [:])
        case 3: return ("Input.Home", [:])
        case 82, 176: return ("Input.ContextMenu", [:])
        case 165: return ("Input.Info", [:])
        case 24: return ("Application.SetVolume", ["volume": "increment"])
        case 25: return ("Application.SetVolume", ["volume": "decrement"])
        case 164: return ("Application.SetMute", ["mute": "toggle"])
        default:
            guard let a = action(code) else { return nil }
            return ("Input.ExecuteAction", ["action": a])
        }
    }

    static func action(_ code: Int32) -> String? {
        switch code {
        case 67: return "backspace"
        case 86: return "stop"
        case 89: return "stepback"          // the panel's seek back / forward (⇧← →)
        case 90: return "stepforward"
        case 87: return "skipnext"
        case 88: return "skipprevious"
        case 166: return "channelup"
        case 167: return "channeldown"
        case 175: return "showsubtitles"
        default: return NetTVProto.digit(code).map { "number\($0)" }
        }
    }

    /// Play / pause keys: Player.PlayPause's `play` ("toggle", true, false); nil for other keys.
    public static func playPause(_ code: Int32) -> Any? {
        switch code {
        case 85: return "toggle"
        case 126: return true
        case 127: return false
        default: return nil
        }
    }

    /// The player ids in a Player.GetActivePlayers result, video first.
    public static func activePlayers(_ result: Any?) -> [Int] {
        let list: [[String: Any]] = (result as? [Any] ?? []).map { NetTVProto.obj($0) }
        let withID = list.filter { $0["playerid"] is NSNumber }
        let sorted = withID.filter { NetTVProto.str($0, "type") == "video" } + withID.filter { NetTVProto.str($0, "type") != "video" }
        return sorted.map { NetTVProto.num($0, "playerid", 0) }
    }

    public static func text(_ s: String) -> (String, [String: Any]) { ("Input.SendText", ["text": s, "done": false]) }

    /// A link → the call that opens it: YouTube through Kodi's YouTube add-on, a stream or a file
    /// in Kodi's player, an add-on id; nil for anything else.
    public static func open(_ link: String) -> (method: String, params: [String: Any])? {
        let l = link.trimmingCharacters(in: .whitespacesAndNewlines)
        let s = l.lowercased()
        if s.contains("youtube") || s.contains("youtu.be"), let id = NetTVProto.youtubeID(l) {
            return ("Player.Open", ["item": ["file": youtubePlugin + id]])
        }
        if l.range(of: "^(?:https?|plugin|smb|nfs|rtsp|rtmp)://\\S+$", options: [.regularExpression, .caseInsensitive]) != nil {
            return ("Player.Open", ["item": ["file": l]])
        }
        if NetTVProto.matches(l, "(?:plugin|script|service)\\.[\\w.\\-]{1,120}") {
            return ("Addons.ExecuteAddon", ["addonid": l])
        }
        return nil
    }

    // MARK: - volume

    public static let volumeQuery: (String, [String: Any]) = ("Application.GetProperties", ["properties": ["volume", "muted"]])

    /// (level 0–100, muted) from Application.GetProperties [volume, muted].
    public static func volume(_ result: Any?) -> (level: Int, muted: Bool)? {
        let p = NetTVProto.obj(result)
        guard p["volume"] is NSNumber else { return nil }
        return (max(0, min(100, NetTVProto.num(p, "volume", 0))), NetTVProto.bool(p, "muted"))
    }

    public static func setVolume(_ level: Int) -> (String, [String: Any]) {
        ("Application.SetVolume", ["volume": max(0, min(100, level))])
    }

    // MARK: - now playing

    public static func itemQuery(player: Int) -> (String, [String: Any]) {
        ("Player.GetItem", ["playerid": player, "properties": ["title", "artist", "showtitle", "season", "episode", "thumbnail", "file"]])
    }

    public static func progressQuery(player: Int) -> (String, [String: Any]) {
        ("Player.GetProperties", ["playerid": player, "properties": ["time", "totaltime", "speed"]])
    }

    /// Seconds in a Kodi time object ({hours, minutes, seconds, milliseconds}); nil when too long to count.
    public static func seconds(_ t: Any?) -> Int? {
        let o = NetTVProto.obj(t)
        guard o["hours"] != nil || o["minutes"] != nil || o["seconds"] != nil else { return nil }
        return NetTVProto.seconds(hours: NetTVProto.num(o, "hours", 0), minutes: NetTVProto.num(o, "minutes", 0),
                                  seconds: NetTVProto.num(o, "seconds", 0))
    }

    /// What Kodi plays, from Player.GetItem and Player.GetProperties; nil when nothing is named.
    /// `base` is "http://ip:port" (the cover comes from Kodi's own /image/).
    public static func nowPlaying(item: Any?, progress: Any?, base: String) -> MediaNowPlaying? {
        let it = NetTVProto.obj(NetTVProto.obj(item)["item"])
        var title = NetTVProto.str(it, "title").trimmingCharacters(in: .whitespaces)
        if title.isEmpty, let label = it["label"] as? String { title = label.trimmingCharacters(in: .whitespaces) }
        if title.isEmpty {
            let file = NetTVProto.str(it, "file")
            title = URL(string: file)?.lastPathComponent.removingPercentEncoding ?? ""
            if file.hasPrefix(youtubePlugin) { title = "YouTube" }
        }
        guard !title.isEmpty else { return nil }
        var sub = NetTVProto.str(it, "showtitle")
        if sub.isEmpty, let artists = it["artist"] as? [Any] {
            sub = artists.compactMap { $0 as? String }.joined(separator: ", ")
        }
        let season = NetTVProto.num(it, "season", -1), episode = NetTVProto.num(it, "episode", -1)
        if !sub.isEmpty, season > 0, episode > 0 { sub += " · S\(season)E\(episode)" }
        let p = NetTVProto.obj(progress)
        let thumb = NetTVProto.str(it, "thumbnail")
        let art = thumb.isEmpty ? nil : URL(string: base + "/image/" + NetTVProto.enc(thumb))
        return MediaNowPlaying(title: title, subtitle: sub, position: seconds(p["time"]),
                               duration: seconds(p["totaltime"]).flatMap { $0 > 0 ? $0 : nil },
                               playing: p["speed"] == nil ? nil : NetTVProto.num(p, "speed", 0) != 0,
                               artwork: art)
    }
}

/// Port: what a Kodi or a DLNA renderer says it plays, for the line under the remote.
public struct MediaNowPlaying: Equatable, Sendable {
    public var title: String
    public var subtitle: String
    /// Seconds in, and the length, when known.
    public var position: Int?
    public var duration: Int?
    /// nil when the player didn't say.
    public var playing: Bool?
    public var artwork: URL?

    public init(title: String, subtitle: String = "", position: Int? = nil, duration: Int? = nil,
                playing: Bool? = nil, artwork: URL? = nil) {
        self.title = title; self.subtitle = subtitle; self.position = position
        self.duration = duration; self.playing = playing; self.artwork = artwork
    }

    /// "1:05 / 42:10" (hours only when needed), "" when the position is unknown.
    public var timeLine: String {
        guard let position else { return "" }
        let pos = Self.clock(position)
        return duration.map { "\(pos) / \(Self.clock($0))" } ?? pos
    }

    public static func clock(_ s: Int) -> String {
        let s = max(0, s)
        let h = s / 3600, m = (s % 3600) / 60, sec = s % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, sec) : String(format: "%d:%02d", m, sec)
    }
}
