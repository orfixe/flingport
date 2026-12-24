// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import Combine
import FlingKit

/// Port: what the Windows / Linux build adds around casting, wired to upstream's AppState
/// from one place — the browser-extension bridge, the ⌃⌥⌘C hotkey, the file queue,
/// "now on TV" notifications and the Settings window.
@MainActor
final class PortServices: ObservableObject {
    static let shared = PortServices()

    let settings = PortSettings.shared
    let queue = MediaQueue()
    private(set) var state: AppState?
    private var bridge: BrowserBridge?
    private var hotkey: GlobalHotkey?
    private var cancellables = Set<AnyCancellable>()
    private var detector = TrackChangeDetector()
    /// A cast started outside the panel: poll the TV a while so the menu bar and
    /// notifications learn about it.
    private var watchUntil = Date.distantPast
    /// The bridge's cast is queued but AppState hasn't flagged it in flight yet.
    private var bridgeCasting = false

    /// Set by StatusItemController.
    var isPanelShown: () -> Bool = { false }
    /// Port: the panel stays open while a window of macOS itself is answered (FlingPanel.hold).
    var holdPanel: (Bool) -> Void = { _ in }
    var openPanel: () -> Void = {}
    /// Port (protocol 2 `toggle_panel`): opens the panel, or closes it when open.
    var togglePanel: () -> Void = {}

    /// The active tab of the browser the extension last reported (Firefox, Edge… too).
    @Published private(set) var browserTab: BrowserTab?
    @Published private(set) var bridgeError: String?
    /// The port the bridge really listens on; nil while it doesn't.
    @Published private(set) var bridgePort: UInt16?
    /// Somebody was allowed or refused: there is something to ask again.
    @Published private(set) var extensionsAnswered = !ExtensionQuestion.kept.isEmpty
    private lazy var extensionDoor = ExtensionQuestion.door()

    struct BrowserTab: Equatable {
        let url: String
        let title: String
        let browser: String
        /// Where the page's player is, worth resuming at (the extension's resumePoint).
        let resumeAt: TimeInterval?
        let mediaSrc: String?
        var audioTrack: String? = nil     // YouTube: the dub picked in the tab (YouTubeAudioTrack)
        var captions: String? = nil       // YouTube: the captions language on in the tab (YouTubeCaptions)
        let at: Date
        var fresh: Bool { Date().timeIntervalSince(at) < 180 }   // the extension's heartbeat is 1 min
    }

    func start(state: AppState) {
        self.state = state
        queue.executable = CattClient.resolveExecutable()
        queue.device = { [weak state] in state?.selectedDevice?.ip }
        queue.language = Lang.current
        queue.tr = { tr($0) }
        queue.notify = { Notifier.shared.post($0) }
        queue.error = { [weak state] in state?.lastError = $0 }
        queue.pollSoon = { [weak self] in self?.watch(seconds: 30) }
        Task.detached(priority: .background) { MediaFiles.cleanTmp() }

        state.$status
            .receive(on: RunLoop.main)
            .sink { [weak self] st in self?.statusChanged(st) }
            .store(in: &cancellables)

        // "Cast this tab" reads Safari / Chrome over AppleScript, which has no audio track or
        // captions: the extension's recent report of the same YouTube video lends them.
        state.onTabCast = { [weak self] url in
            guard let self, let tab = self.browserTab else { return }
            let track = YouTubeAudioTrack.fromReport(track: tab.audioTrack, reportURL: tab.url,
                                                     reportedAt: tab.at, castURL: url)
            let captions = YouTubeCaptions.fromReport(lang: tab.captions, reportURL: tab.url,
                                                      reportedAt: tab.at, castURL: url)
            self.sendYouTubeChoices(track: track, captions: captions, url: url)
        }
        state.onStopCast = { [weak self] in self?.queue.beforeOtherCast() }
        if settings.bridge { startBridge() }
        DeskRemotes.shared.start(state)
        if settings.hotkey { setHotkey(true) }
        // The panel's own poll runs only while it is open or something casts; this one covers
        // casts started from the extension / hotkey with the panel closed, and the queue.
        Beat.shared.add("outside", every: { [weak self] in
            guard let self, let state = self.state else { return nil }
            return Pace.outside(panelOpen: self.isPanelShown(), casting: state.panel == .casting,
                                awaited: Date() < self.watchUntil || self.queue.isActive)
        }) { Task { await state.refreshStatus() } }
        queue.objectWillChange.receive(on: RunLoop.main).sink { Beat.shared.look() }.store(in: &cancellables)
    }

    // MARK: - status, notifications

    private func statusChanged(_ st: CastStatus) {
        guard let state else { return }
        queue.observe(st)
        guard let title = detector.feed(device: state.selectedDevice?.ip, status: st) else { return }
        guard settings.notifyTrack, !isPanelShown(), !queue.quietTrack else { return }
        // port (as on the PC): title, channel / app, cover or the app's icon (TrackNotice.swift)
        let np = ADBGlue.shared.nowPlaying
        let package = state.tvCurrentApp ?? np.package ?? ""
        Notifier.shared.post(TrackNotice.make(title: title, adb: np, appName: HelperGlue.shared.label(package),
                                              appIcon: HelperGlue.shared.iconURL(package), tab: state.tab))
    }

    private func watch(seconds: TimeInterval) {
        watchUntil = max(watchUntil, Date().addingTimeInterval(seconds))
        Beat.shared.look()
    }

    // MARK: - casting from outside the panel

    /// ⌃⌥⌘C: the frontmost browser's tab. Chrome / Safari are read directly (AppleScript, as
    /// upstream's ⌘⇧C); any other browser through the tab its extension reported.
    func castFrontTab() async {
        guard let state else { return }
        // The app behind the panel when the panel holds the keyboard
        let front = FrontmostAppTracker.shared.frontmostBundleID()
        let frontApp = front.flatMap { NSRunningApplication.runningApplications(withBundleIdentifier: $0).first }
        let frontName = frontApp?.localizedName ?? ""
        let scriptable = Browser.allCases.contains { $0.bundleIdentifier == front }
        if let tab = browserTab, tab.fresh, !frontName.isEmpty,
           frontName.localizedCaseInsensitiveContains(tab.browser) || !scriptable {
            await castLink(tab.url, title: tab.title, start: tab.resumeAt ?? MediaFiles.urlStart(tab.url),
                           mediaSrc: tab.mediaSrc, audioTrack: tab.audioTrack, captions: tab.captions)
            return
        }
        queue.beforeOtherCast()
        watch(seconds: 60)
        await state.castFrontmostTab()
    }

    /// A link with an optional start; `mediaSrc` is the page's own stream file, used when
    /// the page itself isn't something catt can open.
    func castLink(_ url: String, title: String? = nil, start: TimeInterval?, mediaSrc: String? = nil,
                  audioTrack: String? = nil, captions: String? = nil) async {
        guard let state else { return }
        defer { sendYouTubeChoices(track: audioTrack, captions: captions, url: url) }
        var target = url
        var kind = URLClassifier.classify(url)
        if let src = mediaSrc, !kind.isCastable, URLClassifier.classify(src) == .directMedia {
            target = src
            kind = .directMedia
        }
        if case .notCastable(let reason) = kind, reason == "Not a video page" {
            kind = .extractableSite          // asked for from the browser: let yt-dlp try the page
        }
        queue.beforeOtherCast()
        watch(seconds: 60)
        await state.castLink(target, kind: kind, seekTo: start)
    }

    /// YouTube on a Cast TV: the audio track and the captions picked in the browser tab, asked
    /// of the TV's YouTube app once the video plays (YouTubeAudioTrack.swift). Not after a failed cast.
    private func sendYouTubeChoices(track: String?, captions: String?, url: String) {
        guard let state, state.lastError == nil, !state.isSamsungSelected, !state.isNetTVSelected,
              let host = state.selectedDevice?.ip, let video = URLClassifier.youTubeVideoID(url) else { return }
        let commands = YouTubeLounge.tabCommands(video: video, track: track, captions: captions)
        guard !commands.isEmpty else { return }
        Task { [weak state] in
            let outcome = await YouTubeLounge.send(host: host, commands: commands, playing: {
                await MainActor.run { state?.status.hasMedia ?? false }
            })
            NSLog("youtube %@: %@", commands.map(\.name).joined(separator: "+"), String(describing: outcome))
        }
    }

    func castClipboard() async {
        guard let state else { return }
        guard let raw = ClipboardReader.read() else { state.lastError = "Clipboard is empty"; return }
        let path = raw.hasPrefix("file://") ? (URL(string: raw)?.path ?? raw) : raw
        if path.hasPrefix("/"), FileManager.default.fileExists(atPath: path) {
            queue.send(paths: [path])                                   // a copied file path
            return
        }
        guard MediaFiles.isWeb(raw) else { state.lastError = "Not a web page"; return }
        await castLink(raw, start: MediaFiles.urlStart(raw))
    }

    // MARK: - files

    func pickFiles(slideshow: Bool = false) {
        let p = NSOpenPanel()
        p.canChooseDirectories = true
        p.canChooseFiles = !slideshow
        p.allowsMultipleSelection = !slideshow
        p.message = tr(slideshow ? "Choose a folder with photos" : "Choose videos, music, photos, playlists or folders")
        p.prompt = tr("Show")
        if let dir = settings.mediaDir { p.directoryURL = URL(fileURLWithPath: dir) }
        NSApp.activate(ignoringOtherApps: true)
        guard p.runModal() == .OK, !p.urls.isEmpty else { return }
        let paths = p.urls.map(\.path)
        settings.mediaDir = slideshow ? paths[0] : (paths[0] as NSString).deletingLastPathComponent
        watch(seconds: 60)
        if slideshow { queue.startSlideshow(folder: paths[0]) } else { queue.send(paths: paths) }
    }

    // MARK: - hotkey, bridge

    func setHotkey(_ on: Bool) {
        if on {
            if hotkey == nil {
                hotkey = GlobalHotkey { Task { @MainActor in await PortServices.shared.castFrontTab() } }
            }
        } else {
            hotkey = nil
        }
    }

    private func startBridge() {
        let d = UserDefaults.standard
        let own = UInt16(exactly: d.integer(forKey: "bridge_port")).flatMap { $0 >= 1024 ? $0 : nil }
        let ids = Set((d.stringArray(forKey: "bridge_extension_ids") ?? []).filter { !$0.isEmpty })
        let b = BrowserBridge(port: own ?? BridgeHTTP.defaultPort, fixed: own != nil, allowedIDs: ids,
                              door: extensionDoor) { path, body in
            try await PortServices.shared.bridgeRequest(path, body)
        }
        b.onLost = { [weak self] why in
            self?.bridgePort = nil
            self?.bridgeError = why
        }
        bridge = b
        Task { [weak self] in
            let why = await b.start()
            self?.bridgeError = why
            self?.bridgePort = why == nil ? b.port : nil
        }
    }

    func extensionsChanged() { extensionsAnswered = !extensionDoor.kept.isEmpty }
    func answerExtension(_ c: ExtensionGate.Caller, allow: Bool) { extensionDoor.answer(c, allow: allow) }
    func askExtensionsAgain() { extensionDoor.forget() }

    /// The chosen TV has a remote for keys: a paired Android TV, a Samsung, an LG, Roku…
    var remoteTakesKeys: Bool {
        guard let state else { return false }
        return state.tvPaired || state.isSamsungSelected || state.isNetTVSelected
    }

    /// Requests from the extension → actions, then the app's state as JSON (fling_app.py bridge_handler).
    func bridgeRequest(_ path: String, _ body: [String: Any], shortcut: Bool = false) async throws -> [String: Any] {
        guard let state else { throw BridgeError("starting") }
        if !shortcut, !settings.extensionSeen { settings.extensionSeen = true }   // port: a key press isn't the extension
        if path == "/v1/ping" || path == "/v1/status" { return snapshot() }
        if path == "/v1/actions" {        // port: protocol 2 (BridgeActions.swift), as on the PC
            return BridgeActions.list(apps: actionApps, scenes: RemoteExtrasController.of(state).scenes.map(\.name))
        }
        if path == "/v1/tab" {
            let url = String((body["url"] as? String ?? "").prefix(4096))
            if MediaFiles.isWeb(url) {
                let media = body["media"] as? [String: Any]
                let src = HomeAddress.stream(media?["src"], page: url)
                browserTab = BrowserTab(url: url, title: String((body["title"] as? String ?? "").prefix(300)),
                                        browser: String((body["browser"] as? String ?? "Browser").prefix(40)),
                                        resumeAt: Self.resumePoint(media), mediaSrc: src,
                                        audioTrack: YouTubeAudioTrack.pick(media?["audio_track"], url: url),
                                        captions: YouTubeCaptions.pick(media?["captions"], url: url), at: Date())
            }
            return ["ok": true]
        }
        let action = body["action"] as? String ?? ""
        func number(_ k: String) -> Double? { (body[k] as? NSNumber)?.doubleValue }
        try BridgeActions.check(body, chosen: state.selectedDevice?.ip)
        // port (protocol 2): what can't run now says why (409), as on the PC
        if BridgeActions.action(action) != nil || action == "key" {
            if !BridgeActions.withoutTV.contains(action), state.selectedDevice == nil {
                throw BridgeActions.Failure("no_device", "no TV is chosen")
            }
            // mute: the TV behind the box has a remote of its own
            let ownRemote = state.mainIsBehindBox && ["mute", "vol_up", "vol_down"].contains(action == "key" ? body["key"] as? String ?? "" : action)
            if BridgeActions.remoteKeys.contains(action), !remoteTakesKeys, !ownRemote {
                throw BridgeActions.Failure("unavailable", "the TV takes no keys now")
            }
        }
        switch action {
        case "cast":
            let url = (body["url"] as? String ?? "").trimmingCharacters(in: .whitespaces)
            // web links only: a page must not cast this Mac's files
            guard MediaFiles.isWeb(url) else { return ["ok": false, "error": tr("Not a web page")] }
            let src = HomeAddress.stream(body["media_src"], page: url)
            let start = number("start").flatMap { $0 > 3 ? $0 : nil }
            let track = YouTubeAudioTrack.pick(body["audio_track"], url: url)
            let captions = YouTubeCaptions.pick(body["captions"], url: url)
            bridgeCasting = true
            state.lastError = nil
            Task {
                await castLink(url, title: body["title"] as? String, start: start, mediaSrc: src,
                               audioTrack: track, captions: captions)
                bridgeCasting = false
            }
            var snap = snapshot()
            snap["casting"] = true
            snap["error"] = NSNull()
            return snap
        case "play_pause":
            if state.panel == .casting { Task { await state.togglePlayPause() } } else { key(85) }
        case "seek":
            let s = Int(max(-3600, min(3600, number("seconds") ?? Double(AppState.seekStep))))
            Task { await state.seek(by: s) }
        case "stop":
            queue.stop()
            Task { await state.stopCasting() }
        // no file queue: the TV's own next / previous (it did nothing)
        case "next": if queue.count == 0, remoteTakesKeys { key(87) } else { queue.next() }
        case "prev": if queue.count == 0, remoteTakesKeys { key(88) } else { queue.previous() }
        case "volume":
            if body["level"] != nil {
                let level = try BridgeActions.int(body, for: BridgeActions.action("volume")!)
                guard state.takesVolumeLevel else {
                    throw BridgeActions.Failure("unavailable", "the TV takes only the volume keys")
                }
                Task { await state.setMainVolume(level) }
            }
        case "key":
            guard let code = Self.keys[body["key"] as? String ?? ""] else {
                throw BridgeActions.Failure("bad_param", "unknown key \(body["key"] ?? "")")
            }
            key(code)
        case "launch":
            if let name = (body["app"] as? String)?.lowercased() {      // the extension's older form
                guard let app = TVApp.catalog.first(where: { $0.name.lowercased() == name }) else {
                    throw BridgeActions.Failure("bad_param", "unknown app")
                }
                Task { await state.launchTVApp(app) }
            } else {
                let extras = RemoteExtrasController.of(state)
                let pkg = try BridgeActions.choice(body, for: BridgeActions.action("launch")!,
                                                   values: actionApps.map(\.pkg))
                if let app = extras.favorites.first(where: { $0.package == pkg }) { Task { await extras.launch(app) } }
            }
        // port (protocol 2): every remote key as its own action, the TV's power, the panel
        case "up", "down", "left", "right", "ok", "back", "home", "mute", "power": key(Self.keys[action]!)
        case "settings": key(TVKey.settings)
        case "rewind", "ffwd":
            if state.panel == .casting { Task { await state.seek(by: action == "ffwd" ? AppState.seekStep : -AppState.seekStep) } }
            else { key(Self.keys[action]!) }
        case "vol_up", "vol_down": volumeStep(action == "vol_up" ? 1 : -1)
        case "volume_step":
            let delta = try BridgeActions.int(body, for: BridgeActions.action("volume_step")!)
            guard volumeClicks.allow() else { throw BridgeActions.Failure("too_fast", "over 60 volume steps a second") }
            volumeStep(delta)
        case "tv_on": Task { _ = await RemoteExtrasController.of(state).turnOn() }
        case "tv_off": Task { _ = await RemoteExtrasController.of(state).turnOff() }
        case "sleep_timer":
            let m = try BridgeActions.int(body, for: BridgeActions.action("sleep_timer")!)
            RemoteExtrasController.of(state).setSleep(minutes: m == 0 ? nil : m)
        case "scene":
            let extras = RemoteExtrasController.of(state)
            let name = try BridgeActions.choice(body, for: BridgeActions.action("scene")!, values: extras.scenes.map(\.name))
            if let scene = extras.scenes.first(where: { $0.name == name }) { extras.run(scene) }
        case "dim":
            let level = try BridgeActions.int(body, for: BridgeActions.action("dim")!)
            Task { await HelperGlue.shared.setDim(min(level, 80)) }      // Fling Agent dims up to 80 %
        case "toggle_panel": togglePanel()
        case "cast_tab": Task { await castFrontTab() }
        case "text": Task { await state.sendTVText(String((body["text"] as? String ?? "").prefix(500))) }
        case "wake": Task { await state.wakeTV() }
        case "select_device":
            if let d = state.devices.first(where: { $0.ip == body["ip"] as? String }) {
                Task { await state.select(device: d) }
            }
        case "notify_track": settings.notifyTrack = (body["on"] as? Bool) ?? !settings.notifyTrack
        case "rescan", "refresh":
            state.startFinding()
            Task { await state.refresh() }
        case "open_panel", "open_setup": openPanel()
        case "pair_remote":
            openPanel()
            Task { await state.startTVPairing() }
        default:
            throw BridgeActions.Failure("unknown_action", "unknown action \(action)")
        }
        var snap = snapshot()
        if let a = BridgeActions.action(action) { snap["message"] = Lang.isRussian ? a.ru : a.en }   // protocol 2
        return snap
    }

    /// Port: a remote key, as the panel's own buttons send it.
    private func key(_ code: Int32) {
        guard let state else { return }
        Task { await state.pressTVKey(code) }
    }

    /// The panel's app tiles that have a package (what `launch` can open).
    var actionApps: [(pkg: String, name: String)] {
        guard let state else { return [] }
        return RemoteExtrasController.of(state).favorites.filter { !$0.package.isEmpty }.map { ($0.package, $0.name) }
    }

    /// Port (protocol 2, as on the PC): `volume_step` clicks. With the remote: one TV volume key a click;
    /// else Cast, 2 points a click. Clicks add up, at most 30 one way wait.
    private var volumeClicks = VolumeClicks()
    private var volumeWorker: Task<Void, Never>?

    func volumeStep(_ delta: Int) {
        volumeClicks.add(delta, for: state?.selectedDevice?.ip)
        guard volumeWorker == nil else { return }
        volumeWorker = Task { [weak self] in
            while let self, let state = self.state {
                let tv = state.selectedDevice?.ip
                guard let one = self.volumeClicks.take(for: tv) else { break }
                // the TV is away: the clicks still waiting must not all come once it is back
                if await !state.stepMainVolume(one) { self.volumeClicks.drop(for: tv) }
                if !state.mainIsCast { try? await Task.sleep(for: .milliseconds(90)) }
            }
            self?.volumeWorker = nil
        }
    }

    /// Android key codes by the extension's names (fling_app.py KEY).
    static let keys: [String: Int32] = [
        "power": 26, "home": 3, "back": 4, "up": 19, "down": 20, "left": 21, "right": 22, "ok": 23,
        "vol_up": 24, "vol_down": 25, "mute": 164, "play_pause": 85, "rewind": 89, "ffwd": 90,
    ]

    /// The extension's resumePoint(): well into the video and not near its end.
    static func resumePoint(_ m: [String: Any]?) -> TimeInterval? {
        guard let m, m["ended"] as? Bool != true,
              let t = (m["time"] as? NSNumber)?.doubleValue,
              let d = (m["duration"] as? NSNumber)?.doubleValue, d > 0,
              t >= 5, d - t >= 10 else { return nil }
        return t.rounded(.down)
    }

    func snapshot() -> [String: Any] {
        guard let state else { return ["ok": false] }
        state.readMainVolume()
        let panel: String
        switch state.panel {
        case .setupNeeded: panel = "setup"
        case .casting: panel = "casting"
        case .idleCastable: panel = "idle_castable"
        case .idleNotCastable: panel = "idle_not_castable"
        }
        let st = state.status
        let mediaState: String? = st.hasMedia ? st.state.rawValue.uppercased() : nil
        func opt(_ v: Any?) -> Any { v ?? NSNull() }
        return [
            "ok": true, "app": "fling", "os": "macOS", "lang": Lang.current,
            "version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "",
            "catt": state.panel != .setupNeeded,
            "device": state.selectedDevice.map { ["name": $0.name, "ip": $0.ip] as [String: Any] } ?? NSNull(),
            "devices": state.devices.map { ["name": $0.name, "ip": $0.ip] },
            "scanning": state.devices.isEmpty && !state.tvSearch.ended,
            "panel": panel, "casting": state.castInFlight || bridgeCasting,
            "media": ["state": opt(mediaState == "UNKNOWN" ? "PLAYING" : mediaState), "title": opt(st.title),
                      "elapsed": opt(st.elapsed), "duration": opt(st.duration),
                      "subtitle": opt(queue.isLive ? queue.positionLabel : nil)] as [String: Any],
            "volume": opt(state.mainVolume.percent),      // null: not known yet, or only keys
            "muted": opt(state.mainMuted),
            "protocol": BridgeActions.proto, "features": BridgeActions.features,
            "motion": Motion.shared.on,   // the extension's popup follows
            "remote": ["paired": state.tvPaired, "on": opt(state.tvIsOn),
                       "app": opt(state.tvCurrentApp.map(TVApp.displayName(forPackage:)))] as [String: Any],
            "youtube_linked": false,
            "yt_live": queue.isLive,          // the popup shows previous / next: the file queue's here
            "notify_track": settings.notifyTrack,
            "apps": TVApp.catalog.map(\.name),
            "error": opt(state.lastError.map { tr($0) }),
        ]
    }

    // MARK: - settings window

    private var settingsWindow: NSWindow?

    /// `page`: at that page, in the open window too.
    func openSettings(page: SettingsView.Page? = nil) {
        if let page, settingsWindow != nil { SettingsView.turnTo.send(page) }      // the window keeps its size and what is typed there
        if settingsWindow == nil { settingsWindow = SettingsWindow.make(page: page ?? .general) }
        NSApp.activate(ignoringOtherApps: true)
        settingsWindow?.makeKeyAndOrderFront(nil)
    }
}
