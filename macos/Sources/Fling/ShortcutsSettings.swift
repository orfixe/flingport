// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: Settings → Shortcuts. Every action the bridge offers without a value, the panel's
/// app tiles and the scenes, each with "press a combination" and a reset. None is set out of
/// the box; ⌃⌥⌘C stays "cast the current tab" (Casting tab). A combination that can't be used
/// says why instead of doing nothing.
struct ShortcutsSettings: View {
    @ObservedObject private var center = HotkeyCenter.shared
    @ObservedObject private var mediaKeys = MediaKeyTap.shared
    @State private var recording: String?
    @State private var problems: [String: String] = [:]
    @State private var monitor: Any?

    private var list: [HotkeyAction] {
        guard let state = PortServices.shared.state else { return HotkeyAction.fixed }
        let extras = RemoteExtrasController.of(state)
        return HotkeyAction.all(apps: extras.favorites.map { ($0.package, $0.name) }, scenes: extras.scenes.map(\.name))
    }

    var body: some View {
        Form {
            Section {
                Text(tr("Shortcuts work everywhere, even with the panel closed. Click a field, then press the combination; Esc cancels, ⌫ clears."))
                    .font(.system(size: 11)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    Text(Lang.isRussian ? BridgeActions.action("cast_tab")!.ru : BridgeActions.action("cast_tab")!.en)
                    Spacer()
                    Text(GlobalHotkey.label).font(.system(size: 12, weight: .semibold)).foregroundStyle(.secondary)
                }
            }
            mediaKeysSection
            Section {
                ForEach(list) { a in row(a) }
            }
        }
        .formStyle(.grouped)
        .onDisappear { stop() }
    }

    /// The Mac's media and volume keys on the TV (MediaKeyTap): off out of the box.
    private var mediaKeysSection: some View {
        Section {
            Toggle(tr("The Mac's media and volume keys control the TV"),
                   isOn: Binding(get: { mediaKeys.enabled }, set: { mediaKeys.setEnabled($0) }))
            Text(tr("Play/pause, previous, next, volume and mute go to the chosen TV instead of the Mac. With no TV chosen, or with ⌘ ⌥ ⌃ or ⇧ held, they work on the Mac as before."))
                .font(.system(size: 11)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            if mediaKeys.enabled && !mediaKeys.trusted {
                HStack {
                    Text(tr("Needs Accessibility access to take the keys from the Mac."))
                        .font(.system(size: 11)).foregroundStyle(.orange)
                    Spacer()
                    Button(tr("Allow…")) { ShortcutAccess.request() }
                }
            } else if mediaKeys.enabled && !mediaKeys.active {
                Text(tr("macOS did not let Flingport take the keys. Switch the setting off and on again."))
                    .font(.system(size: 11)).foregroundStyle(.orange)
            }
        }
    }

    /// The bridge's own words for its actions (the same as the PC's, and /v1/actions'): the
    /// general table would give "Up" the scene editor's «Выше».
    private func title(_ a: HotkeyAction) -> String {
        if let name = a.name { return tr(a.title) + name }
        if let b = BridgeActions.action(a.id) { return Lang.isRussian ? b.ru : b.en }
        return tr(a.title)
    }

    @ViewBuilder private func row(_ a: HotkeyAction) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack {
                Text(title(a)).lineLimit(1)
                Spacer()
                Button {
                    recording == a.id ? stop() : record(a.id)
                } label: {
                    Text(recording == a.id ? tr("Press keys…") : (center.bindings.combos[a.id]?.label ?? tr("Not set")))
                        .font(.system(size: 12, weight: center.bindings.combos[a.id] == nil ? .regular : .semibold))
                        .foregroundStyle(center.bindings.combos[a.id] == nil && recording != a.id ? .secondary : .primary)
                        .frame(minWidth: 96)
                }
                .help(tr("Click, then press the combination"))
                Button {
                    problems[a.id] = nil
                    _ = center.set(nil, for: a.id)
                } label: { Image(systemName: "xmark.circle.fill") }
                .buttonStyle(.plain).foregroundStyle(.secondary)
                .disabled(center.bindings.combos[a.id] == nil)
                .help(tr("Reset"))
            }
            if let p = problems[a.id] ?? (center.refused.contains(a.id) ? tr("Another app already uses this combination.") : nil) {
                Text(p).font(.system(size: 11)).foregroundStyle(.orange)
            }
        }
    }

    private func record(_ id: String) {
        stop()
        recording = id
        problems[id] = nil
        center.suspend(true)
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
            let plain = flags.intersection([.command, .option, .control, .shift]).isEmpty
            if plain && event.keyCode == 53 { stop(); return nil }                         // Esc
            if plain && (event.keyCode == 51 || event.keyCode == 117) {                    // ⌫ / ⌦
                _ = center.set(nil, for: id); stop(); return nil
            }
            var mods: UInt32 = 0
            if flags.contains(.command) { mods |= KeyCombo.command }
            if flags.contains(.shift) { mods |= KeyCombo.shift }
            if flags.contains(.option) { mods |= KeyCombo.option }
            if flags.contains(.control) { mods |= KeyCombo.control }
            let combo = KeyCombo(keyCode: UInt32(event.keyCode), modifiers: mods)
            stop()
            if let p = center.set(combo, for: id) { problems[id] = text(p, combo) }
            return nil
        }
    }

    private func stop() {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = nil
        if recording != nil { recording = nil; center.suspend(false) }
    }

    private func text(_ p: HotkeyProblem, _ combo: KeyCombo) -> String {
        switch p {
        case .needsModifier:
            return trf("{c}: add ⌃ or ⌥ (or ⌘ with another key) — alone it would take typing.", ["c": combo.label])
        case .reserved(let who):
            return trf("{c} is taken: {who}.", ["c": combo.label, "who": tr(who)])
        case .usedBy(let other):
            let name = list.first { $0.id == other }.map(title) ?? other
            return trf("{c} is already set for “{a}”.", ["c": combo.label, "a": name])
        }
    }
}
