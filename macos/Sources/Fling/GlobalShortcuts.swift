import AppKit
import ApplicationServices
import FlingKit

/// ⌘⇧C is the only system-wide shortcut; the others shown in the UI are menu
/// equivalents, live only while a surface is open. (Port: ⌃⌥⌘C too, GlobalHotkey.swift,
/// which needs no permission.)
///
/// macOS passes other apps' keystrokes to a global monitor only once FlingPort is
/// allowed under Privacy & Security › Accessibility (`AXIsProcessTrusted`).
/// Settings › Casting and the right-click menu offer that (`ShortcutAccess`); when it is
/// granted the monitor is installed again, so it works without a relaunch (upstream PR #17).
@MainActor
final class GlobalShortcuts {
    private let state: AppState
    private var monitor: Any?
    private var trusted = AXIsProcessTrusted()
    private var activationObserver: NSObjectProtocol?

    init(state: AppState) {
        self.state = state
        _ = ShortcutAccess.lost                          // port: remembered for the next update
        install()
        // Coming back from System Settings is an app switch: check the grant then.
        activationObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.reinstallIfTrustChanged() }
        }
    }

    private func install() {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = NSEvent.addGlobalMonitorForEvents(matching: .keyDown) { [state] event in
            let wanted: NSEvent.ModifierFlags = [.command, .shift]
            // Key position (C), so a Russian layout works too.
            guard event.modifierFlags.intersection(.deviceIndependentFlagsMask) == wanted,
                  event.keyCode == 8, !event.isARepeat
            else { return }
            Task { @MainActor in
                await state.castFrontmostTab()
            }
        }
    }

    private func reinstallIfTrustChanged() {
        let now = AXIsProcessTrusted()
        guard now != trusted else { return }
        trusted = now
        _ = ShortcutAccess.lost
        if now { install() }
    }

    deinit {
        if let monitor { NSEvent.removeMonitor(monitor) }
        if let activationObserver { NSWorkspace.shared.notificationCenter.removeObserver(activationObserver) }
    }
}

/// Whether ⌘⇧C reaches FlingPort from other apps, and the way to allow it.
enum ShortcutAccess {
    static let title = "Allow ⌘⇧C in other apps…"
    static var granted: Bool { AXIsProcessTrusted() }
    /// Port: given before an update, and gone with it.
    static var lost: Bool { AccessMemory.lost(trusted: granted, version: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "") }

    /// Shows macOS's own prompt, which leads to Privacy & Security › Accessibility.
    static func request() {
        let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
    }
}
