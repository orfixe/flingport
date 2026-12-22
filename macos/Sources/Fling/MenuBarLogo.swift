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
        // Settings → Appearance → "Menu bar icon in the icon's colours": the app's icon, small
        if AppLook.shared.colourBar {
            let c = LookArt.colours(AppLook.shared.choice.icon)
            let key = "c-\(look)-\(frame ?? -1)-\(AppLook.shared.choice.icon.rawValue)-\(c.from.hashValue)"
            if let img = cache[key] { return img }
            let img = drawPlate(look, frame: frame, colours: c, edge: AppLook.shared.choice.icon == .paper)
            cache[key] = img
            return img
        }
        let key = "\(look)-\(frame ?? -1)"
        if let img = cache[key] { return img }
        let img = draw(look, frame: frame)
        cache[key] = img
        return img
    }

    /// The icon's plate with its sign, 18 points; the dot in the TV keeps telling the state, and the
    /// whole is dimmed until the TV has answered.
    private static func drawPlate(_ look: Look, frame: Int?, colours c: (from: NSColor, to: NSColor, sign: NSColor), edge: Bool) -> NSImage {
        let img = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            guard let g = NSGraphicsContext.current?.cgContext else { return false }
            if look == .unchecked || look == .unreachable { g.setAlpha(0.6) }
            g.beginTransparencyLayer(auxiliaryInfo: nil)
            let rect = CGRect(x: 1, y: 1, width: 16, height: 16)
            let plate = CGPath(roundedRect: rect, cornerWidth: 4, cornerHeight: 4, transform: nil)
            g.saveGState()
            g.addPath(plate); g.clip()
            if let grad = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB), colors: [c.from.cgColor, c.to.cgColor] as CFArray, locations: [0, 1]) {
                g.drawLinearGradient(grad, start: CGPoint(x: 1, y: 17), end: CGPoint(x: 17, y: 1), options: [])
            }
            g.restoreGState()
            if edge { g.addPath(plate); g.setStrokeColor(NSColor.black.withAlphaComponent(0.18).cgColor); g.setLineWidth(0.5); g.strokePath() }
            let dot: NSColor? = look == .casting || look == .connected ? NSColor(srgbRed: 0.35, green: 0.95, blue: 0.5, alpha: 1)
                : look == .unreachable ? NSColor(srgbRed: 1, green: 0.35, blue: 0.3, alpha: 1) : nil
            LookArt.sign(g, in: rect, colour: c.sign, lit: frame.flatMap { $0 < 3 ? $0 : nil }, dot: dot, swell: frame == 3)
            g.endTransparencyLayer()
            return true
        }
        img.isTemplate = false
        img.accessibilityDescription = "FlingPort"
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
