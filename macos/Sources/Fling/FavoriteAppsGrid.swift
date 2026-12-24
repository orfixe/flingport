// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import FlingKit

/// Port (Windows `fling_remote.AppGrid`): the app chips are the TV's favourites, kept per
/// TV in UserDefaults. Right-click a chip to move, rename or remove it; "+" adds the app
/// that is open on the TV, a catalog app or any package; on a Samsung, LG or Roku, the apps
/// the TV says it has (its known apps are the tiles until the person makes their own set). Apps open over the remote protocol (app links; a bare package goes as
/// `market://launch?id=…`).
struct FavoriteAppsGrid: View {
    @ObservedObject var state: AppState
    @ObservedObject var extras: RemoteExtrasController
    @ObservedObject private var helper = HelperGlue.shared       // port: the TV's own names and icons
    @ObservedObject private var adb = ADBGlue.shared
    @ObservedObject private var layoutStore = PanelLayoutStore.shared   // port: tiles per row

    /// Rename holds the app's id, not its index: the list can change while the field is open.
    private enum Edit: Equatable { case rename(String), package }
    @State private var editing: Edit?
    @State var choosing = false
    @State private var text = ""
    @FocusState private var fieldFocused: Bool

    init(state: AppState, choosing: Bool = false) {
        self.state = state
        _choosing = State(initialValue: choosing)
        self.extras = RemoteExtrasController.of(state)
    }

    var body: some View {
        let apps = extras.favorites
        VStack(spacing: 6) {
            // port: no tiles yet — what to do instead of a lone "+"
            if apps.isEmpty {
                if !choosing { AppsStateCard(state: state, what: .noApps, other: perform) }
            } else {
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 4), count: layoutStore.layout.tilesPerRow), spacing: 4) {
                ForEach(Array(apps.enumerated()), id: \.element.id) { i, app in
                    let name = shownName(app)
                    AppChip(name: name, icon: TVIconCache.image(helper.iconURL(app.package)),
                            active: !app.package.isEmpty && app.package == state.tvCurrentApp) {
                        Task {
                            // Fling Agent opens the app by its TV launcher entry; else the remote.
                            // port: a tile goes only when the TV says exactly it hasn't the app
                            switch await helper.launch(app.package, name: name) {
                            case .done: return
                            case .missing: await extras.notOpened(app, name: name)
                            case .noAgent: await extras.launch(app, name: name)
                            }
                        }
                    }
                    .help(name + "\n" + tr("Click to open on the TV, right-click to edit"))
                    .overlay(RoundedRectangle(cornerRadius: 9).strokeBorder(Color.accentColor, lineWidth: 1.5)
                        .opacity(extras.already?.id == app.id ? 1 : 0))
                    .contextMenu { chipMenu(i, apps) }
                }
                addButton
            }
            }
            if let had = extras.already {
                Text(trf("Already on the panel: {name}", ["name": shownName(had)])).font(.system(size: 11)).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            if choosing {
                AppsChooser(state: state, extras: extras, close: { animate(.easeOut(duration: 0.18)) { choosing = false } }) { perform($0) }
            }
            if let editing { editRow(editing) }
            if adb.isConnected, let ip = adb.ip, ip == state.selectedDevice?.ip, helper.offers(ip) {
                HelperConsentRow(helper: helper, ip: ip) { extras.favorites.map(\.package) }
            } else if extras.offersFill(listed: helper.tvApps) {
                HStack(spacing: 6) {
                    Image(systemName: "square.grid.2x2").font(.system(size: 10)).foregroundStyle(.secondary)
                    Button(tr("Fill with the TV's apps")) { fill() }.controlSize(.small)
                    Spacer()
                    Button(tr("Keep mine")) { extras.fillAnswered() }.controlSize(.small)
                }
                .padding(8)
                .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 6))
            }
        }
        .padding(.horizontal, 12).padding(.bottom, 8)
        .onChange(of: extras.tvID) { _, _ in editing = nil; choosing = false; extras.already = nil }
        // port: tiles only for apps the TV has, once it said which (FavoriteApps.shown)
        .onChange(of: helper.tvApps, initial: true) { _, apps in
            extras.installedApps = apps.isEmpty ? nil : Set(apps)
        }
        .onChange(of: state.tvCurrentApp, initial: true) { _, pkg in extras.sawOpen(pkg) }
    }

    private func fill() { extras.fillFavorites(listed: helper.tvApps) { helper.label($0) } }

    // MARK: - menus

    @ViewBuilder private func chipMenu(_ i: Int, _ apps: [FavoriteApp]) -> some View {
        Button(tr("Move left")) { extras.setFavorites(FavoriteApps.moving(apps, at: i, by: -1)) }
            .disabled(i == 0)
        Button(tr("Move right")) { extras.setFavorites(FavoriteApps.moving(apps, at: i, by: 1)) }
            .disabled(i >= apps.count - 1)
        Button(tr("Rename…")) { startEdit(.rename(apps[i].id), text: apps[i].name) }
        Divider()
        Button(tr("Remove")) {
            var next = apps
            next.remove(at: i)
            extras.setFavorites(next)
        }
    }

    /// "+": the chooser opens under the tiles.
    private var addButton: some View {
        Button { editing = nil; extras.already = nil; animate(.easeOut(duration: 0.18)) { choosing.toggle() } } label: {
            Image(systemName: choosing ? "minus" : "plus").font(.system(size: 14, weight: .medium)).foregroundStyle(Color.accentColor)
                .frame(maxWidth: .infinity, minHeight: 32, maxHeight: .infinity)
                .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
                .contentShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
        }
        .buttonStyle(.plain).named(tr(choosing ? "Close" : "Add an app"))
    }

    private func perform(_ fix: AppsFix) {
        switch fix {
        case .addApp: animate(.easeOut(duration: 0.18)) { choosing = true }
        case .usualApps: extras.setFavorites(extras.favorites + FavoriteApps.defaults)
        case .package: startEdit(.package, text: "")
        default: break
        }
    }

    /// The TV's own name for an app added by its package and never renamed.
    private func shownName(_ app: FavoriteApp) -> String {
        guard !app.package.isEmpty, app.name == TVApp.displayName(forPackage: app.package),
              let l = helper.label(app.package) else { return app.name }
        return l
    }

    // MARK: - rename / package, edited in place (a dialog would close the panel)

    private func startEdit(_ e: Edit, text: String) {
        self.text = text
        editing = e
        DispatchQueue.main.async { fieldFocused = true }
    }

    private func editRow(_ e: Edit) -> some View {
        HStack(spacing: 6) {
            TextField(tr(e == .package ? "App package, e.g. org.videolan.vlc" : "Button label"), text: $text)
                .textFieldStyle(.roundedBorder)
                .font(.system(size: 11.5))
                .focused($fieldFocused)
                .onSubmit { commit(e) }
                .onExitCommand { editing = nil }
            Button(tr(e == .package ? "Add" : "Save")) { commit(e) }
                .controlSize(.small)
            Button(tr("Cancel")) { editing = nil }
                .controlSize(.small)
        }
    }

    private func commit(_ e: Edit) {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { editing = nil; return }
        switch e {
        case .rename(let id):
            var apps = extras.favorites
            guard let i = apps.firstIndex(where: { $0.id == id }) else { break }
            apps[i].name = String(value.prefix(40))
            extras.setFavorites(apps)
        case .package:
            guard FavoriteApps.isPackageName(value) else {
                state.lastError = "That doesn't look like an Android package name."
                return
            }
            let app = TVApp.catalog.first { $0.package == value }.map(FavoriteApp.init)
                ?? FavoriteApp(package: value)
            extras.addFavorite(app)
        }
        editing = nil
    }
}
