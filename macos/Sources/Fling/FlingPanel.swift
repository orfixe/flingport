// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import SwiftUI
import FlingKit

/// Port: the panel's own window under the menu-bar icon, instead of an NSPopover. A popover keeps
/// its arrow and grows past the screen with its content; this one is as big as its content, never
/// bigger than the screen it opens on, and stays inside that screen. It closes when another
/// window or app is clicked, or with Esc (KeyRemote). It posts NSPopover's did-show / did-close
/// notifications with itself as the object, so what listened to the popover keeps working.
///
/// Port (as on PC): the browser tab, what plays and the widgets are in a second window beside the
/// panel (`sideContent`), on its right or, with no room there, its left; the button in the panel's
/// corner shows or hides it (WidgetColumn.hidden, remembered). It never takes the keys: they stay
/// with the TV (KeyRemote), and clicking it doesn't close the panel.
@MainActor
final class FlingPanel: NSObject, NSWindowDelegate {
    var contentViewController: NSViewController? {
        didSet { install() }
    }
    var animates = true
    /// Shown and on screen: a panel macOS hid by itself doesn't count, so the next click opens it.
    var isShown: Bool { shown && window.isVisible }
    private var shown = false
    /// The one that opened last.
    private(set) static weak var current: FlingPanel?
    private var appSwitch: Any?
    private let window: PanelWindow
    private weak var anchor: NSView?
    private var sizeWatch: NSKeyValueObservation?
    private var outsideClicks: Any?
    /// While macOS brings FlingPort forward the new window loses the keys for a moment: not a
    /// click elsewhere. Losing them this soon after opening doesn't close the panel.
    private var shownAt = Date.distantPast
    private let side: SideWindow
    private var sideWatch: AnyCancellable?
    /// Port: how many things asked the panel to stay while a window of macOS itself has the keys
    /// (`hold`). Counted: two may overlap.
    private var holds = 0
    /// The second window's content (PanelView with `side`).
    var sideContent: NSView? {
        didSet {
            guard let glass = side.contentView else { return }
            glass.subviews.forEach { $0.removeFromSuperview() }
            if let v = sideContent {
                v.translatesAutoresizingMaskIntoConstraints = true
                v.autoresizingMask = [.width, .height]
                v.frame = glass.bounds
                glass.addSubview(v)
            }
            placeSide()
        }
    }

    override init() {
        window = PanelWindow(contentRect: NSRect(x: 0, y: 0, width: PanelGeometry.aloneMinimum, height: 400),
                             styleMask: [.borderless, .fullSizeContentView], backing: .buffered, defer: true)
        side = SideWindow(contentRect: NSRect(x: 0, y: 0, width: PanelGeometry.sideMinimum, height: 400),
                          styleMask: [.borderless, .fullSizeContentView], backing: .buffered, defer: true)
        super.init()
        window.isReleasedWhenClosed = false
        window.level = .statusBar
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = true
        window.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
        window.delegate = self
        window.hidesOnDeactivate = false        // it closes itself (performClose), keeping its state right
        window.contentView = Self.glass()
        side.isReleasedWhenClosed = false
        side.level = .statusBar
        side.isOpaque = false
        side.backgroundColor = .clear
        side.hasShadow = true
        side.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
        side.hidesOnDeactivate = false
        side.contentView = Self.glass()
        side.delegate = self                    // Settings taking the keys from it closes the panel too
        let want = SideWindowWant.shared
        sideWatch = want.$wanted.removeDuplicates().map { _ in () }
            .merge(with: want.$contentHeight.removeDuplicates().map { _ in () }).sink { [weak self] _ in
            DispatchQueue.main.async { self?.placeSide() }      // after the panel's own new size
        }
    }

    /// The windows' frosted background with the panel's rounded corners.
    static func glass() -> NSVisualEffectView {
        let glass = NSVisualEffectView()
        glass.material = .popover
        glass.state = .active
        glass.blendingMode = .behindWindow
        glass.wantsLayer = true
        glass.layer?.cornerRadius = PanelGeometry.cornerRadius
        glass.layer?.cornerCurve = .continuous
        glass.layer?.masksToBounds = true
        return glass
    }

    /// The panel's content view, as a popover's.
    var contentView: NSView? { contentViewController?.view }

    private func install() {
        guard let vc = contentViewController, let glass = window.contentView else { return }
        glass.subviews.forEach { $0.removeFromSuperview() }
        vc.view.translatesAutoresizingMaskIntoConstraints = true
        vc.view.autoresizingMask = [.width, .height]
        vc.view.frame = glass.bounds
        glass.addSubview(vc.view)
        sizeWatch = vc.observe(\.preferredContentSize, options: [.new]) { [weak self] _, _ in
            MainActor.assumeIsolated { self?.place() }
        }
    }

    /// The popover's call: under `view` (the status-bar button).
    func show(relativeTo rect: NSRect, of view: NSView, preferredEdge: NSRectEdge) {
        // shown before but hidden by macOS: the old watchers go before new ones come
        if let m = outsideClicks { NSEvent.removeMonitor(m); outsideClicks = nil }
        if let o = appSwitch { NotificationCenter.default.removeObserver(o); appSwitch = nil }
        anchor = view
        Self.current = self
        WidgetGlue.beforeShow()                       // the cards as they are now, before anybody sees them
        place()
        window.alphaValue = animates ? 0 : 1
        side.alphaValue = window.alphaValue
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        shown = true
        shownAt = Date()
        placeSide()                                   // the second window fades in with the panel
        if animates {
            NSAnimationContext.runAnimationGroup {
                $0.duration = 0.12
                window.animator().alphaValue = 1
                side.animator().alphaValue = 1
            }
        }
        // another app came forward (the desktop, the Dock, ⌘Tab): closes, as a transient popover
        appSwitch = NotificationCenter.default.addObserver(forName: NSApplication.didResignActiveNotification,
                                                           object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { if self?.holds == 0 { self?.close(because: "another app came forward") } }
        }
        // a click in another app: the panel closes, as a transient popover
        outsideClicks = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            MainActor.assumeIsolated {
                // a click on the panel itself or its windows is never "outside", whoever macOS gave it to
                guard let self, self.holds == 0, !self.covers(NSEvent.mouseLocation) else { return }
                self.close(because: "a click outside")
            }
        }
        NotificationCenter.default.post(name: NSPopover.didShowNotification, object: self)
    }

    /// Port: macOS asks for the Mac's password in a window of its own (Wi-Fi for guests reads a
    /// network's password): that window takes the keys and is clicked, which closed the panel —
    /// and the widget's answer, the QR code, then came to a panel that was shut, or was lost when
    /// the page was freed two minutes later. While held the panel stays open, under that window
    /// (not above it, as a status-bar window would be); let go, it takes the keys back.
    func hold(_ on: Bool) {
        holds = max(0, holds + (on ? 1 : -1))
        let level: NSWindow.Level = holds > 0 ? .normal : .statusBar
        window.level = level
        side.level = level
        guard holds == 0, isShown else { return }
        shownAt = Date()                               // coming forward again: see windowDidResignKey
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    /// The panel, the window beside it and the TV list over it.
    private func covers(_ p: NSPoint) -> Bool {
        ([window] + (window.childWindows ?? [])).contains { $0.isVisible && $0.frame.contains(p) }
    }

    /// Closed by the press on the menu-bar icon that is still under way: macOS shows the icon in a program
    /// of its own, so that press is also "a click outside". Its release must not open the panel again.
    var closedByThisClick: Bool { Date().timeIntervalSince(closedByClickAt) < 0.5 }
    private var closedByClickAt = Date.distantPast

    private func close(because why: String) {
        guard shown else { return }
        ATVLog.shared.log("panel", "closed: \(why)")
        if let anchor, let bar = anchor.window,
           bar.convertToScreen(anchor.convert(anchor.bounds, to: nil)).insetBy(dx: -4, dy: -6).contains(NSEvent.mouseLocation) {
            closedByClickAt = Date()
        }
        performClose(nil)
    }

    func performClose(_ sender: Any?) {
        guard shown else { return }
        shown = false
        placeSide()
        if let m = outsideClicks { NSEvent.removeMonitor(m); outsideClicks = nil }
        if let o = appSwitch { NotificationCenter.default.removeObserver(o); appSwitch = nil }
        window.orderOut(nil)
        NotificationCenter.default.post(name: NSPopover.didCloseNotification, object: self)
    }

    /// The content's size, at most the screen's; the top under the menu bar, centred on the icon
    /// and moved in so that it stays on the screen.
    private func place() {
        guard let anchor, let bar = anchor.window else { return }
        let screen = bar.screen ?? NSScreen.main
        guard let area = screen?.visibleFrame else { return }
        let want = contentViewController?.preferredContentSize ?? .zero
        let size = NSSize(width: min(max(want.width, 200), area.width - 16),
                          height: min(max(want.height, 120), area.height - 12))
        let icon = bar.convertToScreen(anchor.convert(anchor.bounds, to: nil))
        // open already: the left edge stays (the remote's page doesn't move when the widget
        // column comes or goes); else centred on the icon
        var x = shown ? window.frame.minX : icon.midX - size.width / 2
        x = min(max(x, area.minX + 8), area.maxX - size.width - 8)
        let top = min(icon.minY - 4, area.maxY)
        window.setFrame(NSRect(x: x, y: top - size.height, width: size.width, height: size.height),
                        display: shown)
        placeSide()
    }

    /// Port: the Touch Bar's items while the panel has the keys (PanelTouchBar.swift).
    func setTouchBar(_ bar: NSTouchBar) { window.touchBar = bar }

    /// ⌘`: the keys go to the second window, and back.
    func switchWindows() -> Bool {
        guard isShown, side.isVisible else { return false }
        if side.isKeyWindow { side.toPanel(); return true }
        side.walking = true
        side.makeKey()
        side.selectNextKeyView(nil)
        return true
    }

    /// The second window beside the panel while both are wanted, else away.
    private func placeSide() {
        let want = shown && SideWindowWant.shared.wanted && sideContent != nil
        guard want, let area = (window.screen ?? NSScreen.main)?.visibleFrame else {
            if let parent = side.parent { parent.removeChildWindow(side) }
            side.orderOut(nil)
            return
        }
        side.setFrame(PanelGeometry.sideFrame(panel: window.frame, screen: area,
                                              content: SideWindowWant.shared.contentHeight,
                                              width: PanelGeometry.sideWidth(keys: PanelLayoutStore.shared.layout.keys)),
                     display: true)
        if side.parent == nil {
            if !side.isVisible { side.alphaValue = window.alphaValue }   // shown later: as the panel is
            window.addChildWindow(side, ordered: .above)       // moves and hides with the panel
        }
        // each time it would come over the TV list
        if !side.isVisible { side.orderFront(nil) }
    }

    /// A question of the panel's own (adding a mini app) over it; the panel stays open.
    func ask<V: View>(_ view: (@escaping () -> Void) -> V) {
        guard isShown else { return }
        PanelDialog.open?.dismiss()
        let d = PanelDialog()
        d.show(AnyView(view { [weak d] in d?.dismiss() }.look()), over: window)
    }

    /// Another FlingPort window took the keys (Settings, a dialog): the panel goes, as a popover.
    func windowDidResignKey(_ notification: Notification) {
        guard isShown, holds == 0 else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self, self.isShown, self.holds == 0, !self.window.isKeyWindow, !self.side.isKeyWindow,
                  !(NSApp.keyWindow is PanelChildWindow),
                  // the TV list is open: it decides itself (TVPickerWindow.windowDidResignKey)
                  !(self.window.childWindows ?? []).contains(where: { $0 is PanelChildWindow && $0.isVisible }) else { return }
            if Date().timeIntervalSince(self.shownAt) < 0.6, NSApp.keyWindow == nil {
                self.window.makeKeyAndOrderFront(nil)          // still coming forward: take the keys back
                return
            }
            self.close(because: "another window took the keys")
        }
    }
}

/// Marker: windows that may take the keys without closing the panel (TVPickerWindow).
protocol PanelChildWindow {}

/// Port: a dialog over the panel (FlingPanel.ask). It goes with the panel, and gives the keys back.
private final class PanelDialog: NSPanel, PanelChildWindow {
    static var open: PanelDialog?
    private var closed: NSObjectProtocol?

    init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 420, height: 200), styleMask: [.borderless, .fullSizeContentView],
                   backing: .buffered, defer: true)
        isReleasedWhenClosed = false
        isOpaque = false
        backgroundColor = .clear
        hasShadow = true
        hidesOnDeactivate = false
        collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
    }

    override var canBecomeKey: Bool { true }

    func show(_ view: AnyView, over panel: NSWindow) {
        let glass = FlingPanel.glass(), host = NSHostingView(rootView: view)
        level = panel.level
        let size = host.fittingSize, area = (panel.screen ?? NSScreen.main)?.visibleFrame ?? panel.frame
        contentView = glass
        host.frame = NSRect(origin: .zero, size: size)
        host.autoresizingMask = [.width, .height]
        glass.addSubview(host)
        let x = min(max(panel.frame.midX - size.width / 2, area.minX + 8), area.maxX - size.width - 8)
        setFrame(NSRect(x: x, y: max(area.minY + 8, panel.frame.maxY - 60 - size.height), width: size.width, height: size.height), display: false)
        Self.open = self
        panel.addChildWindow(self, ordered: .above)
        makeKeyAndOrderFront(nil)
        closed = NotificationCenter.default.addObserver(forName: NSPopover.didCloseNotification, object: nil, queue: .main) { [weak self] n in
            MainActor.assumeIsolated { if n.object is FlingPanel { self?.dismiss() } }
        }
    }

    func dismiss() {
        guard Self.open === self else { return }
        Self.open = nil
        if let closed { NotificationCenter.default.removeObserver(closed) }
        let panel = parent
        panel?.removeChildWindow(self)
        orderOut(nil)
        if panel?.isVisible == true { panel?.makeKey() }
    }

    override func cancelOperation(_ sender: Any?) { dismiss() }
}

/// Port: whether the panel wants its second window now (PanelView sets it: the button in its corner,
/// and something to show there).
@MainActor
final class SideWindowWant: ObservableObject {
    static let shared = SideWindowWant()
    @Published var wanted = false
    /// The second window's content as high as it would be (AppsColumn).
    @Published var contentHeight: CGFloat = 0
}

/// A menu over the panel takes no keys away, but must not see them moved under it.
@MainActor
enum PanelTracking {
    static var menuIsOpen: Bool { RunLoop.main.currentMode == .eventTracking }
}

/// The second window. The keys stay with the panel, except while a text field of this window is typed in (a search, a
/// number of minutes: those letters went to the TV as keys of the remote) or the person walks here with ⌘`; then they go back.
/// It gets mouse-moved events without the keys (hover in its cards; checked only offscreen so far).
private final class SideWindow: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
    /// Walked into from the keyboard: it keeps the keys until Esc or ⌘`.
    var walking = false
    override func becomeKey() {
        super.becomeKey()
        DispatchQueue.main.async { [weak self] in self?.giveBack() }        // a click on a mere button
    }
    override func makeFirstResponder(_ r: NSResponder?) -> Bool {
        let done = super.makeFirstResponder(r)
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            // a field that takes the caret by itself ("Find an app") takes the keys too, else they would go to the TV
            if self.firstResponder is NSText, !self.isKeyWindow, self.isVisible, self.parent?.isKeyWindow == true { self.makeKey() } else { self.giveBack() }
        }
        return done
    }
    private func giveBack() {
        guard isKeyWindow, !walking, !(firstResponder is NSText), !PanelTracking.menuIsOpen else { return }
        toPanel()
    }
    func toPanel() {
        walking = false
        parent?.makeKey()
    }
    override func cancelOperation(_ sender: Any?) { toPanel() }
    override init(contentRect: NSRect, styleMask style: NSWindow.StyleMask,
                  backing: NSWindow.BackingStoreType, defer flag: Bool) {
        super.init(contentRect: contentRect, styleMask: style, backing: backing, defer: flag)
        acceptsMouseMovedEvents = true
        becomesKeyOnlyIfNeeded = true
    }
}

private final class PanelWindow: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}
