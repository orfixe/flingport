// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: Flingport in the menu bar: the logo's TV and its dots, drawn for 18 points (the PC's drawing,
/// desktop/fling_app.py `logo_pixmap`, blurs at this size), in one colour as menu-bar icons are. The dot in the TV tells the state:
/// green while the chosen TV answers (and while casting, then with the animation), red when it doesn't. The whole logo is dimmed
/// until the TV has answered once.
enum MenuBarLogo {
    enum Look: Equatable { case normal, unchecked, connected, casting, unreachable }

    /// Frames of the "signal" animation: 0 and 1 light the wave's dots, far to near, 2 swells the dot
    /// of the state, 3 rests. nil: the still logo.
    static let frames = 4
    private static var cache: [String: NSImage] = [:]

    @MainActor static func image(_ look: Look, frame: Int? = nil) -> NSImage {
        let key = "\(look)-\(frame ?? -1)"
        if let img = cache[key] { return img }
        let img = draw(look, frame: frame)
        cache[key] = img
        return img
    }

    private static func draw(_ look: Look, frame: Int?) -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let img = NSImage(size: size, flipped: true) { _ in
            func oval(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> NSBezierPath {
                NSBezierPath(ovalIn: NSRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r))
            }
            // dimmed until the TV answers, and while it doesn't (the PC's grey body)
            let ink = look == .unchecked || look == .unreachable ? NSColor.labelColor.withAlphaComponent(0.45) : NSColor.labelColor
            // every edge on a half point: sharp on a Retina screen
            ink.set()
            let tv = NSBezierPath(roundedRect: NSRect(x: 1.25, y: 2.25, width: 15.5, height: 10.5), xRadius: 2.75, yRadius: 2.75)
            tv.lineWidth = 1.5
            tv.stroke()
            NSBezierPath(roundedRect: NSRect(x: 5.5, y: 14.5, width: 7, height: 1.5), xRadius: 0.75, yRadius: 0.75).fill()
            for (i, (x, y, r)) in ([(4.75, 5.5, 0.9), (7.5, 6.7, 1.25)] as [(CGFloat, CGFloat, CGFloat)]).enumerated() {
                let lit = frame == nil || frame == i
                ink.withAlphaComponent(ink.alphaComponent * (lit ? 1 : 0.3)).setFill()
                oval(x, y, frame == i ? r + 0.35 : r).fill()
            }
            switch look {
            case .casting, .connected: NSColor.systemGreen.setFill()
            case .unreachable: NSColor.systemRed.setFill()
            default: ink.setFill()
            }
            oval(11.75, 8.5, frame == 2 ? 2.6 : 2.1).fill()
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
        case .up: return .connected
        case .down: return .unreachable
        case .unknown: return .unchecked
        }
    }
}
