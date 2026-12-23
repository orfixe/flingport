// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: what steers the TV from the LIVE window, on one card. It comes before the picture the first time (scrcpy's
/// window is another program's: nothing of FlingPort's could stay above it, and a key pressed there goes to the TV),
/// and from "?" beside LIVE's settings.
@MainActor
enum LiveHelp {
    static let seenKey = "live.helpSeen"
    private(set) static var window: NSWindow?
    private static var next: (() -> Void)?

    /// The first time with the keyboard on the TV; without it the card would tell of keys that do nothing.
    static func isDue(_ o: LiveOptions) -> Bool {
        o.keyboardToTV && o.mouse != .watch && !UserDefaults.standard.bool(forKey: seenKey)
    }

    /// `then`: after "Got it", Enter or Esc.
    static func show(then: (() -> Void)? = nil) {
        next = then ?? next
        if window == nil {
            let host = NSHostingController(rootView: LiveHelpCard(done: done).look())
            host.sizingOptions = [.preferredContentSize]
            let w = NSWindow(contentViewController: host)
            w.title = tr("Screen (LIVE)")
            w.styleMask = [.titled]                          // one way out: the button
            w.level = .floating
            w.isReleasedWhenClosed = false
            w.center()
            window = w
        }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }

    private static func done() {
        UserDefaults.standard.set(true, forKey: seenKey)
        window?.close()
        window = nil
        let go = next
        next = nil
        go?()
    }
}

/// The keys are scrcpy's own (its manual, SHORTCUTS) and Android's.
struct LiveHelpCard: View {
    let done: () -> Void

    private static let rows: [(keys: [String], what: String)] = [
        (["←", "↑", "↓", "→"], "Arrows"), (["↩"], "OK"), (["⌥", "B"], "Back"), (["⌥", "H"], "Home"),
        (["⌥", "↑", "↓"], "Volume"), (["A", "B", "C"], "Type on the TV"),
    ]

    var body: some View {
        VStack(spacing: 14) {
            Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 9) {
                ForEach(Self.rows, id: \.what) { row in
                    GridRow {
                        HStack(spacing: 4) { ForEach(row.keys, id: \.self) { cap(Text(verbatim: $0)) } }
                            .environment(\.layoutDirection, .leftToRight)
                            .gridColumnAlignment(.trailing)
                        Text(tr(row.what)).font(.system(size: 13))
                    }
                    .accessibilityElement(children: .combine)
                }
                GridRow {
                    cap(Image(systemName: "cursorarrow.click")).accessibilityHidden(true)
                    Text(tr("Mouse")).font(.system(size: 13))
                }
            }
            Button(action: done) { Text(tr("Got it")).frame(maxWidth: .infinity) }
                .buttonStyle(.borderedProminent).controlSize(.large)
                .keyboardShortcut(.defaultAction)
                .background {                                // Esc does the same
                    Button("", action: done).keyboardShortcut(.cancelAction).opacity(0).accessibilityHidden(true)
                }
        }
        .padding(20)
        .frame(width: 290)
    }

    private func cap(_ face: some View) -> some View {
        face.font(.system(size: 12, weight: .semibold, design: .rounded))
            .frame(minWidth: 24, minHeight: 24)
            .background(Color.primary.opacity(0.08), in: RoundedRectangle(cornerRadius: 6, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 6, style: .continuous).strokeBorder(Color.primary.opacity(0.14)))
    }
}
