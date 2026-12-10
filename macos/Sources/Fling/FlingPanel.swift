// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit

/// Port: the panel's own window under the menu-bar icon, instead of an NSPopover. A popover keeps
/// its arrow and grows past the screen with its content; this one is as big as its content, never
/// bigger than the screen it opens on, and stays inside that screen. It closes when another
/// window or app is clicked, or with Esc (KeyRemote). It posts NSPopover's did-show / did-close
/// notifications with itself as the object, so what listened to the popover keeps working.
@MainActor
final class FlingPanel: NSObject, NSWindowDelegate {
    var contentViewController: NSViewController? {
        didSet { install() }
    }
    var animates = true
    /// Shown and on screen: a panel macOS hid by itself doesn't count, so the next click opens it.
    var isShown: Bool { shown && window.isVisible }
    private var shown = false
    private var appSwitch: Any?
    private let window: PanelWindow
    private weak var anchor: NSView?
    private var sizeWatch: NSKeyValueObservation?
    private var outsideClicks: Any?
    /// While macOS brings Flingport forward the new window loses the keys for a moment: not a
    /// click elsewhere. Losing them this soon after opening doesn't close the panel.
    private var shownAt = Date.distantPast

    override init() {
        window = PanelWindow(contentRect: NSRect(x: 0, y: 0, width: 340, height: 400),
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
        let glass = NSVisualEffectView()
        glass.material = .popover
        glass.state = .active
        glass.blendingMode = .behindWindow
        glass.wantsLayer = true
        glass.layer?.cornerRadius = 12
        glass.layer?.masksToBounds = true
        window.contentView = glass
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
        place()
        window.alphaValue = animates ? 0 : 1
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        if animates {
            NSAnimationContext.runAnimationGroup { $0.duration = 0.12; window.animator().alphaValue = 1 }
        }
        shown = true
        shownAt = Date()
        // another app came forward (the desktop, the Dock, ⌘Tab): closes, as a transient popover
        appSwitch = NotificationCenter.default.addObserver(forName: NSApplication.didResignActiveNotification,
                                                           object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.performClose(nil) }
        }
        // a click in another app: the panel closes, as a transient popover
        outsideClicks = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in
            MainActor.assumeIsolated { self?.performClose(nil) }
        }
        NotificationCenter.default.post(name: NSPopover.didShowNotification, object: self)
    }

    func performClose(_ sender: Any?) {
        guard shown else { return }
        shown = false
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
    }

    /// Another Flingport window took the keys (Settings, a dialog): the panel goes, as a popover.
    func windowDidResignKey(_ notification: Notification) {
        guard isShown else { return }
        DispatchQueue.main.async { [weak self] in
            guard let self, self.isShown, !self.window.isKeyWindow,
                  !(NSApp.keyWindow is PanelChildWindow) else { return }
            if Date().timeIntervalSince(self.shownAt) < 0.6, NSApp.keyWindow == nil {
                self.window.makeKeyAndOrderFront(nil)          // still coming forward: take the keys back
                return
            }
            self.performClose(nil)
        }
    }

    /// The panel's window, for checks such as "is this event in the panel".
    var panelWindow: NSWindow { window }
}

/// Marker: windows that may take the keys without closing the panel (none yet).
protocol PanelChildWindow {}

private final class PanelWindow: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}
