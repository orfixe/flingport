// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: the FlingPort logo in the menu bar: a TV and the dots thrown into it, the last one through a gap
/// in its frame. Drawn for 18 points (the PC's logo, desktop/fling_app.py `logo_pixmap`, blurs at this
/// size), in one colour as menu-bar icons are. The dot in the TV tells the state: green while the chosen
/// TV answers (and while casting), red when it doesn't. The logo is dimmed until the TV has answered once.
enum MenuBarLogo {
    enum Look: Equatable { case normal, unchecked, connected, casting, unreachable }

    /// Frames of the "signal" animation: 0 to 2 light the thrown dots one by one, 3 swells the dot in the
    /// TV. nil: the still logo.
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
            ink.set()
            NSGraphicsContext.saveGraphicsState()
            let gap = NSBezierPath(rect: NSRect(origin: .zero, size: size))
            gap.append(oval(8, 6, 2.75))
            gap.windingRule = .evenOdd
            gap.addClip()
            // every edge on a half point: sharp on a Retina screen
            let tv = NSBezierPath(roundedRect: NSRect(x: 1.25, y: 6.25, width: 15.5, height: 10.5), xRadius: 3, yRadius: 3)
            tv.lineWidth = 1.5
            tv.stroke()
            NSGraphicsContext.restoreGraphicsState()
            for (i, (x, y, r)) in ([(2, 1.75, 0.9), (5, 3.25, 1.2), (8, 6, 1.5)] as [(CGFloat, CGFloat, CGFloat)]).enumerated() {
                ink.withAlphaComponent(ink.alphaComponent * (frame == nil || frame == i ? 1 : 0.3)).setFill()
                oval(x, y, r).fill()
            }
            switch look {
            case .casting, .connected: NSColor.systemGreen.setFill()
            case .unreachable: NSColor.systemRed.setFill()
            case .normal, .unchecked: ink.setFill()
            }
            oval(12, 11.5, frame == 3 ? 2.9 : 2.5).fill()
            return true
        }
        // one colour: macOS tints it for light / dark bars; the coloured dots need it off
        img.isTemplate = look == .normal || look == .unchecked
        img.accessibilityDescription = "FlingPort"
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
