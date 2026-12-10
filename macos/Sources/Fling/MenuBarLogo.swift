// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: the Flingport logo in the menu bar, the same drawing as the PC tray icon
/// (desktop/fling_app.py `logo_pixmap`: a TV, three dots of the cast wave, a dot in the TV),
/// in one colour as menu-bar icons are. The dot in the TV tells the state:
/// green while casting, red when the chosen TV doesn't answer. The whole logo is dimmed
/// until the TV has answered once.
enum MenuBarLogo {
    enum Look: Equatable { case normal, unchecked, casting, unreachable }

    static func image(_ look: Look) -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let img = NSImage(size: size, flipped: true) { _ in
            // the 64-unit grid of the PC logo; its drawing (x 11…53, y 10…53) centred in 18 pt
            let k: CGFloat = 17 / 43
            func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: 9 + (x - 32) * k, y: 9 + (y - 31.5) * k) }
            func oval(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> NSBezierPath {
                let c = p(x, y)
                return NSBezierPath(ovalIn: NSRect(x: c.x - r * k, y: c.y - r * k, width: 2 * r * k, height: 2 * r * k))
            }
            let ink = look == .unchecked ? NSColor.labelColor.withAlphaComponent(0.45) : NSColor.labelColor
            ink.setStroke()
            let o = p(13, 26)
            let tv = NSBezierPath(roundedRect: NSRect(x: o.x, y: o.y, width: 38 * k, height: 25 * k),
                                  xRadius: 6 * k, yRadius: 6 * k)
            tv.lineWidth = 4 * k
            tv.stroke()
            for (x, y, r, a) in [(16.5, 12.5, 2.4, 0.55), (23.5, 16.0, 3.0, 0.75), (30.5, 21.5, 3.6, 1.0)] as [(CGFloat, CGFloat, CGFloat, CGFloat)] {
                ink.withAlphaComponent(ink.alphaComponent * a).setFill()
                oval(x, y, r).fill()
            }
            switch look {
            case .casting: NSColor.systemGreen.setFill()
            case .unreachable: NSColor.systemRed.setFill()
            default: ink.setFill()
            }
            oval(37.5, 35, 6.5).fill()
            return true
        }
        // one colour: macOS tints it for light / dark bars; the coloured dots need it off
        img.isTemplate = look == .normal || look == .unchecked
        img.accessibilityDescription = "Flingport"
        return img
    }

    /// What the icon shows for the app's state; `link`: TVLinkWatch's, two checks in a row.
    @MainActor static func look(_ state: AppState, link: TVLinkWatch.Link) -> Look {
        if state.panel == .casting { return .casting }
        guard state.selectedDevice != nil else { return .normal }
        switch link {
        case .up: return .normal
        case .down: return .unreachable
        case .unknown: return .unchecked
        }
    }
}
