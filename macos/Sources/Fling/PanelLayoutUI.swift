// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port (desktop `fling_layout.py` editor, `fling_pin.py`): the panel's layout (Settings → Panel)
/// and the pinned remote — the remote in a small window of its own that stays where it is put.
@MainActor
final class PanelLayoutStore: ObservableObject {
    static let shared = PanelLayoutStore()
    @Published var layout: PanelLayout { didSet { layout.save() } }
    /// Settings → Panel layout → Keys / Shape (PanelLookUI.swift draws it).
    @Published var look: KeyLook { didSet { look.save() } }
    private init() {
        layout = PanelLayout.load()
        look = KeyLook.load()
    }
}

private struct KeyScaleKey: EnvironmentKey { static let defaultValue: CGFloat = 1 }

extension EnvironmentValues {
    /// The remote's key size (Settings → Panel → Key size).
    var flingKeyScale: CGFloat {
        get { self[KeyScaleKey.self] }
        set { self[KeyScaleKey.self] = newValue }
    }
}

/// Settings → Panel.
struct PanelLayoutSettings: View {
    @ObservedObject private var store = PanelLayoutStore.shared

    var body: some View {
        let lay = store.layout
        Form {
            Section {
                Picker(tr("Preset"), selection: Binding(get: { lay.preset ?? "" },
                                                        set: { if !$0.isEmpty { store.layout = PanelLayout.preset($0) } })) {
                    ForEach(PanelLayout.presetIDs, id: \.self) { id in
                        Text(tr(PanelLayout.presetNames[id] ?? id)).tag(id)
                    }
                    if lay.preset == nil { Text(tr("Your own")).tag("") }
                }
                // port: the remote's tabs, or only the D-pad / Media page without tabs
                Picker(tr("Remote"), selection: Binding(get: { lay.pad ?? "" },
                                                        set: { store.layout = lay.withPad($0.isEmpty ? nil : $0) })) {
                    ForEach(PanelLayout.pads.map { $0 ?? "" }, id: \.self) { id in
                        Text(tr(PanelLayout.padNames[id] ?? id)).tag(id)
                    }
                }
            }
            Section(tr("Keys")) {
                // seven words no longer fit one segmented control: a sample of each, four in a row
                KeyStylePicker(look: store.look) { store.look.style = $0 }
                Picker(tr("Shape"), selection: Binding(get: { store.look.shape }, set: { store.look.shape = $0 })) {
                    ForEach(KeyShape.allCases, id: \.self) { Text(tr($0.title)).tag($0) }
                }
                .pickerStyle(.segmented)
            }
            Section(tr("Blocks")) {
                ForEach(Array(lay.order.enumerated()), id: \.element) { i, id in
                    HStack {
                        Toggle(tr(name(id)), isOn: Binding(get: { lay.shows(id) },
                                                           set: { _ in store.layout = lay.toggling(id) }))
                            .toggleStyle(.checkbox)
                        Spacer()
                        Button(tr("Up")) { store.layout = lay.moving(id, by: -1) }.disabled(i == 0)
                        Button(tr("Down")) { store.layout = lay.moving(id, by: 1) }.disabled(i == lay.order.count - 1)
                    }
                }
                Note2("The ADB and TV-screen blocks, the menu rows and the TV chooser always stay.")
            }
            Section {
                Picker(tr("Tiles per row"), selection: Binding(get: { lay.tiles }, set: { v in
                    var l = lay; l.tiles = v; l.preset = nil; store.layout = l.normalized()
                })) {
                    ForEach(PanelLayout.tileChoices, id: \.self) { n in Text(n == 0 ? tr("Auto") : "\(n)").tag(n) }
                }
                Picker(tr("Key size"), selection: Binding(get: { lay.keys }, set: { v in
                    var l = lay; l.keys = v; l.preset = nil; store.layout = l.normalized()
                })) {
                    Text(tr("Small")).tag("s")
                    Text(tr("Medium")).tag("m")
                    Text(tr("Large")).tag("l")
                }
                Note2("Tile order: right-click a tile in the panel.")
                Button(tr("Default")) { store.layout = .standard }
                    .disabled(lay.same(as: .standard))
            }
        }
        .formStyle(.grouped)
    }

    private func name(_ id: String) -> String { PanelLayout.blocks.first { $0.id == id }?.name ?? id }
}

private struct Note2: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(tr(text)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// The pinned remote: the panel's remote in its own window (position and size remembered,
/// "Always on top" optional). Open again at the next start when it was open at quit.
@MainActor
enum PinnedRemote {
    private static var window: NSWindow?
    private static let onKey = "pinnedRemote"
    nonisolated static let topKey = "pinnedRemoteOnTop"

    static var isOpen: Bool { window?.isVisible ?? false }

    static func toggle(state: AppState) {
        if isOpen { close() } else { open(state: state) }
    }

    static func restore(state: AppState) {
        if UserDefaults.standard.bool(forKey: onKey) { open(state: state) }
    }

    static func open(state: AppState) {
        if let w = window {
            w.makeKeyAndOrderFront(nil)
            return
        }
        let w = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 320, height: 520),
                        styleMask: [.titled, .closable, .resizable, .utilityWindow, .nonactivatingPanel],
                        backing: .buffered, defer: false)
        w.title = tr("FlingPort — remote")
        w.isReleasedWhenClosed = false
        w.hidesOnDeactivate = false
        w.becomesKeyOnlyIfNeeded = true
        w.contentViewController = NSHostingController(rootView: PinnedRemoteView(state: state).look())
        w.minSize = NSSize(width: 260, height: 300)
        if !w.setFrameUsingName("FlingportPinnedRemote") { w.center() }
        w.setFrameAutosaveName("FlingportPinnedRemote")
        setOnTop(UserDefaults.standard.bool(forKey: topKey), w)
        window = w
        UserDefaults.standard.set(true, forKey: onKey)
        NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: w, queue: .main) { _ in
            MainActor.assumeIsolated { UserDefaults.standard.set(false, forKey: onKey) }
        }
        w.orderFrontRegardless()
    }

    static func close() {
        window?.close()
    }

    static func setOnTop(_ on: Bool, _ w: NSWindow? = nil) {
        UserDefaults.standard.set(on, forKey: topKey)
        (w ?? window)?.level = on ? .floating : .normal
    }
}

private struct PinnedRemoteView: View {
    @ObservedObject var state: AppState
    @AppStorage(PinnedRemote.topKey) private var onTop = false

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Toggle(tr("Always on top"), isOn: Binding(get: { onTop }, set: { PinnedRemote.setOnTop($0); onTop = $0 }))
                    .toggleStyle(.checkbox).font(.system(size: 11))
                Spacer()
                Text(state.selectedDevice?.name ?? "").font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1)
            }
            .padding(.horizontal, 12).padding(.vertical, 6)
            Divider()
            ScrollView { RemoteView(state: state, keyboardHere: false) }
        }
        .frame(minWidth: 290, minHeight: 300)      // the touchpad page needs 287
    }
}

/// Settings → Panel layout → Keys: each look as a small sample (a key and an OK in it, in the
/// chosen shape) with its name, four in a row (desktop fling_layout.StylePicker).
struct KeyStylePicker: View {
    let look: KeyLook
    let pick: (KeyStyle) -> Void
    @State private var hovered: KeyStyle?

    var body: some View {
        LazyVGrid(columns: Array(repeating: GridItem(.fixed(78), spacing: 6), count: 4), alignment: .leading, spacing: 6) {
            ForEach(KeyStyle.allCases, id: \.self) { style in
                let sample = KeyLook(style: style, shape: look.shape)
                let chosen = style == look.style
                Button { pick(style) } label: {
                    VStack(spacing: 5) {
                        HStack(spacing: 6) {
                            Image(systemName: "chevron.up").font(.system(size: 9, weight: .semibold))
                                .modifier(KeyFace(width: 22, height: 22, look: sample))
                            Text("OK").font(.system(size: 8, weight: .semibold))
                                .modifier(KeyFace(accented: true, width: 22, height: 22, look: sample))
                        }
                        Text(tr(style.title)).font(.system(size: 10, weight: chosen ? .semibold : .regular))
                            .lineLimit(1).minimumScaleFactor(0.75)
                    }
                    .frame(width: 78, height: 58)
                    .background(RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .fill(Color.primary.opacity(hovered == style ? 0.07 : 0.03)))
                    .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .strokeBorder(chosen ? Color.accentColor : Color.primary.opacity(0.1), lineWidth: chosen ? 2 : 1))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .onHover { hovered = $0 ? style : (hovered == style ? nil : hovered) }
                .accessibilityLabel(tr(style.title))
                .accessibilityAddTraits(chosen ? [.isButton, .isSelected] : .isButton)
            }
        }
    }
}
