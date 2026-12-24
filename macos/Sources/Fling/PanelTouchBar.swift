// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import FlingKit

/// Port: the Touch Bar of MacBooks that have one, while the panel is open (public NSTouchBar:
/// macOS shows an app's bar only while the app is active and its window has the keys — the
/// panel takes them when it opens). What is on it: FlingKit/TouchBarLayout.swift.
///
/// A Mac without a Touch Bar: macOS has no public way to ask whether there is one, so nothing in
/// FlingPort's windows, menus or help mentions it; the bar is simply never drawn there.
///
/// As Apple asks of a Touch Bar: the system's buttons and spacing, a symbol where it reads at a
/// glance, the accent colour on the one main button only (Pair / Find devices), power apart at
/// the right end. A TV that doesn't answer: its keys are there, switched off. The bar can be
/// changed in the system's "Customize Touch Bar…" (customizationIdentifier per mode).
@MainActor
final class PanelTouchBar: NSObject, NSTouchBarDelegate {
    typealias Mode = TouchBarLayout.Mode
    typealias Item = TouchBarLayout.Item

    private let state: AppState
    private let install: (NSTouchBar) -> Void
    private var mode: Mode?
    private var volumeSlider: Bool?
    private var shown: [Item] = []
    private var tvName: String?
    private var watch: AnyCancellable?
    private weak var volume: NSSliderTouchBarItem?
    private let volumeDrag = VolumeDrag()
    private weak var time: NSSliderTouchBarItem?
    private weak var name: NSTextField?
    /// The TV's keys on the bar now: off while the TV doesn't answer.
    private var keys = NSHashTable<NSControl>.weakObjects()

    init(state: AppState, install: @escaping (NSTouchBar) -> Void) {
        self.state = state
        self.install = install
        super.init()
        watch = state.objectWillChange.debounce(for: .milliseconds(150), scheduler: RunLoop.main)
            .sink { [weak self] _ in self?.refresh() }
        refresh()
    }

    /// The chosen TV answers (unknown counts as yes: the first check hasn't come back yet).
    private var answers: Bool { state.selectedDevice.map { state.tvOnline[$0.ip] != false } ?? true }

    /// A new bar when what it shows changes; else only the sliders, the name and on / off move.
    func refresh() {
        let m = TouchBarLayout.mode(casting: state.panel == .casting, paired: state.tvPaired, hasTV: state.selectedDevice != nil)
        let v = state.mainVolume
        let slider = v != .keys                            // port: the main volume, as the panel's
        let items = TouchBarLayout.items(m, volumeSlider: slider, hasKey: { self.state.hasKey($0) })
        if m != mode || slider != volumeSlider || items != shown {
            mode = m
            volumeSlider = slider
            shown = items
            install(make())
        }
        if let item = volume, !item.slider.isHighlighted { show(v, in: item) }
        if let t = time, let d = state.status.duration, d > 0, !t.slider.isHighlighted {
            t.slider.maxValue = d
            t.slider.doubleValue = state.status.elapsed ?? 0
        }
        let title = state.selectedDevice?.name ?? ""
        if title != tvName { tvName = title; name?.stringValue = title; name?.setAccessibilityLabel(title) }
        let on = answers
        for c in keys.allObjects where c.isEnabled != on { c.isEnabled = on }
    }

    /// "…" and nothing to drag until the level is known.
    private func show(_ v: MainVolume, in item: NSSliderTouchBarItem) {
        item.slider.isEnabled = v.percent != nil && answers
        item.label = v == .waiting ? "…" : nil
        item.slider.doubleValue = Double(v.percent ?? 0)
        item.slider.setAccessibilityValue(v.percent.map { "\($0) %" } ?? "")
    }

    // MARK: the bar

    static func identifier(_ item: Item) -> NSTouchBarItem.Identifier {
        switch item {
        case .smallSpace: return .fixedSpaceSmall
        case .flexibleSpace: return .flexibleSpace
        default: return NSTouchBarItem.Identifier("fling." + item.rawValue.lowercased())
        }
    }

    private static func item(_ id: NSTouchBarItem.Identifier) -> Item? {
        Item.allCases.first { !$0.isSpace && identifier($0) == id }
    }

    /// The items for the current mode, from the left.
    var identifiers: [NSTouchBarItem.Identifier] { shown.map(Self.identifier) }

    func make() -> NSTouchBar {
        keys.removeAllObjects()
        let m = mode ?? .noTV
        let bar = NSTouchBar()
        bar.delegate = self
        // one arrangement kept by the system per mode: the remote's is not the one for casting
        bar.customizationIdentifier = "app.orfixe.flingport.touchbar." + m.rawValue
        bar.defaultItemIdentifiers = identifiers
        bar.customizationAllowedItemIdentifiers =
            TouchBarLayout.allowed(m, volumeSlider: volumeSlider == true, hasKey: { self.state.hasKey($0) }).map(Self.identifier)
        if m == .unpaired || m == .noTV { bar.principalItemIdentifier = Self.identifier(.pair) }
        return bar
    }

    func touchBar(_ touchBar: NSTouchBar, makeItemForIdentifier id: NSTouchBarItem.Identifier) -> NSTouchBarItem? {
        guard let item = Self.item(id) else { return nil }
        let s = state
        let label = tr(item.label)
        switch item {
        case .tv:
            let field = NSTextField(labelWithString: s.selectedDevice?.name ?? "")
            field.font = .systemFont(ofSize: 0)                   // the Touch Bar's own size
            field.textColor = .secondaryLabelColor
            field.lineBreakMode = .byTruncatingTail
            field.widthAnchor.constraint(lessThanOrEqualToConstant: 150).isActive = true
            field.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
            field.setAccessibilityLabel(field.stringValue)
            name = field
            tvName = field.stringValue
            let out = NSCustomTouchBarItem(identifier: id)
            out.view = field
            out.customizationLabel = label
            return out
        case .back: return key(id, "chevron.backward", label) { await s.pressTVKey(ATVKeyCode.back) }
        case .home: return key(id, "house", label) { await s.pressTVKey(ATVKeyCode.home) }
        case .play:
            return key(id, "playpause", label) {
                if s.panel == .casting { await s.togglePlayPause() } else { await s.pressTVKey(ATVKeyCode.mediaPlayPause) }
            }
        case .mute: return key(id, "speaker.slash", label) { await s.pressTVKey(ATVKeyCode.volumeMute) }
        case .volDown: return key(id, "speaker.minus", label) { await s.pressTVKey(ATVKeyCode.volumeDown) }
        case .volUp: return key(id, "speaker.plus", label) { await s.pressTVKey(ATVKeyCode.volumeUp) }
        case .power: return key(id, "power", label) { await s.pressTVKey(ATVKeyCode.power) }
        case .volume:
            let out = slider(id, label, max: 100) { [volumeDrag] v in Self.turn(volumeDrag, s, to: Int(v)) }
            out.minimumValueAccessory = NSSliderAccessory(image: NSImage(systemSymbolName: "speaker", accessibilityDescription: nil) ?? NSImage())
            out.maximumValueAccessory = NSSliderAccessory(image: NSImage(systemSymbolName: "speaker.wave.3", accessibilityDescription: nil) ?? NSImage())
            show(s.mainVolume, in: out)
            volume = out
            return out
        case .rewind:
            return key(id, "gobackward.30", trf("Back {n}s", ["n": "\(AppState.seekStep)"]), custom: label) { await s.seek(by: -AppState.seekStep) }
        case .forward:
            return key(id, "goforward.30", trf("Forward {n}s", ["n": "\(AppState.seekStep)"]), custom: label) { await s.seek(by: AppState.seekStep) }
        case .time:
            let out = slider(id, label, max: max(1, s.status.duration ?? 1)) { v in
                let now = s.status.elapsed ?? 0
                Task { await s.seek(by: Int((v - now).rounded())) }
            }
            out.slider.doubleValue = s.status.elapsed ?? 0
            out.slider.widthAnchor.constraint(greaterThanOrEqualToConstant: 240).isActive = true
            time = out
            return out
        case .castVolume:
            let pop = NSPopoverTouchBarItem(identifier: id)
            pop.collapsedRepresentationImage = NSImage(systemSymbolName: "speaker.wave.2", accessibilityDescription: label)
            pop.customizationLabel = label
            pop.showsCloseButton = true
            let inner = NSTouchBar()
            let vol = Self.identifier(.volume)
            let out = slider(vol, label, max: 100) { [volumeDrag] v in Self.turn(volumeDrag, s, to: Int(v)) }
            show(s.mainVolume, in: out)
            volume = out
            inner.defaultItemIdentifiers = [vol]
            inner.templateItems = [out]
            pop.popoverTouchBar = inner
            return pop
        case .pair:
            // the one main button of its bar: the only one in the accent colour
            let out = s.selectedDevice == nil
                ? button(id, "magnifyingglass", tr("Find devices"), title: true, custom: label) { s.startFinding(); await s.refresh() }
                : button(id, "dot.radiowaves.left.and.right", label, title: true, custom: label) { await s.startTVPairing() }
            (out.view as? NSButton)?.bezelColor = .controlAccentColor
            return out
        case .smallSpace, .flexibleSpace: return nil
        }
    }

    /// A key of the TV's remote: a symbol alone, off while the TV doesn't answer.
    private func key(_ id: NSTouchBarItem.Identifier, _ symbol: String, _ says: String, custom: String? = nil,
                     _ run: @escaping @MainActor () async -> Void) -> NSCustomTouchBarItem {
        let out = button(id, symbol, says, title: false, custom: custom ?? says, run)
        if let b = out.view as? NSButton {
            b.isEnabled = answers
            keys.add(b)
        }
        return out
    }

    /// `says`: what VoiceOver reads; shown beside the symbol when `title`.
    private func button(_ id: NSTouchBarItem.Identifier, _ symbol: String, _ says: String, title: Bool, custom: String,
                        _ run: @escaping @MainActor () async -> Void) -> NSCustomTouchBarItem {
        let item = NSCustomTouchBarItem(identifier: id)
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: says)
        let b: NSButton
        if title, let image { b = NSButton(title: says, image: image, target: nil, action: nil); b.imagePosition = .imageLeading }
        else if let image { b = NSButton(image: image, target: nil, action: nil) }
        else { b = NSButton(title: says, target: nil, action: nil) }
        let action = ClosureAction { Task { @MainActor in await run() } }
        b.target = action
        b.action = #selector(ClosureAction.fire)
        b.setAccessibilityLabel(says)
        b.toolTip = says
        objc_setAssociatedObject(b, &ClosureAction.key, action, .OBJC_ASSOCIATION_RETAIN)
        item.view = b
        item.customizationLabel = custom
        return item
    }

    /// Every report of the slider is a small move of its own, from the level shown.
    private static func turn(_ drag: VolumeDrag, _ s: AppState, to v: Int) {
        guard let shown = s.mainVolume.percent else { return }
        let tv = s.selectedDevice?.ip
        drag.go(to: v, of: tv, shown: shown, max: 100, read: { await s.freshMainVolume() }) { n in Task { await s.setMainVolume(n, for: tv) } }
        drag.end {}
    }

    private func slider(_ id: NSTouchBarItem.Identifier, _ says: String, max: Double,
                        _ changed: @escaping @MainActor (Double) -> Void) -> NSSliderTouchBarItem {
        let item = NSSliderTouchBarItem(identifier: id)
        item.slider.minValue = 0
        item.slider.maxValue = max
        item.slider.setAccessibilityLabel(says)
        item.customizationLabel = says
        let action = ClosureAction { [weak item] in
            guard let v = item?.slider.doubleValue else { return }
            MainActor.assumeIsolated { changed(v) }
        }
        item.target = action
        item.action = #selector(ClosureAction.fire)
        objc_setAssociatedObject(item, &ClosureAction.key, action, .OBJC_ASSOCIATION_RETAIN)
        return item
    }
}

/// A target for AppKit's target / action with a closure inside.
private final class ClosureAction: NSObject {
    nonisolated(unsafe) static var key = 0
    let run: () -> Void
    init(_ run: @escaping () -> Void) { self.run = run }
    @objc func fire() { run() }
}
