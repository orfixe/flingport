// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CoreGraphics

/// Port (as on PC): the panel is two windows. The main one holds the remote and is as wide as its
/// keys; the second one, beside it, holds the browser tab, what plays and the widgets. The second
/// one is as wide as the remote (never under `sideMinimum`) and as high; their tops are level.
public enum PanelGeometry {
    /// The main window's width by Settings → Panel layout → Key size.
    public static let widths: [String: CGFloat] = ["s": 280, "m": 316, "l": 384]
    /// With no second window the main one also holds casting and what plays: never narrower.
    public static let aloneMinimum: CGFloat = 316
    /// The second window's least width: the theme and language row needs it (as on the PC).
    public static let sideMinimum: CGFloat = 318
    /// Between the two windows, and from the screen's edges.
    public static let gap: CGFloat = 8
    public static let cornerRadius: CGFloat = 14

    public static func mainWidth(keys: String, side: Bool) -> CGFloat {
        let w = widths[keys] ?? widths["m"]!
        return side ? w : max(w, aloneMinimum)
    }

    /// The second window's width: the remote's, at least `sideMinimum`.
    public static func sideWidth(keys: String) -> CGFloat {
        max(mainWidth(keys: keys, side: true), sideMinimum)
    }

    /// The second window beside `panel` on `screen` (the screen's visible frame): right of it when
    /// there is room, else left, else as far in as the screen allows. Its top is the panel's; it is
    /// as high as its `content`, at least as the panel, at most as the screen has room for.
    public static func sideFrame(panel: CGRect, screen: CGRect, content: CGFloat = 0,
                                 width: CGFloat = sideMinimum) -> CGRect {
        let right = panel.maxX + gap
        let left = panel.minX - gap - width
        let x: CGFloat
        if right + width <= screen.maxX - gap { x = right }
        else if left >= screen.minX + gap { x = left }
        else { x = max(screen.minX + gap, min(right, screen.maxX - gap - width)) }
        let room = max(panel.height, panel.maxY - (screen.minY + gap))
        let height = min(max(panel.height, content), room)
        return CGRect(x: x, y: panel.maxY - height, width: width, height: height)
    }
}
