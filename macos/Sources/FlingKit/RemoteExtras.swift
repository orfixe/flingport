// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (from the Windows / Linux build, desktop/fling_remote.py): the pure parts of the
/// remote's extras — remote modes, the touchpad, favourite apps, scenes and the sleep
/// timer. Everything here goes over the Android TV Remote protocol; nothing needs ADB.

/// Android key codes the upstream `ATVKeyCode` table doesn't list (the remote protocol
/// uses the same numbers as Android's KeyEvent).
public enum TVKey {
    public static let stop: Int32 = 86, next: Int32 = 87, previous: Int32 = 88
    public static let rewind: Int32 = 89, fastForward: Int32 = 90
    public static let info: Int32 = 165, channelUp: Int32 = 166, channelDown: Int32 = 167
    public static let guide: Int32 = 172, captions: Int32 = 175, settings: Int32 = 176
    public static let input: Int32 = 178
    public static let red: Int32 = 183, green: Int32 = 184, yellow: Int32 = 185, blue: Int32 = 186
    public static let audioTrack: Int32 = 222, sleep: Int32 = 223, wakeUp: Int32 = 224

    /// KEYCODE_0 … KEYCODE_9.
    public static func digit(_ d: Int) -> Int32 { Int32(7 + min(9, max(0, d))) }

    /// Keys a scene step can press: (id stored in the scene, English title, code).
    public static let sceneKeys: [(id: String, title: String, code: Int32)] = [
        ("home", "Home", ATVKeyCode.home), ("back", "Back", ATVKeyCode.back),
        ("ok", "OK", ATVKeyCode.dpadCenter),
        ("up", "Up", ATVKeyCode.dpadUp), ("down", "Down", ATVKeyCode.dpadDown),
        ("left", "Left", ATVKeyCode.dpadLeft), ("right", "Right", ATVKeyCode.dpadRight),
        ("play_pause", "Play / Pause", ATVKeyCode.mediaPlayPause), ("stop", "Stop", stop),
        ("next", "Next", next), ("prev", "Previous", previous),
        ("vol_up", "Volume up", ATVKeyCode.volumeUp), ("vol_down", "Volume down", ATVKeyCode.volumeDown),
        ("mute", "Mute", ATVKeyCode.volumeMute),
        ("captions", "Captions", captions), ("info", "Info", info),
        ("input", "Input", input), ("settings", "Settings", settings),
    ]

    /// Keys a scene step can press several times in a row.
    public static let repeatable: Set<String> = ["up", "down", "left", "right", "vol_up", "vol_down", "next", "prev"]
}

/// The pages under the app grid. Stored in UserDefaults under `RemoteMode.defaultsKey`
/// (KeyRemote reads it too: in Numbers the Mac's digit keys type digits on the TV).
public enum RemoteMode: String, CaseIterable, Sendable {
    case dpad, touch, num, media
    public static let defaultsKey = "remoteMode"
    public var title: String {
        switch self {
        case .dpad: return "Arrows"
        case .touch: return "Touchpad"
        case .num: return "Numbers"
        case .media: return "Media"
        }
    }
    public static var current: RemoteMode {
        RemoteMode(rawValue: UserDefaults.standard.string(forKey: defaultsKey) ?? "") ?? .dpad
    }
}

/// Drag on the touchpad like on a laptop's: every `step` points along the main direction
/// is one arrow press; the other axis' drift is dropped (Windows TouchPad, STEP = 34).
public struct TouchpadNav {
    public static let step: CGFloat = 34
    static let maxStepsPerEvent = 4
    private var accX: CGFloat = 0
    private var accY: CGFloat = 0
    public init() {}

    /// `dx` / `dy` in view points, y growing downwards. Returns keycodes, oldest first.
    public mutating func drag(dx: CGFloat, dy: CGFloat) -> [Int32] {
        accX += dx
        accY += dy
        var keys: [Int32] = []
        while keys.count < Self.maxStepsPerEvent {
            if abs(accX) >= Self.step && abs(accX) >= abs(accY) {
                keys.append(accX > 0 ? ATVKeyCode.dpadRight : ATVKeyCode.dpadLeft)
                accX -= accX > 0 ? Self.step : -Self.step
                accY = 0
            } else if abs(accY) >= Self.step {
                keys.append(accY > 0 ? ATVKeyCode.dpadDown : ATVKeyCode.dpadUp)
                accY -= accY > 0 ? Self.step : -Self.step
                accX = 0
            } else {
                break
            }
        }
        // At the cap the rest of the jump is dropped, or it would keep
        // sending presses on every following drag event (upstream PR #16).
        if keys.count == Self.maxStepsPerEvent { reset() }
        return keys
    }

    public mutating func reset() { accX = 0; accY = 0 }
}

// MARK: - favourite apps

/// One chip of the app grid. Codable so the user's set is kept in UserDefaults.
public struct FavoriteApp: Codable, Hashable, Identifiable, Sendable {
    public var name: String
    public var link: String
    public var package: String

    /// The same for every way to write the same app (FavoriteIdentity.swift).
    public var id: String { FavoriteApps.identity(link: link, package: package) }

    public init(name: String, link: String, package: String) {
        self.name = name; self.link = link; self.package = package
    }

    public init(_ app: TVApp) { self.init(name: app.name, link: app.link, package: app.package) }

    /// A package the TV reported (no known app link): opened the way androidtvremote2 opens
    /// a bare app id, `market://launch?id=…`.
    public init(package: String) {
        self.init(name: TVApp.displayName(forPackage: package),
                  link: FavoriteApps.launchLink(forPackage: package), package: package)
    }

    public var tvApp: TVApp { TVApp(name: name, link: link, package: package) }
}

public enum FavoriteApps {
    public static let maxCount = 15
    /// Home-screen launchers: never offered as "the app open on the TV".
    public static let launchers: Set<String> = [
        "com.google.android.tvlauncher", "com.google.android.apps.tv.launcherx",
        "com.google.android.apps.tv.launcher", "com.google.android.leanbacklauncher",
    ]

    public static var defaults: [FavoriteApp] { TVApp.catalog.map(FavoriteApp.init) }

    /// Port (the same rule as the PC and Android): no default tiles. FlingPort makes a tile only
    /// for an app the TV itself named — in its own list (`installed`: ADB, Fling Agent), or, with
    /// the remote only, seen open on it (`seen`) and openable by the remote's link. Until then only
    /// "+". A saved tile goes only on an exact "no": a whole package list (at least
    /// `wholeList` packages) without it — and then it is hidden, not deleted.
    public static let wholeList = 10
    /// Catalog apps the remote opens by their own link scheme (not https / market).
    public static var remoteOpens: Set<String> {
        Set(TVApp.catalog.filter { !$0.link.hasPrefix("http") && !$0.link.hasPrefix("market:") }.map(\.package))
    }

    /// `fromTV`: on a Samsung, LG or Roku, the tiles made from the TV's own app list
    /// (`catalogTiles`); nil on other TVs. `missing`: packages the TV said exactly it hasn't
    /// (`presence(pmPath:)`), hidden until the TV lists them again.
    public static func shown(saved: [FavoriteApp]?, installed: Set<String>?, seen: Set<String> = [],
                             fromTV: [FavoriteApp]? = nil, missing: Set<String> = []) -> [FavoriteApp] {
        let gone = missing.subtracting(installed ?? [])
        func kept(_ apps: [FavoriteApp]) -> [FavoriteApp] {
            gone.isEmpty ? apps : apps.filter { $0.package.isEmpty || !gone.contains($0.package) }
        }
        let whole = installed.flatMap { $0.count >= wholeList ? $0 : nil }
        if let saved {
            guard let whole else { return kept(saved) }
            return kept(saved.filter { a in a.package.isEmpty || whole.contains(a.package) || whole.contains { usual($0) == a.package } })
        }
        if let fromTV { return fromTV }
        if let installed {
            return kept(defaults.filter { installed.contains($0.package) })
        }
        let open = remoteOpens
        return kept(defaults.filter { seen.contains($0.package) && open.contains($0.package) })
    }

    /// The tiles made anew from the apps the TV lists, in its order. Tiles the person added themselves (not the
    /// usual set) are never the ones that don't fit; a name they gave stays; links without a package stay first.
    public static func filled(_ tiles: [FavoriteApp], listed: [String], label: (String) -> String?) -> [FavoriteApp] {
        let usual = Set(defaults.map(\.id)), tiles = unique(tiles)
        let links = tiles.filter { $0.package.isEmpty }
        var seen = Set<String>()
        let all = listed.filter { !launchers.contains($0) && isPackageName($0) && seen.insert($0).inserted }
        let own = Set(tiles.filter { !$0.package.isEmpty && !usual.contains($0.id) }.map(\.package))
        // two links into one app are both kept
        func made(_ pkg: String) -> [FavoriteApp] {
            let had = tiles.filter { $0.package == pkg }
            if !had.isEmpty { return had }
            if let known = defaults.first(where: { $0.package == pkg }) { return [known] }
            var app = FavoriteApp(package: pkg)
            if let l = label(pkg) { app.name = l }
            return [app]
        }
        var room = max(0, maxCount - links.count), picked = Set<String>()
        for pkg in all.filter(own.contains) + all.filter({ !own.contains($0) }) {
            let n = made(pkg).count
            guard n <= room else { continue }
            room -= n
            picked.insert(pkg)
        }
        return links.prefix(maxCount) + all.filter(picked.contains).flatMap(made)
    }

    /// Worth offering by itself: the tiles are still mostly the usual set, and the TV has other apps.
    public static func offersFill(_ tiles: [FavoriteApp], listed: [String]) -> Bool {
        let usual = Set(defaults.map(\.id)), have = Set(tiles.map(\.package))
        return tiles.filter { usual.contains($0.id) }.count * 2 >= tiles.count
            && listed.contains { !have.contains($0) && !launchers.contains($0) }
    }

    // MARK: Samsung, LG, Roku: the TV's own app list

    /// Other names TVs give the catalog apps, squeezed (`squeezed`). Whole names only:
    /// "YouTube Kids" is not YouTube.
    static let aliases: [String: Set<String>] = [
        "Prime Video": ["amazonprimevideo", "amazonprime"],
        "Disney+": ["disney"],
        "Apple TV": ["appletvplus"],
        "Tubi": ["tubitv"],
        "Spotify": ["spotifymusic"],
    ]

    /// "Disney+" → "disneyplus", "Prime Video" → "primevideo".
    static func squeezed(_ name: String) -> String {
        String(name.lowercased().replacingOccurrences(of: "+", with: "plus").filter { $0.isLetter || $0.isNumber })
    }

    /// The TV's own id of an entry of its list: a Samsung's Tizen id, else the link (LG, Roku ids).
    public static func ownID(_ app: FavoriteApp) -> String { TizenLink(app.link)?.id ?? app.link }

    /// The catalog app an entry of the TV's own list is: by the TV's id for it (`knownIDs`,
    /// catalog name → id), else by its whole name; nil for any other app.
    public static func catalogApp(_ own: FavoriteApp, knownIDs: [String: String] = [:]) -> TVApp? {
        let id = ownID(own), name = squeezed(own.name)
        return TVApp.catalog.first { knownIDs[$0.name] == id }
            ?? TVApp.catalog.first { (aliases[$0.name] ?? []).union([squeezed($0.name)]).contains(name) }
    }

    /// Port (Samsung, LG, Roku): the tiles while the person has no set of their own — the known
    /// catalog apps the TV lists, as the TV's own entries, in the catalog's order. The rest of the
    /// list is offered in "+".
    public static func catalogTiles(fromTV own: [FavoriteApp], knownIDs: [String: String] = [:]) -> [FavoriteApp] {
        var out: [FavoriteApp] = []
        for app in TVApp.catalog {
            guard let hit = own.first(where: { catalogApp($0, knownIDs: knownIDs) == app }),
                  !out.contains(where: { $0.id == hit.id }) else { continue }
            out.append(hit)
        }
        return Array(out.prefix(maxCount))
    }

    // MARK: Android TV: is the app on the TV? (ADB)

    public enum Presence: Equatable, Sendable { case installed, missing, unknown }

    static let pmEnd = "__END__"

    /// What is asked over ADB; nil for anything that isn't a package name.
    public static func pmPathCommand(_ package: String) -> String? {
        isPackageName(package) ? "pm path \(package); echo \(pmEnd)" : nil
    }

    /// The answer to `pmPathCommand`. Missing only when the TV answered in full (the end marker)
    /// with nothing before it; a `package:` line: installed; anything else (no answer, a cut one,
    /// an error line) is unknown and changes nothing.
    public static func presence(pmPath out: String?) -> Presence {
        guard let out else { return .unknown }
        let lines = out.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }
        guard let end = lines.firstIndex(of: pmEnd) else { return .unknown }
        let before = lines[..<end].filter { !$0.isEmpty }
        if before.contains(where: { $0.hasPrefix("package:") }) { return .installed }
        return before.isEmpty ? .missing : .unknown
    }

    /// The line when a tile's app didn't open and the TV didn't say it hasn't it.
    public static func didntOpen(_ name: String) -> String { "The TV didn't open \(name)." }

    private static func missingKey(_ tv: String) -> String { "missingApps." + tv }

    /// Packages the TV said it hasn't, per TV: their tiles are hidden, not deleted.
    public static func missing(tv: String, from store: UserDefaults = .standard) -> Set<String> {
        Set(store.stringArray(forKey: missingKey(tv)) ?? [])
    }

    public static func setMissing(_ package: String, _ gone: Bool, tv: String, in store: UserDefaults = .standard) {
        var all = missing(tv: tv, from: store)
        guard gone ? all.insert(package).inserted : all.remove(package) != nil else { return }
        if all.isEmpty { store.removeObject(forKey: missingKey(tv)) } else { store.set(all.sorted(), forKey: missingKey(tv)) }
    }

    private static func seenKey(_ tv: String) -> String { "seenApps." + tv }

    /// Catalog apps the TV reported open (the remote's "now on the TV"), per TV.
    public static func seen(tv: String, from store: UserDefaults = .standard) -> Set<String> {
        Set(store.stringArray(forKey: seenKey(tv)) ?? [])
    }

    /// true when it is new.
    @discardableResult
    public static func sawOpen(_ package: String, tv: String, in store: UserDefaults = .standard) -> Bool {
        guard TVApp.catalog.contains(where: { $0.package == package }) else { return false }
        var all = seen(tv: tv, from: store)
        guard all.insert(package).inserted else { return false }
        store.set(all.sorted(), forKey: seenKey(tv))
        return true
    }

    /// The stored set, nil while the person hasn't changed anything.
    public static func saved(tv: String, from store: UserDefaults = .standard) -> [FavoriteApp]? {
        store.data(forKey: key(tv)).flatMap(read)?.apps
    }

    public static func launchLink(forPackage package: String) -> String {
        "market://launch?id=" + package
    }

    /// Android package names: `org.videolan.vlc`. Also what makes a typed name safe to send.
    public static func isPackageName(_ s: String) -> Bool {
        s.range(of: #"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$"#, options: .regularExpression) != nil
    }

    private static func key(_ tv: String) -> String { "favApps." + tv }

    /// The TV's set, kept under its name (survives a new IP from the router); the catalog
    /// until the user changes something.
    public static func load(tv: String, from store: UserDefaults = .standard) -> [FavoriteApp] {
        saved(tv: tv, from: store) ?? defaults
    }

    /// nil restores the default set.
    public static func save(_ apps: [FavoriteApp]?, tv: String, to store: UserDefaults = .standard) {
        keepCopy(tv: tv, in: store)
        guard let apps else { store.removeObject(forKey: key(tv)); return }
        let clean = unique(apps).prefix(maxCount).map {        // repeats first, then the limit
            FavoriteApp(name: String($0.name.prefix(40)), link: $0.link, package: $0.package)
        }
        if let data = try? JSONEncoder().encode(Array(clean)) { store.set(data, forKey: key(tv)) }
    }

    /// The tile this app has already.
    public static func same(_ app: FavoriteApp, in apps: [FavoriteApp]) -> FavoriteApp? {
        apps.first { unique([$0, app]).count == 1 }
    }

    /// Adds `app` unless it is there already or the grid is full; nil when nothing changed.
    public static func adding(_ app: FavoriteApp, to apps: [FavoriteApp]) -> [FavoriteApp]? {
        guard apps.count < maxCount, same(app, in: apps) == nil else { return nil }
        return apps + [app]
    }

    public static func moving(_ apps: [FavoriteApp], at i: Int, by d: Int) -> [FavoriteApp] {
        var out = apps
        let j = i + d
        guard out.indices.contains(i), out.indices.contains(j) else { return apps }
        out.swapAt(i, j)
        return out
    }
}

// MARK: - scenes

/// One step of a scene ("Movie night": turn on the TV → open an app → volume 20 %).
/// A step does only what the panel does by hand: none runs a program or a command.
public enum SceneStep: Hashable, Sendable {
    case wake
    case off
    case app(FavoriteApp)
    case volume(percent: Int)
    case key(String, times: Int = 1)     // a `TVKey.sceneKeys` id
    case wait(seconds: Int)
    case sleepTimer(minutes: Int)
    case castTab
    case castClipboard
    case cast(url: String)
    case text(String)
    case screenshot
    case live

    public static let maxPresses = 20, maxLink = 2000, maxText = 500

    public static func presses(_ n: Int) -> Int { min(maxPresses, max(1, n)) }

    /// A cut link doesn't open, so a longer one is refused.
    public static func linkTooLong(_ raw: String) -> Bool {
        raw.trimmingCharacters(in: .whitespacesAndNewlines).count > maxLink
    }

    /// The link a "cast a link" step may hold: http:// or https:// with a host, no spaces, at most
    /// `maxLink` characters; nil otherwise.
    public static func link(_ raw: String) -> String? {
        let s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard s.count <= maxLink else { return nil }
        let bad = CharacterSet.whitespacesAndNewlines.union(.controlCharacters)
        guard s.unicodeScalars.allSatisfy({ !bad.contains($0) }),
              let c = URLComponents(string: s), let scheme = c.scheme?.lowercased(),
              scheme == "http" || scheme == "https", !(c.host ?? "").isEmpty else { return nil }
        return s
    }

    public static func typed(_ raw: String) -> String { String(raw.prefix(maxText)) }

    /// English; the UI translates the pieces (`tr("Open: ") + name`).
    public var parts: (String, String?) {
        switch self {
        case .wake: return ("Turn on", nil)
        case .off: return ("Turn off", nil)
        case .app(let a): return ("Open: ", a.name)
        case .volume(let p): return ("Volume: ", "\(p)%")
        case .key(let id, _): return ("Button: ", TVKey.sceneKeys.first { $0.id == id }?.title ?? id)
        case .wait(let s): return ("Wait: ", "\(s) s")
        case .sleepTimer(let m): return ("Sleep timer: ", "\(m) min")
        case .castTab: return ("Cast the browser tab", nil)
        case .castClipboard: return ("Cast the copied link", nil)
        case .cast(let url): return ("Cast: ", String(url.prefix(60)))
        case .text(let t): return ("Type: ", String(t.prefix(40)))
        case .screenshot: return ("Screenshot to Pictures", nil)
        case .live: return ("Open LIVE (screen)", nil)
        }
    }

    /// " ×3" after a key pressed several times.
    public var repeatSuffix: String {
        if case .key(_, let n) = self, Self.presses(n) > 1 { return " ×\(Self.presses(n))" }
        return ""
    }

    public var label: String { parts.0 + (parts.1 ?? "") + repeatSuffix }
}

/// The shape Swift synthesizes for an enum (`{"key":{"_0":"home"}}`), written by hand so a key's
/// `times` can be absent: scenes saved before it existed decode, and it is left out when 1.
extension SceneStep: Codable {
    private struct Name: CodingKey {
        var stringValue: String
        var intValue: Int? { nil }
        init(_ s: String) { stringValue = s }
        init?(stringValue: String) { self.stringValue = stringValue }
        init?(intValue: Int) { return nil }
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: Name.self)
        guard c.allKeys.count == 1, let name = c.allKeys.first else {
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "one step expected"))
        }
        let v = try c.nestedContainer(keyedBy: Name.self, forKey: name)
        switch name.stringValue {
        case "wake": self = .wake
        case "off": self = .off
        case "app": self = .app(try v.decode(FavoriteApp.self, forKey: Name("_0")))
        case "volume": self = .volume(percent: try v.decode(Int.self, forKey: Name("percent")))
        case "key":
            self = .key(try v.decode(String.self, forKey: Name("_0")),
                        times: Self.presses(try v.decodeIfPresent(Int.self, forKey: Name("times")) ?? 1))
        case "wait": self = .wait(seconds: try v.decode(Int.self, forKey: Name("seconds")))
        case "sleepTimer": self = .sleepTimer(minutes: try v.decode(Int.self, forKey: Name("minutes")))
        case "castTab": self = .castTab
        case "castClipboard": self = .castClipboard
        case "cast": self = .cast(url: try v.decode(String.self, forKey: Name("url")))
        case "text": self = .text(try v.decode(String.self, forKey: Name("_0")))
        case "screenshot": self = .screenshot
        case "live": self = .live
        default:
            throw DecodingError.dataCorruptedError(forKey: name, in: c, debugDescription: "unknown step")
        }
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: Name.self)
        func body(_ name: String) -> KeyedEncodingContainer<Name> {
            c.nestedContainer(keyedBy: Name.self, forKey: Name(name))
        }
        switch self {
        case .wake: _ = body("wake")
        case .off: _ = body("off")
        case .app(let a):
            var v = body("app")
            try v.encode(a, forKey: Name("_0"))
        case .volume(let p):
            var v = body("volume")
            try v.encode(p, forKey: Name("percent"))
        case .key(let id, let n):
            var v = body("key")
            try v.encode(id, forKey: Name("_0"))
            if Self.presses(n) > 1 { try v.encode(Self.presses(n), forKey: Name("times")) }
        case .wait(let s):
            var v = body("wait")
            try v.encode(s, forKey: Name("seconds"))
        case .sleepTimer(let m):
            var v = body("sleepTimer")
            try v.encode(m, forKey: Name("minutes"))
        case .castTab: _ = body("castTab")
        case .castClipboard: _ = body("castClipboard")
        case .cast(let url):
            var v = body("cast")
            try v.encode(url, forKey: Name("url"))
        case .text(let t):
            var v = body("text")
            try v.encode(t, forKey: Name("_0"))
        case .screenshot: _ = body("screenshot")
        case .live: _ = body("live")
        }
    }
}

public struct TVScene: Codable, Hashable, Identifiable, Sendable {
    public var id = UUID()
    public var name: String
    /// Switch to this TV (by name) first; nil = whichever TV is selected.
    public var tv: String?
    public var steps: [SceneStep]

    public init(name: String, tv: String? = nil, steps: [SceneStep]) {
        self.name = name; self.tv = tv; self.steps = steps
    }

    /// What "New scene…" starts from.
    public static func template(app: FavoriteApp?) -> TVScene {
        var steps: [SceneStep] = [.wake]
        if let app { steps.append(.app(app)) }
        steps.append(.volume(percent: 20))
        return TVScene(name: "Movie night", steps: steps)
    }

    /// Ready-made scenes for work at a computer; `app` is the one "App check" opens.
    public static func readyMade(app: FavoriteApp?) -> [TVScene] {
        var check: [SceneStep] = [.wake]
        if let app { check.append(.app(app)) }
        check += [.wait(seconds: 5), .screenshot]
        return [
            TVScene(name: "Browser tab", steps: [.wake, .castTab, .volume(percent: 15)]),
            TVScene(name: "Copied link", steps: [.wake, .castClipboard]),
            TVScene(name: "Screenshot", steps: [.screenshot]),
            TVScene(name: "App check", steps: check),
            TVScene(name: "Screen on the computer", steps: [.wake, .live]),
            TVScene(name: "End of work", steps: [.key("home"), .wait(seconds: 1), .off]),
        ]
    }
}

public enum SceneStore {
    public static let defaultsKey = "scenes"

    public static func load(from store: UserDefaults = .standard) -> [TVScene] {
        read(store.data(forKey: defaultsKey)).scenes
    }

    /// The scenes this version can't read (a step from a newer one) stay in the stored list.
    public static func save(_ scenes: [TVScene], to store: UserDefaults = .standard) {
        let encoder = JSONEncoder()
        var entries = scenes.compactMap { try? encoder.encode($0) }
        guard entries.count == scenes.count else { return }
        entries += read(store.data(forKey: defaultsKey)).unread
        var data = Data("[".utf8)
        for (i, entry) in entries.enumerated() {
            if i > 0 { data.append(Data(",".utf8)) }
            data.append(entry)
        }
        data.append(Data("]".utf8))
        store.set(data, forKey: defaultsKey)
    }

    /// Scene by scene: one that doesn't decode is left out of the list and kept as it was stored.
    static func read(_ data: Data?) -> (scenes: [TVScene], unread: [Data]) {
        guard let data, let stored = (try? SafeJSON.object(with: data)) as? [Any] else {
            return ([], [])
        }
        let decoder = JSONDecoder()
        var scenes: [TVScene] = [], unread: [Data] = []
        for item in stored {
            guard let entry = try? JSONSerialization.data(withJSONObject: item, options: [.fragmentsAllowed]) else {
                continue
            }
            if let scene = try? decoder.decode(TVScene.self, from: entry) {
                scenes.append(scene)
            } else {
                unread.append(entry)
            }
        }
        return (scenes, unread)
    }

    /// Names stay unique (case-insensitively): "Movie night" twice becomes "Movie night 2".
    public static func uniqueName(_ name: String, among others: [TVScene]) -> String {
        let base = String(name.trimmingCharacters(in: .whitespaces).prefix(60))
        let taken = Set(others.map { $0.name.lowercased() })
        guard taken.contains(base.lowercased()) else { return base }
        var n = 2
        while taken.contains("\(base) \(n)".lowercased()) { n += 1 }
        return "\(base) \(n)"
    }
}

// MARK: - sleep timer

public enum SleepTimerMath {
    public static let choices = [15, 30, 45, 60, 90, 120]

    /// Minutes shown for what is left: rounded up, at least 1 while running.
    public static func minutesLeft(until deadline: Date, now: Date = Date()) -> Int {
        max(1, Int((deadline.timeIntervalSince(now) / 60).rounded(.up)))
    }
}
