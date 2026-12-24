// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what FlingPort can ask of a TV. One list for every kind of TV and every place that shows a button.
public enum TVOperation: String, CaseIterable, Sendable {
    case remote, apps, volume, volstep, mute, inputs, channels, off, on, settings, media, cast, sleep, adb
}

/// Port: what is known about one operation on the chosen TV.
public enum TVAnswer: String, Sendable {
    case yes, no
    /// Nothing says yes or no yet.
    case unknown
    /// It would work after pairing or an "Allow" on the TV.
    case ask
    /// It works on this TV, which doesn't answer now.
    case down
}

/// Port: the chosen TV's answers, one per operation.
public struct TVProfile: Equatable, Sendable {
    public var answers: [TVOperation: TVAnswer]
    public init(answers: [TVOperation: TVAnswer] = [:]) { self.answers = answers }
    public subscript(_ o: TVOperation) -> TVAnswer { answers[o] ?? .unknown }

    /// Worth a button on a TV that let this Mac in: not a "no", and nothing to allow first.
    func isOpen(_ o: TVOperation) -> Bool { self[o] != .no && self[o] != .ask }
}

/// Port: a stick or a box has no inputs of its own to choose from (the PC's `_BOX`).
enum TVBox {
    private static let words = try! NSRegularExpression(
        pattern: #"\b(tv ?box|mi ?box|box|stick|chromecast|shield|streamer|dongle|onn)\b|\bMIBOX|\bMiTV-(AFKR|AYFR|AESP)"#,
        options: .caseInsensitive)
    static func says(_ text: String) -> Bool { words.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil }
}

extension NetTVKind {
    /// Its "settings" key opens the TV's own menu (the PC's `_MENU`); on a Roku or a Philips it is another button.
    var opensMenu: Bool { [.webos, .vizio, .vidaa, .viera].contains(self) }

    /// What this kind has over its remote, whatever its link is now: true, or false for a certain "no". `caps`: this TV's own.
    func offers(_ o: TVOperation, caps: NetTVCapabilities) -> Bool {
        if self == .vidaa { return false }                                  // no remote on the Mac yet
        switch o {
        case .remote: return caps.contains(.dpad)
        case .apps: return caps.contains(.apps)
        case .volume: return caps.contains(.volumeLevel)
        case .volstep: return caps.contains(.volumeKeys)
        case .mute: return caps.contains(.volumeKeys) && has(key: ATVKeyCode.volumeMute)
        case .inputs: return has(key: TVKey.input)
        case .channels: return has(key: TVKey.channelUp)
        case .off, .sleep: return caps.contains(.power)
        case .on: return caps.contains(.power) && self != .viera            // NetTVText.noWake
        case .settings: return opensMenu && has(key: TVKey.settings)
        case .media: return caps.contains(.transport)
        case .cast: return caps.contains(.cast)
        case .adb: return self == .firetv
        }
    }
}

public extension AppState {
    /// What the chosen TV can do, from what FlingPort already knows: nothing is asked of the TV here.
    /// `adb`: the address ADB is connected to now (ADBController.connectedClient), nil without one.
    func tvProfile(adb: String?) -> TVProfile {
        guard let tv = selectedDevice else { return TVProfile() }
        var a: [TVOperation: TVAnswer] = [:]
        for o in TVOperation.allCases {
            if isSamsungSelected { a[o] = samsungAnswer(o) }
            else if let net = selectedNetTV { a[o] = netAnswer(o, net, linked: adb == tv.ip) }
            else { a[o] = androidAnswer(o, tv, linked: adb == tv.ip) }
        }
        return TVProfile(answers: a)
    }

    /// A box or a stick: nil when nothing says so.
    internal var selectedIsBox: Bool? {
        guard let d = selectedDevice else { return nil }
        if let cec = cecVolume { return !cec.selfIsTV }
        return TVBox.says(d.model + " " + d.name) ? true : nil
    }
}

extension AppState {
    private var awayNow: Bool { selectedDevice.map { tvOnline[$0.ip] == false } ?? false }

    /// The level: what `takesVolumeLevel` says, as far as it is known.
    private func levelAnswer(link: TVAnswer) -> TVAnswer {
        if awayNow { return .down }
        switch mainVolume {
        case .level: return takesVolumeLevel ? .yes : .no
        case .waiting: return .unknown
        case .keys: return takesVolumeLevel ? .unknown : link == .ask ? .ask : .no
        }
    }

    // MARK: - Samsung

    private func samsungAnswer(_ o: TVOperation) -> TVAnswer {
        guard let hub = samsung, let tv = selectedSamsung else { return .unknown }
        let link = linkAnswer(ready: hub.ready, waits: hub.remote.state == .waiting || hub.remote.state == .denied,
                              allowed: hub.remote.hasToken, untried: hub.remote.state == .off)
        switch o {
        case .volume: return levelAnswer(link: link)
        case .inputs, .channels, .settings, .media, .mute, .volstep, .remote, .apps, .cast, .off, .sleep: return link
        case .on: return wakeAnswer(hasCard: !tv.mac.isEmpty)
        case .adb: return .no
        }
    }

    /// `untried`: nothing was tried yet, so with the TV not looked at either nothing is known.
    private func linkAnswer(ready: Bool, waits: Bool, allowed: Bool, untried: Bool) -> TVAnswer {
        if awayNow { return .down }
        if ready { return .yes }
        if waits || !allowed { return .ask }
        return untried && selectedDevice.flatMap({ tvOnline[$0.ip] }) == nil ? .unknown : .down
    }

    /// Wake-on-LAN: whether the TV's own setting lets it wake nobody can say; without its card nothing can be sent.
    private func wakeAnswer(hasCard: Bool) -> TVAnswer { hasCard ? .unknown : .no }

    // MARK: - LG, Roku, Philips…

    private func netAnswer(_ o: TVOperation, _ tv: NetTV, linked: Bool) -> TVAnswer {
        guard let hub = netTV else { return .unknown }
        guard tv.kind.offers(o, caps: hub.capabilities ?? tv.kind.capabilities) else { return .no }
        // a PIN or a key of theirs has no window on the Mac yet
        if NetTVHub.unfinished.contains(tv.kind) { return .ask }
        let link = linkAnswer(ready: hub.ready, waits: hub.state == .waiting || hub.state == .denied || hub.kodiLoginAsked,
                              allowed: hub.asksNothing, untried: hub.state == .off)
        switch o {
        case .on where tv.kind == .roku || tv.kind == .firetv: return link
        case .on: return wakeAnswer(hasCard: !tv.mac.isEmpty || !tv.mac2.isEmpty)
        case .adb: return linked ? .yes : link
        default: return link
        }
    }

    // MARK: - Android TV, Google TV, Chromecast

    private func androidAnswer(_ o: TVOperation, _ tv: DeviceInfo, linked: Bool) -> TVAnswer {
        let online = tvOnline[tv.ip], port = hasRemotePort[tv.ip]
        let isCast = port == false && !tvPaired                            // nothing to pair with
        let link: TVAnswer
        if tvPaired {
            var trying = false
            if case .connecting = tvLinkPhase { trying = true }
            if online == false { link = .down }
            else if atvLink.phase == .up || (online == true && !trying) { link = .yes }
            else { link = trying ? .down : .unknown }
        } else if isCast { link = .no }
        else if port == true || kind(of: tv) == .androidTV { link = online == false ? .down : .ask }
        else { link = .unknown }
        let cast: TVAnswer = !hasCast || Tailnet.castBlockedReason(tv) != nil ? .no
            : online == false ? .down : online == true ? .yes : .unknown
        switch o {
        case .remote, .apps: return link
        case .channels: return link == .yes ? .unknown : link              // not every TV set has a tuner, and none says so
        case .inputs:
            if selectedIsBox == true || link == .no { return .no }
            return link == .yes && selectedIsBox == nil ? .unknown : link
        case .volume: return levelAnswer(link: link)
        case .volstep: return mainIsBehindBox ? .yes : link == .yes || !mainIsCast ? link : levelAnswer(link: link)
        case .mute: return mainIsBehindBox ? .yes : link
        case .off, .sleep, .settings: return linked ? .yes : link
        case .on:
            if linked || (link == .yes && tvIsOn != nil) { return .yes }
            if online == false { return wakeAnswer(hasCard: TVMACBook.shared.mac(for: tv.ip) != nil) }
            return isCast ? cast : link == .ask || link == .yes ? .unknown : link
        case .media: return status.hasMedia && cast != .no ? cast : link
        case .cast: return cast
        case .adb:
            if linked { return .yes }
            if isCast { return .no }
            if adbPorts.port(for: tv.ip) != nil { return .down }
            return port == true || kind(of: tv) == .androidTV ? (online == false ? .down : .ask) : .unknown
        }
    }
}

// MARK: - for the mini apps

/// `flingport.state().can`: what the chosen TV takes, one shape with the PC (fling_widgettv.can).
public struct WidgetCan: Equatable, Sendable {
    public enum Launch: Equatable, Sendable { case yes, page, no }
    /// Names of `flingport.key`.
    public var keys: Set<String> = []
    public var volume = false
    /// `page`: a video's page, not a site's front page.
    public var launch = Launch.no

    public init(keys: Set<String> = [], volume: Bool = false, launch: Launch = .no) {
        self.keys = keys; self.volume = volume; self.launch = launch
    }

    var object: [String: Any] {
        ["keys": WidgetKeys.spelled(keys), "volume": volume, "launch": launch == .page ? "page" as Any : launch == .yes]
    }

    /// Does a quick key do anything here? The card decides the same way (MMM-FlingPortKeys.js, key_works).
    func works(_ steps: Any?) -> Bool {
        (steps as? [Any] ?? []).contains { step in
            guard let s = step as? [String: Any] else { return false }
            if let k = s["key"] as? String {
                if WidgetKeys.code(k).map({ c in keys.contains { WidgetKeys.codes[$0] == c } }) == true { return true }
            }
            if let l = s["launch"] as? String, launch == .yes || (launch == .page && !["", "/"].contains(URLComponents(string: l)?.path ?? "")) {
                return true
            }
            return volume && (s["volume"] != nil || s["quiet"] != nil)
        }
    }
}

public extension AppState {
    /// nil: no TV is chosen.
    var widgetCan: WidgetCan? {
        guard selectedDevice != nil else { return nil }
        let p = tvProfile(adb: adbTo()), own = isSamsungSelected || isNetTVSelected
        var out = WidgetCan()
        out.volume = takesVolumeLevel && p[.volume] != .no
        if own || tvPaired {
            out.keys = Set(WidgetKeys.codes.filter { hasKey($0.value) }.keys)
            if p[.off] == .no { out.keys.remove("POWER") }
        } else {
            if mainIsBehindBox { out.keys = ["VOLUME_UP", "VOLUME_DOWN", "MUTE"] }
            if status.hasMedia { out.keys.insert("PLAY_PAUSE") }           // casting only: what is cast can be paused
        }
        if isSamsungSelected { out.launch = .yes }
        else if let kind = selectedNetTV?.kind { out.launch = kind == .kodi ? .page : p[.apps] == .no ? .no : .yes }
        else { out.launch = tvPaired ? .yes : p[.cast] == .no ? .no : .page }
        return out
    }

    /// An "off", now or by the sleep timer, reaches this TV.
    var turnsOff: Bool {
        guard selectedDevice != nil else { return false }
        return isSamsungSelected || isNetTVSelected ? tvProfile(adb: adbTo())[.off] != .no : tvPaired || adbTo() == selectedDevice?.ip
    }

    /// Has this card anything to do on the chosen TV? Only FlingPort's own are ever left out (fling_widgettv.fits).
    /// With no TV the panel's own card says so: once is enough. `sleeping`: a timer runs, or has just turned the TV off.
    func fits(_ w: InstalledWidget, sleeping: Bool) -> Bool {
        switch BundledWidget.catalogName(w.module) {
        case BundledWidget.sleepModule: return selectedDevice != nil && (turnsOff || sleeping)
        case BundledWidget.keysModule:
            guard let can = widgetCan else { return false }
            guard let keys = WidgetJSON.object(w.config)?["keys"] as? [Any], !keys.isEmpty else { return true }
            return keys.contains { can.works(($0 as? [String: Any])?["steps"]) }
        case "MMM-FlingPortVolume": return widgetCan.map(\.volume) ?? false
        case "MMM-FlingPortAbout": return status.hasMedia && !(status.title ?? "").trimmingCharacters(in: .whitespaces).isEmpty      // nothing to tell about
        case "MMM-FlingPortFavorites":
            guard let can = widgetCan, can.launch != .no else { return false }
            let links = (WidgetJSON.object(w.config)?["items"] as? [Any] ?? []).compactMap { ($0 as? [String: Any])?["url"] as? String }
            return links.isEmpty || can.works(links.map { ["launch": $0] })
        case let name:
            guard let keys = Self.oneKeyCards[name] else { return true }
            return widgetCan.map { !$0.keys.isDisjoint(with: keys) } ?? false
        }
    }
    /// The cards that are one key, or two.
    private static let oneKeyCards: [String: Set<String>] = [
        "MMM-FlingPortHome": ["HOME"], "MMM-FlingPortBack": ["BACK"], "MMM-FlingPortInfo": ["INFO"], "MMM-FlingPortSource": ["INPUT"],
        "MMM-FlingPortMute": ["MUTE"], "MMM-FlingPortPlay": ["PLAY_PAUSE"], "MMM-FlingPortVolStep": ["VOLUME_UP", "VOLUME_DOWN"],
        "MMM-FlingPortChannels": ["CHANNEL_UP", "CHANNEL_DOWN"],
    ]
}
