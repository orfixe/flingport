// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppIntents
import SwiftUI
import WidgetKit

/// Few keys, large ones. Colour by role: power red, OK accent, the rest calm. The system's own fills,
/// colours, text sizes and margins, as in Apple's widgets.
struct Key: View {
    let action: String, icon: String, name: String
    /// On the volume plate: no face of its own.
    var bare = false
    @Environment(\.widgetRenderingMode) private var mode
    var body: some View {
        Button(intent: RemoteKey(action)) {
            Group {
                if action == "ok" { Text(verbatim: "OK").font(.title3.weight(.semibold)) }
                else { Image(systemName: icon).font(.title3.weight(.semibold)) }
            }
            .foregroundStyle(lit ? AnyShapeStyle(.white) : AnyShapeStyle(.primary))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background { if !bare { Face(fill: fill) } }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(name)
    }
    /// A solid colour only in full colour: tinted or dimmed by the system, white on it would vanish.
    private var lit: Bool { mode == .fullColor && (action == "power" || action == "ok") }
    private var fill: AnyShapeStyle {
        guard lit else { return AnyShapeStyle(.fill.secondary) }
        return action == "power" ? AnyShapeStyle(Color.red.gradient) : AnyShapeStyle(Color.accentColor.gradient)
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
        case "ok": return k("", "OK", "OK")
        case "back": return k("arrow.uturn.backward", "Назад", "Back")
        default: return k("house.fill", "Домой", "Home")
        }
    }
}

struct Face<S: ShapeStyle>: View {
    let fill: S
    var body: some View { RoundedRectangle(cornerRadius: 12, style: .continuous).fill(fill) }
}

/// The TV's name, the dot and what is on. A click on that line looks again.
struct Head: View {
    let e: Entry
    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(e.state?.tv ?? DeskRemote.Failure.noTV.text(russian: e.russian))
                .font(.headline).lineLimit(e.state?.tv == nil ? 2 : 1)
            if e.state?.tv != nil {
                Button(intent: RemoteKey("look")) {
                    HStack(spacing: 6) {
                        Circle().fill(e.lit ? AnyShapeStyle(.green) : AnyShapeStyle(.tertiary)).frame(width: 8, height: 8)
                        Text(e.line).font(.subheadline).foregroundStyle(.secondary).lineLimit(1)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Quieter, the level as the TV said it, louder: one plate.
struct VolumePlate: View {
    let e: Entry
    var wide = true
    var body: some View {
        HStack(spacing: 0) {
            Key.of("vol_down", e.russian, bare: true).frame(maxWidth: wide ? 62 : .infinity)
            VStack(spacing: 6) {
                Text(e.state?.level ?? "…").font(.callout.weight(.semibold)).monospacedDigit()
                    .lineLimit(1).minimumScaleFactor(0.7)
                if wide, let v = e.state?.knownVolume {
                    GeometryReader { g in
                        Capsule().fill(.fill)
                        Capsule().fill(Color.accentColor).frame(width: g.size.width * CGFloat(e.state?.muted == true ? 0 : v) / 100)
                    }
                    .frame(height: 5)
                }
            }
            .frame(maxWidth: wide ? .infinity : 48)
            Key.of("vol_up", e.russian, bare: true).frame(maxWidth: wide ? 62 : .infinity)
        }
        .frame(maxHeight: .infinity)
        .background(Face(fill: .fill.tertiary))
    }
}

struct MainLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 8) {
                Head(e: e)
                Key.of("play_pause", e.russian).frame(width: 64)
                Key.of("power", e.russian).frame(width: 64)
            }
            VolumePlate(e: e)
        }
    }
}

struct SmallLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 8) {
            Key.of("power", e.russian)
            if let said { Text(said).font(.caption.weight(.medium)).lineLimit(1).minimumScaleFactor(0.7) }
            VolumePlate(e: e, wide: false)
        }
    }
    private var said: String? {
        e.state?.tv == nil ? DeskRemote.Failure.noTV.text(russian: e.russian) : e.passing ? e.line : nil
    }
}

struct PadLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 8) {
                Head(e: e)
                Key.of("power", e.russian).frame(width: 64)
            }
            .frame(height: 56)
            ForEach([["back", "up", "home"], ["left", "ok", "right"], ["", "down", "play_pause"]], id: \.self) { row in
                HStack(spacing: 8) {
                    ForEach(row, id: \.self) { a in
                        if a.isEmpty { Color.clear } else { Key.of(a, e.russian) }
                    }
                }
            }
            VolumePlate(e: e).frame(height: 56)
        }
    }
}

/// Flingport isn't running: a click anywhere opens it.
struct ClosedLook: View {
    let russian: Bool
    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: "tv").font(.title).foregroundStyle(.secondary)
            Text(DeskRemote.Failure.closed.text(russian: russian)).font(.callout).multilineTextAlignment(.center)
        }
    }
}
