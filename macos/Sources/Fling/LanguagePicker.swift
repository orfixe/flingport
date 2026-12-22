// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: the language picker. The language is chosen in two places only, and both use this:
///
/// Settings (`offersSystem`): "As the system" first, shown as a globe with the name of the
/// language the Mac gives now ("🌐 Русский"), then every language; the stored choice is marked,
/// the globe's line when nothing is stored.
///
/// The first run's welcome: the languages only. FlingPort already shows itself in the language it
/// found on the Mac (English when the Mac's is not one of ours) and that language is the marked
/// one. Left as it is, nothing is stored and the app goes on following the system; another
/// language picked there is stored as the choice.
struct LanguagePicker: View {
    /// The picker's label (Settings); empty where a caption stands beside it.
    var label = ""
    /// Settings: "As the system" is offered, first.
    var offersSystem = true
    /// False on the first run's welcome: the words change in place, without a restart.
    var relaunch = true
    /// Called after a choice with `relaunch` off.
    var changed: () -> Void = {}

    private static let system = "system"   // the tag of "As the system": the choice itself is nil
    @State private var choice: String

    init(label: String = "", offersSystem: Bool = true, relaunch: Bool = true, changed: @escaping () -> Void = {}) {
        self.label = label
        self.offersSystem = offersSystem
        self.relaunch = relaunch
        self.changed = changed
        _choice = State(initialValue: offersSystem ? (Lang.saved ?? Self.system) : Lang.current)
    }

    var body: some View {
        Picker(label, selection: Binding(get: { choice }, set: { pick($0) })) {
            ForEach(offersSystem ? LangList.choices : LangList.firstRunChoices, id: \.self) { code in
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
