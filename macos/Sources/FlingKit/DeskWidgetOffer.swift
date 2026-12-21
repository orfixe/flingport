// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: after an update the panel tells once that there are widgets for the desktop. Not on a fresh
/// install (the first run has enough to say), not without the widgets in this build, not to somebody
/// who has placed one; "Got it" ends it for good.
public enum DeskWidgetOffer {
    static let doneKey = "port.deskWidgetsTold"

    public static func shows(built: Bool, placed: Bool, _ d: UserDefaults = .standard) -> Bool {
        built && !placed && !d.bool(forKey: doneKey) && !FirstRun.needed(d)
    }
    public static func finish(_ d: UserDefaults = .standard) { d.set(true, forKey: doneKey) }
}
