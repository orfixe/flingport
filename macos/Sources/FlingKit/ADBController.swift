// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: "ADB in one click" (Windows / Linux 0.5.4) for the Mac panel — the
/// TV's ADB ports from mDNS, its own remembered port, "Allow" on the TV, the
/// 6-digit pairing code, IP and ports by hand as a fallback — plus what the
/// TV really plays, a screenshot and installing an APK.
///
/// All adb calls are blocking subprocesses and run off the main actor.
@MainActor
public final class ADBController: ObservableObject {

    public enum Link: Equatable {
        /// Not tried yet for this TV.
        case unknown
        /// adb isn't on this Mac.
        case missing
        case working
        case connected(port: Int)
        /// The TV shows "Allow debugging?" — FlingPort connects once it's pressed.
        case waitingAllow
        /// The TV shows "Pair with code" — six digits needed.
        case needsCode
        /// No ADB port answers: debugging is off. FlingPort connects once it's on.
        case debuggingOff
        case failed(String)
    }

    @Published public private(set) var link: Link = .unknown
    @Published public private(set) var nowPlaying: ADBNowPlaying = .idle
    /// A plain-words result of the last action (error or done).
    @Published public private(set) var message: String?
    @Published public private(set) var messageIsError = false
    @Published public private(set) var busy = false
    /// Two can be at it: "Close app" while an APK is on its way.
    private var working = 0 { didSet { if busy != (working > 0) { busy = working > 0 } } }
    /// The TV this controller works with (the panel's selected TV, or one typed by hand).
    @Published public private(set) var ip: String?

    public var isConnected: Bool { if case .connected = link { return true }; return false }

    #if DEBUG
    /// Development only (ShotApps.swift): what a TV could have said.
    public func shot(_ np: ADBNowPlaying, _ link: Link = .unknown) { nowPlaying = np; self.link = link }
    #endif

    /// Set by the app: is the panel open? (Polls faster then.)
    public var panelOpen = false { didSet { if panelOpen && !oldValue { pollSoon() } } }
    /// Set by the app: is a Cast session on? (Polls every 10 s then, panel closed.)
    public var somethingCasting: () -> Bool = { false }
    /// Optional artwork/duration lookup for a title (YouTube search in the app).
    public var artworkLookup: (@Sendable (String, String?) async -> (URL, TimeInterval?)?)?

    private let locate: () -> String?
    private let makeClient: (String) -> ADBClient
    private var client: ADBClient?
    private var watchTask: Task<Void, Never>?
    private var pollTask: Task<Void, Never>?
    private var upTask: Task<Void, Never>?
    private var polling = false
    private var lastPoll = Date.distantPast
    private var cecTask: Task<Void, Never>?
    /// Per-TV quiet period after a refusal, so polling never re-prompts the TV.
    private var backoff: [String: Date] = [:]
    /// Port (as on the PC): polls missed in a row; ADB that worked survives two on weak Wi-Fi.
    private var missed: [String: Int] = [:]
    static let missesToDrop = 3
    /// When ADB to a TV last came (back) up: what failed before that says nothing any more.
    public private(set) var upSince: [String: Date] = [:]
    /// TVs the person disconnected, or whose "Allow debugging?" was refused or left: no press connects those by itself.
    private var parted: Set<String> = []
    private var relink: (ip: String?, task: Task<Bool, Never>)?
    /// What the box last said about its HDMI-CEC volume, and who wants to know (AppState).
    public var onCECVolume: ((String, CECVolume?) -> Void)?
    private var cecReadAt: [String: Date] = [:]
    static let cecEvery: TimeInterval = 60
    /// Bumped around every switch FlingPort makes: a read begun before it is not believed.
    private var cecChange = 0
    @Published public private(set) var switchingCEC = false
    /// Boxes whose last HDMI-CEC question had no answer.
    private var cecSilent: Set<String> = []

    /// Will the box say soon what its HDMI-CEC does (`onCECVolume`)? Not one that is never asked
    /// (ADB was never on), is left alone now, or didn't answer that question last time.
    public func asksCEC(_ host: String) -> Bool {
        guard host == ip, let c = adb(), isConnected || c.savedPort(host) != nil, !cecSilent.contains(host) else { return false }
        if case .waitingAllow = link { return false }
        return backoff[host].map { $0 <= Date() } ?? true
    }
    private var artCache: [String: (URL, TimeInterval?)] = [:]
    private var clocks = AppClocks()

    /// Port (TVKeepAsk): the TV whose ADB is up and which has no answer yet to "Keep this TV reachable while it sleeps?".
    /// Nothing is written to it meanwhile. The panel asks while this is the chosen TV.
    @Published public private(set) var keepQuestion: String?
    private let keepAnswers: TVKeepAnswers
    private let keepMaster: @MainActor () -> Bool

    public init(locate: @escaping () -> String? = { ADBLocator.find() },
                makeClient: @escaping (String) -> ADBClient = { ADBClient(executable: $0) },
                keepAnswers: TVKeepAnswers = UserDefaultsTVKeepAnswers(),
                keepMaster: @escaping @MainActor () -> Bool = { PortSettings.shared.keepTVNet }) {
        self.locate = locate
        self.makeClient = makeClient
        self.keepAnswers = keepAnswers
        self.keepMaster = keepMaster
    }

    /// The person's answer to `keepQuestion`, kept for that TV. "Yes" is done at once while its ADB is still up; else the
    /// next time it comes up.
    public func answerKeep(_ yes: Bool, from: String = "") {
        guard let asked = keepQuestion else { return }
        keepAnswers.set(yes, for: asked)
        keepQuestion = nil
        // who answered: a yes nobody remembers pressing was seen once in testing
        ATVLog.shared.log("app", "\(asked): keep on the network asleep: answered \(yes ? "yes" : "no")\(from.isEmpty ? "" : " (\(from))")")
        guard yes, keepMaster(), asked == ip, isConnected, let c = adb() else { return }
        upTask = Task.detached(priority: .utility) { await offPool(.utility) { _ = TVKeepAwake.keep(ip: asked, adb: c) } }
    }

    /// adb, found again on each call until it is there (installing it needs no restart).
    private func adb() -> ADBClient? {
        if let client { return client }
        guard let path = locate() else { return nil }
        let c = makeClient(path)
        client = c
        return c
    }

    /// Port: adb and the TV while ADB is connected (the TV helper, Optimise TV), else nil.
    public var connectedClient: (client: ADBClient, ip: String)? {
        guard isConnected, let ip, let c = adb() else { return nil }
        return (c, ip)
    }

    /// Port: is this app on the TV at `tv`? Asked once (`pm path`, 5 s); unknown without ADB to
    /// that TV, on a timeout or an error (FavoriteApps.presence).
    public func presence(of package: String, tv: String?) async -> FavoriteApps.Presence {
        guard let cc = connectedClient, cc.ip == tv, let cmd = FavoriteApps.pmPathCommand(package) else { return .unknown }
        let c = cc.client, ip = cc.ip
        let out = await offPool(.userInitiated) { () -> String? in
            guard let r = try? c.shell(ip, cmd, timeout: 5), !r.timedOut else { return nil }
            return r.stdout
        }
        return FavoriteApps.presence(pmPath: out)
    }

    // MARK: - which TV

    /// The panel's TV changed: forget the other TV's link state.
    public func use(ip newIP: String?) {
        guard newIP != ip else { return }
        ip = newIP
        keepQuestion = nil                 // only the chosen TV is asked about, when its ADB is up
        stopWatch()
        nowPlaying = .idle
        message = nil
        link = .unknown
        // A TV that worked before reconnects quietly (no prompt: it already trusts this Mac).
        if let newIP, let c = adb(), c.savedPort(newIP) != nil { pollSoon() }
    }

    // MARK: - connect in one click

    /// One button: the selected TV, the port it announces (or the one that
    /// worked), and then whatever the TV needs.
    public func connect(ip typedIP: String? = nil, port typedPort: Int? = nil) async {
        if let typedIP, !typedIP.isEmpty {
            guard ADBParse.isIPv4(typedIP) else {
                fail("The TV's IP is four numbers with dots, e.g. 192.168.1.50."); return
            }
            if typedIP != ip { use(ip: typedIP) }
        }
        guard let ip else { fail("Choose a TV first (or type its IP by hand)."); return }
        guard let c = adb() else { link = .missing; return }
        stopWatch()
        backoff[ip] = nil
        link = .working
        message = nil
        let (reach, ann) = await offPool(.userInitiated) { () -> (ADBReach, ADBAnnounce) in
            let ann = c.mdns()[ip] ?? ADBAnnounce()
            return (c.reach(ip: ip, typed: typedPort, announce: ann), ann)
        }
        guard ip == self.ip else { return }
        // port: adb goes the system's way. The TV's ADB port answers on the Mac's own card and a VPN
        // has the way to it: the VPN is why, not debugging that is off
        if reach == .offline || reach == .closed, ann.pairing == nil, await vpnHides(ip, typedPort) {
            guard ip == self.ip else { return }
            link = .failed(TVFindText.vpnBlocks)
            fail(TVFindText.vpnBlocks)
            return
        }
        after(reach, announce: ann, ip: ip)
    }

    /// The TV's ADB port says ADB's hello through the Mac's own card while a VPN has the way there.
    var vpnHides: @Sendable (String, Int?) async -> Bool = { ip, port in
        guard TVReachability.tunnelled(ip) else { return false }
        return await TVReachability.talksBack(host: ip, port: UInt16(exactly: port ?? 5555) ?? 5555, timeout: 2)
    }

    /// LIVE got through to this TV over ADB: kept as after "Connect ADB". Without it the panel never asked
    /// a box what is behind it, and showed the box's own volume alone.
    public func worked(ip: String, port: Int) {
        guard let c = adb() else { return }
        // a port that is kept stays: this one may be wireless debugging's, good until the TV restarts
        if c.savedPort(ip) == nil { c.remember(port: port, for: ip) }
        guard ip == self.ip, !isConnected else { return }
        backoff[ip] = nil
        pollSoon()                      // the TV's own answer says "connected"
    }

    private func after(_ reach: ADBReach, announce: ADBAnnounce, ip: String) {
        switch reach {
        case .device(let port):
            connected(port: port)
        case .unauthorized:
            link = .waitingAllow
            startWatch(.allow, seconds: 120, ip: ip)
        case .offline, .closed:
            if announce.pairing != nil {
                link = .needsCode
            } else {
                link = .debuggingOff
                startWatch(.enable, seconds: 300, ip: ip)
            }
        }
    }

    private func connected(port: Int) {
        stopWatch()
        link = .connected(port: port)
        if let ip { backoff[ip] = nil; isUp(ip) }
        if let ip, let c = adb() { cameUp(ip, c) }
        pollSoon()
    }

    private func isUp(_ ip: String) {
        parted.remove(ip)
        upSince[ip] = Date()
    }

    /// May a press connect ADB by itself? Never where the TV would ask "Allow debugging?" or the person disconnected it.
    public var mayLinkAgain: Bool {
        if case .waitingAllow = link { return false }
        guard let ip, let c = adb() else { return false }
        return c.savedPort(ip) != nil && !parted.contains(ip)
    }

    /// A press found ADB gone: the usual quiet reconnect, now and once, without waiting out a pause after missed polls (the
    /// port may have changed). Only for a TV that worked and trusts this Mac. False: it isn't there.
    public func linkAgain() async -> Bool {
        while let running = relink {
            let went = await running.task.value
            if running.ip == ip { return went }
            if relink?.ip == running.ip { await Task.yield() }       // it was for the TV chosen before: this one's own comes next
        }
        guard mayLinkAgain, let ip, let c = adb() else { return false }
        let t = Task { () -> Bool in
            let st = await offPool(.userInitiated) { c.reconnect(ip: ip) }
            guard self.ip == ip, !self.parted.contains(ip) else { return false }        // another TV, or disconnected by hand meanwhile
            if st == "unauthorized" {
                self.parted.insert(ip)
                self.backoff[ip] = Date().addingTimeInterval(300)
                self.link = .waitingAllow
            }
            guard st == "device" else { return false }
            self.missed[ip] = 0
            self.connected(port: c.savedPort(ip) ?? 5555)
            return true
        }
        relink = (ip, t)
        defer { relink = nil }
        return await t.value
    }

    /// Settings: "Wake the TV over the network" was turned on by hand. As on the PC that is a yes for the chosen TV whose
    /// ADB is up, done at once: the one place where a "no" for a TV can be taken back.
    public func keepSwitchedOn() {
        guard keepMaster(), let ip, isConnected, let c = adb() else { return }
        keepAnswers.set(true, for: ip)
        keepQuestion = nil
        ATVLog.shared.log("app", "\(ip): keep on the network asleep: yes, by the switch in Settings")
        upTask = Task.detached(priority: .utility) { await offPool(.utility) { _ = TVKeepAwake.keep(ip: ip, adb: c) } }
    }

    /// port (as the PC's ADB-up): the TV's MAC for Wake-on-LAN once; the box kept on the
    /// network asleep; a key adb made in this run copied into the vault
    private func cameUp(_ ip: String, _ c: ADBClient) {
        let learn = TVMACBook.shared.mac(for: ip) == nil
        // asked once for each TV; until the answer, and after a "no", nothing of this is written to it
        let step = TVKeepAsk.step(master: keepMaster(), answer: keepAnswers.answer(for: ip))
        let keep = step == .write
        if step == .ask { keepQuestion = ip } else if keepQuestion == ip { keepQuestion = nil }
        upTask = Task.detached(priority: .utility) {
            await offPool(.utility) {
                if learn { TVMACBook.shared.learn(ip: ip, adb: c) }
                if keep { TVKeepAwake.keep(ip: ip, adb: c) }
                KeyVault.standard?.copyADBKey()
                ADBText.removeOldKeyboard(ip: ip, adb: c)
            }
        }
    }

    /// The 6 digits from "Pair with code". `pairingPort` only when typed by hand.
    public func pair(code raw: String, pairingPort: Int? = nil) async {
        let code = raw.filter(\.isNumber)
        guard code.count == 6 else { fail("The pairing code is the 6 digits on the TV screen."); return }
        guard let ip else { fail("Choose a TV first (or type its IP by hand)."); return }
        guard let c = adb() else { link = .missing; return }
        stopWatch()
        link = .working
        message = nil
        let result = await offPool(.userInitiated) { () -> (ok: Bool, output: String)? in
            guard let port = pairingPort ?? c.mdns()[ip]?.pairing else { return nil }
            return c.pair(ip: ip, port: port, code: code)
        }
        guard ip == self.ip else { return }
        guard let result else {
            link = .needsCode
            fail("The code window on the TV has closed. On the TV: Wireless debugging → Pair device with pairing code, then type the new code.")
            return
        }
        guard result.ok else {
            link = .needsCode
            fail("Didn't work: \(ADBParse.lastLine(result.output) ?? result.output)")
            return
        }
        // The connect port shows up on mDNS right after pairing.
        try? await Task.sleep(for: .milliseconds(1200))
        await connect()
    }

    public func disconnect() async {
        guard let ip, let c = adb() else { return }
        stopWatch()
        parted.insert(ip)
        await offPool { c.disconnect(ip: ip) }
        backoff[ip] = Date().addingTimeInterval(30)
        link = .unknown
        nowPlaying = .idle
        done("ADB disconnected")
    }

    // MARK: - waiting for the user at the TV

    enum WatchMode { case allow, enable }

    private func startWatch(_ mode: WatchMode, seconds: TimeInterval, ip: String) {
        stopWatch()
        let until = Date().addingTimeInterval(seconds)
        watchTask = Task { [weak self] in
            while Date() < until {
                try? await Task.sleep(for: .milliseconds(2500))
                guard !Task.isCancelled, let self, self.ip == ip, let c = self.adb() else { return }
                switch mode {
                case .allow:
                    let st = await offPool { c.stateNow(ip: ip) }
                    guard !Task.isCancelled, self.ip == ip else { return }
                    if let st, st.state == "device" {
                        let port = st.port ?? c.savedPort(ip) ?? 5555
                        c.remember(port: port, for: ip)
                        self.connected(port: port)
                        return
                    }
                case .enable:
                    let ann = await offPool { c.mdns()[ip] }
                    guard !Task.isCancelled, self.ip == ip else { return }
                    if ann?.pairing != nil { self.link = .needsCode; self.watchTask = nil; return }
                    if ann?.connect != nil || ann?.adb != nil {
                        self.watchTask = nil
                        await self.connect()
                        return
                    }
                }
            }
            // Gave up waiting; the panel still offers the button.
            guard let self, !Task.isCancelled, self.ip == ip else { return }
            if mode == .allow { self.parted.insert(ip); self.backoff[ip] = Date().addingTimeInterval(300) }
            self.watchTask = nil
        }
    }

    private func stopWatch() {
        watchTask?.cancel()
        watchTask = nil
    }

    // MARK: - what the TV plays

    /// Every 2 s tick from the app; decides itself whether it's time:
    /// panel open → every 3 s; closed and something plays → 10 s; idle → once a minute.
    public func tick(now: Date = Date()) {
        guard let every = pace, abs(now.timeIntervalSince(lastPoll)) >= every * (1 - Beat.slack) else { return }
        pollSoon()
    }

    /// How often `tick` is wanted; nil: this TV isn't asked.
    public var pace: TimeInterval? {
        guard let ip else { return nil }
        // adb not found yet: it may be installed any time
        let works = isConnected || client.map { $0.savedPort(ip) != nil } ?? true
        return Pace.adb(works: works, panelOpen: panelOpen, live: nowPlaying.isLive || somethingCasting())
    }

    private func pollSoon() {
        guard !polling, let ip, let c = adb() else { return }
        // Only for a TV that already worked: polling a TV that never allowed
        // this Mac would put "Allow debugging?" on its screen.
        guard isConnected || c.savedPort(ip) != nil else { return }
        if let until = backoff[ip], until > Date() { return }
        if case .waitingAllow = link { return }
        polling = true
        lastPoll = Date()
        let wasConnected = isConnected
        pollTask = Task { [weak self] in
            let result = await offPool(.utility) { () -> (ADBNowPlaying?, String?) in
                if let np = c.nowPlaying(ip: ip) { return (np, nil) }
                // One quiet reconnect; a refusal stops polling for a while.
                let st = c.reconnect(ip: ip)
                if st == "device", let np = c.nowPlaying(ip: ip) { return (np, nil) }
                return (nil, st)
            }
            guard let self else { return }
            self.polling = false
            guard self.ip == ip else { return }
            let (np, st) = result
            if var np {
                if !self.isConnected || self.missed[ip, default: 0] > 0 { self.isUp(ip) }
                self.missed[ip] = 0
                if !self.isConnected {
                    self.link = .connected(port: c.savedPort(ip) ?? 5555)
                    self.cameUp(ip, c)
                }
                self.readCECVolume(c, ip: ip)
                if let title = np.title, np.isLive {
                    let key = "\(title)|\(np.artist ?? "")"
                    if let hit = self.artCache[key] {
                        np.artwork = hit.0; np.duration = hit.1
                    } else if let lookup = self.artworkLookup {
                        Task { [weak self] in
                            let hit = await lookup(title, np.artist)
                            guard let self, let hit else { return }
                            self.artCache[key] = hit
                            if self.nowPlaying.title == title {
                                self.nowPlaying.artwork = hit.0; self.nowPlaying.duration = hit.1
                            }
                        }
                    }
                }
                if let r = np.report, let package = np.package {
                    np.elapsed = self.clocks.position(ip: ip, package: package, report: r,
                                                      length: np.duration.map { $0 * 1000 }, playing: np.state == .playing,
                                                      seen: np.at.timeIntervalSince1970 * 1000).map { max(0, $0 / 1000) }
                }
                self.nowPlaying = np
            } else {
                let misses = (self.missed[ip] ?? 0) + 1
                self.missed[ip] = misses
                // a box that worked keeps its link (and what it played) over two missed polls
                if wasConnected, st != "unauthorized", misses < Self.missesToDrop { return }
                self.missed[ip] = 0
                self.nowPlaying = .idle
                self.onCECVolume?(ip, nil)               // nobody to ask: don't wait for it
                self.backoff[ip] = Date().addingTimeInterval(st == "unauthorized" ? 300 : 30)
                if st == "unauthorized" { self.parted.insert(ip) }
                if wasConnected || st == "unauthorized" {
                    self.link = st == "unauthorized" ? .waitingAllow : .unknown
                }
            }
        }
    }

    /// The box answers over ADB: ask what its HDMI-CEC does with the volume keys (not more
    /// often than once a minute — a setting changed on the TV is seen then).
    private func readCECVolume(_ c: ADBClient, ip: String) {
        if let at = cecReadAt[ip], Date().timeIntervalSince(at) < Self.cecEvery { return }
        cecReadAt[ip] = Date()
        let change = cecChange
        cecTask = Task { [weak self] in
            let cec = await offPool(.utility) { c.cecVolume(ip: ip) }
            guard let self, change == self.cecChange else { return }      // switched meanwhile: this read is older
            if cec != nil { self.cecSilent.remove(ip) }
            else if self.cecSilent.insert(ip).inserted { self.cecReadAt[ip] = nil }   // once more at the next poll
            self.onCECVolume?(ip, cec)
        }
    }

    /// Port (PC: Settings → Remote → "HDMI-CEC"): the chosen box passes its volume keys on to the TV or
    /// receiver, or keeps them. Only when the person asks. True: the box itself says it is so now.
    public func setCECVolume(_ on: Bool) async -> Bool {
        guard !switchingCEC, let cc = connectedClient else { return false }
        switchingCEC = true
        defer { switchingCEC = false }
        let c = cc.client, ip = cc.ip
        cecChange += 1
        let cec = await offPool(.userInitiated) { c.setCECVolume(ip: ip, on: on) }
        cecChange += 1
        guard let cec else { cecReadAt[ip] = nil; return false }          // asked again at the next poll
        cecReadAt[ip] = Date()
        onCECVolume?(ip, cec)
        return cec.forwarding == on
    }

    /// For tests: waits for the poll in flight and the HDMI-CEC question it may ask.
    public func settle() async {
        await pollTask?.value
        await cecTask?.value
        await upTask?.value
    }

    // MARK: - screenshot / APK

    /// Screenshot to `folder` (~/Pictures/Fling in the app). Returns the file.
    public func screenshot(to folder: URL) async -> URL? {
        guard let (c, ip) = ready("Screenshot") else { return nil }
        working += 1
        defer { working -= 1 }
        let r = await offPool(.userInitiated) { () -> Result<(URL, Bool), Error> in
            Result { let u = try c.screenshot(ip: ip, folder: folder); return (u, ADBClient.looksBlack(u)) }
        }
        switch r {
        case .success(let (url, black)):
            if black {
                fail("The screenshot is black: the video is protected from capture (DRM in YouTube / Netflix). Menus and the home screen capture fine.")
            } else {
                done("TV screenshot saved: \(url.path)")
            }
            return url
        case .failure(let e):
            if case ADBClient.ShotError.failed(let why) = e { fail("The screenshot didn't work: \(why)") }
            else { fail("The screenshot didn't work: \(e.localizedDescription)") }
            return nil
        }
    }

    public func installAPK(_ files: [URL]) async {
        let apks = files.filter { $0.pathExtension.lowercased() == "apk" }.map(\.path)
        guard !apks.isEmpty else { fail("That's not an APK file."); return }
        // Opened from Finder right at launch: the TV may still be on its way.
        for _ in 0..<30 where ip == nil { try? await Task.sleep(for: .milliseconds(500)) }
        // The user asked for it: one connect is fine (a TV that trusts this Mac doesn't ask).
        if !isConnected, ip != nil, adb() != nil { await connect() }
        guard let (c, ip) = ready("APK install") else { return }
        let name = (apks[0] as NSString).lastPathComponent
        working += 1
        defer { working -= 1 }
        done("Installing on the TV: \(name)…")
        let why = await offPool(.userInitiated) { c.install(ip: ip, apks: apks) }
        if let why { fail("APK install failed: \(why)") } else { done("Installed on the TV: \(name)") }
    }

    /// Text added to the TV's focused field over ADB (`input text`, ADBText): Latin letters,
    /// digits and signs, in the TV's own keyboard; other alphabets say to pair the remote.
    /// False when ADB isn't connected (the caller tries another way).
    public func typeText(_ text: String) async -> Bool {
        guard isConnected, let ip, let c = adb() else { return false }
        guard let cmd = ADBText.command(text) else { fail(ADBText.needsRemote); return true }
        let ok = await offPool(.userInitiated) {
            (try? c.shell(ip, cmd, timeout: 8).exitCode) == 0
        }
        if !ok { fail("The text didn't reach the TV.") }
        return true
    }

    /// Del (67) / Enter (66) in the TV's field over ADB, for typing without the paired remote;
    /// false when ADB isn't connected or the key is another one.
    public func editKey(_ code: Int32) async -> Bool {
        guard code == 66 || code == 67, isConnected, let ip, let c = adb() else { return false }
        return await offPool(.userInitiated) {
            (try? c.shell(ip, "input keyevent \(code)").exitCode) == 0
        }
    }

    /// A command on the TV at `tv`; nil when ADB isn't connected to that one. Not logged: it may hold what was typed.
    public func run(_ command: String, tv: String) async -> (out: String, ok: Bool)? {
        guard isConnected, let ip, ip == tv, let c = adb() else { return nil }
        guard let r = await offPool(.userInitiated, { try? c.shell(ip, command, timeout: 15) }) else { return nil }
        return (r.stdout, r.succeeded)
    }

    /// Port: a one-way power key (SLEEP 223 / WAKEUP 224) over ADB, which obeys them; false when
    /// ADB isn't connected or the key isn't one of those (POWER toggles: never sent from here).
    public func oneWayPowerKey(_ code: Int32) async -> Bool {
        guard code == TVKey.sleep || code == TVKey.wakeUp, isConnected, let ip, let c = adb() else { return false }
        return await offPool(.userInitiated) {
            (try? c.shell(ip, "input keyevent \(code)").exitCode) == 0
        }
    }

    // MARK: - "TV details"

    public func closeFrontApp() async {
        guard let (c, ip) = ready("ADB") else { return }
        await say(nil, ip) { c.closeFrontApp(ip: ip) }
    }

    public func openTVSettings() async {
        guard let (c, ip) = ready("ADB") else { return }
        await say("Opened TV settings", ip) { c.openSettings(ip: ip) }
    }

    /// `tv`: the one the person said yes for; another may be chosen by now.
    public func reboot(tv: String) async {
        guard let (c, ip) = ready("ADB"), ip == tv else { return }
        guard await say("TV is rebooting…", ip, { c.reboot(ip: ip) }), self.ip == ip else { return }
        // as after "Disconnect": it comes back by itself in about a minute
        stopWatch()
        backoff[ip] = Date().addingTimeInterval(45)
        link = .unknown
        nowPlaying = .idle
    }

    @discardableResult
    private func say(_ good: String?, _ ip: String, _ work: @escaping @Sendable () -> String?) async -> Bool {
        working += 1
        defer { working -= 1 }
        let why = await offPool(.userInitiated, work)
        guard self.ip == ip else { return why == nil }        // another TV is chosen: these words aren't about it
        if let why { fail(why) } else if let good { done(good) } else { message = nil }
        return why == nil
    }

    /// The client and TV when ADB is connected, else a plain-words reason.
    private func ready(_ what: String) -> (ADBClient, String)? {
        guard let ip else { fail("No TV chosen — click Choose at the bottom of the panel."); return nil }
        guard let c = adb() else { link = .missing; fail("\(what): adb isn't installed on this Mac."); return nil }
        guard isConnected else { fail("\(what) works over ADB — connect ADB first."); return nil }
        return (c, ip)
    }

    /// Quit: stops FlingPort's own adb server only (Android Studio's is left alone).
    public func shutdown() {
        stopWatch()
        client?.stopOwnServer()
    }

    private func fail(_ text: String) { message = text; messageIsError = true }
    private func done(_ text: String) { message = text; messageIsError = false }
}
