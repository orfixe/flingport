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
    @State private var text = ""
    @FocusState private var fieldFocused: Bool

    init(state: AppState) {
        self.state = state
        self.extras = RemoteExtrasController.of(state)
    }

    var body: some View {
        let apps = extras.favorites
        VStack(spacing: 6) {
            // port: no tiles yet — one clear button instead of a lone "+"
            if apps.isEmpty {
                addMenu(apps, empty: true)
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
                    .contextMenu { chipMenu(i, apps) }
                }
                addMenu(apps)
            }
            }
            if let editing { editRow(editing) }
            if adb.isConnected, helper.consent == nil {
                HelperConsentRow(helper: helper) { extras.favorites.map(\.package) }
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
        .onChange(of: extras.tvID) { _, _ in editing = nil }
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

    private func addMenu(_ apps: [FavoriteApp], empty: Bool = false) -> some View {
        let have = Set(apps.map(\.id))
        let full = apps.count >= FavoriteApps.maxCount
        let current = state.tvCurrentApp.flatMap { pkg -> FavoriteApp? in
            guard !have.contains(pkg), !FavoriteApps.launchers.contains(pkg) else { return nil }
            return TVApp.catalog.first { $0.package == pkg }.map(FavoriteApp.init) ?? FavoriteApp(package: pkg)
        }
        // port: a Samsung, LG or Roku lists its own apps: the rest of the list is offered here
        let ownList = state.tvOwnApps
        let own = ownList ?? []
        let names = Set(apps.map { $0.name.lowercased() })
        let ownNew = own.filter { !have.contains($0.id) && !names.contains($0.name.lowercased()) }
        let catalog = own.isEmpty ? TVApp.catalog.map(FavoriteApp.init).filter { !have.contains($0.id) } : []
        return Menu {
            if full {
                Text(tr("No more room — remove an app first."))
                Divider()
            }
            if let current {
                Button(tr("Open now: ") + current.name) { extras.addFavorite(current) }
                    .disabled(full)
                Divider()
            }
            if !helper.tvApps.isEmpty {
                Button(tr("Fill with the TV's apps")) { fill() }
                let fromTV = helper.tvApps.filter { !have.contains($0) && !FavoriteApps.launchers.contains($0) }
                Menu(tr("Add an app")) {
                    if fromTV.isEmpty { Text(tr("Every app on the TV has a tile already")) }
                    ForEach(fromTV, id: \.self) { pkg in
                        Button(helper.label(pkg) ?? TVApp.displayName(forPackage: pkg)) {
                            var app = FavoriteApp(package: pkg)
                            if let l = helper.label(pkg) { app.name = l }
                            extras.addFavorite(app)
                        }
                        .disabled(full)
                    }
                }
                Divider()
            }
            if !own.isEmpty, ownNew.isEmpty { Text(tr("Every app on the TV has a tile already")) }
            ForEach(ownNew + catalog) { app in
                Button(app.name) { extras.addFavorite(app) }.disabled(full)
            }
            if ownList?.isEmpty == true { Text(tr("The TV hasn't sent its apps yet")) }
            Button(tr("Enter a package…")) { startEdit(.package, text: "") }
                .disabled(full)
            Divider()
            // port: the usual set, saved as the person's own tiles (shown even before the TV lists its apps)
            Button(tr("Add the default set (YouTube, Netflix…)")) {
                extras.setFavorites(apps + FavoriteApps.defaults.filter { !have.contains($0.id) })
            }
            .disabled(full)
        } label: {
            if empty {
                Label(tr("Add apps to the panel"), systemImage: "plus")
                    .font(.system(size: 11.5, weight: .medium)).foregroundStyle(Color.accentColor)
                    .frame(maxWidth: .infinity).contentShape(Rectangle())
            } else {
                // the name is on the picture: a label on a borderless menu itself is not read
                Image(systemName: "plus").font(.system(size: 14, weight: .medium)).foregroundStyle(Color.accentColor)
                    .frame(maxWidth: .infinity, maxHeight: .infinity).contentShape(Rectangle())
                    .accessibilityLabel(tr("Add an app"))
            }
        }
        .menuStyle(.button).buttonStyle(.plain)      // the whole tile opens it, the plus in its middle
        .menuIndicator(.hidden)
        .frame(maxWidth: .infinity, maxHeight: empty ? nil : .infinity)
        .padding(.vertical, empty ? 7 : 3)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
        .contentShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
        .help(tr("Add an app"))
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
