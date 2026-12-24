import SwiftUI
import FlingKit

// MARK: - primitives

/// `Divider()` renders almost invisibly on the popover's material, so this
/// draws an explicit hairline instead.
struct Separator: View {
    var body: some View {
        Rectangle()
            .fill(Color.primary.opacity(0.13))
            .frame(height: 1)
            .padding(.horizontal, 12)
            .padding(.vertical, 5)
    }
}

/// 3pt track, 11pt knob — the stock `Slider` is too heavy for a menu panel.
struct SlimSlider: View {
    @Binding var value: Double
    var range: ClosedRange<Double> = 0...100

    @Environment(\.layoutDirection) private var direction
    private let knob: CGFloat = 11

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let frac = CGFloat((value - range.lowerBound) / (range.upperBound - range.lowerBound))
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
                Capsule().fill(Color.primary.opacity(0.85))
                    .frame(width: max(0, w * frac), height: 3)
                Circle().fill(.white)
                    .frame(width: knob, height: knob)
                    .shadow(color: .black.opacity(0.4), radius: 1, y: 0.5)
                    .offset(x: min(max(0, w * frac - knob / 2), w - knob))
            }
            .frame(height: knob)
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0).onChanged { g in
                    let f = min(1, max(0, RightToLeft.along(g.location.x, width: w, turned: direction == .rightToLeft) / max(w, 1)))
                    value = range.lowerBound + Double(f) * (range.upperBound - range.lowerBound)
                }
            )
        }
        .frame(height: knob)
        // VoiceOver: a slider as macOS's own; a drawn shape gets no role
        .accessibilityRepresentation {
            Slider(value: $value, in: range, step: 5) { Text(tr("Volume")) }
        }
    }
}

/// Matching 3pt bar for playback position, tinted rather than system-grey.
struct SlimProgress: View {
    let value: Double

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
                Capsule().fill(Color.accentColor)
                    .frame(width: geo.size.width * min(max(value, 0), 1), height: 3)
            }
        }
        .frame(height: 3)
    }
}

/// Real preview image when the URL yields one, gradient placeholder otherwise.
struct Artwork: View {
    let url: URL?
    var height: CGFloat = 84

    var body: some View {
        ZStack {
            LinearGradient(colors: [Color(red: 0.18, green: 0.23, blue: 0.32),
                                    Color(red: 0.29, green: 0.20, blue: 0.32)],
                           startPoint: .topLeading, endPoint: .bottomTrailing)
            if let url {
                AsyncImage(url: url) { phase in
                    if let image = phase.image {
                        image.resizable().aspectRatio(contentMode: .fill)
                    } else if phase.error != nil {
                        placeholderGlyph
                    } else {
                        BusyMark()
                    }
                }
            } else {
                placeholderGlyph
            }
        }
        .frame(height: height)
        .frame(maxWidth: .infinity)
        .clipped()
    }

    private var placeholderGlyph: some View {
        Image(systemName: "play.fill")
            .font(.system(size: 22))
            .foregroundStyle(.white.opacity(0.35))
    }
}

// MARK: - rows

/// A menu-flavoured row: tight, with an optional right-aligned shortcut.
struct MenuRow: View {
    let title: String
    var icon: String? = nil
    var shortcut: String? = nil
    var accented = false
    var enabled = true
    let action: () -> Void

    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if let icon {
                    Image(systemName: icon)
                        .font(.system(size: 11))
                        .foregroundStyle(accented ? Color.accentColor : Color.secondary)
                        .frame(width: 15)
                }
                Text(tr(title))
                    .foregroundStyle(accented ? Color.accentColor : Color.primary)
                    .fontWeight(accented ? .semibold : .regular)
                Spacer(minLength: 8)
                if let shortcut {
                    Text(RightToLeft.kept(tr(shortcut))).foregroundStyle(.tertiary)
                }
            }
            .font(.system(size: 12.5))
            .padding(.horizontal, 8)
            .padding(.vertical, 3.5)
            .frame(maxWidth: .infinity, minHeight: HitTarget.least, alignment: .leading)
            .contentShape(Rectangle())
            .background(hovering && enabled ? Color.accentColor.opacity(0.2) : Color.clear,
                        in: RoundedRectangle(cornerRadius: 5))
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .opacity(enabled ? 1 : 0.32)
        .onHover { hovering = $0 }
        .padding(.horizontal, 6)
    }
}

/// Occupies the same slot in every panel state.
struct VolumeRow: View {
    @ObservedObject var state: AppState
    @State private var dragValue: Int?
    @StateObject private var drag = VolumeDrag()

    @ViewBuilder var body: some View {
        // port: the TV behind the box or the device's own level when known, not the Cast volume over it
        if state.audioChain.waiting || !state.mainIsCast { VolumeChainView(state: state) }
        else if state.castVolumeWaiting { VolumeWaitRow().padding(.vertical, 3) }   // no number before the TV's
        else { slider }
    }

    private var slider: some View {
        let shown = dragValue ?? state.volume
        return HStack(spacing: 9) {
            Image(systemName: shown == 0 ? "speaker.slash.fill" : "speaker.wave.2.fill")
                .font(.system(size: 10.5))
                .foregroundStyle(.secondary)
                .frame(width: 13)

            // as the TV's own: a click is a step, never a jump to the pointer
            StepSlider(value: shown, max: 100, name: tr("Volume"), label: { "\($0)%" },
                       onChange: { v in
                           dragValue = v
                           let tv = state.selectedDevice?.ip
                           drag.go(to: v, of: tv, shown: shown, max: 100, read: { [state] in await state.freshMainVolume() }) { [state] n in
                               if state.selectedDevice?.ip == tv, state.mainIsCast { state.setVolume(n) }
                           }
                       },
                       onEnd: { drag.end { dragValue = nil } })

            Text(verbatim: "\(shown)%")
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.tertiary)
                .frame(width: 32, alignment: .trailing)
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 3)
    }
}

/// Tiny uppercase section heading.
struct SectionLabel: View {
    let text: String

    var body: some View {
        Text(tr(text))
            .font(.system(size: 9.5, weight: .bold))
            .tracking(0.8)
            .foregroundStyle(.secondary)
    }
}

/// PIN entry for Android TV Remote pairing, shown while the TV displays its
/// 6-character code.
struct TVPinEntry: View {
    @ObservedObject var state: AppState
    @State private var pin = ""
    /// The panel holds the keyboard, so the field must have focus or the
    /// first characters of the code would go to the TV.
    @FocusState private var pinFocused: Bool

    private var verifying: Bool { state.tvPairing == .verifying }
    private var code: String { pin.trimmingCharacters(in: .whitespaces).uppercased() }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(tr("Enter the code on the TV screen"))
                .font(.system(size: 11.5)).foregroundStyle(.secondary)
            HStack(spacing: 6) {
                TextField(tr("A1B2C3"), text: $pin)
                    .accessibilityLabel(tr("Enter the code on the TV screen"))
                    .focused($pinFocused)
                    .onAppear { DispatchQueue.main.async { pinFocused = true } }
                    .onChange(of: verifying) { _, busy in      // a typo: the field is open again
                        if !busy { DispatchQueue.main.async { pinFocused = true } }
                    }
                    .textFieldStyle(.roundedBorder)
                    .font(.system(size: 12, design: .monospaced))
                    .disabled(verifying)
                    .onSubmit { submit() }
                    .onChange(of: pin) { _, v in let c = TVPairingCode.clean(v); if c != v { pin = c } }   // port: 0–9 A–F, O → 0
                if verifying {
                    BusyMark()
                } else {
                    Button(tr("Pair")) { submit() }
                        .font(.system(size: 11.5))
                        .disabled(code.count != 6)
                    Button(tr("Cancel")) { Task { await state.cancelTVPairing() } }
                        .font(.system(size: 11.5))
                }
            }
            if state.lastError == TVConnectionText.wrongPIN {   // port: the code on the TV is still valid
                Text(tr(TVConnectionText.wrongPIN))
                    .font(.system(size: 10.5)).foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 6)
    }

    private func submit() {
        guard code.count == 6 else { return }
        Task { await state.submitTVPIN(code) }
    }
}

/// Always the last row of the panel, in every state.
/// Port, as on the PC: the dot and the TV's name with ▾ (a click lists the TVs), then the
/// connection, the theme and Settings as icons.
struct DeviceFooter: View {
    @ObservedObject var state: AppState
    /// Off in the first run: only the TV is asked for there.
    var icons = true
    /// The panel's width.
    var width = PanelGeometry.aloneMinimum
    @ObservedObject private var look = Look.shared
    @State private var anchor = AnchorView.Box()

    // Port: one link state for the dot, the remote's title and the error line (AppState+Link)
    private var dotColor: Color {
        switch state.tvLink {
        case .up: return .green
        case .offline: return .red
        case .stalled: return .orange
        case .connecting, .unknown: return .secondary
        }
    }
    private var dotHelp: String {
        guard state.selectedDevice != nil else { return "" }
        return tr(state.tvLink.dotHelp)
    }

    private func icon(_ name: String, _ help: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) { face(name, help) }
            .roomy(1, 2).fixedSize()
            .help(tr(help)).accessibilityLabel(tr(help))
    }

    private static let iconWords = ["Connection…", "Theme", "Settings…"]

    /// The three words fit and leave the TV's name its place.
    private var named: Bool {
        let away = state.selectedDevice?.isTailnet == true ? tr("via Tailscale") : nil
        return WordRoom.foot(Self.iconWords.map { WordRoom.name(tr($0)) }, panel: width, beside: away)
    }

    private func face(_ symbol: String, _ word: String) -> some View {
        VStack(spacing: 1) {
            Image(systemName: symbol).font(.system(size: 13)).frame(minWidth: 20, minHeight: named ? 16 : 20)
                .foregroundStyle(Color.accentColor)
            if named {
                Text(verbatim: WordRoom.name(tr(word))).font(.system(size: 9)).foregroundStyle(.secondary).lineLimit(1).fixedSize()
            }
        }
        .contentShape(Rectangle())
    }

    private var themes: some View {
        Menu {
            Picker(tr("Theme"), selection: Binding(get: { look.choice.theme }, set: { t in
                var c = look.choice; c.theme = t; look.set(c)
            })) {
                ForEach(LookTheme.allCases, id: \.self) { Text(tr($0.title)).tag($0) }
            }
            .pickerStyle(.inline)
        } label: {
            face("circle.lefthalf.filled", "Theme")
                .roomInside(1, 2)
                .accessibilityElement(children: .ignore)     // VoiceOver read the picture and the word as two menus
        }
        // a plain button's look: the borderless menu draws no word under the picture
        .menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
        .roomOutside(1, 2)
        .help(tr("Theme")).accessibilityLabel(tr("Theme"))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            // Port: the TV in use is offline and another known TV answers — one click.
            if let alt = state.suggestedDevice, let cur = state.selectedDevice {
                Button {
                    Task { await state.select(device: alt) }
                } label: {
                    Text(tr("“{a}” is offline — switch to “{b}”")
                        .replacingOccurrences(of: "{a}", with: cur.name)
                        .replacingOccurrences(of: "{b}", with: alt.name))
                        .font(.system(size: 11)).multilineTextAlignment(.leading)
                        .frame(minHeight: HitTarget.least).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .foregroundStyle(Color.accentColor)
            }
            HStack(spacing: 7) {
                // Port: the TVs, their search and adding one, in a small window over this button
                Button { TVPickerWindow.toggle(state: state, from: anchor.view) } label: {
                    HStack(spacing: 6) {
                        // Port: a real check (green answers, red doesn't, grey not checked yet)
                        Circle().fill(dotColor).frame(width: 6, height: 6)
                        // Port: a name is never translated; TVs known but none chosen is not "not found"
                        Text(state.selectedDevice?.name ?? tr(state.noTVLine))
                            .font(.system(size: 11.5))
                            .lineLimit(state.selectedDevice == nil ? nil : 1).truncationMode(.tail)
                            .fixedSize(horizontal: false, vertical: true)
                        Image(systemName: "chevron.down").font(.system(size: 8, weight: .semibold)).foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 2)
                    .contentShape(Rectangle())
                }
                .roomy(0, 7)
                .background(AnchorView(box: anchor))
                .help([state.selectedDevice?.name ?? "", dotHelp].filter { !$0.isEmpty }.joined(separator: "\n"))
                .accessibilityLabel([state.selectedDevice?.name ?? tr(state.noTVLine), dotHelp].filter { !$0.isEmpty }.joined(separator: ", "))
                .accessibilityHint(tr("Devices"))
                TailnetBadge(state: state)    // port: "via Tailscale · 38 ms"
                Spacer(minLength: 4)
                if icons {
                    HStack(spacing: 8) {
                        icon("cable.connector", "Connection…") { ConnectWindowController.shared.show(state: state) }
                        themes
                        icon("gearshape", "Settings…") { PortServices.shared.openSettings() }
                            .tourSpot(.settings)
                    }
                }
            }
        }
        .padding(.horizontal, 14)
        .padding(.top, 5)
        .padding(.bottom, 9)
    }
}

/// Shown whenever more than one supported browser is installed, running or
/// not, so a browser with no windows open stays reachable.
/// Port: what plays from the cast, as three keys in the remote's look instead of three menu lines:
/// back 30 s, play / pause (the accented one), forward 30 s. The keyboard shortcuts are in the tooltips.
struct CastTransport: View {
    @ObservedObject var state: AppState
    @State private var hover: Int?

    var body: some View {
        // once paired, plain arrows move on the TV and seeking is ⇧← / ⇧→
        let back = state.tvPaired ? "⇧←" : "←", fwd = state.tvPaired ? "⇧→" : "→"
        HStack(spacing: 14) {
            key(0, "gobackward.\(AppState.seekStep)", trf("Back {n}s", ["n": "\(AppState.seekStep)"]) + "  " + back, size: 38) {
                await state.seek(by: -AppState.seekStep)
            }
            key(1, state.status.isPlaying ? "pause.fill" : "play.fill",
                tr(state.status.isPlaying ? "Pause" : "Play") + "  Space", size: 46, accented: true) {
                await state.togglePlayPause()
            }
            key(2, "goforward.\(AppState.seekStep)", trf("Forward {n}s", ["n": "\(AppState.seekStep)"]) + "  " + fwd, size: 38) {
                await state.seek(by: AppState.seekStep)
            }
        }
        .environment(\.layoutDirection, .leftToRight)                // back is on the left in Arabic too
        .frame(maxWidth: .infinity)
        .padding(.vertical, 6)
    }

    private func key(_ id: Int, _ symbol: String, _ tip: String, size: CGFloat, accented: Bool = false,
                     _ action: @escaping @MainActor () async -> Void) -> some View {
        Button { Task { await action() } } label: {
            Image(systemName: symbol).font(.system(size: size * 0.38, weight: .semibold))
                .modifier(KeyFace(accented: accented, hovering: hover == id, width: size, height: size))
        }
        .buttonStyle(KeyPressStyle())
        .onHover { hover = $0 ? id : (hover == id ? nil : hover) }
        .help(tip)
        .accessibilityLabel(tip)
    }
}

/// Port: the browser has no page open — one quiet line, with the browser to read as a small menu
/// (instead of "No page open" three times, a disabled Cast button and a full-width switch).
struct NoPageRow: View {
    @ObservedObject var state: AppState

    var body: some View {
        HStack(spacing: 7) {
            Image(systemName: "macwindow").font(.system(size: 11)).foregroundStyle(.tertiary)
            Text(tr("No page open")).font(.system(size: 11.5)).foregroundStyle(.secondary)
            Spacer(minLength: 6)
            let browsers = state.installedBrowsers
            if browsers.count > 1 {
                Menu {
                    ForEach(browsers) { b in
                        Button { Task { await state.select(browser: b) } } label: {
                            if state.activeBrowser == b { Label(b.displayName, systemImage: "checkmark") } else { Text(b.displayName) }
                        }
                    }
                } label: {
                    Text(verbatim: state.activeBrowser?.displayName ?? "")
                }
                .menuStyle(.borderlessButton)
                .font(.system(size: 11.5))
                .fixedSize()
                .help(tr("Which browser's tab to cast"))
            } else if let b = state.activeBrowser ?? browsers.first {
                Text(verbatim: b.displayName).font(.system(size: 11.5)).foregroundStyle(.tertiary)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 9)
    }
}

struct SourcePicker: View {
    @ObservedObject var state: AppState
    let options: [Browser]

    var body: some View {
        HStack(spacing: 3) {
            ForEach(options) { browser in
                let selected = state.activeBrowser == browser
                Button(browser.displayName) { Task { await state.select(browser: browser) } }
                    .buttonStyle(.plain)
                    .font(.system(size: 11, weight: selected ? .semibold : .regular))
                    .foregroundStyle(selected ? Color.accentColor : Color.secondary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 3.5)
                    .background(selected ? Color.accentColor.opacity(0.18)
                                         : Color.primary.opacity(0.06),
                                in: RoundedRectangle(cornerRadius: 5))
                    .accessibilityAddTraits(selected ? .isSelected : [])
            }
        }
        .padding(.horizontal, 12)
        .padding(.top, 9)
        .padding(.bottom, 2)
    }
}
