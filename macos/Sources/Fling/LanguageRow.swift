// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI

/// Port: the panel's language row — "Language" with a menu of all supported languages
/// (native names). Picking another one relaunches FlingPort in it (as Settings → Language).
struct LanguageRow: View {
    var body: some View {
        HStack(spacing: 8) {
            Text(tr("Language"))
                .font(.system(size: 12.5))
            Spacer(minLength: 8)
            Picker("", selection: Binding(get: { Lang.current },
                                          set: { if $0 != Lang.current { Lang.set($0) } })) {
                ForEach(Lang.codes, id: \.self) { code in
                    Text(AttributedString(Lang.menuTitle(code))).tag(code)
                }
            }
            .pickerStyle(.menu)
            .labelsHidden()
            .fixedSize()
            .controlSize(.small)
            .help(tr("Restarts FlingPort"))
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 2)
        .padding(.horizontal, 6)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(tr("Language"))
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
        let system = NSAttributedString(string: "\(Lang.flag(nil))  \(tr("As the system"))",
                                        attributes: [.font: NSFont.menuFont(ofSize: 0)])
        var entries: [(String?, NSAttributedString)] = [(nil, system)]
        entries += Lang.codes.map { ($0, Lang.menuTitle($0, size: 0)) }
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
