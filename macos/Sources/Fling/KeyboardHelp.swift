// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import FlingKit
import SwiftUI

/// Port: behind "?" beside the keyboard switch: a key of the Mac goes down, rises to the TV, and the TV
/// answers. One step after the other; a click on a step shows it. With motion off: still pictures.
struct KeyboardHelp: View {
    let scheme: KeyScheme
    /// The panel is open: a closed one draws nothing.
    var shown = true
    /// A fixed moment, for pictures.
    var moment: Double?
    /// The button that closes it; nil: none (pictures).
    var close: (() -> Void)?
    @State private var began = Date()
    @State private var chosen = KeyboardDemo.Step.move
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        if let moment {
            card(KeyboardDemo.frame(at: moment))
        } else if motion.on {
            TimelineView(.animation(minimumInterval: 1.0 / 60, paused: !shown)) { c in
                card(KeyboardDemo.frame(at: c.date.timeIntervalSince(began)))
            }
        } else {
            card(KeyboardDemo.frame(at: KeyboardDemo.still(of: chosen)))
        }
    }

    private func card(_ f: KeyboardDemo.Frame) -> some View {
        VStack(spacing: 8) {
            KeyboardFilm(f: f, wasd: scheme == .wasd).frame(height: KeyboardFilm.height)
                .accessibilityHidden(true)
            Text(tr(Self.caption(f.step, scheme))).font(.system(size: 12, weight: .semibold))
                .multilineTextAlignment(.center).lineLimit(2).minimumScaleFactor(0.9)
                .frame(maxWidth: .infinity, minHeight: 30)
            HStack(spacing: 2) {
                ForEach(KeyboardDemo.Step.allCases, id: \.self) { s in step(s, now: f.step == s) }
            }
            .fixedSize(horizontal: false, vertical: true)
            Text(tr("Works while this panel is open"))
                .font(.system(size: 10)).foregroundStyle(.secondary)
            if let close {
                Button(action: close) {
                    Text(tr("Close this help")).font(.system(size: 12, weight: .semibold)).foregroundStyle(.white)
                        .frame(maxWidth: .infinity).frame(height: 28)
                        .background(Color.accentColor, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(10)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }

    /// A fifth of the narrowest panel, less the edges.
    static let stepWidth = (PanelGeometry.widths["s"]! - 28 - 20 - 8) / 5 - 2

    private func step(_ s: KeyboardDemo.Step, now: Bool) -> some View {
        Button {
            chosen = s
            began = Date().addingTimeInterval(-KeyboardDemo.start(of: s))
        } label: {
            VStack(spacing: 2) {
                Text(verbatim: Self.keys(s, scheme)).font(.system(size: 11, weight: .semibold, design: .rounded))
                    .foregroundStyle(now ? Color.accentColor : .primary.opacity(0.75))
                    .lineLimit(s == .pause ? WordSize.lines(Self.keys(s, scheme)) : 1).multilineTextAlignment(.center)
                Text(tr(Self.name(s))).font(.system(size: WordSize.of(tr(Self.name(s)), size: 10, width: Self.stepWidth, least: 0.75))).foregroundStyle(now ? .primary : .secondary)
                    .lineLimit(WordSize.lines(tr(Self.name(s)))).multilineTextAlignment(.center)
            }
            .minimumScaleFactor(0.75)
            .padding(.horizontal, 1).padding(.vertical, 3).frame(maxWidth: .infinity, minHeight: 36, maxHeight: .infinity)
            .background(now ? Color.accentColor.opacity(0.16) : .clear, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(tr(Self.caption(s, scheme)))
        .accessibilityAddTraits(now ? .isSelected : [])
    }

    private static func keys(_ s: KeyboardDemo.Step, _ scheme: KeyScheme) -> String {
        let wasd = scheme == .wasd
        switch s {
        case .move: return wasd ? "WASD" : "↑↓←→"
        case .ok: return wasd ? "E ⏎" : "⏎"
        case .pause: return tr("Space")
        case .volume: return "− +"
        case .back: return wasd ? "Q ⌫" : "⌫"
        }
    }
    private static func name(_ s: KeyboardDemo.Step) -> String {
        switch s {
        case .move: return "Choose"
        case .ok: return "Open"
        case .pause: return "Pause"
        case .volume: return "Volume"
        case .back: return "Back"
        }
    }
    static func caption(_ s: KeyboardDemo.Step, _ scheme: KeyScheme) -> String {
        let wasd = scheme == .wasd
        switch s {
        case .move: return wasd ? "W A S D move the choice on the TV" : "The arrow keys move the choice on the TV"
        case .ok: return wasd ? "E or Return opens what is chosen" : "Return opens what is chosen"
        case .pause: return "Space pauses what you cast and plays it on"
        case .volume: return "− and + change the volume"
        case .back: return wasd ? "Q or Delete goes back" : "Delete goes back"
        }
    }
}

/// One picture of the film: the TV, and under it the keys of the Mac.
private struct KeyboardFilm: View {
    let f: KeyboardDemo.Frame, wasd: Bool
    private static let cap: CGFloat = 23, gap: CGFloat = 4, between: CGFloat = 12, tvSize = CGSize(width: 172, height: 97)
    private static let keysTop = tvSize.height + 24
    private static let keysWidth = 5 * cap + 3 * gap + between
    static let height = keysTop + 2 * (cap + gap) + 16 + 2

    /// Where each key is; the letters that do the same as an arrow or a named key take its place.
    private func place(_ k: KeyboardDemo.Key, _ width: CGFloat) -> CGRect {
        let u = Self.cap + Self.gap, left = (width - Self.keysWidth) / 2, right = 3 * u - Self.gap + Self.between
        func at(_ x: CGFloat, _ y: CGFloat) -> CGRect { CGRect(x: left + x, y: Self.keysTop + y, width: Self.cap, height: Self.cap) }
        switch k {
        case .up: return at(u, 0)
        case .left: return at(0, u)
        case .down: return at(u, u)
        case .right: return at(2 * u, u)
        case .minus: return at(right, 0)
        case .plus: return at(right + u, 0)
        case .back: return wasd ? at(0, 0) : at(right, u)
        case .ok: return wasd ? at(2 * u, 0) : at(right + u, u)
        case .space: return CGRect(x: left, y: Self.keysTop + 2 * u, width: Self.keysWidth, height: 16)
        }
    }
    private func sign(_ k: KeyboardDemo.Key) -> String {
        switch k {
        case .up: return wasd ? "W" : "↑"
        case .down: return wasd ? "S" : "↓"
        case .left: return wasd ? "A" : "←"
        case .right: return wasd ? "D" : "→"
        case .ok: return wasd ? "E" : "⏎"
        case .back: return wasd ? "Q" : "⌫"
        case .space: return tr("Space")
        case .plus: return "+"
        case .minus: return "−"
        }
    }

    var body: some View {
        Canvas { c, size in
            let tv = CGRect(x: (size.width - Self.tvSize.width) / 2, y: 1, width: Self.tvSize.width, height: Self.tvSize.height)
            screen(c, tv)
            for k in KeyboardDemo.Key.allCases { key(c, k, place(k, size.width), down: f.pressed == k ? f.down : 0) }
            if let k = f.flying { rise(c, k, from: place(k, size.width), tv) }
        }
    }

    private func key(_ c: GraphicsContext, _ k: KeyboardDemo.Key, _ at: CGRect, down: Double) {
        let r = at.insetBy(dx: 1.2 * down, dy: 1.2 * down)
        let shape = Path(roundedRect: r, cornerRadius: 6, style: .continuous)
        c.fill(shape, with: .color(.primary.opacity(0.10)))
        c.stroke(shape, with: .color(.primary.opacity(0.16)), lineWidth: 1)
        if down > 0 { c.fill(shape, with: .color(.accentColor.opacity(down))) }
        c.draw(label(k, down > 0.5 ? .white : .primary.opacity(0.85)), at: CGPoint(x: r.midX, y: r.midY))
    }
    private func label(_ k: KeyboardDemo.Key, _ color: Color) -> Text {
        Text(verbatim: sign(k)).font(.system(size: k == .space ? 10 : 12.5, weight: .semibold, design: .rounded)).foregroundStyle(color)
    }

    /// The pressed key itself goes up to what it changes on the screen and melts into it.
    private func rise(_ c: GraphicsContext, _ k: KeyboardDemo.Key, from: CGRect, _ tv: CGRect) {
        let end: CGPoint = switch k {
        case .up, .down, .left, .right, .ok: CGPoint(x: tile(tv, f.column, f.row).midX, y: tile(tv, f.column, f.row).midY)
        case .plus, .minus: CGPoint(x: tv.midX, y: tv.maxY - 14)
        case .space, .back: CGPoint(x: tv.midX, y: tv.midY)
        }
        let w = f.way, width = k == .space ? 58 : from.width
        let r = CGRect(x: from.midX + (end.x - from.midX) * w - width / 2, y: from.midY + (end.y - from.midY) * w - from.height / 2,
                       width: width, height: k == .space ? 18 : from.height)
        var g = c
        g.opacity = min(1, w * 6) * (1 - KeyboardFilm.late(w))
        g.addFilter(.shadow(color: .black.opacity(0.35), radius: 5, y: 2))
        g.fill(Path(roundedRect: r, cornerRadius: 6, style: .continuous), with: .color(.accentColor))
        var t = c
        t.opacity = g.opacity
        t.draw(label(k, .white), at: CGPoint(x: r.midX, y: r.midY))
    }
    /// 0 until the last fifth of the way, then to 1.
    private static func late(_ w: Double) -> Double { max(0, (w - 0.8) / 0.2) }

    private func tile(_ tv: CGRect, _ x: Double, _ y: Double) -> CGRect {
        let inside = tv.insetBy(dx: 13, dy: 12), g: CGFloat = 8
        let w = (inside.width - 2 * g) / 3, h = (inside.height - g) / 2
        return CGRect(x: inside.minX + x * (w + g), y: inside.minY + y * (h + g), width: w, height: h)
    }
    private static let posters: [(Color, Color)] = [
        (Color(red: 0.98, green: 0.62, blue: 0.45), Color(red: 0.55, green: 0.36, blue: 0.68)),
        (Color(red: 0.45, green: 0.78, blue: 0.80), Color(red: 0.22, green: 0.48, blue: 0.66)),
        (Color(red: 0.93, green: 0.58, blue: 0.68), Color(red: 0.68, green: 0.34, blue: 0.52)),
        (Color(red: 0.60, green: 0.64, blue: 0.93), Color(red: 0.36, green: 0.38, blue: 0.70)),
        (Color(red: 0.62, green: 0.82, blue: 0.60), Color(red: 0.28, green: 0.55, blue: 0.48)),
        (Color(red: 0.96, green: 0.80, blue: 0.52), Color(red: 0.80, green: 0.52, blue: 0.36)),
    ]
    private func poster(_ i: Int, _ r: CGRect) -> GraphicsContext.Shading {
        let p = Self.posters[i]
        return .linearGradient(Gradient(colors: [p.0, p.1]), startPoint: CGPoint(x: r.midX, y: r.minY), endPoint: CGPoint(x: r.midX, y: r.maxY))
    }

    private func screen(_ c: GraphicsContext, _ tv: CGRect) {
        let body = Path(roundedRect: tv, cornerRadius: 11, style: .continuous)
        c.fill(body, with: .color(Color(red: 0.09, green: 0.09, blue: 0.12)))
        c.fill(Path(roundedRect: CGRect(x: tv.midX - 24, y: tv.maxY + 5, width: 48, height: 3), cornerRadius: 1.5), with: .color(.primary.opacity(0.25)))
        for i in 0..<6 {
            let x = Double(i % 3), y = Double(i / 3)
            // the chosen one is a little bigger, as on a TV; it changes hands softly
            let near = max(0, 1 - abs(f.column - x)) * max(0, 1 - abs(f.row - y))
            let r = tile(tv, x, y).insetBy(dx: -2 * near, dy: -1.5 * near)
            var t = c
            t.opacity = 0.6 + 0.4 * near
            t.fill(Path(roundedRect: r, cornerRadius: 5, style: .continuous), with: poster(i, r))
        }
        let chosen = tile(tv, f.column, f.row).insetBy(dx: -2, dy: -1.5)
        c.stroke(Path(roundedRect: chosen.insetBy(dx: -2, dy: -2), cornerRadius: 7, style: .continuous), with: .color(.white.opacity(1 - f.open)), lineWidth: 2)
        if f.open > 0.001 { video(c, tv, from: chosen) }
        c.stroke(body, with: .color(.primary.opacity(0.28)), lineWidth: 1.5)
    }

    private func video(_ c: GraphicsContext, _ tv: CGRect, from chosen: CGRect) {
        let o = f.open
        let r = CGRect(x: chosen.minX + (tv.minX - chosen.minX) * o, y: chosen.minY + (tv.minY - chosen.minY) * o,
                       width: chosen.width + (tv.width - chosen.width) * o, height: chosen.height + (tv.height - chosen.height) * o)
        var v = c
        v.clip(to: Path(roundedRect: r, cornerRadius: 5 + 6 * o, style: .continuous))
        v.fill(Path(r), with: poster(0, r))
        // an evening: the sun and two hills
        func at(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: r.minX + r.width * x, y: r.minY + r.height * y) }
        var sun = v
        sun.opacity = o
        let d = r.height * 0.24
        sun.fill(Path(ellipseIn: CGRect(x: at(0.7, 0).x, y: at(0, 0.22).y, width: d, height: d)), with: .color(Color(red: 1, green: 0.9, blue: 0.72)))
        for (y, top, color) in [(0.72, 0.42, Color(red: 0.40, green: 0.28, blue: 0.56)), (0.86, 0.66, Color(red: 0.24, green: 0.19, blue: 0.42))] {
            var hill = Path()
            hill.move(to: at(0, y)); hill.addQuadCurve(to: at(0.55, y), control: at(0.28, top))
            hill.addQuadCurve(to: at(1, y - 0.08), control: at(0.8, y + 0.12))
            hill.addLine(to: at(1, 1)); hill.addLine(to: at(0, 1)); hill.closeSubpath()
            sun.fill(hill, with: .color(color))
        }
        if f.paused > 0 {
            var p = v
            p.opacity = f.paused
            p.fill(Path(r), with: .color(.black.opacity(0.35)))
            for x in [-9.0, 3.0] { p.fill(Path(roundedRect: CGRect(x: tv.midX + x, y: tv.midY - 11, width: 6, height: 22), cornerRadius: 2), with: .color(.white)) }
        }
        if f.showsLevel > 0 {
            var l = v
            l.opacity = f.showsLevel
            let plate = CGRect(x: tv.minX + 22, y: tv.maxY - 23, width: tv.width - 44, height: 16)
            l.fill(Path(roundedRect: plate, cornerRadius: 8), with: .color(.black.opacity(0.5)))
            l.draw(Text(Image(systemName: "speaker.wave.2.fill")).font(.system(size: 8)).foregroundStyle(.white), at: CGPoint(x: plate.minX + 13, y: plate.midY))
            let bar = CGRect(x: plate.minX + 24, y: plate.midY - 2, width: plate.width - 34, height: 4)
            l.fill(Path(roundedRect: bar, cornerRadius: 2), with: .color(.white.opacity(0.3)))
            l.fill(Path(roundedRect: CGRect(x: bar.minX, y: bar.minY, width: bar.width * f.level, height: 4), cornerRadius: 2), with: .color(.white))
        }
    }
}
