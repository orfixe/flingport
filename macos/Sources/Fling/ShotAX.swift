// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import SwiftUI

/// Port, development only: with FLING_SHOT_AX=1 ShotFit doesn't draw its views but reads them as VoiceOver
/// would, in this process and without VoiceOver: "AX <picture>: <role> | <name> | <value>" for each element, and
/// "NONAME <picture>: …" for a control that has no name or only its symbol's.
@MainActor
enum ShotAX {
    static let on = ProcessInfo.processInfo.environment["FLING_SHOT_AX"] != nil
    private static var nameless = 0

    static func read(_ view: some View, _ name: String) {
        // SwiftUI builds the tree only for a reader; this says there is one, to this process alone
        NSApp.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        ShotHarness.hosted(view.look()) { host in
            var seen = Set<ObjectIdentifier>(), count = 0
            walk(host, name, 0, &seen, &count)
            print("AX-COUNT \(name): \(count)")
        }
    }

    static func finish() { print("nameless controls: \(nameless)") }

    private static let controls: Set<String> = ["AXButton", "AXCheckBox", "AXSlider", "AXTextField", "AXTextArea", "AXPopUpButton", "AXMenuButton",
                                                "AXRadioButton", "AXRadioGroup", "AXIncrementor", "AXLink", "AXDisclosureTriangle", "AXComboBox", "AXImage"]

    private static func walk(_ node: Any, _ name: String, _ depth: Int, _ seen: inout Set<ObjectIdentifier>, _ count: inout Int) {
        let o = node as AnyObject
        guard depth < 60, seen.insert(ObjectIdentifier(o)).inserted, let e = o as? NSObject else { return }
        func text(_ key: String) -> String {
            guard e.responds(to: NSSelectorFromString(key)), let v = e.value(forKey: key) else { return "" }
            if v is NSNull { return "" }
            return (v as? NSAttributedString)?.string ?? "\(v)"
        }
        func flag(_ key: String) -> Bool {
            e.responds(to: NSSelectorFromString(key)) && (e.value(forKey: key) as? Bool ?? false)
        }
        let role = text("accessibilityRole")
        let shown = flag("isAccessibilityElement")
        if shown {
            count += 1
            var label = text("accessibilityLabel")
            if label.isEmpty { label = text("accessibilityTitle") }
            if label.isEmpty, let t = e.responds(to: NSSelectorFromString("accessibilityTitleUIElement")) ? e.value(forKey: "accessibilityTitleUIElement") as? NSObject : nil {
                label = (t.value(forKey: "accessibilityLabel") as? String) ?? ""
                if label.isEmpty { label = (t.value(forKey: "accessibilityValue") as? String) ?? "" }
            }
            var line = [role.replacingOccurrences(of: "AX", with: "") + (text("accessibilitySubrole").isEmpty ? "" : "/" + text("accessibilitySubrole")), label, text("accessibilityValue")]
            if flag("isAccessibilitySelected") { line.append("SELECTED") }
            if e.responds(to: NSSelectorFromString("isAccessibilityEnabled")), !flag("isAccessibilityEnabled") { line.append("DISABLED") }
            if !text("accessibilityHelp").isEmpty { line.append("help: " + text("accessibilityHelp")) }
            if let a = e.value(forKey: "accessibilityCustomActions") as? [NSAccessibilityCustomAction], !a.isEmpty { line.append("actions: " + a.map(\.name).joined(separator: ", ")) }
            let said = String(repeating: " ", count: depth) + line.joined(separator: " | ").replacingOccurrences(of: "\n", with: " ")
            print("AX \(name): \(said)")
            if controls.contains(role), label.isEmpty { nameless += 1; print("NONAME \(name): \(said)") }
            // the target's own size: what a click takes when it is inside the control's frame
            if controls.contains(role), role != "AXImage", let r = (e.value(forKey: "accessibilityFrame") as? NSValue)?.rectValue, min(r.width, r.height) < 31.5 {
                print("SMALL \(name): \(Int(r.width.rounded()))x\(Int(r.height.rounded())) \(said.trimmingCharacters(in: .whitespaces))")
            }
        }
        guard e.responds(to: NSSelectorFromString("accessibilityChildren")), let kids = e.value(forKey: "accessibilityChildren") as? [Any] else { return }
        for kid in kids { walk(kid, name, depth + 1, &seen, &count) }
    }
}
#endif
