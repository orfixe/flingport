// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import FlingKit

/// While the panel is open, the Mac keyboard drives the TV — the same keys as the
/// Windows / Linux port: arrows (hold to repeat), Return = OK, Delete = Back,
/// Home, + / − volume — or W A S D (E = OK, Q = Back) when that scheme is picked, Space (play/pause while casting, OK otherwise),
/// Shift+← / → seek, ⌘V pastes the clipboard text on the TV. Not paired yet but casting: ← / → seek, Space pauses.
/// What each key does is `RemoteKeyMap` in FlingKit; this class only reads events.
///
/// Works like ScrollRemote: a local monitor, only for events in the panel's
/// window, never while a text field ("Type on TV", pairing code) is being
/// edited, never with ⌘ / ⌃ / ⌥ held.
///
/// FlingPort is a menu-bar (accessory) app, so macOS keeps the keyboard on the
/// frontmost app even with the panel open. When the keys can do something (a TV
/// chosen, or casting) the app is activated while the panel is shown and handed
/// back when it closes; Esc closes the panel. While FlingPort is active the global
/// ⌘⇧C monitor never fires (it only sees other apps' events), so ⌘⇧C and ⌘. are
/// handled here too (upstream PRs #15, #16).
@MainActor
final class KeyRemote {
    private let state: AppState
    private let isTarget: (NSEvent) -> Bool
    private var monitor: Any?
    private var observers: [NSObjectProtocol] = []
    private var activatedByUs = false
    private weak var popover: FlingPanel?
    private var enabledSink: AnyCancellable?
    private var stateSink: AnyCancellable?
    private var walk = ControlWalk()

    // Virtual key codes (layout-independent, so a Russian layout works the same)
    private enum K {
        static let left: UInt16 = 123, right: UInt16 = 124, down: UInt16 = 125, up: UInt16 = 126
        static let ret: UInt16 = 36, enter: UInt16 = 76, delete: UInt16 = 51, fwdDelete: UInt16 = 117
        static let space: UInt16 = 49, tab: UInt16 = 48, home: UInt16 = 115
        static let equal: UInt16 = 24, minus: UInt16 = 27, padPlus: UInt16 = 69, padMinus: UInt16 = 78
        static let escape: UInt16 = 53, v: UInt16 = 9, c: UInt16 = 8, period: UInt16 = 47, grave: UInt16 = 50
        // WASD scheme (+ E = OK, Q = Back); key positions, so any layout works
        static let w: UInt16 = 13, a: UInt16 = 0, s: UInt16 = 1, d: UInt16 = 2, q: UInt16 = 12, e: UInt16 = 14
        static let none: UInt16 = 0xFFFF
    }

    /// The chosen scheme drives the d-pad; the other one's keys are left alone.
    private static func remap(_ key: UInt16, _ scheme: KeyScheme) -> UInt16 {
        switch scheme {
        case .arrows:
            return key
        case .wasd:
            switch key {
            case K.w: return K.up
            case K.a: return K.left
            case K.s: return K.down
            case K.d: return K.right
            case K.e: return K.ret
            case K.q: return K.delete
            case K.up, K.down, K.left, K.right: return K.none
            default: return key
            }
        }
    }
    private static func remoteKey(_ key: UInt16) -> RemoteKeyMap.Key? {
        switch key {
        case K.up: return .up
        case K.down: return .down
        case K.left: return .left
        case K.right: return .right
        case K.ret, K.enter: return .ok
        case K.delete, K.fwdDelete: return .back
        case K.home: return .home
        case K.equal, K.padPlus: return .volumeUp
        case K.minus, K.padMinus: return .volumeDown
        case K.space: return .space
        default: return nil
        }
    }
    /// Digit keys, top row and keypad → 0…9: typed on the TV while the remote's Numbers page is open.
    private static let digits: [UInt16: Int] = [29: 0, 18: 1, 19: 2, 20: 3, 21: 4, 23: 5, 22: 6, 26: 7, 28: 8, 25: 9,
                                                82: 0, 83: 1, 84: 2, 85: 3, 86: 4, 87: 5, 88: 6, 89: 7, 91: 8, 92: 9]

    init(state: AppState, popover: FlingPanel, isTarget: @escaping (NSEvent) -> Bool) {
        self.state = state
        self.popover = popover
        self.isTarget = isTarget
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self else { return event }
            // Any FlingPort window: while FlingPort is active the global ⌘⇧C monitor is silent.
            if self.handleShortcut(event) { return nil }
            guard self.isTarget(event), self.handle(event) else { return event }
            return nil   // consumed: the TV got it
        }
        let nc = NotificationCenter.default
        // Only this panel's popover: another popover closing must not hand the keyboard back.
        observers.append(nc.addObserver(forName: NSPopover.didShowNotification, object: popover,
                                        queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.panelShown() }
        })
        observers.append(nc.addObserver(forName: NSPopover.didCloseNotification, object: popover,
                                        queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.panelClosed() }
        })
        // A TV chosen or paired while the panel is open makes the keys useful now.
        stateSink = state.$selectedDevice.map { $0 != nil }
            .combineLatest(state.$tvPaired)
            .dropFirst()
            .removeDuplicates { $0 == $1 }
            .sink { [weak self] _ in
                DispatchQueue.main.async { self?.panelShown() }
            }
        // the ⌨ badge turns capture on / off; turning it on takes the keyboard right away
        enabledSink = KeyCapture.shared.$enabled.dropFirst().sink { [weak self] enabled in
            DispatchQueue.main.async {
                guard let self else { return }
                if enabled { self.panelShown() } else { self.updateCapture() }
            }
        }
        // the keyboard is ours only while FlingPort is the active app
        for name in [NSApplication.didBecomeActiveNotification, NSApplication.didResignActiveNotification] {
            observers.append(nc.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated { self?.updateCapture() }
            })
        }
    }

    private func updateCapture() {
        let on = KeyCapture.shared.enabled && (popover?.isShown ?? false) && NSApp.isActive
        if KeyCapture.shared.on != on { KeyCapture.shared.on = on }
    }

    deinit {
        if let monitor { NSEvent.removeMonitor(monitor) }
        for o in observers { NotificationCenter.default.removeObserver(o) }
    }

    /// With no TV chosen and nothing cast the keys do nothing, so the panel leaves
    /// the keyboard with the app the user is in.
    private var keysDoSomething: Bool {
        state.tvPaired || state.panel == .casting || state.selectedDevice != nil
    }

    private func panelShown() {
        defer { updateCapture() }
        if let popover, popover.isShown, !state.panelIsOpen { state.panelIsOpen = true }
        guard let popover, popover.isShown, KeyCapture.shared.enabled,     // off: leave the keyboard alone
              !NSApp.isActive, keysDoSomething else { return }
        activatedByUs = true
        // The forcing call: `NSApp.activate()` is cooperative and doesn't take focus from
        // the app the user is in, so the panel would never get the keyboard.
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Give the keyboard back to the app the user was in, unless a real FlingPort
    /// window (onboarding, …) is still open.
    private func panelClosed() {
        KeyCapture.shared.on = false
        walk = ControlWalk()
        state.panelIsOpen = false
        guard activatedByUs else { return }
        activatedByUs = false
        let otherWindows = NSApp.windows.contains {
            $0.isVisible && $0.styleMask.contains(.titled) && !$0.className.contains("Popover")
        }
        if !otherWindows { NSApp.deactivate() }
    }

    /// ⌘⇧C and ⌘. by key position, so a Russian layout works too. Handled
    /// before the text-field check: they mean the same while typing.
    private func handleShortcut(_ event: NSEvent) -> Bool {
        if HotkeyCenter.shared.suspended { return false }        // a combination is being recorded: the recorder's
        let mods = event.modifierFlags.intersection([.command, .control, .option, .shift])
        if mods == [.command, .shift] && event.keyCode == K.c {
            if !event.isARepeat { Task { await state.castFrontmostTab() } }
            return true
        }
        // ⌘`: to the second window and back, in any layout
        if mods == .command && event.keyCode == K.grave, let popover, popover.isShown, event.window?.level == .statusBar {
            return event.isARepeat || popover.switchWindows()
        }
        // Only while casting, so ⌘. still means Cancel in a dialog otherwise.
        if mods == .command && event.keyCode == K.period && state.panel == .casting {
            if !event.isARepeat { Task { await state.stopCasting() } }
            return true
        }
        return false
    }

    /// The "Numbers" page can be on screen: the layout has the tabs or only that page, and this TV has it.
    private static func numbersPageShown(_ state: AppState) -> Bool {
        let lay = PanelLayoutStore.shared.layout
        return lay.shows("modes") && state.remoteShows("modes") && (lay.onlyMode == nil || lay.onlyMode == .num)
            && state.remotePages.contains(.num)
    }

    private func handle(_ event: NSEvent) -> Bool {
        if event.window?.firstResponder is NSText { return false }   // typing in a field
        // Esc closes the panel whatever the keyboard switch says, and in the first run too
        if event.keyCode == K.escape, event.modifierFlags.intersection([.command, .control, .option, .shift]) == [],
           let popover, popover.isShown {
            popover.performClose(nil)
            return true
        }
        if FirstRunCenter.shared.step != nil { return false }        // the tour: Return is its Next, not the TV's OK
        guard KeyCapture.shared.enabled else { return false }
        let mods = event.modifierFlags.intersection([.command, .control, .option, .shift])
        if mods == .command && event.keyCode == K.v && state.tvPaired {   // ⌘V: clipboard → TV
            if !event.isARepeat, let clip = NSPasteboard.general.string(forType: .string)?
                .trimmingCharacters(in: .whitespacesAndNewlines), !clip.isEmpty {
                Task { await state.sendTVText(clip) }
            }
            return true
        }
        if event.modifierFlags.intersection([.command, .control, .option]) != [] { return false }
        if walk.takes(tab: event.keyCode == K.tab, space: event.keyCode == K.space, navigation: NSApp.isFullKeyboardAccessEnabled) { return false }
        let key = Self.remap(event.keyCode, KeyCapture.shared.scheme)
        if key == K.none { return false }
        let shift = event.modifierFlags.contains(.shift)
        if state.tvPaired, RemoteMode.current == .num, Self.numbersPageShown(state), !shift, let d = Self.digits[event.keyCode] {
            if !event.isARepeat {
                RemoteKeyFlash.post(TVKey.digit(d))
                Task { await state.pressTVKey(TVKey.digit(d)) }
            }
            return true
        }
        guard let remoteKey = Self.remoteKey(key) else { return false }
        let action = RemoteKeyMap.action(for: remoteKey, shift: shift, isRepeat: event.isARepeat,
                                         casting: state.panel == .casting, paired: state.tvPaired)
        switch action {
        case .tvKey(let code):
            if state.tvPaired {
                RemoteKeyFlash.post(code)
                Task { await state.pressTVKey(code) }
            } else {
                // Port: not paired — nothing is sent into the void; the panel says once to pair.
                Task { await state.pressTVKeyUnpaired(code) }
            }
        case .seek(let forward):
            Task { await state.seek(by: forward ? AppState.seekStep : -AppState.seekStep) }
        case .playPause:
            Task { await state.togglePlayPause() }
        case .swallow:
            break
        }
        return true
    }
}

/// Whether the Mac keyboard drives the TV right now (panel open and FlingPort active);
/// RemoteView shows a "keyboard captured" strip while it is.
@MainActor
final class KeyCapture: ObservableObject {
    static let shared = KeyCapture()
    @Published var on = false
    /// User switch (the ⌨ badge): capture the Mac keyboard at all. On by default.
    /// Which keys move around the TV: arrows or W A S D. Arrows by default.
    @Published var scheme: KeyScheme = KeyScheme(rawValue: UserDefaults.standard.string(forKey: "keyScheme") ?? "")
                                       ?? .arrows {
        didSet { UserDefaults.standard.set(scheme.rawValue, forKey: "keyScheme") }
    }
    @Published var enabled: Bool = UserDefaults.standard.object(forKey: "keyCapture") as? Bool ?? true {
        didSet { UserDefaults.standard.set(enabled, forKey: "keyCapture") }
    }
}

enum KeyScheme: String { case arrows, wasd }

/// Android key codes the upstream ATVKeyCode table doesn't list.
enum PortKey {
    static let enter: Int32 = 66   // KEYCODE_ENTER — runs a search typed on the TV
    static let del: Int32 = 67     // KEYCODE_DEL — backspace in a TV text field
}

/// Lights up the matching on-screen key for a moment when it was pressed on the keyboard.
enum RemoteKeyFlash {
    static let name = Notification.Name("FlingRemoteKeyFlash")
    static func post(_ code: Int32) {
        NotificationCenter.default.post(name: name, object: nil, userInfo: ["code": code])
    }
}
