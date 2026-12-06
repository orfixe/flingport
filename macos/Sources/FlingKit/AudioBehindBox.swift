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
/// TV or a UPnP renderer of that maker), and when Flingport knows several of that maker, the
/// one whose name is the name the TV gives itself over CEC. None, or several alike: nothing —
/// the chain stays as HDMI-CEC alone decides it. Pure: `BehindBoxTests` checks the choices.
public enum BehindBox {
    /// How the volume reaches it.
    public enum Way: String, Sendable {
        /// A Samsung: its UPnP RenderingControl (port 9197), no "Allow?" on the TV.
        case samsung
        /// An LG with a key Flingport already has (it never asks "Allow?" for this).
        case webos
        case philips
        /// A Panasonic: RenderingControl on its port 55000.
        case viera
        /// A Roku TV: its volume keys only (it says no level).
        case roku
        /// Any other UPnP MediaRenderer with a RenderingControl (a Sony TV, an AV receiver).
        case upnp
    }

    /// A TV or receiver Flingport knows on the network.
    public struct Candidate: Equatable, Sendable {
        public var host: String
        public var name: String
        /// Maker, model and the like, to match a CEC maker in.
        public var about: String
        public var way: Way
        /// Philips: the JointSpace API version. LG: the id its key is kept under.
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
        var out = samsung.map { Candidate(host: $0.ip, name: $0.name, about: "Samsung \($0.model)", way: .samsung) }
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
            case .kodi, .firetv: continue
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

/// Port: the volume of a TV / receiver behind the box (`BehindBox.Candidate`), over its own
/// network remote: its level read and set, − / 🔇 / +. Nothing but the volume goes there, and
/// the TV chosen in the panel stays chosen. One request at a time per TV, the newest level last
/// (a drag asks many times).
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
    private let keys: () -> [String: String]
    private var renderers: [String: DLNARenderer] = [:]
    private var philipsRange: [String: (Int, Int)] = [:]
    private var wanted: [String: Int] = [:]
    private var busy: Set<String> = []
    private var readAt: [String: Date] = [:]
    private var lg: WebOSSession?

    init(send: ((Request) async throws -> String)? = nil,
         findRenderer: ((String) async -> DLNARenderer?)? = nil,
         webosKeys: (() -> [String: String])? = nil) {
        self.send = send ?? { r in
            try await NetTVNet.text(r.method, r.url, body: r.body, type: r.type, headers: r.headers, timeout: 3)
        }
        self.findRenderer = findRenderer ?? { ip in await MediaTVDriver.findRenderer(ip: ip, ssdp: []) }
        self.keys = webosKeys ?? { (UserDefaults.standard.dictionary(forKey: NetTVHub.keysKey) as? [String: String]) ?? [:] }
    }

    /// Reads its level (not more often than every 4 s unless `force`).
    public func refresh(_ c: BehindBox.Candidate, force: Bool = false) async {
        if !force, let at = readAt[c.host], Date().timeIntervalSince(at) < 4 { return }
        guard !busy.contains(c.host) else { return }
        readAt[c.host] = Date()
        var got: TVVolume?
        switch c.way {
        case .samsung, .viera, .upnp:
            guard let r = await rc(c) else { break }
            if let x = try? await soap(r.rc, DLNAProto.getVolume(r)), let v = NetTVProto.volumeOf(x) {
                let m = (try? await soap(r.rc, DLNAProto.getMute(r))).map(DLNAProto.muted) ?? false
                got = TVVolume(level: v, max: 100, muted: m)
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
        if levels[c.host] != got { levels[c.host] = got; onChange?() }
    }

    /// The slider moved: 0–100.
    public func set(_ c: BehindBox.Candidate, _ level: Int) {
        let v = max(0, min(100, level))
        if let old = levels[c.host] { levels[c.host] = TVVolume(level: v, max: 100, muted: old.muted); onChange?() }
        if c.way == .webos { session(c).call(NetTVProto.uriSetVolume, ["volume": v]); return }
        guard c.way != .roku else { return }
        wanted[c.host] = v
        guard !busy.contains(c.host) else { return }
        busy.insert(c.host)
        Task { await self.drain(c) }
    }

    /// The newest level asked, one request at a time; then what the TV really has.
    private func drain(_ c: BehindBox.Candidate) async {
        var sent: Int?
        while let w = wanted[c.host], w != sent {
            sent = w
            do { try await put(c, w) } catch { break }
        }
        wanted[c.host] = nil
        busy.remove(c.host)
        await refresh(c, force: true)
    }

    private func put(_ c: BehindBox.Candidate, _ v: Int) async throws {
        switch c.way {
        case .samsung, .viera, .upnp:
            guard let r = await rc(c) else { throw URLError(.cannotFindHost) }
            try await soap(r.rc, DLNAProto.setVolume(r, v))
        case .philips:
            let range = philipsRange[c.host] ?? (0, 60)
            _ = try await send(Request(method: "POST", url: philips(c) + "audio/volume",
                                       body: NetTVProto.philipsVolumeBody(v, min: range.0, max: range.1),
                                       type: "application/json", headers: [:]))
        case .webos, .roku: break
        }
    }

    /// − / 🔇 / + (ATVKeyCode.volumeDown / volumeMute / volumeUp).
    public func key(_ c: BehindBox.Candidate, _ code: Int32) async {
        let up = code == ATVKeyCode.volumeUp, mute = code == ATVKeyCode.volumeMute
        switch c.way {
        case .roku:
            guard let k = NetTVProto.rokuKey(code) else { return }
            _ = try? await send(Request(method: "POST", url: "http://\(c.host):8060" + NetTVProto.rokuKeyPath(k),
                                        body: "", type: nil, headers: [:]))
        case .philips:
            guard let k = NetTVProto.philipsKey(code) else { return }
            _ = try? await send(Request(method: "POST", url: philips(c) + "input/key", body: NetTVProto.philipsKeyBody(k),
                                        type: "application/json", headers: [:]))
            await refresh(c, force: true)
        case .webos:
            guard let b = NetTVProto.webosButton(for: code) else { return }
            session(c).button(b)
        case .samsung, .viera, .upnp:
            guard let r = await rc(c) else { return }
            if mute {
                let m = (try? await soap(r.rc, DLNAProto.getMute(r))).map(DLNAProto.muted) ?? levels[c.host]?.muted ?? false
                _ = try? await soap(r.rc, DLNAProto.setMute(r, !m))
                await refresh(c, force: true)
                return
            }
            var now = levels[c.host]?.level
            if now == nil, let x = try? await soap(r.rc, DLNAProto.getVolume(r)) { now = NetTVProto.volumeOf(x) }
            guard let now else { return }
            set(c, VolumeStep.next(level: now, max: 100, up: up))
        }
    }

    /// Nothing behind a box is shown any more: the LG's socket closes.
    public func leave() {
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

    /// The LG's own socket (not the panel's), with the key Flingport already has.
    @discardableResult
    private func session(_ c: BehindBox.Candidate) -> WebOSSession {
        if let lg, lg.host == c.host, lg.state != .off, lg.state != .error, lg.state != .denied { return lg }
        lg?.close()
        let keys = self.keys
        let s = WebOSSession(keys: { id in keys()[id] }, saveKey: { _, _ in })
        let host = c.host
        s.onVolume = { [weak self] v, m in
            guard let self else { return }
            let t = TVVolume(level: v, max: 100, muted: m)
            if self.levels[host] != t { self.levels[host] = t; self.onChange?() }
        }
        s.connect(host: c.host, keyID: c.keyID)
        lg = s
        return s
    }
}
