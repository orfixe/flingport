import AppKit
import SwiftUI
import FlingKit

/// Port, development only: `Fling --shots <folder>` draws the README's Mac pictures off screen,
/// on demo data, and quits. Nothing is contacted on purpose (the TVs are on documentation
/// addresses), no hotkey or media key is taken, and nothing from this Mac shows.
/// Run it through docs/screenshots/shoot_mac.sh: that gives it its own settings domain, the
/// language (`-lang ru|en`) and the theme (`FLING_SHOT_THEME=dark|light`).
enum ShotHarness {
    /// The remote starts with its type field open (FLING_SHOT_TYPE, checking its look). False in the app.
    @MainActor static var typeFieldOpen = false
    /// Settings → About asks GitHub as soon as it shows, as if its button were pressed (ShotLive). False in the app.
    @MainActor static var checksUpdatesAtOnce = false

    @MainActor
    static func run(into folder: String) {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        var dark = ProcessInfo.processInfo.environment["FLING_SHOT_THEME"] != "light"
        app.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        var suffix = Lang.current + (dark ? "" : "-light")
        // FLING_SHOT_SET=<id>: a set of Settings → Appearance (nothing is stored); a set that follows the
        // system is drawn in FLING_SHOT_THEME
        if let id = ProcessInfo.processInfo.environment["FLING_SHOT_SET"], let set = LookSet(rawValue: id) {
            let system = app.appearance
            Look.shared.preview(set.choice)
            if let d = set.choice.theme.dark { dark = d } else { app.appearance = system }
            suffix = Lang.current + "-" + id + (set.choice.theme.dark == nil && !dark ? "-light" : "")
        }
        let ru = Lang.isRussian
        typeFieldOpen = ProcessInfo.processInfo.environment["FLING_SHOT_TYPE"] != nil

        // port: the first run only where asked for (FLING_SHOT_FIRSTRUN=welcome|tv|pair|tour0|tour1|tour2)
        FirstRunCenter.shared.step = {
            switch ProcessInfo.processInfo.environment["FLING_SHOT_FIRSTRUN"] {
            case "welcome": return .welcome
            case "tv": return .chooseTV
            case "pair": return .pair
            case let s? where s.hasPrefix("tour"): return .tour(Int(s.dropFirst(4)) ?? 0)
            default: return nil
            }
        }()
        let state = PreviewHarness.makeState {
            $0.devices = [DeviceInfo(ip: "192.0.2.20", name: ru ? "Гостиная" : "Living room", model: "Mi TV Stick 4K"),
                          DeviceInfo(ip: "192.0.2.30", name: "Samsung Q80 (55)", model: "QE55Q80")]
            $0.selectedDevice = $0.devices.first
            $0.apply(tab: nil, status: CastStatus(title: nil, elapsed: nil, duration: nil, volume: 40, muted: false))
            $0.applyTVRemote(paired: true, isOn: true, currentApp: nil)
            // the box at 9 of 15 in front of a Samsung at 18: one slider, and the box's own under it
            var f = AudioChain.Facts()
            f.selfName = "Mi TV Stick 4K"; f.selfLevel = 9; f.selfMax = 15
            f.tv = true; f.tvName = "Samsung Q80"; f.tvMaker = "Samsung"; f.tvHost = "192.0.2.30"; f.tvLevel = 18
            $0.shotAudioChain = AudioChain.decide(f)
        }
        PanelLayoutStore.shared.look = KeyLook(style: .tonal, shape: .round)
        // FLING_SHOT_LAYOUT=compact|big|dpad|media: that preset of Settings → Panel (checking its look)
        if let preset = ProcessInfo.processInfo.environment["FLING_SHOT_LAYOUT"] { PanelLayoutStore.shared.layout = .preset(preset) }

        // FLING_SHOT_MINI=idle|playing: the mini view (MiniPanelView)
        if let mini = ProcessInfo.processInfo.environment["FLING_SHOT_MINI"] {
            UserDefaults.standard.set(true, forKey: MiniPanel.defaultsKey)
            if mini == "playing" {
                state.apply(tab: TabRef(url: "https://www.youtube.com/watch?v=demo", title: "Big Buck Bunny", browser: .chrome),
                            status: CastStatus(title: ru ? "Большой кролик Бак — короткометражный фильм" : "Big Buck Bunny, a short film about a rabbit",
                                               elapsed: 116, duration: 596, volume: 40, muted: false, state: .playing))
            } else {
                state.apply(tab: TabRef(url: "https://www.youtube.com/watch?v=demo", title: ru ? "Большой кролик Бак — YouTube" : "Big Buck Bunny - YouTube", browser: .chrome),
                            status: CastStatus(title: nil, elapsed: nil, duration: nil, volume: 40, muted: false))
            }
        }
        // FLING_SHOT_TILES=1: the app tiles, with no TV to name them
        if ProcessInfo.processInfo.environment["FLING_SHOT_TILES"] != nil {
            RemoteExtrasController.of(state).setFavorites(FavoriteApps.defaults + [FavoriteApp(package: "org.videolan.vlc")])
        }
        // FLING_SHOT_LIVEHELP=1: LIVE's first card
        if ProcessInfo.processInfo.environment["FLING_SHOT_LIVEHELP"] != nil {
            save(LiveHelpCard(done: {}).fixedSize(), "live-help-\(suffix)", folder)
            exit(0)
        }
        // FLING_SHOT_PANEL=<name>: only the panel, as <name>.png (the README's hero.gif, one per theme)
        if let only = ProcessInfo.processInfo.environment["FLING_SHOT_PANEL"], !only.isEmpty {
            // FLING_SHOT_ROOM=<points>: as the menu bar shows it on a screen with only this height for it
            if let room = ProcessInfo.processInfo.environment["FLING_SHOT_ROOM"].flatMap(Double.init) {
                PanelRoom.shared.fit(height: room)
                save(PanelScroll { PanelView(state: state, probesPermissions: false) }.fixedSize(), only, folder)
            } else {
                save(PanelView(state: state, probesPermissions: false).fixedSize(), only, folder)
            }
            exit(0)
        }
        #if DEBUG
        // FLING_SHOT_PERF=start,windows,…: memory and processor time of opening things (ShotPerf.swift)
        if ProcessInfo.processInfo.environment["FLING_SHOT_PERF"] != nil { ShotPerf.run(state: state) }
        // FLING_SHOT_APPS=1: the panel with its second window in every state (ShotApps.swift)
        if ProcessInfo.processInfo.environment["FLING_SHOT_APPS"] != nil { ShotApps.run(into: folder, suffix: suffix, state: state) }
        // FLING_SHOT_BRIDGE=allow|deny|none: the bridge of the browser extension, for a test browser (ShotPress.swift)
        if let answer = ProcessInfo.processInfo.environment["FLING_SHOT_BRIDGE"] { ShotBridge.run(state, answer) }
        // FLING_SHOT_FIT=1: everything at its narrowest, and which texts are cut (ShotFit.swift)
        if ProcessInfo.processInfo.environment["FLING_SHOT_FIT"] != nil {
            state.devices = [DeviceInfo(ip: "192.0.2.20", name: ShotFit.names[0], model: "Mi TV Stick 4K"),
                             DeviceInfo(ip: "192.0.2.30", name: "Samsung Q80", model: "QE55Q80"),
                             DeviceInfo(ip: "192.0.2.40", name: "LG C3", model: "LG")]
            state.selectedDevice = state.devices.first
            ShotPress.state = state
            // FLING_SHOT_TVLOG=<file>: an imitation of a Roku on this Mac (127.0.0.1:8060) is the chosen TV, and that is what it wrote down
            if ProcessInfo.processInfo.environment["FLING_SHOT_TVLOG"] != nil {
                UserDefaults.standard.set(Data(#"[{"kind":"roku","ip":"127.0.0.1","name":"Bench Roku","model":"55S425"}]"#.utf8), forKey: "netTVs")
                state.enableNetTV()
                state.devices.insert(DeviceInfo(ip: "127.0.0.1", name: "Bench Roku", model: "Roku"), at: 0)
                var done = false
                Task { await state.select(device: state.devices[0]); print("imitation: \(state.selectedDevice?.name ?? "not chosen")"); done = true }
                for _ in 0..<100 where !done { ShotLive.settle(0.1) }
            }
            ShotFit.run(into: folder, suffix: suffix, state: state)
        }
        #endif
        // FLING_SHOT_LIVE=1 (or a list of its parts): the real windows, on screen (ShotLive.swift)
        if ProcessInfo.processInfo.environment["FLING_SHOT_LIVE"] != nil {
            ShotLive.run(into: folder, suffix: suffix, state: state)
        }
        // FLING_SHOT_WINDOWS=1: the windows besides the panel, each as its own picture, for looking them
        // over in both themes and every language. Not "TV keys" and not "Remote access": those show
        // what this Mac really keeps (its TVs' names, its Tailscale account), and these are demo pictures.
        if ProcessInfo.processInfo.environment["FLING_SHOT_WINDOWS"] != nil {
            for page in SettingsView.Page.allCases where page != .keys {
                save(SettingsView.content(page).formStyle(.grouped).frame(width: 560, height: 640),
                     "settings-\(page.rawValue)-\(suffix)", folder)
            }
            // About, in each state of "Check for updates" (no network is asked)
            let page = URL(string: UpdateCheck.web + "/releases/tag/v9.9.9")!
            let checks: [(String, AboutSettings.Status)] = [
                ("checking", .checking), ("latest", .done(.latest)), ("newer", .done(.newer(version: "9.9.9", page: page))),
                ("offline", .done(.offline)), ("failed", .done(.failed))]
            for (name, status) in checks {
                save(AboutSettings(status: status).frame(width: 560, height: 520), "about-\(name)-\(suffix)", folder)
            }
            save(TVPicker(state: state).frame(width: 300).fixedSize(horizontal: false, vertical: true), "devices-\(suffix)", folder)
            save(TVHowTo().frame(width: 300).fixedSize(horizontal: false, vertical: true), "devices-howto-\(suffix)", folder)
            save(OnboardingView(missing: [.safari], onRecheck: {}).fixedSize(), "browser-access-\(suffix)", folder)
            save(KeyboardHelp(scheme: .arrows, moment: 1).frame(width: 290).padding(8), "help-keys-\(suffix)", folder)
            for step in ["welcome", "tv", "pair", "tour0", "tour1", "tour2"] {
                FirstRunCenter.shared.step = step == "welcome" ? .welcome : step == "tv" ? .chooseTV : step == "pair" ? .pair
                    : .tour(Int(step.dropFirst(4)) ?? 0)
                save(PanelView(state: state, probesPermissions: false).fixedSize(), "first-\(step)-\(suffix)", folder)
            }
            // the panel when something went wrong: each error line with its fix, then no TV at all
            FirstRunCenter.shared.step = nil
            let errors = [
                ("unpaired", "The remote isn't paired with the TV. Click “Pair” and type the code from the TV screen."),
                ("forgotten", "The TV has forgotten this Mac — it happens after a TV reset or update. Click “Pair” and type the code from the TV screen."),
                ("no-answer", "The TV didn't answer in time. Try again."),
                ("remote-off", "The remote isn't answering: the TV is off or on another network. Try again when the TV is on."),
                ("clipboard", "There's no link on the clipboard."),
                ("no-device", "No device selected"),
            ]
            for (name, text) in errors {
                state.lastError = text
                save(PanelView(state: state, probesPermissions: false).fixedSize(), "error-\(name)-\(suffix)", folder)
            }
            state.lastError = nil
            state.devices = []
            state.selectedDevice = nil
            save(PanelView(state: state, probesPermissions: false).fixedSize(), "panel-no-tv-\(suffix)", folder)
            exit(0)
        }
        // FLING_SHOT_KEYS=1: only the film behind "?" (KeyboardHelp), 20 pictures a second
        if ProcessInfo.processInfo.environment["FLING_SHOT_KEYS"] != nil {
            for i in 0..<Int(KeyboardDemo.length * 20) {
                let r = ImageRenderer(content: KeyboardHelp(scheme: .arrows, moment: Double(i) / 20).frame(width: 290).padding(8)
                    .background(Color(white: dark ? 0.16 : 0.95)).environment(\.colorScheme, dark ? .dark : .light))
                r.scale = 2
                guard let img = r.cgImage else { exit(1) }
                try? NSBitmapImageRep(cgImage: img).representation(using: .png, properties: [:])?
                    .write(to: URL(fileURLWithPath: folder).appendingPathComponent(String(format: "keys-%03d.png", i)))
            }
            exit(0)
        }
        save(PanelView(state: state, probesPermissions: false).fixedSize(),
             "mac-panel-\(suffix)", folder)
        save(ShortcutsSettings().formStyle(.grouped).frame(width: 560, height: 620),
             "mac-shortcuts-\(suffix)", folder)
        save(lookSamples(state).padding(16), "mac-key-styles-\(suffix)", folder)
        exit(0)
    }

    /// The remote in each key style, four in a row, each drawn with the store set to it.
    @MainActor
    private static func lookSamples(_ state: AppState) -> some View {
        let shots: [(String, NSImage)] = KeyStyle.allCases.compactMap { style in
            PanelLayoutStore.shared.look = KeyLook(style: style, shape: .round)
            let remote = RemoteView(state: state).frame(width: 300).fixedSize(horizontal: false, vertical: true)
                .look().background(Look.shared.window)
            guard let rep = draw(remote) else { return nil }
            let img = NSImage(size: NSSize(width: rep.size.width, height: rep.size.height))
            img.addRepresentation(rep)
            return (tr(style.title), img)
        }
        PanelLayoutStore.shared.look = KeyLook(style: .tonal, shape: .round)
        let rows = stride(from: 0, to: shots.count, by: 4).map { Array(shots[$0..<min($0 + 4, shots.count)]) }
        return VStack(alignment: .leading, spacing: 14) {
            ForEach(rows.indices, id: \.self) { r in
                HStack(alignment: .top, spacing: 14) {
                    ForEach(rows[r].indices, id: \.self) { i in
                        VStack(spacing: 6) {
                            Image(nsImage: rows[r][i].1)
                                .clipShape(RoundedRectangle(cornerRadius: 12))
                                .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color.primary.opacity(0.12)))
                            Text(verbatim: rows[r][i].0).font(.system(size: 12, weight: .medium))
                        }
                    }
                }
            }
        }
    }

    /// Draws the view and writes <name>.png.
    @MainActor
    static func save(_ view: some View, _ name: String, _ folder: String) {
        guard let rep = draw(view.look().background(Look.shared.window)) else { return }
        let url = URL(fileURLWithPath: folder).appendingPathComponent("\(name).png")
        try? rep.representation(using: .png, properties: [:])?.write(to: url)
        print("\(url.path) \(rep.pixelsWide)x\(rep.pixelsHigh)")
    }

    /// Draws the view in an off-screen window at the screen's scale.
    @MainActor
    private static func draw(_ view: some View) -> NSBitmapImageRep? {
        hosted(view) { host in
            guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return nil }
            host.cacheDisplay(in: host.bounds, to: rep)
            return rep
        }
    }

    /// The view laid out in an off-screen window.
    @MainActor
    static func hosted<T>(_ view: some View, passes: Int = 5, _ then: (NSView) -> T) -> T {
        let host = NSHostingView(rootView: view)
        let size = host.fittingSize
        let area = NSRect(x: -10000, y: -10000, width: size.width, height: size.height)
        #if DEBUG
        let window = ShotPress.presses ? ShotPress.KeyWindow(contentRect: area, styleMask: [.borderless], backing: .buffered, defer: false)
            : NSWindow(contentRect: area, styleMask: [.borderless], backing: .buffered, defer: false)
        #else
        let window = NSWindow(contentRect: area, styleMask: [.borderless], backing: .buffered, defer: false)
        #endif
        window.appearance = NSApp.appearance
        window.contentView = host
        host.frame = NSRect(origin: .zero, size: size)
        window.orderFrontRegardless()
        // let SwiftUI lay out and finish its first pass
        for _ in 0..<passes { RunLoop.main.run(until: Date().addingTimeInterval(0.15)); host.layoutSubtreeIfNeeded() }
        defer { window.orderOut(nil) }
        return then(host)
    }
}
