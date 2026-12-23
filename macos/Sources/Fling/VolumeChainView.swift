// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import AppKit
import FlingKit

/// Port: the remote's volume block — one main control for the device that really sets the
/// loudness (`AppState.audioChain`): a slider when its level is known, else − 🔇 +. The others
/// (the box's own level under a receiver or TV) are a line under it, "<box> volume: 100%",
/// that opens a slider; it opens by itself only while a box is below its top, and then stays
/// as it was opened or closed until another TV is chosen. A speaker or soundbar whose volume
/// is fixed (optical without HDMI-CEC) gets a plain line and only 🔇: the volume is set on it.
struct VolumeChainView: View {
    @ObservedObject var state: AppState
    /// The person opened / closed the others' line; nil: `AudioChain.autoOpen` decides.
    @State private var othersOpen: Bool?
    /// "Even out" was pressed and the box is on its way to its top: once only (a second press
    /// would lower the main device again from the box's old level).
    @State private var evening = false

    var body: some View {
        let chain = state.audioChain
        VStack(alignment: .leading, spacing: 0) {
            if let main = chain.main {
                if !chain.mainIsOnScreen {
                    Text(verbatim: VolumeText.title(main))
                        .font(.system(size: 10.5, weight: .medium))
                        .foregroundStyle(.secondary)
                        .lineLimit(1).help(VolumeText.title(main))
                        .padding(.horizontal, 14).padding(.top, 8)
                }
                if chain.waiting {
                    VolumeWaitRow().padding(.top, 8).padding(.bottom, 4)
                } else if main.fixed {
                    fixedRow(main)
                } else if main.known {
                    HopSliderRow(state: state, hop: main)
                } else {
                    keys(for: main, onScreen: chain.mainIsOnScreen)
                }
                if !chain.others.isEmpty { others(chain) }
            }
        }
        .onReceive(state.$selectedDevice.map { $0?.ip }.removeDuplicates()) { _ in othersOpen = nil; evening = false }
        .onChange(of: chain.hop(.box)?.low ?? false) { _, low in if !low { evening = false } }
        // a TV / receiver behind the box over its own network remote: its level, read while shown
        .task(id: chain.hops.compactMap(\.host).joined(separator: ",")) {
            guard chain.hops.contains(where: { $0.host != nil }) else { return }
            await state.watchNetworkHops()
        }
        .onDisappear { state.leaveNetworkHops() }
    }

    /// The volume is set on the speaker / soundbar itself: say so, keep 🔇.
    private func fixedRow(_ hop: AudioChain.Hop) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "hifispeaker")
                .font(.system(size: 11))
                .foregroundStyle(.secondary)
            Text(verbatim: VolumeText.fixedLine(hop))
                .font(.system(size: 11))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            HopKeyPill(symbol: "speaker.slash", label: "Mute", state: state, hop: hop, code: ATVKeyCode.volumeMute)
                .frame(width: 84)
        }
        .padding(.horizontal, 14).padding(.top, 8).padding(.bottom, 4)
    }

    private func keys(for hop: AudioChain.Hop, onScreen: Bool) -> some View {
        HStack(spacing: 5) {
            HopKeyPill(symbol: "speaker.minus", label: "Vol −", state: state, hop: hop, code: ATVKeyCode.volumeDown)
            HopKeyPill(symbol: "speaker.slash", label: "Mute", state: state, hop: hop, code: ATVKeyCode.volumeMute)
            HopKeyPill(symbol: "speaker.plus", label: "Vol +", state: state, hop: hop, code: ATVKeyCode.volumeUp)
        }
        .help(VolumeText.keysHelp(hop, onScreen: onScreen))
        .padding(.horizontal, 12).padding(.top, 8).padding(.bottom, 4)
    }

    @ViewBuilder private func others(_ chain: AudioChain) -> some View {
        let open = othersOpen ?? chain.autoOpen
        ForEach(Array(chain.others.enumerated()), id: \.offset) { _, hop in
            if hop.readOnly {
                readOnlyRow(hop)
            } else {
            HStack(spacing: 6) {
                Button {
                    animate(.easeOut(duration: 0.15)) { othersOpen = !open }
                } label: {
                    HStack(spacing: 4) {
                        Image(systemName: "chevron.forward")
                            .font(.system(size: 8, weight: .semibold))
                            .rotationEffect(.degrees(open ? 90 : 0))
                        Text(verbatim: VolumeText.line(hop))
                            .font(.system(size: 10.5).monospacedDigit())
                            .multilineTextAlignment(.leading).fixedSize(horizontal: false, vertical: true)   // the level is at its end
                        Spacer(minLength: 0)
                    }
                    .foregroundStyle(.secondary)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityValue(open ? VolumeText.shown : VolumeText.hidden)
                if !evening, let main = chain.main,
                   let plan = VolumeEvenOut.plan(main: main, box: hop,
                                                 mainNow: main.via == .device ? state.tvVolumeTarget : nil) {
                    Button(VolumeText.evenOut) { evenOut(main: main, box: hop, plan) }
                        .buttonStyle(LookLinkStyle())
                        .font(.system(size: 10.5))
                        .help(VolumeText.evenOutHelp(hop))
                }
            }
            .padding(.horizontal, 14).padding(.top, 6)
            if open, hop.known {
                HopSliderRow(state: state, hop: hop)
            }
            }
        }
    }

    /// The main device down by as much as the box is below its top, then the box to its top:
    /// the same loudness, one slider from now on, never louder on the way.
    private func evenOut(main: AudioChain.Hop, box: AudioChain.Hop, _ plan: VolumeEvenOut.Plan) {
        evening = true
        Task { @MainActor in await state.evenOut(main: main, box: box, plan) }   // the box only if still chosen
    }

    /// A TV behind the box whose level is only read ("Samsung TV: 8%"), and "Allow control…"
    /// when it can be allowed (its own pairing: the TV asks; then it gets the slider).
    private func readOnlyRow(_ hop: AudioChain.Hop) -> some View {
        HStack(spacing: 6) {
            Text(verbatim: VolumeText.readOnlyLine(hop))
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 4)
            if state.askingToAllow(hop) {
                Text(verbatim: VolumeText.pressAllow)
                    .font(.system(size: 10.5))
                    .foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            } else if state.canAllowControl(hop) {
                Button(VolumeText.allowControl) { state.allowControl(of: hop) }
                    .buttonStyle(LookLinkStyle())
                    .font(.system(size: 10.5))
                    .help(VolumeText.allowControlHelp)
            }
        }
        .padding(.horizontal, 14).padding(.top, 6)
    }
}

/// The level isn't known yet: a track with no knob and "…", nothing to drag.
struct VolumeWaitRow: View {
    var body: some View {
        HStack(spacing: 9) {
            Image(systemName: "speaker.wave.2.fill")
                .font(.system(size: 10.5))
                .foregroundStyle(.secondary)
                .frame(width: 15, height: 15)
            Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
            Text(verbatim: "…")
                .font(.system(size: 10.5))
                .foregroundStyle(.tertiary)
                .frame(width: 32, alignment: .trailing)
        }
        .padding(.horizontal, 14)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(tr("Volume"))
        .accessibilityValue("…")
    }
}

/// − / 🔇 / + of one hop: the chosen device's keys, or the TV's / receiver's own network remote.
private struct HopKeyPill: View {
    let symbol: String
    let label: String
    @ObservedObject var state: AppState
    let hop: AudioChain.Hop
    let code: Int32
    @State private var hovering = false

    var body: some View {
        Button {
            Task { await state.volumeKey(of: hop, code) }
        } label: {
            HStack(spacing: 4) {
                Image(systemName: symbol).font(.system(size: 10))
                Text(tr(label)).font(.system(size: 11))
            }
            .frame(maxWidth: .infinity)
            .padding(.vertical, 5)
            .modifier(PillFace(hovering: hovering, radius: 5))      // the keys' look (PanelLookUI.swift)
        }
        .buttonStyle(KeyPressStyle())
        .onHover { hovering = $0 }
    }
}

/// A slider of one hop: mute on the speaker, the level in percent beside it.
private struct HopSliderRow: View {
    @ObservedObject var state: AppState
    let hop: AudioChain.Hop
    @State private var dragValue: Int?
    @StateObject private var rise = GentleRise()

    private var muted: Bool { state.isMuted(hop) }
    private var shown: Int { dragValue ?? (hop.via == .device ? state.tvVolumeTarget : nil) ?? hop.level }
    private func pct(_ v: Int) -> Int { Int((100 * Double(v) / Double(max(hop.max, 1))).rounded()) }

    var body: some View {
        HStack(spacing: 9) {
            Button {
                Task { await state.volumeKey(of: hop, ATVKeyCode.volumeMute) }
            } label: {
                Image(systemName: muted || shown == 0 ? "speaker.slash.fill" : "speaker.wave.2.fill")
                    .font(.system(size: 10.5))
                    .foregroundStyle(muted ? Color.orange : Color.secondary)
                    .frame(width: 15, height: 15)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help(tr("Sound: click to mute / unmute"))
            .accessibilityLabel(VolumeText.mute).accessibilityAddTraits(muted ? .isSelected : [])

            StepSlider(value: shown, max: hop.max, name: VolumeText.title(hop),
                       label: { "\(pct($0))%" },
                       onChange: { v in
                           dragValue = v                  // the knob follows the hand; the device gets louder in steps
                           rise.go(to: v, from: hop.level, max: hop.max) { [state, hop] in state.setVolume(of: hop, to: $0) }
                       },
                       onEnd: { rise.end { dragValue = nil } })
                .opacity(muted ? 0.45 : 1)

            Text(verbatim: "\(pct(shown))%")
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.tertiary)
                .frame(width: 32, alignment: .trailing)
                .accessibilityHidden(true)
        }
        .help(VolumeText.title(hop))
        .padding(.horizontal, 14).padding(.top, 8).padding(.bottom, 4)
    }
}

/// A slider's level on its way to the device: quieter at once, louder at most 4 % every 90 ms
/// (VolumeRise), so a quick drag to the right never blasts the room.
@MainActor
final class GentleRise: ObservableObject {
    private var target = 0
    private var sent: Int?
    private var task: Task<Void, Never>?
    private var whenDone: (() -> Void)?

    /// `from`: the device's level when nothing was sent yet in this drag.
    func go(to v: Int, from current: Int, max: Int, send: @escaping (Int) -> Void) {
        target = v
        whenDone = nil
        let base = sent ?? current
        if v <= base {
            task?.cancel(); task = nil
            sent = v
            send(v)
            return
        }
        sent = base
        guard task == nil else { return }               // the running rise takes the new target
        task = Task { [weak self] in
            while let self, !Task.isCancelled {
                let s = self.sent ?? base
                let n = VolumeRise.next(sent: s, target: self.target, max: max)
                guard n != s else { break }
                self.sent = n
                send(n)
                guard n < self.target else { break }
                try? await Task.sleep(for: VolumeRise.interval)
            }
            guard let self, !Task.isCancelled else { return }
            self.task = nil
            self.finish()
        }
    }

    /// The hand let go: `done` once the level is there (the knob stays on it until then).
    func end(_ done: @escaping () -> Void) {
        whenDone = done
        if task == nil { finish() }
    }

    private func finish() {
        guard let done = whenDone else { return }
        whenDone = nil
        sent = nil
        done()
    }
}

/// Port: a volume slider that behaves like the system's (`VolumeStep`): the handle is grabbed
/// and dragged, a click away from it moves one step of 5 % toward the click (never to it — a
/// stray click must not blast the volume), the level shows over the handle while dragging, a
/// tick on the trackpad on every 5 %, and VoiceOver can read and move it.
struct StepSlider: View {
    /// On the device's own scale, 0…max.
    let value: Int
    let max: Int
    let name: String
    let label: (Int) -> String
    let onChange: (Int) -> Void
    let onEnd: () -> Void

    @State private var dragging = false
    @State private var start: CGFloat?           // where the click went down; nil: no click
    @State private var grabbed = false           // following the pointer (on the handle, or moved)
    @Environment(\.layoutDirection) private var direction
    private let knob: CGFloat = 11

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let frac = CGFloat(Swift.min(1, Swift.max(0, Double(value) / Double(Swift.max(max, 1)))))
            let x = Swift.min(Swift.max(0, w * frac - knob / 2), w - knob)
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
                Capsule().fill(Color.accentColor)
                    .frame(width: Swift.max(0, w * frac), height: 3)
                Circle().fill(.white)
                    .frame(width: knob, height: knob)
                    .shadow(color: .black.opacity(0.4), radius: 1, y: 0.5)
                    .scaleEffect(dragging ? 1.15 : 1)
                    .offset(x: x)
                if dragging {
                    Text(verbatim: label(value))
                        .font(.system(size: 10, weight: .semibold).monospacedDigit())
                        .padding(.horizontal, 5).padding(.vertical, 1.5)
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 4))
                        .overlay(RoundedRectangle(cornerRadius: 4).stroke(Color.primary.opacity(0.12), lineWidth: 0.5))
                        .fixedSize()
                        .frame(width: 40)
                        .offset(x: x + knob / 2 - 20, y: -17)
                        .allowsHitTesting(false)
                        .transition(.opacity)
                }
            }
            .frame(height: knob)
            .contentShape(Rectangle().inset(by: -6))
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { g in
                        let centre = x + knob / 2, turned = direction == .rightToLeft
                        let from = RightToLeft.along(g.startLocation.x, width: w, turned: turned)
                        let at = RightToLeft.along(g.location.x, width: w, turned: turned)
                        if start == nil {
                            start = from
                            grabbed = !VolumeStep.isStep(distance: Double(from - centre), handle: Double(knob))
                        }
                        if !grabbed, abs(at - (start ?? 0)) > 3 { grabbed = true }
                        guard grabbed else { return }
                        if !dragging { animate(.easeOut(duration: 0.1)) { dragging = true } }
                        let f = Swift.min(1, Swift.max(0, at / Swift.max(w, 1)))
                        apply(Int((Double(f) * Double(max)).rounded()))
                    }
                    .onEnded { _ in
                        if !grabbed, let s = start {          // a click away from the handle: one step
                            apply(VolumeStep.next(level: value, max: max, up: s > x + knob / 2))
                        }
                        start = nil
                        grabbed = false
                        animate(.easeOut(duration: 0.15)) { dragging = false }
                        onEnd()
                    }
            )
        }
        .frame(height: knob)
        // VoiceOver: a slider as macOS's own; a drawn shape gets no role. One step at a time, as a click.
        .accessibilityRepresentation {
            Slider(value: Binding(get: { Double(value) }, set: { v in
                guard Int(v.rounded()) != value else { return }
                apply(VolumeStep.next(level: value, max: max, up: v > Double(value))); onEnd()
            }), in: 0...Double(Swift.max(max, 1))) { Text(verbatim: name) }
            .accessibilityValue(label(value))
        }
    }

    private func apply(_ v: Int) {
        let n = Swift.min(max, Swift.max(0, v))
        guard n != value else { return }
        if VolumeStep.ticks(from: value, to: n, max: max) {
            NSHapticFeedbackManager.defaultPerformer.perform(.alignment, performanceTime: .now)
        }
        onChange(n)
    }
}

/// The volume block's words, English / Russian (Lang), with the devices' own names.
enum VolumeText {
    /// The Russian words are here; the other languages' are in the common tables, under the English ones.
    private static func w(_ en: String, _ ru: String, _ values: [String: String] = [:]) -> String {
        Template.fill(Lang.isRussian ? ru : tr(en), values)
    }

    /// A hop's name: its own, else "TV LG" / "Sound system Denon", else what it is; with the
    /// output the sound leaves by: "Demo Speaker (Bluetooth)", "Soundbar (optical)", "HDMI ARC".
    static func title(_ hop: AudioChain.Hop) -> String {
        let port = hop.port.flatMap(portWord)
        if let n = hop.name, !n.isEmpty { return port.map { "\(n) (\($0))" } ?? n }
        if hop.kind == .speaker, let p = hop.port { return speakerWord(p) }
        let what: String
        switch hop.kind {
        case .tv: what = w("TV", "Телевизор")
        case .receiver: what = w("Sound system", "Звуковая система")
        case .box: what = w("Box", "Приставка")
        case .itself, .speaker: what = w("TV", "Телевизор")
        }
        if hop.kind == .receiver, hop.maker == nil, let port { return port }     // "HDMI ARC"
        let named = hop.maker.map { "\(what) \($0)" } ?? what
        return port.map { "\(named) (\($0))" } ?? named
    }

    /// The output in a word, nil: not worth saying (HDMI to the TV, the set's own speakers).
    static func portWord(_ p: AudioOutput.Port) -> String? {
        switch p {
        case .bluetooth: return "Bluetooth"
        case .usb: return "USB"
        case .optical: return w("optical", "оптика")
        case .line: return w("line out", "линейный выход")
        case .headphones: return w("headphones", "наушники")
        case .hdmiARC: return "HDMI ARC"
        case .hdmiEARC: return "HDMI eARC"
        case .hdmi, .speaker, .other: return nil
        }
    }

    /// A speaker with no name of its own, by its output.
    static func speakerWord(_ p: AudioOutput.Port) -> String {
        switch p {
        case .bluetooth: return w("Bluetooth speaker", "Bluetooth-колонка")
        case .usb: return w("USB audio", "USB-аудио")
        case .optical: return w("Soundbar (optical)", "Саундбар (оптика)")
        case .line: return w("Speakers (line out)", "Колонки (линейный выход)")
        case .headphones: return w("Headphones", "Наушники")
        case .hdmiARC: return "HDMI ARC"
        case .hdmiEARC: return "HDMI eARC"
        case .hdmi: return "HDMI"
        case .speaker, .other: return w("Speakers", "Динамики")
        }
    }

    /// A fixed-volume output: the volume is set on the speaker / soundbar itself.
    static func fixedLine(_ hop: AudioChain.Hop) -> String {
        if let n = hop.name, !n.isEmpty {
            return w("The volume is set on {name} itself", "Громкость меняется на самом устройстве: {name}", ["name": n])
        }
        return w("The volume is set on the speaker or soundbar itself", "Громкость меняется на самой колонке или саундбаре")
    }

    static var evenOut: String { w("Even out", "Выровнять") }

    static func evenOutHelp(_ hop: AudioChain.Hop) -> String {
        w("{name} is below its top, so it is quieter. Even out: {name} to its top and the main volume down by as much — the room sounds the same.",
          "{name} не на максимуме, поэтому звук тише. Выровнять: {name} на максимум, а главная громкость тише на столько же — громкость в комнате не изменится.",
          ["name": title(hop)])
    }

    /// "<box> volume: 60%".
    static func line(_ hop: AudioChain.Hop) -> String {
        let n = title(hop)
        guard hop.known else { return w("{name} volume", "Громкость: {name}", ["name": n]) }
        return w("{name} volume: {n}%", "Громкость {name}: {n}%", ["name": n, "n": "\(hop.percent)"])
    }

    static func keysHelp(_ hop: AudioChain.Hop, onScreen: Bool) -> String {
        let n = title(hop)
        if onScreen || (hop.kind == .speaker && hop.via != .network) { return w("{name} volume", "Громкость: {name}", ["name": n]) }
        if hop.via == .network {
            return w("{name} volume: over the network, its own remote", "Громкость {name}: по сети, через его собственный пульт", ["name": n])
        }
        return w("{name} volume: the keys go over HDMI-CEC", "Громкость {name}: кнопки идут через HDMI-CEC", ["name": n])
    }

    /// A TV behind the box whose level is only read: "Samsung TV: 8%".
    static func readOnlyLine(_ hop: AudioChain.Hop) -> String {
        let n = title(hop)
        return hop.known ? "\(n): \(hop.percent)%" : n
    }

    static var allowControl: String { w("Allow control…", "Разрешить управление…") }
    static var allowControlHelp: String {
        w("The TV asks whether FlingPort may control it; after Allow its volume is set from here",
          "Телевизор спросит, можно ли FlingPort им управлять; после «Разрешить» его громкость меняется отсюда")
    }
    static var pressAllow: String { w("Press Allow on the TV", "Нажмите «Разрешить» на телевизоре") }

    static var mute: String { w("Mute", "Без звука") }
    static var shown: String { w("shown", "открыто") }
    static var hidden: String { w("hidden", "скрыто") }
}
