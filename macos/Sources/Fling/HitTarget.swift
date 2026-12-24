// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import SwiftUI

/// A plain or a remote's key (`KeyPressStyle`) with the room around it (`HitTarget`).
struct RoomyStyle: ButtonStyle {
    var x: CGFloat = 0
    var y: CGFloat = 0
    /// Dims while pressed, as macOS's plain style; a key with a face of its own shows it itself.
    var plain = true

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .environment(\.flingKeyPressed, configuration.isPressed)
            .opacity(plain && configuration.isPressed ? 0.6 : 1)
            .modifier(OffLook(plain: plain))
            .roomInside(x, y)
    }

    /// Off, it is pale, as macOS's own; a key with a face of its own shows that itself.
    private struct OffLook: ViewModifier {
        let plain: Bool
        @Environment(\.isEnabled) private var enabled
        func body(content: Content) -> some View { content.opacity(plain && !enabled ? 0.4 : 1) }
    }
}

extension View {
    /// For a Button: its look, `x` and `y` more of it to click on each side.
    func roomy(_ x: CGFloat, _ y: CGFloat, plain: Bool = true) -> some View {
        buttonStyle(RoomyStyle(x: x, y: y, plain: plain)).roomOutside(x, y)
    }
    /// For a Menu, whose label is not a button style's: this on the label, `roomOutside` on the menu.
    func roomInside(_ x: CGFloat, _ y: CGFloat) -> some View {
        padding(.horizontal, x).padding(.vertical, y).contentShape(Rectangle())
    }
    func roomOutside(_ x: CGFloat, _ y: CGFloat) -> some View { padding(.horizontal, -x).padding(.vertical, -y) }
}
