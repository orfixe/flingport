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
                Text(tr("Work with the panel closed. Click a field, press keys; Esc cancels, ⌫ clears."))
                    .font(.system(size: 11)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    Text(title(HotkeyAction(id: "cast_tab", title: "Cast the current tab")))
                    Spacer()
                    Text(GlobalHotkey.label).font(.system(size: 12, weight: .semibold)).foregroundStyle(.secondary)
                }
            }
            mediaKeysSection
            Section {
                VStack(alignment: .leading, spacing: 16) {
                    ForEach(groups, id: \.first?.id) { group in
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 112), spacing: 7, alignment: .top)], spacing: 7) {
                            ForEach(group) { a in tile(a) }
                        }
                    }
                }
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
            Text(tr("Go to the chosen TV. With no TV, or with ⌘ ⌥ ⌃ ⇧ held, they work on the Mac."))
                .font(.system(size: 11)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            if mediaKeys.enabled && !mediaKeys.trusted {
                HStack {
                    Text(tr(ShortcutAccess.lost ? AccessMemory.advice : "Needs Accessibility access to take the keys from the Mac."))
                        .font(.system(size: 11)).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                    Spacer()
                    Button(tr("Allow…")) { ShortcutAccess.request() }
                }
            } else if mediaKeys.enabled && !mediaKeys.active {
                Text(tr("macOS did not let FlingPort take the keys. Switch the setting off and on again."))
                    .font(.system(size: 11)).foregroundStyle(.orange)
            }
        }
    }

    /// The bridge's own words for its actions (the same as the PC's, and /v1/actions'): the
    /// general table would give "Up" the scene editor's «Выше», so there it is "Arrow up".
    private func title(_ a: HotkeyAction) -> String {
        if let name = a.name { return tr(a.title) + name }
        if let b = BridgeActions.action(a.id) {
            if Lang.isRussian { return b.ru }
            guard let own = ["Up": "Arrow up", "Down": "Arrow down"][b.en] else { return tr(b.en) }
            return tr(own) == own ? b.en : tr(own)
        }
        return tr(a.title)
    }

    /// Playback, volume, arrows, power, the app's own, then the tiles and the scenes; in the list's order.
    private var groups: [[HotkeyAction]] {
        func kind(_ a: HotkeyAction) -> String { BridgeActions.action(a.id)?.group ?? String(a.id.prefix { $0 != ":" }) }
        var order: [String] = [], out: [String: [HotkeyAction]] = [:]
        for a in list {
            if out[kind(a)] == nil { order.append(kind(a)) }
            out[kind(a), default: []].append(a)
        }
        return order.compactMap { out[$0] }
    }

    private static let symbols = [
        "play_pause": "playpause.fill", "stop": "stop.fill", "next": "forward.end.fill", "prev": "backward.end.fill",
        "rewind": "backward.fill", "ffwd": "forward.fill", "vol_up": "speaker.plus.fill", "vol_down": "speaker.minus.fill",
        "mute": "speaker.slash.fill", "up": "chevron.up", "down": "chevron.down", "left": "chevron.left", "right": "chevron.right",
        "ok": "checkmark.circle", "back": "arrow.uturn.backward", "home": "house.fill", "settings": "gearshape.fill",
        "power": "power", "tv_on": "tv", "tv_off": "tv.slash", "open_panel": "macwindow",
        "toggle_panel": "menubar.rectangle", "cast_tab": "airplayvideo"]

    private func symbol(_ a: HotkeyAction) -> String {
        Self.symbols[a.id] ?? (a.id.hasPrefix("launch:") ? "square.grid.2x2" : a.id.hasPrefix("scene:") ? "sparkles" : "command")
    }

    /// Press the tile, then the keys. One with a combination has it in the accent and a cross to clear it.
    private func tile(_ a: HotkeyAction) -> some View {
        let combo = center.bindings.combos[a.id], now = recording == a.id
        let problem = problems[a.id] ?? (center.refused.contains(a.id) ? tr("Another app already uses this combination.") : nil)
        let name = title(a), keys = now ? tr("Press keys…") : combo?.label ?? tr("Not set")
        return Button { now ? stop() : record(a.id) } label: {
            VStack(spacing: 5) {
                Image(systemName: symbol(a)).font(.system(size: 15)).frame(height: 18).foregroundStyle(combo == nil && !now ? Color.secondary : Color.accentColor)
                Text(name).font(.system(size: WordSize.of(name, size: 12, width: 96, least: 0.75))).multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                Text(keys).font(.system(size: combo == nil || now ? 10.5 : 12.5, weight: combo == nil ? .regular : .semibold))
                    .foregroundStyle(now || combo != nil ? Color.accentColor : Color.secondary)
                    .multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                if let problem {
                    Text(problem).font(.system(size: 10.5)).foregroundStyle(.orange).multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(8)
            .frame(maxWidth: .infinity, minHeight: 78, maxHeight: .infinity)
            .background(RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.primary.opacity(0.04)))
            .overlay(RoundedRectangle(cornerRadius: 9, style: .continuous)
                .strokeBorder(now ? Color.accentColor : Color.primary.opacity(0.1), lineWidth: now ? 2 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(tr("Click, then press the combination"))
        .accessibilityLabel(name)
        .accessibilityValue([keys, problem].compactMap { $0 }.joined(separator: ". "))
        .overlay(alignment: .topTrailing) {
            if combo != nil {
                Button {
                    problems[a.id] = nil
                    _ = center.set(nil, for: a.id)
                } label: { Image(systemName: "xmark.circle.fill").font(.system(size: 13)).frame(width: 24, height: 24).contentShape(Rectangle()) }
                .buttonStyle(.plain).foregroundStyle(.secondary)
                .help(tr("Reset")).accessibilityLabel(tr("Reset") + ": " + name)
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
