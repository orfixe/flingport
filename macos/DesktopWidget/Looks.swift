// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppIntents
import AppKit
import SwiftUI
import WidgetKit

/// Few keys, large ones, round as in Control Center and Apple's own TV remote there. Only power has a
/// colour. The system's own fills, text sizes and margins.
struct Key: View {
    let action: String, icon: String, name: String
    /// On the ring or the volume capsule: no face of its own.
    var bare = false
    @Environment(\.widgetRenderingMode) private var mode
    var body: some View {
        Button(intent: RemoteKey(action)) {
            if action == "power", mode != .fullColor {
                PowerFace()
            } else {
                Image(systemName: icon).font(.title3.weight(.semibold))
                    .foregroundStyle(lit ? AnyShapeStyle(.white) : AnyShapeStyle(.primary))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background { if !bare { Capsule().fill(lit ? AnyShapeStyle(.red) : AnyShapeStyle(.fill.secondary)) } }
                    .contentShape(Rectangle())
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel(name)
    }
    /// A solid colour only in full colour: tinted or dimmed by the system, white on it would vanish.
    private var lit: Bool { mode == .fullColor && action == "power" }

    /// A round key of the one size they all have.
    func round() -> some View { frame(width: Self.size, height: Self.size) }
    static let size: CGFloat = 52

    static func play(_ k: DeskRemote.PlayKey?, _ ru: Bool) -> Key {
        switch k {
        case .pause: return Key(action: "play_pause", icon: "pause.fill", name: ru ? "Пауза" : "Pause")
        case .play: return Key(action: "play_pause", icon: "play.fill", name: ru ? "Продолжить" : "Play")
        default: return of("play_pause", ru)
        }
    }

    static func of(_ a: String, _ ru: Bool, bare: Bool = false) -> Key {
        func k(_ icon: String, _ r: String, _ e: String) -> Key { Key(action: a, icon: icon, name: ru ? r : e, bare: bare) }
        switch a {
        case "power": return k("power", "Питание", "Power")
        case "play_pause": return k("playpause.fill", "Пауза", "Play / Pause")
        case "vol_down": return k("speaker.minus.fill", "Тише", "Volume down")
        case "vol_up": return k("speaker.plus.fill", "Громче", "Volume up")
        case "up": return k("chevron.up", "Вверх", "Up")
        case "down": return k("chevron.down", "Вниз", "Down")
        case "left": return k("chevron.left", "Влево", "Left")
        case "right": return k("chevron.right", "Вправо", "Right")
        case "back": return k("arrow.uturn.backward", "Назад", "Back")
        default: return k("house.fill", "Домой", "Home")
        }
    }
}

/// Power in the glass and tinted styles, where the system takes the colours away: a picture may keep its
/// own (macOS 15), so the key stays red there. Dimmed behind other windows it is at least the brightest.
struct PowerFace: View {
    var body: some View {
        if #available(macOS 15, *) {
            Image(nsImage: Self.picture).resizable().widgetAccentedRenderingMode(.fullColor).scaledToFit()
        } else {
            Image(systemName: "power").font(.title3.weight(.semibold))
                .frame(maxWidth: .infinity, maxHeight: .infinity).background(Capsule().fill(.primary.opacity(0.35)))
        }
    }
    static let picture: NSImage = {
        let side = Key.size * 3
        let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(side), pixelsHigh: Int(side), bitsPerSample: 8,
                                   samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                   bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        NSColor.systemRed.setFill()
        NSBezierPath(ovalIn: NSRect(x: 0, y: 0, width: side, height: side)).fill()
        let look = NSImage.SymbolConfiguration(pointSize: 45, weight: .semibold).applying(.init(paletteColors: [.white]))
        if let sign = NSImage(systemSymbolName: "power", accessibilityDescription: nil)?.withSymbolConfiguration(look) {
            let z = sign.size
            sign.draw(in: NSRect(x: (side - z.width) / 2, y: (side - z.height) / 2, width: z.width, height: z.height))
        }
        NSGraphicsContext.restoreGraphicsState()
        let image = NSImage(size: NSSize(width: Key.size, height: Key.size))
        image.addRepresentation(rep)
        return image
    }()
}

/// The arrows as one ring with OK in the middle. The keys are the ring's thirds: a widget's clicks go by
/// rectangles, and an arrow is its whole side, not only the chevron.
struct Ring: View {
    let russian: Bool, size: CGFloat
    var body: some View {
        let third = size / 3
        ZStack {
            Circle().fill(.fill.secondary)
            Grid(horizontalSpacing: 0, verticalSpacing: 0) {
                GridRow { Color.clear; Key.of("up", russian, bare: true); Color.clear }
                GridRow { Key.of("left", russian, bare: true); ok; Key.of("right", russian, bare: true) }
                GridRow { Color.clear; Key.of("down", russian, bare: true); Color.clear }
            }
            .frame(width: third * 3, height: third * 3)
        }
        .frame(width: size, height: size)
    }
    private var ok: some View {
        Button(intent: RemoteKey("ok")) {
            Text(verbatim: "OK").font(.title3.weight(.semibold))
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background { Circle().fill(.fill).padding(-5) }
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

/// The TV's name, the dot and what is on. A click on that line looks again.
struct Head: View {
    let e: Entry
    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            if let tv = e.state?.tv {
                Slide(text: tv, kind: .name, from: e.asked)
                Button(intent: RemoteKey("look")) {
                    HStack(spacing: Self.dotGap) {
                        Dot(e: e)
                        Slide(text: e.line, kind: .line, from: e.asked).foregroundStyle(.secondary)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            } else {
                Text(DeskRemote.Failure.noTV.text(russian: e.russian)).font(.headline).lineLimit(2)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
    static let dotGap: CGFloat = 6, dot: CGFloat = 8, gap: CGFloat = 10
}

/// One line. One that is too long glides to its end in half a minute, rests and begins again, for as long as
/// the widget is there: behind it stands a timer in FlingportSlide.ttf (macos/tools/make_widget_fonts.py), an
/// empty space the system makes wider every second, and the line is held at the right.
struct Slide: View {
    enum Kind { case name, line }
    let text: String, kind: Kind, from: Date
    @Environment(\.accessibilityReduceMotion) private var still
    var body: some View {
        GeometryReader { g in
            let size = Self.size(text, kind), over = size.width - g.size.width
            let line = Text(text).font(kind == .name ? .headline : .subheadline)
            if over <= 0 || still {
                line.lineLimit(1).frame(width: g.size.width, height: g.size.height, alignment: .leading)
            } else {
                let way = over + Self.fade
                Text("\(line)\(Text(from, style: .timer).font(.custom("FlingportSlide", fixedSize: way)))")
                    .multilineTextAlignment(.trailing).lineLimit(1)
                    .frame(width: size.width + way + 1, height: g.size.height, alignment: .trailing)
                    .offset(x: -way - 1)
                    .frame(width: g.size.width, height: g.size.height, alignment: .leading)
                    .clipped()
                    .mask {
                        HStack(spacing: 0) {
                            Rectangle()
                            LinearGradient(colors: [.black, .clear], startPoint: .leading, endPoint: .trailing).frame(width: Self.fade)
                        }
                    }
            }
        }
        .frame(height: kind == .name ? 17 : 15)
        .accessibilityElement().accessibilityLabel(text)
    }
    static let fade: CGFloat = 12
    static func size(_ text: String, _ kind: Kind) -> CGSize {
        let font = NSFont.preferredFont(forTextStyle: kind == .name ? .headline : .subheadline)
        let size = (text as NSString).size(withAttributes: [.font: font])
        return CGSize(width: ceil(size.width) + 1, height: size.height)
    }
}

/// Where what plays is: the time, a thin bar and the whole length. The system itself counts on, without
/// a new timeline; paused, it stands.
struct TimeRow: View {
    let e: Entry
    var body: some View {
        if let s = e.state, let at = s.shownPosition {
            let from = e.asked - at
            HStack(spacing: 8) {
                Group {
                    if s.playing {
                        Text(timerInterval: from...(from + (s.length ?? 86_400)), countsDown: false)
                    } else {
                        Text(verbatim: DeskRemote.clock(at))
                    }
                }
                .frame(width: at >= 3000 ? 48 : 36, alignment: .leading)
                if let length = s.length {
                    PlayedBar(from: from, at: at, length: length, playing: s.playing)
                    Text(verbatim: DeskRemote.clock(length))
                } else { Spacer(minLength: 0) }
            }
            .font(.caption.weight(.medium)).monospacedDigit().foregroundStyle(.secondary)
            .lineLimit(1).frame(height: 13)
        }
    }
}

/// How much of it has played. The system's own bar shows whole in a widget; this one is a timer in
/// FlingportBar.ttf (macos/tools/make_widget_fonts.py), 1/1000 em long for every second: it grows by itself.
struct PlayedBar: View {
    let from: Date, at: Double, length: Double, playing: Bool
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Rectangle().fill(.fill.secondary)
                if playing, length >= 60 {
                    Text(from, style: .timer)
                        .font(.custom("FlingportBar", fixedSize: g.size.width * 1000 / length)).foregroundStyle(.primary)
                        .multilineTextAlignment(.leading).lineLimit(1)
                        .frame(width: g.size.width, height: g.size.height, alignment: .leading)
                } else {
                    Rectangle().fill(.primary).frame(width: g.size.width * min(1, at / length))
                }
            }
            .clipShape(Capsule())
        }
        .frame(height: 4)
        .accessibilityHidden(true)
    }
}

/// Green while the TV is on and answers; blinks, a second lit and a second not, while something plays.
struct Dot: View {
    let e: Entry
    @Environment(\.accessibilityReduceMotion) private var still
    var body: some View {
        Group {
            if e.lit, e.state?.playing == true, !still {
                Circle().fill(.green.opacity(0.25)).overlay(alignment: .trailing) {
                    // the system moves a timer's text on by itself: its last digit is a dot or nothing (FlingportDot.ttf)
                    Text(Date(timeIntervalSince1970: 0), style: .timer)
                        .font(.custom("FlingportDot", fixedSize: Head.dot * 1.25)).foregroundStyle(.green)
                        .multilineTextAlignment(.trailing).lineLimit(1).fixedSize()
                        .offset(x: Head.dot * 0.125)
                }
                .frame(width: Head.dot, height: Head.dot).clipShape(Circle())
            } else {
                Circle().fill(e.lit ? AnyShapeStyle(.green) : AnyShapeStyle(.tertiary)).frame(width: Head.dot, height: Head.dot)
            }
        }
        .accessibilityHidden(true)
    }
}

/// Quieter, the level as the TV said it, louder: one capsule. A click on the bar sets that level (a widget
/// can't be dragged in); a TV that takes only the keys has no bar.
struct VolumePlate: View {
    let e: Entry
    var wide = true
    private var bar: Int? { wide && e.state?.setsLevel == true ? e.state?.knownVolume : nil }
    var body: some View {
        HStack(spacing: 0) {
            Key.of("vol_down", e.russian, bare: true).frame(maxWidth: wide ? 52 : .infinity)
            HStack(spacing: 8) {
                if let v = bar { LevelBar(level: e.state?.muted == true ? 0 : v, russian: e.russian) }
                Text(e.state?.level ?? "…").font(.callout.weight(.semibold)).monospacedDigit()
                    .lineLimit(e.state?.muted == true && !wide ? 2 : 1).multilineTextAlignment(.center)     // «Без звука»
                    .minimumScaleFactor(0.7).frame(minWidth: bar == nil ? 0 : 42)
            }
            .frame(maxWidth: wide ? .infinity : 48)
            Key.of("vol_up", e.russian, bare: true).frame(maxWidth: wide ? 52 : .infinity)
        }
        .frame(height: Key.size)
        .background(Capsule().fill(.fill.secondary))
    }
}

/// A bar of 21 keys, 0 to 100 % by 5, over the picture of one slider.
struct LevelBar: View {
    let level: Int, russian: Bool
    static let steps = 20
    var body: some View {
        GeometryReader { g in
            let knob: CGFloat = 16, run = g.size.width - knob, x = run * CGFloat(min(100, max(0, level))) / 100
            ZStack(alignment: .leading) {
                Capsule().fill(.fill).frame(height: 6)
                Capsule().fill(.primary).frame(width: x + knob / 2, height: 6)
                Circle().fill(.primary).frame(width: knob, height: knob).offset(x: x)
                HStack(spacing: 0) {
                    ForEach(0...Self.steps, id: \.self) { i in
                        Button(intent: RemoteKey("volume", level: i * 100 / Self.steps)) {
                            Color.clear.frame(maxWidth: .infinity, maxHeight: .infinity).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("\(russian ? "Громкость" : "Volume") \(i * 100 / Self.steps) %")
                    }
                }
            }
            .frame(maxHeight: .infinity)
        }
    }
}

struct MainLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: Head.gap) {
                Head(e: e)
                Key.play(e.state?.playKey, e.russian).round()
                Key.of("power", e.russian).round()
            }
            Spacer(minLength: 5)
            TimeRow(e: e)
            Spacer(minLength: 5)
            VolumePlate(e: e)
        }
    }
}

struct SmallLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 6) {      // «приложении» needs 64 points of the narrowest widget
                Key.of("power", e.russian).round()
                Text(said ?? "").font(.caption.weight(.medium)).foregroundStyle(.secondary)
                    .lineLimit(3).minimumScaleFactor(0.7)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            Spacer(minLength: 8)
            VolumePlate(e: e, wide: false)
        }
    }
    /// A press or a reason for its few seconds, else the TV's name.
    private var said: String? {
        e.state?.tv == nil ? DeskRemote.Failure.noTV.text(russian: e.russian) : e.passing ? e.line : e.state?.tv
    }
}

struct PadLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: Head.gap) {
                Head(e: e)
                Key.play(e.state?.playKey, e.russian).round()
                Key.of("power", e.russian).round()
            }
            Spacer(minLength: 4)
            TimeRow(e: e)
            Spacer(minLength: 4)
            HStack(alignment: .bottom, spacing: 0) {
                Key.of("back", e.russian).round()
                Spacer(minLength: 0)
                Ring(russian: e.russian, size: 176)
                Spacer(minLength: 0)
                Key.of("home", e.russian).round()
            }
            Spacer(minLength: 4)
            VolumePlate(e: e)
        }
    }
}

/// FlingPort isn't running: a click anywhere opens it.
struct ClosedLook: View {
    let russian: Bool
    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: "tv").font(.title).foregroundStyle(.secondary)
            Text(DeskRemote.Failure.closed.text(russian: russian)).font(.callout).multilineTextAlignment(.center)
        }
    }
}
