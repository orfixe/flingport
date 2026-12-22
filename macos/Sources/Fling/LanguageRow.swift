// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: the one language picker, for Settings and the first run: "As the system" and every
/// language from `LangList.choices`, in that order, the chosen one marked. The right-click menu
/// (LanguageMenu below) is built from the same list and titles.
struct LanguagePicker: View {
    /// The picker's label (Settings); empty where a caption stands beside it.
    var label = ""
    /// False on the first run's welcome: the words change in place, without a restart.
    var relaunch = true
    /// Called after a choice with `relaunch` off.
    var changed: () -> Void = {}

    private static let system = "system"   // the tag of "As the system": the choice itself is nil
    @State private var choice = Lang.saved ?? LanguagePicker.system

    var body: some View {
        Picker(label, selection: Binding(get: { choice }, set: { pick($0) })) {
            ForEach(LangList.choices, id: \.self) { code in
                Text(AttributedString(Lang.menuTitle(code))).tag(code ?? Self.system)
            }
        }
    }

    private func pick(_ tag: String) {
        guard tag != choice else { return }
        choice = tag
        Lang.set(tag == Self.system ? nil : tag, relaunch: relaunch)
        changed()
    }
}

/// Port: the right-click menu's "Language" submenu: As the system + every supported
/// language (native names), ✓ on the chosen one.
enum LanguageMenu {
    @MainActor
    static func item() -> NSMenuItem {
        let item = NSMenuItem(title: tr("Language"), action: nil, keyEquivalent: "")
        let sub = NSMenu()
        let saved = Lang.saved
        let entries = LangList.choices.map { ($0, Lang.menuTitle($0, size: 0)) }
        for (code, title) in entries {
            let entry = NSMenuItem(title: title.string, action: #selector(Target.pick(_:)), keyEquivalent: "")
            entry.attributedTitle = title
            entry.target = Target.shared
            entry.representedObject = code
            entry.state = saved == code ? .on : .off
            sub.addItem(entry)
        }
        item.submenu = sub
        return item
    }

    private final class Target: NSObject {
        static let shared = Target()
        @objc func pick(_ sender: NSMenuItem) {
            let code = sender.representedObject as? String
            if code != Lang.saved { Lang.set(code) }
        }
    }
}
