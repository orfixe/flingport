// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: the panel's header, as on the PC (desktop/fling_app.py `Panel`): LIVE, the mouse on the
/// TV, a menu (Connect TV…, Tools…, Quit) and Settings. What used to be rows at the bottom of a
/// long panel lives here or in its own window, so the panel fits on the screen.
struct PanelHeader: View {
    @ObservedObject var state: AppState
    @ObservedObject private var screen: TVScreen = Live.screen
    @ObservedObject private var column = WidgetColumn.shared
    @ObservedObject private var adb = ADBGlue.shared

    var body: some View {
        HStack(spacing: 6) {
            Button { Live.toggle(.screen, state) } label: {
                Text("LIVE").font(.system(size: 10.5, weight: .bold)).tracking(0.5)
                    .padding(.horizontal, 7).padding(.vertical, 2.5)
                    .background(Capsule().fill(screen.running == .screen ? Color.red : Color.secondary.opacity(0.18)))
                    .foregroundStyle(screen.running == .screen ? Color.white : Color.primary)
            }
            .buttonStyle(.plain)
            .help(tr(screen.running == .screen ? "Close the screen" : "Screen in its own window"))
            icon(screen.running == .mouseOnly ? "cursorarrow.motionlines.click" : "cursorarrow.motionlines",
                 screen.running == .mouseOnly ? "Close the mouse" : "Mouse only, no picture") {
                Live.toggle(.mouseOnly, state)
            }
            Spacer(minLength: 4)
            Menu {
                Button(tr("Cast clipboard URL")) { Task { await PortServices.shared.castClipboard() } }
                Button(tr("Send files…")) { PortServices.shared.pickFiles() }
                Button(tr("Photo slideshow…")) { PortServices.shared.pickFiles(slideshow: true) }
                Divider()
                Button(tr("Connection…")) { ConnectWindowController.shared.show(state: state) }
                Button(tr("Tools…")) { ToolsWindowController.shared.show(state: state) }
                Divider()
                Button(tr("Quit Flingport")) { NSApp.terminate(nil) }
            } label: {
                Image(systemName: "ellipsis.circle").font(.system(size: 13))
            }
            .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
            .help(tr("More"))
            // port: the second window beside the remote (tabs, what plays, widgets), shown or hidden (kept)
            // port: while hidden, lit when something plays — it is in there (PC: "Show what plays on the TV")
            let playing = state.panel == .casting || adb.nowPlaying.isLive
            Button { column.hidden.toggle() } label: {
                Image(systemName: column.hidden ? "sidebar.right" : "sidebar.squares.right").font(.system(size: 13))
                    .foregroundStyle(column.hidden && playing ? Color.accentColor : Color.primary)
            }
            .buttonStyle(.borderless)
            .help(tr(!column.hidden ? "Hide the side window" : playing ? "Show what plays on the TV" : "Show the side window"))
            icon("gearshape", "Settings…") { PortServices.shared.openSettings() }
        }
        .padding(.horizontal, 12).padding(.top, 8).padding(.bottom, 4)
    }

    private func icon(_ name: String, _ help: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) { Image(systemName: name).font(.system(size: 13)) }
            .buttonStyle(.borderless).help(tr(help))
    }
}

/// Port: "Connection…" (the PC's window "Connect TV"): ADB to the TV and the TV screen's options,
/// out of the panel.
@MainActor
final class ConnectWindowController: NSObject, NSWindowDelegate {
    static let shared = ConnectWindowController()
    private var window: NSWindow?

    func show(state: AppState) {
        if window == nil {
            let host = NSHostingController(rootView: ConnectView(state: state))
            host.sizingOptions = [.preferredContentSize]
            let w = NSWindow(contentViewController: host)
            w.title = tr("Connect TV")
            w.styleMask = [.titled, .closable]
            w.isReleasedWhenClosed = false
            w.delegate = self
            w.center()
            window = w
        }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }

    func windowWillClose(_ notification: Notification) { window = nil }
}

private struct ConnectView: View {
    @ObservedObject var state: AppState

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ADBSection(adb: ADBGlue.shared, state: state)
            Separator()
            LiveRows(state: state)
        }
        .padding(.vertical, 8)
        .frame(width: 360)
    }
}
