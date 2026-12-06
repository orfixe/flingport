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
struct KeyFace: ViewModifier {
    var accented = false
    var ringArrow = false
    var danger = false
    var hovering = false
    var flash = false
    var width: CGFloat
    var height: CGFloat
    @ObservedObject private var store = PanelLayoutStore.shared
    @Environment(\.flingKeyPressed) private var mousePressed
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    static let red = Color(red: 0.898, green: 0.282, blue: 0.302)

    func body(content: Content) -> some View {
        let look = store.look
        let pressed = flash || mousePressed
        let paint = pressed ? KeyLook.pressed : look.paint(accented: accented, ringArrow: ringArrow)
        let shape = RoundedRectangle(cornerRadius: look.cornerRadius(width: width, height: height),
                                     style: look.shape == .squircle ? .continuous : .circular)
        return content
            .foregroundStyle(danger && !pressed ? Self.red : ink(paint.ink))
            .frame(width: width, height: height)
            .background(shape.fill(danger ? Self.red.opacity(pressed ? 0.4 : hovering ? 0.28 : 0.16)
                                          : hovering && !pressed ? hover(paint.hover) : fill(paint.fill)))
            .overlay(shape.strokeBorder(line(paint.line), lineWidth: accented ? 2 : 1.25))
            .contentShape(shape)
            .scaleEffect(KeyLook.pressScale(pressed: pressed, reduceMotion: reduceMotion))
            .animation(reduceMotion ? nil : .easeOut(duration: 0.12), value: pressed)
            .animation(reduceMotion ? nil : .easeOut(duration: 0.12), value: hovering)
    }

    private func fill(_ f: KeyLook.Fill) -> Color {
        switch f {
        case .clear: return .clear
        case .tonal: return Color.primary.opacity(0.07)
        case .accentSoft: return Color.accentColor.opacity(0.16)
        case .accent: return Color.accentColor
        }
    }

    private func hover(_ h: KeyLook.Hover) -> Color {
        switch h {
        case .faint: return Color.primary.opacity(0.08)
        case .tonal: return Color.primary.opacity(0.11)
        case .accentSoft: return Color.accentColor.opacity(0.22)
        case .accentLight: return Color.accentColor.opacity(0.82)
        }
    }

    private func ink(_ i: KeyLook.Ink) -> Color {
        switch i {
        case .normal: return .primary
        case .accent: return .accentColor
        case .onAccent: return .white
        }
    }

    private func line(_ l: KeyLook.Line) -> Color {
        switch l {
        case .none: return .clear
        case .subtle: return Color.primary.opacity(0.28)
        case .accent: return .accentColor
        }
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
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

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
        withAnimation(reduceMotion ? nil : .easeInOut(duration: 0.35)) { shown = v }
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
/// while it plays.
struct GlidingProgress: View {
    let status: CastStatus
    @State private var reportedAt = Date()

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !status.isPlaying)) { ctx in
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
                    if let d = status.duration, d > (at ?? 0) { Text("−" + Self.clock(d - (at ?? 0))) }
                }
                .font(.system(size: 10.5).monospacedDigit())
                .foregroundStyle(.secondary)
            }
        }
        .onChange(of: status, initial: true) { _, _ in reportedAt = Date() }
    }

    static func clock(_ t: TimeInterval?) -> String {
        guard let t, t.isFinite, t >= 0 else { return "0:00" }
        let total = Int(t.rounded(.down))
        let h = total / 3600, m = (total % 3600) / 60, s = total % 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, s) : String(format: "%d:%02d", m, s)
    }
}
