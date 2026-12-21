// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Carbon.HIToolbox
import FlingKit

/// Port: the Windows build's Win+Shift+C as ⌃⌥⌘C — "cast the current tab" from anywhere.
///
/// Upstream's ⌘⇧C is a passive NSEvent monitor: it needs Accessibility access and leaves
/// the keystroke to the frontmost app (⌘⇧C means something in Finder, Chrome DevTools,
/// many editors). A Carbon hot key needs no permission, and ⌃⌥⌘C is free in macOS and the
/// common apps. Both stay: ⌘⇧C keeps working for those who granted Accessibility.
@MainActor
final class GlobalHotkey {
    static let label = HotkeyBindings.castTabCombo.label

    /// Port: registered through HotkeyCenter, which serves every FlingPort hot key with one
    /// event handler (a second handler would run this action for the user's shortcuts too).
    init(action: @escaping () -> Void) {
        if !HotkeyCenter.shared.setCastTab(action) { NSLog("FlingPort: hotkey ⌃⌥⌘C is taken") }
    }

    deinit {
        MainActor.assumeIsolated { _ = HotkeyCenter.shared.setCastTab(nil) }
    }
}
