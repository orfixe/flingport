// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Combine
import Foundation

/// The widgets of this FlingPort: the installed modules, their running pages and the panel's
/// opening and closing. The app sets `tv` and `runtime` once; with no module added nothing runs.
@MainActor
public final class WidgetCenter: ObservableObject {
    public static let shared = WidgetCenter(library: WidgetLibrary(root: WidgetLibrary.standardRoot))

    @Published public private(set) var widgets: [InstalledWidget] = []
    /// A change that couldn't be saved.
    @Published public var error: WidgetError?

    /// FlingPort's shared page: index.html, runtime/, vendor/.
    public var runtime: URL?
    public var tv: WidgetTV?

    private let library: WidgetLibrary
    private var runners: [String: WidgetRunner] = [:]
    private var providers: [String: WidgetProvider] = [:]
    private var active: [String: Bool] = [:]
    private var visible = false
    var shippedUnderOldName = BundledWidget.shippedUnderOldName         // tests have their own

    public init(library: WidgetLibrary) {
        self.library = library
        widgets = library.widgets
    }

    // MARK: - providers

    /// "climate" → the object that answers climate.get / climate.set / climate.setup.
    /// Port: where an installed module's files are (WidgetBridge.ownWiFiModule compares them).
    public func installedFiles(_ module: String) -> URL { library.files(module) }

    public func register(_ p: WidgetProvider, for namespace: String) {
        providers[namespace] = p
        p.widgetEvent = { [weak self] value in self?.event(namespace, value) }
        active[namespace] = nil
        updateProviders()
    }

    private func event(_ namespace: String, _ value: Any) {
        guard let read = WidgetPermission(rawValue: namespace) else { return }
        let clean = WidgetScrub.value(value)
        for r in shownRunners where r.bridge.has(read) && WidgetBridge.owns(r.bridge.widget, read) {
            if let text = WidgetJSON.text(r.bridge.allowed(clean)) { r.emit(namespace, text) }
        }
    }

    private func updateProviders() {
        for (namespace, p) in providers {
            guard let read = WidgetPermission(rawValue: namespace) else { continue }
            let on = visible && shown.contains { $0.permissions.contains(read) }
            if active[namespace] != on {
                active[namespace] = on
                p.widgetsActive(on)
            }
        }
    }

    // MARK: - the panel

    public var shown: [InstalledWidget] { widgets.filter { $0.enabled && !idle.contains($0.id) } }
    /// Cards that are on but have nothing to do on the chosen TV: not shown, not running.
    @Published public private(set) var idle: Set<String> = []

    public func setIdle(_ id: String, _ on: Bool) {
        guard idle.contains(id) != on else { return }
        if on { idle.insert(id) } else { idle.remove(id) }
        if let w = widgets.first(where: { $0.id == id }), w.enabled { runner(w).setVisible(visible && !on) }
        updateProviders()
        if visible, !on { stateChanged() }
    }

    private var shownRunners: [WidgetRunner] { shown.compactMap { runners[$0.id] } }

    /// The page of an enabled widget; made on first use, started while the panel is open.
    public func runner(_ w: InstalledWidget) -> WidgetRunner {
        if let r = runners[w.id] { return r }
        let bridge = WidgetBridge(widget: w, store: WidgetKV(file: library.storeFile(w.module)), tv: tv,
                                  provider: { [weak self] name in self?.providers[name] })
        let files = library.files(w.module)
        let r = WidgetRunner(bridge: bridge) { [weak self] in
            guard let runtime = self?.runtime else { throw WidgetError(WidgetRunner.Stop.noRuntime) }
            return try WidgetFiles(module: w.module, files: files, runtime: runtime)
        }
        runners[w.id] = r
        return r
    }

    /// The panel opened or closed (or its widget block was hidden).
    public func setVisible(_ on: Bool) {
        visible = on
        for w in shown { runner(w).setVisible(on) }
        updateProviders()
    }

    /// The TV, what plays or the look may have changed: the widgets that may know get the difference.
    public func stateChanged() {
        guard visible, let tv else { return }
        let state = tv.widgetState()
        guard let text = WidgetJSON.text(state.object), let look = WidgetJSON.text(state.look.object) else { return }
        for r in shownRunners {
            r.send(look: look)
            r.send(state: text)
        }
    }

    // MARK: - settings

    private func changed(_ id: String, reload: Bool) {
        widgets = library.widgets
        if let w = widgets.first(where: { $0.id == id }), w.enabled {
            let r = runner(w)
            r.bridge.update(w)
            if reload { r.reload() }
            r.setVisible(visible && !idle.contains(id))
        } else {
            runners.removeValue(forKey: id)?.shutDown()
        }
        updateProviders()
    }

    @discardableResult
    private func save(_ id: String, reload: Bool, _ body: () throws -> Void) -> Bool {
        do {
            try body()
            error = nil
        } catch {
            self.error = error as? WidgetError ?? WidgetError(WidgetText.cantSave, error.localizedDescription)
            return false
        }
        changed(id, reload: reload)
        return true
    }

    /// After the person approved the module's permissions; `hosts`: the ones they ticked.
    @discardableResult
    public func install(_ p: WidgetPackage, hosts: [String], start: BundledWidget? = nil) -> Bool {
        runners.removeValue(forKey: p.module.name)?.shutDown()
        let ok = save(p.module.name, reload: false) { try library.install(p, hosts: hosts, start: start) }
        if !ok { changed(p.module.name, reload: false) }         // the one from before runs again
        return ok
    }

    /// The first mini apps, for somebody who has never had a list of them (WidgetLibrary.startSet).
    @discardableResult
    public func startSet(_ read: () throws -> [(package: WidgetPackage, start: BundledWidget?)]) -> Bool {
        guard library.isNew, let items = try? read(), (try? library.startSet(items)) == true else { return false }
        widgets = library.widgets
        updateProviders()
        return true
    }

    /// FlingPort's own module in a newer version than the one added before (isUpdate): its files are replaced; its
    /// settings, place, approved hosts and permissions stay, and it gets no new permission. False: left as it was.
    @discardableResult
    public func upgrade(_ p: WidgetPackage) -> Bool {
        let name = p.module.name
        guard let old = widgets.first(where: { $0.id == name }), isUpdate(p, of: old) else { return false }
        runners.removeValue(forKey: name)?.shutDown()
        let ok = save(name, reload: false) { try library.install(p, hosts: old.hosts, upgrade: true) }
        if !ok { changed(name, reload: false) }
        return ok
    }

    /// A higher version. Under a name from 0.13.4 only in place of files nobody changed, as on the PC.
    private func isUpdate(_ p: WidgetPackage, of old: InstalledWidget) -> Bool {
        guard BundledWidget.isNewer(p.module.version, than: old.version) else { return false }
        guard BundledWidget.catalogName(old.module) != old.module, old.version == BundledWidget.oldNameVersion else { return true }
        return (try? WidgetPackage.read(folder: library.files(old.module))).map { shippedUnderOldName.contains($0.digest) } ?? false
    }

    public func setEnabled(_ id: String, _ on: Bool) { save(id, reload: false) { try library.setEnabled(id, on) } }
    public func move(_ id: String, by step: Int) { save(id, reload: false) { try library.move(id, by: step) } }
    public func remove(_ id: String) { save(id, reload: false) { try library.remove(id) } }
    public func setHeight(_ id: String, _ h: Int) { save(id, reload: true) { try library.setHeight(id, h) } }
    public func setHosts(_ id: String, _ hosts: [String]) { save(id, reload: true) { try library.setHosts(id, hosts) } }

    public func allow(_ host: String, for id: String) {
        guard let w = widgets.first(where: { $0.id == id }) else { return }
        setHosts(id, w.hosts + [host])
    }

    /// What the running page was refused, for the settings.
    public func blockedHosts(_ id: String) -> [String] { runners[id]?.blocked ?? [] }

    /// Throws `badConfig` for the settings field to show.
    public func setConfig(_ id: String, _ text: String) throws {
        try library.setConfig(id, text)
        changed(id, reload: true)
    }

    /// What the settings field starts with: the saved config, or the module's own defaults.
    public func configText(_ w: InstalledWidget) async -> String {
        if let o = WidgetJSON.object(w.config), !o.isEmpty { return WidgetJSON.pretty(o) }
        return await WidgetDefaults.read(module: w.module, files: library.files(w.module)) ?? "{\n}"
    }
}
