// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// An installed module with what the person approved and chose for it.
public struct InstalledWidget: Equatable, Identifiable, Sendable {
    public let module: String
    public let version: String
    /// Approved at install; a call outside these is refused whatever the files say.
    public let permissions: Set<WidgetPermission>
    /// The module has a node_helper.js, which FlingPort doesn't run.
    public let needsServer: Bool
    /// Approved one by one; none at first.
    public fileprivate(set) var hosts: [String]
    /// The module's `config`, a JSON object as text.
    public fileprivate(set) var config: String
    /// 0 fits the content, else 40…400.
    public fileprivate(set) var height: Int
    public fileprivate(set) var enabled: Bool

    public static let heights = 40...400

    public var id: String { module }
    var key: String { WidgetModule.key(module) }

    static func cleanHeight(_ h: Int) -> Int { h <= 0 ? 0 : min(heights.upperBound, max(heights.lowerBound, h)) }

    static func cleanHosts(_ list: [String]) -> [String] {
        var out: [String] = []
        for h in list.compactMap(WidgetHostName.checked) where !out.contains(h) { out.append(h) }
        return Array(out.prefix(WidgetModule.maxHosts))
    }
}

/// The installed modules on disk: `index.json` (a record per module, in the panel's order) and a
/// folder per module, named by its key: `files/` is what the web view sees, `store.json` its
/// `flingport.store`. Standard place: ~/Library/Application Support/Fling Port/widgets.
public final class WidgetLibrary {
    public let root: URL
    public private(set) var widgets: [InstalledWidget] = []
    public static let maxConfig = 64 * 1024

    public static var standardRoot: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/Fling Port/widgets")
    }

    public init(root: URL) {
        self.root = root
        load()
    }

    private var index: URL { root.appendingPathComponent("index.json") }
    private func folder(_ module: String) -> URL { root.appendingPathComponent(WidgetModule.key(module)) }
    public func files(_ module: String) -> URL { folder(module).appendingPathComponent("files") }
    public func storeFile(_ module: String) -> URL { folder(module).appendingPathComponent("store.json") }

    // MARK: - index.json: [{"v":1,"module":…,"config":{…},"height":0,"hosts":[],"permissions":[],"enabled":true}]

    private func load() {
        guard let data = try? Data(contentsOf: index) else { return }
        guard let records = (try? SafeJSON.object(with: data)) as? [[String: Any]] else {
            // kept for a look, not overwritten by the next change
            try? FileManager.default.moveItem(at: index, to: root.appendingPathComponent("index-damaged-\(UUID().uuidString).json"))
            return
        }
        for r in records {
            guard let w = Self.widget(r), !widgets.contains(where: { $0.id == w.id }) else { continue }
            widgets.append(w)
        }
    }

    static func widget(_ r: [String: Any]) -> InstalledWidget? {
        guard r["v"] as? Int == 1, let module = r["module"] as? String, WidgetModule.nameOK(module) else { return nil }
        let names = r["permissions"] as? [String] ?? []
        let config = (r["config"] as? [String: Any]).flatMap { WidgetJSON.text($0) } ?? "{}"
        return InstalledWidget(module: module, version: WidgetModule.cleanName(r["version"] as? String ?? ""),
                               permissions: Set(names.compactMap(WidgetPermission.init(rawValue:))),
                               needsServer: r["server"] as? Bool ?? false,
                               hosts: InstalledWidget.cleanHosts(r["hosts"] as? [String] ?? []), config: config,
                               height: InstalledWidget.cleanHeight(r["height"] as? Int ?? 0),
                               enabled: r["enabled"] as? Bool ?? false)
    }

    static func record(_ w: InstalledWidget) -> [String: Any] {
        ["v": 1, "module": w.module, "version": w.version, "server": w.needsServer,
         "config": WidgetJSON.object(w.config) ?? [:], "height": w.height, "hosts": w.hosts,
         "permissions": w.permissions.map(\.rawValue).sorted(), "enabled": w.enabled]
    }

    /// The config can hold a service's key: only this user may read the file.
    private func save(_ next: [InstalledWidget]) throws {
        do {
            try makeFolder(root)
            let data = try JSONSerialization.data(withJSONObject: next.map(Self.record), options: [.prettyPrinted, .sortedKeys])
            try data.write(to: index, options: .atomic)
            try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: index.path)
        } catch { throw WidgetError(WidgetText.cantSave, error.localizedDescription) }
        widgets = next
    }

    private func makeFolder(_ url: URL) throws {
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
    }

    /// Call only after the person approved the package's permissions; `hosts` are the ones they
    /// ticked. The same module again replaces the files and the approval; its place, config,
    /// height and `flingport.store` stay. `start`: what a module new here begins with (a bundled one).
    /// `upgrade`: newer files of a module already here, put in without asking (FlingPort's own, at start):
    /// what was approved stays as it was: no new permission, the same hosts, on or off as before.
    public func install(_ p: WidgetPackage, hosts: [String], start: BundledWidget? = nil, upgrade: Bool = false) throws {
        let name = p.module.name
        try put(p)
        let old = widgets.first { $0.id == name }
        let kept = upgrade ? old : nil
        let w = InstalledWidget(module: name, version: p.module.version,
                                permissions: Set(p.module.permissions).intersection(kept?.permissions ?? Set(p.module.permissions)),
                                needsServer: p.module.needsServer, hosts: InstalledWidget.cleanHosts(kept?.hosts ?? hosts),
                                config: old?.config ?? start?.config ?? "{}",
                                height: InstalledWidget.cleanHeight(old?.height ?? start?.height ?? 0),
                                enabled: kept?.enabled ?? true)
        var next = widgets
        if let i = next.firstIndex(where: { $0.id == name }) { next[i] = w } else { next.append(w) }
        try save(next)
    }

    /// The module's files in their place.
    private func put(_ p: WidgetPackage) throws {
        let fm = FileManager.default
        let name = p.module.name
        let staging = root.appendingPathComponent(".new-" + UUID().uuidString)
        defer { try? fm.removeItem(at: staging) }
        do {
            try makeFolder(staging)
            for (path, body) in p.files {
                let to = staging.appendingPathComponent(path)
                try makeFolder(to.deletingLastPathComponent())
                try body.write(to: to, options: .withoutOverwriting)
            }
            try makeFolder(folder(name))
            let place = files(name)
            if fm.fileExists(atPath: place.path) { try fm.removeItem(at: place) }
            try fm.moveItem(at: staging, to: place)
        } catch { throw WidgetError(WidgetText.cantSave, error.localizedDescription) }
    }

    /// Nobody has had a list of mini apps here yet. An empty one is a list: a card taken off stays off.
    var isNew: Bool {
        let fm = FileManager.default
        guard widgets.isEmpty, (try? fm.attributesOfItem(atPath: index.path)) == nil else { return false }
        return !((try? fm.contentsOfDirectory(atPath: root.path)) ?? []).contains { $0.hasPrefix("index-damaged-") }
    }

    /// The first cards, all or none, as on the PC (fling_widgets.start_set): the list is written once every
    /// module is there, so a start that was cut short does it again.
    func startSet(_ items: [(package: WidgetPackage, start: BundledWidget?)]) throws -> Bool {
        guard isNew, !items.isEmpty else { return false }
        for i in items { try put(i.package) }
        try save(items.map { p, start in
            InstalledWidget(module: p.module.name, version: p.module.version, permissions: Set(p.module.permissions),
                            needsServer: p.module.needsServer, hosts: [], config: start?.config ?? "{}",
                            height: InstalledWidget.cleanHeight(start?.height ?? 0), enabled: true)
        })
        return true
    }

    private func change(_ id: String, _ edit: (inout InstalledWidget) -> Void) throws {
        guard let i = widgets.firstIndex(where: { $0.id == id }) else { return }
        var next = widgets
        edit(&next[i])
        try save(next)
    }

    public func setEnabled(_ id: String, _ on: Bool) throws { try change(id) { $0.enabled = on } }
    public func setHeight(_ id: String, _ h: Int) throws { try change(id) { $0.height = InstalledWidget.cleanHeight(h) } }
    public func setHosts(_ id: String, _ hosts: [String]) throws { try change(id) { $0.hosts = InstalledWidget.cleanHosts(hosts) } }

    /// A JSON object of at most 64 KiB.
    public static func isConfig(_ text: String) -> Bool {
        text.utf8.count <= maxConfig && WidgetJSON.object(text) != nil
    }

    /// Throws `badConfig` unless `isConfig`.
    public func setConfig(_ id: String, _ text: String) throws {
        guard Self.isConfig(text), let o = WidgetJSON.object(text), let clean = WidgetJSON.text(o) else {
            throw WidgetError(WidgetText.badConfig)
        }
        try change(id) { $0.config = clean }
    }

    public func move(_ id: String, by step: Int) throws {
        guard let i = widgets.firstIndex(where: { $0.id == id }) else { return }
        var next = widgets
        let w = next.remove(at: i)
        next.insert(w, at: max(0, min(next.count, i + step)))
        try save(next)
    }

    /// The module, its files and what it stored.
    public func remove(_ id: String) throws {
        guard widgets.contains(where: { $0.id == id }) else { return }
        try save(widgets.filter { $0.id != id })
        try? FileManager.default.removeItem(at: folder(id))
    }
}

/// JSON text ↔ values, for the config and the bridge.
enum WidgetJSON {
    static func parse(_ text: String) -> Any? {
        try? SafeJSON.object(with: Data(text.utf8), options: [.fragmentsAllowed])
    }

    static func object(_ text: String) -> [String: Any]? { parse(text) as? [String: Any] }

    /// For the settings field.
    static func pretty(_ o: [String: Any]) -> String {
        let options: JSONSerialization.WritingOptions = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        return (try? JSONSerialization.data(withJSONObject: o, options: options)).map { String(decoding: $0, as: UTF8.self) } ?? "{}"
    }

    /// nil for what isn't JSON (a date, NaN…).
    static func text(_ value: Any) -> String? {
        guard JSONSerialization.isValidJSONObject([value]) else { return nil }
        let options: JSONSerialization.WritingOptions = [.fragmentsAllowed, .sortedKeys, .withoutEscapingSlashes]
        return (try? JSONSerialization.data(withJSONObject: value, options: options)).map { String(decoding: $0, as: UTF8.self) }
    }
}

/// `flingport.store` of one widget: JSON values by key, 64 KiB in all, in the widget's own folder.
public final class WidgetKV {
    public static let maxBytes = 64 * 1024
    static let maxKey = 256
    private let file: URL
    private var values: [String: String]

    public init(file: URL) {
        self.file = file
        let data = (try? Data(contentsOf: file)) ?? Data()
        values = (try? JSONDecoder().decode([String: String].self, from: data)) ?? [:]
    }

    /// JSON text, nil when there is nothing under the key.
    public func get(_ key: String) -> String? { values[key] }

    /// False when the value doesn't fit or couldn't be written; the old one stays then. nil deletes.
    public func set(_ key: String, _ json: String?) -> Bool {
        guard !key.isEmpty, key.utf8.count <= Self.maxKey else { return false }
        var next = values
        next[key] = json
        let size = next.reduce(0) { $0 + $1.key.utf8.count + $1.value.utf8.count }
        guard size <= Self.maxBytes else { return false }
        do {
            try JSONEncoder().encode(next).write(to: file, options: .atomic)
        } catch { return false }
        values = next
        return true
    }
}
