// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import FlingKit
import SwiftUI

/// Port: behind "?" beside the Keyboard switch: a key of the Mac goes down, a dot flies from it, the TV
/// answers. One step after the other; a click on a step shows it. With motion off: still pictures.
struct KeyboardHelp: View {
    let scheme: KeyScheme
    /// The panel is open: a closed one draws nothing.
    var shown = true
    /// A fixed moment, for pictures.
    var moment: Double?
    @State private var began = Date()
    @State private var chosen = KeyboardDemo.Step.move
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        if let moment {
            card(KeyboardDemo.frame(at: moment))
        } else if motion.on {
            TimelineView(.animation(minimumInterval: 1.0 / 30, paused: !shown)) { c in
                card(KeyboardDemo.frame(at: c.date.timeIntervalSince(began)))
            }
        } else {
            card(KeyboardDemo.frame(at: KeyboardDemo.still(of: chosen)))
        }
    }

    private func card(_ f: KeyboardDemo.Frame) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            KeyboardFilm(f: f, wasd: scheme == .wasd).frame(height: 88)
                .accessibilityHidden(true)
            Text(tr(Self.caption(f.step, scheme))).font(.system(size: 12, weight: .semibold))
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, minHeight: 30, alignment: .topLeading)
            LazyVGrid(columns: [GridItem(.flexible(), spacing: 6), GridItem(.flexible())], spacing: 4) {
                ForEach(KeyboardDemo.Step.allCases, id: \.self) { s in step(s, now: f.step == s) }
            }
            Text(tr("Works while this panel is open. Esc closes it."))
                .font(.system(size: 10)).foregroundStyle(.secondary)
        }
        .padding(10)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 10))
    }

    private func step(_ s: KeyboardDemo.Step, now: Bool) -> some View {
        Button {
            chosen = s
            began = Date().addingTimeInterval(-KeyboardDemo.start(of: s))
        } label: {
            HStack(spacing: 6) {
                Text(verbatim: Self.keys(s, scheme)).font(.system(size: 10.5, weight: .semibold, design: .rounded))
                    .foregroundStyle(now ? Color.accentColor : .secondary)
                    .lineLimit(1).minimumScaleFactor(0.8).frame(width: 44, alignment: .leading)
                Text(tr(Self.name(s))).font(.system(size: 11)).lineLimit(1).minimumScaleFactor(0.8)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 7).frame(height: 22)
            .background(now ? Color.accentColor.opacity(0.16) : .clear, in: RoundedRectangle(cornerRadius: 6))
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
        case .ok: return wasd ? "E  ⏎" : "⏎"
        case .pause: return tr("Space")
        case .volume: return "−  +"
        case .back: return wasd ? "Q  ⌫" : "⌫"
        case .off: return "○"
        }
    }
    private static func name(_ s: KeyboardDemo.Step) -> String {
        switch s {
        case .move: return "Move around"
        case .ok: return "Open"
        case .pause: return "Pause"
        case .volume: return "Volume"
        case .back: return "Back"
        case .off: return "Switched off"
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
        case .off: return "Switched off, the keys work only on the Mac"
        }
    }
}

/// One picture of the film: the keys and the switch on the left, the TV on the right.
private struct KeyboardFilm: View {
    let f: KeyboardDemo.Frame, wasd: Bool
    private static let cap: CGFloat = 20, gap: CGFloat = 3

    /// Where each key is; the letters that do the same as an arrow or a named key take its place.
    private func place(_ k: KeyboardDemo.Key) -> CGRect {
        let u = Self.cap + Self.gap, right = 3 * u + 7
        func at(_ x: CGFloat, _ y: CGFloat) -> CGRect { CGRect(x: x, y: y, width: Self.cap, height: Self.cap) }
        switch k {
        case .up: return at(u, 0)
        case .left: return at(0, u)
        case .down: return at(u, u)
        case .right: return at(2 * u, u)
        case .minus: return at(right, 0)
        case .plus: return at(right + u, 0)
        case .back: return wasd ? at(0, 0) : at(right, u)
        case .ok: return wasd ? at(2 * u, 0) : at(right + u, u)
        case .space: return CGRect(x: 0, y: 2 * u, width: right + u + Self.cap, height: 14)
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
        case .space: return ""
        case .plus: return "+"
        case .minus: return "−"
        }
    }

    var body: some View {
        Canvas { c, size in
            c.translateBy(x: 1, y: 1)
            for k in KeyboardDemo.Key.allCases { key(&c, k) }
            toggle(&c, CGRect(x: 0, y: 69, width: 27, height: 15))
            let tv = CGRect(x: size.width - 2 - 130, y: 0, width: 130, height: 76)
            screen(&c, tv)
            if let k = f.flying {
                // thrown in an arc, as the dots of the logo
                let a = CGPoint(x: place(k).midX, y: place(k).midY), b = CGPoint(x: tv.minX + 6, y: tv.midY)
                for (i, back) in [0.0, 0.16, 0.32].enumerated() {
                    let w = f.way - back
                    guard w >= 0 else { continue }
                    let p = CGPoint(x: a.x + (b.x - a.x) * w, y: a.y + (b.y - a.y) * w - 26 * 4 * w * (1 - w) * 0.6)
                    let r = 4.5 - CGFloat(i) * 1.1
                    c.fill(Path(ellipseIn: CGRect(x: p.x - r, y: p.y - r, width: 2 * r, height: 2 * r)),
                           with: .color(.accentColor.opacity(1 - Double(i) * 0.3)))
                }
            }
        }
    }

    private func key(_ c: inout GraphicsContext, _ k: KeyboardDemo.Key) {
        let down = f.pressed == k
        let r = down ? place(k).insetBy(dx: 1, dy: 1) : place(k)
        let shape = Path(roundedRect: r, cornerRadius: 4.5, style: .continuous)
        let light: Color = f.on ? .accentColor : .secondary
        c.fill(shape, with: .color(down ? light : .primary.opacity(0.09)))
        c.stroke(shape, with: .color(down ? light : .primary.opacity(0.28)), lineWidth: 1)
        c.draw(Text(verbatim: sign(k)).font(.system(size: 11, weight: .semibold, design: .rounded))
            .foregroundStyle(down ? Color.white : .primary.opacity(f.on ? 0.85 : 0.45)), at: CGPoint(x: r.midX, y: r.midY))
        if k == .space {
            c.draw(Text(tr("Space")).font(.system(size: 9, weight: .medium, design: .rounded))
                .foregroundStyle(down ? Color.white : .primary.opacity(f.on ? 0.6 : 0.35)), at: CGPoint(x: r.midX, y: r.midY))
        }
    }

    private func toggle(_ c: inout GraphicsContext, _ r: CGRect) {
        c.fill(Path(roundedRect: r, cornerRadius: r.height / 2), with: .color(f.on ? .accentColor : .primary.opacity(0.22)))
        let d = r.height - 4, x = f.on ? r.maxX - d - 2 : r.minX + 2
        c.fill(Path(ellipseIn: CGRect(x: x, y: r.minY + 2, width: d, height: d)), with: .color(.white))
        c.draw(Text(tr("Keyboard")).font(.system(size: 10.5)).foregroundStyle(.primary.opacity(f.on ? 0.85 : 0.55)),
               at: CGPoint(x: r.maxX + 6, y: r.midY), anchor: .leading)
    }

    private func screen(_ c: inout GraphicsContext, _ tv: CGRect) {
        let body = Path(roundedRect: tv, cornerRadius: 9, style: .continuous)
        c.fill(body, with: .color(Color(white: 0.10)))
        c.stroke(body, with: .color(.primary.opacity(0.35)), lineWidth: 1.5)
        c.fill(Path(roundedRect: CGRect(x: tv.midX - 18, y: tv.maxY + 4, width: 36, height: 3), cornerRadius: 1.5),
               with: .color(.primary.opacity(0.35)))
        let inside = tv.insetBy(dx: 9, dy: 9), g: CGFloat = 6
        let w = (inside.width - 2 * g) / 3, h = (inside.height - g) / 2
        func tile(_ x: Double, _ y: Double) -> CGRect {
            CGRect(x: inside.minX + x * (w + g), y: inside.minY + y * (h + g), width: w, height: h)
        }
        let colors: [Color] = [.orange, .teal, .pink, .indigo, .green, .yellow]
        for i in 0..<6 {
            c.fill(Path(roundedRect: tile(Double(i % 3), Double(i / 3)), cornerRadius: 4), with: .color(colors[i].opacity(0.75)))
        }
        let chosen = tile(f.column, f.row)
        if f.open < 1 {
            c.stroke(Path(roundedRect: chosen.insetBy(dx: -2.5, dy: -2.5), cornerRadius: 6), with: .color(.white.opacity(1 - f.open)), lineWidth: 2)
        }
        guard f.open > 0 else { return }
        let full = tv.insetBy(dx: 2, dy: 2), o = f.open
        let r = CGRect(x: chosen.minX + (full.minX - chosen.minX) * o, y: chosen.minY + (full.minY - chosen.minY) * o,
                       width: chosen.width + (full.width - chosen.width) * o, height: chosen.height + (full.height - chosen.height) * o)
        c.fill(Path(roundedRect: r, cornerRadius: 4 + 3 * o), with: .color(Color(red: 0.72, green: 0.42, blue: 0.12)))
        guard o == 1 else { return }
        if f.paused {
            c.fill(Path(ellipseIn: CGRect(x: tv.midX - 14, y: tv.midY - 14, width: 28, height: 28)), with: .color(.black.opacity(0.55)))
            for x in [-5.5, 1.5] {
                c.fill(Path(roundedRect: CGRect(x: tv.midX + x, y: tv.midY - 6.5, width: 4, height: 13), cornerRadius: 1), with: .color(.white))
            }
        } else {
            var p = Path()
            p.move(to: CGPoint(x: tv.midX - 6, y: tv.midY - 9)); p.addLine(to: CGPoint(x: tv.midX + 9, y: tv.midY))
            p.addLine(to: CGPoint(x: tv.midX - 6, y: tv.midY + 9)); p.closeSubpath()
            c.fill(p, with: .color(.white.opacity(0.9)))
        }
        if f.showsLevel {
            let bar = CGRect(x: tv.minX + 16, y: tv.maxY - 14, width: tv.width - 32, height: 5)
            c.fill(Path(roundedRect: bar, cornerRadius: 2.5), with: .color(.black.opacity(0.45)))
            c.fill(Path(roundedRect: CGRect(x: bar.minX, y: bar.minY, width: bar.width * f.level, height: 5), cornerRadius: 2.5), with: .color(.white))
        }
    }
}
