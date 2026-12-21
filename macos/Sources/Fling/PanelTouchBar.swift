// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import FlingKit

/// Port: the Touch Bar of MacBooks that have one, while the panel is open (public NSTouchBar:
/// macOS shows an app's bar only while the app is active and its window has the keys — the
/// panel takes them when it opens). On a Mac without a Touch Bar none of this shows anywhere.
///
///  remote:   [Back] [Home] [⏯] | [−] volume [+] | [Mute]            [Power]
///  casting:  [−30 s] [⏯] [+30 s] | time | [volume ▸]
///  unpaired: [Pair]  (no TV chosen: [Find devices], which looks for them again)
/// The volume is a slider when the TV says its level, else − / + keys. Power sits apart, at the
/// right end, so that it isn't touched by chance.
@MainActor
final class PanelTouchBar: NSObject, NSTouchBarDelegate {
    enum Mode: Equatable { case remote, casting, unpaired, noTV }

    private let state: AppState
    private let install: (NSTouchBar) -> Void
    private var mode: Mode?
    private var volumeSlider: Bool?
    private var watch: AnyCancellable?
    private weak var volume: NSSliderTouchBarItem?
    private weak var time: NSSliderTouchBarItem?

    static func mode(panel: PanelState, paired: Bool, hasTV: Bool) -> Mode {
        if panel == .casting { return .casting }
        if !hasTV { return .noTV }
        return paired ? .remote : .unpaired
    }

    init(state: AppState, install: @escaping (NSTouchBar) -> Void) {
        self.state = state
        self.install = install
        super.init()
        watch = state.objectWillChange.debounce(for: .milliseconds(150), scheduler: RunLoop.main)
            .sink { [weak self] _ in self?.refresh() }
        refresh()
    }

    /// A new bar when what it shows changes; else only the sliders move.
    func refresh() {
        let m = Self.mode(panel: state.panel, paired: state.tvPaired, hasTV: state.selectedDevice != nil)
        let v = state.mainVolume
        let slider = v != .keys                            // port: the main volume, as the panel's
        if m != mode || slider != volumeSlider {
            mode = m
            volumeSlider = slider
            install(make())
            return
        }
        if let item = volume, !item.slider.isHighlighted { show(v, in: item) }
        if let t = time, let d = state.status.duration, d > 0, !t.slider.isHighlighted {
            t.slider.maxValue = d
            t.slider.doubleValue = state.status.elapsed ?? 0
        }
    }

    /// "…" and nothing to drag until the level is known.
    private func show(_ v: MainVolume, in item: NSSliderTouchBarItem) {
        item.slider.isEnabled = v.percent != nil
        item.label = v == .waiting ? "…" : tr("Volume")
        item.slider.doubleValue = Double(v.percent ?? 0)
    }

    // MARK: the bar

    private enum ID {
        static let back = NSTouchBarItem.Identifier("fling.back"), home = NSTouchBarItem.Identifier("fling.home")
        static let play = NSTouchBarItem.Identifier("fling.play"), mute = NSTouchBarItem.Identifier("fling.mute")
        static let volDown = NSTouchBarItem.Identifier("fling.voldown"), volUp = NSTouchBarItem.Identifier("fling.volup")
        static let volume = NSTouchBarItem.Identifier("fling.volume"), power = NSTouchBarItem.Identifier("fling.power")
        static let rewind = NSTouchBarItem.Identifier("fling.rewind"), forward = NSTouchBarItem.Identifier("fling.forward")
        static let time = NSTouchBarItem.Identifier("fling.time"), castVolume = NSTouchBarItem.Identifier("fling.castvolume")
        static let pair = NSTouchBarItem.Identifier("fling.pair")
    }

    /// The items for the current mode (Mode as the panel shows it).
    var identifiers: [NSTouchBarItem.Identifier] {
        let vol: [NSTouchBarItem.Identifier] = volumeSlider == true ? [ID.volume] : [ID.volDown, ID.volUp]
        switch mode ?? .noTV {
        case .remote:
            return [ID.back, ID.home, ID.play, .fixedSpaceSmall] + vol + [ID.mute, .flexibleSpace, ID.power]
        case .casting: return [ID.rewind, ID.play, ID.forward, .fixedSpaceSmall, ID.time] + (volumeSlider == true ? [ID.castVolume] : vol)
        case .unpaired, .noTV: return [ID.pair]
        }
    }

    func make() -> NSTouchBar {
        let bar = NSTouchBar()
        bar.delegate = self
        bar.defaultItemIdentifiers = identifiers
        return bar
    }

    func touchBar(_ touchBar: NSTouchBar, makeItemForIdentifier id: NSTouchBarItem.Identifier) -> NSTouchBarItem? {
        let s = state
        switch id {
        case ID.back: return button(id, "chevron.backward", tr("Back")) { await s.pressTVKey(ATVKeyCode.back) }
        case ID.home: return button(id, "house", tr("Home")) { await s.pressTVKey(ATVKeyCode.home) }
        case ID.play:
            return button(id, "playpause", nil, help: tr("Play / Pause")) {
                if s.panel == .casting { await s.togglePlayPause() } else { await s.pressTVKey(ATVKeyCode.mediaPlayPause) }
            }
        case ID.mute: return button(id, "speaker.slash", nil, help: tr("Mute")) { await s.pressTVKey(ATVKeyCode.volumeMute) }
        case ID.volDown: return button(id, "speaker.minus", nil, help: tr("Volume down")) { await s.pressTVKey(ATVKeyCode.volumeDown) }
        case ID.volUp: return button(id, "speaker.plus", nil, help: tr("Volume up")) { await s.pressTVKey(ATVKeyCode.volumeUp) }
        case ID.power:
            let item = button(id, "power", nil, help: tr("Power")) { await s.pressTVKey(ATVKeyCode.power) }
            (item.view as? NSButton)?.bezelColor = NSColor.systemRed.withAlphaComponent(0.55)
            return item
        case ID.volume:
            let item = slider(id, tr("Volume"), max: 100) { v in Task { await s.setMainVolume(Int(v)) } }
            show(s.mainVolume, in: item)
            volume = item
            return item
        case ID.rewind:
            return button(id, "gobackward.30", nil, help: tr("Back \(AppState.seekStep)s")) {
                await s.seek(by: -AppState.seekStep)
            }
        case ID.forward:
            return button(id, "goforward.30", nil, help: tr("Forward \(AppState.seekStep)s")) {
                await s.seek(by: AppState.seekStep)
            }
        case ID.time:
            let item = slider(id, nil, max: max(1, s.status.duration ?? 1)) { v in
                let now = s.status.elapsed ?? 0
                Task { await s.seek(by: Int((v - now).rounded())) }
            }
            item.slider.doubleValue = s.status.elapsed ?? 0
            item.slider.widthAnchor.constraint(greaterThanOrEqualToConstant: 260).isActive = true
            time = item
            return item
        case ID.castVolume:
            let pop = NSPopoverTouchBarItem(identifier: id)
            pop.collapsedRepresentationImage = NSImage(systemSymbolName: "speaker.wave.2", accessibilityDescription: tr("Volume"))
            pop.customizationLabel = tr("Volume")
            let inner = NSTouchBar()
            let item = slider(ID.volume, tr("Volume"), max: 100) { v in Task { await s.setMainVolume(Int(v)) } }
            show(s.mainVolume, in: item)
            volume = item
            inner.defaultItemIdentifiers = [ID.volume]
            inner.templateItems = [item]
            pop.popoverTouchBar = inner
            return pop
        case ID.pair:
            if s.selectedDevice == nil {
                return button(id, "magnifyingglass", tr("Find devices")) { s.startFinding(); await s.refresh() }
            }
            return button(id, "dot.radiowaves.left.and.right", tr("Pair")) { await s.startTVPairing() }
        default: return nil
        }
    }

    private func button(_ id: NSTouchBarItem.Identifier, _ symbol: String, _ title: String?, help: String? = nil,
                        _ run: @escaping @MainActor () async -> Void) -> NSCustomTouchBarItem {
        let item = NSCustomTouchBarItem(identifier: id)
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: help ?? title)
        let b: NSButton
        if let title, let image { b = NSButton(title: title, image: image, target: nil, action: nil); b.imagePosition = .imageLeading }
        else if let image { b = NSButton(image: image, target: nil, action: nil) }
        else { b = NSButton(title: title ?? "", target: nil, action: nil) }
        let action = ClosureAction { Task { @MainActor in await run() } }
        b.target = action
        b.action = #selector(ClosureAction.fire)
        objc_setAssociatedObject(b, &ClosureAction.key, action, .OBJC_ASSOCIATION_RETAIN)
        item.view = b
        item.customizationLabel = help ?? title ?? ""
        return item
    }

    private func slider(_ id: NSTouchBarItem.Identifier, _ label: String?, max: Double,
                        _ changed: @escaping @MainActor (Double) -> Void) -> NSSliderTouchBarItem {
        let item = NSSliderTouchBarItem(identifier: id)
        if let label { item.label = label }
        item.slider.minValue = 0
        item.slider.maxValue = max
        item.customizationLabel = label ?? ""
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
