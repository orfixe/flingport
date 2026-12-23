// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Carbon.HIToolbox
import Combine
import FlingKit

/// Port: Settings → Shortcuts. Each set combination is a Carbon hot key (RegisterEventHotKey,
/// as ⌃⌥⌘C already is): system-wide, no Accessibility access needed. A press runs the same
/// bridge action other software would (PortServices.bridgeRequest); volume and arrows held
/// down repeat. One event handler serves every hot key, ⌃⌥⌘C included (GlobalHotkey.swift).
@MainActor
final class HotkeyCenter: ObservableObject {
    static let shared = HotkeyCenter()

    @Published private(set) var bindings = HotkeyBindings.load()
    /// Actions whose combination macOS refused: another app has it.
    @Published private(set) var refused: Set<String> = []

    private static let signature = OSType(0x464C_4E47)    // "FLNG"
    /// id 1 is ⌃⌥⌘C's (GlobalHotkey); the user's start at 100.
    static let castTabID: UInt32 = 1
    private var refs: [UInt32: EventHotKeyRef] = [:]
    private var actions: [UInt32: String] = [:]
    private var handler: EventHandlerRef?
    private var castTab: (() -> Void)?
    private let held = KeyRepeater()
    private(set) var suspended = false

    private init() { installHandler() }

    // MARK: FlingPort's own ⌃⌥⌘C

    /// Registers ⌃⌥⌘C (nil removes it). False when another app has it.
    @discardableResult
    func setCastTab(_ action: (() -> Void)?) -> Bool {
        castTab = action
        if let ref = refs.removeValue(forKey: Self.castTabID) { UnregisterEventHotKey(ref) }
        guard action != nil else { return true }
        return register(HotkeyBindings.castTabCombo, id: Self.castTabID) == noErr
    }

    // MARK: the user's shortcuts

    /// Sets (nil clears) `combo` for `action`; a problem is returned and nothing changes.
    func set(_ combo: KeyCombo?, for action: String) -> HotkeyProblem? {
        var b = bindings
        if let p = b.set(combo, for: action) { return p }
        bindings = b
        b.save()
        apply()
        return nil
    }

    /// While a combination is being recorded the hot keys are off, so the keys reach the recorder.
    func suspend(_ on: Bool) {
        suspended = on
        // ⌃⌥⌘C too: pressed as a new combination it cast the tab instead of saying it is taken
        if on { if let ref = refs.removeValue(forKey: Self.castTabID) { UnregisterEventHotKey(ref) } }
        else if castTab != nil, refs[Self.castTabID] == nil { _ = register(HotkeyBindings.castTabCombo, id: Self.castTabID) }
        apply()
    }

    /// Registers what `bindings` says, after dropping the old ones.
    func apply() {
        held.stop()                 // the held key's release will not come once it is unregistered
        for (id, ref) in refs where id != Self.castTabID { UnregisterEventHotKey(ref); refs[id] = nil }
        actions.removeAll()
        var refusedNow = Set<String>()
        if !suspended {
            for (n, (action, combo)) in bindings.combos.sorted(by: { $0.key < $1.key }).enumerated() {
                let id = UInt32(100 + n)
                if register(combo, id: id) == noErr { actions[id] = action } else { refusedNow.insert(action) }
            }
        }
        refused = refusedNow
    }

    private func register(_ combo: KeyCombo, id: UInt32) -> OSStatus {
        var ref: EventHotKeyRef?
        let status = RegisterEventHotKey(combo.keyCode, combo.modifiers, EventHotKeyID(signature: Self.signature, id: id),
                                         GetApplicationEventTarget(), 0, &ref)
        if status == noErr, let ref { refs[id] = ref } else { NSLog("FlingPort: hot key %@ refused (%d)", combo.label, status) }
        return status
    }

    // MARK: presses

    private func installHandler() {
        var specs = [EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
                     EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased))]
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            guard let event else { return OSStatus(eventNotHandledErr) }
            var hk = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hk)
            let pressed = GetEventKind(event) == UInt32(kEventHotKeyPressed)
            let id = hk.id
            DispatchQueue.main.async { MainActor.assumeIsolated { HotkeyCenter.shared.hit(id, pressed: pressed) } }
            return noErr
        }, specs.count, &specs, nil, &handler)
    }

    private func hit(_ id: UInt32, pressed: Bool) {
        if id == Self.castTabID { if pressed { castTab?() }; return }
        guard let action = actions[id] else { return }
        if !pressed { held.release(action); return }
        let what = HotkeyAction.all(apps: [], scenes: []).first { $0.id == action }
        Self.run(action)
        guard what?.repeats == true else { return }
        held.hold(action) { Self.run(action) }
    }

    /// Runs `action` on the TV as other software would (the Mac's media keys too: MediaKeyTap).
    static func run(_ action: String) {
        let body = HotkeyAction(id: action, title: "").body
        Task {
            do { _ = try await PortServices.shared.bridgeRequest("/v1/action", body, shortcut: true) }
            catch let f as BridgeActions.Failure where f.code == "unavailable" {
                // the panel is closed: a key that did nothing said nothing (once a minute at most)
                guard Date().timeIntervalSince(saidAt) > 60 else { return }
                saidAt = Date()
                Notifier.shared.post(tr(TVConnectionText.notPaired))
            } catch {}
        }
    }
    private static var saidAt = Date.distantPast
}
