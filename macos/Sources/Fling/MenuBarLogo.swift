// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: Flingport in the menu bar: a TV remote, drawn for 18 points (the PC's logo,
/// desktop/fling_app.py `logo_pixmap`, blurs at this size), in one colour as menu-bar icons are. Its big
/// key tells the state: green while the chosen TV answers (and while casting), red when it doesn't. The
/// remote is dimmed until the TV has answered once.
enum MenuBarLogo {
    enum Look: Equatable { case normal, unchecked, connected, casting, unreachable }

    /// Frames of the "signal" animation: the big key shrinks, grows and comes back. nil: the still logo.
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
            func key(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) {
                NSBezierPath(ovalIn: NSRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r)).fill()
            }
            // dimmed until the TV answers, and while it doesn't (the PC's grey body)
            let ink = look == .unchecked || look == .unreachable ? NSColor.labelColor.withAlphaComponent(0.45) : NSColor.labelColor
            // every edge on a half point: sharp on a Retina screen
            ink.set()
            let body = NSBezierPath(roundedRect: NSRect(x: 4.25, y: 0.75, width: 9.5, height: 16.5), xRadius: 3.25, yRadius: 3.25)
            body.lineWidth = 1.5
            body.stroke()
            for y in [10.5, 13.5] { key(7.25, y, 1); key(10.75, y, 1) }
            switch look {
            case .casting, .connected: NSColor.systemGreen.setFill()
            case .unreachable: NSColor.systemRed.setFill()
            case .normal, .unchecked: break
            }
            key(9, 5.75, frame.map { [1.75, 2.25, 2.75, 2.25][$0 % 4] } ?? 2.25)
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
