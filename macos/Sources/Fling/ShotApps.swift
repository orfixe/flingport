// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import SwiftUI
import WebKit
import FlingKit

/// Port, development only, not in a release build: `FLING_SHOT_APPS=1 Fling --shots <folder>` draws the panel with its
/// second window ("Apps") beside it in every state, on demo data. FLING_SHOT_ONLY=<name>,…: only those.
/// The mini apps are real pages: run it from a bundle with the widgets, with a home folder of its own.
@MainActor
enum ShotApps {
    private static let only = ProcessInfo.processInfo.environment["FLING_SHOT_ONLY"]?.split(separator: ",").map(String.init)

    static func run(into folder: String, suffix: String, state: AppState) {
        let real = getpwuid(getuid()).flatMap { String(cString: $0.pointee.pw_dir) } ?? ""
        guard FileManager.default.homeDirectoryForCurrentUser.standardizedFileURL.path != URL(fileURLWithPath: real).standardizedFileURL.path else {
            print("apps: skipped, this is the person's own home folder"); exit(1)
        }
        let center = WidgetCenter.shared
        center.runtime = WidgetGlue.resources
        center.tv = AppStateWidgetTV(state: state, look: { WidgetGlue.look() }, cast: { _ in })
        center.register(SleepWidgetProvider(RemoteExtrasController.of(state)), for: "sleep")
        for name in ["MMM-FlingPortNow", "MMM-FlingPortKeys", "MMM-FlingPortSleep"] {
            guard let dir = WidgetGlue.samples.first(where: { $0.lastPathComponent == name }), let p = try? WidgetPackage.read(folder: dir) else { print("apps: no \(name)"); continue }
            center.install(p, hosts: [], start: WidgetGlue.bundled[name])
        }
        let kept = Set(center.widgets.map(\.id))
        let tv = state.selectedDevice, all = state.devices
        for (name, set) in scenes(state) where only?.contains(name) ?? true {
            state.devices = all
            state.selectedDevice = tv
            state.lastError = nil
            profile = full
            AppsActionStore.shared.set = AppsActions()
            AppsChooser.shot = nil
            for id in center.widgets.map(\.id) where !kept.contains(id) { center.remove(id) }
            state.applyTVRemote(paired: true, isOn: true, currentApp: nil)
            state.apply(tab: page, status: quiet)
            state.shot(online: true)
            ADBGlue.shared.shot(.idle)
            for w in center.widgets where !w.enabled { center.setEnabled(w.id, true) }
            set()
            save(state, name, folder, suffix)
        }
        // the tiles with "+" open, for each answer about the TV's app list
        state.devices = all; state.selectedDevice = tv
        state.applyTVRemote(paired: true, isOn: true, currentApp: nil)
        let extras = RemoteExtrasController.of(state)
        let lists: [(String, AppsList, String)] = [("here", .here, ""), ("search", .here, "ne"), ("nothing", .here, "zzz"), ("reading", .reading, ""),
            ("empty", .empty, ""), ("not-allowed", .notAllowed, ""), ("declined", .declined, ""), ("unsupported", .unsupported, ""), ("failed", .failed, "")]
        for (name, list, query) in lists where only?.contains("tiles-" + name) ?? true {
            extras.setFavorites(FavoriteApps.defaults.dropLast(5).map { $0 })
            AppsChooser.shot = (list, query)
            if name == "here" { extras.addFavorite(FavoriteApps.defaults[1]) }        // there already
            tile(FavoriteAppsGrid(state: state, choosing: true), "tiles-" + name, folder, suffix)
            extras.already = nil
        }
        AppsChooser.shot = nil
        if only?.contains("tiles-none") ?? true {
            extras.setFavorites([])
            tile(FavoriteAppsGrid(state: state), "tiles-none", folder, suffix)
        }
        exit(0)
    }

    private static func tile(_ v: some View, _ name: String, _ folder: String, _ suffix: String) {
        ShotHarness.hosted(v.frame(width: 320).padding(.vertical, 8).environment(\.layoutDirection, way).look().background(Look.shared.window)) { host in
            guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return }
            host.cacheDisplay(in: host.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: folder).appendingPathComponent("\(name)-\(suffix).png"))
            print(name)
        }
    }

    /// As on a Mac in Arabic: the system turns the windows there, not FlingPort.
    private static var way: LayoutDirection { Lang.current == "ar" ? .rightToLeft : .leftToRight }
    /// The TV's answers, instead of the demo TV's (AppsColumn.facts).
    static var profile: TVProfile?
    private static func answers(_ a: TVAnswer, _ but: [TVOperation: TVAnswer] = [:]) -> TVProfile {
        var p = TVProfile()
        for o in TVOperation.allCases { p.answers[o] = but[o] ?? a }
        return p
    }
    private static let full = answers(.yes)
    static let quiet = CastStatus(title: nil, elapsed: nil, duration: nil, volume: 40, muted: false)
    static let page = TabRef(url: "https://www.youtube.com/watch?v=demo", title: "Big Buck Bunny - YouTube", browser: .chrome)
    static let film = CastStatus(title: "Big Buck Bunny", elapsed: 116, duration: 596, volume: 40, muted: false, state: .playing)
    private static var seen: ADBNowPlaying {
        ADBNowPlaying(state: .playing, title: "Big Buck Bunny", artist: "Blender Foundation", package: "com.google.android.youtube.tv",
                      elapsed: 116, duration: 596)
    }

    private static func scenes(_ state: AppState) -> [(String, () -> Void)] {
        let center = WidgetCenter.shared
        func noTV(_ p: TVFindPhase) { state.selectedDevice = nil; state.devices = []; state.applyTVRemote(paired: false, isOn: nil, currentApp: nil); state.shot(online: nil, search: p) }
        func unpaired(_ p: TVPairing) { state.applyTVRemote(paired: false, isOn: nil, currentApp: nil); state.shot(online: true, pairing: p) }
        return [
            ("idle", {}),
            ("no-page", { state.apply(tab: nil, status: quiet) }),
            ("plays", { ADBGlue.shared.shot(seen, .connected(port: 5555)) }),
            ("cast", { state.apply(tab: page, status: film) }),
            ("cast-and-plays", { state.apply(tab: page, status: film); ADBGlue.shared.shot(seen, .connected(port: 5555)) }),
            ("no-tv", { noTV(.empty) }),
            ("searching", { noTV(.searching) }),
            ("choose", { state.selectedDevice = nil; state.applyTVRemote(paired: false, isOn: nil, currentApp: nil); state.shot(online: nil, search: .done) }),
            ("pair", { unpaired(.idle) }),
            ("pair-code", { unpaired(.waitingForPIN) }),
            ("pair-failed", { unpaired(.failed(TVConnectionText.timeout)) }),
            ("away", { state.shot(online: false, silence: .off) }),
            ("away-stale", { state.apply(tab: page, status: film); state.shot(online: false, silence: .off) }),
            ("pair-contact", { unpaired(.starting) }),
            ("away-network", { state.shot(online: false, silence: .notAllowed); profile = answers(.down) }),
            ("actions-emptied", { AppsActionStore.shared.set = AppsActions(chosen: []) }),
            ("actions-none", { profile = answers(.no) }),
            ("actions-adb", { profile = answers(.no, [.adb: .ask]) }),
            ("actions-down", { profile = answers(.yes, [.cast: .down]) }),
            ("not-video", { state.apply(tab: TabRef(url: "https://example.com/", title: "News of the day", browser: .chrome), status: quiet) }),
            ("cards-off", { for w in center.widgets { center.setEnabled(w.id, false) } }),
            ("cards-none", { for w in center.widgets { center.remove(w.id) } }),
        ]
    }

    /// Both windows side by side, the second as high as FlingPanel would make it.
    static func save(_ state: AppState, _ name: String, _ folder: String, _ suffix: String) {
        SideWindowWant.shared.contentHeight = 0
        var h: CGFloat = 0
        func pair(_ side: CGFloat) -> some View {
            HStack(alignment: .top, spacing: PanelGeometry.gap) {
                PanelView(state: state, probesPermissions: false).fixedSize(horizontal: true, vertical: true)
                    .background(GeometryReader { g in Color.clear.onAppear { h = g.size.height } })
                PanelView(state: state, side: true).frame(height: side)
            }
        }
        WidgetCenter.shared.setVisible(true)
        ShotHarness.hosted(pair(700).environment(\.layoutDirection, way).look()) { _ in ShotLive.settle(2.5); WidgetCenter.shared.stateChanged(); ShotLive.settle(0.6) }
        let side = min(max(h, SideWindowWant.shared.contentHeight), 860)
        let wanted = SideWindowWant.shared.wanted
        ShotHarness.hosted(pair(side).environment(\.layoutDirection, way).look().background(Look.shared.window)) { host in
            ShotLive.settle(0.8)
            guard let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { return }
            host.cacheDisplay(in: host.bounds, to: rep)
            let image = NSImage(size: host.bounds.size)
            image.addRepresentation(rep)
            image.lockFocus()
            // a page isn't in the window's own drawing: its picture goes in its place
            for w in webs(host) where !w.isHidden && w.visibleRect.height > 1 {
                var shot: NSImage?, done = false
                var why = ""
                w.takeSnapshot(with: nil) { i, e in shot = i; why = e.map { "\($0)" } ?? ""; done = true }
                let end = Date(timeIntervalSinceNow: 4)
                while !done, Date() < end { ShotLive.settle(0.02) }
                if shot == nil { print("  no picture of a page: \(done ? why : "no answer")") }
                // by the layers: SwiftUI places its views with them, their frames all start at zero
                guard let l = w.layer, let top = host.layer, let box = w.superview?.layer else { print("  a page without a layer"); continue }
                let r = l.convert(l.bounds, to: top), clip = box.convert(box.bounds, to: top)
                func up(_ r: NSRect) -> NSRect { host.isFlipped ? NSRect(x: r.minX, y: host.bounds.height - r.maxY, width: r.width, height: r.height) : r }
                NSGraphicsContext.saveGraphicsState()
                NSBezierPath(rect: up(clip)).setClip()
                shot?.draw(in: up(r))
                NSGraphicsContext.restoreGraphicsState()
            }
            image.unlockFocus()
            guard let tiff = image.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) else { return }
            try? png.write(to: URL(fileURLWithPath: folder).appendingPathComponent("\(name)-\(suffix).png"))
            print("\(name): second window \(wanted ? "shown" : "NOT SHOWN"), \(Int(side)) high")
        }
    }

    private static func webs(_ v: NSView) -> [WKWebView] { (v as? WKWebView).map { [$0] } ?? v.subviews.flatMap(webs) }
}
#endif
