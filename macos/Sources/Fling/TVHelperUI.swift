// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import Combine
import FlingKit

/// Port: wires the TV helper (FlingKit/TVHelper.swift: Fling Agent + the TV's app names and
/// icons) to ADB and the panel.
@MainActor
enum HelperGlue {
    static let shared = TVHelper(adb: ADBGlue.shared)
    private static var cancellables = Set<AnyCancellable>()

    static func install(state: AppState) {
        let helper = shared
        let adb = ADBGlue.shared
        helper.onMessage = { [weak state] line in state?.lastError = line }
        helper.watching = { [weak state] in Live.screen.running != nil || state?.status.hasMedia == true }
        adb.$ip.removeDuplicates().receive(on: RunLoop.main)
            .sink { helper.tvChanged(ip: $0) }
            .store(in: &cancellables)
        adb.$link.removeDuplicates().receive(on: RunLoop.main)
            .sink { [weak state] link in
                guard case .connected = link, let state else { return }
                let favs = RemoteExtrasController.of(state).favorites.map(\.package)
                Task { await helper.connected(favorites: favs) }
            }
            .store(in: &cancellables)
        // an app added to the tiles later, or tiles that came after the link
        let extras = RemoteExtrasController.of(state)
        extras.$favoritesRevision.dropFirst().debounce(for: .seconds(1), scheduler: RunLoop.main)
            .sink { [weak extras] _ in
                guard adb.isConnected, let favs = extras?.favorites.map(\.package) else { return }
                Task { await helper.connected(favorites: favs) }
            }
            .store(in: &cancellables)
    }
}

/// Icons read from the TV, decoded once.
@MainActor
enum TVIconCache {
    private static var images: [URL: NSImage] = [:]

    static func image(_ url: URL?) -> NSImage? {
        guard let url else { return nil }
        if let i = images[url] { return i }
        guard let i = NSImage(contentsOf: url) else { return nil }
        images[url] = i
        return i
    }

    static func clear() { images.removeAll() }
}

/// What Fling Agent is and what for, in the same two lines as on the PC and Android.
struct AgentAbout: View {
    static let what = "Dims the TV's screen, keeps it reachable while it sleeps and warns about problems."
    static let without = "The remote works without it. Under 110 KB, no internet access, can be removed."

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(tr(Self.what)).foregroundStyle(.secondary)
            Text(tr(Self.without)).foregroundStyle(.secondary).opacity(0.8)      // quieter, and still easy to read
        }
        .font(.system(size: 10.5))
        .fixedSize(horizontal: false, vertical: true)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Under the tiles, once a TV: a TV without Fling Agent, about which nothing was said yet.
struct HelperConsentRow: View {
    @ObservedObject var helper: TVHelper
    let ip: String
    let favorites: () -> [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(verbatim: "Fling Agent").font(.system(size: 11, weight: .semibold))
            AgentAbout()
            HStack(spacing: 6) {
                Button(tr("Install")) { helper.installAgent(favorites: favorites()) }
                Button(tr("Not needed")) { helper.decline(ip) }
            }
            .controlSize(.small)
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 6))
    }
}

/// Settings → General: Fling Agent on the chosen TV: what it is, how it is there, and Install / Update / Remove.
struct AgentSettings: View {
    @ObservedObject var state: AppState
    @ObservedObject private var helper = HelperGlue.shared
    @ObservedObject private var adb = ADBGlue.shared
    @State private var look: AgentLook?
    /// The TV was asked: without a look, it didn't answer.
    @State private var asked = false
    @State private var busy = false
    @State private var failed: String?

    /// Only Android runs it: not a Samsung, LG, Roku…, nor a Chromecast without a remote.
    private var possible: Bool {
        guard let ip = state.selectedDevice?.ip else { return false }
        if state.isSamsungSelected { return false }
        if state.isNetTVSelected { return state.isFireTVSelected }
        return adb.isConnected || state.tvPaired || state.hasRemotePort[ip] != false
    }
    private var here: Bool { adb.isConnected && adb.ip == state.selectedDevice?.ip }

    private var status: String {
        guard let l = look else { return tr(asked ? "no answer" : "Asking the TV…") }
        switch l.state {
        case .missing: return tr("not installed")
        case .ok: return tr("running ✓")
        case .old: return tr("Update")
        default: return tr("no answer")
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(verbatim: "Fling Agent")
                Spacer()
                if possible, here {
                    if busy { ProgressView().controlSize(.small) } else { Text(status).foregroundStyle(.secondary) }
                }
            }
            AgentAbout()
            if possible, let tv = state.selectedDevice {
                HStack {
                    if !here { Button(tr("Connect ADB")) { ConnectWindowController.shared.show(state: state) } }
                    else if let l = look {
                        if l.state == .missing || l.state == .old { Button(tr(l.state == .old ? "Update Fling Agent" : "Install Fling Agent")) { bring() } }
                        if l.state != .missing { Button(tr("Remove Fling Agent…")) { remove(tv.name) } }
                    } else if asked { Button(tr("Check again")) { run { nil } } }
                }
                .disabled(busy)
                if let failed { Text(tr(failed)).font(.system(size: 11)).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
            }
        }
        .task(id: "\(here) \(adb.ip ?? "") \(helper.revision)") {
            look = nil; asked = false
            if here { look = await helper.agentLook(); asked = !Task.isCancelled }
        }
    }

    private func bring() {
        run { await helper.bringAgent(favorites: RemoteExtrasController.of(state).favorites.map(\.package)); return nil }
    }
    private func run(_ body: @escaping () async -> String?) {
        busy = true
        failed = nil
        Task {
            failed = await body()
            look = await helper.agentLook(); asked = true
            busy = false
        }
    }
    private func remove(_ name: String) {
        let ip = adb.ip
        let a = NSAlert()
        a.messageText = trf("Remove Fling Agent from {name}?", ["name": name])
        a.addButton(withTitle: tr("Remove Fling Agent")).hasDestructiveAction = true
        a.addButton(withTitle: tr("Cancel"))
        guard a.runModal() == .alertFirstButtonReturn, adb.ip == ip else { return }      // another TV by now
        run { await helper.removeAgent() }
    }
}

/// "Dimming" in the "⋯" menu: Off, 20 … 80 %.
struct DimmingMenu: View {
    @ObservedObject var helper: TVHelper

    var body: some View {
        Menu(tr("Dimming")) {
            ForEach(TVAgent.dimChoices, id: \.self) { pct in
                Button((helper.dimLevel == pct ? "✓ " : "") + (pct == 0 ? tr("Off") : "\(pct) %")) {
                    Task { await helper.setDim(pct) }
                }
            }
            Divider()
            Text(tr("Dims the picture with a black layer over it. The TV's backlight stays as it is."))
        }
    }
}
