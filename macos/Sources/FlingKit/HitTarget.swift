// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: a small key takes clicks in 32 points around its middle, and looks and stands as before: the room is added
/// inside the button (so VoiceOver's and the keyboard's frame has it too) and taken back outside.
public enum HitTarget {
    public static let least: CGFloat = 32

    /// What to add on each side of `size`; no more than `most` where a neighbour is close.
    public static func room(_ size: CGFloat, most: CGFloat = .infinity) -> CGFloat { min(max(0, (least - size) / 2), most) }
}
