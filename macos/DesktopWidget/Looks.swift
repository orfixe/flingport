// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppIntents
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
            Image(systemName: icon).font(.title3.weight(.semibold))
                .foregroundStyle(lit ? AnyShapeStyle(.white) : AnyShapeStyle(.primary))
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background { if !bare { Capsule().fill(lit ? AnyShapeStyle(.red) : AnyShapeStyle(.fill.secondary)) } }
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(name)
    }
    /// A solid colour only in full colour: tinted or dimmed by the system, white on it would vanish.
    private var lit: Bool { mode == .fullColor && action == "power" }

    /// A round key of the one size they all have.
    func round() -> some View { frame(width: Self.size, height: Self.size) }
    static let size: CGFloat = 52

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

/// Quieter, the level as the TV said it, louder: one capsule.
struct VolumePlate: View {
    let e: Entry
    var wide = true
    var body: some View {
        HStack(spacing: 0) {
            Key.of("vol_down", e.russian, bare: true).frame(maxWidth: wide ? 56 : .infinity)
            HStack(spacing: 10) {
                if wide, let v = e.state?.knownVolume {
                    GeometryReader { g in
                        Capsule().fill(.fill)
                        Capsule().fill(.primary).frame(width: g.size.width * CGFloat(e.state?.muted == true ? 0 : v) / 100)
                    }
                    .frame(height: 5)
                }
                Text(e.state?.level ?? "…").font(.callout.weight(.semibold)).monospacedDigit()
                    .lineLimit(1).minimumScaleFactor(0.7)
            }
            .frame(maxWidth: wide ? .infinity : 48)
            Key.of("vol_up", e.russian, bare: true).frame(maxWidth: wide ? 56 : .infinity)
        }
        .frame(height: Key.size)
        .background(Capsule().fill(.fill.secondary))
    }
}

struct MainLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                Head(e: e)
                Key.of("play_pause", e.russian).round()
                Key.of("power", e.russian).round()
            }
            Spacer(minLength: 8)
            VolumePlate(e: e)
        }
    }
}

struct SmallLook: View {
    let e: Entry
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 8) {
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
            HStack(spacing: 10) {
                Head(e: e)
                Key.of("play_pause", e.russian).round()
                Key.of("power", e.russian).round()
            }
            Spacer(minLength: 8)
            HStack(alignment: .bottom, spacing: 0) {
                Key.of("back", e.russian).round()
                Spacer(minLength: 0)
                Ring(russian: e.russian, size: 192)
                Spacer(minLength: 0)
                Key.of("home", e.russian).round()
            }
            Spacer(minLength: 8)
            VolumePlate(e: e)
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
