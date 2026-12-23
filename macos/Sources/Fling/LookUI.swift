// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

// Port (0.13.6): the look chosen in Settings → Appearance, applied. The decisions are in
// FlingKit/LookSets.swift (tested); here they become macOS's own things: the app's light or
// dark appearance, the windows' background, the tint of SwiftUI's controls and the icon.
// Controls, text and menus stay macOS's: a theme only changes what is behind them.

extension NSColor {
    /// "#rrggbb" in sRGB.
    convenience init?(look hex: String) {
        guard let c = lookRGB(hex) else { return nil }
        self.init(srgbRed: c.r, green: c.g, blue: c.b, alpha: 1)
    }
}

@MainActor
final class Look: ObservableObject {
    static let shared = Look()
    /// Posted after a change (the menu-bar icon, the widgets' pages).
    static let changed = Notification.Name("FlingLookChanged")

    @Published private(set) var choice = LookChoice.load()
    /// "The icon in the menu bar in the icon's colours"; off: one colour, as macOS's own icons.
    @Published private(set) var colourBar = UserDefaults.standard.bool(forKey: Look.barKey)
    static let barKey = "lookColourBar"
    private var watches: [Any] = []
    private var started = false
    /// An icon was set in this run (nil doesn't bring the file's back).
    private var ownIcon = false

    /// Dark now: the theme's own word, or the Mac's for a theme that follows it.
    var dark: Bool {
        choice.theme.dark ?? (NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua)
    }

    var nsAccent: NSColor { choice.accent.hex(dark: dark).flatMap { NSColor(look: $0) } ?? .controlAccentColor }
    /// nil: the Mac's own accent, left to macOS.
    var accent: Color? { choice.accent == .system ? nil : Color(nsColor: nsAccent) }
    var nsBackground: NSColor? { choice.theme.background.flatMap { NSColor(look: $0) } }
    var background: Color? { nsBackground.map { Color(nsColor: $0) } }
    /// The window's colour as a solid one (a key of "High contrast", a badge's rim).
    var window: Color { background ?? Color(nsColor: .windowBackgroundColor) }

    func set(_ c: LookChoice) {
        guard c != choice else { return }
        c.save()
        choice = c
        apply()
    }

    /// Development (the pictures): a look shown without being stored.
    func preview(_ c: LookChoice) {
        start()
        choice = c
        apply()
    }

    func setColourBar(_ on: Bool) {
        guard on != colourBar else { return }
        if on { UserDefaults.standard.set(true, forKey: Self.barKey) } else { UserDefaults.standard.removeObject(forKey: Self.barKey) }
        colourBar = on
        NotificationCenter.default.post(name: Self.changed, object: nil)
    }

    /// At launch: the stored look, and every window opened later takes the theme's background.
    func start() {
        guard !started else { return }
        started = true
        apply()
        let nc = NotificationCenter.default
        for name in [NSWindow.didBecomeKeyNotification, NSWindow.didBecomeMainNotification, NSWindow.didChangeOcclusionStateNotification] {
            watches.append(nc.addObserver(forName: name, object: nil, queue: .main) { [weak self] note in
                let window = note.object as? NSWindow
                MainActor.assumeIsolated { if let window { self?.tint(window) } }
            })
        }
        // the Mac turned dark or light, or its accent changed: the accent's shade and the "System" icon follow
        watches.append(NSApp.publisher(for: \.effectiveAppearance).receive(on: RunLoop.main).sink { [weak self] _ in
            self?.systemChanged()
        })
        watches.append(nc.addObserver(forName: NSColor.systemColorsDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.systemChanged() }
        })
    }

    private func systemChanged() {
        objectWillChange.send()
        if choice.icon == .system { NSApp.applicationIconImage = LookArt.icon(choice.icon) }
        NotificationCenter.default.post(name: Self.changed, object: nil)
    }

    func apply() {
        NSApp.appearance = choice.theme.dark.map { NSAppearance(named: $0 ? .darkAqua : .aqua) } ?? nil
        NSApp.windows.forEach(tint)
        // the app's own file is the original icon already: drawn and set at every start it kept 20 MB
        if choice.icon != .fling || ownIcon { ownIcon = true; NSApp.applicationIconImage = LookArt.icon(choice.icon) }
        NotificationCenter.default.post(name: Self.changed, object: nil)
    }

    /// An ordinary window of ours (Settings, Tools, Connection…) takes the theme's background,
    /// title bar included. Not the panel (its own glass) and not the windows macOS draws.
    private func tint(_ w: NSWindow) {
        guard w.styleMask.contains(.titled), !(w is NSSavePanel), !(w is NSColorPanel), !(w is NSFontPanel) else { return }
        let wanted = nsBackground ?? .windowBackgroundColor
        if w.backgroundColor != wanted { w.backgroundColor = wanted }
    }
}

/// At the root of every window's SwiftUI content: the accent, and on the panel (`glass`) the
/// theme's colour over the frosted background, a little see-through as the panel is.
struct LookRoot: ViewModifier {
    var glass = false
    @ObservedObject private var look = Look.shared
    @ObservedObject private var motion = Motion.shared

    func body(content: Content) -> some View {
        content
            .tint(look.accent)
            .accentColor(look.accent)
            // a form or a list draws its own grey over the window: with a theme's background it is let through
            .scrollContentBackground(look.background == nil ? .automatic : .hidden)
            .background { if glass, let bg = look.background { bg.opacity(0.9) } }
            .animation(motion.on ? .easeInOut(duration: 0.2) : nil, value: look.choice)
    }
}

/// A link in the chosen accent (macOS's own link style is always blue); the Mac's link colour
/// with the Mac's accent.
struct LookLinkStyle: ButtonStyle {
    @ObservedObject private var look = Look.shared
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(look.accent ?? Color(nsColor: .linkColor))
            .opacity(!enabled ? 0.4 : configuration.isPressed ? 0.6 : 1)
            .contentShape(Rectangle())
    }
}

private struct LookLinkColour: ViewModifier {
    @ObservedObject private var look = Look.shared
    func body(content: Content) -> some View { content.foregroundStyle(look.accent ?? Color(nsColor: .linkColor)) }
}

extension View {
    /// A `Link` in the chosen accent, as `LookLinkStyle`.
    func lookLink() -> some View { modifier(LookLinkColour()) }
}

extension View {
    func look(glass: Bool = false) -> some View { modifier(LookRoot(glass: glass)) }
}

/// The pictures: the app's icon in a look's colours, and the same as a small plate.
enum LookArt {
    @MainActor private static var cache: [String: NSImage] = [:]

    /// The plate's two colours and the sign's, for now (the "System" icon reads the Mac's accent).
    @MainActor static func colours(_ icon: LookIcon) -> (from: NSColor, to: NSColor, sign: NSColor) {
        if let c = icon.colours, let from = NSColor(look: c.from), let to = NSColor(look: c.to), let sign = NSColor(look: c.sign) {
            return (from, to, sign)
        }
        let a = NSColor.controlAccentColor.usingColorSpace(.sRGB) ?? NSColor(srgbRed: 0, green: 0.48, blue: 1, alpha: 1)
        let p = LookIcon.systemPlate(r: a.redComponent, g: a.greenComponent, b: a.blueComponent)
        return (NSColor(srgbRed: p.from[0], green: p.from[1], blue: p.from[2], alpha: 1),
                NSColor(srgbRed: p.to[0], green: p.to[1], blue: p.to[2], alpha: 1), .white)
    }

    /// The app's icon on macOS's icon grid (a plate of 824 in 1024, with its soft shadow), as
    /// tools/make_icon.swift draws Flingport.icns. `bare`: the plate alone, edge to edge (samples).
    @MainActor static func icon(_ icon: LookIcon, size: CGFloat = 512, bare: Bool = false) -> NSImage {
        let c = colours(icon)
        let key = "\(icon.rawValue)-\(Int(size))-\(bare)-\(c.from.hashValue)"
        if let img = cache[key] { return img }
        let img = NSImage(size: NSSize(width: size, height: size), flipped: false) { _ in
            guard let g = NSGraphicsContext.current?.cgContext else { return false }
            let inset: CGFloat = bare ? 0 : 100, side: CGFloat = 1024 - 2 * inset
            g.scaleBy(x: size / 1024, y: size / 1024)
            let rect = CGRect(x: inset, y: inset, width: side, height: side)
            let plate = CGPath(roundedRect: rect, cornerWidth: side * 0.2245, cornerHeight: side * 0.2245, transform: nil)
            if !bare {
                g.saveGState()
                g.setShadow(offset: CGSize(width: 0, height: -10 * size / 1024), blur: 24 * size / 1024,
                            color: NSColor.black.withAlphaComponent(0.3).cgColor)
                g.addPath(plate); g.setFillColor(c.to.cgColor); g.fillPath()
                g.restoreGState()
            }
            g.saveGState()
            g.addPath(plate); g.clip()
            if let grad = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB),
                                     colors: [c.from.cgColor, c.to.cgColor] as CFArray, locations: [0, 1]) {
                g.drawLinearGradient(grad, start: CGPoint(x: rect.minX, y: rect.maxY), end: CGPoint(x: rect.maxX, y: rect.minY), options: [])
            }
            g.restoreGState()
            // a light plate needs an edge of its own
            // (drawn inside the plate; stronger on the small one of the row of icons, where a white plate on a
            // light window looked smaller than its neighbours)
            if icon == .paper {
                g.saveGState()
                g.addPath(plate); g.clip()
                g.addPath(plate); g.setStrokeColor(NSColor.black.withAlphaComponent(bare ? 0.2 : 0.1).cgColor)
                g.setLineWidth(2 * side / (bare ? 36 : 120)); g.strokePath()
                g.restoreGState()
            }
            sign(g, in: rect, colour: c.sign)
            return true
        }
        if bare { cache[key] = img }           // the app's own icon is NSApp's to keep: 17 MB each once shown
        return img
    }

    /// The sign on the 64-unit grid of the PC's logo: a TV and the dots thrown into it.
    /// `lit`: which thrown dot is bright (the menu bar's animation), nil: all as drawn.
    /// `dot`: the colour of the dot in the TV, when it tells a state.
    static func sign(_ g: CGContext, in rect: CGRect, colour: NSColor, lit: Int? = nil, dot: NSColor? = nil, swell: Bool = false) {
        g.saveGState()
        g.translateBy(x: rect.minX, y: rect.maxY); g.scaleBy(x: rect.width / 64, y: -rect.height / 64)
        g.addPath(CGPath(roundedRect: CGRect(x: 13, y: 26, width: 38, height: 25), cornerWidth: 6, cornerHeight: 6, transform: nil))
        g.setFillColor(colour.withAlphaComponent(0.14).cgColor); g.setStrokeColor(colour.cgColor); g.setLineWidth(3.5)
        g.drawPath(using: .fillStroke)
        let dots: [(CGFloat, CGFloat, CGFloat, CGFloat)] = [(16.5, 12.5, 2, 0.55), (23.5, 16, 2.75, 0.75), (30.5, 21.5, 3.5, 0.9), (37.5, 35, 5.25, 1)]
        for (i, (x, y, r0, a0)) in dots.enumerated() {
            var a = a0, r = r0
            if let lit, i < 3 { a = i == lit ? 1 : 0.4 }
            if i == 3, swell { r += 1 }
            g.setFillColor((i == 3 ? (dot ?? colour) : colour).withAlphaComponent(a).cgColor)
            g.fillEllipse(in: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r))
        }
        g.restoreGState()
    }
}

// MARK: - Settings → Appearance

/// Settings → Appearance: the eight sets, then the theme, the accent and the icon each by
/// itself, and the animations.
struct LookSettings: View {
    @ObservedObject private var look = Look.shared

    var body: some View {
        Form {
            Section {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8, alignment: .top), count: 4), spacing: 8) {
                    ForEach(LookSet.allCases, id: \.self) { set in
                        SetTile(set: set, chosen: look.choice.set == set) { look.set(set.choice) }
                    }
                }
                .padding(.vertical, 4)
                Text(tr("A theme, a colour and an icon in one click. Each can be changed on its own afterwards."))
                    .font(.system(size: 11)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Section {
                Picker(tr("Theme"), selection: part(\.theme)) {
                    ForEach(LookTheme.allCases, id: \.self) { Text(tr($0.title)).tag($0) }
                }
                LabeledContent(tr("Accent")) {
                    HStack(spacing: 7) {
                        ForEach(LookAccent.allCases, id: \.self) { a in
                            AccentDot(accent: a, dark: look.dark, chosen: look.choice.accent == a) { change { $0.accent = a } }
                        }
                    }
                }
                LabeledContent(tr("App icon")) {
                    HStack(spacing: 6) {
                        ForEach(LookIcon.allCases, id: \.self) { i in
                            IconDot(icon: i, chosen: look.choice.icon == i) { change { $0.icon = i } }
                        }
                    }
                }
                Toggle(tr("Menu bar icon in the icon's colours"), isOn: Binding(get: { look.colourBar }, set: { look.setColourBar($0) }))
            }
            Section { MotionSettings() }
        }
        .formStyle(.grouped)
    }

    private func change(_ edit: (inout LookChoice) -> Void) {
        var c = look.choice
        edit(&c)
        look.set(c)
    }

    private func part<T>(_ key: WritableKeyPath<LookChoice, T>) -> Binding<T> {
        Binding(get: { look.choice[keyPath: key] }, set: { v in change { $0[keyPath: key] = v } })
    }
}

/// A set's tile: its window colour with a key in its accent and its icon, the name under it.
private struct SetTile: View {
    let set: LookSet
    let chosen: Bool
    let action: () -> Void
    @Environment(\.colorScheme) private var scheme
    @State private var hovering = false

    var body: some View {
        let c = set.choice
        let dark = c.theme.dark ?? (scheme == .dark)
        let bg = c.theme.background.flatMap { NSColor(look: $0) } ?? (dark ? NSColor(white: 0.17, alpha: 1) : NSColor(white: 0.95, alpha: 1))
        let accent = c.accent.hex(dark: dark).flatMap { NSColor(look: $0) } ?? .controlAccentColor
        let ink = dark ? Color.white : Color.black
        Button(action: action) {
            VStack(spacing: 5) {
                HStack(spacing: 7) {
                    Image(nsImage: LookArt.icon(c.icon, size: 64, bare: true)).resizable().interpolation(.high)
                        .frame(width: 26, height: 26)
                    VStack(alignment: .leading, spacing: 4) {
                        Capsule().fill(Color(nsColor: accent)).frame(width: 30, height: 7)
                        Capsule().fill(ink.opacity(0.75)).frame(width: 22, height: 3)
                        Capsule().fill(ink.opacity(0.3)).frame(width: 30, height: 3)
                    }
                }
                .frame(maxWidth: .infinity, minHeight: 46)
                .background(RoundedRectangle(cornerRadius: 7, style: .continuous).fill(Color(nsColor: bg)))
                .overlay(RoundedRectangle(cornerRadius: 7, style: .continuous).strokeBorder(Color.primary.opacity(0.12)))
                // whole in the narrowest window too ("Sonnenuntergang")
                Text(tr(set.title)).font(.system(size: WordSize.of(tr(set.title), size: 11.5, weight: .semibold, width: 74, least: 0.7), weight: chosen ? .semibold : .regular))
                    .lineLimit(WordSize.lines(tr(set.title))).multilineTextAlignment(.center)
            }
            .padding(5)
            .background(RoundedRectangle(cornerRadius: 10, style: .continuous)
                .fill(chosen ? Color.accentColor.opacity(0.14) : Color.primary.opacity(hovering ? 0.06 : 0)))
            .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous)
                .strokeBorder(chosen ? Color.accentColor : Color.clear, lineWidth: 2))
            .contentShape(RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain)
        .onHover { hovering = $0 }
        .help(tr(set.title)).accessibilityLabel(tr(set.title))
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

/// One accent: a dot of its colour; the Mac's own is the dot split in two halves of light and dark grey.
private struct AccentDot: View {
    let accent: LookAccent
    let dark: Bool
    let chosen: Bool
    let action: () -> Void

    var body: some View {
        let colour = accent.hex(dark: dark).flatMap { NSColor(look: $0) } ?? .controlAccentColor
        Button(action: action) {
            ZStack {
                Circle().fill(Color(nsColor: colour)).frame(width: 18, height: 18)
                if accent == .system {
                    Image(systemName: "apple.logo").font(.system(size: 9, weight: .semibold)).foregroundStyle(.white)
                }
                Circle().strokeBorder(chosen ? Color.primary : Color.clear, lineWidth: 2).frame(width: 25, height: 25)
            }
            .frame(width: 25, height: 25).contentShape(Circle())
        }
        .buttonStyle(.plain)
        .help(tr(accent.title)).accessibilityLabel(tr(accent.title))
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

private struct IconDot: View {
    let icon: LookIcon
    let chosen: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(nsImage: LookArt.icon(icon, size: 64, bare: true)).resizable().interpolation(.high)
                .frame(width: 22, height: 22)
                .padding(3)
                .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(chosen ? Color.accentColor : Color.clear, lineWidth: 2))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(tr(icon.title)).accessibilityLabel(tr(icon.title))
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

/// The look's store under a second name, for where `Look` already means something else (MenuBarLogo.Look).
typealias AppLook = Look
