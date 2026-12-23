// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import AppKit
import FlingKit

/// Port: the Samsung (Smart View) part of the panel, under the remote when a
/// Samsung TV is selected — what the TV's remote connection is doing.
///
/// Mirroring is macOS's own tool, so it is not on the panel: it is a line of the header's "More"
/// menu and of the mini view's menu (`SamsungMirror.menuItem`), shown for a Samsung TV.
/// The Windows build uses Miracast, which macOS doesn't have. Samsung the Windows build uses Miracast, which macOS doesn't have. Samsung
/// TVs from 2018 on take AirPlay instead, and that is macOS's own Screen
/// Mirroring; there's no public API to start it, so FlingPort opens the Displays
/// settings (its "+" menu lists AirPlay TVs) and says, in a notification, where else to find it.
struct SamsungRows: View {
    @ObservedObject var state: AppState

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if let line = state.samsungStatus {
                TVStateRow(text: line, paired: state.tvPaired)
                .padding(.horizontal, 14).padding(.top, 2).padding(.bottom, 4)
            }
        }
    }
}

/// What the TV's remote connection is doing, whole on as many lines as it takes (Samsung, LG and the other network TVs).
struct TVStateRow: View {
    let text: String, paired: Bool

    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: paired ? "dot.radiowaves.left.and.right" : "wifi.exclamationmark")
                .font(.system(size: 10)).accessibilityHidden(true)      // the words beside it say it
            Text(tr(text)).fixedSize(horizontal: false, vertical: true)
        }
        .font(.system(size: 10.5)).foregroundStyle(.secondary)
    }
}

enum SamsungMirror {
    static let hint = "In Displays, press + and choose the TV under AirPlay, or use Control Center ▸ Screen Mirroring. Samsung TVs from 2018 on take AirPlay; Miracast isn't available on macOS."

    /// The line of the panel's menus: opens Displays and tells where the TV is found there.
    @MainActor @ViewBuilder static func menuItem(_ state: AppState) -> some View {
        if state.isSamsungSelected {
            Button(tr("Mirror screen (AirPlay)…")) {
                openScreenMirroring()
                Notifier.shared.post(tr(hint))
            }
        }
    }

    static func openScreenMirroring() {
        let urls = ["x-apple.systempreferences:com.apple.Displays-Settings.extension",
                    "x-apple.systempreferences:com.apple.preference.displays"]
        for raw in urls {
            if let url = URL(string: raw), NSWorkspace.shared.open(url) { return }
        }
    }
}
