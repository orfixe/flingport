// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI

/// Port: the panel is as high as its content, up to what the screen has room for; a higher one
/// scrolls. (The popover used to keep the full height, and its top was off a laptop's screen.)
@MainActor
final class PanelRoom: ObservableObject {
    static let shared = PanelRoom()
    @Published private(set) var most: CGFloat = 800
    var content: CGFloat = 0

    /// Before the panel opens: the screen it opens on. The margin is for the popover's arrow and edge.
    func fit(_ screen: NSScreen?) {
        guard let screen = screen ?? NSScreen.main else { return }
        fit(height: screen.visibleFrame.height - 32)
    }

    func fit(height: CGFloat) {
        let room = max(320, height)
        if room != most { most = room }
    }

    /// The wheel moves around the TV over the remote's page; elsewhere it scrolls a panel that is too high.
    func takesScroll(_ event: NSEvent) -> Bool {
        content > most + 1 && !TVScrollArea.contains(event)
    }
}

struct PanelScroll<Content: View>: View {
    @ObservedObject private var room = PanelRoom.shared
    @ViewBuilder let content: () -> Content

    var body: some View {
        CappedHeight(most: room.most) {
            ScrollView(.vertical) {
                content()
                    .background(GeometryReader { g in
                        Color.clear.onChange(of: g.size.height, initial: true) { _, h in PanelRoom.shared.content = h }
                    })
            }
            .scrollBounceBehavior(.basedOnSize)
        }
    }
}

/// Its one subview at its own height, or `most` if that is less.
private struct CappedHeight: Layout {
    let most: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        guard let v = subviews.first else { return .zero }
        let own = v.sizeThatFits(ProposedViewSize(width: proposal.width, height: nil))
        return CGSize(width: own.width, height: min(own.height, most))
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews.first?.place(at: bounds.origin, proposal: ProposedViewSize(bounds.size))
    }
}

/// Laid behind the remote's page: here the wheel stays the TV's, also in a panel that scrolls.
struct TVScrollArea: NSViewRepresentable {
    @MainActor private static let areas = NSHashTable<NSView>.weakObjects()

    func makeNSView(context: Context) -> NSView {
        let v = NSView()
        Self.areas.add(v)
        return v
    }

    func updateNSView(_ v: NSView, context: Context) {}

    @MainActor static func contains(_ event: NSEvent) -> Bool {
        areas.allObjects.contains { v in
            v.window != nil && v.window === event.window
                // visibleRect alone reaches outside a view that doesn't clip, the default since macOS 14
                && v.bounds.intersection(v.visibleRect).contains(v.convert(event.locationInWindow, from: nil))
        }
    }
}
