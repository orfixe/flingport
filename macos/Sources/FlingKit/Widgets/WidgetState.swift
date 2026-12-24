// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CryptoKit
import Foundation

/// What `flingport.state()` tells a widget. No address, no MAC, no package list, no logins.
public struct WidgetState: Equatable, Sendable {
    public var tvName: String?
    /// A sign of the chosen TV, another one after a restart: two TVs may share a name. No address in it.
    public var tvID: String?
    /// The same after a restart, for what the app itself keeps about a TV (QuickCard); never told to a page.
    var tvMark: String?
    public var online = false
    public var app: String?
    public var title: String?
    public var playing = false
    /// 0…100, nil when the TV doesn't say.
    public var volume: Int?
    public var look = WidgetLook()
    /// What the chosen TV takes (TVProfile.swift), nil without one.
    public var can: WidgetCan?
    /// The volume that is heard, as its own output counts it; nil: nobody tells the level. `muted` nil: not said.
    /// `of`: the TV or receiver behind a box.
    public struct Sound: Equatable, Sendable {
        public var level: Int, max: Int, muted: Bool?, of: String?
        public init(level: Int, max: Int, muted: Bool? = nil, of: String? = nil) { self.level = level; self.max = max; self.muted = muted; self.of = of }
    }
    public var sound: Sound?
    /// The panel's own card says already that the TV is away.
    public var told = false

    public init() {}

    var object: [String: Any] {
        var tv: [String: Any] = ["name": Self.text(tvName), "online": online]
        tv["id"] = tvID
        var o: [String: Any] = ["tv": tv, "app": Self.text(app), "title": Self.text(title), "playing": playing,
                "volume": volume.map { $0 as Any } ?? NSNull(),
                // "en" or "ru", as docs/widgets-guide.md promises to other people's modules; the page itself gets the real one
                "lang": look.lang == "ru" ? "ru" : "en",
                "theme": look.theme, "motion": look.motion]
        o["can"] = can?.object
        if told { o["told"] = true }
        if let s = sound {
            o["sound"] = ["level": s.level, "max": s.max, "muted": s.muted.map { $0 as Any } ?? NSNull(), "of": Self.text(s.of)] as [String: Any]
        }
        return o
    }

    private static func text(_ s: String?) -> Any {
        guard let s else { return NSNull() }
        let clean = WidgetScrub.text(s)
        if clean.isEmpty { return NSNull() }
        return clean
    }
}

/// How the panel looks: the widget's page follows it.
public struct WidgetLook: Equatable, Sendable {
    public var lang = "en"
    public var dark = false
    /// "#rrggbb"
    public var accent = "#4a7dd6"
    public var motion = true

    public init() {}

    var theme: [String: Any] { ["dark": dark, "accent": accent] }
    /// The "theme" event.
    var object: [String: Any] { ["theme": theme, "motion": motion, "lang": lang] }
}

/// Takes network addresses out of texts on their way to a widget: a TV added by its address is
/// called by it, and a file cast from this Mac can be titled by its link.
public enum WidgetScrub {
    private static let patterns: [NSRegularExpression] = [
        #"(?<![0-9A-Za-z])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Za-z])"#,      // MAC
        #"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?::[0-9]{1,5})?(?![0-9.])"#,          // IPv4
    ].map { try! NSRegularExpression(pattern: $0) }
    private static let colons = try! NSRegularExpression(
        pattern: #"(?<![0-9A-Za-z:])[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*:[0-9A-Fa-f:.]*(?:%[0-9A-Za-z]+)?(?![0-9A-Za-z:])"#)

    public static func text(_ s: String) -> String {
        var t = s
        for rx in patterns {
            t = rx.stringByReplacingMatches(in: t, range: NSRange(t.startIndex..., in: t), withTemplate: "")
        }
        // "1:23:45" is a time; only what the system reads as an IPv6 address goes
        for m in colons.matches(in: t, range: NSRange(t.startIndex..., in: t)).reversed() {
            guard let r = Range(m.range, in: t) else { continue }
            let address = t[r].split(separator: "%").first.map(String.init) ?? ""
            let hasDigit = address.contains { $0.isHexDigit }
            if hasDigit, WidgetAddress(address) != nil { t.removeSubrange(r) }
        }
        return t == s ? s : t.trimmingCharacters(in: .whitespaces)
    }

    /// The same for every text inside a provider's answer (not for the names of its fields).
    static func value(_ v: Any) -> Any {
        if let s = v as? String { return text(s) }
        if let a = v as? [Any] { return a.map(value) }
        if let d = v as? [String: Any] { return d.mapValues(value) }
        return v
    }
}

/// The key names of `flingport.key("HOME")`.
public enum WidgetKeys {
    static let codes: [String: Int32] = {
        var k: [String: Int32] = [
            "HOME": ATVKeyCode.home, "BACK": ATVKeyCode.back, "OK": ATVKeyCode.dpadCenter, "ENTER": ATVKeyCode.dpadCenter,
            "UP": ATVKeyCode.dpadUp, "DOWN": ATVKeyCode.dpadDown, "LEFT": ATVKeyCode.dpadLeft, "RIGHT": ATVKeyCode.dpadRight,
            "POWER": ATVKeyCode.power, "VOLUME_UP": ATVKeyCode.volumeUp, "VOLUME_DOWN": ATVKeyCode.volumeDown,
            "MUTE": ATVKeyCode.volumeMute, "PLAY_PAUSE": ATVKeyCode.mediaPlayPause,
        ]
        let more: [String: Int32] = [
            "STOP": TVKey.stop, "NEXT": TVKey.next, "PREVIOUS": TVKey.previous, "REWIND": TVKey.rewind,
            "FAST_FORWARD": TVKey.fastForward, "INFO": TVKey.info, "GUIDE": TVKey.guide, "CAPTIONS": TVKey.captions,
            "SETTINGS": TVKey.settings, "INPUT": TVKey.input, "CHANNEL_UP": TVKey.channelUp,
            "CHANNEL_DOWN": TVKey.channelDown, "RED": TVKey.red, "GREEN": TVKey.green, "YELLOW": TVKey.yellow,
            "BLUE": TVKey.blue,
        ]
        k.merge(more) { a, _ in a }
        for d in 0...9 { k["\(d)"] = TVKey.digit(d) }
        return k
    }()

    /// Under every name `code` takes, but KEYCODE_…, which the cards leave out themselves.
    static func spelled(_ keys: Set<String>) -> [String] {
        let pad = ["UP", "DOWN", "LEFT", "RIGHT"], media = ["PLAY_PAUSE", "STOP", "NEXT", "PREVIOUS", "REWIND", "FAST_FORWARD"]
        return (Array(keys) + pad.filter(keys.contains).map { "DPAD_" + $0 } + media.filter(keys.contains).map { "MEDIA_" + $0 }
            + (keys.contains("OK") ? ["CENTER", "DPAD_CENTER"] : [])).sorted()
    }

    /// Android's names work too: KEYCODE_HOME, DPAD_UP, MEDIA_NEXT.
    public static func code(_ name: String) -> Int32? {
        var n = name.uppercased()
        for prefix in ["KEYCODE_", "DPAD_", "MEDIA_"] where n.hasPrefix(prefix) { n = String(n.dropFirst(prefix.count)) }
        if n == "CENTER" { n = "OK" }
        return codes[n]
    }
}

/// Links for `flingport.launch`: https to a public name, nothing that reaches the home network.
public enum WidgetLaunch {
    public static func checked(_ text: String) -> URL? {
        guard text.utf8.count <= 2000, text.utf8.allSatisfy({ $0 > 32 && $0 < 127 }) else { return nil }
        guard let c = URLComponents(string: text), c.scheme?.lowercased() == "https",
              c.user == nil, c.password == nil, c.port == nil || c.port == 443,
              let host = c.host, WidgetHostName.checked(host) != nil else { return nil }
        return c.url
    }

    private static let homes = ["youtube.com": "YouTube", "netflix.com": "Netflix", "primevideo.com": "Prime Video",
                                "disneyplus.com": "Disney+", "tubitv.com": "Tubi"]

    /// A service's start page is its app on the TV.
    static func app(for url: URL) -> TVApp? {
        guard url.path.isEmpty || url.path == "/", url.query == nil, var host = url.host?.lowercased() else { return nil }
        if host.hasPrefix("www.") { host = String(host.dropFirst(4)) }
        guard let name = homes[host] else { return nil }
        return TVApp.catalog.first { $0.name == name }
    }
}

/// The TV in use, for the widgets.
@MainActor
public protocol WidgetTV: AnyObject {
    func widgetState() -> WidgetState
    /// These three throw WidgetError when the TV certainly didn't get it.
    func widgetKey(_ code: Int32) async throws
    func widgetVolume(_ percent: Int) async throws
    func widgetLaunch(_ url: URL) async throws
}

@MainActor
public final class AppStateWidgetTV: WidgetTV {
    private let state: AppState
    private let look: () -> WidgetLook
    private let cast: (String) async -> Void
    private var asked = 0
    private var signs: [(ip: String, id: TVIdentity, sign: String)] = []

    static let notReached = WidgetError("The TV didn't get it.")
    static let notPaired = WidgetError("The TV isn't paired.")
    static let noVolume = WidgetError("The TV doesn't report its volume.")

    /// `cast`: sends a link to the TV (the app's own casting, with its queue).
    public init(state: AppState, look: @escaping () -> WidgetLook, cast: @escaping (String) async -> Void) {
        self.state = state
        self.look = look
        self.cast = cast
    }

    /// The same TV at a new address keeps its sign; another TV at an old address gets its own.
    private func sign(_ ip: String) -> String {
        let now = state.knownIdentity(ip: ip)
        if let i = signs.firstIndex(where: { $0.ip == ip && $0.id.same(now) != false }) {
            signs[i].id = now
            return signs[i].sign
        }
        let sign = signs.first { $0.id.same(now) == true }?.sign ?? UUID().uuidString
        signs.removeAll { $0.ip == ip || $0.sign == sign }
        signs.append((ip, now, sign))
        return sign
    }

    /// The scale of what `mainVolume` speaks of.
    private func sound(_ percent: Int) -> WidgetState.Sound {
        var muted = state.mainMuted
        // these two say "not muted" also when they weren't asked, or didn't answer
        if muted == false, let k = state.selectedNetTV?.kind, k == .viera || k == .dlna { muted = nil }
        guard !state.mainIsCast, let m = state.audioChain.main, m.max > 0 else { return .init(level: percent, max: 100, muted: muted) }
        return .init(level: Int((Double(percent * m.max) / 100).rounded()), max: m.max, muted: muted, of: state.mainIsBehindBox ? m.name : nil)
    }

    public func widgetState() -> WidgetState {
        var s = WidgetState()
        s.look = look()
        guard let tv = state.selectedDevice else { s.told = true; return s }
        s.tvName = tv.name
        s.tvID = sign(tv.ip)
        let who = state.knownIdentity(ip: tv.ip)
        s.tvMark = CryptoKit.SHA256.hash(data: Data((who.cast ?? who.macs.min() ?? who.serial ?? tv.ip).utf8)).prefix(8).map { String(format: "%02x", $0) }.joined()
        s.online = state.tvOnline[tv.ip] ?? (state.tvIsOn == true)
        s.can = state.widgetCan
        s.told = !s.online
        // a TV that doesn't answer says nothing: what it said last isn't so any more
        guard state.tvOnline[tv.ip] != false else { return s }
        s.app = state.tvCurrentApp.map { TVApp.displayName(forPackage: $0) }
        if state.status.hasMedia { s.title = state.status.title }
        s.playing = state.status.isPlaying
        state.readMainVolume()
        s.volume = state.mainVolume.percent
        s.sound = s.volume.map(sound)
        return s
    }

    public func widgetKey(_ code: Int32) async throws {
        if !state.tvPaired, state.panel == .casting, code == ATVKeyCode.mediaPlayPause {
            let ip = state.selectedDevice?.ip
            state.lastError = nil
            await state.togglePlayPause()
            guard state.lastError == nil, state.selectedDevice?.ip == ip else { throw Self.notReached }
            return
        }
        guard state.tvPaired || (AppState.volumeKeys.contains(code) && state.mainIsBehindBox) else { throw Self.notPaired }
        let ip = state.selectedDevice?.ip
        guard await state.pressTVKey(code, confirmed: true), state.selectedDevice?.ip == ip else { throw Self.notReached }
    }

    public func widgetVolume(_ percent: Int) async throws {
        guard let ip = state.selectedDevice?.ip, state.takesVolumeLevel, state.widgetCan?.volume == true else { throw Self.noVolume }
        asked += 1
        let mine = asked
        if await state.setMainVolume(percent) { return }
        // a newer level took its place: that one is told how it went. Another TV: not a word about this one's
        if state.selectedDevice?.ip == ip, mine != asked { return }
        throw state.selectedDevice?.ip == ip ? Self.noVolume : Self.notReached
    }

    public func widgetLaunch(_ url: URL) async throws {
        guard let ip = state.selectedDevice?.ip else { throw Self.notReached }
        let own = state.isSamsungSelected || state.isNetTVSelected
        state.lastError = nil
        if let app = WidgetLaunch.app(for: url), own || state.tvPaired {
            await state.launchTVApp(app)
        } else if state.tvPaired, !own {
            await state.launchTVApp(TVApp(name: url.host ?? "", link: url.absoluteString, package: ""))
        } else {
            await cast(url.absoluteString)
        }
        if state.lastError != nil || state.selectedDevice?.ip != ip { throw Self.notReached }
    }
}
