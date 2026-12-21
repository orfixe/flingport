// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: Flingport in the menu bar: a solid TV with a play sign cut out of it, drawn for 18 points (the
/// PC's logo, desktop/fling_app.py `logo_pixmap`, blurs at this size), in one colour as menu-bar icons
/// are. A dot on its corner tells the state: green while the chosen TV answers (and while casting), red
/// when it doesn't. The TV is dimmed until it has answered once.
enum MenuBarLogo {
    enum Look: Equatable { case normal, unchecked, connected, casting, unreachable }

    /// Frames of the "signal" animation: the play sign shrinks, grows and comes back. nil: the still logo.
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
            func oval(_ r: CGFloat) -> NSBezierPath {
                NSBezierPath(ovalIn: NSRect(x: 15 - r, y: 13 - r, width: 2 * r, height: 2 * r))
            }
            let dot: NSColor? = switch look {
            case .casting, .connected: .systemGreen
            case .unreachable: .systemRed
            case .normal, .unchecked: nil
            }
            NSGraphicsContext.saveGraphicsState()
            if dot != nil {                              // a clear ring around the dot, as on system badges
                let around = NSBezierPath(rect: NSRect(origin: .zero, size: size))
                around.append(oval(4))
                around.windingRule = .evenOdd
                around.addClip()
            }
            // dimmed until the TV answers, and while it doesn't (the PC's grey body)
            (look == .unchecked || look == .unreachable ? NSColor.labelColor.withAlphaComponent(0.45) : .labelColor).setFill()
            // every edge on a half point: sharp on a Retina screen
            let tv = NSBezierPath(roundedRect: NSRect(x: 0.5, y: 2, width: 17, height: 11.5), xRadius: 3, yRadius: 3)
            let play = frame.map { [2.3, 2.9, 3.5, 2.9][$0 % 4] } ?? 2.9
            tv.move(to: NSPoint(x: 9 - play * 0.75, y: 7.75 - play))
            tv.line(to: NSPoint(x: 9 + play, y: 7.75))
            tv.line(to: NSPoint(x: 9 - play * 0.75, y: 7.75 + play))
            tv.close()
            tv.windingRule = .evenOdd
            tv.fill()
            NSBezierPath(roundedRect: NSRect(x: 5.5, y: 15, width: 7, height: 1.5), xRadius: 0.75, yRadius: 0.75).fill()
            NSGraphicsContext.restoreGraphicsState()
            if let dot { dot.setFill(); oval(2.75).fill() }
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
