// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI

/// Port: the panel's language row — "Language" with English | Русский beside it, the language
/// in use selected. Picking the other one relaunches Flingport in it (as Settings → Language).
struct LanguageRow: View {
    var body: some View {
        HStack(spacing: 8) {
            Text(tr("Language"))
                .font(.system(size: 12.5))
            Spacer(minLength: 8)
            Picker("", selection: Binding(get: { Lang.current },
                                          set: { if $0 != Lang.current { Lang.set($0) } })) {
                Text("English").tag("en")
                Text("Русский").tag("ru")
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .fixedSize()
            .controlSize(.small)
            .help(tr("Flingport restarts in the chosen language."))
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 2)
        .padding(.horizontal, 6)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(tr("Language"))
    }
}

/// Port: the right-click menu's "Language" submenu: As the system / English / Русский, ✓ on
/// the chosen one.
enum LanguageMenu {
    @MainActor
    static func item() -> NSMenuItem {
        let item = NSMenuItem(title: tr("Language"), action: nil, keyEquivalent: "")
        let sub = NSMenu()
        let saved = Lang.saved
        for (code, title) in [(nil as String?, tr("As the system")), ("en", "English"), ("ru", "Русский")] {
            let entry = NSMenuItem(title: title, action: #selector(Target.pick(_:)), keyEquivalent: "")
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
