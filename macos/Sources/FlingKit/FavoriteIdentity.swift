// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: which tiles are the same app. By what opens and where, never by the name or a likeness: the TV's own id,
/// the package, or a link whose package is known. Two links into one app (two films) are two tiles.
public extension FavoriteApps {
    /// The usual apps' ids in the lists of Samsung, LG and Roku TVs → the package (as the PC's fling_appid).
    private static let ownIDs: [String: String] = {
        var out: [String: String] = [:]
        for ids in [SamsungProtocol.knownApps, NetTVProto.webosKnownIDs, NetTVProto.rokuKnownIDs] {
            for (name, id) in ids { if let app = TVApp.catalog.first(where: { $0.name == name }) { out[id] = app.package } }
        }
        return out
    }()

    /// The tile holds the app's id in the TV's own list instead of a link.
    private static func listID(_ link: String) -> String? {
        TizenLink(link)?.id ?? (link.isEmpty || link.contains("://") ? nil : link)
    }

    /// Fire TV has some of the usual apps under Amazon's own packages (FireTVProto opens them so).
    private static let amazons: [String: String] = Dictionary(
        FireTVProto.packages.flatMap { usual, own in own.map { ($0, usual) } }, uniquingKeysWith: { a, _ in a })
    internal static func usual(_ package: String) -> String { amazons[package] ?? package }

    /// The package a link alone opens: the catalog's own link, a known id of the TV's list, or a bare
    /// `market://launch?id=…`.
    static func knownPackage(link: String) -> String? {
        if let id = listID(link) { return ownIDs[id] }
        if let known = TVApp.catalog.first(where: { $0.link == link }) { return known.package }
        let start = launchLink(forPackage: "")
        guard link.hasPrefix(start) else { return nil }
        let package = String(link.dropFirst(start.count))
        return isPackageName(package) ? package : nil
    }

    /// The link only opens the app, with nothing chosen in it.
    static func isPlain(link: String, package: String) -> Bool {
        if link.isEmpty || knownPackage(link: link).map(usual) == usual(package) { return true }
        guard let colon = link.range(of: "://") else { return false }
        let rest = link[colon.upperBound...]
        if rest.isEmpty { return true }
        guard ["http", "https"].contains(link[..<colon.lowerBound].lowercased()) else { return false }
        let host = rest.hasSuffix("/") ? rest.dropLast() : rest
        return !host.contains { "/?#".contains($0) }
    }

    /// The package; with a link into the app, the package and the whole link; a link of no known package is itself.
    static func identity(link: String, package: String) -> String {
        // the TV's own id is what opens, whatever package came with it
        if let id = listID(link) { return ownIDs[id] ?? (TizenLink(link) == nil ? id : TizenLink.prefix + id) }
        guard let package = package.isEmpty ? knownPackage(link: link) : usual(package) else { return link }
        return isPlain(link: link, package: package) ? package : package + " " + link
    }

    /// Each app once, where its first tile stood. A repeat gives that tile the package or the person's name it lacks.
    static func unique(_ apps: [FavoriteApp]) -> [FavoriteApp] {
        // a link saved with its package beside the same link without one: the pair is known from the first
        var pairs: [String: Set<String>] = [:]
        for a in apps where !a.package.isEmpty && !a.link.isEmpty { pairs[a.link, default: []].insert(a.package) }
        var out: [FavoriteApp] = [], places: [String: Int] = [:]
        for a in apps {
            var id = a.id
            if a.package.isEmpty, let known = pairs[a.link], known.count == 1, let package = known.first {
                id = identity(link: a.link, package: package)
            }
            guard let i = places[id] else { places[id] = out.count; out.append(a); continue }
            if out[i].package.isEmpty, !a.package.isEmpty {
                out[i].package = a.package
                if listID(out[i].link) == nil { out[i].link = a.link }
            } else if listID(a.link) != nil, listID(out[i].link) == nil { out[i].link = a.link }     // the TV's own id is exact
            if !hasOwnName(out[i]), hasOwnName(a) { out[i].name = a.name }
        }
        return out
    }

    /// The person renamed it (or the TV named it), it isn't the name FlingPort gives by itself.
    private static func hasOwnName(_ a: FavoriteApp) -> Bool {
        let package = a.package.isEmpty ? knownPackage(link: a.link) : a.package
        return !a.name.isEmpty && a.name != package.map(TVApp.displayName(forPackage:))
    }

    // MARK: - what is stored

    /// One record that can't be read doesn't take the others with it.
    private struct Record: Decodable {
        let app: FavoriteApp?
        init(from d: Decoder) throws { app = try? FavoriteApp(from: d) }
    }

    /// The stored tiles, and whether something in them was unreadable or repeated. nil: not a list at all.
    internal static func read(_ data: Data) -> (apps: [FavoriteApp], whole: Bool)? {
        guard let all = try? JSONDecoder().decode([Record].self, from: data) else { return nil }
        let good = all.compactMap(\.app), once = unique(good)
        return (once, once.count == all.count)
    }

    private static let prefix = "favApps.", copyPrefix = "favAppsBefore110."

    /// The tiles exactly as they were before the first change that loses something of them; never overwritten.
    internal static func keepCopy(tv: String, in store: UserDefaults) {
        guard let data = store.data(forKey: prefix + tv), read(data)?.whole != true,
              store.object(forKey: copyPrefix + tv) == nil else { return }
        store.set(data, forKey: copyPrefix + tv)
    }

    /// At start: repeats of an older FlingPort go from every TV's tiles, a copy is kept (`putBack`). The second time
    /// there is nothing to do. What can't be read stays as it is.
    static func migrate(_ store: UserDefaults = .standard) {
        for key in store.dictionaryRepresentation().keys where key.hasPrefix(prefix) {
            let tv = String(key.dropFirst(prefix.count))
            guard let data = store.data(forKey: key), let now = read(data), !now.whole else { continue }
            keepCopy(tv: tv, in: store)
            save(now.apps, tv: tv, to: store)
        }
    }

    /// The stored tiles as they were before `migrate`. False without a copy.
    @discardableResult
    static func putBack(tv: String, in store: UserDefaults = .standard) -> Bool {
        guard let data = store.data(forKey: copyPrefix + tv) else { return false }
        store.set(data, forKey: prefix + tv)
        return true
    }
}
