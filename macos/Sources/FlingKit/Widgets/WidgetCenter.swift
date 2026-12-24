// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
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

    /// Catalog names of the mini apps the app draws itself (CardGroup.drawn): they never load a page.
    public var native: Set<String> = []
    private func isNative(_ w: InstalledWidget) -> Bool { native.contains(BundledWidget.catalogName(w.module)) }
    /// The providers' news, for the cards drawn by the app.
    public let news = PassthroughSubject<(namespace: String, value: Any), Never>()
    /// A card drawn by the app asks what a page would ask, and gets the same answers and refusals.
    public func ask(_ namespace: String, _ method: String, _ args: [String: Any] = [:]) async throws -> Any {
        guard let p = providers[namespace] else { throw WidgetError(WidgetBridge.Refusal.notSetUp) }
        return WidgetScrub.value(try await p.widgetCall(method, args))
    }
    /// The menu of a card, for a right click on its page.
    public var cardMenu: ((InstalledWidget) -> NSMenu?)?

    private let library: WidgetLibrary
    private var runners: [String: WidgetRunner] = [:]
    private var quickCards: [String: QuickCard] = [:]
    private var providers: [String: WidgetProvider] = [:]
    private var active: [String: Bool] = [:]
    private var blockedSinks: [String: AnyCancellable] = [:]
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
        let clean = WidgetScrub.value(value)
        news.send((namespace, clean))
        for r in shownRunners where WidgetBridge.hears(r.bridge.widget, namespace) {
            if let text = WidgetJSON.text(r.bridge.news(namespace, clean)) { r.emit(namespace, text) }
        }
    }

    private func updateProviders() {
        for (namespace, p) in providers {
            let read = WidgetBridge.readers(namespace)
            let on = visible && shown.contains { w in
                !w.permissions.isDisjoint(with: read) || (isNative(w) && CardGroup.of(w.module)?.providers.contains(namespace) == true)
            }
            if active[namespace] != on {
                active[namespace] = on
                p.widgetsActive(on)
            }
        }
    }

    // MARK: - the panel

    public var shown: [InstalledWidget] { widgets.filter(isShown) }
    /// Those of them with a page of their own.
    public var pages: [InstalledWidget] { shown.filter { !isNative($0) } }
    /// One for each card on the panel (CardGroup).
    public var cards: [InstalledWidget] { CardGroup.cards(widgets, shown: shown) }
    public func members(_ card: InstalledWidget) -> [InstalledWidget] { CardGroup.members(card, in: shown) }
    /// Cards that are on but have nothing to do on the chosen TV: not shown, not running.
    @Published public private(set) var idle: Set<String> = []

    public func setIdle(_ id: String, _ on: Bool) {
        guard idle.contains(id) != on else { return }
        if on { idle.insert(id) } else { idle.remove(id) }
        if let w = widgets.first(where: { $0.id == id }) { showOrDrop(w) }
        updateProviders()
        if visible, !on { stateChanged() }
    }

    /// Own cards that would only repeat what the panel shows (PanelCards.covered): not shown, no page, not offered; they
    /// stay in the list.
    @Published public private(set) var covered: Set<String> = []

    public func setCovered(_ names: Set<String>) {
        guard names != covered else { return }
        let was = covered
        covered = names
        for w in widgets where isCovered(w, by: names) != isCovered(w, by: was) { showOrDrop(w) }
        updateProviders()
        if visible { stateChanged() }
    }
    private func isCovered(_ w: InstalledWidget, by names: Set<String>) -> Bool { names.contains(BundledWidget.catalogName(w.module)) }
    private func isShown(_ w: InstalledWidget) -> Bool { w.enabled && !idle.contains(w.id) && !isCovered(w, by: covered) }
    /// A card that isn't there keeps no page.
    private func showOrDrop(_ w: InstalledWidget) {
        if isShown(w), !isNative(w) { runner(w).setVisible(visible) } else { runners.removeValue(forKey: w.id)?.shutDown() }
        if !isShown(w) { quickCards[w.id] = nil }
    }
    /// It has a page loaded or loading.
    func hasPage(_ id: String) -> Bool { runners[id]?.webView != nil }
    func hasRunner(_ id: String) -> Bool { runners[id] != nil }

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
        // an address it wants shows on its card, whichever view draws that
        blockedSinks[w.id] = r.$blocked.dropFirst().removeDuplicates().receive(on: RunLoop.main).sink { [weak self] _ in self?.objectWillChange.send() }
        r.menu = { [weak self] in self?.cardMenu?(w) }
        runners[w.id] = r
        return r
    }

    /// What "Quick keys" or "Favourites" shows, drawn by the app.
    public func quick(_ w: InstalledWidget) -> QuickCard {
        if let q = quickCards[w.id] { return q }
        let q = QuickCard(bridge: WidgetBridge(widget: w, store: WidgetKV(file: library.storeFile(w.module)), tv: tv))
        q.bridge.active = visible
        if let tv { q.take(tv.widgetState()) }
        quickCards[w.id] = q
        return q
    }

    /// The panel opened or closed (or its widget block was hidden).
    public func setVisible(_ on: Bool) {
        visible = on
        for w in pages { runner(w).setVisible(on) }
        for q in quickCards.values { q.bridge.active = on }
        updateProviders()
    }

    /// The TV, what plays or the look may have changed: the widgets that may know get the difference.
    public func stateChanged() {
        guard visible, let tv else { return }
        let state = tv.widgetState()
        for q in quickCards.values { q.take(state) }
        guard let look = WidgetJSON.text(state.look.object) else { return }
        for r in shownRunners {
            r.send(look: look)
            if r.bridge.has(.state), let text = WidgetJSON.text(r.bridge.page(state)) { r.send(state: text) }
        }
    }

    // MARK: - settings

    private func changed(_ id: String, reload: Bool) {
        widgets = library.widgets
        if let w = widgets.first(where: { $0.id == id }), isShown(w), !isNative(w) {
            let r = runner(w)
            r.bridge.update(w)
            if reload { r.reload() }
            r.setVisible(visible)
        } else {
            runners.removeValue(forKey: id)?.shutDown()
        }
        if let w = widgets.first(where: { $0.id == id }), isShown(w) { quickCards[id]?.update(w) } else { quickCards[id] = nil }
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

    /// The first mini apps, for somebody who has never had a list of them (WidgetLibrary.startSet); `asked`: "Restore the set" was pressed.
    @discardableResult
    public func startSet(asked: Bool = false, _ read: () throws -> [(package: WidgetPackage, start: BundledWidget?)]) -> Bool {
        guard asked || library.isNew, let items = try? read(), (try? asked ? library.restoreSet(items) : library.startSet(items)) == true else { return false }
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

    /// Up to 1.0.0 the Fling Agent card dimmed the picture too: whoever has that card gets "Dimming" beside it, once,
    /// before the card is replaced by today's (the PC's _split_dim). `p`: the dimming card that comes with FlingPort.
    @discardableResult
    public func splitDim(_ p: WidgetPackage) -> Bool {
        let agent = AgentWidgetProvider.module, dim = AgentWidgetProvider.dimModule
        guard p.module.name == dim, let old = widgets.first(where: { $0.module == agent }), old.permissions.contains(.agent),
              !widgets.contains(where: { $0.module == dim }),
              let js = try? String(contentsOf: library.files(agent).appendingPathComponent(agent + ".js"), encoding: .utf8),
              js.contains("flingport.agent.dim") else { return false }
        return save(dim, reload: false) { try library.add(p, after: old.id, enabled: old.enabled) }
    }

    public func setEnabled(_ id: String, _ on: Bool) { save(id, reload: false) { try library.setEnabled(id, on) } }
    public func move(_ id: String, by step: Int) { save(id, reload: false) { try library.move(id, by: step) } }
    /// The card changes places with another one; all of its mini apps go with it.
    public func swapCards(_ id: String, _ other: String) {
        save(id, reload: false) { try library.setOrder(CardGroup.swapped(widgets, id, other)) }
    }
    public func remove(_ id: String) { save(id, reload: false) { try library.remove(id) } }
    public func setHeight(_ id: String, _ h: Int) { save(id, reload: true) { try library.setHeight(id, h) } }
    public func setHosts(_ id: String, _ hosts: [String]) { save(id, reload: true) { try library.setHosts(id, hosts) } }

    public func allow(_ host: String, for id: String) {
        guard let w = widgets.first(where: { $0.id == id }) else { return }
        setHosts(id, w.hosts + [host])
    }

    /// What the running page was refused, for the settings.
    public func blockedHosts(_ id: String) -> [String] { runners[id]?.blocked ?? quickCards[id]?.blocked ?? [] }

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
