// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port, as on the PC: "Control from the keyboard" as a whole line, pressed anywhere: what it is, what the keyboard does
/// now, and the switch. `short`: the mini view's, one line that says it all.
struct KeyboardRow: View {
    var short = false
    @ObservedObject private var capture = KeyCapture.shared

    /// What the keyboard does now, not only what the switch says: it is the Mac's while another program is in front.
    static func says(enabled: Bool, short: Bool) -> String {
        enabled ? (short ? "Keyboard is the remote" : "Keyboard is the remote · Esc closes") : "Keyboard is free"
    }

    var body: some View {
        Toggle(isOn: Binding(get: { capture.enabled }, set: { v in animate(.easeInOut(duration: 0.12)) { capture.enabled = v } })) {
            HStack(spacing: short ? 6 : 9) {
                Image(systemName: "keyboard").font(.system(size: short ? 11 : 14))
                    .foregroundStyle(capture.enabled ? Color.accentColor : .secondary)
                    .frame(width: short ? 16 : 20)
                if short {
                    state(10.5)
                } else {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(tr("Control from the keyboard")).font(.system(size: 12, weight: .medium))
                        state(10.5)
                    }
                    .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 4)
            }
        }
        .toggleStyle(WholeLine(small: short))
        .help(tr(capture.enabled ? "The Mac's keys go to the TV while this panel is open. Click to turn this off"
                                 : "Off: the keys stay with the Mac. Click to control the TV from the keyboard"))
        .accessibilityLabel(tr("Control from the keyboard"))
    }

    private func state(_ size: CGFloat) -> some View {
        Text(tr(Self.says(enabled: capture.enabled, short: short))).font(.system(size: size)).foregroundStyle(.secondary)
    }

    /// The label is as good as the switch: a press on either turns it.
    private struct WholeLine: ToggleStyle {
        let small: Bool
        func makeBody(configuration c: Configuration) -> some View {
            let room = small ? HitTarget.room(15, most: 5) : HitTarget.room(29)      // the small one has close neighbours
            HStack(spacing: 6) {
                c.label.frame(maxWidth: .infinity, alignment: .leading)
                    .roomInside(0, room).onTapGesture { c.isOn.toggle() }
                Toggle(isOn: c.$isOn) { c.label }.labelsHidden().toggleStyle(.switch).controlSize(.mini)
            }
            .roomOutside(0, room)
        }
    }
}
