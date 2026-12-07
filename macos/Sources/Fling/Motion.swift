// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: whether the app animates now. The setting and the system's "Reduce motion" both work at
/// once: views observe this, and `animate` asks it each time. The system's switch is only read.
/// Changed on the main queue only.
final class Motion: ObservableObject, @unchecked Sendable {
    static let shared = Motion()

    @Published private(set) var mode = MotionMode.saved()
    @Published private(set) var reduce = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
    private var watch: NSObjectProtocol?

    private init() {
        watch = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil, queue: .main
        ) { [weak self] _ in
            self?.reduce = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        }
    }

    var on: Bool { mode.animates(reduceMotion: reduce) }

    func set(_ m: MotionMode) {
        m.save()
        mode = m
    }
}

/// `withAnimation`, or the same change at once with motion off.
func animate(_ a: Animation, _ change: () -> Void) {
    if Motion.shared.on {
        withAnimation(a, change)
    } else {
        var t = Transaction()
        t.disablesAnimations = true
        withTransaction(t, change)
    }
}

/// "Working…": the system's small spinner; with motion off three dots lit in turn.
struct BusyMark: View {
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        if motion.on {
            ProgressView().controlSize(.small)
        } else {
            TimelineView(.periodic(from: .now, by: 0.6)) { ctx in
                dots(MotionMode.litDot(ctx.date.timeIntervalSinceReferenceDate))
            }
            .frame(width: 16, height: 16)
            .accessibilityLabel(tr("Working…"))
        }
    }

    private func dots(_ lit: Int) -> some View {
        HStack(spacing: 2) {
            ForEach(0..<3, id: \.self) { i in
                Circle().fill(Color.secondary).frame(width: 4, height: 4)
                    .opacity(i == lit ? 1 : 0.35)
            }
        }
    }
}

/// Settings → General → Animations.
struct MotionSettings: View {
    @ObservedObject private var motion = Motion.shared

    var body: some View {
        Picker(tr("Animations"), selection: Binding(get: { motion.mode }, set: { motion.set($0) })) {
            Text(tr("As in the system")).tag(MotionMode.system)
            Text(tr("Always")).tag(MotionMode.on)
            Text(Lang.isRussian ? "Выключены" : "Off").tag(MotionMode.off)
        }
        Text(tr(note)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var note: String {
        switch motion.mode {
        case .on: return "Flingport animates even with “Reduce motion” on. Windows and menus are drawn by macOS and follow it."
        case .off: return "Everything changes at once, with no movement. Windows and menus are drawn by macOS and follow it."
        case .system:
            return motion.reduce ? "“Reduce motion” is on in macOS now, so Flingport does not animate either."
                                 : "Animations are on in macOS now."
        }
    }
}

enum MotionRU {
    static let exact: [String: String] = [
        "Animations": "Анимации",
        "As in the system": "Как в системе",
        "Always": "Всегда",
        "Working…": "Идёт работа…",
        "Flingport animates even with “Reduce motion” on. Windows and menus are drawn by macOS and follow it.":
            "Flingport анимирует, даже если включено «Уменьшить движение». Окна и меню рисует macOS — они как в ней.",
        "Everything changes at once, with no movement. Windows and menus are drawn by macOS and follow it.":
            "Всё меняется сразу, без движения. Окна и меню рисует macOS — они как в ней.",
        "“Reduce motion” is on in macOS now, so Flingport does not animate either.":
            "Сейчас в macOS включено «Уменьшить движение», поэтому Flingport тоже не анимирует.",
        "Animations are on in macOS now.": "Сейчас в macOS анимации включены.",
    ]
}
