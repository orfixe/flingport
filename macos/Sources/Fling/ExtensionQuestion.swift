// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import FlingKit

/// Port: "let this browser extension in?", asked once per extension (ExtensionGate), and where
/// the answers are kept.
enum ExtensionQuestion {
    static var kept: ExtensionGate.Kept {
        let d = UserDefaults.standard
        return .init(allowed: d.stringArray(forKey: "ext_allowed") ?? [], denied: d.stringArray(forKey: "ext_denied") ?? [],
                     named: d.bool(forKey: "ext_named"), posts: d.bool(forKey: "ext_posts"))
    }

    static func door() -> ExtensionDoor {
        ExtensionDoor(kept: kept, own: {
            // the folder "Show extension folder" makes for "Load unpacked"
            ExtensionGate.unpackedID(folder: ExtensionFiles.copy.appendingPathComponent("chrome"))
        }, save: { k in
            let d = UserDefaults.standard
            d.set(k.allowed, forKey: "ext_allowed")
            d.set(k.denied, forKey: "ext_denied")
            d.set(k.named, forKey: "ext_named")
            d.set(k.posts, forKey: "ext_posts")
            Task { @MainActor in PortServices.shared.extensionsChanged() }
        }, ask: { caller in
            // .default: waits while another question or a menu is open
            RunLoop.main.perform(inModes: [.default]) {
                MainActor.assumeIsolated { open = Open(caller) }
            }
            CFRunLoopWakeUp(CFRunLoopGetMain())
        }, whereToChange: {
            "FlingPort → " + ["Settings", "Casting", "Ask about extensions again"].map { tr($0) }.joined(separator: " → ")
        }, question: { tr("Let a browser extension into FlingPort?") })
    }

    @MainActor private static var open: Open?

    /// Not runModal: it comes unasked, maybe with nobody at the Mac, and until the answer the file
    /// queue, the slideshow and what the TV plays would stand still (their timers don't run then).
    @MainActor private final class Open: NSObject {
        private let caller: ExtensionGate.Caller
        private let alert: NSAlert
        private var esc: Any?

        init(_ c: ExtensionGate.Caller) {
            caller = c
            alert = ExtensionQuestion.alert(c)
            super.init()
            let (no, yes) = (alert.buttons[0], alert.buttons[1])
            (no.target, no.action, yes.target, yes.action) = (self, #selector(refuse), self, #selector(allow))
            alert.layout()
            let w = alert.window
            esc = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak w] e in
                guard e.keyCode == 53, let w, e.window === w else { return e }
                no.performClick(nil)
                return nil
            }
            w.initialFirstResponder = no        // AppKit starts at Allow: a Space typed as it opens must not let one in
            w.level = .floating                 // not lost behind the browser
            w.hidesOnDeactivate = false
            w.center()
            NSApp.activate(ignoringOtherApps: true)
            w.makeKeyAndOrderFront(nil)
        }

        @objc private func refuse() { done(false) }
        @objc private func allow() { done(true) }

        private func done(_ yes: Bool) {
            if let esc { NSEvent.removeMonitor(esc) }
            alert.window.orderOut(nil)
            open = nil
            PortServices.shared.answerExtension(caller, allow: yes)
        }
    }

    @MainActor private static func alert(_ c: ExtensionGate.Caller) -> NSAlert {
        let a = NSAlert()
        a.alertStyle = .warning
        a.messageText = tr("Let a browser extension into FlingPort?")
        let browser: String
        switch c.browser {
        case .chromium: browser = "Chrome, Edge, Brave…"
        case .firefox: browser = "Firefox"
        case .safari: browser = "Safari"
        }
        a.informativeText = tr("It wants to see what is playing and control the TV. Allow it only if you installed the FlingPort extension yourself.")
            + "\n\n\(browser)\n\(c.shownID)"
        a.addButton(withTitle: tr("Don't Allow"))     // the first one is Return's
        a.addButton(withTitle: tr("Allow")).keyEquivalent = ""
        return a
    }
}
