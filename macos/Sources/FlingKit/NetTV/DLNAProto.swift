// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// A UPnP MediaRenderer as its device description states it: where its AVTransport (play a URL,
/// play / pause / stop / seek) and RenderingControl (volume, mute) take their SOAP calls.
public struct DLNARenderer: Codable, Equatable, Sendable {
    public var name: String
    public var maker: String
    public var model: String
    public var avt: String
    public var avtService: String
    /// RenderingControl's control URL and service type; "" when it has none (no network volume).
    public var rc: String = ""
    public var rcService: String = ""
    public var presentation: String = ""
    public var udn: String = ""
    /// The description it was read from.
    public var location: String = ""
    /// RenderingControl's own description (SCPD), where its volume's range is written.
    public var rcDescription: String?
    /// The top of its volume scale when that isn't 100 (a set that counts 0–30, 0–50, 0–60); nil: 100.
    public var volumeMax: Int?
    public var volumeTop: Int { volumeMax ?? 100 }

    public init(name: String, maker: String, model: String, avt: String, avtService: String) {
        self.name = name; self.maker = maker; self.model = model; self.avt = avt; self.avtService = avtService
    }

    /// "Hisense 55A6" ("DLNA" when it names neither).
    public var label: String {
        let s = [maker, model].filter { !$0.isEmpty }.joined(separator: " ")
        return s.isEmpty ? "DLNA" : s
    }
}

/// Port: any other DLNA / UPnP MediaRenderer as a TV of its own (desktop fling_nettv.py "dlna"):
/// links and files over AVTransport, volume and mute over RenderingControl, play / pause / stop /
/// seek. Pure: the driver sends what these build.
public enum DLNAProto {
    public static let rendererST = NetTVProto.rendererST
    /// Where well-known sets keep their MediaRenderer description (Samsung, Sony, Panasonic),
    /// tried when there is no SSDP answer to go by.
    public static let knownDescriptions: [(Int, String)] = [(9197, "/dmr"), (52323, "/dmr.xml"), (55000, "/dmr/ddd.xml")]

    static func blocks(_ xml: String, _ tag: String) -> [String] {
        guard let re = try? NSRegularExpression(pattern: "<\(tag)(?:\\s[^>]*)?>(.*?)</\(tag)>", options: [.dotMatchesLineSeparators]) else { return [] }
        return re.matches(in: xml, range: NSRange(xml.startIndex..., in: xml)).compactMap {
            Range($0.range(at: 1), in: xml).map { String(xml[$0]) }
        }
    }

    static func resolve(_ path: String, base: String) -> String? {
        guard !path.isEmpty else { return nil }
        if let u = URL(string: path), u.scheme != nil { return u.absoluteString }
        guard let b = URL(string: base), let u = URL(string: path, relativeTo: b) else { return nil }
        return u.absoluteURL.absoluteString
    }

    /// The renderer in a device description read from `url`; nil when it has no AVTransport
    /// (a media server, a router, a TV's other services).
    public static func describe(_ xml: String, url: String) -> DLNARenderer? {
        let baseTag = NetTVProto.xml(xml, "URLBase")
        let base = baseTag.isEmpty ? url : baseTag
        var avt: (String, String)?, rc: (String, String)?, rcSCPD: String?
        for b in blocks(xml, "service") {
            let st = NetTVProto.xml(b, "serviceType"), ctl = NetTVProto.xml(b, "controlURL")
            guard let abs = resolve(ctl, base: base) else { continue }
            if avt == nil, NetTVProto.matches(st, "urn:schemas-upnp-org:service:AVTransport:\\d+") { avt = (abs, st) }
            if rc == nil, NetTVProto.matches(st, "urn:schemas-upnp-org:service:RenderingControl:\\d+") {
                rc = (abs, st)
                rcSCPD = resolve(NetTVProto.xml(b, "SCPDURL"), base: base)
            }
        }
        guard let avt else { return nil }
        let friendly = NetTVProto.xml(xml, "friendlyName")
        var model = NetTVProto.xml(xml, "modelName")
        if model.isEmpty { model = NetTVProto.xml(xml, "modelNumber") }
        var r = DLNARenderer(name: friendly.isEmpty ? "DLNA" : friendly, maker: NetTVProto.xml(xml, "manufacturer"),
                             model: model, avt: avt.0, avtService: avt.1)
        if let rc { r.rc = rc.0; r.rcService = rc.1; r.rcDescription = rcSCPD }
        r.presentation = NetTVProto.xml(xml, "presentationURL")
        r.udn = NetTVProto.xml(xml, "UDN")
        r.location = url
        return r
    }

    /// Only this address's own controls are used: a description that sends its calls to another
    /// host is not taken (its RenderingControl is dropped, a foreign AVTransport makes it nil).
    public static func ownedBy(_ r: DLNARenderer, ip: String) -> DLNARenderer? {
        guard URL(string: r.avt)?.host == ip else { return nil }
        var out = r
        if !r.rc.isEmpty, URL(string: r.rc)?.host != ip { out.rc = ""; out.rcService = ""; out.rcDescription = nil }
        if let d = out.rcDescription, URL(string: d)?.host != ip { out.rcDescription = nil }
        return out
    }

    // MARK: - what is listed

    private static let softwarePattern = "microsoft|windows media|bubbleupnp|videolan|vlc|foobar|mediamonkey|jriver|"
        + "gmediarender|gmrender|rygel|upmpdcli|mpd|plex|jellyfin|emby|synology|qnap|asustor"

    /// A renderer that is a program on a PC, phone or NAS, not a TV, a box or a receiver
    /// (the same list as the PC): not listed as a TV. An Xbox stays.
    public static func isSoftwarePlayer(maker: String, model: String) -> Bool {
        let s = "\(maker) \(model)"
        return s.range(of: softwarePattern, options: [.regularExpression, .caseInsensitive]) != nil
            && !s.lowercased().contains("xbox")
    }

    /// Kodi's own renderer: Kodi is driven over its JSON-RPC instead.
    public static func isKodi(maker: String, model: String) -> Bool {
        "\(maker) \(model)".range(of: "kodi|xbmc", options: [.regularExpression, .caseInsensitive]) != nil
    }

    /// The port Kodi's web server is on, from the renderer's presentation URL; nil when it names none.
    public static func presentationPort(_ r: DLNARenderer) -> Int? { URL(string: r.presentation)?.port }

    /// The description URLs in SSDP answers, the ones that said MediaRenderer first.
    public static func locations(_ answers: [String]) -> [String] {
        var said: [String] = [], other: [String] = []
        for a in answers {
            guard let loc = NetTVProto.header(a, "LOCATION"), loc.hasPrefix("http://") else { continue }
            let st = (NetTVProto.header(a, "ST") ?? NetTVProto.header(a, "NT") ?? "")
            if st.contains("MediaRenderer") || st.contains("RenderingControl") || st.contains("AVTransport") {
                if !said.contains(loc) { said.append(loc) }
            } else if !other.contains(loc) { other.append(loc) }
        }
        return said + other.filter { !said.contains($0) }
    }

    // MARK: - calls

    /// A call on the renderer's AVTransport (InstanceID 0 first).
    public static func avt(_ r: DLNARenderer, _ action: String, _ args: [(String, String)] = []) -> (String, String) {
        NetTVProto.soap(r.avtService, action, [("InstanceID", "0")] + args)
    }

    public static func rc(_ r: DLNARenderer, _ action: String, _ args: [(String, String)] = []) -> (String, String) {
        NetTVProto.soap(r.rcService, action, [("InstanceID", "0"), ("Channel", "Master")] + args)
    }

    public static func play(_ r: DLNARenderer) -> (String, String) { avt(r, "Play", [("Speed", "1")]) }

    /// SetAVTransportURI with a DIDL-Lite title and type, for the renderer's own AVTransport version.
    public static func setURI(_ r: DLNARenderer, url: String, title: String, mime: String) -> (String, String) {
        let call = NetTVProto.avSetURI(url: url, title: title, mime: mime)
        guard r.avtService != NetTVProto.upnpAVT else { return call }
        return (call.0.replacingOccurrences(of: NetTVProto.upnpAVT, with: r.avtService),
                call.1.replacingOccurrences(of: NetTVProto.upnpAVT, with: r.avtService))
    }

    /// The panel's key → an AVTransport action ("" = play / pause, the renderer's state decides);
    /// nil for keys a renderer has not got.
    public static func action(_ code: Int32) -> String? {
        switch code {
        case 85: return ""
        case 126: return "Play"
        case 127: return "Pause"
        case 86: return "Stop"
        case 87: return "Next"
        case 88: return "Previous"
        default: return nil
        }
    }

    /// One play / pause key: Pause while it plays, else Play. With no state from the renderer,
    /// what FlingPort last sent decides.
    public static func toggle(state: String?, lastPlaying: Bool) -> String {
        let st = (state ?? "").uppercased()
        if st.isEmpty { return lastPlaying ? "Pause" : "Play" }
        return st == "PLAYING" || st == "TRANSITIONING" ? "Pause" : "Play"
    }

    /// The text of a value in a SOAP answer (any namespace prefix).
    public static func value(_ xml: String, _ name: String) -> String? {
        let n = NSRegularExpression.escapedPattern(for: name)
        return NetTVProto.first("<(?:[\\w.-]+:)?\(n)(?:\\s[^>]*)?>([^<]*)<", in: xml).map {
            NetTVProto.unescape($0).trimmingCharacters(in: .whitespacesAndNewlines)
        }
    }

    public static func transportState(_ xml: String) -> String? { value(xml, "CurrentTransportState") }

    /// "1:02:03" (or "0:00:05.250") → seconds; nil for "NOT_IMPLEMENTED" and the like, and for
    /// a time too long to count.
    public static func seconds(_ hms: String?) -> Int? {
        guard let hms, NetTVProto.matches(hms.trimmingCharacters(in: .whitespaces), "\\d+:\\d{1,2}:\\d{1,2}(?:\\.\\d+)?(?:/\\d+)?") else { return nil }
        let parts = hms.trimmingCharacters(in: .whitespaces).split(separator: ":")
        guard let h = Int(parts[0]), let m = Int(parts[1]) else { return nil }   // nil: too many digits for an Int
        let s = Int(parts[2].split(separator: ".").first ?? "0") ?? 0
        return NetTVProto.seconds(hours: h, minutes: m, seconds: s)
    }

    public static func hms(_ s: Int) -> String {
        let s = max(0, s)
        return String(format: "%d:%02d:%02d", s / 3600, (s % 3600) / 60, s % 60)
    }

    /// (position, length) from GetPositionInfo, plus the title in its metadata.
    public static func position(_ xml: String) -> (position: Int?, duration: Int?, title: String) {
        let meta = value(xml, "TrackMetaData") ?? ""
        let title = NetTVProto.first("<dc:title>([^<]*)</dc:title>", in: meta).map(NetTVProto.unescape) ?? ""
        let d = seconds(value(xml, "TrackDuration"))
        return (seconds(value(xml, "RelTime")), d.flatMap { $0 > 0 ? $0 : nil }, title)
    }

    /// Where a relative seek lands: within 0 … length (length unknown: no upper bound).
    public static func seekTarget(position: Int, by delta: Int, duration: Int?) -> Int {
        let t = max(0, position + delta)
        guard let duration, duration > 0 else { return t }
        return min(t, max(0, duration - 1))
    }

    public static func seek(_ r: DLNARenderer, to seconds: Int) -> (String, String) {
        avt(r, "Seek", [("Unit", "REL_TIME"), ("Target", hms(seconds))])
    }

    public static func getVolume(_ r: DLNARenderer) -> (String, String) { rc(r, "GetVolume") }
    public static func getMute(_ r: DLNARenderer) -> (String, String) { rc(r, "GetMute") }

    /// The top of the "Volume" scale in RenderingControl's description (its allowedValueRange); nil
    /// when it names none or a senseless one. Most sets count to 100; some to 30, 50 or 60.
    public static func volumeMax(scpd xml: String) -> Int? {
        for v in blocks(xml, "stateVariable") where NetTVProto.xml(v, "name") == "Volume" {
            guard let range = blocks(v, "allowedValueRange").first, let top = Int(NetTVProto.xml(range, "maximum")),
                  (1...1000).contains(top) else { return nil }
            return top
        }
        return nil
    }

    /// The level in a GetVolume answer on the renderer's own scale; nil: none in it.
    public static func rawVolume(_ xml: String, _ r: DLNARenderer) -> Int? {
        let v = NetTVProto.xml(xml, "CurrentVolume")
        return NetTVProto.matches(v, "\\d{1,4}") ? min(r.volumeTop, Int(v) ?? 0) : nil
    }

    /// The same as 0–100, as FlingPort shows it.
    public static func percent(_ xml: String, _ r: DLNARenderer) -> Int? {
        rawVolume(xml, r).map { Int((Double($0) * 100 / Double(r.volumeTop)).rounded()) }
    }

    /// `level` is 0–100; the renderer gets it on its own scale.
    public static func setVolume(_ r: DLNARenderer, _ level: Int) -> (String, String) {
        let p = max(0, min(100, level))
        return setVolume(r, raw: Int((Double(p) * Double(r.volumeTop) / 100).rounded()))
    }

    public static func setVolume(_ r: DLNARenderer, raw: Int) -> (String, String) {
        rc(r, "SetVolume", [("DesiredVolume", String(max(0, min(r.volumeTop, raw))))])
    }

    /// One press of − / +: 2 of 100, and never less than one step of the renderer's own scale.
    public static func stepped(raw: Int, up: Bool, _ r: DLNARenderer) -> Int {
        let step = max(1, Int((Double(r.volumeTop) * 0.02).rounded()))
        return max(0, min(r.volumeTop, raw + (up ? step : -step)))
    }
    public static func setMute(_ r: DLNARenderer, _ on: Bool) -> (String, String) {
        rc(r, "SetMute", [("DesiredMute", on ? "1" : "0")])
    }

    public static func muted(_ xml: String) -> Bool {
        let v = (value(xml, "CurrentMute") ?? "").lowercased()
        return v == "1" || v == "true" || v == "on" || v == "yes"
    }
}
