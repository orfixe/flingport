// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port, development only: `FLING_SHOT_LIVE=1 Fling --shots <folder>` opens the real windows on
/// screen for a moment and photographs each one by its window number (`screencapture -l`: only
/// that window, nothing else from the desktop). For what an off-screen drawing can't show: a
/// window's title bar, an open menu, a system dialog in the app's theme and language.
@MainActor
enum ShotLive {
    private static var folder = ""
    private static var suffix = ""

    static func run(into folder: String, suffix: String, state: AppState) {
        self.folder = folder
        self.suffix = suffix
        NSApp.setActivationPolicy(.accessory)
        NSApp.activate(ignoringOtherApps: true)
        let only = ProcessInfo.processInfo.environment["FLING_SHOT_LIVE"] ?? "1"
        func wanted(_ part: String) -> Bool { only == "1" || only.split(separator: ",").contains(Substring(part)) }

        for code in Lang.all {
            print(String(format: "coverage %@ %.1f%% %@", code, (Lang.coverage[code] ?? 0) * 100,
                         Lang.isPartial(code) ? "partial" : "whole"))
        }
        // FLING_SHOT_MISSING=1: the phrases each language has no words for, one file a language
        if ProcessInfo.processInfo.environment["FLING_SHOT_MISSING"] != nil {
            for code in Lang.all where code != "en" {
                let lines = Lang.missing(code)
                try? lines.joined(separator: "\n").write(toFile: "\(folder)/missing-\(code).txt", atomically: true, encoding: .utf8)
                print("missing \(code): \(lines.count)")
            }
        }
        if wanted("settings") {
            for page in SettingsView.Page.allCases where page != .keys {
                let w = SettingsWindow.make(page: page)
                shoot(w, "live-settings-\(page.rawValue)")
                // General at the window's smallest size: the language row's own words must not be cut
                if page == .general {
                    let was = w.frame
                    w.setContentSize(w.contentMinSize)
                    settle(0.5)
                    capture(CGWindowID(w.windowNumber), "live-settings-general-narrow")
                    w.setFrame(was, display: true)
                    settle(0.3)
                }
                // General: the language list, open
                if page == .general, let popup = find(NSPopUpButton.self, in: w.contentView) {
                    makeRoom(w, for: popup)
                    shootMenu("live-language-list", popup.menu) { popup.performClick(nil) }
                }
                // About once more, asking GitHub for real as the button does, with the line it ends on
                if page == .about {
                    w.close()
                    ShotHarness.checksUpdatesAtOnce = true
                    let asked = SettingsWindow.make(page: .about)
                    asked.appearance = NSApp.appearance
                    asked.makeKeyAndOrderFront(nil)
                    settle(7)
                    capture(CGWindowID(asked.windowNumber), "live-about-checked")
                    asked.close()
                    ShotHarness.checksUpdatesAtOnce = false
                }
                w.close()
            }
        }
        if wanted("dialogs") { dialogs() }
        #if DEBUG
        if only == "hands" { ShotBoard.hands() }
        if only == "cards" { ShotCards.run(into: folder, suffix: suffix) }
        if only == "covered" { ShotCards.covered(state) }
        if only == "groups" { ShotCards.groups(state) }
        if only == "fields" { ShotFields.run(state) }
        if wanted("board") { ShotBoard.run() }
        if only == "editor" {                      // the settings of the cards with a temperature
            for m in ["MMM-FlingPortClimate", AgentWidgetProvider.module] {
                guard let dir = WidgetGlue.samples.first(where: { $0.lastPathComponent == m }), let p = try? WidgetPackage.read(folder: dir) else { continue }
                WidgetCenter.shared.install(p, hosts: [])
                guard let one = WidgetCenter.shared.widgets.first(where: { $0.id == m }) else { continue }
                let w = NSWindow(contentViewController: NSHostingController(rootView: WidgetEditor(widget: one) {}))
                shoot(w, "live-editor-\(m)")
                w.close()
            }
        }
        if only == "livehelp" { liveHelp(state) }
        // the TV's details: opened while the TV is being asked, then with its answer (the window grows)
        if wanted("tvinfo") {
            for (name, model) in TVInfoModel.demos(tv: "Demo TV") where name != "asking" {
                let answer = model.phase
                model.phase = .asking
                let w = TVInfoWindow.open(model)
                settle(0.4)
                if name == "whole" { capture(CGWindowID(w.windowNumber), "live-tv-info-asking") }
                model.phase = answer
                settle(0.6)
                capture(CGWindowID(w.windowNumber), "live-tv-info-\(name)")
                print("tv-info \(name): window \(w.frame.size), content \(w.contentView?.fittingSize ?? .zero)")
            }
            TVInfoWindow.close()
        }
        #endif
        // the first run's welcome in the panel, its language list open
        if wanted("firstrun") {
            FirstRunCenter.shared.step = .welcome
            let host = NSHostingController(rootView: PanelView(state: state, probesPermissions: false).fixedSize())
            let w = NSWindow(contentViewController: host)
            w.styleMask = [.titled]
            w.title = "FlingPort"
            if let screen = NSScreen.main?.visibleFrame { w.setFrameOrigin(NSPoint(x: screen.midX - 200, y: screen.minY + 20)) }
            shoot(w, "live-firstrun")
            if let popup = find(NSPopUpButton.self, in: w.contentView) {
                makeRoom(w, for: popup)
                shootMenu("live-firstrun-language-list", popup.menu) { popup.performClick(nil) }
            } else {
                print("live-firstrun-language-list: no popup found")
            }
            w.close()
            FirstRunCenter.shared.step = nil
        }
        print("language: saved \(Lang.saved ?? "nil (as the system)"), the Mac's \(Lang.systemLanguages()), runs in \(Lang.current)")
        // the menu-bar icon's right-click menu, whole
        if wanted("menu") {
            let menu = ContextMenuBuilder(state: state).build()
            shootMenu("live-context-menu", menu) {
                menu.popUp(positioning: nil, at: NSPoint(x: 200, y: (NSScreen.main?.visibleFrame.maxY ?? 800) - 40), in: nil)
            }
            print("context menu: " + menu.items.map { $0.isSeparatorItem ? "—" : $0.title }.joined(separator: " | "))
        }
        exit(0)
    }

    /// What macOS draws itself: an alert with the system's own button, one with ours, the file
    /// windows. Their buttons have to be in the app's language and their background in its theme.
    private static func dialogs() {
        let plain = NSAlert()
        plain.alertStyle = .warning
        plain.messageText = tr("FlingPort stopped a program")
        plain.informativeText = String(format: tr("%@ kept more than 30%% of the processor busy for 90 seconds."), "catt")
        shootAlert(plain, "live-alert-system-button")

        let ours = NSAlert()
        ours.messageText = tr("These TVs already have other keys here:")
        ours.informativeText = "Mi TV Stick 4K"
        ours.addButton(withTitle: tr("Keep mine"))
        ours.addButton(withTitle: tr("Replace"))
        ours.addButton(withTitle: tr("Cancel"))
        shootAlert(ours, "live-alert-own-buttons")

        // an empty folder: nothing of this Mac's files gets into the picture
        let empty = URL(fileURLWithPath: folder).appendingPathComponent("empty")
        try? FileManager.default.createDirectory(at: empty, withIntermediateDirectories: true)
        let open = NSOpenPanel()
        open.directoryURL = empty
        shoot(open, "live-open-panel")
        open.close()
        let save = NSSavePanel()
        save.directoryURL = empty
        save.nameFieldStringValue = "FlingPort.\(KeyFile.fileExtension)"
        shoot(save, "live-save-panel")
        save.close()
    }

    /// The alert as the app shows it (runModal), photographed and dismissed.
    private static func shootAlert(_ alert: NSAlert, _ name: String) {
        let known = Set(windowNumbers())
        let timer = Timer(timeInterval: 1.5, repeats: false) { _ in
            MainActor.assumeIsolated {
                // macOS may draw the alert in a window of its own, not in alert.window: every new one
                let new = windowNumbers().filter { !known.contains($0) }
                for (i, id) in new.enumerated() { capture(id, i == 0 ? name : "\(name)-\(i)") }
                NSApp.abortModal()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        alert.runModal()
        alert.window.orderOut(nil)
    }

    /// A list opens with the chosen line over its button. Puts the window where the lines above
    /// the chosen one and those below it both have room, so that the picture has the whole list
    /// (when the screen is high enough for it: a list longer than the screen scrolls, as in the app).
    private static func makeRoom(_ w: NSWindow, for popup: NSPopUpButton) {
        guard let screen = NSScreen.main?.visibleFrame else { return }
        let row: CGFloat = 24
        let above = CGFloat(popup.indexOfSelectedItem + 1) * row + 20
        let below = CGFloat(popup.numberOfItems - popup.indexOfSelectedItem) * row + 20
        let inWindow = w.frame.height - popup.convert(popup.bounds, to: nil).midY   // the button, from the window's top
        // the button's distance from the top of the screen: enough for the lines above, not more than leaves room below
        let wanted = max(above, min(screen.height - below, max(above, inWindow)))
        w.setFrameTopLeftPoint(NSPoint(x: w.frame.minX, y: screen.maxY - (wanted - inWindow)))
        settle(0.3)
    }

    /// The window on screen, as <name>-<suffix>.png.
    static func shoot(_ w: NSWindow, _ name: String) {
        w.appearance = NSApp.appearance
        w.makeKeyAndOrderFront(nil)
        settle(1.0)
        capture(CGWindowID(w.windowNumber), name)
    }

    /// Opens `menu` with `open` (it returns when the menu closes), photographs it and closes it.
    static func shootMenu(_ name: String, _ menu: NSMenu?, open: () -> Void) {
        let known = Set(windowNumbers())
        nonisolated(unsafe) let menu = menu   // the timer fires on the main run loop, where the menu lives
        let timer = Timer(timeInterval: 0.9, repeats: false) { _ in
            MainActor.assumeIsolated {
                for id in windowNumbers() where !known.contains(id) { capture(id, name) }
                menu?.cancelTracking()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        open()
    }

    #if DEBUG
    /// LIVE's first card in its real window: each way out, once each, and what comes after it.
    private static func liveHelp(_ state: AppState) {
        UserDefaults.standard.removeObject(forKey: LiveHelp.seenKey)
        Live.toggle(.screen, state)
        settle(0.8)
        guard let w = LiveHelp.window else { print("livehelp: NO WINDOW"); return }
        capture(CGWindowID(w.windowNumber), "live-help-window")
        print("livehelp: first LIVE shows it: visible \(w.isVisible), key \(w.isKeyWindow), LIVE waits \(!Live.screen.busy && Live.screen.running == nil)")
        let other = SettingsWindow.make(page: .general)      // what a window of ours gets here, for comparison
        other.makeKeyAndOrderFront(nil)
        settle(0.5)
        print("livehelp: app active \(NSApp.isActive), settings key \(other.isKeyWindow), front \(NSWorkspace.shared.frontmostApplication?.localizedName ?? "?")")
        other.close()
        w.makeKeyAndOrderFront(nil)
        settle(0.3)
        state.selectedDevice = nil                  // so that LIVE, going on, says "no TV" and asks nobody
        func key(_ code: UInt16, _ chars: String) {
            for type in [NSEvent.EventType.keyDown, .keyUp] {
                if let e = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                            windowNumber: LiveHelp.window?.windowNumber ?? 0, context: nil, characters: chars,
                                            charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code) { NSApp.sendEvent(e) }
            }
            settle(0.5)
        }
        func click() {
            guard let w = LiveHelp.window, let size = w.contentView?.frame.size else { return }
            for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
                if let e = NSEvent.mouseEvent(with: type, location: NSPoint(x: size.width / 2, y: 34), modifierFlags: [],
                                              timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.windowNumber, context: nil,
                                              eventNumber: 0, clickCount: 1, pressure: 1) { NSApp.postEvent(e, atStart: false) }
            }
            while let e = NSApp.nextEvent(matching: .any, until: Date(timeIntervalSinceNow: 0.3), inMode: .default, dequeue: true) { NSApp.sendEvent(e) }
            settle(0.4)
        }
        state.lastError = nil
        key(36, "\r")
        print("livehelp: Enter closes \(LiveHelp.window == nil), LIVE goes on \(state.lastError != nil), kept \(!LiveHelp.isDue(Live.screen.options))")
        for (name, press) in [("Esc", { key(53, "\u{1b}") }), ("button", click)] as [(String, () -> Void)] {
            var times = 0
            LiveHelp.show { times += 1 }
            settle(0.6)
            press()
            print("livehelp: \(name) closes \(LiveHelp.window == nil), goes on \(times) time(s)")
        }
        state.lastError = nil
        LiveHelp.show()                             // "?"
        settle(0.6)
        let again = LiveHelp.window?.isVisible == true
        key(36, "\r")
        print("livehelp: again from ? \(again), closes \(LiveHelp.window == nil), LIVE left alone \(state.lastError == nil)")
    }
    #endif

    /// This process's windows that are on screen now.
    private static func windowNumbers() -> [CGWindowID] {
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
        let me = Int(getpid())
        return list.filter { ($0[kCGWindowOwnerPID as String] as? Int) == me }
            .compactMap { ($0[kCGWindowNumber as String] as? Int).map { CGWindowID($0) } }
    }

    static func capture(_ id: CGWindowID, _ name: String) {
        let path = "\(folder)/\(name)-\(suffix).png"
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        p.arguments = ["-x", "-o", "-l", String(id), path]
        try? p.run()
        p.waitUntilExit()
        print("\(path) \(p.terminationStatus == 0 ? "ok" : "FAILED")")
    }

    static func settle(_ seconds: TimeInterval) {
        RunLoop.main.run(until: Date().addingTimeInterval(seconds))
    }

    static func find<T: NSView>(_ type: T.Type, in view: NSView?) -> T? {
        guard let view else { return nil }
        if let hit = view as? T { return hit }
        for sub in view.subviews { if let hit = find(type, in: sub) { return hit } }
        return nil
    }
}
