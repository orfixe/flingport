// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

// Port (PC panel 0.10.7): the remote keys in the look chosen in Settings → Panel layout
// (Keys × Shape), and the now-playing card — a 16:9 cover that fades in over the previous
// one, a title on up to two lines, a progress bar that glides between the TV's reports.
// The decisions are in FlingKit/PanelLook.swift (tested); this file only draws them.

private struct KeyPressedKey: EnvironmentKey { static let defaultValue = false }

extension EnvironmentValues {
    /// Set by `KeyPressStyle` while the mouse holds the key down.
    var flingKeyPressed: Bool {
        get { self[KeyPressedKey.self] }
        set { self[KeyPressedKey.self] = newValue }
    }
}

/// A plain button that tells its label it is held down (for `KeyFace`).
struct KeyPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.environment(\.flingKeyPressed, configuration.isPressed)
    }
}

/// A remote key's body: fill, ink, outline and shape from `KeyLook`; the accent while pressed
/// (or flashed by the Mac keyboard); a little smaller while pressed unless motion is reduced.
/// Raised stands on a soft shadow that goes as it is pressed in, with a lit top edge; Glass
/// has light on its top half (desktop fling_app.paint_body). `look`: a sample in Settings.
struct KeyFace: ViewModifier {
    var accented = false
    var ringArrow = false
    var danger = false
    var hovering = false
    var flash = false
    var width: CGFloat
    var height: CGFloat
    var look: KeyLook? = nil
    @ObservedObject private var store = PanelLayoutStore.shared
    @Environment(\.flingKeyPressed) private var mousePressed
    @Environment(\.colorScheme) private var scheme
    @ObservedObject private var motion = Motion.shared

    static let red = Color(red: 0.898, green: 0.282, blue: 0.302)

    func body(content: Content) -> some View {
        let look = look ?? store.look
        let pressed = flash || mousePressed
        let paint = pressed ? look.pressedPaint(accented: accented) : look.paint(accented: accented, ringArrow: ringArrow)
        let shape = RoundedRectangle(cornerRadius: look.cornerRadius(width: width, height: height),
                                     style: look.shape == .squircle ? .continuous : .circular)
        let c = KeyColors(dark: scheme == .dark)
        return content
            .foregroundStyle(danger && !pressed ? Self.red : c.ink(paint.ink))
            .frame(width: width, height: height)
            .background(KeyBody(shape: shape, effect: danger ? .flat : paint.effect, pressed: pressed, dark: c.dark,
                                fill: danger ? Self.red.opacity(pressed ? 0.4 : hovering ? 0.28 : 0.16)
                                             : hovering && !pressed ? c.hover(paint.hover, over: paint.fill) : c.fill(paint.fill)))
            .overlay(shape.strokeBorder(c.line(paint.line), lineWidth: paint.lineWidth(accented: accented)))
            .contentShape(shape)
            .scaleEffect(KeyLook.pressScale(pressed: pressed, reduceMotion: !motion.on))
            .animation(motion.on ? .easeOut(duration: 0.12) : nil, value: pressed)
            .animation(motion.on ? .easeOut(duration: 0.12) : nil, value: hovering)
    }
}

/// A key's (or the D-pad disc's) body in `shape` with what its style adds.
struct KeyBody<S: InsettableShape>: View {
    let shape: S
    let effect: KeyLook.Effect
    var pressed = false
    let dark: Bool
    let fill: Color

    var body: some View {
        let k = (dark ? 1.8 : 1.0) * (pressed ? 0 : 1)        // the shadow goes as the key is pressed in
        let top = effect == .glass ? (dark ? 0.10 : 0.55) : (dark ? 0.07 : 0.8)
        let light = LinearGradient(stops: [.init(color: .white.opacity(top * (pressed ? 0.4 : 1)), location: 0),
                                           .init(color: .white.opacity(0), location: 0.6)],
                                   startPoint: .top, endPoint: .bottom)
        return shape.fill(fill)
            .shadow(color: .black.opacity(effect == .raised ? min(1, 0.12 * k) : 0), radius: 0.8, y: 0.8)
            .shadow(color: .black.opacity(effect == .raised ? min(1, 0.08 * k) : 0), radius: 2, y: 1.8)
            .overlay {
                if effect == .glass {
                    shape.fill(LinearGradient(stops: [.init(color: .white.opacity(top * 0.5), location: 0),
                                                      .init(color: .white.opacity(0), location: 0.6)],
                                              startPoint: .top, endPoint: .bottom))
                }
            }
            .overlay {
                if effect != .flat { shape.inset(by: 0.5).stroke(light, lineWidth: 1) }     // a lit top edge
            }
    }
}

/// The colour roles of `KeyLook` in the current theme (desktop key_colors, soft_fill, glass_fill).
@MainActor
struct KeyColors {
    let dark: Bool

    /// The window behind the panel, as a solid colour (High contrast's keys).
    var window: Color { Look.shared.window }
    /// The text colour, solid.
    var text: Color { dark ? .white : .black }

    func fill(_ f: KeyLook.Fill) -> Color {
        switch f {
        case .clear: return .clear
        case .tonal: return Color.primary.opacity(0.07)
        case .accentSoft: return Color.accentColor.opacity(0.16)
        case .accent: return Color.accentColor
        case .raised: return dark ? Color.white.opacity(0.10) : Color.white.opacity(0.88)
        case .glass: return dark ? Color.white.opacity(0.08) : Color.white.opacity(0.59)
        case .accentGlass: return Color.accentColor.opacity(0.24)
        case .window: return window
        case .ink: return text
        }
    }

    func hover(_ h: KeyLook.Hover, over f: KeyLook.Fill) -> Color {
        switch h {
        case .faint: return Color.primary.opacity(0.08)
        case .tonal: return Color.primary.opacity(0.11)
        case .accentSoft: return Color.accentColor.opacity(0.22)
        case .accentLight: return Color.accentColor.opacity(0.82)
        case .lift: return f == .accentSoft ? Color.accentColor.opacity(0.22) : (dark ? Color.white.opacity(0.16) : Color.white)
        case .glassLight: return f == .accentGlass ? Color.accentColor.opacity(0.34)
                                                   : (dark ? Color.white.opacity(0.14) : Color.white.opacity(0.85))
        case .contrast: return dark ? Color(white: 0.24) : Color(white: 0.84)
        case .inkSoft: return dark ? Color(white: 0.82) : Color(white: 0.18)
        }
    }

    func ink(_ i: KeyLook.Ink) -> Color {
        switch i {
        case .normal: return .primary
        case .accent: return .accentColor
        case .onAccent: return .white
        case .window: return window
        }
    }

    func line(_ l: KeyLook.Line) -> Color {
        switch l {
        case .none: return .clear
        case .subtle: return Color.primary.opacity(0.28)
        case .accent: return .accentColor
        case .glass: return Color.primary.opacity(dark ? 0.16 : 0.13)
        case .accentGlass: return Color.accentColor.opacity(0.6)
        case .firm: return text
        }
    }
}

/// A key that is not round (a word, the volume pills): the colours, outline and body of the
/// keys' look with its own corner radius, so the panel's keys read as one set.
struct PillFace: ViewModifier {
    var hovering = false
    var active = false
    var radius: CGFloat = 6
    @ObservedObject private var store = PanelLayoutStore.shared
    @Environment(\.flingKeyPressed) private var mousePressed
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        let look = store.look
        let paint = mousePressed ? look.pressedPaint(accented: false) : look.paint(accented: false)
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        let c = KeyColors(dark: scheme == .dark)
        let fill: Color = active ? Color.accentColor.opacity(0.18)
            : hovering && !mousePressed ? c.hover(paint.hover, over: paint.fill) : c.fill(paint.fill)
        return content
            .foregroundStyle(active ? Color.accentColor : c.ink(paint.ink))
            .background(KeyBody(shape: shape, effect: paint.effect, pressed: mousePressed, dark: c.dark, fill: fill))
            .overlay(shape.strokeBorder(c.line(paint.line), lineWidth: paint.line == .firm ? 1.5 : 1))
            .contentShape(shape)
    }
}

// MARK: - now playing

/// Covers already seen show at once; a failed load is tried again (the first request can
/// be lost while the network wakes up).
@MainActor
final class CoverCache {
    static let shared = CoverCache()
    private var images: [URL: NSImage] = [:]
    private var order: [URL] = []

    func cached(_ url: URL) -> NSImage? { images[url] }

    func load(_ url: URL) async -> NSImage? {
        if let i = images[url] { return i }
        for attempt in 0..<3 {
            if attempt > 0 { try? await Task.sleep(nanoseconds: 1_500_000_000) }
            if Task.isCancelled { return nil }
            if case let (data, resp)? = try? await URLSession.shared.data(from: url),
               (resp as? HTTPURLResponse).map({ (200..<300).contains($0.statusCode) }) ?? true,
               let img = NSImage(data: data) {
                images[url] = img
                order.append(url)
                if order.count > 24 { images[order.removeFirst()] = nil }
                return img
            }
        }
        return nil
    }
}

/// The 16:9 cover of what plays; a new cover fades in over the previous one.
struct NowPlayingCover: View {
    let url: URL?
    @State private var shown: (url: URL, image: NSImage)?

    var body: some View {
        ZStack {
            LinearGradient(colors: [Color(red: 0.18, green: 0.23, blue: 0.32),
                                    Color(red: 0.29, green: 0.20, blue: 0.32)],
                           startPoint: .topLeading, endPoint: .bottomTrailing)
            if let shown {
                picture(shown.image)
                    .id(shown.url)
                    .transition(.opacity)
            } else {
                Image(systemName: "play.fill").font(.system(size: 26)).foregroundStyle(.white.opacity(0.35))
            }
        }
        .aspectRatio(NowPlayingCard.aspect, contentMode: .fit)
        .frame(maxWidth: .infinity)
        .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
        .task(id: url) {
            guard let url else { set(nil); return }
            if let img = CoverCache.shared.cached(url) { set((url, img)); return }
            if let img = await CoverCache.shared.load(url), !Task.isCancelled { set((url, img)) }
        }
    }

    private func set(_ v: (url: URL, image: NSImage)?) {
        guard v?.url != shown?.url else { return }
        animate(.easeInOut(duration: 0.35)) { shown = v }
    }

    /// Wide covers fill the card; a square or upright one is shown whole over a blurred copy.
    @ViewBuilder private func picture(_ img: NSImage) -> some View {
        switch NowPlayingCard.fit(imageWidth: img.size.width, imageHeight: img.size.height) {
        case .fill:
            Color.clear.overlay(Image(nsImage: img).resizable().interpolation(.high).aspectRatio(contentMode: .fill))
                .clipped()
        case .fit:
            ZStack {
                Color.clear.overlay(Image(nsImage: img).resizable().aspectRatio(contentMode: .fill))
                    .blur(radius: 18).opacity(0.55).clipped()
                Image(nsImage: img).resizable().interpolation(.high).aspectRatio(contentMode: .fit)
            }
        }
    }
}

/// The progress bar and the times under it, moved on smoothly between the TV's reports
/// while it plays (motion off: once a second).
struct GlidingProgress: View {
    let status: CastStatus
    /// A closed panel keeps its views: 30 pictures a second nobody sees took a tenth of a processor.
    var shown = true
    @State private var reportedAt = Date()
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        TimelineView(.animation(minimumInterval: NowPlayingCard.step(duration: status.duration, moving: motion.on), paused: !status.isPlaying || !shown)) { ctx in
            let at = NowPlayingCard.position(elapsed: status.elapsed, duration: status.duration,
                                             playing: status.isPlaying, reportedAt: reportedAt, now: ctx.date)
            let frac = NowPlayingCard.progress(elapsed: status.elapsed, duration: status.duration,
                                               playing: status.isPlaying, reportedAt: reportedAt, now: ctx.date)
            VStack(spacing: 5) {
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        Capsule().fill(Color.primary.opacity(0.18)).frame(height: 3)
                        Capsule().fill(Color.accentColor).frame(width: geo.size.width * frac, height: 3)
                    }
                }
                .frame(height: 3)
                HStack {
                    Text(Self.clock(at))
                    Spacer()
                    if let d = status.duration, d > (at ?? 0) { Text(RightToLeft.kept("−" + Self.clock(d - (at ?? 0)))) }
                }
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.secondary)
            }
        }
        .environment(\.layoutDirection, .leftToRight)                // as the keys under it
        .onChange(of: status, initial: true) { _, _ in reportedAt = Date() }
    }

    static func clock(_ t: TimeInterval?) -> String {
        guard let t, t.isFinite, t >= 0 else { return "0:00" }
        let total = Int(t.rounded(.down))
        let h = total / 3600, m = (total % 3600) / 60, s = total % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, s) : String(format: "%d:%02d", m, s)
    }
}
