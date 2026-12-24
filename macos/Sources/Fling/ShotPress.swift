// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import SwiftUI
import FlingKit

/// Port, development only: with FLING_SHOT_PRESS=1 ShotFit presses each control of its views, every one in a view
/// laid out anew, as VoiceOver's "press" does, and prints what came of it: "PRESS <picture>: <role> | <name> => …"
/// (what the TV got, from FLING_SHOT_TVLOG; the error line; settings; windows; an opened menu's items; what the view
/// shows now). A menu's items are pressed too. With FLING_SHOT_TAB=1 it walks the view by Tab instead ("TAB …") and
/// takes a picture of each stop. The clipboard and "open in the browser" are stand-ins of its own; what would ask
/// macOS for a permission, change the login items or quit is not pressed ("SKIPPED").
@MainActor
enum ShotPress {
    private static let env = ProcessInfo.processInfo.environment
    static let presses = env["FLING_SHOT_PRESS"] != nil
    static let tabs = env["FLING_SHOT_TAB"] != nil
    static var state: AppState?
    fileprivate static var tabWindow: NSWindow?
    fileprivate static var opened: [String] = []
    /// The menu that opens: its items are written down, or the one at this path is pressed.
    private static var menuSeen: [([Int], String, Bool)] = [], menuTarget: [Int]?, menuOpen = false
    private static var ready = false, pages = false

    static func run(_ view: some View, _ name: String, _ folder: String) {
        prepare()
        if tabs { walk(view, name, folder); return }
        // each page of the remote: the keys of the others are off
        if name == "panel-compact", !pages { pages = true
            for m in ["dpad", "touch", "num", "media"] { UserDefaults.standard.set(m, forKey: "remoteMode"); run(view, name + "-" + m, folder) }
            return
        }
        let before = ShotHarness.hosted(view.look(), passes: 2) { controls(of: $0).map(\.said) }
        // FLING_SHOT_PRESS=keys: only what sends the TV a key, for a short run beside an imitation of one
        let keys = Set(["Power", "Back", "Home", "Up", "Down", "Left", "Right", "OK", "Previous track", "Rewind", "Play / Pause", "Fast-forward", "Next track", "Stop", "Mute",
                        "Volume up", "Volume down", "Channel +", "Channel −", "Input", "Guide", "Info", "Settings", "Touchpad", "Subtitles", "1", "0", "Red button"])
        for i in before.indices where env["FLING_SHOT_PRESS"] != "keys" || keys.contains(before[i].components(separatedBy: " | ").dropFirst().first ?? "") { press(view, name, i, nil) }
    }

    // MARK: - pressing

    private static let notPressed = ["Quit FlingPort", "Open at Login", ShortcutAccess.title, "Voice search", "Speak",
                                     "The Mac's media and volume keys control the TV"].map { tr($0) }

    private static func press(_ view: some View, _ name: String, _ i: Int, _ item: [Int]?) {
        guard let state else { return }
        let tv = state.selectedDevice, devices = state.devices, layout = PanelLayoutStore.shared.layout, step = FirstRunCenter.shared.step
        let status = state.status, error = state.lastError, mode = UserDefaults.standard.string(forKey: "remoteMode"), mini = UserDefaults.standard.bool(forKey: MiniPanel.defaultsKey)
        ShotHarness.hosted(view.look(), passes: 2) { host in
            let all = controls(of: host)
            guard i < all.count else { print("PRESS \(name): #\(i) is gone"); return }
            let c = all[i]
            if notPressed.contains(where: { c.said.contains($0) }) { print("SKIPPED \(name): \(c.said)"); return }
            if !c.enabled { print("PRESS \(name): \(c.said) => disabled"); return }
            let texts = said(host), prefs = defaults(), log = tvLog(), windows = Set(NSApp.windows.map(\.windowNumber))
            opened = []; menuSeen = []; menuTarget = item; menuOpen = false
            let slider = c.role == "AXSlider" || c.role == "AXIncrementor"
            if slider { _ = (c.element as? NSAccessibilityProtocol)?.accessibilityPerformIncrement() }
            else { _ = (c.element as? NSAccessibilityProtocol)?.accessibilityPerformPress() }
            let quiet = env["FLING_SHOT_TVLOG"] == nil ? 0.35 : 0.9
            ShotLive.settle(quiet)
            // most of SwiftUI's own take no press from outside VoiceOver: then a real click, at the very edge of what they say is theirs
            var how = ""
            if !slider, !menuOpen, opened.isEmpty, said(host) == texts, defaults() == prefs, tvLog().filter({ !$0.contains("GET /query") }).count == log.filter({ !$0.contains("GET /query") }).count,
               state.lastError == error, state.selectedDevice == tv {
                how = " (click)"
                click(c.frame, in: host)
                ShotLive.settle(quiet)
            }
            var came: [String] = []
            let got = tvLog().dropFirst(log.count).filter { !$0.contains("GET /query") }
            if !got.isEmpty { came.append("TV got: " + got.map { $0.split(separator: " ").dropFirst().joined(separator: " ") }.joined(separator: ", ")) }
            if state.lastError != error { came.append("error line: \(state.lastError ?? "gone")") }
            if state.selectedDevice != tv { came.append("TV: \(state.selectedDevice?.name ?? "none")") }
            let now = defaults()
            let changed = Set(now.keys).union(prefs.keys).filter { now[$0] != prefs[$0] }.sorted()
            if !changed.isEmpty { came.append("settings: " + changed.map { "\($0)=\((now[$0] ?? "gone").prefix(40))" }.joined(separator: ", ")) }
            let new = NSApp.windows.filter { !windows.contains($0.windowNumber) && $0.isVisible }
            if !new.isEmpty { came.append("window: " + new.map { $0.title.isEmpty ? "(untitled)" : $0.title }.joined(separator: ", ")) }
            if !opened.isEmpty { came.append("opened: " + opened.joined(separator: ", ")) }
            if menuOpen, item == nil { came.append("menu of \(menuSeen.count)") }
            let after = said(host)
            let more = after.filter { !texts.contains($0) }, less = texts.filter { !after.contains($0) }
            if !more.isEmpty || !less.isEmpty { came.append("view: +[\(more.prefix(3).joined(separator: "; "))] -[\(less.prefix(3).joined(separator: "; "))]") }
            let path = item.map { p in " > " + (menuSeen.first { $0.0 == p }?.1 ?? "?") } ?? ""
            print("PRESS \(name): \(c.said)\(path)\(how) => \(came.isEmpty ? "NOTHING SEEN" : came.joined(separator: "; "))".replacingOccurrences(of: "\n", with: " "))
            if c.role == "AXCheckBox", c.element.responds(to: NSSelectorFromString("accessibilityPerformPress")) {      // back as it was
                _ = (controls(of: host).first { $0.said == c.said }?.element as? NSAccessibilityProtocol)?.accessibilityPerformPress()
                ShotLive.settle(0.1)
            }
            for w in new { w.sheetParent?.endSheet(w); w.close() }
        }
        let items = item == nil ? menuSeen : []
        state.devices = devices
        state.selectedDevice = tv
        state.apply(tab: nil, status: status)
        state.lastError = error
        if PanelLayoutStore.shared.layout != layout { PanelLayoutStore.shared.layout = layout }
        FirstRunCenter.shared.step = step
        UserDefaults.standard.set(mode, forKey: "remoteMode"); UserDefaults.standard.set(mini, forKey: MiniPanel.defaultsKey)
        for (path, title, on) in items {
            if !on { print("PRESS \(name): #\(i) > \(title) => disabled") }
            else if notPressed.contains(title) { print("SKIPPED \(name): #\(i) > \(title)") }
            else { press(view, name, i, path) }
        }
    }

    /// Two points under the top edge, in the middle: the room that `HitTarget` adds takes it too.
    private static func click(_ frame: CGRect, in host: NSView) {
        guard let w = host.window, frame.width > 0 else { return }
        let at = w.convertPoint(fromScreen: NSPoint(x: frame.midX, y: frame.maxY - 2))
        for kind in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            if let e = NSEvent.mouseEvent(with: kind, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                          windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) { w.sendEvent(e) }
            ShotLive.settle(0.06)
        }
    }

    struct Control { let element: NSObject; let role: String; let said: String; let enabled: Bool; let frame: CGRect }

    static func controls(of host: NSView) -> [Control] {
        NSApp.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        var out: [Control] = [], seen = Set<ObjectIdentifier>()
        let roles: Set<String> = ["AXButton", "AXCheckBox", "AXSlider", "AXPopUpButton", "AXMenuButton", "AXRadioButton", "AXIncrementor", "AXLink", "AXDisclosureTriangle"]
        func go(_ node: Any, _ depth: Int) {
            guard depth < 60, let e = node as? NSObject, seen.insert(ObjectIdentifier(e)).inserted else { return }
            let role = text(e, "accessibilityRole")
            if flag(e, "isAccessibilityElement"), roles.contains(role) {
                var label = text(e, "accessibilityLabel").isEmpty ? text(e, "accessibilityTitle") : text(e, "accessibilityLabel")
                if label.isEmpty, e.responds(to: NSSelectorFromString("accessibilityTitleUIElement")), let t = e.value(forKey: "accessibilityTitleUIElement") as? NSObject {
                    label = text(t, "accessibilityLabel").isEmpty ? text(t, "accessibilityValue") : text(t, "accessibilityLabel")
                }
                let frame = e.responds(to: NSSelectorFromString("accessibilityFrame")) ? (e.value(forKey: "accessibilityFrame") as? NSValue)?.rectValue ?? .zero : .zero
                if flag(e, "isAccessibilityHidden") { return }
                out.append(Control(element: e, role: role, said: "\(role.dropFirst(2)) | \(label) | \(text(e, "accessibilityValue"))",
                                   enabled: !e.responds(to: NSSelectorFromString("isAccessibilityEnabled")) || flag(e, "isAccessibilityEnabled"), frame: frame))
            }
            guard e.responds(to: NSSelectorFromString("accessibilityChildren")), let kids = e.value(forKey: "accessibilityChildren") as? [Any] else { return }
            for kid in kids { go(kid, depth + 1) }
        }
        go(host, 0)
        return out
    }

    private static func text(_ e: NSObject, _ key: String) -> String {
        guard e.responds(to: NSSelectorFromString(key)), let v = e.value(forKey: key), !(v is NSNull) else { return "" }
        return (v as? NSAttributedString)?.string ?? "\(v)"
    }
    private static func flag(_ e: NSObject, _ key: String) -> Bool {
        e.responds(to: NSSelectorFromString(key)) && (e.value(forKey: key) as? Bool ?? false)
    }

    /// Every element's words, for "what is different now".
    private static func said(_ host: NSView) -> [String] {
        var out: [String] = [], seen = Set<ObjectIdentifier>()
        func go(_ node: Any, _ depth: Int) {
            guard depth < 60, let e = node as? NSObject, seen.insert(ObjectIdentifier(e)).inserted else { return }
            if flag(e, "isAccessibilityElement") {
                let words = [text(e, "accessibilityLabel"), text(e, "accessibilityValue")].filter { !$0.isEmpty }.joined(separator: "=")
                if !words.isEmpty, !words.contains("<NS") { out.append(String(words.prefix(70))) }
            }
            for kid in (e.responds(to: NSSelectorFromString("accessibilityChildren")) ? e.value(forKey: "accessibilityChildren") as? [Any] : nil) ?? [] { go(kid, depth + 1) }
        }
        go(host, 0)
        return out
    }

    private static func defaults() -> [String: String] {
        (UserDefaults.standard.persistentDomain(forName: Bundle.main.bundleIdentifier ?? "Fling") ?? [:]).mapValues { "\($0)" }
            .filter { !$0.key.hasPrefix("NS") }
    }
    private static func tvLog() -> [String] {
        guard let path = env["FLING_SHOT_TVLOG"], let s = try? String(contentsOfFile: path, encoding: .utf8) else { return [] }
        return s.split(separator: "\n").map(String.init)
    }

    /// Stand-ins, once: the clipboard, opening things, windows (unseen), menus (closed as soon as they open), dialogs (cancelled).
    private static func prepare() {
        guard !ready else { return }
        ready = true
        func swap(_ c: AnyClass?, _ a: Selector, _ b: Selector) {
            if let c, let x = class_getInstanceMethod(c, a), let y = class_getInstanceMethod(c, b) { method_exchangeImplementations(x, y) }
            else { print("ShotPress: no \(a)"); exit(2) }
        }
        swap(object_getClass(NSPasteboard.self), #selector(getter: NSPasteboard.general), #selector(NSPasteboard.shotGeneral))
        swap(NSWorkspace.self, NSSelectorFromString("openURL:"), #selector(NSWorkspace.shotOpen(_:)))
        swap(NSWorkspace.self, NSSelectorFromString("openURL:configuration:completionHandler:"), #selector(NSWorkspace.shotOpen(_:configuration:completion:)))
        swap(NSWorkspace.self, #selector(NSWorkspace.activateFileViewerSelecting(_:)), #selector(NSWorkspace.shotReveal(_:)))
        swap(NSWindow.self, #selector(NSWindow.makeKeyAndOrderFront(_:)), #selector(NSWindow.shotFront(_:)))
        // macOS's "Keyboard navigation", on for this process alone
        if tabs {
            swap(NSApplication.self, #selector(getter: NSApplication.isFullKeyboardAccessEnabled), #selector(NSApplication.shotKeyboardAccess))
            swap(NSApplication.self, #selector(getter: NSApplication.isActive), #selector(NSApplication.shotActive))
            swap(NSApplication.self, #selector(getter: NSApplication.keyWindow), #selector(NSApplication.shotKeyWindow))
        }
        NotificationCenter.default.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: nil) { note in
            MainActor.assumeIsolated {
                guard let menu = note.object as? NSMenu, !menuOpen else { return }
                menuOpen = true
                list(menu, [], "")
                RunLoop.main.perform(inModes: [.common, .eventTracking]) { MainActor.assumeIsolated { menu.cancelTracking() } }
                if let target = menuTarget {
                    DispatchQueue.main.async {
                        MainActor.assumeIsolated {
                            var m = menu
                            for n in target.dropLast() { if let s = m.item(at: n)?.submenu { m = s } }
                            if let last = target.last, last < m.numberOfItems { m.performActionForItem(at: last) }
                        }
                    }
                }
            }
        }
        let t = Timer(timeInterval: 0.2, repeats: true) { _ in
            MainActor.assumeIsolated {
                guard let w = NSApp.modalWindow else { return }
                opened.append("dialog: \((w as? NSOpenPanel)?.message ?? w.title)")
                (w as? NSSavePanel)?.cancel(nil)
                NSApp.abortModal()
            }
        }
        RunLoop.main.add(t, forMode: .common)
        RunLoop.main.add(t, forMode: .modalPanel)
    }

    private static func list(_ menu: NSMenu, _ path: [Int], _ names: String) {
        menu.update()
        for (n, it) in menu.items.enumerated() where !it.isSeparatorItem {
            let title = names + (it.title.isEmpty ? "(view)" : it.title)
            if let sub = it.submenu { list(sub, path + [n], title + " > ") }
            else if it.action != nil || !it.isEnabled { menuSeen.append((path + [n], title, it.isEnabled && it.action != nil)) }
        }
    }

    // MARK: - by Tab

    /// A window that has the keys though the app hasn't: the ring is drawn only there.
    final class KeyWindow: NSWindow {
        override var canBecomeKey: Bool { true }
        override var isKeyWindow: Bool { true }
        override var isMainWindow: Bool { true }
    }

    private static func walk(_ view: some View, _ name: String, _ folder: String) {
        let host = NSHostingView(rootView: view.look().background(Look.shared.window))
        let size = host.fittingSize
        let window = KeyWindow(contentRect: NSRect(x: -10000, y: -10000, width: size.width, height: size.height), styleMask: [.borderless],
                               backing: .buffered, defer: false)
        window.appearance = NSApp.appearance
        window.contentView = host
        window.orderFrontRegardless()
        tabWindow = window
        NotificationCenter.default.post(name: NSApplication.didBecomeActiveNotification, object: NSApp)
        window.becomeKey()
        window.recalculateKeyViewLoop()
        window.makeFirstResponder(host)
        ShotLive.settle(0.4)
        let all = controls(of: host)
        print("TAB \(name): key view after the host: \(host.nextValidKeyView.map { "\(type(of: $0))" } ?? "none"), accepts \(host.acceptsFirstResponder)")
        print("TAB \(name): \(all.count) controls, keyboard navigation \(NSApp.isFullKeyboardAccessEnabled ? "on" : "off")")
        var stops: [String] = []
        for n in 0..<(all.count + 6) {
            if let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                        windowNumber: window.windowNumber, context: nil, characters: "\t", charactersIgnoringModifiers: "\t",
                                        isARepeat: false, keyCode: 48) { window.sendEvent(e) }
            ShotLive.settle(0.12)
            let on = controls(of: host).first { flag($0.element, "isAccessibilityFocused") }
            let said = on?.said ?? "? \(window.firstResponder.map { String(describing: type(of: $0)) } ?? "nobody")"
            if n > 0, said == stops.first { print("TAB \(name): round after \(n)"); break }
            stops.append(said)
            print("TAB \(name) \(n + 1): \(said) \(on.map { "\(Int($0.frame.width))x\(Int($0.frame.height))" } ?? "")")
            if n < 12, let rep = host.bitmapImageRepForCachingDisplay(in: host.bounds) {
                host.cacheDisplay(in: host.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: folder).appendingPathComponent("tab-\(name)-\(n + 1).png"))
            }
        }
        for c in all where !stops.contains(c.said) && c.enabled { print("TAB-MISSED \(name): \(c.said)") }
        window.orderOut(nil)
    }
}

/// Port, development only: FLING_SHOT_BRIDGE=allow|deny|none with `-bridge_port <port>` and a home folder of its own runs
/// the app's side of the browser extension: the real bridge, the real question (answered by its own button, or
/// left alone), and writes down each tab that comes. FLING_SHOT_SECONDS: how long (20).
@MainActor
enum ShotBridge {
    static func run(_ state: AppState, _ answer: String) {
        setvbuf(stdout, nil, _IOLBF, 0)
        guard (1024...65535).contains(UserDefaults.standard.integer(forKey: "bridge_port")),
              !(47613...47622).contains(UserDefaults.standard.integer(forKey: "bridge_port")) else { print("BRIDGE needs -bridge_port, not the installed app's"); exit(2) }
        let port = PortServices.shared, began = Date()
        port.settings.hotkey = false
        // two TVs that aren't there, the first one chosen; FLING_SHOT_OTHER=<s>: the second is chosen at that second
        state.devices = [DeviceInfo(ip: "192.0.2.20", name: "TV A", model: "Mi TV"), DeviceInfo(ip: "192.0.2.30", name: "TV B", model: "Mi TV")]
        state.selectedDevice = state.devices[0]
        var other = ProcessInfo.processInfo.environment["FLING_SHOT_OTHER"].flatMap(Double.init)
        func say(_ s: String) { print(String(format: "BRIDGE %.1f %@", Date().timeIntervalSince(began), s)) }
        say("kept at start: \(ExtensionQuestion.kept)")
        port.start(state: state)
        var last: PortServices.BrowserTab?, up = false, asked = false, fresh = false
        let end = Double(ProcessInfo.processInfo.environment["FLING_SHOT_SECONDS"] ?? "") ?? 20
        while Date().timeIntervalSince(began) < end {
            ShotLive.settle(0.1)
            if let t = other, Date().timeIntervalSince(began) > t { other = nil; state.selectedDevice = state.devices[1]; say("TV B is chosen now") }
            if !up, let p = port.bridgePort { up = true; say("listening on \(p)") }
            if port.browserTab != last {
                last = port.browserTab
                say("tab: \(last.map { "\($0.browser) | \($0.title) | \($0.url) | resume \($0.resumeAt.map { "\($0)" } ?? "-")" } ?? "none")")
            }
            if let t = last, t.fresh != fresh { fresh = t.fresh; say(fresh ? "tab is fresh" : "tab is too old now") }
            let question = NSApp.windows.first { $0.isVisible && ShotLive.find(NSButton.self, in: $0.contentView) != nil && $0.level == .floating }
            if let w = question, !asked {
                asked = true
                func buttons(_ v: NSView) -> [NSButton] { ((v as? NSButton).map { [$0] } ?? []) + v.subviews.flatMap(buttons) }
                func words(_ v: NSView) -> [String] { ((v as? NSTextField).map { [$0.stringValue] } ?? []) + v.subviews.flatMap(words) }
                let all = w.contentView.map(buttons) ?? []
                say("QUESTION: \((w.contentView.map(words) ?? []).joined(separator: " / ")) buttons \(all.map(\.title))".replacingOccurrences(of: "\n", with: " "))
                ShotLive.settle(0.5)
                if answer != "none" { all.first { $0.title == tr(answer == "allow" ? "Allow" : "Don't Allow") }?.performClick(nil); say("answered: \(answer), kept: \(ExtensionQuestion.kept)") }
            }
            if question == nil { asked = false }
        }
        say("kept at the end: \(ExtensionQuestion.kept)")
        exit(0)
    }
}

extension NSApplication {
    @objc func shotKeyboardAccess() -> Bool { true }
    @objc func shotActive() -> Bool { true }
    @objc func shotKeyWindow() -> NSWindow? { MainActor.assumeIsolated { ShotPress.tabWindow } }
}
extension NSPasteboard {
    @objc class func shotGeneral() -> NSPasteboard { NSPasteboard(name: NSPasteboard.Name("app.orfixe.flingport.shots")) }
}
extension NSWorkspace {
    @objc func shotOpen(_ url: URL) -> Bool { MainActor.assumeIsolated { ShotPress.opened.append(url.absoluteString) }; return true }
    @objc func shotOpen(_ url: URL, configuration: NSWorkspace.OpenConfiguration, completion: ((NSRunningApplication?, Error?) -> Void)?) {
        MainActor.assumeIsolated { ShotPress.opened.append(url.absoluteString) }
    }
    @objc func shotReveal(_ urls: [URL]) { MainActor.assumeIsolated { ShotPress.opened.append("Finder: " + urls.map(\.lastPathComponent).joined(separator: ", ")) } }
}
extension NSWindow {
    @objc func shotFront(_ sender: Any?) {
        alphaValue = 0; ignoresMouseEvents = true
        MainActor.assumeIsolated { ShotPress.opened.append("window: \(title.isEmpty ? "\(type(of: self))" : title)") }
        shotFront(sender)
    }
}
#endif
