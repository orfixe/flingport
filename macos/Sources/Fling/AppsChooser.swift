// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import SwiftUI
import FlingKit

/// Port: "+" of the tiles: the TV's apps (else the usual ones) with a search, and what to do when the TV's list isn't
/// here. In the panel, which has the keys: the second window can't have a field.
struct AppsChooser: View {
    @ObservedObject var state: AppState
    @ObservedObject var extras: RemoteExtrasController
    let close: () -> Void
    let other: (AppsFix) -> Void
    @ObservedObject private var helper = HelperGlue.shared
    @ObservedObject private var adb = ADBGlue.shared
    @State var query = ""
    @FocusState private var focused: Bool
    #if DEBUG
    static var shot: (list: AppsList, query: String)?
    #endif

    private var list: AppsList {
        #if DEBUG
        if let s = Self.shot { return s.list }
        #endif
        let kind = state.selectedDevice.map { state.kind(of: $0) }
        return .of(own: state.tvOwnApps?.count, android: kind == .androidTV || kind == .chromecast || kind == .fireTV || adb.isConnected,
                   adb: adb.isConnected, consent: helper.consent.map { $0 == .yes }, listed: helper.tvApps.count, reading: helper.working)
    }

    /// What the TV has open first, then its own list; the usual apps while it has given none.
    private var candidates: [FavoriteApp] {
        var out: [FavoriteApp] = []
        func made(_ pkg: String) -> FavoriteApp {
            var app = TVApp.catalog.first { $0.package == pkg }.map(FavoriteApp.init) ?? FavoriteApp(package: pkg)
            if let l = helper.label(pkg) { app.name = l }
            return app
        }
        if let pkg = state.tvCurrentApp, FavoriteApps.isPackageName(pkg), !FavoriteApps.launchers.contains(pkg) { out.append(made(pkg)) }
        if let own = state.tvOwnApps, !own.isEmpty { out += own }
        else if !helper.tvApps.isEmpty { out += helper.tvApps.filter { !FavoriteApps.launchers.contains($0) }.map(made) }
        else { out += FavoriteApps.defaults }
        return FavoriteApps.unique(out)
    }

    var body: some View {
        let tiles = extras.favorites, all = candidates, q = query.trimmingCharacters(in: .whitespacesAndNewlines)
        let found = q.isEmpty ? all : all.filter { $0.name.localizedCaseInsensitiveContains(q) || $0.package.localizedCaseInsensitiveContains(q) }
        let full = tiles.count >= FavoriteApps.maxCount
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                TextField(tr("Find an app"), text: $query).textFieldStyle(.roundedBorder).font(.system(size: 12))
                    .focused($focused).onExitCommand { query.isEmpty ? close() : (query = "") }
                Button(action: close) {
                    Image(systemName: "xmark").font(.system(size: 11, weight: .semibold)).foregroundStyle(.secondary)
                        .frame(width: 32, height: 32).contentShape(Rectangle())
                }
                .buttonStyle(.plain).named(tr("Close"))
            }
            if let why = AppsState.chooser(list, query: q, matches: found.count) {
                AppsStateCard(state: state, what: why, other: perform)
            } else if list == .reading {
                HStack(spacing: 6) { BusyMark(); Text(tr("Reading the TV's apps…")).font(.system(size: 11)).foregroundStyle(.secondary) }
            }
            if full { Text(tr("No more room — remove an app first.")).font(.system(size: 11)).foregroundStyle(.secondary) }
            if !found.isEmpty {
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(found) { app in row(app, has: FavoriteApps.same(app, in: tiles) != nil, full: full) }
                    }
                }
                .frame(height: min(192, CGFloat(found.count) * 32))
            }
            FlowRow(spacing: 6) {
                if !helper.tvApps.isEmpty { link("Fill with the TV's apps") { extras.fillFavorites(listed: helper.tvApps) { helper.label($0) } } }
                if list != .unsupported { link(AppsFix.package.title) { other(.package) } }
                if FavoriteApps.defaults.contains(where: { FavoriteApps.same($0, in: tiles) == nil }), !full {
                    link(AppsFix.usualApps.title) { other(.usualApps) }
                }
            }
        }
        .padding(8)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 10))
        .onAppear {
            #if DEBUG
            if let s = Self.shot { query = s.query; return }
            #endif
            DispatchQueue.main.async { focused = true }
        }
    }

    /// An app with a tile stays in its place in the list, ticked: pressed, it shows that tile.
    private func row(_ app: FavoriteApp, has: Bool, full: Bool) -> some View {
        Button { extras.addFavorite(app) } label: {
            HStack(spacing: 8) {
                Group {
                    if let icon = TVIconCache.image(helper.iconURL(app.package)) { Image(nsImage: icon).resizable() }
                    else {
                        Text(app.name.prefix(1).uppercased()).font(.system(size: 10.5, weight: .bold, design: .rounded)).foregroundStyle(.secondary)
                            .frame(maxWidth: .infinity, maxHeight: .infinity).background(Color.primary.opacity(0.1), in: RoundedRectangle(cornerRadius: 5))
                    }
                }
                .frame(width: 20, height: 20)
                Text(app.name).font(.system(size: 12)).lineLimit(1)
                Spacer(minLength: 4)
                Image(systemName: has ? "checkmark" : "plus").font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(has ? Color.secondary : Color.accentColor)
            }
            .padding(.horizontal, 6).frame(minHeight: 32).contentShape(Rectangle())
        }
        .buttonStyle(.plain).disabled(full && !has).opacity(full && !has ? 0.4 : 1)
        .accessibilityLabel(app.name).accessibilityValue(has ? tr("Added") : "")
    }

    private func link(_ title: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(tr(title)).font(.system(size: 11)).multilineTextAlignment(.leading).frame(minHeight: 32)
        }
        .buttonStyle(LookLinkStyle())
    }

    private func perform(_ fix: AppsFix) {
        switch fix {
        case .clearSearch: query = ""; focused = true
        case .readApps:
            Task {
                if state.tvOwnApps != nil { await state.reconnectTV() } else { await helper.connected(favorites: extras.favorites.map(\.package)) }
            }
        case .helper: helper.setConsent(true, favorites: extras.favorites.map(\.package))
        default: other(fix)
        }
    }
}
