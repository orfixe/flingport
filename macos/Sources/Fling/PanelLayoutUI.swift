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

/// Settings → Panel: everything is chosen on the panel itself or from pictures (PanelBoard.swift).
struct PanelLayoutSettings: View {
    @ObservedObject private var store = PanelLayoutStore.shared

    var body: some View {
        let lay = store.layout
        Form {
            Section {
                PictureChoice(title: tr("Preset"), options: PanelLayout.presetIDs.map { ($0, tr(PanelLayout.presetNames[$0] ?? $0)) },
                              chosen: lay.preset, pick: { store.layout = .preset($0) }) { LayoutPicture(layout: .preset($0)) }
            }
            Section(tr("Blocks")) {
                VStack(alignment: .leading, spacing: 10) {
                    Note2("Drag a block to its place, or click it and press ↑ or ↓.")
                    PanelBoard()
                    Note2("The ADB and TV-screen blocks, the menu rows and the TV chooser always stay.")
                }
            }
            Section {
                // port: the remote's tabs, or only the D-pad / Media page without tabs
                PictureChoice(title: tr("Remote"), options: PanelLayout.pads.map { ($0 ?? "", tr(PanelLayout.padNames[$0 ?? ""] ?? "")) },
                              chosen: lay.pad ?? "", pick: { store.layout = lay.withPad($0.isEmpty ? nil : $0) }) { id in
                    let l = PanelLayout(preset: nil, order: PanelLayout.ids, hidden: [], tiles: 0, keys: "s", pad: id.isEmpty ? nil : id)
                    Shrunk(scale: 0.62, width: 72) { BlockPicture(id: "modes", layout: l) }
                }
            }
            Section(tr("Keys")) {
                PictureChoice(title: tr("Appearance"), options: KeyStyle.allCases.map { ($0, tr($0.title)) },
                              chosen: store.look.style, pick: { store.look.style = $0 }) {
                    KeySample(look: KeyLook(style: $0, shape: store.look.shape))
                }
                PictureChoice(title: tr("Shape"), options: KeyShape.allCases.map { ($0, tr($0.title)) },
                              chosen: store.look.shape, pick: { store.look.shape = $0 }) {
                    KeySample(look: KeyLook(style: store.look.style, shape: $0))
                }
                PictureChoice(title: tr("Key size"), options: [("s", tr("Small")), ("m", tr("Medium")), ("l", tr("Large"))],
                              chosen: lay.keys, pick: { set(\.keys, $0) }) { id in
                    KeySample(look: store.look, scale: PanelLayout.keyScales[id] ?? 1).frame(height: 32)
                }
            }
            Section {
                PictureChoice(title: tr("Tiles per row"), options: PanelLayout.tileChoices.map { ($0, $0 == 0 ? tr("Auto") : "\($0)") },
                              chosen: lay.tiles, minimum: 62, pick: { set(\.tiles, $0) }) { TilesPicture(count: $0 == 0 ? 4 : $0) }
                Note2("Tile order: right-click a tile in the panel.")
                Button(tr("Default")) { store.layout = .standard }
                    .disabled(lay.same(as: .standard)).shotSpot("default")
            }
        }
        .formStyle(.grouped)
    }

    private func set<V: Equatable>(_ path: WritableKeyPath<PanelLayout, V>, _ v: V) {
        var l = store.layout
        guard l[keyPath: path] != v else { return }        // the same again: the preset stays chosen
        l[keyPath: path] = v
        l.preset = nil
        store.layout = l.normalized()
    }
}

/// A key and an OK in a look.
private struct KeySample: View {
    let look: KeyLook
    var scale: CGFloat = 1

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: "chevron.up").font(.system(size: 9 * scale, weight: .semibold))
                .modifier(KeyFace(width: 24 * scale, height: 24 * scale, look: look))
            Text(verbatim: "OK").font(.system(size: 8.5 * scale, weight: .semibold))
                .modifier(KeyFace(accented: true, width: 24 * scale, height: 24 * scale, look: look))
        }
        .padding(.top, 3)
    }
}

/// Two rows of app tiles, so many in a row.
private struct TilesPicture: View {
    let count: Int

    var body: some View {
        VStack(spacing: 3) {
            ForEach(0..<2, id: \.self) { _ in
                HStack(spacing: 3) {
                    ForEach(0..<count, id: \.self) { _ in
                        RoundedRectangle(cornerRadius: 2.5, style: .continuous).fill(Color.primary.opacity(0.22)).frame(height: 11)
                    }
                }
            }
        }
        .frame(width: 48).padding(.top, 3)
    }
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
        state.remoteIsPinned = { isOpen }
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
        w.minSize = NSSize(width: 272, height: 300)      // the touchpad between its two keys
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

struct PinnedRemoteView: View {
    @ObservedObject var state: AppState
    @AppStorage(PinnedRemote.topKey) private var onTop = false

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Toggle(tr("Always on top"), isOn: Binding(get: { onTop }, set: { PinnedRemote.setOnTop($0); onTop = $0 }))
                    .toggleStyle(.checkbox).font(.system(size: 11))
                Spacer()
                Text(state.selectedDevice?.name ?? "").font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1)
                    .help(state.selectedDevice?.name ?? "")
            }
            .padding(.horizontal, 12).padding(.vertical, 6)
            Divider()
            ScrollView { RemoteView(state: state, keyboardHere: false) }
        }
        .frame(minWidth: 290, minHeight: 300)      // the touchpad page needs 287
    }
}
