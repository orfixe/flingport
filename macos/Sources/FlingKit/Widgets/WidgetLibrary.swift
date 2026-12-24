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
    /// It came by itself (WidgetCenter.splitDim), not picked by the person.
    public fileprivate(set) var auto = false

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

    /// The list couldn't be read, now or once before: it is no first start, and what there was lies beside it.
    public private(set) var damaged = false
    /// Records of a newer FlingPort: kept, and written back.
    private var unread: [[String: Any]] = []
    /// The file is there and gives nothing: it is moved aside before anything is written in its place.
    private var locked = false
    /// The list was emptied by hand: a record older versions skip. An empty one without it is from a version before 1.1.0 (released100).
    private static let emptied: [String: Any] = ["v": 0, "emptied": true]
    private var byHand = false

    private func aside(copy: Bool = false) throws {
        let to = root.appendingPathComponent("index-damaged-\(UUID().uuidString).json")
        if copy { try FileManager.default.copyItem(at: index, to: to) } else { try FileManager.default.moveItem(at: index, to: to) }
    }

    // MARK: - index.json: [{"v":1,"module":…,"config":{…},"height":0,"hosts":[],"permissions":[],"enabled":true}]

    /// When 1.0.0 was made (the PC's RELEASED_100). It gave a first set and left no mark on a list emptied by hand, so an
    /// empty one saved since is taken for the person's choice; an older one had no first set to give.
    static let released100 = Date(timeIntervalSince1970: 1_798_065_312)

    private func load() {
        damaged = ((try? FileManager.default.contentsOfDirectory(atPath: root.path)) ?? []).contains { $0.hasPrefix("index-damaged-") }
        guard let data = try? Data(contentsOf: index) else {
            locked = (try? FileManager.default.attributesOfItem(atPath: index.path)) != nil
            damaged = damaged || locked
            return
        }
        guard let all = (try? SafeJSON.object(with: data)) as? [Any] else {
            // kept for a look, not overwritten by the next change
            damaged = true
            do { try aside() } catch { locked = true }
            return
        }
        let records = all.compactMap { $0 as? [String: Any] }
        if records.count != all.count {                          // one bad piece doesn't take the others with it
            damaged = true
            do { try aside(copy: true) } catch { locked = true }
        }
        for r in records {
            if let w = Self.widget(r) {
                if !widgets.contains(where: { $0.id == w.id }) { widgets.append(w) }
            } else if r["emptied"] as? Bool == true { byHand = true } else { unread.append(r) }
        }
        if all.isEmpty, let saved = (try? FileManager.default.attributesOfItem(atPath: index.path))?[.modificationDate] as? Date,
           saved >= Self.released100 { byHand = true }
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
                               enabled: r["enabled"] as? Bool ?? false, auto: r["auto"] as? Bool ?? false)
    }

    static func record(_ w: InstalledWidget) -> [String: Any] {
        ["v": 1, "module": w.module, "version": w.version, "server": w.needsServer,
         "config": WidgetJSON.object(w.config) ?? [:], "height": w.height, "hosts": w.hosts,
         "permissions": w.permissions.map(\.rawValue).sorted(), "enabled": w.enabled].merging(w.auto ? ["auto": true] : [:]) { a, _ in a }
    }

    /// The config can hold a service's key: only this user may read the file.
    private func save(_ next: [InstalledWidget]) throws {
        do {
            try makeFolder(root)
            if locked { try aside(); locked = false }
            let mine = Set(next.map { WidgetModule.key($0.module) })
            let kept = unread.filter { r in (r["module"] as? String).map { !mine.contains(WidgetModule.key($0)) } ?? true }
            let records = next.map(Self.record) + kept + (next.isEmpty ? [Self.emptied] : [])
            let data = try JSONSerialization.data(withJSONObject: records, options: [.prettyPrinted, .sortedKeys])
            try data.write(to: index, options: .atomic)
            try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: index.path)
            unread = kept
            byHand = next.isEmpty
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
                                enabled: kept?.enabled ?? true, auto: kept?.auto ?? false)
        var next = widgets
        if let i = next.firstIndex(where: { $0.id == name }) { next[i] = w } else { next.append(w) }
        try save(next)
    }

    /// A module that comes by itself, right after another one.
    func add(_ p: WidgetPackage, after id: String, enabled: Bool) throws {
        try put(p)
        var next = widgets
        let w = InstalledWidget(module: p.module.name, version: p.module.version, permissions: Set(p.module.permissions),
                                needsServer: p.module.needsServer, hosts: [], config: "{}", height: 0, enabled: enabled, auto: true)
        next.insert(w, at: next.firstIndex { $0.id == id }.map { $0 + 1 } ?? next.count)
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

    /// No list of mini apps yet, or an empty one from a version before 1.0.0, which had no first set to give. One
    /// emptied by hand stays empty, and one that couldn't be read is no first start.
    var isNew: Bool { widgets.isEmpty && unread.isEmpty && !byHand && !damaged }

    /// The first cards, all or none, as on the PC (fling_widgets.start_set): the list is written once every
    /// module is there, so a start that was cut short does it again.
    func startSet(_ items: [(package: WidgetPackage, start: BundledWidget?)]) throws -> Bool {
        guard isNew, !items.isEmpty else { return false }
        for i in items { try put(i.package) }
        try save(items.map(Self.first))
        return true
    }

    /// The person asks for the first set again, as on the PC (fling_widgets.restore_start): what is missing of it is
    /// added, what is off is on, in front of what there is; the settings of a card that is still here stay.
    func restoreSet(_ items: [(package: WidgetPackage, start: BundledWidget?)]) throws -> Bool {
        guard !items.isEmpty else { return false }
        let set = items.map { i -> InstalledWidget in
            guard var had = widgets.first(where: { $0.id == WidgetModule.key(i.package.module.name) || $0.module == i.package.module.name }) else { return Self.first(i.package, i.start) }
            had.enabled = true
            return had
        }
        for i in items where !widgets.contains(where: { $0.module == i.package.module.name }) { try put(i.package) }
        let ids = Set(set.map(\.id))
        try save(set + widgets.filter { !ids.contains($0.id) })
        return true
    }

    private static func first(_ p: WidgetPackage, _ start: BundledWidget?) -> InstalledWidget {
        InstalledWidget(module: p.module.name, version: p.module.version, permissions: Set(p.module.permissions),
                        needsServer: p.module.needsServer, hosts: [], config: start?.config ?? "{}",
                        height: InstalledWidget.cleanHeight(start?.height ?? 0), enabled: true)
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

    /// The same mini apps in another order; anything else is refused.
    public func setOrder(_ ids: [String]) throws {
        guard ids.sorted() == widgets.map(\.id).sorted(), ids != widgets.map(\.id) else { return }
        try save(ids.compactMap { id in widgets.first { $0.id == id } })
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
