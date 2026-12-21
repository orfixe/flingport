// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import ApplicationServices
import Combine
import FlingKit

/// Port: Settings → Shortcuts → "The Mac's media and volume keys control the TV" (off out of the
/// box). An event tap takes the keys' system-defined events (play/pause, previous, next, volume,
/// mute) from the Mac while a TV is chosen and runs the same bridge action as Settings → Shortcuts
/// (HotkeyCenter.run). Without a chosen TV, or with ⌘ ⌥ ⌃ ⇧ held, the keys stay the Mac's, and so
/// does one the TV can't do now (mute without the remote, next with nothing queued)
/// (MediaKeyRouter). Taking keys from other apps needs Privacy & Security › Accessibility, the
/// same grant as ⌘⇧C (GlobalShortcuts); granted later, the tap starts without a relaunch.
@MainActor
final class MediaKeyTap: ObservableObject {
    static let shared = MediaKeyTap()

    @Published private(set) var enabled = MediaKeySetting.load()
    /// The tap is in place: the keys reach FlingPort.
    @Published private(set) var active = false
    @Published private(set) var trusted = AXIsProcessTrusted()

    private var tap: CFMachPort?
    private var source: CFRunLoopSource?
    private var router = MediaKeyRouter()
    private var activationObserver: NSObjectProtocol?

    private init() {}

    /// At launch (AppDelegate): installs the tap when the setting is on.
    func start() {
        // Coming back from System Settings is an app switch: check the grant then.
        activationObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { _ in
            MainActor.assumeIsolated { MediaKeyTap.shared.refresh() }
        }
        refresh()
    }

    func setEnabled(_ on: Bool) {
        enabled = on
        MediaKeySetting.save(on)
        if on && !AXIsProcessTrusted() { ShortcutAccess.request() }      // macOS's own prompt
        refresh()
    }

    /// Puts the tap in place or takes it away, as the setting and the grant say.
    func refresh() {
        trusted = AXIsProcessTrusted()
        if enabled && trusted { install() } else { remove() }
    }

    private func install() {
        guard tap == nil else { return }
        let mask = CGEventMask(1) << CGEventMask(NSEvent.EventType.systemDefined.rawValue)   // NX_SYSDEFINED
        guard let port = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap,
                                           eventsOfInterest: mask, callback: mediaKeyTapCallback, userInfo: nil)
        else {
            NSLog("FlingPort: media keys: the event tap was refused")
            active = false
            return
        }
        let src = CFMachPortCreateRunLoopSource(kCFAllocatorDefault, port, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), src, .commonModes)
        CGEvent.tapEnable(tap: port, enable: true)
        tap = port
        source = src
        router = MediaKeyRouter()
        active = true
    }

    private func remove() {
        if let tap { CGEvent.tapEnable(tap: tap, enable: false); CFMachPortInvalidate(tap) }
        if let source { CFRunLoopRemoveSource(CFRunLoopGetMain(), source, .commonModes) }
        tap = nil
        source = nil
        active = false
    }

    /// macOS switches a tap off when it was slow or the user's input asked for it: back on.
    fileprivate func reenable() {
        if let tap { CGEvent.tapEnable(tap: tap, enable: true) }
    }

    /// True: the event is FlingPort's, the Mac doesn't get it.
    fileprivate func handle(_ event: CGEvent) -> Bool {
        guard let ns = NSEvent(cgEvent: event), ns.type == .systemDefined,
              let key = MediaKeyEvent(subtype: Int(ns.subtype.rawValue), data1: ns.data1)
        else { return false }
        let mods = !event.flags.intersection([.maskCommand, .maskAlternate, .maskControl, .maskShift]).isEmpty
        let decision = router.decide(key, enabled: enabled, tvChosen: tvChosen,
                                     works: key.key.works(remote: PortServices.shared.remoteTakesKeys
                                                              || (key.key == .mute && PortServices.shared.state?.mainIsBehindBox == true),
                                                          queue: PortServices.shared.queue.count > 0),
                                     modifiers: mods,
                                     now: ProcessInfo.processInfo.systemUptime)
        switch decision {
        case .passThrough:
            return false
        case .take(let action):
            if let action { HotkeyCenter.run(action) }
            return true
        }
    }

    /// A TV is chosen and not known to be offline: without one the keys stay the Mac's.
    private var tvChosen: Bool {
        guard let state = PortServices.shared.state, let tv = state.selectedDevice else { return false }
        return state.tvOnline[tv.ip] != false
    }
}

/// The tap's C callback; the tap's run-loop source is on the main run loop.
private func mediaKeyTapCallback(_ proxy: CGEventTapProxy, _ type: CGEventType, _ event: CGEvent,
                                 _ info: UnsafeMutableRawPointer?) -> Unmanaged<CGEvent>? {
    MainActor.assumeIsolated {
        switch type {
        case .tapDisabledByTimeout, .tapDisabledByUserInput:
            MediaKeyTap.shared.reenable()
            return Unmanaged.passUnretained(event)
        default:
            return MediaKeyTap.shared.handle(event) ? nil : Unmanaged.passUnretained(event)
        }
    }
}
