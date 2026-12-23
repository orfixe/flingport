// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import SwiftUI
import FlingKit

#if DEBUG

/// Port, development only, not in a release build: `FLING_SHOT_LIVE=board` tries Settings → Panel layout with mouse and
/// key events given to its own window: drag, take off, put back, the keys, the default, and what is stored.
@MainActor
enum ShotBoard {
    private static var window: NSWindow!
    private static var bad = 0

    /// Takes clicks and keys as the window in front does, whatever the person at the Mac works in.
    private final class KeyWindow: NSWindow {
        override var isKeyWindow: Bool { true }
        override var isMainWindow: Bool { true }
        override var canBecomeKey: Bool { true }
        override func constrainFrameRect(_ r: NSRect, to screen: NSScreen?) -> NSRect { r }
    }

    /// Through this app's own queue, as AppKit's gestures want it; only events for this window are ever made.
    private static func give(_ e: NSEvent) {
        NSApp.postEvent(e, atStart: false)
        while let next = NSApp.nextEvent(matching: .any, until: Date(timeIntervalSinceNow: 0.02), inMode: .default, dequeue: true) { NSApp.sendEvent(next) }
    }

    /// Inside the app's own event loop: gestures and focus are dead without it.
    static func run() {
        Timer.scheduledTimer(withTimeInterval: 0.2, repeats: false) { _ in
            MainActor.assumeIsolated { steps() }
            NSApp.stop(nil)
            NSApp.postEvent(NSEvent.otherEvent(with: .applicationDefined, location: .zero, modifierFlags: [], timestamp: 0,
                                               windowNumber: 0, context: nil, subtype: 0, data1: 0, data2: 0)!, atStart: true)
        }
        NSApp.run()
    }

    /// `FLING_SHOT_LIVE=hands`: the page stays open for a real mouse, `FLING_SHOT_FOR` seconds; what is stored is printed on
    /// each change.
    static func hands() {
        NSApp.setActivationPolicy(.regular)
        PanelLayoutStore.shared.layout = .standard
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 820), styleMask: [.titled, .resizable], backing: .buffered, defer: false)
        w.title = "FlingPort test"
        w.contentView = NSHostingView(rootView: ScrollView { SettingsView.content(.layout) }.look())
        w.center()
        w.makeKeyAndOrderFront(nil)
        let end = Date(timeIntervalSinceNow: Double(ProcessInfo.processInfo.environment["FLING_SHOT_FOR"] ?? "") ?? 600)
        var last = ""
        Timer.scheduledTimer(withTimeInterval: 0.3, repeats: true) { _ in
            MainActor.assumeIsolated {
                let now = "\(PanelLayoutStore.shared.layout.board)"
                if now != last { last = now; print("hands: \(now)"); fflush(stdout) }
                if Date() > end { exit(0) }
            }
        }
        NSApp.run()
    }

    private static func steps() {
        let store = PanelLayoutStore.shared
        store.layout = .standard
        window = KeyWindow(contentRect: NSRect(x: 40, y: -1500, width: 520, height: 2300), styleMask: [.titled], backing: .buffered, defer: false)
        window.contentView = NSHostingView(rootView: SettingsView.content(.layout).look())
        // the blocks on the screen, the page's end below it
        let top = NSScreen.main!.visibleFrame.maxY
        window.setFrameTopLeftPoint(NSPoint(x: 40, y: top + 300))
        window.level = .floating
        window.makeKeyAndOrderFront(nil)
        ShotLive.settle(1)
        let first = PanelLayout.standard.board
        check("the page is found", first.allSatisfy { frame($0) != nil }, first.map { frame($0).map { "\($0)" } ?? "-" }.joined(separator: " "))

        ShotLive.capture(CGWindowID(window.windowNumber), "live-board")
        // macOS draws nothing in a window that is covered, and gestures don't reach it: no result is not a wrong one
        guard window.occlusionState.contains(.visible) else { print("board: NOT CHECKED, another window covers it"); window.orderOut(nil); return }
        let volume = "volume", apps = "apps"
        drag(volume, over: apps)
        check("a block dragged up", index(volume) < index(apps))
        check("it is stored", PanelLayout.load() == store.layout)
        let was = store.layout
        drag(volume, by: 2)
        check("a shaking hand changes nothing", store.layout == was)

        click(volume)
        press(125, "\u{F701}")
        check("↓ moves it", index(volume) == was.board.firstIndex(of: volume)! + 1)
        press(125, "\u{F701}")
        check("↓ again: the focus went along", index(volume) == was.board.firstIndex(of: volume)! + 2)
        press(126, "\u{F700}")
        check("↑ moves it back", index(volume) == was.board.firstIndex(of: volume)! + 1)
        press(51, "\u{7F}")
        check("⌫ takes it off", store.layout.tray.contains(volume))
        press(51, "\u{7F}")
        check("⌫ again: the next one", store.layout.tray.count == 2, "\(store.layout.tray)")

        minus("keyboard")
        check("its minus takes it off", store.layout.tray.contains("keyboard"))
        click("add " + volume)
        check("put back from Add", store.layout.board.contains(volume))
        check("the others wait", !store.layout.tray.isEmpty && PanelLayout.load() == store.layout)
        click("default")
        check("Default", store.layout.same(as: .standard) && PanelLayout.load().same(as: .standard))
        print("board: \(bad) wrong")
        window.orderOut(nil)
    }

    private static func check(_ what: String, _ ok: Bool, _ more: String = "") {
        if !ok { bad += 1 }
        print("board: \(ok ? "ok   " : "WRONG") \(what)\(ok ? "" : " — \(PanelLayoutStore.shared.layout.board) \(more)")")
    }
    private static func index(_ id: String) -> Int { PanelLayoutStore.shared.layout.board.firstIndex(of: id) ?? -1 }

    /// Where the page has what `shotSpot` marks, from the window's bottom.
    static var spots: [String: CGRect] = [:]
    private static func frame(_ spot: String) -> NSRect? {
        guard let f = spots[spot], f.height > 0 else { return nil }
        return NSRect(x: f.minX, y: window.frame.height - f.maxY, width: f.width, height: f.height)
    }

    private static func mouse(_ type: NSEvent.EventType, _ at: NSPoint) {
        guard let e = NSEvent.mouseEvent(with: type, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                         windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) else { return }
        give(e)
        ShotLive.settle(0.03)
    }

    private static func click(_ label: String) {
        guard let f = frame(label) else { check("“\(label)” is found", false); return }
        // a block's middle: not its minus
        press(at: NSPoint(x: f.midX, y: f.midY))
    }
    private static func minus(_ id: String) {
        guard let f = frame(id) else { check("\(id) is found", false); return }
        press(at: NSPoint(x: f.maxX - 20, y: f.midY))
    }
    private static func press(at p: NSPoint) {
        mouse(.leftMouseDown, p); mouse(.leftMouseUp, p)
        ShotLive.settle(0.35)
    }
    private static func press(_ code: UInt16, _ chars: String) {
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            guard let e = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                           windowNumber: window.windowNumber, context: nil, characters: chars, charactersIgnoringModifiers: chars,
                                           isARepeat: false, keyCode: code) else { return }
            give(e)
        }
        ShotLive.settle(0.35)
    }
    private static func drag(_ id: String, over other: String? = nil, by dy: CGFloat = 0) {
        guard let f = frame(id) else { check("\(id) is found", false); return }
        let from = NSPoint(x: f.minX + 14, y: f.midY)
        let to = other.flatMap { frame($0) }.map { $0.maxY - 4 } ?? from.y + dy
        mouse(.leftMouseDown, from)
        for i in 1...12 { mouse(.leftMouseDragged, NSPoint(x: from.x, y: from.y + (to - from.y) * CGFloat(i) / 12)) }
        if other != nil { ShotLive.capture(CGWindowID(window.windowNumber), "live-board-dragging") }
        mouse(.leftMouseUp, NSPoint(x: from.x, y: to))
        ShotLive.settle(0.35)
    }
}
#endif

extension View {
    /// Development: tells ShotBoard where this is. Nothing in a release build.
    @ViewBuilder func shotSpot(_ name: String) -> some View {
        #if DEBUG
        onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { ShotBoard.spots[name] = $0 }
        #else
        self
        #endif
    }
}
