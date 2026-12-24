// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the TV or receiver behind a box, over its own network remote (android TvAudio's
/// `Via.network`). A box that doesn't pass its volume keys on over HDMI-CEC can't make the TV
/// louder; when the TV at CEC address 0 (or the receiver at 5) is one the Mac already knows on
/// the network, its own remote takes the volume — without choosing that TV in the panel.
///
/// Which one: the maker its CEC vendor id names (Samsung, LG, Philips, Panasonic, else a Roku
/// TV or a UPnP renderer of that maker), and when FlingPort knows several of that maker, the
/// one whose name is the name the TV gives itself over CEC. None, or several alike: nothing —
/// the chain stays as HDMI-CEC alone decides it. Pure: `BehindBoxTests` checks the choices.
public enum BehindBox {
    /// How the volume reaches it.
    public enum Way: String, Sendable {
        /// A Samsung: its UPnP RenderingControl (port 9197), no "Allow?" on the TV.
        case samsung
        /// An LG with a key FlingPort already has (it never asks "Allow?" for this).
        case webos
        case philips
        /// A Panasonic: RenderingControl on its port 55000.
        case viera
        /// A Roku TV: its volume keys only (it says no level).
        case roku
        /// Any other UPnP MediaRenderer with a RenderingControl (a Sony TV, an AV receiver).
        case upnp
    }

    /// A TV or receiver FlingPort knows on the network.
    public struct Candidate: Equatable, Sendable {
        public var host: String
        public var name: String
        /// Maker, model and the like, to match a CEC maker in.
        public var about: String
        public var way: Way
        /// Philips: the JointSpace API version. LG: the id its key is kept under; Samsung: its
        /// remote token's key (`SamsungTV.tokenKey`).
        public var api = 1
        public var keyID = ""

        public init(host: String, name: String, about: String = "", way: Way) {
            self.host = host; self.name = name; self.about = about; self.way = way
        }
    }

    /// Look at all: a box (not an Android TV set itself) that doesn't pass its keys on over
    /// HDMI-CEC, and whose sound goes over HDMI (not to a speaker of its own).
    public static func wanted(_ cec: CECVolume) -> Bool {
        !cec.selfIsTV && cec.forwarding != true && !(cec.output?.external ?? false)
    }

    /// The known TVs and renderers as candidates. LGs only with a key kept for them; Kodi,
    /// Fire TV and renderers without RenderingControl never.
    public static func candidates(samsung: [SamsungTV], netTVs: [NetTV], renderer: (String) -> DLNARenderer?,
                                  webosKeys: [String: String]) -> [Candidate] {
        var out = samsung.map { tv in
            var c = Candidate(host: tv.ip, name: tv.name, about: "Samsung \(tv.model)", way: .samsung)
            c.keyID = tv.tokenKey
            return c
        }
        for tv in netTVs {
            var c = Candidate(host: tv.ip, name: tv.name, about: "\(tv.kind.maker) \(tv.model)", way: .upnp)
            switch tv.kind {
            case .webos:
                guard let id = NetTVProto.webosKeyIDs(tv).first(where: { !(webosKeys[$0] ?? "").isEmpty }) else { continue }
                c.way = .webos; c.keyID = id
            case .philips: c.way = .philips; c.api = tv.api
            case .viera: c.way = .viera
            case .roku: c.way = .roku
            case .dlna:
                guard let r = renderer(tv.ip), !r.rc.isEmpty else { continue }
                c.about = "\(r.maker) \(r.model) \(r.name) \(tv.model)"
            case .kodi, .firetv, .vizio, .bravia, .vidaa: continue
            }
            out.append(c)
        }
        return out
    }

    /// The TV behind the box `box`: of the maker its CEC names (`maker`, `AudioChain.tvMaker`).
    public static func tv(maker: String?, cecName: String?, box: String, in all: [Candidate]) -> Candidate? {
        guard let maker else { return nil }
        let others = all.filter { $0.host != box }
        let own: Way? = switch maker {
        case "Samsung": .samsung
        case "LG": .webos
        case "Philips": .philips
        case "Panasonic": .viera
        default: nil
        }
        var pick = others.filter { $0.way == own }
        if pick.isEmpty { pick = others.filter { $0.way == .roku && made(by: maker, $0) } }       // a Roku TV of that maker
        if pick.isEmpty { pick = others.filter { $0.way == .upnp && made(by: maker, $0) } }       // its plain RenderingControl
        return one(pick, cecName)
    }

    /// The receiver / soundbar behind the box: a UPnP renderer of its maker (or, with no maker
    /// said, of the name it gives itself over CEC), not the box and not its TV.
    public static func receiver(maker: String?, cecName: String?, box: String, tv: String?,
                                in all: [Candidate]) -> Candidate? {
        let others = all.filter { $0.host != box && $0.host != tv && $0.way == .upnp }
        if let maker { return one(others.filter { made(by: maker, $0) }, cecName) }
        guard let n = cecName, !AudioChain.plainName(n) else { return nil }
        return one(others.filter { same($0.name, n) }, nil)
    }

    /// One of them; several: the one named as over CEC; else none.
    private static func one(_ list: [Candidate], _ cecName: String?) -> Candidate? {
        if list.count == 1 { return list[0] }
        guard list.count > 1, let n = cecName, !AudioChain.plainName(n) else { return nil }
        let named = list.filter { same($0.name, n) }
        return named.count == 1 ? named[0] : nil
    }

    private static func made(by maker: String, _ c: Candidate) -> Bool {
        "\(c.about) \(c.name)".range(of: maker, options: .caseInsensitive) != nil
    }

    /// The same name, give or take what one adds ("[TV] Demo Room" / "Demo Room").
    static func same(_ a: String, _ b: String) -> Bool {
        let x = a.trimmingCharacters(in: .whitespaces).lowercased(), y = b.trimmingCharacters(in: .whitespaces).lowercased()
        guard !x.isEmpty, !y.isEmpty else { return false }
        return x == y || x.contains(y) || y.contains(x)
    }
}

/// Port: a Samsung's own remote (WebSocket) for its volume keys, when RenderingControl won't
/// set its level. Only with a token the TV gave before; `pair` asks the TV ("Allow?").
@MainActor
public protocol SamsungVolumeKeys: AnyObject {
    var onChange: (() -> Void)? { get set }
    /// The TV at `host` would take its keys without asking.
    func hasToken(_ tokenKey: String, host: String) -> Bool
    /// One key (KEY_VOLUP / KEY_VOLDOWN / KEY_MUTE); false: no link to that TV.
    func press(_ key: String, host: String, tokenKey: String) async -> Bool
    func pair(host: String, tokenKey: String, name: String)
    /// The TV shows "Allow?" for this Mac now.
    func asking(_ host: String) -> Bool
}

/// The real one: a SamsungRemote of its own (the panel's stays with the chosen TV), tokens
/// where the Samsung remote keeps them.
@MainActor
final class SamsungKeyLink: SamsungVolumeKeys {
    var onChange: (() -> Void)?
    private let tokens: SamsungTokenStore
    private let remote: SamsungRemote

    init(tokens: SamsungTokenStore = SamsungTokens.standard) {
        self.tokens = tokens
        remote = SamsungRemote(tokens: tokens)
        remote.onState = { [weak self] _ in self?.onChange?() }
    }

    func hasToken(_ tokenKey: String, host: String) -> Bool { !(tokens.kept(for: tv(host, tokenKey, "")).key ?? "").isEmpty }

    func press(_ key: String, host: String, tokenKey: String) async -> Bool {
        guard hasToken(tokenKey, host: host) else { return false }          // never "Allow?" from a key
        if remote.tv?.ip != host || [.off, .error, .denied].contains(remote.state) {
            remote.connect(tv(host, tokenKey, ""), asking: .never)
        }
        for _ in 0..<40 where remote.state != .ready {
            if [.error, .denied].contains(remote.state) { return false }
            try? await Task.sleep(for: .milliseconds(100))
        }
        return remote.key(key)
    }

    func pair(host: String, tokenKey: String, name: String) {
        remote.connect(tv(host, tokenKey, name))
    }

    func asking(_ host: String) -> Bool { remote.tv?.ip == host && remote.state == .waiting }

    private func tv(_ host: String, _ tokenKey: String, _ name: String) -> SamsungTV {
        SamsungTV(ip: host, name: name, model: "", mac: tokenKey == host ? "" : tokenKey)
    }
}

/// Port: the volume of a TV / receiver behind the box (`BehindBox.Candidate`), over its own
/// network remote: its level read and set, − / 🔇 / +. Nothing but the volume goes there, and
/// the TV chosen in the panel stays chosen. One request at a time per TV, the newest level last
/// (a drag asks many times).
///
/// RenderingControl may read the level and refuse to set it (many Samsung Tizen sets answer
/// SetVolume with UPnP fault 501 outside a DLNA session): that is remembered per TV for the
/// session. A Samsung then steps KEY_VOLUP / KEY_VOLDOWN over its own remote when it gave this
/// Mac a token; without one its level is only shown (`canSet` false) until it is allowed.
@MainActor
public final class BehindBoxVolume {
    /// One HTTP request (tests catch them; nothing in the tests reaches a real TV).
    public struct Request: Equatable, Sendable {
        public var method: String, url: String, body: String?, type: String?, headers: [String: String]
    }

    /// host → its level (0–100) and mute, as it said last.
    public private(set) var levels: [String: TVVolume] = [:]
    var onChange: (() -> Void)?

    private let send: (Request) async throws -> String
    private let findRenderer: (String) async -> DLNARenderer?
    private let keys: (_ id: String, _ host: String) -> KeptTVKey
    private var renderers: [String: DLNARenderer] = [:]
    private var philipsRange: [String: (Int, Int)] = [:]
    private var wanted: [String: Int] = [:]
    private var busy: Set<String> = []
    private var readAt: [String: Date] = [:]
    private var lg: WebOSSession?
    /// Asked and no level came (this long at most): its keys, not "…".
    private var silent: Set<String> = []
    private var firstAnswer: [String: Task<Void, Never>] = [:]
    private var misses: [String: Int] = [:]
    var answerWait: Duration = .seconds(6)
    /// The LG's socket closes when nobody asked for a while (the panel's block asks every 8 s).
    private var lgIdle: Task<Void, Never>?
    var lgIdleAfter: Duration = .seconds(20)
    /// RenderingControl refused SetVolume here (this session).
    private var upnpSetFails: Set<String> = []
    /// A Samsung's SetVolume was tried once with the level it has (nothing changes).
    private var probed: Set<String> = []
    /// What the TV said last / where the key steps have taken it (not the slider's wish).
    private var real: [String: Int] = [:]
    /// What each TV itself said last and when (`levels` may be the slider's wish on its way).
    private var said: [String: (volume: TVVolume, at: Date)] = [:]
    static let freshFor: TimeInterval = 1          // as on the PC
    private let samsungKeys: SamsungVolumeKeys
    private let stepGap: Duration

    init(send: ((Request) async throws -> String)? = nil,
         findRenderer: ((String) async -> DLNARenderer?)? = nil,
         webosKeys: (() -> [String: String])? = nil,
         samsungKeys: SamsungVolumeKeys? = nil, stepGap: Duration = .milliseconds(90)) {
        self.samsungKeys = samsungKeys ?? SamsungKeyLink()
        self.stepGap = stepGap
        self.send = send ?? { r in
            try await NetTVNet.text(r.method, r.url, body: r.body, type: r.type, headers: r.headers, timeout: 3)
        }
        self.findRenderer = findRenderer ?? { ip in await MediaTVDriver.findRenderer(ip: ip, ssdp: []) }
        self.keys = webosKeys.map { all in { id, _ in KeptTVKey(key: all()[id]) } } ?? { NetTVHub.savedWebOSKey($0, host: $1) }
        self.samsungKeys.onChange = { [weak self] in self?.onChange?() }
    }

    /// Its level can be set from here (else it is only shown). Not known yet counts as yes.
    public func canSet(_ c: BehindBox.Candidate) -> Bool {
        switch c.way {
        case .samsung: return !upnpSetFails.contains(c.host) || samsungKeys.hasToken(c.keyID, host: c.host)
        case .upnp, .viera: return !upnpSetFails.contains(c.host)
        case .philips, .webos, .roku: return true
        }
    }

    /// Its level was never read and may still come.
    public func unread(_ c: BehindBox.Candidate) -> Bool {
        c.way != .roku && levels[c.host] == nil && !silent.contains(c.host)
    }

    /// Its level is the TV's word of the last seconds, or one on its way: a step may start from it.
    /// An LG with its socket open tells every change itself.
    func isFresh(_ c: BehindBox.Candidate) -> Bool {
        if wanted[c.host] != nil || busy.contains(c.host) { return true }
        if c.way == .webos, let lg, lg.host == c.host, lg.state == .ready { return said[c.host].map { $0.at != .distantPast } ?? false }
        return said[c.host].map { abs(Date().timeIntervalSince($0.at)) < Self.freshFor } ?? false
    }

    /// For tests: nothing read before counts for a step.
    func levelsAreOld() {
        for (host, s) in said { said[host] = (s.volume, .distantPast) }
        readAt = [:]
    }

    private func told(_ host: String, _ v: TVVolume) { said[host] = (v, Date()) }

    /// Something is still on its way to a TV.
    var isSending: Bool { !busy.isEmpty }

    /// Another TV was chosen: a rise by keys still going on stops where it is.
    func stopSending() { wanted = [:] }

    private func noLevel(_ host: String) {
        guard levels[host] == nil, silent.insert(host).inserted else { return }
        onChange?()
    }

    /// A Samsung that could be allowed to take its volume keys (no token yet).
    public func canPair(_ c: BehindBox.Candidate) -> Bool { c.way == .samsung && !samsungKeys.hasToken(c.keyID, host: c.host) }

    /// Starts the Samsung's own pairing: the TV shows "Allow?"; once allowed, its keys set the level.
    public func pair(_ c: BehindBox.Candidate) {
        guard c.way == .samsung else { return }
        samsungKeys.pair(host: c.host, tokenKey: c.keyID, name: c.name)
    }

    public func asking(_ c: BehindBox.Candidate) -> Bool { c.way == .samsung && samsungKeys.asking(c.host) }

    /// The chosen Samsung's remote is open already: its key goes there, no second connection. False: not open.
    var openRemote: ((_ host: String, _ key: String) -> Bool)?

    private func press(_ key: String, host: String, tokenKey: String) async -> Bool {
        if openRemote?(host, key) == true { return true }
        return await samsungKeys.press(key, host: host, tokenKey: tokenKey)
    }

    /// The Samsung goes by its keys: RenderingControl refused and it gave this Mac a token.
    private func byKeys(_ c: BehindBox.Candidate) -> Bool {
        c.way == .samsung && upnpSetFails.contains(c.host) && samsungKeys.hasToken(c.keyID, host: c.host)
    }

    /// Reads its level (not more often than every 4 s unless `force`).
    public func refresh(_ c: BehindBox.Candidate, force: Bool = false) async {
        if !force, let at = readAt[c.host], Date().timeIntervalSince(at) < 4 { return }
        guard !busy.contains(c.host) else { return }
        readAt[c.host] = Date()
        if unread(c), firstAnswer[c.host] == nil {
            let host = c.host, limit = answerWait
            firstAnswer[host] = Task { [weak self] in
                try? await Task.sleep(for: limit)
                self?.firstAnswer[host] = nil
                self?.noLevel(host)
            }
        }
        var got: TVVolume?
        switch c.way {
        case .samsung, .viera, .upnp:
            guard let r = await rc(c) else { break }
            // the mute first: nothing between the level read and the same level set below
            let said = (try? await soap(r.rc, DLNAProto.getMute(r))).map(DLNAProto.muted), m = said ?? false
            if let x = try? await soap(r.rc, DLNAProto.getVolume(r)), let v = DLNAProto.percent(x, r) {
                got = TVVolume(level: v, max: 100, muted: m, muteSaid: said != nil)
                real[c.host] = v
                // a Samsung: may it be set? Asked once with the level it has, so nothing moves
                // (not while muted: a level can bring the sound back)
                if c.way == .samsung, !m, probed.insert(c.host).inserted {
                    do { try await soap(r.rc, DLNAProto.setVolume(r, v)) } catch is NetTVNet.Refused { refused(c) } catch {}
                }
            }
        case .philips:
            if let x = try? await send(Request(method: "GET", url: philips(c) + "audio/volume", body: nil, type: nil, headers: [:])),
               let v = NetTVProto.philipsVolume(x) {
                philipsRange[c.host] = (v.min, v.max)
                got = TVVolume(level: v.level, max: 100, muted: v.muted)
            }
        case .webos:
            session(c)
            return                                    // the TV tells its level itself (onVolume)
        case .roku:
            return
        }
        guard wanted[c.host] == nil, !busy.contains(c.host) else { return }   // not over a level asked since
        if got == nil {                               // one lost answer: the last level stays
            misses[c.host, default: 0] += 1
            if levels[c.host] != nil, misses[c.host, default: 0] < 2 { return }
            if levels[c.host] != nil { levels[c.host] = nil; onChange?() }
            noLevel(c.host)
            return
        }
        misses[c.host] = 0
        if let got { told(c.host, got) }
        silent.remove(c.host)
        if levels[c.host] != got { levels[c.host] = got; onChange?() }
    }

    /// One press of − / + in percent: 2, and never less than one step of the TV's own scale (a
    /// renderer that counts to 20 moves by 5).
    public func step(_ c: BehindBox.Candidate) -> Int {
        guard [.samsung, .viera, .upnp].contains(c.way), let top = renderers[c.host]?.volumeTop, top < 50 else { return 2 }
        return Int((100 / Double(top)).rounded(.up))
    }

    /// The slider moved: 0–100.
    public func set(_ c: BehindBox.Candidate, _ level: Int) {
        let v = max(0, min(100, level))
        guard c.way == .webos || (c.way != .roku && canSet(c)) else { return }   // only shown: the knob stays true
        if let old = levels[c.host] { levels[c.host] = TVVolume(level: v, max: 100, muted: old.muted); onChange?() }
        if c.way == .webos { session(c).call(NetTVProto.uriSetVolume, ["volume": v]); return }
        guard c.way != .roku, canSet(c) else { return }
        wanted[c.host] = v
        guard !busy.contains(c.host) else { return }
        busy.insert(c.host)
        Task { await self.drain(c) }
    }

    /// The newest level asked, one request at a time; then what the TV really has.
    private func drain(_ c: BehindBox.Candidate) async {
        var sent: Int?, failed = false
        while let w = wanted[c.host], w != sent {
            sent = w
            do { try await put(c, w) } catch { failed = true; break }
        }
        wanted[c.host] = nil
        busy.remove(c.host)
        // not taken: what the TV said before, not the wish
        if failed, let old = said[c.host]?.volume, levels[c.host] != old { levels[c.host] = old; onChange?() }
        await refresh(c, force: true)
    }

    private func put(_ c: BehindBox.Candidate, _ v: Int) async throws {
        switch c.way {
        case .samsung, .viera, .upnp:
            if !upnpSetFails.contains(c.host) {
                guard let r = await rc(c) else { throw URLError(.cannotFindHost) }
                do {
                    try await soap(r.rc, DLNAProto.setVolume(r, v))
                    real[c.host] = v
                    return
                } catch is NetTVNet.Refused {
                    refused(c)                            // a UPnP fault: it reads, it doesn't set
                }
            }
            guard byKeys(c) else { throw URLError(.userCancelledAuthentication) }
            try await walkByKeys(c)
        case .philips:
            let range = philipsRange[c.host] ?? (0, 60)
            _ = try await send(Request(method: "POST", url: philips(c) + "audio/volume",
                                       body: NetTVProto.philipsVolumeBody(v, min: range.0, max: range.1),
                                       type: "application/json", headers: [:]))
        case .webos, .roku: break
        }
    }

    private func refused(_ c: BehindBox.Candidate) {
        guard upnpSetFails.insert(c.host).inserted else { return }
        onChange?()
    }

    /// A Samsung's level by its own keys, one step a key, toward the newest level asked.
    private func walkByKeys(_ c: BehindBox.Candidate) async throws {
        var now: Int
        if let r = real[c.host], let s = said[c.host], abs(Date().timeIntervalSince(s.at)) < Self.freshFor { now = r } else {
            guard let r = await rc(c), let x = try? await soap(r.rc, DLNAProto.getVolume(r)),
                  let v = DLNAProto.percent(x, r) else { throw URLError(.cannotConnectToHost) }
            now = v
        }
        for _ in 0..<100 {
            guard let target = wanted[c.host], target != now else { break }     // nil: another TV was chosen
            let up = target > now
            guard await press(up ? "KEY_VOLUP" : "KEY_VOLDOWN", host: c.host, tokenKey: c.keyID) else {
                throw URLError(.cannotConnectToHost)
            }
            now += up ? 1 : -1
            real[c.host] = now
            try? await Task.sleep(for: stepGap)
        }
    }

    /// − / 🔇 / + (ATVKeyCode.volumeDown / volumeMute / volumeUp). False: it certainly didn't reach the TV.
    @discardableResult
    public func key(_ c: BehindBox.Candidate, _ code: Int32) async -> Bool {
        let up = code == ATVKeyCode.volumeUp, mute = code == ATVKeyCode.volumeMute
        if byKeys(c) {
            let k = mute ? "KEY_MUTE" : up ? "KEY_VOLUP" : "KEY_VOLDOWN"
            let went = await press(k, host: c.host, tokenKey: c.keyID)
            if went, !mute, let r = real[c.host] {
                real[c.host] = max(0, min(100, r + (up ? 1 : -1)))
            }
            await refresh(c, force: true)
            return went
        }
        guard canSet(c) || mute else { return false }
        switch c.way {
        case .roku:
            guard let k = NetTVProto.rokuKey(code) else { return false }
            return (try? await send(Request(method: "POST", url: "http://\(c.host):8060" + NetTVProto.rokuKeyPath(k),
                                            body: "", type: nil, headers: [:]))) != nil
        case .philips:
            guard let k = NetTVProto.philipsKey(code) else { return false }
            let went = (try? await send(Request(method: "POST", url: philips(c) + "input/key", body: NetTVProto.philipsKeyBody(k),
                                                type: "application/json", headers: [:]))) != nil
            await refresh(c, force: true)
            return went
        case .webos:
            guard let b = NetTVProto.webosButton(for: code) else { return false }
            session(c).button(b)
            return true
        case .samsung, .viera, .upnp:
            guard let r = await rc(c) else { return false }
            if mute {
                let m = (try? await soap(r.rc, DLNAProto.getMute(r))).map(DLNAProto.muted) ?? levels[c.host]?.muted ?? false
                let went = (try? await soap(r.rc, DLNAProto.setMute(r, !m))) != nil
                await refresh(c, force: true)
                return went
            }
            // from what the TV has now, never from an old number; quick presses add up
            if !isFresh(c) { await refresh(c, force: true) }
            guard isFresh(c), let now = wanted[c.host] ?? levels[c.host]?.level else { return false }
            // a short scale of its own: one of its steps, never a press that rounds to nothing
            if r.volumeTop != 100 { set(c, now + (up ? 1 : -1) * step(c)); return true }
            set(c, VolumeStep.next(level: now, max: 100, up: up))
            return true
        }
    }

    /// Nothing behind a box is shown any more: the LG's socket closes.
    public func leave() {
        lgIdle?.cancel()
        lgIdle = nil
        lg?.close()
        lg = nil
    }

    // MARK: - the ways

    private func philips(_ c: BehindBox.Candidate) -> String { "http://\(c.host):1925/\(c.api)/" }

    /// Its RenderingControl: a Panasonic's is at a fixed place, the others' as their description says.
    private func rc(_ c: BehindBox.Candidate) async -> DLNARenderer? {
        if let r = renderers[c.host] { return r }
        var r: DLNARenderer?
        if c.way == .viera {
            var v = DLNARenderer(name: c.name, maker: "Panasonic", model: "", avt: "", avtService: "")
            v.rc = "http://\(c.host):55000" + NetTVProto.vieraDMRPath
            v.rcService = NetTVProto.upnpRC
            r = v
        } else {
            r = await findRenderer(c.host)
        }
        guard let r, !r.rc.isEmpty else { return nil }
        renderers[c.host] = r
        return r
    }

    @discardableResult
    private func soap(_ url: String, _ call: (String, String)) async throws -> String {
        try await send(Request(method: "POST", url: url, body: call.1, type: "text/xml; charset=\"utf-8\"",
                               headers: ["SOAPACTION": call.0]))
    }

    /// The LG's own socket (not the panel's), with the key FlingPort already has.
    @discardableResult
    private func session(_ c: BehindBox.Candidate) -> WebOSSession {
        lgIdle?.cancel()
        let idle = lgIdleAfter
        lgIdle = Task { [weak self] in
            try? await Task.sleep(for: idle)
            if !Task.isCancelled { self?.leave() }
        }
        if let lg, lg.host == c.host, lg.state != .off, lg.state != .error, lg.state != .denied { return lg }
        lg?.close()
        let keys = self.keys
        let host = c.host
        if let old = said[host] { said[host] = (old.volume, .distantPast) }       // from before this link: its own remote may have been used
        let s = WebOSSession(mayAsk: false, keys: { id in keys(id, host) }, accepted: { id, _, pin, sent in
            if sent { NetTVHub.savedWebOSKeyTaken(id, host: host, pin: pin) }
        })
        s.onVolume = { [weak self] v, m in
            guard let self else { return }
            let t = TVVolume(level: v, max: 100, muted: m)
            self.told(host, t)
            self.silent.remove(host)
            if self.levels[host] != t { self.levels[host] = t; self.onChange?() }
        }
        s.connect(host: c.host, keyID: c.keyID)
        lg = s
        return s
    }
}
