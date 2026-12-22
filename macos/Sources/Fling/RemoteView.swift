// SPDX-License-Identifier: BSL-1.0
// Fling's Sources/Fling/RemoteView.swift (https://github.com/tatianathevisionary/fling) by
// Damion Rashford and Tatiana, Boost Software License 1.0 (macos/LICENSE-fling.txt),
// modified by orfixe and the Fling port contributors: keyboard button, TV volume slider,
// remote modes, favourite apps, scenes and the sleep timer (RemoteModes / FavoriteAppsGrid / RemoteMore).
import SwiftUI
import AppKit
import Combine
import FlingKit

/// The TV section of the panel: power, app launcher, d-pad, volume keys, and
/// typing, all over the Android TV Remote session.
///
/// Port change vs main: the always-visible “Type text” field is replaced by a
/// keyboard button (live typing, send on Return, paste). Text still goes through
/// `sendTVText` / Android TV Remote IME — same path as Damion’s Fling, not ADB.
struct RemoteView: View {
    @ObservedObject var state: AppState
    /// Port: false in the pinned window: the Mac's keys go to the TV only while the panel is open.
    var keyboardHere = true
    @State private var typed = ""
    @State private var showTypeField = ShotHarness.typeFieldOpen
    @State private var typeHover = false                   // port
    @State private var micHover = false                    // port
    @AppStorage("typeLive") private var liveTyping = true
    @State private var typist: LiveTypist?           // port: what the TV field holds, changes in order (LiveTyping.swift)
    @State private var liveTask: Task<Void, Never>?
    @FocusState private var typeFocused: Bool
    /// Port: TV fields closed here with Esc: they don't open the type field by themselves again.
    @State private var dismissedFields: Set<Int> = []      // TVTextFieldState.opening
    @ObservedObject private var capture = KeyCapture.shared
    @State private var showKeyHelp = false                 // port: KeyboardHelp.swift
    @ObservedObject private var layoutStore = PanelLayoutStore.shared    // port: Settings → Panel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // No TV header yet, but the keys are still captured: show it, so it can be turned off.
            if showBadge && !state.tvPaired && (state.panel == .casting || state.selectedDevice != nil) {
                keyboardBadge   // sit quietly at the top
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .padding(.horizontal, 14).padding(.top, 8)
            }
            switch state.tvPairing {
            case .starting:
                HStack(spacing: 7) {
                    BusyMark()
                    Text(tr("Contacting TV…")).font(.system(size: 11.5)).foregroundStyle(.secondary)
                }
                .padding(.horizontal, 14).padding(.vertical, 10)
            case .waitingForPIN, .verifying:
                TVPinEntry(state: state)
            case .idle, .failed:
                if state.tvPaired { controls } else { setup }
                if case .failed(let why) = state.tvPairing {
                    Text(tr(why))
                        .font(.system(size: 11)).foregroundStyle(.red)
                        .fixedSize(horizontal: false, vertical: true)
                        .padding(.horizontal, 14).padding(.bottom, 7)
                }
            }
        }
        // Port: the TV's own text field drives this one (opens, follows, closes)
        .onChange(of: state.tvTextField) { old, new in tvFieldChanged(from: old, to: new) }
        .onChange(of: state.panelIsOpen) { _, open in
            if open, let field = state.tvTextField { openForTV(field) }
            if !open { showKeyHelp = false }
        }
        // Text typed for one TV must not be deleted from, or entered on, another.
        .onChange(of: state.tvPaired) { _, paired in
            if !paired { showTypeField = false; resetTyping() }
        }
        .onChange(of: state.selectedDevice?.ip) { _, _ in
            showTypeField = false
            resetTyping()
            typist = nil                      // a typist belongs to one TV
        }
    }

    /// Says so while the Mac keyboard goes to the TV instead of the app the user was in.
    /// How to drive the TV from the Mac keyboard; follows the arrows / WASD switch.
    private var keyLegend: some View {
        let lines: [String] = capture.scheme == .wasd ? [
            "WASD move · E ⏎ OK · Q ⌫ back · ± vol",
            "space pause · ⇧A D seek · ⌘V paste · esc exit",
        ] : [
            "↑↓←→ move · ⏎ OK · ⌫ back · ± vol",
            "space pause · ⇧← → seek · ⌘V paste · esc exit",
        ]
        return VStack(spacing: 0) {
            ForEach(lines, id: \.self) { Text(tr($0)) }
        }
        .font(.system(size: 9)).foregroundStyle(.tertiary)
        .multilineTextAlignment(.center)
        .id(capture.scheme)
        .transition(.opacity)
    }

    private var legendHelp: String {
        (capture.scheme == .wasd ? ["WASD move · E ⏎ OK · Q ⌫ back · ± vol", "space pause · ⇧A D seek · ⌘V paste · esc exit"]
                                 : ["↑↓←→ move · ⏎ OK · ⌫ back · ± vol", "space pause · ⇧← → seek · ⌘V paste · esc exit"])
            .map { tr($0) }.joined(separator: "\n")
    }

    /// Port: under the remote's page, a switch beside the keys it switches: does the Mac's keyboard move
    /// the TV while the panel is open? Beside it, with which keys; off, that choice is dimmed.
    private var keyboardRow: some View {
        VStack(spacing: 8) {
            keyboardSwitch
            if showKeyHelp {
                KeyboardHelp(scheme: capture.scheme, shown: state.panelIsOpen,
                             close: { animate(.easeInOut(duration: 0.15)) { showKeyHelp = false } })
                    .transition(.opacity)
            }
        }
        .padding(.horizontal, 14).padding(.top, 2).padding(.bottom, 8)
    }

    /// The keys, "?" and the switch that turns them on, at the right as macOS puts a switch, as one control: one rounded bar, its parts the same
    /// height with hairlines between them. No word needed (VoiceOver hears one).
    private var keyboardSwitch: some View {
        HStack(spacing: 0) {
            schemeSwitch.help(legendHelp)              // port: the key legend is the switch's tooltip
                .disabled(!capture.enabled).opacity(capture.enabled ? 1 : 0.35)
                .padding(.horizontal, 3)
            barLine
            Button { animate(.easeInOut(duration: 0.15)) { showKeyHelp.toggle() } } label: {
                Image(systemName: showKeyHelp ? "questionmark.circle.fill" : "questionmark.circle").font(.system(size: 13 * k))
                    .foregroundStyle(showKeyHelp ? Color.accentColor : .secondary)
                    .frame(width: 34 * k, height: 30 * k).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help(tr("How the keyboard controls the TV")).accessibilityLabel(tr("How the keyboard controls the TV"))
            barLine
            Toggle(isOn: Binding(get: { capture.enabled },
                                 set: { v in animate(.easeInOut(duration: 0.12)) { capture.enabled = v } })) {
                Text(tr("Keyboard"))
            }
            .labelsHidden()
            .toggleStyle(.switch).controlSize(.mini)
            .padding(.leading, 9).padding(.trailing, 10)
            .help(tr(capture.enabled ? "The Mac's keys go to the TV while this panel is open. Click to turn this off"
                                     : "Off: the keys stay with the Mac. Click to control the TV from the keyboard"))
        }
        .frame(height: 30 * k)
        .background(Color.primary.opacity(0.06), in: Capsule())
        .frame(maxWidth: .infinity)
    }

    /// Port: the rows under the ring follow Settings → Panel → Key size, as the keys above them do.
    private var k: CGFloat { CGFloat(layoutStore.layout.keyScale) }

    private var barLine: some View { Rectangle().fill(Color.primary.opacity(0.1)).frame(width: 1, height: 16 * k) }

    /// The page with `keyboardRow` is on the panel: no second switch in the header.
    private var hasKeyboardRow: Bool { layoutStore.layout.shows("modes") && state.remoteShows("modes") }

    /// Two-position switch under the d-pad: arrow keys ↔ W A S D.
    /// Port: each side drawn as the keys themselves — four tiny keycaps in the inverted-T —
    /// so it reads as "which keys on the Mac move the TV", at a size that can be read.
    private var schemeSwitch: some View {
        HStack(spacing: 2) {
            schemeOption(.arrows) { MiniKeys(top: "↑", row: ["←", "↓", "→"]) }
                .help(tr("Move with the arrow keys"))
            schemeOption(.wasd) { MiniKeys(top: "W", row: ["A", "S", "D"]) }
                .help(tr("Move with W A S D (E = OK, Q = Back)"))
        }
    }

    private func schemeOption<L: View>(_ scheme: KeyScheme, @ViewBuilder label: () -> L) -> some View {
        let on = capture.scheme == scheme
        return Button {
            animate(.easeInOut(duration: 0.12)) { capture.scheme = scheme }
        } label: {
            label()
                .foregroundStyle(on ? Color.accentColor : Color.secondary)
                .frame(width: 40, height: 24).scaleEffect(min(k, 1.15)).frame(width: 40 * min(k, 1.15), height: 24 * k)
                .background(on ? Color.accentColor.opacity(0.18) : Color.clear, in: Capsule())
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(tr(scheme == .wasd ? "WASD" : "Arrow keys"))
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    private var keysCaptured: Bool { capture.on && !typeFocused }
    /// Badge shows while the keyboard is captured, and always when capture is off
    /// (so it can be turned back on).
    /// Not while the pairing code is asked for: the keys go into its field, not to the TV (PC c07e9f9).
    private var showBadge: Bool {
        !typeFocused && state.tvPairing != .waitingForPIN && state.tvPairing != .verifying
            && (capture.on || !capture.enabled)
    }

    /// Quiet switch for the Mac keyboard → TV capture: a small grey "⌨ esc"
    /// beside the power key (click = off), "⌨ off" when it's off (click = on).
    private var keyboardBadge: some View {
        Button {
            capture.enabled.toggle()
        } label: {
            HStack(spacing: 3) {
                Image(systemName: capture.enabled ? "keyboard" : "keyboard.badge.ellipsis")
                    .font(.system(size: 9))
                Text(tr(capture.enabled ? "esc" : "off"))
                    .font(.system(size: 9, weight: .medium, design: .rounded))
                    .strikethrough(!capture.enabled)
            }
            .foregroundStyle(.tertiary)
            .padding(.horizontal, 5).padding(.vertical, 2)
            .overlay(Capsule().stroke(Color.primary.opacity(0.1), lineWidth: 0.5))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .help(tr(!capture.enabled ? "Keyboard capture is off — click to control the TV from the Mac keyboard"
              : state.tvPaired ? "Keyboard captured — keys go to the TV. Esc releases it. Click to turn capture off"
                               : "Keyboard captured — ← → seek, Space pauses. Esc releases it. Click to turn capture off"))
        .transition(.opacity)
    }

    // MARK: - unpaired

    /// Port: "Not needed" beside "Pair with TV"; nothing without a TV (PairOfferRows.swift).
    private var setup: some View { PairOfferRows(state: state) }

    // MARK: - paired

    private var controls: some View {
        let lay = layoutStore.layout
        return VStack(alignment: .leading, spacing: 0) {
            // port: the blocks in the order and with the blocks chosen in Settings → Panel
            ForEach(lay.remoteOrder.filter { lay.shows($0) && state.remoteShows($0) }, id: \.self) { b in   // port: and what this TV can do
                block(b)
                PanelWidgetSlot(slot: "after:" + b)      // port: widgets dragged here (WidgetsUI.swift)
            }
        }
        .environment(\.flingKeyScale, CGFloat(lay.keyScale))
    }

    @ViewBuilder private func block(_ id: String) -> some View {
        switch id {
        case "tv":
            header
            SleepTimerRow(state: state)                  // port: "the TV turns off in N min"
        case "apps":
            FavoriteAppsGrid(state: state)               // port: favourite apps per TV (was appGrid)
        case "modes":
            // port: Arrows · Touchpad · Numbers · Media, or only one page (Settings → Panel → Remote)
            RemoteModes(state: state, only: layoutStore.layout.onlyMode) { dpad }
            if keyboardHere { keyboardRow }
        case "volume":
            VolumeChainView(state: state)                // port: the one main volume (VolumeChainView.swift)
        case "keyboard":
            if state.takesText || state.hasVoiceSearch { typeRow }      // port: a Philips has neither
        default:
            EmptyView()
        }
    }

    private var header: some View {
        HStack(alignment: .center, spacing: 8) {
            VStack(alignment: .leading, spacing: 2) {
                SectionLabel(text: "ON THE TV")
                if let subtitle = headerSubtitle {
                    Text(tr(subtitle))
                        .font(.system(size: 12.5, weight: .semibold))
                        .lineLimit(1)
                }
            }
            Spacer()
            if keyboardHere, showBadge, !hasKeyboardRow { keyboardBadge }
            RemoteMoreMenu(state: state)                 // port: scenes, sleep timer, dimming
            KeyButton(symbol: "power", size: 26, danger: true, state: state, code: ATVKeyCode.power)
                .help(tr(powerHelp))
                .accessibilityLabel(tr("Power"))                 // VoiceOver read the symbol's own name
                .padding(.leading, 6)
        }
        .padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 8)
    }

    private var headerSubtitle: String? {
        if let link = state.tvLink.title { return link }   // port: the same words as the dot and the error line
        if let package = state.tvCurrentApp {
            // port: the TV's own home screen by its name, not "Launcherx"
            if FavoriteApps.launchers.contains(package) || package.hasSuffix(".tvlauncher") { return "Home screen" }
            return "Now: \(TVApp.displayName(forPackage: package))"
        }
        if state.tvIsOn == false { return "TV is off" }
        return nil
    }

    private var powerHelp: String {
        switch state.tvIsOn {
        case true?:  return "Turn off"
        case false?: return "Turn on"
        case nil:    return "Power"
        }
    }

    /// The ring of arrows around OK, Back and Home as named keys under it.
    private var dpad: some View {
        VStack(spacing: 6) {
            DPadRingView(state: state)
                .environment(\.flingKeyScale, CGFloat(layoutStore.layout.ringScale))   // port: bigger alone
            HStack(spacing: 8) {
                WideKey(symbol: "arrow.uturn.backward", label: "Back", state: state, code: ATVKeyCode.back)
                    .help(tr("Back"))
                WideKey(symbol: "house", label: "Home", state: state, code: ATVKeyCode.home)
                    .help(tr("Home"))
            }
            .padding(.top, 2)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 6).padding(.bottom, 8)
    }

    private var volumeKeys: some View {
        HStack(spacing: 5) {
            KeyPill(symbol: "speaker.minus", label: "Vol −",
                    state: state, code: ATVKeyCode.volumeDown)
            KeyPill(symbol: "speaker.slash", label: "Mute",
                    state: state, code: ATVKeyCode.volumeMute)
            KeyPill(symbol: "speaker.plus", label: "Vol +",
                    state: state, code: ATVKeyCode.volumeUp)
        }
        .padding(.horizontal, 12).padding(.top, 8).padding(.bottom, 4)
    }

    /// The wide key reveals the type field in its place; mic stays beside it.
    /// Transport unchanged: `AppState.sendTVText` → Android TV Remote IME.
    /// Keyboard button, three ways to get text onto the TV:
    ///  • Live (default): every letter shows up on the TV as you type; Return
    ///    presses Enter on the TV (runs the search).
    ///  • Send on Return: type the whole phrase, Return sends it at once.
    ///  • Paste: the clipboard text goes to the TV (button, menu, or ⌘V).
    /// Right-click the keyboard button to switch Live on / off.
    /// Transport unchanged: `AppState.sendTVText` → Android TV Remote IME
    /// (port: the TV adds what it gets to its field, so live sends only the change).
    private var typeRow: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 6) {
                if state.takesText {              // port: not on a TV that takes no text
                Button {
                    animate(.easeInOut(duration: 0.15)) {
                        showTypeField.toggle()
                    }
                    if showTypeField {
                        DispatchQueue.main.async { typeFocused = true }
                    } else {
                        resetTyping()
                    }
                } label: {
                    HStack(spacing: 6) {
                        Image(systemName: "keyboard").font(.system(size: 13 * k, weight: .medium))
                        if !showTypeField {
                            Text(tr("Type on the TV")).font(.system(size: 12 * k, weight: .semibold))
                                .lineLimit(1).minimumScaleFactor(0.8)
                        }
                    }
                    .frame(maxWidth: showTypeField ? 32 * k : .infinity, minHeight: 28 * k, maxHeight: 28 * k)
                    .modifier(PillFace(hovering: typeHover, active: showTypeField, radius: 8))
                }
                .buttonStyle(KeyPressStyle())
                .onHover { typeHover = $0 }
                .help(tr(showTypeField ? "Hide keyboard" : "Keyboard — type text (right-click for options)"))
                .accessibilityLabel(tr(showTypeField ? "Hide keyboard" : "Type on the TV"))
                .contextMenu {
                    Button(tr(liveTyping ? "✓ Live — letters appear as you type" : "Live — letters appear as you type")) {
                        liveTyping = true
                    }
                    Button(tr(liveTyping ? "Send on Return" : "✓ Send on Return")) { liveTyping = false }
                    Divider()
                    Button(tr("Paste clipboard")) { pasteClipboard() }
                }

                }
                if showTypeField, state.takesText {
                    typeField
                        .textFieldStyle(.roundedBorder)
                        .font(.system(size: 12))
                        .focused($typeFocused)
                        .onSubmit { submitTyped() }
                        // port: Esc closes it, and this TV field no longer opens it by itself
                        .onExitCommand {
                            if let f = state.tvTextField?.opening { dismissedFields.insert(f) }
                            animate(.easeInOut(duration: 0.15)) { showTypeField = false }
                            resetTyping()
                        }
                        // port: ↑ / ↓ move on the TV (its suggestions), the text stays here
                        .onKeyPress(.upArrow) { arrow(ATVKeyCode.dpadUp) }
                        .onKeyPress(.downArrow) { arrow(ATVKeyCode.dpadDown) }
                        .help(tr("Lands in whatever text field is focused on the TV"))
                        .transition(.opacity.combined(with: .move(edge: .leading)))
                        .onChange(of: typed) { _, text in if liveTyping { scheduleLive(text) } }

                    smallIcon(liveTyping ? "bolt.fill" : "bolt.slash",
                              tint: liveTyping ? Color.accentColor : Color.primary,
                              help: liveTyping ? "Live typing is on — click to send on Return instead"
                                               : "Live typing is off — click to turn on") {
                        liveTyping.toggle()
                    }
                    smallIcon("doc.on.clipboard", help: "Paste clipboard  (⌘V)") {
                        pasteClipboard()
                    }
                }

                if state.hasVoiceSearch {         // port: the Android TV remote only
                Button {
                    Task { await state.toggleVoiceSearch() }
                } label: {
                    Image(systemName: state.tvVoiceActive ? "mic.fill" : "mic")
                        .font(.system(size: 13 * k))
                        .foregroundStyle(state.tvVoiceActive ? AnyShapeStyle(Color.red) : AnyShapeStyle(.foreground))
                        .frame(width: 32 * k, height: 28 * k)
                        .modifier(PillFace(hovering: micHover, radius: 8))
                }
                .buttonStyle(KeyPressStyle())
                .onHover { micHover = $0 }
                .help(tr(state.tvVoiceActive ? "Stop voice search" : "Voice search"))
                }
            }
            if state.tvVoiceActive {
                Text(tr("Listening — click the mic again when done."))
                    .font(.system(size: 10)).foregroundStyle(.red)
            }
        }
        .padding(.horizontal, 14).padding(.top, 4).padding(.bottom, 9)
    }

    /// Port: a password shows as the TV shows it (the person's choice: what the TV says may be shown).
    private var typeField: some View {
        TextField(tr(liveTyping ? "Type text" : "Type text, Return sends"), text: $typed)
    }

    private func arrow(_ code: Int32) -> KeyPress.Result {
        Task { await state.pressTVKey(code) }
        return .handled
    }

    /// Port: the TV opened a field → this one opens with its text and takes the keys; the TV's
    /// text changed (typed there, or a suggestion picked) → it shows here; closed → closes.
    private func tvFieldChanged(from old: TVTextFieldState?, to new: TVTextFieldState?) {
        guard let new else {
            if old != nil, showTypeField {
                animate(.easeInOut(duration: 0.15)) { showTypeField = false }
                resetTyping()
            }
            return
        }
        // a new field only when the TV opened one: Google TV renumbers it with every letter,
        // and opening it anew here dropped the letters still on their way
        if old?.opening != new.opening || !showTypeField {
            openForTV(new)
            return
        }
        // the same field: take the TV's text when we aren't sending (a late answer to our own
        // step must not roll the field back), and never dots in place of the text (a password)
        guard !new.masked, liveTyping, new.text != typed, liveTask == nil,
              liveTypist().adopt(new.text) else { return }
        typed = new.text
    }

    private func openForTV(_ field: TVTextFieldState) {
        guard state.panelIsOpen, !dismissedFields.contains(field.opening) else { return }
        liveTask?.cancel()
        liveTask = nil
        if !field.masked || !showTypeField {
            // Send on Return sends the whole field: then it starts empty, or the TV's text would
            // go twice; dots in place of a password: typing goes by our own count from empty
            let shown = field.masked || !liveTyping ? "" : field.text
            liveTypist().adopt(shown, force: true)
            typed = shown
        }
        if !showTypeField {
            animate(.easeInOut(duration: 0.15)) { showTypeField = true }
        }
        DispatchQueue.main.async {
            typeFocused = true
            // focusing selects the whole text on a Mac: the first letter would replace it and
            // wipe the TV's field; the caret goes to the end instead
            DispatchQueue.main.async {
                if let editor = NSApp.keyWindow?.firstResponder as? NSTextView {
                    editor.setSelectedRange(NSRange(location: (editor.string as NSString).length, length: 0))
                }
            }
        }
    }

    private func smallIcon(_ symbol: String, tint: Color = .primary, help: String,
                           action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 11)).foregroundStyle(tint)
        }
        .buttonStyle(.plain)
        .frame(width: 22, height: 22)
        .background(Color.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 5))
        .help(tr(help))
    }

    /// Live: the TV follows the field letter by letter (90 ms gathers a burst, as on Android):
    /// only the change goes, Del for each removed character (LiveTyping.swift).
    /// Port: at most every 90 ms while typing, not 90 ms after the last key: a held ⌫ (or
    /// fast typing) reached the TV only once the key was let go. It sends what the field
    /// holds when it fires.
    private func scheduleLive(_ text: String) {
        guard liveTask == nil else { return }
        liveTask = Task { @MainActor in
            try? await Task.sleep(nanoseconds: 90_000_000)
            guard !Task.isCancelled else { return }
            liveTask = nil
            liveTypist().update(typed)
        }
    }

    private func liveTypist() -> LiveTypist {
        if let typist { return typist }
        let made = state.makeLiveTypist()
        typist = made
        return made
    }

    private func submitTyped() {
        if liveTyping {
            // text is already on the TV — Return is the TV's Enter (search / OK), field starts fresh
            liveTask?.cancel(); liveTask = nil
            let ip = state.selectedDevice?.ip
            liveTypist().submit(typed) { [state] in
                if state.selectedDevice?.ip == ip { await state.pressTVKey(PortKey.enter) }
            }
            typed = ""
            return
        }
        let text = typed
        typed = ""
        guard !text.isEmpty else { return }
        Task { await state.sendTVText(text) }
    }

    private func pasteClipboard() {
        guard let clip = NSPasteboard.general.string(forType: .string)?
                .trimmingCharacters(in: .whitespacesAndNewlines), !clip.isEmpty else {
            state.lastError = "Clipboard is empty"
            return
        }
        if showTypeField && liveTyping {
            typed = clip                       // live path sends it
        } else {
            Task { await state.sendTVText(clip) }
        }
    }

    private func resetTyping() {
        liveTask?.cancel(); liveTask = nil
        typist?.forget()                      // the TV keeps its text; this field starts fresh
        typed = ""
        typeFocused = false
    }
}

// MARK: - controls

/// Port (from the Windows build): the TV's own volume as a slider, on the
/// TV's scale (some go to 15 or 60, not 100) shown in percent. Dragging walks
/// the TV there with volume keys; a bubble over the knob shows the level.
/// The speaker toggles mute. Shown only when the TV reports its volume.
struct TVVolumeRow: View {
    @ObservedObject var state: AppState
    let volume: TVVolume
    @State private var dragValue: Double?

    private var shown: Double { dragValue ?? Double(state.tvVolumeTarget ?? volume.level) }
    private func pct(_ v: Double) -> Int { Int((100 * v / Double(max(volume.max, 1))).rounded()) }

    var body: some View {
        HStack(spacing: 9) {
            Button {
                Task { await state.pressTVKey(ATVKeyCode.volumeMute) }
            } label: {
                Image(systemName: volume.muted || shown == 0 ? "speaker.slash.fill" : "speaker.wave.2.fill")
                    .font(.system(size: 10.5))
                    .foregroundStyle(volume.muted ? Color.orange : Color.secondary)
                    .frame(width: 15, height: 15)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .help(tr("Sound: click to mute / unmute"))

            BubbleSlider(value: shown, range: 0...Double(volume.max), label: { "\(pct($0))%" },
                         onChange: { v in
                             dragValue = v
                             state.setTVVolume(Int(v.rounded()))
                         },
                         onEnd: { dragValue = nil })
                .opacity(volume.muted ? 0.45 : 1)

            Text(tr("\(pct(shown))%"))
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.tertiary)
                .frame(width: 32, alignment: .trailing)
        }
        .help(tr("Volume"))
        .padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 4)
    }
}

/// The author's SlimSlider look (thin track, white knob) plus a small bubble
/// above the knob with the level while it is dragged.
struct BubbleSlider: View {
    let value: Double
    let range: ClosedRange<Double>
    let label: (Double) -> String
    let onChange: (Double) -> Void
    let onEnd: () -> Void
    @State private var dragging = false
    private let knob: CGFloat = 11

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let span = max(range.upperBound - range.lowerBound, 1)
            let frac = CGFloat(min(1, max(0, (value - range.lowerBound) / span)))
            let x = min(max(0, w * frac - knob / 2), w - knob)
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
                Capsule().fill(Color.primary.opacity(0.85))
                    .frame(width: max(0, w * frac), height: 3)
                Circle().fill(.white)
                    .frame(width: knob, height: knob)
                    .shadow(color: .black.opacity(0.4), radius: 1, y: 0.5)
                    .scaleEffect(dragging ? 1.15 : 1)
                    .offset(x: x)
                if dragging {
                    Text(tr(label(value)))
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
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { g in
                        if !dragging { animate(.easeOut(duration: 0.1)) { dragging = true } }
                        let f = min(1, max(0, g.location.x / max(w, 1)))
                        let v = (range.lowerBound + Double(f) * span).rounded()
                        if v != value { onChange(v) }
                    }
                    .onEnded { _ in
                        animate(.easeOut(duration: 0.15)) { dragging = false }
                        onEnd()
                    }
            )
        }
        .frame(height: knob)
    }
}

/// Round icon key for the d-pad cluster and power.
struct KeyButton: View {
    var symbol: String? = nil
    var label: String? = nil
    var size: CGFloat = 32
    var accented = false
    var danger = false                 // power: red on a faint red disc
    var holdName: String? = nil        // an arrow: repeats while held; its VoiceOver name
    @ObservedObject var state: AppState
    let code: Int32

    static let red = Color(red: 0.898, green: 0.282, blue: 0.302)

    @State private var hovering = false
    @State private var flash = false   // pressed on the Mac keyboard (KeyRemote)
    @Environment(\.flingKeyScale) private var keyScale      // port: Settings → Panel → Key size

    var body: some View { if state.hasKey(code) { key } }         // port: not on a TV without it

    private var key: some View {
        let side = size * keyScale
        return Group {
            if let holdName {
                face(side)
                    .modifier(ArrowHold(state: state) { p in
                        CGRect(x: 0, y: 0, width: side, height: side).contains(p) ? code : nil
                    })
                    .accessibilityElement()
                    .accessibilityLabel(holdName)
                    .accessibilityAddTraits(.isButton)
                    .accessibilityAction { Task { await state.pressTVKey(code) } }
            } else {
                Button {
                    Task { await state.pressTVKey(code) }
                } label: {
                    face(side)
                }
                .buttonStyle(KeyPressStyle())      // port: the pressed look (PanelLookUI.swift)
            }
        }
        .onHover { hovering = $0 }
        .onReceive(NotificationCenter.default.publisher(for: RemoteKeyFlash.name)) { note in
            guard note.userInfo?["code"] as? Int32 == code else { return }
            flash = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) { flash = false }
        }
    }

    private func face(_ side: CGFloat) -> some View {
        Group {
            if let symbol {
                // ×1.2 (as the PC's fling_iconfit): in the same key, the line icons no longer sit lost
                Image(systemName: symbol).font(.system(size: side * 0.43, weight: .semibold))
            } else {
                Text(tr(label ?? "")).font(.system(size: side * 0.3, weight: .semibold))
            }
        }
        // port: Settings → Panel layout → Keys / Shape (PanelLookUI.swift)
        .modifier(KeyFace(accented: accented, ringArrow: holdName != nil, danger: danger,
                          hovering: hovering, flash: flash, width: side, height: side))
    }
}

/// An arrow pressed with the mouse: held (`AppState.holdTVKey`) until the button is released,
/// the pointer leaves the arrow, or the view goes away. `arrow` names the arrow under a point.
@MainActor
struct ArrowHold: ViewModifier {
    private let state: AppState
    private let arrow: (CGPoint) -> Int32?
    /// Port: the arrow held now (nil when let go), for the ring to light its quarter.
    private let onHeld: (Int32?) -> Void
    @GestureState private var mouseDown = false
    @State private var pressed = false
    @State private var held: Int32? { didSet { onHeld(held) } }

    init(state: AppState, arrow: @escaping (CGPoint) -> Int32?, onHeld: @escaping (Int32?) -> Void = { _ in }) {
        self.state = state
        self.arrow = arrow
        self.onHeld = onHeld
    }

    func body(content: Content) -> some View {
        content
            .gesture(
                DragGesture(minimumDistance: 0)
                    .updating($mouseDown) { _, down, _ in down = true }
                    .onChanged { g in
                        if !pressed {
                            pressed = true
                            guard let code = arrow(g.startLocation) else { return }
                            held = code
                            RemoteKeyFlash.post(code)
                            state.holdTVKey(code)
                        } else if let held, arrow(g.location) != held {
                            release()
                        }
                    }
                    .onEnded { _ in
                        pressed = false
                        release()
                    }
            )
            .onChange(of: mouseDown) { _, down in      // a gesture the system cancels has no onEnded
                if !down {
                    pressed = false
                    release()
                }
            }
            .onReceive(NotificationCenter.default.publisher(for: NSPopover.didCloseNotification)) { _ in release() }
            .onDisappear { release() }
    }

    private func release() {
        guard held != nil else { return }
        held = nil
        state.releaseTVKey()
    }
}

/// The arrows on one disc around OK. Anywhere in a quarter of the disc is that arrow.
/// Port: one piece, like a TV remote's ring — the arrows are chevrons on the disc, not four
/// round keys on it; the quarter under the mouse lights up, and the one pressed (by the mouse
/// or the Mac keyboard) takes the accent.
struct DPadRingView: View {
    @ObservedObject var state: AppState
    @Environment(\.flingKeyScale) private var keyScale
    @Environment(\.colorScheme) private var scheme
    @ObservedObject private var store = PanelLayoutStore.shared
    @State private var hover: Int32?
    @State private var held: Int32?
    @State private var flash: Int32?

    private static let arrows: [(code: Int32, symbol: String, name: String, angle: Double)] = [
        (ATVKeyCode.dpadUp, "chevron.up", "Up", -90), (ATVKeyCode.dpadRight, "chevron.right", "Right", 0),
        (ATVKeyCode.dpadDown, "chevron.down", "Down", 90), (ATVKeyCode.dpadLeft, "chevron.left", "Left", 180),
    ]

    var body: some View {
        let diameter = 124 * keyScale
        let okRadius = 20 * keyScale
        let r = diameter / 2 - 19 * keyScale   // arrow centres, just inside the rim
        let lit = held ?? flash
        return ZStack {
            disc
            ForEach(Self.arrows, id: \.code) { a in
                let on = lit == a.code
                Quarter(angle: a.angle, inner: okRadius + 4 * keyScale)
                    .fill(on ? Color.accentColor.opacity(0.28)
                             : Color.primary.opacity(hover == a.code ? 0.07 : 0))
                    .padding(3 * keyScale)
                    .allowsHitTesting(false)
                Image(systemName: a.symbol)
                    .font(.system(size: 14 * keyScale, weight: .bold))
                    .foregroundStyle(on ? Color.accentColor : (hover == a.code ? Color.primary : Color.secondary))
                    .scaleEffect(on ? 0.88 : 1)
                    .offset(x: r * cos(a.angle * .pi / 180), y: r * sin(a.angle * .pi / 180))
                    .allowsHitTesting(false)
                    .accessibilityElement()
                    .accessibilityLabel(RemoteRU.keyName(a.name))
                    .accessibilityAddTraits(.isButton)
                    .accessibilityAction { Task { await state.pressTVKey(a.code) } }
            }
            Color.clear
                .contentShape(Circle())
                .modifier(ArrowHold(state: state, arrow: { p in
                    DPadRing.arrow(at: p, diameter: diameter, okRadius: okRadius)
                }, onHeld: { code in held = code }))
                .onContinuousHover { phase in
                    if case .active(let p) = phase { hover = DPadRing.arrow(at: p, diameter: diameter, okRadius: okRadius) }
                    else { hover = nil }
                }
                .accessibilityHidden(true)
            KeyButton(label: "OK", size: 40, accented: true, state: state, code: ATVKeyCode.dpadCenter)
        }
        .frame(width: diameter, height: diameter)
        .animation(.easeOut(duration: 0.1), value: lit)
        .animation(.easeOut(duration: 0.12), value: hover)
        .onReceive(NotificationCenter.default.publisher(for: RemoteKeyFlash.name)) { note in
            // the Mac keyboard's arrows light their quarter for a moment
            guard let code = note.userInfo?["code"] as? Int32, Self.arrows.contains(where: { $0.code == code }) else { return }
            flash = code
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.16) { if flash == code { flash = nil } }
        }
    }

    /// The disc in the keys' look (KeyLook.ring): one raised piece for Raised, see-through for
    /// Glass, an outline for Outline / High contrast, a faint disc for "No fill" (the quarters
    /// need something to sit on).
    @ViewBuilder private var disc: some View {
        let c = KeyColors(dark: scheme == .dark)
        if let ring = store.look.ring {
            KeyBody(shape: Circle(), effect: ring.effect, dark: c.dark,
                    fill: ring.fill == .tonal ? Color.primary.opacity(0.05) : c.fill(ring.fill))
                .overlay(Circle().strokeBorder(c.line(ring.line), lineWidth: ring.lineWidth))
        } else {
            Circle().fill(Color.primary.opacity(0.04))
        }
    }
}

/// A quarter of the ring around `angle` (degrees, 0 = right, clockwise), from `inner` to the rim.
private struct Quarter: Shape {
    let angle: Double
    let inner: CGFloat

    func path(in rect: CGRect) -> Path {
        let c = CGPoint(x: rect.midX, y: rect.midY), outer = min(rect.width, rect.height) / 2
        let gap = 2.5      // degrees left between quarters
        var p = Path()
        p.addArc(center: c, radius: outer, startAngle: .degrees(angle - 45 + gap), endAngle: .degrees(angle + 45 - gap), clockwise: false)
        p.addArc(center: c, radius: inner, startAngle: .degrees(angle + 45 - gap), endAngle: .degrees(angle - 45 + gap), clockwise: true)
        p.closeSubpath()
        return p
    }
}

/// Port: four keycaps in the inverted-T (↑ over ← ↓ →, or W over A S D), for the scheme switch.
private struct MiniKeys: View {
    let top: String
    let row: [String]
    var body: some View {
        VStack(spacing: 1.5) {
            cap(top)
            HStack(spacing: 1.5) { ForEach(row, id: \.self) { cap($0) } }
        }
    }
    private func cap(_ t: String) -> some View {
        Text(verbatim: t).font(.system(size: 7, weight: .bold, design: .rounded))
            .frame(width: 9.5, height: 9.5)
            .overlay(RoundedRectangle(cornerRadius: 2.5).strokeBorder(lineWidth: 0.8))
    }
}

/// Back / Home under the ring: a capsule with the key's icon and name.
struct WideKey: View {
    let symbol: String
    let label: String
    @ObservedObject var state: AppState
    let code: Int32

    @State private var hovering = false
    @State private var flash = false
    @Environment(\.flingKeyScale) private var keyScale

    var body: some View { if state.hasKey(code) { key } }         // port: not on a TV without it

    private var key: some View {
        let h = 28 * keyScale
        return Button {
            Task { await state.pressTVKey(code) }
        } label: {
            HStack(spacing: h * 0.2) {
                Image(systemName: symbol).font(.system(size: h * 0.46, weight: .semibold))     // ×1.2
                Text(tr(label)).font(.system(size: h * 0.4, weight: .semibold)).lineLimit(1)
            }
            // port: Settings → Panel layout → Keys / Shape (PanelLookUI.swift)
            .modifier(KeyFace(hovering: hovering, flash: flash, width: 92 * keyScale, height: h))
        }
        .buttonStyle(KeyPressStyle())
        .onHover { hovering = $0 }
        .onReceive(NotificationCenter.default.publisher(for: RemoteKeyFlash.name)) { note in
            guard note.userInfo?["code"] as? Int32 == code else { return }
            flash = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) { flash = false }
        }
    }
}

/// Wide pill key: the volume cluster.
struct KeyPill: View {
    let symbol: String
    let label: String
    @ObservedObject var state: AppState
    let code: Int32

    @State private var hovering = false

    var body: some View { if state.hasKey(code) { key } }         // port: not on a TV without it

    private var key: some View {
        Button {
            Task { await state.pressTVKey(code) }
        } label: {
            // Port: the icon alone (it says it); the words are the tooltip and VoiceOver's label.
            Image(systemName: symbol)
                .font(.system(size: 13))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 5)
                .modifier(PillFace(hovering: hovering, radius: 5))      // the keys' look
        }
        .buttonStyle(KeyPressStyle())
        .help(tr(label))
        .accessibilityLabel(tr(label))
        .onHover { hovering = $0 }
    }
}

/// App launcher chip; `active` marks the app the TV reports as foreground.
struct AppChip: View {
    let name: String
    var icon: NSImage? = nil          // port: the app's icon read from the TV (TVHelperUI.swift)
    var active = false
    let action: () -> Void

    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 3) {
                if let icon {
                    Image(nsImage: icon).resizable().interpolation(.high)
                        .frame(width: 14, height: 14)
                        .clipShape(RoundedRectangle(cornerRadius: 3))
                }
                Text(name)                   // data: an app called "Home" stays so
                    .font(.system(size: 10.5, weight: active ? .semibold : .regular))
                    .foregroundStyle(active ? Color.accentColor : Color.primary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 5)
                .background(active ? Color.accentColor.opacity(0.18)
                            : hovering ? Color.accentColor.opacity(0.2)
                                       : Color.primary.opacity(0.06),
                            in: RoundedRectangle(cornerRadius: 5))
        }
        .buttonStyle(.plain)
        .onHover { hovering = $0 }
    }
}
