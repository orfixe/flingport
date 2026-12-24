// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: the panel's mini view (the PC's layout "B", `MiniPanel` decides what is in it): what
/// plays or the browser's tab, one row of keys with play / pause at the centre, the volume in one
/// line, and a foot with the TV, LIVE, the menu and the way back to the whole panel.
/// The look is the Mac's: the keys of Settings → Panel, system fonts and menus.
struct MiniPanelView: View {
    @ObservedObject var state: AppState
    let expand: () -> Void
    @ObservedObject private var adb = ADBGlue.shared
    @ObservedObject private var queue = PortServices.shared.queue
    @ObservedObject private var portSettings = PortSettings.shared
    @State private var anchor = AnchorView.Box()
    /// The tab card closed with its ✕: hidden until the browser shows another page.
    @State private var closedTab: String?
    @State private var reportedAt = Date()
    @State private var dragLevel: Int?
    @State private var levelTask: Task<Void, Never>?
    @StateObject private var drag = VolumeDrag()

    private var casting: Bool { state.panel == .casting }
    /// Something plays: a cast, or what ADB sees on the TV.
    private var playing: Bool { casting || adb.nowPlaying.isLive }
    private var hasQueue: Bool { casting && queue.isActive && queue.count > 1 }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if playing { nowPlaying } else { tabCard }
            if playing { playingKeys } else { idleKeys }
            volume
            trouble
            Divider().opacity(0.6)
            // the keyboard drives the TV from this view too
            if state.selectedDevice != nil { KeyboardRow(short: true) }
            foot
        }
        .padding(.horizontal, 12).padding(.top, 10).padding(.bottom, 8)
        .frame(width: MiniPanel.width)
        .onChange(of: state.status) { _, _ in reportedAt = Date() }
    }

    // MARK: - what plays

    private var title: String {
        if casting { return state.status.title ?? tr("Playing") }
        return adb.nowPlaying.title ?? tr("Playing")
    }

    private var subtitle: String {
        if casting { return host ?? "" }
        return adb.nowPlaying.artist ?? adb.nowPlaying.package.map(TVApp.displayName(forPackage:)) ?? ""
    }

    private var host: String? {
        guard let raw = state.tab?.url, let h = URL(string: raw)?.host else { return nil }
        return h.replacingOccurrences(of: "www.", with: "")
    }

    private var isPlaying: Bool { casting ? state.status.isPlaying : adb.nowPlaying.state == .playing }

    private func position(_ now: Date) -> (at: TimeInterval?, length: TimeInterval?) {
        if casting {
            return (NowPlayingCard.position(elapsed: state.status.elapsed, duration: state.status.duration,
                                            playing: state.status.isPlaying, reportedAt: reportedAt, now: now),
                    state.status.duration)
        }
        return (adb.nowPlaying.position(now: now), adb.nowPlaying.duration)
    }

    private var nowPlaying: some View {
        HStack(alignment: .top, spacing: 9) {
            Artwork(url: casting ? state.tab?.thumbnailURL : adb.nowPlaying.artwork, height: 54)
                .frame(width: 96)
                .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(verbatim: title).font(.system(size: 12, weight: .semibold)).lineLimit(1).truncationMode(.tail)
                    .help(title)
                Text(verbatim: subtitle).font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(1)
                    .help(subtitle)
                Spacer(minLength: 0)
                TimelineView(.periodic(from: .now, by: 1)) { ctx in
                    let p = position(ctx.date)
                    HStack(spacing: 6) {
                        SlimProgress(value: MiniPanel.progress(position: p.at, duration: p.length) ?? 0)
                        if let left = MiniPanel.left(position: p.at, duration: p.length) {
                            Text(verbatim: RightToLeft.kept(left)).font(.system(size: 10).monospacedDigit()).foregroundStyle(.secondary)
                                .fixedSize()
                        }
                    }
                }
                .environment(\.layoutDirection, .leftToRight)
                .padding(.bottom, 2)
            }
            .frame(height: 54)
        }
    }

    // MARK: - the browser's tab

    private var tabShown: Bool {
        portSettings.showTabs && state.tab != nil && closedTab != state.tab?.url
    }

    private var tabCard: some View {
        VStack(alignment: .leading, spacing: 7) {
            if tabShown, let tab = state.tab {
                HStack(alignment: .top, spacing: 6) {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(verbatim: tab.title.nilIfEmpty ?? tr("No page open"))
                            .font(.system(size: 12, weight: .semibold)).lineLimit(1).truncationMode(.tail)
                            .help(tab.title)
                        Text(verbatim: host ?? "—").font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(1)
                    }
                    Spacer(minLength: 4)
                    Button { closedTab = tab.url } label: {
                        Image(systemName: "xmark").font(.system(size: 9, weight: .bold)).foregroundStyle(.secondary)
                            .frame(width: 18, height: 18).contentShape(Rectangle())
                    }
                    .roomy(HitTarget.room(18), HitTarget.room(18))
                    .help(tr("Hide this page")).accessibilityLabel(tr("Hide this page"))
                }
            }
            HStack(spacing: 6) {
                if tabShown {
                    wordKey("Tab to the TV", "play.rectangle.on.rectangle",
                            enabled: state.panel == .idleCastable && !state.castInFlight) {
                        await state.castCurrentTab()
                    }
                } else if state.takesFiles {
                    // no page to send: a file from the Mac, straight to the choice (as on the PC)
                    wordKey("File to TV", "doc", enabled: state.selectedDevice != nil && !state.castInFlight) {
                        PortServices.shared.pickFiles()
                    }
                    .help(tr("Choose videos, music or photos"))
                }
                wordKey("Link to the TV", "link", enabled: !state.castInFlight) {
                    await PortServices.shared.castClipboard()
                }
            }
        }
    }

    private func wordKey(_ title: String, _ symbol: String, enabled: Bool, _ action: @escaping () async -> Void) -> some View {
        MiniWordKey(title: tr(title), symbol: symbol, action: action)
            .disabled(!enabled).opacity(enabled ? 1 : 0.45)
    }

    // MARK: - keys

    private var playingKeys: some View {
        let groups = MiniPanel.playingKeys(queue: hasQueue)
        // the side groups are as wide as each other: the middle one's middle key is at the centre
        return HStack(spacing: 0) {
            group(groups[0])
            Spacer(minLength: 12)
            group(groups[1]).environment(\.layoutDirection, .leftToRight)       // back is on the left in Arabic too
            Spacer(minLength: 12)
            group(groups[2])
        }
    }

    private func group(_ keys: [MiniPanel.Key]) -> some View {
        HStack(spacing: 5) { ForEach(Array(keys.enumerated()), id: \.offset) { _, k in key(k) } }
    }

    private var idleKeys: some View {
        // Back, Home, Power by name when all three fit beside their pictures; a long one takes a little from the others
        let words = MiniPanel.idleKeys.map { tr(name($0)) }
        let named = WordRoom.row(words, size: 10.5, weight: .medium, least: 0, gap: 6 + MiniKey.besideWord,
                                 room: MiniPanel.width - 24 - MiniKey.besideWord)
        return HStack(spacing: 6) {
            ForEach(Array(MiniPanel.idleKeys.enumerated()), id: \.offset) { i, k in
                MiniKey(symbol: symbol(k), help: words[i], word: named ? words[i] : nil, size: 28, wide: true, danger: k == .power) { await press(k) }
            }
        }
    }

    private func key(_ k: MiniPanel.Key) -> some View {
        MiniKey(symbol: symbol(k), help: tr(name(k)), size: k == .playPause ? 36 : 28,
                accented: k == .playPause, danger: k == .power) { await press(k) }
    }

    private func symbol(_ k: MiniPanel.Key) -> String {
        switch k {
        case .back: return "arrow.uturn.backward"
        case .home: return "house"
        case .rewind: return casting ? "gobackward.\(AppState.seekStep)" : "backward.fill"
        case .playPause: return isPlaying ? "pause.fill" : "play.fill"
        case .forward: return casting ? "goforward.\(AppState.seekStep)" : "forward.fill"
        case .stop: return "stop.fill"
        case .next: return "forward.end.fill"
        case .power: return "power"
        }
    }

    private func name(_ k: MiniPanel.Key) -> String {
        switch k {
        case .back: return "Back"
        case .home: return "Home"
        case .rewind: return "Rewind"
        case .playPause: return isPlaying ? "Pause" : "Play"
        case .forward: return "Fast-forward"
        case .stop: return "Stop"
        case .next: return "Next"
        case .power: return "Power"
        }
    }

    private func press(_ k: MiniPanel.Key) async {
        switch k {
        case .back: await key(ATVKeyCode.back)
        case .home: await key(ATVKeyCode.home)
        case .power: await state.pressPowerKey()
        case .rewind: if casting { await state.seek(by: -AppState.seekStep) } else { await key(TVKey.rewind) }
        case .forward: if casting { await state.seek(by: AppState.seekStep) } else { await key(TVKey.fastForward) }
        case .playPause: if casting { await state.togglePlayPause() } else { await key(ATVKeyCode.mediaPlayPause) }
        case .stop: await stop()
        case .next: queue.next()
        }
    }

    /// A key of the remote: not sent into the void when the remote isn't paired (the panel says so).
    private func key(_ code: Int32) async {
        if state.tvPaired { await state.pressTVKey(code) } else { await state.pressTVKeyUnpaired(code) }
    }

    private func stop() async {
        if casting { await state.stopCasting() } else { await key(TVKey.stop) }
    }

    // MARK: - the volume, one line

    @ViewBuilder private var volume: some View {
        switch state.mainVolume {
        case .level(let level):
            let shown = dragLevel ?? level
            HStack(spacing: 8) {
                Button { Task { await key(ATVKeyCode.volumeMute) } } label: {
                    Image(systemName: state.mainMuted == true || shown == 0 ? "speaker.slash.fill" : "speaker.wave.2.fill")
                        .font(.system(size: 10.5)).foregroundStyle(state.mainMuted == true ? Color.orange : Color.secondary)
                        .frame(width: 15, height: 15).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .help(tr("Sound: click to mute / unmute")).accessibilityLabel(tr("Mute"))
                .accessibilityAddTraits(state.mainMuted == true ? .isSelected : [])
                StepSlider(value: shown, max: 100, name: tr("Volume"), label: { "\($0)%" },
                           onChange: { v in
                               dragLevel = v
                               levelTask?.cancel()
                               let tv = state.selectedDevice?.ip
                               drag.go(to: v, of: tv, shown: shown, max: 100, read: { [state] in await state.freshMainVolume() }) { [state] n in
                                   Task { await state.setMainVolume(n, for: tv) }      // the newest wins
                               }
                           },
                           onEnd: {
                               drag.end {
                                   levelTask = Task {
                                       try? await Task.sleep(for: .milliseconds(600))
                                       if !Task.isCancelled { dragLevel = nil }
                                   }
                               }
                           })
                    .disabled(!state.takesVolumeLevel)
                Text(verbatim: "\(shown)%").font(.system(size: 10.5).monospacedDigit()).foregroundStyle(.tertiary)
                    .frame(width: 32, alignment: .trailing)
            }
        case .waiting:
            VolumeWaitRow().padding(.horizontal, -14)
        case .keys:
            HStack(spacing: 6) {
                MiniKey(symbol: "speaker.minus", help: tr("Volume down"), size: 24, wide: true) { await key(ATVKeyCode.volumeDown) }
                MiniKey(symbol: "speaker.slash", help: tr("Mute"), size: 24, wide: true) { await key(ATVKeyCode.volumeMute) }
                MiniKey(symbol: "speaker.plus", help: tr("Volume up"), size: 24, wide: true) { await key(ATVKeyCode.volumeUp) }
            }
        }
    }

    // MARK: - no TV, not paired, an error

    @ViewBuilder private var trouble: some View {
        let what = MiniPanel.trouble(hasTV: state.selectedDevice != nil, paired: state.tvPaired, casting: casting,
                                     pairs: state.hasRemoteToPair != false)
        if let error = state.lastError {
            line(tr(error), red: !TVConnectionText.isProgressNote(error), button: state.errorFix == .pairAgain || what == .notPaired ? "Pair" : nil)
        } else if what == .noTV {
            line(tr(state.devices.isEmpty ? state.noTVLine : "No TV is chosen"), red: false, button: nil)
        } else if what == .notPaired {
            line(tr("The remote isn't paired yet"), red: false, button: "Pair")
        } else if state.tvLink == .stalled {
            line(tr(TVConnectionText.timeout), red: false, button: nil)
        } else if state.tvLink == .offline, let tv = state.selectedDevice {
            line(tr("“{name}” isn't answering").replacingOccurrences(of: "{name}", with: tv.name), red: true, button: nil,
                 help: state.silence(of: tv.ip).map { tr($0.text) })
        }
    }

    /// Whole, on as many lines as it takes; `help`: more of it, in the tooltip. "Pair" opens the whole panel: the code is typed there.
    private func line(_ text: String, red: Bool, button: String?, help: String? = nil) -> some View {
        HStack(spacing: 6) {
            Text(verbatim: text).font(.system(size: 10.5)).foregroundStyle(red ? Color.red : Color.secondary)
                .fixedSize(horizontal: false, vertical: true).help(help.map { text + "\n" + $0 } ?? text)
            Spacer(minLength: 2)
            if let button {
                Button(tr(button)) { expand() }.controlSize(.mini)
            }
        }
    }

    // MARK: - the foot

    private var dotColor: Color {
        switch state.tvLink {
        case .up: return .green
        case .offline: return .red
        case .stalled: return .orange
        case .connecting, .unknown: return .secondary
        }
    }

    private var foot: some View {
        HStack(spacing: 7) {
            Button { TVPickerWindow.toggle(state: state, from: anchor.view) } label: {
                HStack(spacing: 5) {
                    Circle().fill(dotColor).frame(width: 6, height: 6)
                    // a name is never translated
                    Text(verbatim: state.selectedDevice?.name ?? tr(state.noTVLine))
                        .font(.system(size: 11.5)).lineLimit(1).truncationMode(.tail)
                        .foregroundStyle(state.selectedDevice == nil ? Color.accentColor : Color.primary)
                    Image(systemName: "chevron.down").font(.system(size: 7.5, weight: .semibold)).foregroundStyle(.secondary)
                }
                .padding(.vertical, 2).contentShape(Rectangle())
            }
            .roomy(0, 7)
            .background(AnchorView(box: anchor))
            .help(state.selectedDevice?.name ?? tr("Devices"))
            // the dot in words too, as in the whole panel
            .accessibilityLabel([state.selectedDevice?.name ?? tr(state.noTVLine), state.selectedDevice == nil ? "" : tr(state.tvLink.dotHelp)]
                .filter { !$0.isEmpty }.joined(separator: ", "))
            .accessibilityHint(tr("Devices"))
            Spacer(minLength: 4)
            LivePill(state: state, mini: true)
            menu
            Button(action: expand) {
                Image(systemName: "arrow.up.left.and.arrow.down.right").font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(Color.accentColor).frame(width: 20, height: 20)
            }
            .roomy(HitTarget.room(20), HitTarget.room(20))
            .help(tr("The whole panel")).accessibilityLabel(tr("The whole panel"))
        }
    }

    private var menu: some View {
        Menu {
            if playing {
                if portSettings.showTabs, state.tab != nil {
                    Button(tr("Cast this tab instead")) { Task { await state.castCurrentTab() } }
                }
                if MiniPanel.menuHasStop(playing: playing, queue: hasQueue) {
                    Button(tr("Previous")) { queue.previous() }
                    Button(tr("Stop")) { Task { await stop() } }
                }
                Divider()
            }
            Button(tr("Cast clipboard URL")) { Task { await PortServices.shared.castClipboard() } }
            if state.takesFiles { Button(tr("Send files…")) { PortServices.shared.pickFiles() } }
            Divider()
            Button(tr("Connection…")) { ConnectWindowController.shared.show(state: state) }
            Button(tr("Tools…")) { ToolsWindowController.shared.show(state: state) }
            SamsungMirror.menuItem(state)
            Button(tr("Settings…")) { PortServices.shared.openSettings() }
            Divider()
            Button(tr("Quit FlingPort")) { NSApp.terminate(nil) }
        } label: {
            Text(tr("Menu")).font(.system(size: 11)).foregroundStyle(Color.accentColor).roomInside(3, HitTarget.room(14))
        }
        .menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
        .roomOutside(3, HitTarget.room(14))
    }
}

/// A round key with an icon, in the look of Settings → Panel (`wide`: it shares its row equally).
private struct MiniKey: View {
    /// The picture, 4 to the word and 5 at each edge.
    static let besideWord: CGFloat = 16 + 4 + 10
    let symbol: String
    let help: String
    var word: String?
    var size: CGFloat = 28
    var wide = false
    var accented = false
    var danger = false
    let action: () async -> Void
    @State private var hovering = false

    var body: some View {
        Button { Task { await action() } } label: {
            HStack(spacing: 4) {
                Image(systemName: symbol).font(.system(size: size * 0.42, weight: .semibold))
                if let word { Text(verbatim: word).font(.system(size: 10.5, weight: .medium)).lineLimit(1).fixedSize() }
            }
                .padding(.horizontal, word == nil ? 0 : 5)
                .foregroundStyle(wide && danger ? AnyShapeStyle(KeyFace.red) : AnyShapeStyle(.foreground))   // power stays red
                .frame(maxWidth: wide ? .infinity : nil)
                .modifier(MiniFace(wide: wide, size: size, accented: accented, danger: danger, hovering: hovering))
        }
        .roomy(wide ? 0 : HitTarget.room(size), HitTarget.room(size), plain: false)
        .onHover { hovering = $0 }
        .help(help).accessibilityLabel(help)
    }
}

private struct MiniFace: ViewModifier {
    let wide: Bool
    let size: CGFloat
    let accented: Bool
    let danger: Bool
    let hovering: Bool

    func body(content: Content) -> some View {
        if wide {
            content.frame(height: size).modifier(PillFace(hovering: hovering, radius: size / 2))
        } else {
            content.modifier(KeyFace(accented: accented, danger: danger, hovering: hovering, width: size, height: size))
        }
    }
}

/// A key with a word on it ("Tab to the TV").
private struct MiniWordKey: View {
    let title: String
    let symbol: String
    let action: () async -> Void
    @State private var hovering = false

    var body: some View {
        Button { Task { await action() } } label: {
            HStack(spacing: 5) {
                Image(systemName: symbol).font(.system(size: 11, weight: .medium))
                Text(verbatim: title)
                    .font(.system(size: WordSize.of(title, size: 11.5, weight: .semibold, width: (MiniPanel.width - 30) / 2 - 36, least: 0.75), weight: .semibold))
                    .lineLimit(WordSize.lines(title)).minimumScaleFactor(0.8)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 6).padding(.vertical, 2)
            .frame(maxWidth: .infinity, minHeight: 28, maxHeight: .infinity)
            .modifier(PillFace(hovering: hovering, radius: 8))
        }
        .roomy(0, HitTarget.room(28), plain: false)
        .onHover { hovering = $0 }
        .help(title)
    }
}

/// The mini view's own words.
enum MiniRU {
    static let exact: [String: String] = [
        "Tab to the TV": "Вкладку на ТВ",
        "Link to the TV": "Ссылку на ТВ",
        "Hide this page": "Скрыть эту страницу",
        "Menu": "Меню",
        "The whole panel": "Вся панель",
        "Mini view": "Мини-вид",
        "No TV is chosen": "ТВ не выбран",
        "The remote isn't paired yet": "Пульт ещё не связан",
        "“{name}” isn't answering": "«{name}» не отвечает",
    ]
}
