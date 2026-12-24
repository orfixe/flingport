// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Samsung TVs as ordinary TVs of the panel (desktop `Hub` in
/// fling_samsung.py). AppState routes keys, typing, apps, casting and power here
/// when a Samsung TV is selected. Screen mirroring is not here: macOS has no
/// Miracast; Samsung TVs from 2018 on take AirPlay, which is macOS's own
/// Screen Mirroring (see docs/smart-view.md).
@MainActor
public final class SamsungHub {
    public let remote: SamsungRemote
    /// Called on every remote state change (AppState republishes).
    public var onChange: (() -> Void)?
    /// A status line for the panel (English; the panel translates), nil clears ours.
    public var onMessage: ((String?) -> Void)?

    public private(set) var known: [SamsungTV]
    private let defaults: UserDefaults
    private let discover: (@escaping @Sendable (SamsungTV) -> Void) async -> SamsungDiscovery.Found
    private let probe: (String) async -> SamsungTV?
    private var dlnaLocation: [String: String] = [:]
    private var dlnaControl: [String: URL] = [:]
    private var playing = false
    /// Play / pause is one button on the panel and two keys on a Samsung: the next press pauses.
    private var pauseNext = true
    /// powerOff is asking the TV whether it is on: one question at a time.
    private var offAsking = false
    /// Turn it off as soon as its link is back (the TV said "on", the remote had dropped).
    private var offWhenReady: (ip: String, until: Date)?
    /// When the power key last went as "off": a second one soon after would turn the TV back on.
    private var offSentAt: [String: Date] = [:]
    /// A TV that says no PowerState goes on answering for a minute or more after it was turned off
    /// (seen on a UE50NU7002: 25–95 s): it looks on, and a second "off" would send the toggling power
    /// key and turn it back on. For this long after FlingPort's own "off" such a TV counts as off.
    public static let offBlind: TimeInterval = 120
    var now: () -> Date = Date.init

    /// FlingPort turned this TV off a moment ago and the TV can't say whether it is on.
    public func turnedOffByUs(_ ip: String) -> Bool {
        guard let at = offSentAt[ip], abs(now().timeIntervalSince(at)) < Self.offBlind else { return false }
        return tv(ip: ip)?.saysPower != true
    }
    private var wakeTask: Task<Void, Never>?
    private var askedApps: Date?
    static let knownKey = "samsungTVs"

    public init(remote: SamsungRemote? = nil, defaults: UserDefaults = .standard,
                discover: (() async -> SamsungDiscovery.Found)? = nil,
                probe: ((String) async -> SamsungTV?)? = nil) {
        self.remote = remote ?? SamsungRemote()
        self.defaults = defaults
        self.discover = discover.map { all in { _ in await all() } } ?? { await SamsungDiscovery.discover(onTV: $0) }
        self.probe = probe ?? { await SamsungDiscovery.info(ip: $0) }
        self.known = (defaults.data(forKey: Self.knownKey))
            .flatMap { try? JSONDecoder().decode([SamsungTV].self, from: $0) } ?? []
        self.remote.onState = { [weak self] st in self?.remoteChanged(st) }
        self.remote.onApps = { [weak self] in self?.onChange?() }
    }

    // MARK: - the list

    public func tv(ip: String) -> SamsungTV? { known.first { $0.ip == ip } }
    public var current: SamsungTV? { remote.tv }
    public var ready: Bool { remote.state == .ready }

    /// The search for the list: TVs that answer, each as it does; the known ones are asked directly
    /// at the same time (a TV that missed the search is still there).
    func find(report: @escaping TVFindSource.Report) async {
        let kept = known.map(\.ip)
        await withTaskGroup(of: Void.self) { group in
            for ip in kept {
                group.addTask { @MainActor in
                    guard let tv = await self.probe(ip), !Task.isCancelled else { return }
                    self.heard([tv], report)
                }
            }
            group.addTask { @MainActor in
                let found = await self.discover { tv in Task { @MainActor in self.heard([tv], report) } }
                self.dlnaLocation.merge(found.dlna) { $1 }
                self.heard(found.tvs, report)
            }
        }
    }

    private func heard(_ tvs: [SamsungTV], _ report: TVFindSource.Report) {
        guard !tvs.isEmpty else { return }
        remember(tvs)
        report(tvs.map { TVFound($0.device, way: .samsung) })
    }

    /// Is a Samsung answering there? Nothing is kept yet (`keep`).
    func look(at ip: String) async -> SamsungTV? { await probe(ip) }
    func keep(_ tv: SamsungTV) { remember([tv]) }

    func forget(ip: String) {
        if remote.tv?.ip == ip { select(ip: nil) }
        known.removeAll { $0.ip == ip }
        if let data = try? JSONEncoder().encode(known) { defaults.set(data, forKey: Self.knownKey) }
    }

    private func remember(_ tvs: [SamsungTV]) {
        for tv in tvs {
            known.removeAll { $0.ip == tv.ip || (!tv.mac.isEmpty && $0.mac == tv.mac) }
            known.append(tv)
        }
        if let data = try? JSONEncoder().encode(known) { defaults.set(data, forKey: Self.knownKey) }
    }

    // MARK: - selection and the remote

    public func select(ip: String?) {
        wakeTask?.cancel()
        playing = false
        pauseNext = true
        offWhenReady = nil
        held.removeAll()                       // a press for the TV before goes nowhere else
        if let ip, let tv = tv(ip: ip) {
            if remote.tv?.ip != ip || remote.state != .ready { remote.connect(tv) }
        } else {
            remote.close()
        }
    }

    /// FlingPort starts with this TV chosen.
    func resume(ip: String) { if let tv = tv(ip: ip) { remote.resume(tv) } }

    /// The setup row's "Set Up Power…" for a Samsung: connect, the TV asks Allow.
    public func connect() {
        guard let tv = remote.tv else { return }
        remote.connect(tv)
    }

    /// By itself: the TV isn't made to ask again and again.
    func connectQuietly() {
        guard let tv = remote.tv else { return }
        remote.connect(tv, asking: .once)
    }

    private var pressAllow: String { remote.heldBack ? TVKeyText.again : SamsungText.pressAllow }

    private func remoteChanged(_ st: SamsungRemote.State) {
        if [.ready, .error, .denied].contains(st), let off = offWhenReady {
            offWhenReady = nil
            // The sleep timer found the link down and the TV on. It may have gone to sleep while
            // the link came back: it is asked again, not sent the key on the old answer.
            if st == .ready, off.ip == remote.tv?.ip, Date() < off.until {
                Task { [weak self] in await self?.powerOff(only: off.ip) }    // that TV, not one chosen since
            }
        }
        switch st {
        case .ready: sendHeld()
        case .denied, .error: held.removeAll()
        default: break
        }
        switch st {
        case .ready, .off, .connecting: onMessage?(nil)
        case .waiting: onMessage?(pressAllow)
        case .denied: onMessage?(SamsungText.denied)
        case .error: onMessage?(SamsungText.noAnswer)
        }
        onChange?()
    }

    public var statusLine: String {
        switch remote.state {
        case .ready: return "Samsung"
        case .waiting: return pressAllow
        case .connecting: return "Connecting to the TV…"
        case .denied: return "Samsung · not allowed on the TV"
        case .off, .error: return "Samsung · the TV doesn't answer"
        }
    }

    /// The TV answers but its remote is down (standby and back with the network kept, a Wi-Fi blip):
    /// no "TV is back" ever comes for that, so the remote stayed down until "Try again". Each online
    /// check that finds it answering brings the remote back, at most once in `linkRetry`, and only
    /// with a saved token — without one each try would put "Allow?" on the TV again (PC 42f394e).
    public static let linkRetry: TimeInterval = 30
    private var lastLinkTry: Date?

    @discardableResult
    public func linkUpAgain(now: Date = Date()) -> Bool {
        guard let tv = remote.tv, [.off, .error].contains(remote.state), remote.hasToken else { return false }
        if let last = lastLinkTry, abs(now.timeIntervalSince(last)) < Self.linkRetry { return false }
        lastLinkTry = now
        ATVLog.shared.log("samsung", "\(tv.ip) answers, its remote is \(remote.state): reconnecting")
        remote.connect(tv, asking: .once)
        return true
    }

    private func reconnect() {
        if let tv = remote.tv, [.off, .error].contains(remote.state) { remote.connect(tv) }
    }

    // MARK: - keys, text, apps

    public func key(_ code: Int32) {
        if code == 26 || code == 224, remote.state != .ready {      // power with no remote: wake it
            powerOn(); return
        }
        if let ip = remote.tv?.ip, turnedOffByUs(ip) {
            if code == 224 { powerOn(); return }                    // "on" for the TV FlingPort has just turned off
            if code == 223 { return }                               // "off": it is off, the key would toggle it on
        }
        // KEY_PLAY never pauses: pause and play in turn (as an LG does, and the PC build)
        let name = code == 85 ? (pauseNext ? "KEY_PAUSE" : "KEY_PLAY") : SamsungProtocol.androidKeys[code]
        guard let name else { return }
        if remote.key(name) {
            if code == 85 { pauseNext.toggle() }
            // the power key from the panel after FlingPort's own "off": the TV is on again
            if code == 26, let ip = remote.tv?.ip { offSentAt[ip] = nil }
        } else {
            if code != 26 && code != 224 { hold(.key(code)) }      // power never waits
            reconnect()
        }
    }

    /// A key for the ones who wait to hear whether it arrived (mini apps, the desktop remotes): true once
    /// the TV has read it. A TV that answers no pings can't be asked: there "it went out" has to do.
    /// One that waited for the link and didn't go in time is forgotten: it must not come after "not sent".
    func pressed(_ code: Int32, within limit: TimeInterval = KeyWent.wait) async -> Bool {
        guard let ip = remote.tv?.ip else { return false }
        let end = ContinuousClock.now + .seconds(limit), since = Date()
        key(code)
        while !ready {
            guard remote.tv?.ip == ip, [.connecting, .waiting].contains(remote.state), ContinuousClock.now < end,
                  !Task.isCancelled else {
                // its own one only: the same key may have been pressed in the panel since
                if let i = held.firstIndex(where: { $0.what == .key(code) && $0.at >= since }) { held.remove(at: i) }
                return false
            }
            try? await Task.sleep(for: .milliseconds(30))
        }
        guard remote.tv?.ip == ip else { return false }
        return await remote.arrived(within: KeyWent.seconds(to: end)) ?? true
    }

    public func text(_ s: String) {
        guard !s.isEmpty else { return }
        if !remote.text(s) { hold(.text(s)); reconnect() }
    }

    // MARK: - presses made while the link is down (PC 7a26c67)

    /// A key or text sent while the TV's remote socket was down (standby, a Wi-Fi blink) was
    /// thrown away while the link came back, so the first press after every drop did nothing. It
    /// is held now and sent once the link is ready again, in order, only to the same TV and only
    /// within `holdFor`. A failed or refused link, or another TV chosen, forgets it. Power keys
    /// never wait: a late toggle would turn the TV back on (they wake it instead, `key`).
    public static let holdFor: TimeInterval = 4
    enum Held: Equatable { case key(Int32), text(String) }
    private(set) var held: [(what: Held, ip: String, at: Date)] = []

    private func hold(_ what: Held) {
        guard let ip = remote.tv?.ip else { return }
        // a key held down meanwhile: a few of it, not dozens at once (Del is typing: each one counts)
        if what != .key(LiveTyping.delKey), case .key = what,
           held.suffix(AndroidTVRemote.maxWaitingKeys).filter({ $0.what == what }).count == AndroidTVRemote.maxWaitingKeys { return }
        held.append((what, ip, Date()))
    }

    private func sendHeld(now: Date = Date()) {
        let due = held.filter { $0.ip == remote.tv?.ip && now.timeIntervalSince($0.at) <= Self.holdFor }
        held.removeAll()
        for h in due {
            switch h.what {
            case .key(let code): key(code)
            case .text(let s): text(s)
            }
        }
    }

    /// The apps the TV says it has, as tiles, by name; [] until it answers.
    public func tvApps() -> [FavoriteApp] {
        if remote.apps.isEmpty, ready, askedApps.map({ Date().timeIntervalSince($0) > 5 }) ?? true {
            askedApps = Date()
            remote.requestApps()            // asked once at connect; some sets answer late
        }
        return remote.apps
            .filter { TizenLink.isAppID($0.id) }
            .sorted { $0.name.lowercased() < $1.name.lowercased() }
            .map { FavoriteApp(name: $0.name, link: TizenLink(id: $0.id, type: $0.type).link, package: "") }
    }

    /// A tile: one of the TV's own apps by its id, else by its name.
    public func launch(_ app: TVApp) {
        guard let own = TizenLink(app.link) else { launch(appNamed: app.name); return }
        if remote.launch(appId: own.id, type: own.type) { pauseNext = true }      // something new plays
        else { reconnect(); onMessage?(SamsungText.noAnswer) }
    }

    /// An app from the panel's grid, by its name.
    public func launch(appNamed name: String) {
        guard let app = SamsungProtocol.app(named: name, installed: remote.apps) else {
            onMessage?(SamsungText.unknownApp); return
        }
        if remote.launch(appId: app.id, type: app.type) { pauseNext = true }
        else { reconnect(); onMessage?(SamsungText.noAnswer) }
    }

    // MARK: - power

    public func powerOn() {
        guard let tv = remote.tv ?? known.first else { return }
        // turned off by FlingPort a moment ago, still on the network with its remote open: Wake-on-LAN
        // does nothing to it yet, the power key turns it on
        if remote.tv?.ip == tv.ip, remote.state == .ready, turnedOffByUs(tv.ip), remote.key("KEY_POWER") {
            offSentAt[tv.ip] = nil
            return
        }
        offSentAt[tv.ip] = nil
        guard SamsungDiscovery.wake(mac: tv.mac, ip: tv.ip) else {
            onMessage?(SamsungText.noMAC); return
        }
        onMessage?("Turning the TV on…")
        wakeTask?.cancel()
        let probe = self.probe
        wakeTask = Task { [weak self] in
            for _ in 0..<10 {
                try? await Task.sleep(for: .milliseconds(1500))
                if Task.isCancelled { return }
                if let info = await probe(tv.ip), info.isOn {
                    guard let self, !Task.isCancelled else { return }
                    self.onMessage?(nil)
                    self.remote.connect(info)
                    return
                }
            }
            self?.onMessage?(SamsungText.powerOnHint)
        }
    }

    /// Off only (the sleep timer, a scene's step, "Turn off"). The power key toggles and
    /// the remote can stay connected in standby, so the TV is asked first and the key goes only
    /// to one that says it is on: no answer means off or away, and a key sent on a guess would
    /// turn a sleeping TV on. One question at a time, and no second "off" within 15 s of the
    /// key — two keys would toggle it back.
    /// `only`: the TV this "off" was meant for, when it waited for the link.
    /// True: the power key went to the TV now (the sleep timer's "the TV was turned off").
    @discardableResult
    public func powerOff(only: String? = nil) async -> Bool {
        guard let tv = remote.tv, !offAsking else { return false }
        if let only, tv.ip != only { return false }
        if let at = offSentAt[tv.ip], abs(now().timeIntervalSince(at)) < 15 { return true }   // it is turning off
        offAsking = true
        let info = await probe(tv.ip)
        offAsking = false
        guard let info, info.isOn, remote.tv?.ip == tv.ip else { return false }      // another TV meanwhile
        // the router gave its address to another Samsung: not that one
        if !tv.mac.isEmpty, !info.mac.isEmpty, info.mac.lowercased() != tv.mac.lowercased() { return false }
        remember([info])                                   // whether it says its power, for `turnedOffByUs`
        if turnedOffByUs(tv.ip) { return true }            // off already: its "on" is only an answer
        if remote.state == .ready {
            guard remote.key("KEY_POWER") else { return false }
            offSentAt[tv.ip] = now()
            return true
        }
        offWhenReady = (tv.ip, Date().addingTimeInterval(20))     // it is on, the link dropped: off once it is back
        reconnect()
        return false
    }

    // MARK: - casting

    /// A link to the TV: media files over DLNA, YouTube in its YouTube app,
    /// everything else in the TV's browser. Returns an error line, nil on success.
    public func cast(_ url: String, kind: CastKind) async -> String? {
        guard let tv = remote.tv else { return "No device selected" }
        switch kind {
        case .notCastable(let reason):
            return reason
        case .directMedia:
            return await playDLNA(url, title: URL(string: url)?.lastPathComponent ?? url, on: tv)
        case .youtube:
            let meta = SamsungProtocol.youtubeID(url).map { "v=\($0)" } ?? ""
            if remote.launch(appId: SamsungProtocol.youtubeApp, type: 2, meta: meta) { pauseNext = true; return nil }
        case .extractableSite:
            if remote.launch(appId: SamsungProtocol.browserApp, type: 4, meta: url) { return nil }
        }
        reconnect()
        return SamsungText.noAnswer
    }

    func playDLNA(_ url: String, title: String, on tv: SamsungTV) async -> String? {
        var control = dlnaControl[tv.ip]
        if control == nil {
            control = await SamsungDLNA.findControl(ip: tv.ip, location: dlnaLocation[tv.ip])
        }
        guard let control else { return SamsungText.noDLNA }
        dlnaControl[tv.ip] = control
        do {
            try await SamsungDLNA.play(control, url: url, title: title, mime: SamsungDLNA.mime(for: url))
            playing = true
            return nil
        } catch {
            dlnaControl[tv.ip] = nil                 // it may have moved (the TV restarted): looked for again next time
            return "The TV didn't accept the video (\(Self.describe(error)))."
        }
    }

    /// "Toggle" (play / pause) or "Stop": over DLNA when FlingPort sent something
    /// there, else the remote's play / stop keys.
    public func transport(_ action: String) async {
        if let ip = remote.tv?.ip, let control = dlnaControl[ip] {
            let soapAction = action == "Stop" ? "Stop" : (playing ? "Pause" : "Play")
            let args = soapAction == "Play" ? "<Speed>1</Speed>" : ""
            if (try? await SamsungDLNA.soap(control, action: soapAction, args: args)) != nil {
                playing = soapAction == "Play"
                return
            }
        }
        key(action == "Stop" ? 86 : 85)
    }

    static func describe(_ error: Error) -> String {
        if case SamsungDLNA.Failure.soap(let status, _) = error { return "HTTP \(status)" }
        return (error as NSError).localizedDescription
    }
}

/// The hub's longer lines, in one place for L10n.
public enum SamsungText {
    public static let pressAllow = "Press Allow on the TV screen"
    public static let denied = "The TV refused the connection. On the TV: General → External Device Manager → Device Connection Manager — allow Fling."
    public static let noAnswer = "The TV doesn't answer — it's off or on another network."
    public static let unknownApp = "FlingPort doesn't know this app on Samsung — open it with the remote."
    public static let noMAC = "FlingPort doesn't know the TV's MAC address yet — turn the TV on once with its remote so FlingPort can remember it."
    public static let powerOnHint = "To turn on over the network, on the TV: General → Network → Expert Settings → Power On with Mobile."
    public static let noDLNA = "The TV doesn't support DLNA or it's off."
    public static let noVoice = "Voice search isn't available on Samsung TVs — type instead."
}
