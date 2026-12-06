// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the network side of Kodi (JSON-RPC over HTTP), plain DLNA renderers (UPnP SOAP) and
/// Fire TV (adb shell) for NetTVHub. The requests and the reading of the answers are
/// KodiProto / DLNAProto / FireTVProto; this sends them and keeps what it learnt.
@MainActor
final class MediaTVDriver {
    enum Link: Equatable {
        case ready
        /// Kodi's web server wants its login (`wrong`: the kept one was refused).
        case login(wrong: Bool)
        /// The Fire TV shows "Allow USB debugging?".
        case allow
        /// No ADB port answers on the Fire TV: its ADB debugging is off.
        case adbOff
        /// adb isn't on this Mac.
        case noADB
        case down
    }

    let logins: KodiLoginStore
    private let defaults: UserDefaults
    private let locateADB: () -> String?
    private var adbClient: ADBClient?
    /// The Kodi whose login is being asked for, and whether a kept one was refused.
    private(set) var askingLogin: String?
    private(set) var loginWasWrong = false
    private(set) var nowPlaying: MediaNowPlaying?
    /// DLNA: what Flingport last told the renderer (for play / pause when it won't say its state).
    private var dlnaPlaying = false
    static let renderersKey = "dlnaRenderers", kodiPortsKey = "kodiPorts"

    init(defaults: UserDefaults = .standard, logins: KodiLoginStore = KeychainKodiLogins(),
         locateADB: @escaping () -> String? = { ADBLocator.find() }) {
        self.defaults = defaults
        self.logins = logins
        self.locateADB = locateADB
    }

    // MARK: - what was found

    func renderer(_ ip: String) -> DLNARenderer? {
        if let r = Self.pending[ip]?.renderer { remember(renderer: r, for: ip); Self.pending[ip]?.renderer = nil }
        return Self.saved(defaults, Self.renderersKey, as: [String: DLNARenderer].self)?[ip]
    }

    /// What a search learnt about a TV (its renderer's controls, Kodi's port), until the driver keeps it.
    static var pending: [String: Found] = [:]
    static func found(_ f: Found) { pending[f.tv.ip] = f }

    func remember(renderer: DLNARenderer, for ip: String) {
        var all = Self.saved(defaults, Self.renderersKey, as: [String: DLNARenderer].self) ?? [:]
        all[ip] = renderer
        if let d = try? JSONEncoder().encode(all) { defaults.set(d, forKey: Self.renderersKey) }
    }

    func kodiPort(_ ip: String) -> Int {
        if let p = Self.pending[ip]?.kodiPort { remember(kodiPort: p, for: ip); Self.pending[ip]?.kodiPort = nil }
        return (defaults.dictionary(forKey: Self.kodiPortsKey) as? [String: Int])?[ip] ?? KodiProto.defaultPort
    }

    func remember(kodiPort: Int, for ip: String) {
        var all = (defaults.dictionary(forKey: Self.kodiPortsKey) as? [String: Int]) ?? [:]
        all[ip] = kodiPort
        defaults.set(all, forKey: Self.kodiPortsKey)
    }

    func forget(_ ip: String) {
        var r = Self.saved(defaults, Self.renderersKey, as: [String: DLNARenderer].self) ?? [:]
        r[ip] = nil
        if let d = try? JSONEncoder().encode(r) { defaults.set(d, forKey: Self.renderersKey) }
        var k = (defaults.dictionary(forKey: Self.kodiPortsKey) as? [String: Int]) ?? [:]
        k[ip] = nil
        defaults.set(k, forKey: Self.kodiPortsKey)
        logins.remove(for: ip)
    }

    private static func saved<T: Decodable>(_ d: UserDefaults, _ key: String, as: T.Type) -> T? {
        d.data(forKey: key).flatMap { try? JSONDecoder().decode(T.self, from: $0) }
    }

    /// What the panel can show for this TV: a renderer without RenderingControl has no volume.
    func capabilities(_ tv: NetTV) -> NetTVCapabilities {
        var c = tv.kind.capabilities
        if tv.kind == .dlna, let r = renderer(tv.ip), r.rc.isEmpty { c.subtract([.volumeLevel, .volumeKeys]) }
        return c
    }

    /// Another TV was chosen.
    func selected(_ ip: String?) {
        nowPlaying = nil
        dlnaPlaying = false
        if askingLogin != ip { askingLogin = nil; loginWasWrong = false }
    }

    // MARK: - finding them (no state: NetTVHub.identify runs these off the main actor)

    struct Found: Sendable {
        var tv: NetTV
        var renderer: DLNARenderer?
        var kodiPort: Int?
    }

    /// Kodi's JSON-RPC on one of `ports`: the TV (named as Kodi names itself when it lets us in).
    nonisolated static func findKodi(ip: String, ports: [Int], auth: String?) async -> Found? {
        for port in ports {
            guard await NetTVNet.answers(ip, ports: [port], timeout: 0.8) else { continue }
            let url = "http://\(ip):\(port)/jsonrpc"
            let headers = auth.map { ["Authorization": $0] } ?? [:]
            guard let r = try? await MediaTVNet.post(url, body: KodiProto.request("JSONRPC.Ping"), headers: headers, timeout: 2),
                  let probe = KodiProto.probe(status: r.status, wwwAuthenticate: r.header("WWW-Authenticate"), body: r.text)
            else { continue }
            var tv = NetTV(kind: .kodi, ip: ip, name: "Kodi", model: "Kodi")
            if probe == .pong {
                let p = try? await MediaTVNet.post(url, body: KodiProto.request("Application.GetProperties", ["properties": ["name", "version"]]),
                                                   headers: headers, timeout: 2)
                let l = try? await MediaTVNet.post(url, body: KodiProto.request("XBMC.GetInfoLabels", ["labels": ["System.FriendlyName"]]),
                                                   headers: headers, timeout: 2)
                let n = KodiProto.names(properties: p.flatMap { try? KodiProto.result($0.text) },
                                        labels: l.flatMap { try? KodiProto.result($0.text) })
                tv.name = n.name
                tv.model = n.model
            }
            return Found(tv: tv, kodiPort: port)
        }
        return nil
    }

    /// The MediaRenderer at `ip`: at the description its SSDP answers name, else at the usual
    /// places. Only this address's own controls are taken.
    nonisolated static func findRenderer(ip: String, ssdp: [String], location: String? = nil) async -> DLNARenderer? {
        var urls = (location.map { [$0] } ?? []) + DLNAProto.locations(ssdp)   // the kept one first: the fast way
        for (port, path) in DLNAProto.knownDescriptions where await NetTVNet.answers(ip, ports: [port], timeout: 0.4) {
            urls.append("http://\(ip):\(port)\(path)")
        }
        // none of these is it (a renderer that answers only a search sent to it, or a kept one
        // that came back on a new port): a search sent to this address. A search of the network
        // doesn't wait for one where other descriptions answered.
        let searchAgain = urls.isEmpty || location != nil
        return await firstAt(urls, ip: ip, search: {
            guard searchAgain else { return [] }
            let answers = await Task.detached { NetTVNet.ssdp(targets: [DLNAProto.rendererST], timeout: 1.2, only: ip) }.value
            return DLNAProto.locations(answers.map(\.text))
        }, describe: { url in
            guard let x = try? await NetTVNet.text("GET", url, timeout: 2.5) else { return nil }
            return DLNAProto.describe(x, url: url).flatMap { DLNAProto.ownedBy($0, ip: ip) }
        })
    }

    /// The first description among `urls` (on `ip` only) that is a renderer; when none is,
    /// the ones `search` finds (not tried twice).
    nonisolated static func firstAt<R>(_ urls: [String], ip: String, search: () async -> [String],
                                       describe: (String) async -> R?) async -> R? {
        var seen = Set<String>()
        func first(_ list: [String]) async -> R? {
            for url in list where seen.insert(url).inserted {
                guard URL(string: url)?.host == ip, let r = await describe(url) else { continue }
                return r
            }
            return nil
        }
        if let r = await first(urls) { return r }
        return await first(await search())
    }

    /// A plain DLNA renderer as a TV of its own; Kodi's renderer becomes Kodi when its JSON-RPC
    /// answers; players on a PC, phone or NAS (and this Mac itself) are not listed.
    nonisolated static func findDLNA(ip: String, ssdp: [String], auth: String?) async -> Found? {
        if NetTVNet.localIPv4().contains(ip) { return nil }
        if await NetTVNet.answers(ip, ports: [8009], timeout: 0.4) { return nil }   // Cast: Flingport's usual way (as the PC)
        guard let r = await findRenderer(ip: ip, ssdp: ssdp) else { return nil }
        if DLNAProto.isKodi(maker: r.maker, model: r.model) {
            var ports = DLNAProto.presentationPort(r).map { [$0] } ?? []
            if !ports.contains(KodiProto.defaultPort) { ports.append(KodiProto.defaultPort) }
            if let k = await findKodi(ip: ip, ports: ports, auth: auth) { return k }
        }
        if DLNAProto.isSoftwarePlayer(maker: r.maker, model: r.model) { return nil }
        var tv = NetTV(kind: .dlna, ip: ip, name: r.name, model: r.label)
        tv.uuid = r.udn
        return Found(tv: tv, renderer: r)
    }

    /// A Fire TV: its DIAL description names Amazon; with `adb` (Add TV by IP), what the box
    /// itself says over ADB.
    nonisolated static func findFireTV(ip: String, ssdp: [String], adb: ADBClient?) async -> Found? {
        for text in ssdp where text.contains(FireTVProto.dialST) || text.lowercased().contains("amazon") {
            guard let loc = NetTVProto.header(text, "LOCATION"), URL(string: loc)?.host == ip,
                  let x = try? await NetTVNet.text("GET", loc, timeout: 2.5), let d = FireTVProto.describe(x) else { continue }
            return Found(tv: NetTV(kind: .firetv, ip: ip, name: d.name, model: d.model))
        }
        guard let adb, await NetTVNet.answers(ip, ports: [5555], timeout: 0.8) else { return nil }
        let model = await Task.detached { () -> String? in
            guard case .device = adb.reach(ip: ip, announce: ADBAnnounce()),
                  let r = try? adb.shell(ip, FireTVProto.propsCommand, timeout: 6), r.succeeded else { return nil }
            return FireTVProto.model(fromProps: r.stdout)
        }.value
        return model.map { Found(tv: NetTV(kind: .firetv, ip: ip, name: "Fire TV", model: $0)) }
    }

    func adb() -> ADBClient? {
        if let adbClient { return adbClient }
        guard let path = locateADB() else { return nil }
        let c = ADBClient(executable: path)
        adbClient = c
        return c
    }

    func kodiAuth(_ ip: String) -> String? {
        logins.login(for: ip).flatMap { KodiProto.authorization(user: $0.user, password: $0.password) }
    }

    // MARK: - connecting

    /// Is the TV there and does it let us in? `waiting`: the Fire TV asks "Allow?" on its screen.
    func connect(_ tv: NetTV, waiting: @escaping () -> Void) async -> Link {
        switch tv.kind {
        case .kodi:
            let had = logins.login(for: tv.ip) != nil
            let port = kodiPort(tv.ip)
            let url = "http://\(tv.ip):\(port)/jsonrpc"
            guard let r = try? await MediaTVNet.post(url, body: KodiProto.request("JSONRPC.Ping"),
                                                     headers: kodiAuth(tv.ip).map { ["Authorization": $0] } ?? [:], timeout: 2.5),
                  let probe = KodiProto.probe(status: r.status, wwwAuthenticate: r.header("WWW-Authenticate"), body: r.text)
            else { return .down }
            if probe == .login { askingLogin = tv.ip; loginWasWrong = had; return .login(wrong: had) }
            askingLogin = nil
            loginWasWrong = false
            return .ready
        case .dlna:
            let r = await Self.findRenderer(ip: tv.ip, ssdp: [], location: renderer(tv.ip)?.location)
            guard let r else { return .down }
            remember(renderer: r, for: tv.ip)                // many renderers take a new port on every start
            return .ready
        case .firetv:
            guard let c = adb() else { return .noADB }
            let ip = tv.ip
            let first = await Task.detached { c.reach(ip: ip, announce: ADBAnnounce()) }.value
            switch first {
            case .device: return .ready
            case .offline, .closed: return .adbOff
            case .unauthorized:
                waiting()
                for _ in 0..<40 {                            // the TV's question waits up to 2 min
                    try? await Task.sleep(for: .seconds(3))
                    let st = await Task.detached { c.stateNow(ip: ip) }.value
                    if st?.state == "device" { return .ready }
                    if st == nil { return .adbOff }
                }
                return .allow
            }
        default:
            return .down
        }
    }

    // MARK: - calls

    /// One Kodi call: its result. A 401 asks for the login again; a JSON-RPC error is "refused".
    @discardableResult
    func kodi(_ tv: NetTV, _ call: (String, [String: Any])) async throws -> Any {
        let auth = kodiAuth(tv.ip)
        let r = try await MediaTVNet.post("http://\(tv.ip):\(kodiPort(tv.ip))/jsonrpc", body: KodiProto.request(call.0, call.1),
                                          headers: auth.map { ["Authorization": $0] } ?? [:], timeout: 4)
        if r.status == 401 { askingLogin = tv.ip; loginWasWrong = auth != nil; throw NetTVNet.Refused(status: 401) }
        guard (200..<300).contains(r.status) else { throw NetTVNet.Refused(status: r.status) }
        do { return try KodiProto.result(r.text) } catch { throw NetTVNet.Refused(status: 200) }
    }

    private func ownRenderer(_ tv: NetTV) async throws -> DLNARenderer {
        if let r = renderer(tv.ip) { return r }
        guard let r = await Self.findRenderer(ip: tv.ip, ssdp: []) else { throw URLError(.cannotFindHost) }
        remember(renderer: r, for: tv.ip)
        return r
    }

    @discardableResult
    private func soap(_ url: String, _ call: (String, String)) async throws -> String {
        try await NetTVNet.text("POST", url, body: call.1, type: "text/xml; charset=\"utf-8\"", headers: ["SOAPACTION": call.0])
    }

    private func shell(_ tv: NetTV, _ command: String, timeout: TimeInterval = 8) async throws -> String {
        guard let c = adb() else { throw NetTVNet.Refused(status: 0) }
        let ip = tv.ip
        let r = try await Task.detached { try c.shell(ip, command, timeout: timeout) }.value
        guard r.succeeded else { throw URLError(.cannotConnectToHost) }
        return r.stdout + r.stderr
    }

    /// A key of the panel. Returns a line to show when this TV has no such key.
    func key(_ tv: NetTV, _ code: Int32) async throws -> String? {
        switch tv.kind {
        case .kodi:
            if let play = KodiProto.playPause(code) {
                let players = KodiProto.activePlayers(try await kodi(tv, ("Player.GetActivePlayers", [:])))
                for id in players { try await kodi(tv, ("Player.PlayPause", ["playerid": id, "play": play])) }
                return nil
            }
            guard let k = KodiProto.key(code) else { return nil }
            try await kodi(tv, k)
            return nil
        case .dlna:
            let r = try await ownRenderer(tv)
            if code == ATVKeyCode.volumeUp || code == ATVKeyCode.volumeDown || code == 164 {
                guard !r.rc.isEmpty else { return MediaTVText.noVolume }
                if code == 164 {
                    let m = DLNAProto.muted(try await soap(r.rc, DLNAProto.getMute(r)))
                    try await soap(r.rc, DLNAProto.setMute(r, !m))
                } else {
                    let now = NetTVProto.volumeOf(try await soap(r.rc, DLNAProto.getVolume(r))) ?? 0
                    try await soap(r.rc, DLNAProto.setVolume(r, now + (code == ATVKeyCode.volumeUp ? 2 : -2)))
                }
                return nil
            }
            if code == 89 || code == 90 { try await seek(tv, by: code == 89 ? -10 : 10); return nil }
            guard var action = DLNAProto.action(code) else { return nil }
            if action.isEmpty {
                let st = try? await soap(r.avt, DLNAProto.avt(r, "GetTransportInfo"))
                action = DLNAProto.toggle(state: st.flatMap(DLNAProto.transportState), lastPlaying: dlnaPlaying)
            }
            try await soap(r.avt, action == "Play" ? DLNAProto.play(r) : DLNAProto.avt(r, action))
            if action == "Play" { dlnaPlaying = true } else if action == "Pause" || action == "Stop" { dlnaPlaying = false }
            return nil
        case .firetv:
            guard let cmd = FireTVProto.keyCommand(code) else { return nil }
            _ = try await shell(tv, cmd)
            return nil
        default:
            return nil
        }
    }

    func seek(_ tv: NetTV, by seconds: Int) async throws {
        let r = try await ownRenderer(tv)
        let p = DLNAProto.position(try await soap(r.avt, DLNAProto.avt(r, "GetPositionInfo")))
        guard let pos = p.position else { return }
        try await soap(r.avt, DLNAProto.seek(r, to: DLNAProto.seekTarget(position: pos, by: seconds, duration: p.duration)))
    }

    func text(_ tv: NetTV, _ s: String) async throws -> String? {
        switch tv.kind {
        case .kodi:
            try await kodi(tv, KodiProto.text(s))
            return nil
        case .firetv:
            guard let c = adb() else { return MediaTVText.noADB }
            let ip = tv.ip
            let apk = Bundle.main.path(forResource: "tv-keyboard", ofType: "apk")
            return await Task.detached { () -> String? in
                do { try TVKeyboard.type(s, ip: ip, adb: c, apk: apk); return nil }
                catch TVKeyboard.Failure.failed(let reason) { return "The text didn't reach the TV: \(reason)" }
                catch { return NetTVText.noAnswer }
            }.value
        default:
            return NetTVText.noText
        }
    }

    /// An app of the panel's grid; a line to show when it isn't there.
    func launch(_ tv: NetTV, _ app: TVApp) async throws -> String? {
        switch tv.kind {
        case .firetv:
            for p in FireTVProto.packages(for: app.package) {
                guard let cmd = FireTVProto.launchCommand(p) else { continue }
                if !FireTVProto.launchFailed(try await shell(tv, cmd, timeout: 10)) { return nil }
            }
            return NetTVText.noApp
        case .kodi:
            guard let call = KodiProto.open(app.link) else { return NetTVText.noApp }
            try await kodi(tv, call)
            return nil
        default:
            return NetTVText.noApps
        }
    }

    /// A link to the TV; a line to show when it can't take it.
    func cast(_ tv: NetTV, _ url: String, kind: CastKind, title: String, mime: String) async throws -> String? {
        switch tv.kind {
        case .kodi:
            guard let call = KodiProto.open(url) else { return NetTVText.noLinks }
            try await kodi(tv, call)
        case .dlna:
            guard kind == .directMedia else { return MediaTVText.onlyFiles }
            let r = try await ownRenderer(tv)
            _ = try? await soap(r.avt, DLNAProto.avt(r, "Stop"))
            try await soap(r.avt, DLNAProto.setURI(r, url: url, title: title, mime: mime))
            try await soap(r.avt, DLNAProto.play(r))
            dlnaPlaying = true
        case .firetv:
            guard let cmd = FireTVProto.viewCommand(url, mime: kind == .directMedia ? mime : nil) else { return NetTVText.noLinks }
            if FireTVProto.viewFailed(try await shell(tv, cmd, timeout: 10)) { return NetTVText.noLinks }
        default:
            return NetTVText.noLinks
        }
        return nil
    }

    // MARK: - volume and what plays

    func readVolume(_ tv: NetTV) async -> TVVolume? {
        switch tv.kind {
        case .kodi:
            guard let v = KodiProto.volume(try? await kodi(tv, KodiProto.volumeQuery)) else { return nil }
            return TVVolume(level: v.level, max: 100, muted: v.muted)
        case .dlna:
            guard let r = renderer(tv.ip), !r.rc.isEmpty,
                  let x = try? await soap(r.rc, DLNAProto.getVolume(r)), let v = NetTVProto.volumeOf(x) else { return nil }
            let m = (try? await soap(r.rc, DLNAProto.getMute(r))).map(DLNAProto.muted) ?? false
            return TVVolume(level: v, max: 100, muted: m)
        default:
            return nil
        }
    }

    func setVolume(_ tv: NetTV, _ level: Int) async throws {
        switch tv.kind {
        case .kodi: try await kodi(tv, KodiProto.setVolume(level))
        case .dlna:
            let r = try await ownRenderer(tv)
            guard !r.rc.isEmpty else { return }
            try await soap(r.rc, DLNAProto.setVolume(r, level))
        default: break
        }
    }

    /// Asks what plays now; true when the line changed.
    @discardableResult
    func refreshNowPlaying(_ tv: NetTV) async -> Bool {
        var next: MediaNowPlaying?
        switch tv.kind {
        case .kodi:
            if let players = try? await kodi(tv, ("Player.GetActivePlayers", [:])), let id = KodiProto.activePlayers(players).first {
                let item = try? await kodi(tv, KodiProto.itemQuery(player: id))
                let progress = try? await kodi(tv, KodiProto.progressQuery(player: id))
                next = KodiProto.nowPlaying(item: item, progress: progress, base: "http://\(tv.ip):\(kodiPort(tv.ip))")
            }
        case .dlna:
            if let r = renderer(tv.ip), let x = try? await soap(r.avt, DLNAProto.avt(r, "GetPositionInfo")) {
                let p = DLNAProto.position(x)
                let st = (try? await soap(r.avt, DLNAProto.avt(r, "GetTransportInfo"))).flatMap(DLNAProto.transportState)
                if let st, st != "STOPPED", st != "NO_MEDIA_PRESENT" || p.position != nil {
                    next = MediaNowPlaying(title: p.title.isEmpty ? "Playing" : p.title, position: p.position,
                                           duration: p.duration, playing: st == "PLAYING")
                    dlnaPlaying = st == "PLAYING"
                }
            }
        default:
            break
        }
        guard next != nowPlaying else { return false }
        nowPlaying = next
        return true
    }
}

/// Port: plain HTTP for Kodi, keeping the status and headers of an error answer (a 401 with
/// Kodi's realm means "log in", not "not Kodi"). No redirects, no proxy, no cache.
enum MediaTVNet {
    struct Answer: Sendable {
        let status: Int
        let headers: [String: String]
        let text: String
        func header(_ name: String) -> String? {
            headers.first { $0.key.caseInsensitiveCompare(name) == .orderedSame }?.value
        }
    }

    static func post(_ url: String, body: String, headers: [String: String] = [:], timeout: TimeInterval) async throws -> Answer {
        guard let u = URL(string: url) else { throw URLError(.badURL) }
        var req = URLRequest(url: u, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        req.httpMethod = "POST"
        req.httpBody = Data(body.utf8)
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        for (k, v) in headers { req.setValue(v, forHTTPHeaderField: k) }
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = timeout
        cfg.timeoutIntervalForResource = timeout + 2
        cfg.connectionProxyDictionary = [:]
        let session = URLSession(configuration: cfg, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        let (data, resp) = try await session.data(for: req)
        let http = resp as? HTTPURLResponse
        var h: [String: String] = [:]
        for (k, v) in http?.allHeaderFields ?? [:] { h["\(k)"] = "\(v)" }
        return Answer(status: http?.statusCode ?? 0, headers: h, text: String(decoding: data.prefix(1 << 20), as: UTF8.self))
    }

    private final class NoRedirect: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
            completionHandler(nil)
        }
    }
}

/// The lines of Kodi / DLNA / Fire TV, in one place for L10n.
public enum MediaTVText {
    public static let kodiLogin = "Kodi asks for its web server login."
    public static let kodiWrongLogin = "Kodi didn't take this login — check it in Kodi: Settings → Services → Control."
    public static let noVolume = "This TV doesn't change its volume over the network."
    public static let onlyFiles = "A DLNA TV plays files and direct links to video or music, not web pages."
    public static let allowADB = "Allow USB debugging on the Fire TV screen."
    public static let adbOff = FireTVProto.adbHint
    public static let noADB = "Fire TV is driven over ADB, and adb isn't installed — install it in the Tools tab."
    public static let noPower = "This one can't be turned on or off over the network."

    static let all: Set<String> = [kodiLogin, kodiWrongLogin, noVolume, onlyFiles, allowADB, adbOff, noADB, noPower]
}
