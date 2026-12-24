import Foundation
import Combine

/// Android TV pairing progress, driven by AppState and rendered by the panel.
public enum TVPairing: Equatable {
    case idle
    /// `startPairing` in flight — the TV shows its PIN when this completes.
    case starting
    case waitingForPIN
    case verifying
    case failed(String)
}

@MainActor
public final class AppState: ObservableObject {

    @Published public private(set) var panel: PanelState
    @Published public private(set) var status: CastStatus = .empty
    @Published public var tab: TabRef?
    @Published public var devices: [DeviceInfo] = []
    @Published public var selectedDevice: DeviceInfo?
    @Published public var volume: Int = 50
    /// True while a `catt cast` subprocess is loading media onto the TV.
    @Published public private(set) var castInFlight = false
    @Published public var lastError: String?
    /// Browsers present on this Mac, running or not. Drives picker visibility.
    @Published public var installedBrowsers: [Browser] = Browser.installed
    /// Which browser the panel is currently reading from.
    @Published public var activeBrowser: Browser?
    /// True when the selected device has completed Android TV Remote pairing.
    @Published public internal(set) var tvPaired = false
    @Published public private(set) var tvPairing: TVPairing = .idle
    /// Port: bumped when a pairing starts or is given up; an older one's answer is ignored.
    private var pairingRun = 0
    /// Set by the app (ADBGlue): types over ADB through FlingPort's keyboard on the TV; false when
    /// ADB isn't connected. Used while the network remote isn't paired.
    public var adbTypeText: ((String) async -> Bool)?
    /// Set by the app (ADBGlue): Del / Enter over ADB, for typing while the remote isn't paired.
    public var adbEditKey: ((Int32) async -> Bool)?
    /// Set by the app (ADBGlue): a shell command on the TV at this address; nil when ADB isn't connected to it.
    public var adbRun: ((String, String) async -> (out: String, ok: Bool)?)?
    public var adbIsOn: () -> Bool = { false }
    /// The app on screen has a keyboard of its own (OwnKeyboard.swift).
    public let ownKeyboard = OwnKeyboard.Now()
    var ownKeyboardWait: Duration = .seconds(1)
    /// nil until a remote session has reported power state.
    @Published public internal(set) var tvIsOn: Bool?
    /// Port: the text field open on the TV (Android TV remote), nil when none is or the TV
    /// doesn't say. The panel's type field follows it.
    @Published public internal(set) var tvTextField: TVTextFieldState?
    /// Port: the field the TV's keyboard last closed on; it comes back when the keyboard shows again.
    var closedTVTextField: TVTextFieldState?
    private var tvFieldOpenings = 0
    /// Port: the panel is on screen (KeyRemote sets it): a TV field opens the type field then.
    /// Opening it brings the remote session up, so the TV can say a field opened before any key.
    @Published public var panelIsOpen = false {
        didSet {
            if panelIsOpen, !oldValue { waitForVolumes(); readMainVolume(); netTV?.readMediaNow() }
            guard panelIsOpen, !oldValue, tvPaired, usesATVSession else { return }
            Task { await connectTV() }
        }
    }
    /// Port: the remote's own window (PinnedRemote) is on screen; set by the app.
    public var remoteIsPinned: @MainActor () -> Bool = { false }
    /// Somebody can see the remote. A closed panel keeps its views, and what they poll went on for nobody.
    var remoteIsSeen: Bool { panelIsOpen || remoteIsPinned() }
    /// Port: when a power press last went to each TV (PowerKey).
    public let powerPresses = PowerPresses()
    /// Set by the app (ADBGlue): a one-way key (SLEEP 223 / WAKEUP 224) over ADB, which the TV
    /// obeys there; false when ADB isn't connected to the chosen TV.
    public var adbKey: ((Int32) async -> Bool)?
    /// Foreground app package the TV last reported, nil when unknown.
    @Published public private(set) var tvCurrentApp: String?
    /// Port: the TV's own volume as it reports it; nil when it doesn't
    /// (sound through a soundbar / receiver, some makers).
    @Published public internal(set) var tvVolume: TVVolume?
    /// Port: where the slider asked the TV volume to go while the walk runs.
    @Published public private(set) var tvVolumeTarget: Int?
    private var tvVolumeTask: Task<Void, Never>?
    private var fixedVolume = FixedVolume()
    /// Port: the level as the TV reported it, before `fixedVolume` decides whether it is shown.
    private(set) var reportedTVVolume: TVVolume?
    /// Port: what the chosen box last said about its HDMI-CEC bus over ADB (`audioChain`).
    /// Kept per box for the run: chosen again, its chain is there at once.
    public var cecVolume: CECVolume? { selectedDevice.flatMap { cecKnown[$0.ip] } }
    @Published private var cecKnown: [String: CECVolume] = [:]
    /// The network TV `linkQuietly` has connected already.
    var linkedQuietly: String?
    /// Port: will this TV say so soon (`ADBController.asksCEC`, set by the app)?
    public var cecAnswers: (String) -> Bool = { _ in false }
    /// Port: AppState+VolumeWait.swift — levels not known yet are "…", not a number.
    @Published var levelWaitFor: String?
    var levelWaitTask: Task<Void, Never>?
    @Published public internal(set) var castVolumeWaiting = false
    var castWaitTask: Task<Void, Never>?
    var castVolumes: [String: Int] = [:]
    var castVolumeAt: (ip: String, at: Date)?
    var volumeWait: Duration = .seconds(6)
    /// Counts the levels asked of the main volume (AppState+MainVolume): the newest one goes.
    var mainVolumeAsk = 0
    /// Port: the addresses the search under way put on the list (AppState+Finder).
    var addedByFind: Set<String> = []
    /// Who was at each listed address when last looked at (TVIdentity.swift).
    var identities: [String: TVIdentity] = [:]
    /// The address ADB is connected to now, set by the app.
    public var adbTo: () -> String? = { nil }
    /// Is this Mac on a network (the tests' to change).
    lazy var checkNetwork: () -> Bool = { [unowned self] in self.hasNetwork }
    /// Links can go to a Cast device at all.
    var hasCast: Bool { catt != nil }
    /// Port: a VPN on this Mac has taken the traffic to this home address (TVReachability.tunnelled).
    var vpnTakes: (String) -> Bool = { TVReachability.tunnelled($0) }

    /// Port: the TV answers this Mac on its own card, and a VPN has taken the way to it. What a
    /// program FlingPort only starts (catt, adb, scrcpy) can't do then is the VPN's doing: such a
    /// program goes the system's way, and FlingPort doesn't steer it round the VPN.
    public func vpnHides(_ ip: String) -> Bool { tvOnline[ip] == true && vpnTakes(ip) }

    /// `failure` of a started program for the TV at `ip`, or the line about the VPN when it is why.
    func throughVPN(_ failure: String?, ip: String) -> String? {
        failure != nil && vpnHides(ip) ? TVFindText.vpnBlocks : failure
    }
    /// Port: the chosen TV was removed by hand: no other is chosen by itself (DeviceMemory.choiceRemoved).
    var choiceRemoved = false
    var samsungLevelRead: Task<Void, Never>?
    /// Development only: the volume chain the README pictures show (ShotHarness). nil in the app.
    @Published public var shotAudioChain: AudioChain?
    /// Port: the TV / receiver behind a box over its own network remote (AudioBehindBox.swift).
    lazy var behindBox: BehindBoxVolume = {
        let b = BehindBoxVolume()
        b.onChange = { [weak self] in self?.objectWillChange.send() }
        b.openRemote = { [weak self] host, key in
            guard let r = self?.samsung?.remote, r.tv?.ip == host, r.state == .ready else { return false }
            return r.key(key)
        }
        return b
    }()
    /// Port: the arrow held with the mouse (`holdTVKey`); the same timing as on the PC.
    static let keyHoldDelay = 350, keyHoldRepeat = 110
    private var keyHold: Task<Void, Never>?
    private var keyRelease: Task<Void, Never>?
    private var keyDown: Int32?
    /// Port: the Android TV remote session (AppState+Link.swift): up, connecting again, idle.
    @Published public internal(set) var tvLinkPhase: TVLinkPhase = .idle
    lazy var atvLink: ATVReconnector = {
        let r = ATVReconnector()
        r.onPhase = { [weak self] in self?.tvLinkPhase = $0 }
        return r
    }()
    /// True while the Mac microphone is streaming to the TV's voice search.
    @Published public private(set) var tvVoiceActive = false
    /// Port: which known TVs answer right now (ip → online); absent = not checked yet.
    @Published public private(set) var tvOnline: [String: Bool] = [:]
    /// Port: counts finished reachability checks, one step per check (TVLinkWatch).
    @Published public private(set) var onlineChecks = 0
    /// Port: why the chosen TV is silent (TVSilence.swift; `silence(of:)`), by its address.
    @Published var silentWhy: [String: TVSilence] = [:]
    var askingAllowed = false
    /// The Mac's own network, and macOS' leave to use it (the tests' to change).
    var silenceOf: (String) -> TVSilence? = { TVSilence.why($0) }
    var networkDenied: @Sendable (String) async -> Bool = { await LocalNet.denied($0) }
    /// Port: does the device have the Android TV remote (port 6466)? Asked once per address when
    /// it is chosen; a Chromecast or a speaker isn't offered pairing (PairOffer).
    @Published public internal(set) var hasRemotePort: [String: Bool] = [:]
    private var remotePort: [String: RemotePortGuess] = [:]
    private var remoteKnocks: Set<String> = []
    /// Port: the last check's own answer per TV, before the two-in-a-row rule (TVLinkWatch,
    /// SwitchAdvisor count those themselves). `tvOnline` says false only after two failures.
    public private(set) var lastCheck: [String: Bool] = [:]
    private var failsInRow: [String: Int] = [:]
    /// Port: another known TV that answers while the chosen one is offline.
    @Published public private(set) var suggestedDevice: DeviceInfo?
    private var switchAdvisor = SwitchAdvisor()
    var lastOnlineCheck: Date?
    /// Port: the ADB port that last worked for a TV; the online check knocks on it too.
    var adbPorts: ADBPortStore = UserDefaultsADBPortStore()
    private var checkingOnline = false
    /// Port: do failed checks count now? Not around the Mac's own sleep or without its network.
    var checkGate = CheckGate()
    var lookTask: Task<Void, Never>?
    /// The remote's link is from before the Mac slept or lost its network (`remoteBack`).
    var staleLink = false
    /// The check itself (the tests' to change: a VPN on the Mac may answer for any address).
    var reach: @Sendable (String, [UInt16]) async -> Bool = { await TVReachability.isReachable(host: $0, ports: $1) }
    static let lookAfter: [Duration] = [.seconds(2), .seconds(4), .seconds(8)]
    /// Port: quiet attempts at a dropped pairing in this run (`tryDroppedPairing`).
    var quietTries: [String: Int] = [:]
    static let maxQuietTries = 3
    /// The TVs such an attempt is under way to: one at a time, its answer noted before the next.
    var quietTrying: Set<String> = []
    /// Port: the search for TVs (AppState+Finder); `tvSearch` is how it stands.
    lazy var finder = makeFinder()
    @Published public internal(set) var tvSearch = TVFindPhase.idle
    /// "Add TV by IP…": how long an address has to answer, and who asks for Cast there (the tests' to change).
    var addLimit: Duration = .seconds(4)
    var googleAt: @Sendable (String) async -> GoogleTVProbe.Hit? = { await GoogleTVProbe.find(ip: $0) }
    var deviceMemory = DeviceMemory.standard
    /// What the current tab's page is actually playing, from the in-page probe.
    @Published public private(set) var tabMedia: TabMedia?
    /// Browser whose "Allow JavaScript from Apple Events" toggle is off.
    @Published public private(set) var probeHint: Browser?

    private let catt: CattClient?
    private let browsers: BrowserReader
    private let prober: TabProber?
    let atv: AndroidTVRemote?
    /// Port: Smart View for Samsung TVs (Samsung/), nil until `enableSamsung()`.
    public internal(set) var samsung: SamsungHub?
    /// Port: LG / Roku / Philips / Panasonic over their own network remotes (NetTV/), nil until `enableNetTV()`.
    public internal(set) var netTV: NetTVHub?
    private var atvEvents: Task<Void, Never>?
    private var voiceCapture: VoiceCapture?
    private var voiceFeed: AsyncStream<Data>.Continuation?
    private var voiceSendTask: Task<Void, Never>?
    private var lastUsedBrowser: Browser?
    /// Port: called with the tab's URL after "Cast this tab" / ⌃⌥⌘C cast a tab read over
    /// AppleScript (PortServices: the YouTube audio track the extension reported for it).
    public var onTabCast: (@MainActor (String) -> Void)?
    /// Port: Stop casting was pressed: the file queue waits, no next photo or film comes by itself.
    public var onStopCast: (@MainActor () -> Void)?
    /// Port: LIVE (scrcpy) — the app sets this so leaving a TV stops the old picture (Windows
    /// restarts LiveWindow; without this the Mac kept streaming the previous IP).
    public var onLeaveTV: (@MainActor () -> Void)?
    private var refreshing = false
    /// Uptime of the last `catt status` of `refresh`.
    private var castAskedAt = -Double.infinity
    /// …and of the last command to it: what came of it is looked for at every poll.
    private var castToldAt = -Double.infinity
    /// Bumped by explicit user choices (device/browser switch); an in-flight
    /// refresh that started before the bump discards its results.
    var interactionGeneration = 0
    private var volumeTask: Task<Void, Never>?
    /// Port: when the slider last asked for a level (see `apply`).
    private(set) var volumeAskedAt: Date?
    /// Port: how long a level asked from the slider stands against what the device reports.
    public static let volumeSettle: TimeInterval = 3

    /// Port: does a reported level replace the one on the slider?
    static func takesReportedVolume(_ reported: Int, shown: Int, askedAt: Date?, now: Date = Date()) -> Bool {
        guard let askedAt, now.timeIntervalSince(askedAt) < volumeSettle else { return true }
        return reported == shown
    }

    /// How long the volume slider settles before a command is sent. Dragging
    /// emits an event per pixel, and each one would spawn a `catt` subprocess.
    public static let volumeDebounce = Duration.milliseconds(180)

    /// Seek step in seconds; UI labels derive from it so they can't drift.
    public static let seekStep = 30

    public init(catt: CattClient?, browsers: BrowserReader, atv: AndroidTVRemote? = nil,
                prober: TabProber? = nil) {
        self.catt = catt
        self.browsers = browsers
        self.atv = atv
        self.prober = prober
        self.panel = catt == nil ? .setupNeeded : .idleNotCastable(reason: "No page open")
        // Port: the TV chosen before a restart (an update) is still the one in use.
        if let saved = deviceMemory?.load() {
            devices = DeviceMemory.merge(found: nil, known: saved.known, selected: saved.selected).devices
            choiceRemoved = deviceMemory?.choiceRemoved ?? false
            selectedDevice = saved.selected ?? (choiceRemoved ? nil : saved.known.first)
        }
        // Port: TVs added over Tailscale are on the list before (and without) a scan
        devices = TailnetTVStore.shared.merged(into: devices)
        if selectedDevice != nil { refreshTVPaired() }
    }

    // MARK: - derived labels

    public var elapsedLabel: String { Self.clock(status.elapsed) }
    public var remainingLabel: String {
        guard let r = status.remaining else { return "" }
        return "−" + Self.clock(r)
    }
    public var progress: Double {
        guard let e = status.elapsed, let d = status.duration, d > 0 else { return 0 }
        return min(1, e / d)
    }

    private static func clock(_ t: TimeInterval?) -> String {
        guard let t, t.isFinite, t >= 0 else { return "0:00" }
        let total = Int(t.rounded())
        let h = total / 3600, m = (total % 3600) / 60, s = total % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, s)
                     : String(format: "%d:%02d", m, s)
    }

    // MARK: - state transitions

    /// Setter for previews and tests. In production these values arrive only
    /// from pairing and the remote session's event stream.
    public func applyTVRemote(paired: Bool, isOn: Bool?, currentApp: String?) {
        tvPaired = paired
        tvIsOn = isOn
        tvCurrentApp = currentApp
    }

    #if DEBUG
    /// Development only (ShotApps.swift): the chosen TV's answer and its pairing.
    public func shot(online: Bool?, pairing: TVPairing = .idle, silence: TVSilence? = nil, search: TVFindPhase = .idle) {
        tvOnline = selectedDevice.flatMap { d in online.map { [d.ip: $0] } } ?? [:]
        silentWhy = selectedDevice.flatMap { d in silence.map { [d.ip: $0] } } ?? [:]
        tvPairing = pairing
        tvSearch = search
    }
    #endif

    /// Pure transition, separated from I/O so it can be tested directly.
    public func apply(tab: TabRef?, status: CastStatus) {
        // Port: only what changed is published: every assignment redraws the panel
        if self.tab != tab { self.tab = tab }
        if self.status != status { self.status = status }
        // Port: a status read before the TV took the level just asked for would put the
        // slider back for a moment; what was asked stays for `volumeSettle`.
        if let v = status.volume, Self.takesReportedVolume(v, shown: volume, askedAt: volumeAskedAt),
           volume != v { volume = v }

        let next = nextPanel(tab: tab, status: status)
        if panel != next { panel = next }
    }

    private func nextPanel(tab: TabRef?, status: CastStatus) -> PanelState {
        guard catt != nil else { return .setupNeeded }

        // hasMedia, not isPlaying — a paused video is still casting.
        if status.hasMedia {
            return .casting
        } else if let tab, CastPlanner.plan(tab: tab, media: tabMedia).kind.isCastable {
            // Planner, not tab.kind: the in-page probe can make a "not a video
            // page" castable by finding its actual stream.
            return .idleCastable
        } else if case .notCastable(let reason)? = tab?.kind {
            return .idleNotCastable(reason: reason)
        } else {
            return .idleNotCastable(reason: "No page open")
        }
    }

    // MARK: - refresh

    /// Every call here is blocking subprocess I/O, so it runs off the main
    /// actor. The search for TVs runs on its own (AppState+Finder): the panel
    /// must never wait on discovery to show the current tab.
    /// `poll`: only the clock asks (Beat): the TV is asked what it plays less often then (`Pace.cast`).
    public func refresh(poll: Bool = false) async {
        if let ip = selectedDevice?.ip, !isSamsungSelected, !isNetTVSelected, remotePort[ip, default: .init()].wantsKnock(), remoteKnocks.insert(ip).inserted {
            Task { [weak self] in
                // behind a VPN's tunnel every port is open: there the remote itself has to answer
                let answer: TVReachability.PortAnswer = TVReachability.tunnelled(ip)
                    ? (await TVReachability.answersItself(host: ip, port: 6466, timeout: 3) ? .open : .silent)
                    : await TVReachability.ask(host: ip, port: 6466, timeout: 1.5)
                guard let self else { return }
                self.remoteKnocks.remove(ip)
                self.remotePort[ip, default: .init()].heard(answer, tvAnswers: self.lastCheck[ip] == true)
                let has = self.remotePort[ip]?.has
                if self.hasRemotePort[ip] != has { self.hasRemotePort[ip] = has }
            }
        }
        guard let catt, !refreshing else { return }
        refreshing = true
        defer { refreshing = false }
        let gen = interactionGeneration

        let browsers = self.browsers
        let prober = self.prober
        let lastUsed = self.lastUsedBrowser
        // catt takes an IP directly and skips mDNS discovery; targeting by
        // name re-resolves every call and intermittently misses.
        // Port: not a tailnet TV whose Cast port is closed — catt would wait out its timeout.
        // Port: a Samsung TV has no Cast status to read (catt would only time out).
        let target = isSamsungSelected || isNetTVSelected ? nil : self.castTarget
        let up = ProcessInfo.processInfo.systemUptime
        let waits = poll && !castVolumeWaiting && !castInFlight && up - castToldAt > Pace.afterCommand
            && up - castAskedAt < Pace.cast(playing: panel == .casting) * (1 - Beat.slack)
        let knownDevice = waits ? nil : target
        if knownDevice != nil { castAskedAt = up }

        let fast = await offPool(.userInitiated) { () -> RefreshResult in
            let running = Browser.allCases.filter { browsers.isRunning($0) }
            let choice = BrowserResolver.resolve(running: running,
                                                 frontmostApp: browsers.frontmostApp(),
                                                 lastUsed: lastUsed)
            // With no frontmost signal, a guess beats a blank panel; the
            // source picker corrects a wrong guess in one click.
            var newTab: TabRef?
            switch choice {
            case .single(let browser):
                newTab = try? browsers.readTab(browser)
            case .ambiguous(let candidates):
                if let browser = lastUsed ?? candidates.first {
                    newTab = try? browsers.readTab(browser)
                }
            case .none:
                break
            }
            let (media, hint) = Self.probe(newTab, with: prober)
            let status = knownDevice.flatMap { try? catt.status(device: $0) } ?? .empty
            return RefreshResult(tab: newTab, status: status, media: media, probeHint: hint)
        }

        // A device or browser the user switched mid-read owns the panel now.
        guard gen == interactionGeneration else { return }
        if let browser = fast.tab?.browser, activeBrowser != browser { activeBrowser = browser }
        if tabMedia != fast.media { tabMedia = fast.media }
        if probeHint != fast.probeHint { probeHint = fast.probeHint }
        apply(tab: fast.tab, status: waits && target != nil ? status : fast.status)
        if knownDevice != nil { castAnswered(fast.status) }
        Task { await self.checkOnline() }
    }

    /// Cheap poll for the menu-bar clock while the panel is closed: one catt
    /// status call, no browser reads, no probing.
    public func refreshStatus() async {
        guard let catt, let ip = castTarget, !isSamsungSelected, !isNetTVSelected else { return }
        let gen = interactionGeneration
        let status = await offPool(.utility) {
            try? catt.status(device: ip)
        }
        guard gen == interactionGeneration else { return }
        apply(tab: tab, status: status ?? .empty)
        castAnswered(status)
    }

    /// Best-effort: a failed probe never blocks casting by URL.
    private nonisolated static func probe(_ tab: TabRef?, with prober: TabProber?)
        -> (TabMedia?, Browser?) {
        guard let prober, let tab else { return (nil, nil) }
        do { return (try prober.probe(tab.browser)?.fit(for: tab.url), nil) }
        catch TabProbeError.jsFromAppleEventsDisabled(let browser) { return (nil, browser) }
        catch { return (nil, nil) }
    }

    private struct RefreshResult: Sendable {
        let tab: TabRef?
        let status: CastStatus
        let media: TabMedia?
        let probeHint: Browser?
    }

    // MARK: - actions

    public func select(browser: Browser) async {
        interactionGeneration += 1
        lastUsedBrowser = browser
        activeBrowser = browser

        // Read the chosen browser directly: refresh() would let
        // frontmost-resolution override the explicit choice.
        let reader = self.browsers
        let prober = self.prober
        let (tab, media, hint) = await offPool(.userInitiated)
            { () -> (TabRef?, TabMedia?, Browser?) in
            let tab = try? reader.readTab(browser)
            let (media, hint) = Self.probe(tab, with: prober)
            return (tab, media, hint)
        }
        tabMedia = media
        probeHint = hint
        apply(tab: tab, status: status)
    }

    public func select(device: DeviceInfo) async {
        interactionGeneration += 1
        let switching = selectedDevice?.ip != device.ip
        // Cleared before the switch: a watcher may post a notice about it (the sleep timer).
        lastError = nil
        if switching { leaveTV(); rememberIdentities() }
        selectedDevice = device
        choiceRemoved = false
        if atvLink.host != device.ip { atvLink.stop() }      // port: reconnecting by itself (AppState+Link)
        switchAdvisor.reset()
        suggestedDevice = nil
        deviceMemory?.save(selected: device, known: devices)
        samsungSelectionChanged()
        netTVSelectionChanged()
        if switching {
            apply(tab: tab, status: .empty)                  // what plays was on the TV before
            waitForCastVolume()
        }
        refreshTVPaired()
        // The previous TV's session and any retry wait end now.
        if switching { await closeLeftSession() }
        await refresh()
    }

    /// Nothing aimed at the TV being left may reach the next one (upstream PRs #15, #16): its
    /// volume walk, a pending cast-volume command, a held arrow, a pairing in progress, and
    /// its session's state (power, foreground app, volume). `closeLeftSession` follows.
    func leaveTV() {
        if selectedDevice != nil { onLeaveTV?() }
        lastError = nil                     // what went wrong was that TV's
        cancelTVVolumeWalk()
        behindBox.stopSending()
        volumeTask?.cancel()
        volumeTask = nil
        volumeAskedAt = nil
        tvVolume = nil
        reportedTVVolume = nil
        endLevelWait()
        endCastVolumeWait()
        tvIsOn = nil
        tvCurrentApp = nil
        tvTextField = nil                   // its session's end isn't heard any more
        ownKeyboard.linkEnded()
        closedTVTextField = nil
        keyHold?.cancel()
        keyHold = nil
        keyDown = nil                       // the old session ends, and the held key with it
        pairingRun += 1
        tvPairing = .idle
        atvLink.stop()
        // What the old session still has to say is not about the next TV; a command
        // to that one subscribes again.
        atvEvents?.cancel()
        atvEvents = nil
    }

    /// The network part of leaving a TV. It may come late (a pairing or the microphone is ended first): the session kept is
    /// that of the TV chosen by then, not of the one chosen when it began.
    func closeLeftSession() async {
        await atv?.cancelPairing()
        if tvVoiceActive { await endVoiceSearch() }
        await atv?.disconnect(keeping: selectedDevice?.ip)
    }

    /// Port: is `device` (the choice now) still `tv`? Its address may have changed (the router);
    /// a second TV of the same name, with `tv` still on the list, is another TV.
    func isSameTV(_ device: DeviceInfo?, as tv: DeviceInfo?) -> Bool {
        guard let device, let tv else { return device == nil && tv == nil }
        if device.ip == tv.ip { return true }
        // its own ids decide; without them its name does
        if let same = knownIdentity(ip: tv.ip).same(identity(ip: device.ip)) { return same }
        return device.name == tv.name && !devices.contains { $0.ip == tv.ip && $0.name == tv.name }
    }

    /// Stops a volume walk in progress (another TV, a scene was stopped).
    public func cancelTVVolumeWalk() {
        tvVolumeTask?.cancel()
        tvVolumeTarget = nil
    }

    /// Global-shortcut path: reads the frontmost browser's tab directly so an
    /// in-flight poll refresh can never serve a stale page.
    public func castFrontmostTab() async {
        let browsers = self.browsers
        let lastUsed = self.lastUsedBrowser
        let fresh = await offPool(.userInitiated) { () -> TabRef? in
            let running = Browser.allCases.filter { browsers.isRunning($0) }
            let choice = BrowserResolver.resolve(running: running,
                                                 frontmostApp: browsers.frontmostApp(),
                                                 lastUsed: lastUsed)
            switch choice {
            case .single(let browser): return try? browsers.readTab(browser)
            case .ambiguous(let candidates):
                return (lastUsed ?? candidates.first).flatMap { try? browsers.readTab($0) }
            case .none: return nil
            }
        }
        guard let fresh else { lastError = "No page open"; return }
        tab = fresh
        lastUsedBrowser = fresh.browser
        let plan = CastPlanner.plan(tab: fresh, media: nil)
        await cast(plan.url, kind: plan.kind, seekTo: plan.seekTo)
        onTabCast?(fresh.url)
    }

    public func castCurrentTab() async {
        guard let tab else { lastError = "No page open"; return }
        lastUsedBrowser = tab.browser
        let plan = CastPlanner.plan(tab: tab, media: tabMedia)
        await cast(plan.url, kind: plan.kind, seekTo: plan.seekTo)
        onTabCast?(tab.url)
    }

    /// Seek position the next cast would start at, nil when starting fresh.
    public var resumeAt: TimeInterval? {
        guard let tab else { return nil }
        return CastPlanner.plan(tab: tab, media: tabMedia).seekTo
    }

    public var resumeLabel: String? {
        resumeAt.map { "Resume on TV at " + Self.clock($0) }
    }

    public func castClipboard() async {
        guard let raw = ClipboardReader.read() else { lastError = "There's no link on the clipboard."; return }
        await cast(raw, kind: URLClassifier.classify(raw))
    }

    /// Port: a link from the browser extension or the global hotkey (PortServices), with
    /// the page's player position. Clears an old error first: the extension reads `lastError`
    /// once `castInFlight` drops to tell success from failure.
    public func castLink(_ url: String, kind: CastKind? = nil, seekTo: TimeInterval? = nil) async {
        lastError = nil
        await cast(url, kind: kind ?? URLClassifier.classify(url), seekTo: seekTo)
    }

    public func togglePlayPause() async {
        if isSamsungSelected { await samsung?.transport("Toggle"); return }
        if isNetTVSelected { netTV?.transport("Toggle"); return }
        let playing = status.isPlaying
        await send { catt, device in
            playing ? try catt.pause(device: device) : try catt.play(device: device)
        }
    }

    public func seek(by seconds: Int) async {
        if isSamsungSelected { samsungKey(seconds < 0 ? 89 : 90); return }   // rewind / fast-forward
        if isNetTVSelected { netTV?.key(seconds < 0 ? 89 : 90); return }
        await send { catt, device in try catt.seek(by: seconds, device: device) }
    }

    public func stopCasting() async {
        if isSamsungSelected { await samsung?.transport("Stop"); return }
        if isNetTVSelected { netTV?.transport("Stop"); return }
        onStopCast?()
        await send { catt, device in try catt.stop(device: device) }
    }

    public func wakeTV() async {
        if isSamsungSelected { samsung?.powerOn(); return }    // Wake-on-LAN
        if isNetTVSelected { netTV?.powerOn(); return }
        // port: Wake-on-LAN to the MAC learnt while it answered (TVMACBook), then Cast's own wake
        let mac = selectedDevice.flatMap { TVMACBook.shared.mac(for: $0.ip) }
        if let ip = selectedDevice?.ip, let mac {
            _ = SamsungDiscovery.wake(mac: mac, ip: ip)
        }
        // Cast's wake needs the TV to answer: not sent to one known to be away (its error would
        // hide the offline line's buttons)
        if let ip = selectedDevice?.ip, tvOnline[ip] == false {
            if mac == nil { lastError = SamsungText.noMAC }      // nothing was sent: said, not swallowed
            return
        }
        await send { catt, device in try catt.wake(device: device) }
    }

    // MARK: - TV power (Android TV Remote)

    public func startTVPairing() async {
        if isSamsungSelected { samsung?.connect(); return }   // the TV asks "Allow?"
        if isNetTVSelected { netTV?.connect(); return }        // an LG asks on its screen
        guard let atv else { return }
        guard let host = selectedDevice?.ip else { lastError = "No device selected"; return }
        tvPairing = .starting
        pairingRun += 1
        let run = pairingRun
        atvLink.stop()                       // port: no reconnecting with the old pairing meanwhile
        do {
            try await atv.startPairing(host: host)
            guard run == pairingRun else { return }          // another TV was chosen meanwhile
            tvPairing = .waitingForPIN
        } catch {
            guard run == pairingRun else { return }
            tvPairing = .failed(TVConnectionText.pairingMessage(for: error))
        }
    }

    public func submitTVPIN(_ pin: String) async {
        guard let atv else { return }
        tvPairing = .verifying
        let run = pairingRun
        if lastError == TVConnectionText.wrongPIN { lastError = nil }
        do {
            try await atv.finishPairing(pin: pin)
            guard run == pairingRun else { return }
            tvPairing = .idle
            refreshTVPaired()
            if errorFix == .pairAgain { lastError = nil }     // "Click Pair": done
        } catch where run != pairingRun {
            return                           // another TV was chosen meanwhile
        } catch where TVPairingCode.keepsPairingOpen(after: error) {
            // port: the same code on the TV is still valid — the field stays to fix a typo
            tvPairing = .waitingForPIN
            lastError = TVConnectionText.wrongPIN
        } catch {
            tvPairing = .failed(TVConnectionText.pairingMessage(for: error))
        }
    }

    public func cancelTVPairing() async {
        pairingRun += 1
        await atv?.cancelPairing()
        tvPairing = .idle
        if lastError == TVConnectionText.wrongPIN { lastError = nil }
    }

    public func toggleTVPower() async {
        // The .powerChanged event delivers the resulting state; reading isOn
        // eagerly here would race the TV's async RemoteStart push.
        // Port: the same guarded press as the red key (pressPowerKey).
        await pressPowerKey()
    }

    /// Port: every power press, from any button, menu, widget, scene or the browser extension.
    /// A second one to the same TV within `PowerKey.settle` is not sent (PowerKey); the press is
    /// counted before it goes, so a retry after it is a second press, never a replay.
    @discardableResult
    public func pressPowerKey() async -> Bool {
        let tv = selectedDevice?.ip
        guard powerPresses.allow(tv) else {
            ATVLog.shared.log("app", "power: a second press within \(Int(PowerKey.settle)) s, not sent")
            return true
        }
        let code = PowerKey.remoteCode(for: PowerKey.intent(isOn: tvIsOn))
        if isSamsungSelected { samsungKey(code); return true }
        if isNetTVSelected { netTV?.key(code); return true }
        return await sendATV { atv, host in try await atv.pressKey(code, host: host) } == nil
    }

    /// Port: the power state the TV reported. Unknown on a paired Android TV, the remote connects
    /// (sending no key) and the TV's own report is awaited at most `wait` seconds.
    public func knownTVPower(wait: TimeInterval = 1.5) async -> Bool? {
        guard tvIsOn == nil, usesATVSession else { return tvIsOn }
        await connectTV()
        let end = Date().addingTimeInterval(wait)
        while tvIsOn == nil, Date() < end { try? await Task.sleep(nanoseconds: 50_000_000) }
        return tvIsOn
    }

    public func launchTVApp(_ app: TVApp) async {
        if isSamsungSelected { samsungLaunch(app); return }
        if isNetTVSelected { netTV?.launch(app); return }
        await sendATV { atv, host in try await atv.launchApp(link: app.link, host: host) }
    }

    /// Port: a tile's app on an Android TV. False when the launch didn't reach the TV. A launch
    /// lost with the link is sent once more (it connects again first); never a third time.
    /// Other TVs report their own failures: true.
    public func openTVApp(_ app: TVApp) async -> Bool {
        guard usesATVSession else { await launchTVApp(app); return true }
        let host = selectedDevice?.ip
        guard let error = await sendATV({ atv, host in try await atv.launchApp(link: app.link, host: host) })
        else { return true }
        guard selectedDevice?.ip == host, TVConnectionText.remoteIsDown(error) || Self.atvTimedOut(error)
        else { return false }
        return await sendATV { atv, host in try await atv.launchApp(link: app.link, host: host) } == nil
    }

    /// The link as it is, once; the failure when it certainly didn't go.
    func openOnATV(_ link: String) async -> Error? {
        await sendATV { atv, host in try await atv.launchApp(link: link, host: host) }
    }
    func connectedATV() async -> Error? { await sendATV { atv, host in try await atv.connect(host: host) } }

    static func atvTimedOut(_ error: Error) -> Bool {
        if case ATVError.connectionTimeout = error { return true }
        return false
    }

    /// Opens the remote session without sending anything, so the TV reports
    /// its state (power, foreground app, volume). Android TV remote only.
    public func connectTV() async {
        guard usesATVSession else { return }
        await sendATV { atv, host in try await atv.connect(host: host) }
    }

    /// False when the key certainly didn't reach the TV (an Android TV; the others with `confirmed`).
    /// Port: a volume key goes to the TV behind the box when that one is the main volume; `own`: to
    /// the chosen device itself.
    /// `confirmed`: waits, at most `KeyWent.wait`, until a Samsung or another network TV has it, and says
    /// false when it hasn't (mini apps, the desktop remotes). Without it such a key counts as sent at once:
    /// a held arrow or typing can't wait for each one. A power key is never waited for: the TV goes off with it.
    @discardableResult
    public func pressTVKey(_ code: Int32, own: Bool = false, confirmed: Bool = false) async -> Bool {
        if !own, Self.volumeKeys.contains(code), mainIsBehindBox { return await stepBehindBox(code) }
        if PowerKey.toggles(code) { return await pressPowerKey() }     // port: guarded, never twice
        if lacksKey(code) { return false }                             // port: said in the panel (NoSuchKey.swift)
        if usesATVSession, !Self.volumeKeys.contains(code) {
            if tvHasOwnKeyboard {
                // Enter would press whatever has the focus; a Del too many is "Back" and closes the app
                if code == 66 || (code == LiveTyping.delKey && ownKeyboard.count == 0) { return false }
            }
            if code == LiveTyping.delKey { ownKeyboard.count = max(0, ownKeyboard.count - 1) } else { ownKeyboard.moved() }
        }
        if confirmed, code != TVKey.sleep, code != TVKey.wakeUp {
            if isSamsungSelected, let hub = samsung {
                let went = await hub.pressed(code)
                if went, isSamsungSelected, Self.volumeKeys.contains(code) { samsungVolumeKeySent() }
                return went
            }
            if isNetTVSelected, let hub = netTV { return await hub.pressed(code) }
        }
        if isSamsungSelected {
            samsungKey(code)
            if Self.volumeKeys.contains(code) { samsungVolumeKeySent() }
            return true
        }
        if isNetTVSelected { netTV?.key(code); return true }
        return await sendATV { atv, host in try await atv.pressKey(code, host: host) } == nil
    }

    static let volumeKeys: Set<Int32> = [ATVKeyCode.volumeUp, ATVKeyCode.volumeDown, ATVKeyCode.volumeMute]

    /// Port: an arrow held with the mouse. The key goes at once; still held 350 ms later, an
    /// Android TV gets the real key down (it repeats the key itself) and the key up on release,
    /// any other TV the key every 110 ms.
    public func holdTVKey(_ code: Int32) {
        ownKeyboard.moved()
        let previous = releaseTVKey()
        let timed = isSamsungSelected || isNetTVSelected
        keyHold = Task { [weak self] in
            await previous?.value
            guard let self else { return }
            if timed {
                await self.pressTVKey(code)
            } else if await self.sendATV({ atv, host in try await atv.pressKey(code, host: host) }) != nil {
                return
            }
            try? await Task.sleep(for: .milliseconds(Self.keyHoldDelay))
            if Task.isCancelled { return }
            if !timed {
                let failure = await self.sendATV { atv, host in try await atv.holdKey(code, down: true, host: host) }
                if failure == nil { self.keyDown = code }
                return
            }
            while !Task.isCancelled {
                await self.pressTVKey(code)
                // a slow TV: the next one only after this one, or they go on long after the release
                if self.isNetTVSelected, let ip = self.selectedDevice?.ip { await self.netTV?.flushSending(ip) }
                try? await Task.sleep(for: .milliseconds(Self.keyHoldRepeat))
            }
        }
    }

    /// Port: the held arrow is let go. The task ends once the key up has gone out.
    @discardableResult
    public func releaseTVKey() -> Task<Void, Never>? {
        guard let hold = keyHold else { return keyRelease }
        keyHold = nil
        hold.cancel()
        let before = keyRelease
        let release = Task { [weak self] in
            await before?.value
            await hold.value
            guard let self, let code = self.keyDown else { return }
            self.keyDown = nil
            await self.sendATV { atv, host in try await atv.holdKey(code, down: false, host: host) }
        }
        keyRelease = release
        return release
    }

    /// Port (same as the Windows build): walk the TV volume to `level` with
    /// VOLUME_UP / VOLUME_DOWN — the remote protocol has no "set level". One
    /// step per answer from the TV so a slow TV doesn't overshoot; a newer
    /// target replaces the walk; stops if the TV ignores three steps.
    public func setTVVolume(_ level: Int) {
        if isNetTVSelected, let hub = netTV {          // port: these TVs take a level
            hub.setVolume(level)
            tvVolume = hub.volume
            return
        }
        guard let v = tvVolume else { return }
        let target = min(v.max, max(0, level))
        let chosen = selectedDevice?.ip                     // the walk is this TV's only
        let output = cecVolume?.output?.device
        tvVolumeTarget = target
        let previous = tvVolumeTask
        previous?.cancel()
        tvVolumeTask = Task { [weak self] in
            _ = await previous?.value                           // one walk at a time
            try? await Task.sleep(for: .milliseconds(150))      // until the slider settles
            guard !Task.isCancelled else { return }
            await self?.walkTVVolume(to: target, max: v.max, output: output, chosen: chosen)
        }
    }

    private func walkTVVolume(to target: Int, max: Int, output: String?, chosen: String?) async {
        // Every exit but a newer drag clears the target, so the slider never
        // stays on a level the TV isn't at.
        defer { if !Task.isCancelled { tvVolumeTarget = nil } }
        var stuck = 0
        var previousUp: Bool?
        for _ in 0..<TVVolumeWalk.maxPresses {
            guard !Task.isCancelled, selectedDevice?.ip == chosen, let now = tvVolume?.level else { return }
            // the sound went to another output, or the scale is another: `target` was not about it
            guard tvVolume?.max == max, output == nil || cecVolume?.output?.device == output else { return }
            let step = TVVolumeWalk.next(now: now, target: target, previousUp: previousUp)
            guard case .press(let up) = step else { return }
            previousUp = up
            let code = up ? ATVKeyCode.volumeUp : ATVKeyCode.volumeDown
            let failure = await sendATV { atv, host in try await atv.pressKey(code, host: host) }
            if failure != nil { return }                        // the key didn't go out
            var moved = false
            for _ in 0..<20 {
                try? await Task.sleep(for: .milliseconds(20))
                if Task.isCancelled { return }
                if tvVolume?.level != now { moved = true; break }
            }
            stuck = moved ? 0 : stuck + 1
            if stuck >= 3 {                                     // limit / locked / fixed volume
                fixedVolume.walkStuck(host: chosen ?? "", level: now, max: max, target: target)
                gotTVVolume(tvVolume)
                return
            }
        }
    }

    /// Port: the level the TV reported; a box on HDMI-CEC fixed volume shows the volume keys.
    func gotTVVolume(_ volume: TVVolume?) {
        let first = reportedTVVolume == nil
        reportedTVVolume = volume
        tvVolume = fixedVolume.shown(volume, host: selectedDevice?.ip ?? "")
        if volume == nil { endLevelWait() } else if first { waitForLevel() }
    }

    /// Port: what the box says over ADB about its HDMI-CEC volume (nil: it didn't answer).
    /// A box that passes its volume keys on gets the keys and no slider of its own; one that
    /// doesn't keeps its slider, whatever a stuck walk suggested. The bus (TV, receiver) goes
    /// to `audioChain`, which picks the main volume control.
    /// No answer takes nothing back: one lost read must not put the box's own level up as the TV's.
    public func gotCECVolume(host: String, _ cec: CECVolume?) {
        guard let cec else {
            if host == selectedDevice?.ip { endLevelWait() }
            return
        }
        fixedVolume.told(host: host, keysOnly: cec.keysOnly)
        cecKnown[host] = cec
        guard host == selectedDevice?.ip, !isSamsungSelected, !isNetTVSelected else { return }
        tvVolume = fixedVolume.shown(reportedTVVolume, host: host)
        endLevelWait()
        readMainVolume()
    }

    /// Awaits the walk in flight. For tests.
    func flushTVVolume() async {
        await tvVolumeTask?.value
    }

    /// Port: the text is added to the TV's field. False when it certainly didn't reach the TV
    /// (Android TV remote and ADB only).
    @discardableResult
    public func sendTVText(_ text: String) async -> Bool {
        guard !text.isEmpty else { return true }
        if isSamsungSelected { samsungText(text); return true }
        if isNetTVSelected { netTV?.text(text); return true }
        // No paired remote but ADB works: FlingPort's keyboard on the TV (any alphabet)
        // (letters it can't type didn't reach the TV: the line about them is said there)
        let chosen = selectedDevice?.ip
        if !tvPaired, let adbTypeText, await adbTypeText(text) { return ADBText.command(text) != nil }
        guard selectedDevice?.ip == chosen else { return false }
        let unheard = await ownKeyboardSettled()
        guard selectedDevice?.ip == chosen else { return false }
        let own = tvHasOwnKeyboard
        if own, !OwnKeyboard.types(text) { lastError = OwnKeyboard.noLetters; return false }
        var failure = unheard
        if failure == nil { failure = await sendATV { atv, host in try await atv.sendText(text, host: host) } }
        guard let failure else {
            if own { ownKeyboard.count += text.unicodeScalars.count }
            return true
        }
        guard selectedDevice?.ip == chosen else { return false }       // ADB would type on the next TV
        // Port: the text certainly didn't go over the remote and ADB works — it goes over ADB, no error shown.
        if TVConnectionText.remoteIsDown(failure), let adbTypeText, await adbTypeText(text) {
            lastError = nil
            return ADBText.command(text) != nil
        }
        return false
    }

    /// One press opens voice search on the TV and starts streaming the Mac
    /// microphone; the next press ends the utterance.
    public func toggleVoiceSearch() async {
        if tvVoiceActive { await endVoiceSearch(); return }
        if isSamsungSelected { lastError = SamsungText.noVoice; return }
        if isNetTVSelected { lastError = SamsungText.noVoice; return }
        guard let atv else { return }
        guard let host = selectedDevice?.ip else { lastError = "No device selected"; return }
        watchATVEvents()
        do {
            try await atv.beginVoice(host: host)
            guard selectedDevice?.ip == host else {            // another TV was chosen meanwhile
                try? await atv.endVoice()
                return
            }
        } catch {
            guard selectedDevice?.ip == host else { return }
            lastError = Self.atvMessage(error)
            if case ATVError.tlsHandshakeFailed = error { refreshTVPaired() }   // port
            return
        }
        let capture = VoiceCapture()
        let (chunks, feed) = AsyncStream<Data>.makeStream()
        do {
            try capture.start { feed.yield($0) }
        } catch {
            // The TV is already listening; leaving the session open would wedge
            // every later mic press on voiceSessionActive.
            feed.finish()
            try? await atv.endVoice()
            lastError = Self.atvMessage(error)
            return
        }
        // A single consumer keeps chunks in utterance order; a Task per chunk
        // would let them interleave.
        voiceSendTask = Task {
            for await chunk in chunks { try? await atv.sendVoice(pcm: chunk) }
        }
        voiceCapture = capture
        voiceFeed = feed
        tvVoiceActive = true
        lastError = nil
    }

    public func endVoiceSearch() async {
        guard tvVoiceActive else { return }
        let tail = voiceCapture?.stop() ?? Data()
        if !tail.isEmpty { voiceFeed?.yield(tail) }
        voiceFeed?.finish()
        await voiceSendTask?.value
        voiceCapture = nil
        voiceFeed = nil
        voiceSendTask = nil
        tvVoiceActive = false
        if let atv { try? await atv.endVoice() }
    }

    /// Port: keeps the TV list and the chosen TV for the next start (AppState+NetTV's forget).
    internal func saveDeviceMemory() { deviceMemory?.save(selected: selectedDevice, known: devices) }

    internal func refreshTVPairedState() { refreshTVPaired() }

    private func refreshTVPaired() {
        if let hub = samsung, isSamsungSelected { tvPaired = hub.ready; return }
        if let hub = netTV, isNetTVSelected { tvPaired = hub.ready; return }
        guard let atv, let host = selectedDevice?.ip else { tvPaired = false; return }
        tvPaired = atv.hasPairing(host: host)
        followTV(atv, host)                          // port: a paired TV at a new address (Keys/)
    }

    /// Counterpart of `send` for the remote session: resolves the host, starts
    /// consuming the event stream, and routes failures into `lastError`.
    /// Port: returns the failure, nil when the command went out.
    @discardableResult
    private func sendATV(_ body: (AndroidTVRemote, String) async throws -> Void) async -> Error? {
        guard let atv else { return nil }
        guard let host = selectedDevice?.ip else { lastError = "No device selected"; return ATVError.noHostConfigured }
        watchATVEvents()
        do {
            try await body(atv, host)
            guard selectedDevice?.ip == host else { return nil }    // port: another TV's panel by now
            lastError = nil
            if !tvPaired { refreshTVPaired() }       // port: the TV still trusted us — mark restored
            return nil
        } catch {
            let message = Self.atvMessage(error)
            guard selectedDevice?.ip == host else { return error }
            lastError = message.map { plainer($0, ip: host) }
            // Port: the TV forgot this Mac (mark dropped) → the panel shows "Pair with TV".
            if case ATVError.tlsHandshakeFailed = error { refreshTVPaired() }
            if case ATVError.notPaired = error { refreshTVPaired() }
            atvLinkDropped(after: error)             // port: connects again by itself (AppState+Link)
            return error
        }
    }

    // MARK: - port: connection robustness

    /// Port: a remote key while the panel shows "Pair with TV". Nothing is sent
    /// into the void: one attempt only when the TV may still trust this Mac,
    /// otherwise say (once) what to press.
    public func pressTVKeyUnpaired(_ code: Int32) async {
        // the TV behind the box has a remote of its own
        if Self.volumeKeys.contains(code), mainIsBehindBox { await pressTVKey(code); return }
        // A Samsung, LG, Roku… has no pairing mark: "not paired" here is a link that is down. The
        // key brings it back, unless that would put a question on the TV's screen.
        if isSamsungSelected, let hub = samsung {
            if hub.remote.hasToken { await pressTVKey(code) }
            else if hub.remote.state == .off || hub.remote.state == .error { sayNotPaired() }
            return
        }
        if isNetTVSelected, let hub = netTV {
            if hub.asksNothing || selectedNetTV?.kind == .firetv { await pressTVKey(code) }
            else if hub.state == .off || hub.state == .error { sayNotPaired() }
            return
        }
        guard let atv, let host = selectedDevice?.ip else { lastError = "No device selected"; return }
        if await atv.mayTry(host: host) { await pressTVKey(code) }
        else if hasRemotePort[host] == false { lastError = NoSuchKey.line }      // a Chromecast: nothing to pair with
        else { sayNotPaired() }
    }

    private func sayNotPaired() {
        if lastError != TVConnectionText.notPaired { lastError = TVConnectionText.notPaired }
    }

    /// Port: whether this TV answered the last look, and when that was (the desktop remotes).
    public func onlineLook(_ ip: String) -> (online: Bool, at: Date)? {
        guard let online = tvOnline[ip], let at = lastOnlineCheck else { return nil }
        return (online, at)
    }

    /// Port: this Mac is on a network where a TV could be.
    public var hasNetwork: Bool { !LocalNet.cards().isEmpty }

    /// Port: which known TVs answer — the footer dot and the one-click switch
    /// offer. At most every 6 s (the panel refreshes every 2 s while open).
    public func checkOnline(force: Bool = false) async {
        guard !checkingOnline else { return }
        if !force, let last = lastOnlineCheck, abs(Date().timeIntervalSince(last)) < 6 { return }     // abs: the clock may be set back
        let hosts = devices.map(\.ip)
        guard !hosts.isEmpty else { return }
        let portsOf = Dictionary(hosts.map { ($0, reachabilityPorts($0)) }, uniquingKeysWith: { a, _ in a })
        checkingOnline = true
        defer { checkingOnline = false }
        lastOnlineCheck = Date()
        let gate = checkGate.epoch
        let reach = self.reach
        var results = await withTaskGroup(of: (String, Bool).self) { group -> [String: Bool] in
            for host in hosts {
                let ports = portsOf[host] ?? TVReachability.ports
                group.addTask { (host, await reach(host, ports)) }
            }
            var online: [String: Bool] = [:]
            for await (host, ok) in group { online[host] = ok }
            return online
        }
        // the Mac slept or changed its network meanwhile: these answers are about neither side
        guard gate == checkGate.epoch else { return }
        // the TV's remote session is up (it says something every few seconds): a lost knock isn't "away"
        if let ip = selectedDevice?.ip, results[ip] == false, usesATVSession,
           atvLink.phase == .up, atvLink.host == ip { results[ip] = true }
        let counts = checkGate.missesCount()
        // Port: weak Wi-Fi drops a check now and then: "not answering" after two in a row
        var shown = tvOnline
        for (host, ok) in results {
            guard ok || counts else {                  // the Mac's own trouble: nothing learnt about the TV
                lastCheck[host] = nil
                failsInRow[host] = 0
                if !checkGate.networkUp { shown[host] = false }
                continue
            }
            lastCheck[host] = ok
            failsInRow[host] = ok ? 0 : (failsInRow[host] ?? 0) + 1
            if ok { shown[host] = true } else if failsInRow[host, default: 0] >= 2 { shown[host] = false }
        }
        let back = selectedDevice.map { tvOnline[$0.ip] == false && shown[$0.ip] == true } ?? false
        if shown != tvOnline { tvOnline = shown }
        lookWhySilent()
        if back, lastError == SamsungText.noMAC { lastError = nil }      // it was turned on
        if back { remoteBack() }               // port (as on the PC): the remote follows the TV back
        // a Samsung that answered all along but whose remote dropped: back with its saved token
        else if let ip = selectedDevice?.ip, results[ip] == true, isSamsungSelected { samsung?.linkUpAgain() }
        // the same for an LG
        else if let ip = selectedDevice?.ip, results[ip] == true, isNetTVSelected { netTV?.linkDroppedAgain() }
        if let ip = selectedDevice?.ip, results[ip] == true { tryDroppedPairing(ip) }
        // port (as on the PC): after the chosen TV's first miss, the second check comes in ~2 s
        if let ip = selectedDevice?.ip, results[ip] == false, counts, failsInRow[ip] == 1 {
            Task { [weak self] in
                try? await Task.sleep(for: .seconds(2))
                guard let self, self.selectedDevice?.ip == ip else { return }
                await self.checkOnline(force: true)
            }
        }
        // port: the MAC of a TV that answers, for Wake-on-LAN when it doesn't (TVMACBook)
        let answering = results.filter { $0.value && TVMACBook.shared.mac(for: $0.key) == nil }.map(\.key)
        if !answering.isEmpty {
            DispatchQueue.global(qos: .utility).async { for ip in answering { TVMACBook.shared.learn(ip: ip) } }
        }
        onlineChecks &+= 1
        let paired = Set(hosts.filter { atv?.hasPairing(host: $0) == true })
        let alt = switchAdvisor.suggestion(current: selectedDevice, devices: devices,
                                           online: lastCheck, preferred: paired)
        if alt != suggestedDevice {
            if let alt, let cur = selectedDevice {
                ATVLog.shared.log("app", "\(cur.ip) is offline, \(alt.ip) answers: offering it")
            }
            suggestedDevice = alt
        }
    }

    private func atvSessionConnected() {
        if !tvPaired { refreshTVPaired() }
        atvLinkUp()                                  // port: clears link errors (AppState+Link)
        if let ip = selectedDevice?.ip { tvOnline[ip] = true; failsInRow[ip] = 0 }
    }

    /// The TV pushes power flips over the open session; without this the row
    /// label would update only after a toggle sent from here.
    func watchATVEvents() {
        guard atvEvents == nil, let atv else { return }
        // before any connect, and with no wait: the TV says once which app it shows, right after connecting (missed, YouTube
        // wasn't known for it and Cyrillic was dropped without a word), and keys pressed quickly keep their order
        let events = atv.events()
        atvEvents = Task { [weak self] in
            for await event in events {
                if Task.isCancelled { return }       // another TV was chosen: not about it
                switch event {
                case .connected: self?.atvSessionConnected()
                case .powerChanged(let on): self?.tvIsOn = on
                case .appChanged(let package):
                    if self?.tvCurrentApp != package { self?.ownKeyboard.appChanged() }
                    self?.tvCurrentApp = package
                case .volumeChanged(let level, let max, let muted):
                    // Port: the Android TV session can outlive the choice of a Samsung / LG /
                    // Roku…: its level is not the selected TV's
                    if let s = self, !s.isSamsungSelected, !s.isNetTVSelected {
                        s.gotTVVolume(max > 0 ? TVVolume(level: level, max: max, muted: muted) : nil)
                        if s.tvVolumeTarget == level { s.tvVolumeTarget = nil }
                    }
                case .textField(let report):
                    if let s = self, !s.isSamsungSelected, !s.isNetTVSelected {
                        if report == .closed, s.tvTextField != nil { s.closedTVTextField = s.tvTextField }
                        if case .opened = report { s.closedTVTextField = nil }
                        if report != .closed { s.ownKeyboard.fieldSeen = true }
                        s.tvFieldOpenings += 1
                        s.tvTextField = TVTextFieldState.after(s.tvTextField, report, closed: s.closedTVTextField,
                                                               fresh: s.tvFieldOpenings)
                    }
                case .disconnected:
                    self?.ownKeyboard.linkEnded()
                    self?.tvTextField = nil
                    self?.closedTVTextField = nil
                    self?.atvLinkDropped()           // port: the TV dropped the session
                    self?.tvVolume = nil
                    self?.reportedTVVolume = nil
                    self?.endLevelWait()
                    self?.tvVolumeTarget = nil
                    self?.tvIsOn = nil
                    self?.tvCurrentApp = nil
                }
            }
            // The stream ends with the session; without this reset the next
            // command would never re-subscribe and power state would freeze.
            if !Task.isCancelled { self?.atvEvents = nil }
        }
    }

    /// Port: plain words instead of raw errors (details go to the log); nil
    /// when there is nothing to say (a press dropped while reconnecting).
    private static func atvMessage(_ error: Error) -> String? {
        TVConnectionText.message(for: error)
    }

    /// Updates the slider immediately and sends the command once dragging
    /// settles. Synchronous because the UI binding must not await.
    public func setVolume(_ level: Int) {
        volume = min(100, max(0, level))
        let target = volume
        volumeAskedAt = Date()
        if let ip = selectedDevice?.ip { castVolumes[ip] = target; castVolumeAt = (ip, Date()) }
        endCastVolumeWait()
        volumeTask?.cancel()
        if isSamsungSelected { return }      // port: Samsung volume is the remote's Vol keys
        if isNetTVSelected { netTV?.setVolume(target); return }
        volumeTask = Task { [weak self] in
            try? await Task.sleep(for: Self.volumeDebounce)
            guard !Task.isCancelled, let self else { return }
            await self.send { catt, device in try catt.setVolume(target, device: device) }
        }
    }

    /// Awaits any in-flight debounced volume command. For tests and for shutdown.
    public func flushVolume() async {
        await volumeTask?.value
    }

    // MARK: - plumbing

    private func cast(_ url: String, kind: CastKind, seekTo: TimeInterval? = nil) async {
        if case .notCastable(let reason) = kind { lastError = reason; return }
        // A second cast while yt-dlp is still resolving the first would kill
        // the loading session and race the error display.
        guard !castInFlight else { return }
        castInFlight = true
        defer { castInFlight = false }
        if isSamsungSelected { await samsungCast(url, kind: kind); return }   // DLNA / TV apps
        if isNetTVSelected { lastError = await netTV?.cast(url, kind: kind); return }
        await send { catt, device in
            try catt.cast(url, kind: kind, device: device, seekTo: seekTo)
        }
    }

    /// Runs a blocking `catt` command off the main actor, then reports the
    /// outcome back on it.
    private func send(_ body: @escaping @Sendable (CattClient, String) throws -> Void) async {
        guard let catt else { lastError = "catt is not installed"; return }
        guard let device = selectedDevice?.ip else { lastError = "No device selected"; return }
        if let blocked = Tailnet.castBlockedReason(selectedDevice) { lastError = blocked; return }

        let failure = await offPool(.userInitiated) { () -> String? in
            do { try body(catt, device); return nil }
            catch let error as CattError { return error.message }
            catch { return error.localizedDescription }
        }

        castToldAt = ProcessInfo.processInfo.systemUptime
        lastError = throughVPN(failure, ip: device)
    }

    // MARK: - Port: TVs over Tailscale (see Tailscale.swift)

    /// The address catt talks to: the selected TV unless it's a tailnet TV whose Cast port is closed.
    private var castTarget: String? {
        guard let d = selectedDevice, Tailnet.castBlockedReason(d) == nil else { return nil }
        return d.ip
    }

    /// Adds a TV found on the tailnet (remembered across launches) and selects it. A TV
    /// already paired at home trusts this Mac's key on any address, so the pairing is
    /// carried over when the TV accepts it; otherwise the usual pairing flow asks for the code.
    public func addTailnetTV(_ tv: TailnetTV) async {
        TailnetTVStore.shared.save(tv)
        let device = tv.device
        devices.removeAll { $0.ip == device.ip }
        devices.append(device)
        await select(device: device)
        guard let atv, tv.remote, atv.store.identityExists, !atv.hasPairing(host: tv.ip),
              !atv.store.pairedHosts().isEmpty else { return }
        atv.store.recordPairedHost(tv.ip)
        watchATVEvents()
        do {
            try await atv.connect(host: tv.ip)
        } catch where Self.saysNothingAboutPairing(error) {
            // no answer over the tailnet this time: the TV hasn't said no, the mark stays
            refreshTVPaired()
            if selectedDevice?.ip == tv.ip { atvLinkDropped(after: error) }
            return
        } catch {
            atv.store.removePairedHost(tv.ip)
        }
        refreshTVPaired()
    }

    /// The TV didn't answer, or the connect was stopped: not its "no" to this Mac's certificate.
    nonisolated static func saysNothingAboutPairing(_ error: Error) -> Bool {
        switch error {
        case ATVError.connectionTimeout, ATVError.connectionFailed, ATVError.connectionClosed,
             ATVError.superseded, is CancellationError: return true
        default: return false
        }
    }

    /// Forgets a TV added over Tailscale.
    public func removeTailnetTV(ip: String) {
        TailnetTVStore.shared.remove(ip: ip)
        devices.removeAll { $0.ip == ip }
        deviceMemory?.forget(ip: ip)                    // or it is back after a restart
        guard selectedDevice?.ip == ip else { return }
        dropChoice()
    }

    /// The chosen TV was removed by hand: none is chosen now, and no other takes its place by itself.
    func dropChoice() {
        interactionGeneration += 1                      // a search under way would put it back
        leaveTV()
        selectedDevice = nil
        choiceRemoved = true
        apply(tab: tab, status: .empty)                 // what plays there is no longer followed
        saveDeviceMemory()
        samsungSelectionChanged()
        netTVSelectionChanged()
        refreshTVPaired()
        Task { await self.closeLeftSession() }
    }
}
