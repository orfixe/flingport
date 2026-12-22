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

    static func run(into folder: String, suffix: String) {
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
        if wanted("settings") {
            for page in SettingsView.Page.allCases where page != .keys {
                let w = SettingsWindow.make(page: page)
                shoot(w, "live-settings-\(page.rawValue)")
                // General: the language list, open
                if page == .general, let popup = find(NSPopUpButton.self, in: w.contentView) {
                    // the list opens with the chosen language over the button: lower the window, so
                    // that the languages above it have room and the list isn't cut
                    if let screen = NSScreen.main?.visibleFrame {
                        w.setFrameOrigin(NSPoint(x: w.frame.minX, y: screen.minY - w.frame.height * 0.45))
                        settle(0.3)
                    }
                    shootMenu("live-language-list", popup.menu) { popup.performClick(nil) }
                }
                w.close()
            }
        }
        if wanted("menu"), let menu = LanguageMenu.item().submenu {
            shootMenu("live-language-menu", menu) {
                menu.popUp(positioning: nil, at: NSPoint(x: 200, y: (NSScreen.main?.visibleFrame.maxY ?? 800) - 40), in: nil)
            }
        }
        exit(0)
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
        let timer = Timer(timeInterval: 0.9, repeats: false) { _ in
            MainActor.assumeIsolated {
                for id in windowNumbers() where !known.contains(id) { capture(id, name) }
                menu?.cancelTracking()
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        open()
    }

    /// This process's windows that are on screen now.
    private static func windowNumbers() -> [CGWindowID] {
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
        let me = Int(getpid())
        return list.filter { ($0[kCGWindowOwnerPID as String] as? Int) == me }
            .compactMap { ($0[kCGWindowNumber as String] as? Int).map { CGWindowID($0) } }
    }

    private static func capture(_ id: CGWindowID, _ name: String) {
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
