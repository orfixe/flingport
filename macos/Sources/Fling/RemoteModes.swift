// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import AppKit
import FlingKit

/// Port (Windows `fling_remote.ModeStack`): a segmented switch under the app grid —
/// Arrows (the d-pad), Touchpad, Numbers, Media — over pages laid in one ZStack, so the
/// panel keeps its height when switching. The choice is remembered (`remoteMode`).
struct RemoteModes<Arrows: View>: View {
    @ObservedObject var state: AppState
    /// Settings → Panel layout → Remote: only this page, without the tabs (D-pad / Media).
    var only: RemoteMode? = nil
    @ViewBuilder let arrows: () -> Arrows
    @AppStorage(RemoteMode.defaultsKey) private var modeRaw = RemoteMode.dpad.rawValue

    /// A page with no key for the chosen TV has no tab; chosen before, the arrows stand in.
    private var pages: [RemoteMode] { state.remotePages }
    private var mode: RemoteMode {
        if let only { return only }
        let m = RemoteMode(rawValue: modeRaw) ?? .dpad
        return pages.contains(m) ? m : .dpad
    }

    var body: some View {
        VStack(spacing: 0) {
            if only == nil {
                tabs.padding(.horizontal, 14)
            }

            ZStack {
                page(.dpad) { arrows() }
                page(.touch) { TouchpadPage(state: state, active: mode == .touch) }
                page(.num) { NumbersPage(state: state) }
                page(.media) { MediaPage(state: state) }
            }
            .background(TVScrollArea())
        }
    }

    private var tabs: some View {
        ModeTabs(pages: pages, mode: Binding(get: { mode }, set: { modeRaw = $0.rawValue }))
            .help(tr("Remote: arrows, touchpad, number keys or media keys"))
    }

    @ViewBuilder
    private func page<P: View>(_ m: RemoteMode, @ViewBuilder _ content: () -> P) -> some View {
        // one page alone: the others are left out, so the panel is as high as that page
        if only == nil || only == m { pageBody(m, content) }
    }

    private func pageBody<P: View>(_ m: RemoteMode, _ content: () -> P) -> some View {
        let on = m == mode
        return content()
            .frame(maxWidth: .infinity)
            .opacity(on ? 1 : 0)
            .allowsHitTesting(on)
            .accessibilityHidden(!on)
            .disabled(!on)                       // Tab went to the keys of the pages that don't show
    }
}

/// The switch of the pages: one capsule as "Apps" and the keys' switch below, the chosen page on a light
/// accent that slides to the next one (at once with motion off).
private struct ModeTabs: View {
    let pages: [RemoteMode]
    @Binding var mode: RemoteMode
    @State private var hover: RemoteMode?
    @Namespace private var place

    var body: some View {
        TabParts {
            ForEach(pages, id: \.self) { m in
                let on = m == mode
                Button {
                    animate(.easeOut(duration: 0.18)) { mode = m }
                } label: {
                    Text(tr(m.title))
                        .font(.system(size: 11.5, weight: on ? .semibold : .medium))
                        .lineLimit(1).minimumScaleFactor(WordRoom.leastTab)
                        .foregroundStyle(on ? Color.accentColor : hover == m ? Color.primary : Color.secondary)
                        .padding(.horizontal, WordRoom.tabEdge)
                        .frame(maxWidth: .infinity).frame(height: 32)
                        .background {
                            if on {
                                Capsule().fill(Color.accentColor.opacity(0.18)).padding(3)
                                    .matchedGeometryEffect(id: "chosen", in: place)
                            }
                        }
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .onHover { inside in if inside { hover = m } else if hover == m { hover = nil } }
            }
        }
        .background(Color.primary.opacity(0.06), in: Capsule())
        // VoiceOver: one of several, as the system's own switch
        .accessibilityRepresentation {
            Picker(tr("The remote"), selection: $mode) {
                ForEach(pages, id: \.self) { m in Text(tr(m.title)).tag(m) }
            }
            .pickerStyle(.segmented)
        }
    }
}

/// One row of the switch's parts, as wide as it is let (WordRoom.parts).
private struct TabParts: Layout {
    private func asked(_ subviews: Subviews) -> [CGSize] { subviews.map { $0.sizeThatFits(.unspecified) } }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let a = asked(subviews), sum = a.map(\.width).reduce(0, +)
        let w = proposal.width ?? sum
        return CGSize(width: w.isFinite ? w : sum, height: a.map(\.height).max() ?? 0)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        for (v, w) in zip(subviews, WordRoom.parts(asked(subviews).map(\.width), room: bounds.width)) {
            v.place(at: CGPoint(x: x, y: bounds.minY), proposal: ProposedViewSize(width: w, height: bounds.height))
            x += w
        }
    }
}

// MARK: - touchpad

/// Back · the pad · Home. Drag on the pad = arrows, click = OK, right-click = Back,
/// middle-click = Home. (Two-finger scrolling anywhere on the panel moves too: ScrollRemote.)
private struct TouchpadPage: View {
    @ObservedObject var state: AppState
    let active: Bool

    var body: some View {
        HStack(alignment: .bottom, spacing: 8) {
            KeyButton(symbol: "arrow.uturn.backward", size: 30, state: state, code: ATVKeyCode.back)
                .named(tr("Back"))
            Touchpad(state: state, active: active)
                .frame(width: 196, height: 140)
            KeyButton(symbol: "house", size: 30, state: state, code: ATVKeyCode.home)
                .named(tr("Home"))
        }
        .padding(.top, 10).padding(.bottom, 8)
    }
}

private struct Touchpad: View {
    @ObservedObject var state: AppState
    let active: Bool
    @State private var finger: CGPoint?
    @State private var flash: Int32?

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 14)
                .fill(finger != nil ? Color.accentColor.opacity(0.08) : Color.primary.opacity(0.045))
            RoundedRectangle(cornerRadius: 14)
                .strokeBorder(Color.primary.opacity(0.08), lineWidth: 0.5)
            if finger == nil {
                Text(tr("Drag on the pad for arrows\nClick for OK, right-click for Back"))
                    .font(.system(size: 10.5)).foregroundStyle(.tertiary)
                    .multilineTextAlignment(.center)
                    .padding(10)
            }
            GeometryReader { geo in
                if let f = finger {
                    Circle().fill(Color.accentColor.opacity(0.5))
                        .frame(width: 14, height: 14)
                        .position(f)
                }
                if let flash { edge(flash, in: geo.size) }
            }
            .environment(\.layoutDirection, .leftToRight)            // the finger counts from the left
            .allowsHitTesting(false)
            TouchpadSurface(active: active, onKey: press, onFinger: { finger = $0 })
        }
        .help(tr("Touchpad: drag for arrows, click for OK, right-click for Back, middle-click for Home"))
        // VoiceOver can't drag: a press is OK, the rest is in its actions
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(tr("Touchpad")).accessibilityAddTraits(.isButton)
        .accessibilityAction { press(ATVKeyCode.dpadCenter) }
        .accessibilityAction(named: RemoteRU.keyName("Up")) { press(ATVKeyCode.dpadUp) }
        .accessibilityAction(named: RemoteRU.keyName("Down")) { press(ATVKeyCode.dpadDown) }
        .accessibilityAction(named: RemoteRU.keyName("Left")) { press(ATVKeyCode.dpadLeft) }
        .accessibilityAction(named: RemoteRU.keyName("Right")) { press(ATVKeyCode.dpadRight) }
    }

    /// A short glow on the edge that was "pressed".
    @ViewBuilder private func edge(_ code: Int32, in size: CGSize) -> some View {
        let glow = Color.accentColor.opacity(0.4)
        switch code {
        case ATVKeyCode.dpadUp:
            Capsule().fill(glow).frame(width: size.width * 0.4, height: 4).position(x: size.width / 2, y: 6)
        case ATVKeyCode.dpadDown:
            Capsule().fill(glow).frame(width: size.width * 0.4, height: 4).position(x: size.width / 2, y: size.height - 6)
        case ATVKeyCode.dpadLeft:
            Capsule().fill(glow).frame(width: 4, height: size.height * 0.4).position(x: 6, y: size.height / 2)
        case ATVKeyCode.dpadRight:
            Capsule().fill(glow).frame(width: 4, height: size.height * 0.4).position(x: size.width - 6, y: size.height / 2)
        case ATVKeyCode.dpadCenter:
            Circle().fill(glow).frame(width: 32, height: 32).position(x: size.width / 2, y: size.height / 2)
        default:
            EmptyView()
        }
    }

    private func press(_ code: Int32) {
        Task { await state.pressTVKey(code) }
        flash = code
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.17) { if flash == code { flash = nil } }
    }
}

/// AppKit view for the pad: SwiftUI gestures don't see the right / middle buttons.
private struct TouchpadSurface: NSViewRepresentable {
    /// The page is only faded out when another one is shown; its cursor area is
    /// AppKit's and would still show the hand over that page (upstream PR #16).
    let active: Bool
    let onKey: (Int32) -> Void
    let onFinger: (CGPoint?) -> Void

    func makeNSView(context: Context) -> PadView {
        let v = PadView()
        v.active = active
        v.onKey = onKey; v.onFinger = onFinger
        return v
    }

    func updateNSView(_ v: PadView, context: Context) {
        v.onKey = onKey; v.onFinger = onFinger
        guard v.active != active else { return }
        v.active = active
        v.window?.invalidateCursorRects(for: v)
    }

    final class PadView: NSView {
        var active = true
        var onKey: (Int32) -> Void = { _ in }
        var onFinger: (CGPoint?) -> Void = { _ in }
        private var nav = TouchpadNav()
        private var start: CGPoint?
        private var last: CGPoint?
        private var moved = false
        private var downAt: TimeInterval = 0

        override var isFlipped: Bool { true }                 // y grows downwards, like SwiftUI
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

        override func resetCursorRects() {
            guard active else { return }
            addCursorRect(bounds, cursor: start == nil ? .openHand : .closedHand)
        }

        private func point(_ e: NSEvent) -> CGPoint { convert(e.locationInWindow, from: nil) }

        override func mouseDown(with e: NSEvent) {
            let p = point(e)
            start = p; last = p; moved = false
            downAt = e.timestamp
            nav.reset()
            NSCursor.closedHand.set()
            onFinger(p)
        }

        override func mouseDragged(with e: NSEvent) {
            guard let s = start, let l = last else { return }
            let p = point(e)
            for key in nav.drag(dx: p.x - l.x, dy: p.y - l.y) { onKey(key) }
            last = p
            if abs(p.x - s.x) + abs(p.y - s.y) > 6 { moved = true }
            onFinger(CGPoint(x: min(max(p.x, 0), bounds.width), y: min(max(p.y, 0), bounds.height)))
        }

        override func mouseUp(with e: NSEvent) {
            guard start != nil else { return }
            if !moved && e.timestamp - downAt < 0.6 { onKey(ATVKeyCode.dpadCenter) }
            start = nil; last = nil
            NSCursor.openHand.set()
            window?.invalidateCursorRects(for: self)
            onFinger(nil)
        }

        override func rightMouseDown(with e: NSEvent) { onKey(ATVKeyCode.back) }
        override func otherMouseDown(with e: NSEvent) { onKey(ATVKeyCode.home) }
    }
}

// MARK: - numbers

/// Digits with Back / OK, channel ±, and Input · Guide · Info · Settings. The Mac's digit
/// keys type digits too while this page is open (KeyRemote).
private struct NumbersPage: View {
    @ObservedObject var state: AppState

    var body: some View {
        HStack(alignment: .center, spacing: 14) {
            Grid(horizontalSpacing: 5, verticalSpacing: 5) {
                ForEach(0..<3) { r in
                    GridRow {
                        ForEach(1...3, id: \.self) { c in
                            let d = r * 3 + c
                            KeyButton(label: "\(d)", size: 30, state: state, code: TVKey.digit(d))
                        }
                    }
                }
                GridRow {
                    KeyButton(symbol: "arrow.uturn.backward", size: 30, state: state, code: ATVKeyCode.back)
                        .named(tr("Back"))
                    KeyButton(label: "0", size: 30, state: state, code: TVKey.digit(0))
                    KeyButton(label: "OK", size: 30, accented: true, state: state, code: ATVKeyCode.dpadCenter)
                }
            }
            .environment(\.layoutDirection, .leftToRight)            // 1 2 3 on a Mac in Arabic too
            VStack(spacing: 5) {
                KeyButton(symbol: "chevron.up", size: 30, state: state, code: TVKey.channelUp)
                    .named(tr("Channel +"))
                if state.hasAny([TVKey.channelUp, TVKey.channelDown]) {
                    Text(tr("CH")).font(.system(size: 9.5, weight: .bold)).foregroundStyle(.tertiary)
                }
                KeyButton(symbol: "chevron.down", size: 30, state: state, code: TVKey.channelDown)
                    .named(tr("Channel −"))
            }
            VStack(spacing: 5) {
                TextKey(title: "Input", help: "Input source (HDMI, antenna…)", state: state, code: TVKey.input)
                TextKey(title: "Guide", help: "TV guide", state: state, code: TVKey.guide)
                TextKey(title: "Info", help: "Programme info", state: state, code: TVKey.info)
                TextKey(title: "Settings", help: "Settings", state: state, code: TVKey.settings)
            }
            .frame(width: 92)
        }
        .padding(.top, 10).padding(.bottom, 8)
    }
}

// MARK: - media

private struct MediaPage: View {
    @ObservedObject var state: AppState
    @State private var playHover = false

    var body: some View {
        VStack(spacing: 10) {
            HStack(spacing: 10) {
                KeyButton(symbol: "backward.end.fill", size: 30, state: state, code: TVKey.previous)
                    .named(tr("Previous track"))
                KeyButton(symbol: "backward.fill", size: 34, state: state, code: TVKey.rewind)
                    .named(tr("Rewind"))
                if state.hasKey(ATVKeyCode.mediaPlayPause) || state.panel == .casting { playPause }
                KeyButton(symbol: "forward.fill", size: 34, state: state, code: TVKey.fastForward)
                    .named(tr("Fast-forward"))
                KeyButton(symbol: "forward.end.fill", size: 30, state: state, code: TVKey.next)
                    .named(tr("Next track"))
            }
            .environment(\.layoutDirection, .leftToRight)            // back is on the left in Arabic too
            HStack(spacing: 6) {
                KeyButton(symbol: "stop.fill", size: 30, state: state, code: TVKey.stop)
                    .named(tr("Stop"))
                TextKey(title: "Subtitles", state: state, code: TVKey.captions)
                TextKey(title: "Audio track", state: state, code: TVKey.audioTrack)
            }
            .fixedSize()
            HStack(spacing: 8) {
                ColorKey(color: Color(red: 0.90, green: 0.28, blue: 0.25), help: "Red button", state: state, code: TVKey.red)
                ColorKey(color: Color(red: 0.20, green: 0.71, blue: 0.35), help: "Green button", state: state, code: TVKey.green)
                ColorKey(color: Color(red: 0.91, green: 0.76, blue: 0.18), help: "Yellow button", state: state, code: TVKey.yellow)
                ColorKey(color: Color(red: 0.23, green: 0.48, blue: 0.88), help: "Blue button", state: state, code: TVKey.blue)
            }
            .environment(\.layoutDirection, .leftToRight)            // the order every remote has
            if state.hasAny(RemoteMode.colours) {
                Text(tr("Colour buttons — for TV channels and teletext"))
                    .font(.system(size: 9.5)).foregroundStyle(.tertiary)
            }
        }
        .padding(.top, 12).padding(.bottom, 8)
    }

    /// While casting, Play / Pause drives the cast (the TV's key may not reach it).
    private var playPause: some View {
        Button {
            Task {
                if state.panel == .casting { await state.togglePlayPause() }
                else { await state.pressTVKey(ATVKeyCode.mediaPlayPause) }
            }
        } label: {
            Image(systemName: "playpause.fill").font(.system(size: 15, weight: .semibold))
                .modifier(KeyFace(accented: true, hovering: playHover, width: 44, height: 44))
        }
        .buttonStyle(KeyPressStyle())
        .onHover { playHover = $0 }
        .named(tr("Play / Pause"))
    }
}

// MARK: - keys

/// A rounded key with a word on it.
struct TextKey: View {
    let title: String
    var help: String? = nil
    @ObservedObject var state: AppState
    let code: Int32
    @State private var hovering = false

    var body: some View { if state.hasKey(code) { key } }         // port: not on a TV without it

    private var key: some View {
        Button {
            Task { await state.pressTVKey(code) }
        } label: {
            Text(tr(title))
                .font(.system(size: 11))
                .lineLimit(WordSize.lines(tr(title))).multilineTextAlignment(.center).minimumScaleFactor(0.75)       // "Einstellungen", "Programový průvodce"
                .frame(maxWidth: .infinity)
                .padding(.horizontal, 5)
                .frame(height: 30)                            // four of them are as high as the digits beside them
                .modifier(PillFace(hovering: hovering))      // the keys' look (PanelLookUI.swift)
        }
        .roomy(0, HitTarget.room(30), plain: false)
        .onHover { hovering = $0 }
        .help(tr(help ?? title))
    }
}

private struct ColorKey: View {
    let color: Color
    let help: String
    @ObservedObject var state: AppState
    let code: Int32
    @State private var hovering = false

    var body: some View { if state.hasKey(code) { key } }         // port: not on a TV without it

    private var key: some View {
        Button {
            Task { await state.pressTVKey(code) }
        } label: {
            Capsule().fill(color)
                .brightness(hovering ? 0.12 : 0)
                .frame(width: 30, height: 14)
                .contentShape(Capsule())
        }
        .roomy(HitTarget.room(30), HitTarget.room(14))
        .onHover { hovering = $0 }
        .help(tr(help))
        .accessibilityLabel(tr(help))
    }
}
