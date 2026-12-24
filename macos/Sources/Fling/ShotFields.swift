// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import SwiftUI
import FlingKit

/// Port, development only: FLING_SHOT_LIVE=fields: the real panel with its second window and the real KeyRemote on screen,
/// the fields "Custom" (minutes) there and "Find an app" in the panel typed in by keyboard events; no key may reach the TV (an imitation:
/// RemoteKeyFlash says what KeyRemote took for the TV). "FIELD PASS|FAIL <what>". The Mac's keys are taken for some 20 s.
@MainActor
enum ShotFields {
    private static var toTV: [Int32] = [], failed = 0
    private static var remote: KeyRemote?

    static func run(_ state: AppState) {
        let center = WidgetCenter.shared
        center.runtime = WidgetGlue.resources
        center.tv = AppStateWidgetTV(state: state, look: { WidgetGlue.look() }, cast: { _ in })
        WidgetGlue.ownCards(state)
        for w in center.widgets { center.remove(w.id) }
        for n in ["Sleep", "Dim", "Break"] {
            guard let dir = WidgetGlue.samples.first(where: { $0.lastPathComponent == "MMM-FlingPort" + n }), let p = try? WidgetPackage.read(folder: dir) else { continue }
            center.install(p, hosts: [], start: WidgetGlue.bundled[p.module.name])
        }
        _ = NotificationCenter.default.addObserver(forName: RemoteKeyFlash.name, object: nil, queue: nil) { n in
            let code = n.userInfo?["code"] as? Int32 ?? -1
            MainActor.assumeIsolated { toTV.append(code) }
        }
        let area = NSScreen.main?.visibleFrame ?? .zero
        let bar = NSWindow(contentRect: NSRect(x: area.midX, y: area.maxY - 4, width: 24, height: 4), styleMask: [.borderless], backing: .buffered, defer: false)
        bar.isReleasedWhenClosed = false
        bar.orderFrontRegardless()
        let panel = FlingPanel()
        panel.animates = false
        let host = NSHostingController(rootView: PanelScroll { PanelView(state: state, probesPermissions: false) }.look(glass: true))
        host.sizingOptions = [.preferredContentSize]
        panel.contentViewController = host
        let side = NSHostingView(rootView: PanelView(state: state, probesPermissions: false, side: true).look(glass: true))
        panel.sideContent = side
        remote = KeyRemote(state: state, popover: panel) { [weak panel] e in
            guard let panel, panel.isShown else { return false }
            return e.window === panel.contentViewController?.view.window
        }
        panel.show(relativeTo: bar.contentView!.bounds, of: bar.contentView!, preferredEdge: .minY)
        pump(1.5)
        // macOS may keep another program in front for a moment: asked again, as a second click on the menu bar icon would
        // (the panel closes when another program comes forward, as it should)
        for _ in 0..<8 where !(panel.isShown && NSApp.isActive && main(host)?.isKeyWindow == true) {
            print("FIELD waits: shown \(panel.isShown), active \(NSApp.isActive), key \(main(host)?.isKeyWindow == true), in front \(NSWorkspace.shared.frontmostApplication?.bundleURL?.path ?? "?")")
            NSApp.activate(ignoringOtherApps: true)
            pump(0.3)
            if panel.isShown { main(host)?.makeKeyAndOrderFront(nil) } else { panel.show(relativeTo: bar.contentView!.bounds, of: bar.contentView!, preferredEdge: .minY) }
            pump(1)
        }
        check("the panel is open and FlingPort has the keys", panel.isShown && NSApp.isActive && main(host)?.isKeyWindow == true)
        guard failed == 0 else { finish() }
        remoteWorks(host, "before")

        // "Custom": the sleep timer's (first) and the break's (last)
        let custom = CardWords.text("Break", "CUSTOM")
        for (which, name) in [(0, "sleep"), (1, "break")] {
            let all = ShotPress.controls(of: side).filter { $0.said.contains(custom) }
            guard all.count == 2 else { check("\(name): two buttons \(custom), found \(all.count)", false); continue }
            click(all[which].frame, side)
            pump(0.5)
            guard let f = fields(side).first else { check("\(name): the field is there", false); continue }
            click(screen(f), side)
            pump(0.3)
            check("\(name): the field has the keys", f.currentEditor() != nil && side.window?.isKeyWindow == true)
            f.currentEditor()?.selectAll(nil)
            typed(f, name, [("4", 21), ("5", 23)], "45")
            typed(f, name, [("w", 13), ("a", 0), ("s", 1), ("d", 2), (" ", 49)], "45wasd ")
            silent("\(name): arrows") { for k in [123, 124, 125, 126] as [UInt16] { press("", k) } }
            silent("\(name): Backspace") { f.currentEditor()?.selectedRange = NSRange(location: 7, length: 0); for _ in 0..<5 { press("\u{7f}", 51) } }
            check("\(name): Backspace took five signs", f.stringValue == "45")
            if name == "sleep" {
                silent("\(name): Esc") { press("\u{1b}", 53) }
                pump(0.4)
                check("\(name): after Esc the panel is open and has the keys", panel.isShown && main(host)?.isKeyWindow == true)
                remoteWorks(host, "after Esc")
                click(all[which].frame, side)          // folded again
                pump(0.4)
            } else {
                // the number typed, then "Start" by mouse, with no Return first
                if let go = ShotPress.controls(of: side).first(where: { $0.said.contains(CardWords.text("Break", "START")) }) { click(go.frame, side) }
                pump(0.6)
                let t = UserDefaults.standard.data(forKey: "cardBreak").flatMap { try? JSONDecoder().decode(BreakTimer.self, from: $0) }
                let left = Int(((t?.left(now: Date()) ?? 0) / 60).rounded())
                check("\(name): Start by mouse takes the number typed (45), got \(left)", left == 45)
                pump(0.3)
                check("\(name): the panel has the keys again", main(host)?.isKeyWindow == true)
                remoteWorks(host, "after Start")
                // once more, begun with Return
                if let end = ShotPress.controls(of: side).first(where: { $0.said.contains(CardWords.text("Break", "FINISH")) }) { click(end.frame, side); pump(0.4) }
                let again = ShotPress.controls(of: side).filter { $0.said.contains(custom) }
                if again.count == 2 { click(again[1].frame, side); pump(0.5) }
                if let f = fields(side).first {
                    click(screen(f), side); pump(0.3)
                    f.currentEditor()?.selectAll(nil)
                    typed(f, "\(name) again", [("7", 26)], "7")
                    silent("\(name): Return") { press("\r", 36) }
                    pump(0.5)
                    let t = UserDefaults.standard.data(forKey: "cardBreak").flatMap { try? JSONDecoder().decode(BreakTimer.self, from: $0) }
                    let left = Int(((t?.left(now: Date()) ?? 0) / 60).rounded())
                    check("\(name): Return starts it with the number typed (7), got \(left)", left == 7)
                    remoteWorks(host, "after Return")
                } else { check("\(name) again: the field is there", false) }
            }
        }
        // "Find an app", under the tiles of the panel itself, takes the caret by itself
        let tiles = host.view, w = tiles.window
        let all = ShotPress.controls(of: tiles)
        // with no tiles yet the key says only "Add"
        let add = all.filter { $0.said.contains(tr("Add an app")) } + all.filter { $0.said.contains("| " + tr("Add") + " |") }
        if add.isEmpty { print("FIELD the panel has: \(ShotPress.controls(of: tiles).map(\.said))") }

        if let b = add.first {
            click(b.frame, tiles)
            pump(0.8)
            if let f = fields(tiles).first(where: { $0.placeholderString == tr("Find an app") }) ?? fields(tiles).first {
                check("search: the field has the keys by itself", f.currentEditor() != nil && w?.isKeyWindow == true)
                typed(f, "search", [("w", 13), ("a", 0), ("1", 18), (" ", 49), ("d", 2)], "wa1 d")
                silent("search: arrows, Return, Backspace") { for k in [123, 124, 126, 125, 36, 51] as [UInt16] { press(k == 36 ? "\r" : k == 51 ? "\u{7f}" : "", k) } }
                silent("search: Esc") { press("\u{1b}", 53) }
                check("search: the panel is still open", panel.isShown)
                silent("search: Esc again closes it") { press("\u{1b}", 53) }
                pump(0.5)
                check("search: the panel has the keys again", panel.isShown && main(host)?.isKeyWindow == true)
                remoteWorks(host, "after the search")
            } else { check("search: the field is there", false) }
        } else { check("search: the button is there", false) }
        finish()
    }

    // MARK: - hands

    private static func main(_ c: NSViewController) -> NSWindow? { c.view.window }
    private static func check(_ what: String, _ ok: Bool) {
        if !ok { failed += 1 }
        print("FIELD \(ok ? "PASS" : "FAIL") \(what)")
    }
    private static func finish() -> Never { print("FIELD done, failed: \(failed)"); fflush(stdout); exit(failed == 0 ? 0 : 1) }

    /// The run loop as an app's: events are taken and sent (RunLoop.run alone sends none).
    private static func pump(_ s: TimeInterval) {
        let end = Date(timeIntervalSinceNow: s)
        while Date() < end {
            if let e = NSApp.nextEvent(matching: .any, until: min(end, Date(timeIntervalSinceNow: 0.02)), inMode: .default, dequeue: true) {
                if e.type != .keyDown, e.type != .keyUp { NSApp.sendEvent(e) }        // the person's own keys are not part of it
            }
        }
    }
    /// To the window with the keys, as macOS does.
    private static func press(_ s: String, _ code: UInt16) {
        for kind in [NSEvent.EventType.keyDown, .keyUp] {
            if let e = NSEvent.keyEvent(with: kind, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                        windowNumber: NSApp.keyWindow?.windowNumber ?? 0, context: nil, characters: s.isEmpty ? arrow(code) : s,
                                        charactersIgnoringModifiers: s.isEmpty ? arrow(code) : s, isARepeat: false, keyCode: code) { NSApp.sendEvent(e) }
        }
        pump(0.08)
    }
    private static func arrow(_ c: UInt16) -> String {
        let k = [123: NSLeftArrowFunctionKey, 124: NSRightArrowFunctionKey, 125: NSDownArrowFunctionKey, 126: NSUpArrowFunctionKey][Int(c)] ?? 0
        return String(UnicodeScalar(k).map(Character.init) ?? " ")
    }
    private static func silent(_ what: String, _ body: () -> Void) {
        let n = toTV.count
        body()
        pump(0.1)
        check("\(what): nothing to the TV \(toTV.dropFirst(n))", toTV.count == n)
    }
    private static func typed(_ f: NSTextField, _ name: String, _ keys: [(String, UInt16)], _ want: String) {
        silent("\(name): typing \(keys.map(\.0).joined())") { for (s, k) in keys { press(s, k) } }
        check("\(name): the field says \"\(f.stringValue)\"", f.stringValue == want)
    }
    /// The other half: with no field typed in, an arrow is the TV's.
    private static func remoteWorks(_ c: NSViewController, _ when: String) {
        let n = toTV.count
        press("", 124)
        check("\(when): an arrow goes to the TV", toTV.count == n + 1)
    }
    private static func fields(_ v: NSView) -> [NSTextField] {
        ((v as? NSTextField).map { $0.isEditable && !$0.isHidden ? [$0] : [] } ?? []) + v.subviews.flatMap(fields)
    }
    private static func screen(_ v: NSView) -> CGRect { v.window?.convertToScreen(v.convert(v.bounds, to: nil)) ?? .zero }
    private static func click(_ r: CGRect, _ host: NSView) {
        guard let w = host.window else { return }
        let at = w.convertPoint(fromScreen: NSPoint(x: r.midX, y: r.midY))
        // the release waits in the queue: a field's own tracking loop takes it from there
        for kind in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            guard let e = NSEvent.mouseEvent(with: kind, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                             windowNumber: w.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: kind == .leftMouseDown ? 1 : 0) else { continue }
            NSApp.postEvent(e, atStart: false)
        }
        pump(0.15)
    }
}
#endif
