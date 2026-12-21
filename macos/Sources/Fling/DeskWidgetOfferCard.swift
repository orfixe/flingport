// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import FlingKit
import SwiftUI

/// Port: "New: widgets for the desktop", once after an update (DeskWidgetOffer). The system has no way
/// for an app to open its widget gallery, so the card says where it is.
struct DeskWidgetOfferCard: View {
    @ObservedObject private var remotes = DeskRemotes.shared

    var body: some View {
        if remotes.offers {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "widget.small.badge.plus").font(.system(size: 15)).foregroundStyle(.tint)
                VStack(alignment: .leading, spacing: 3) {
                    Text(tr("New: a TV remote on your desktop")).font(.system(size: 12, weight: .semibold))
                    Text(tr(Self.how)).font(.system(size: 11)).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                Spacer(minLength: 2)
                Button(tr("Got it")) { remotes.dismissOffer() }.buttonStyle(.borderless).font(.system(size: 11))
            }
            .padding(.horizontal, 14).padding(.vertical, 9)
            Separator()
        }
    }

    static let how = "Right-click the desktop → Edit Widgets… → Flingport. Three sizes: power, volume, arrows."
}
