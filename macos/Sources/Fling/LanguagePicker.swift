// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: the language picker. The language is chosen in two places only, the first run's welcome
/// and Settings, and both use this, with the same lines in the same order: "As the system", the
/// Mac's own language, English, Russian, then the rest by their own names (`LangList.choices`).
///
/// The stored choice is the marked line, "As the system" when nothing is stored. On the first
/// run FlingPort already shows itself in the language it found on the Mac; left as it is, nothing
/// is stored and the app goes on following the system.
struct LanguagePicker: View {
    /// The picker's label (Settings); empty where a caption stands beside it.
    var label = ""
    /// False on the first run's welcome: the words change in place, without a restart.
    var relaunch = true
    /// Called after a choice with `relaunch` off.
    var changed: () -> Void = {}

    private static let system = "system"   // the tag of "As the system": the choice itself is nil
    @State private var choice: String

    init(label: String = "", relaunch: Bool = true, changed: @escaping () -> Void = {}) {
        self.label = label
        self.relaunch = relaunch
        self.changed = changed
        _choice = State(initialValue: Lang.saved ?? Self.system)
    }

    var body: some View {
        Picker(label, selection: Binding(get: { choice }, set: { pick($0) })) {
            ForEach(LangList.choices(system: Lang.systemCode()), id: \.self) { code in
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
