// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import SwiftUI
import UniformTypeIdentifiers
import FlingKit

/// Port: widgets — MagicMirror² modules as cards on the panel (FlingKit/Widgets). This file is
/// their SwiftUI side: the cards, Settings → Mini apps and what connects them to the app.
@MainActor
enum WidgetGlue {
    private static var sinks = Set<AnyCancellable>()
    private static var observers: [NSObjectProtocol] = []
    private static let climate = ClimateWidgetProvider(hub: Climate.hub, openSetup: { ClimateWindow.show() })

    /// Fling.app/Contents/Resources/widgets: the runtime page and modules/ with the samples.
    static var resources: URL? {
        guard let u = Bundle.main.resourceURL?.appendingPathComponent("widgets"),
              FileManager.default.fileExists(atPath: u.appendingPathComponent("index.html").path) else { return nil }
        return u
    }

    static var samples: [URL] {
        guard let dir = resources?.appendingPathComponent("modules") else { return [] }
        let found = try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
        return (found ?? []).filter { $0.hasDirectoryPath }.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    /// The mini apps a new list begins with (BundledWidget.startSet).
    static func firstSet() throws -> [(package: WidgetPackage, start: BundledWidget?)] {
        try BundledWidget.startSet().map { name in
            guard let dir = resources?.appendingPathComponent("modules/" + name) else { throw WidgetError(WidgetRunner.Stop.noRuntime) }
            return (try WidgetPackage.read(folder: dir), bundled[name])
        }
    }

    /// "Restore the set" of a window left empty: the first mini apps and the browser's card.
    static func restoreSet() {
        if !WidgetCenter.shared.startSet(asked: true, { try firstSet() }) { PortServices.shared.openSettings(page: .widgets) }
        WidgetColumn.shared.browserOff = false
    }

    /// "Included with FlingPort": what can be added, one entry a card.
    static func offered() -> [String] {
        let center = WidgetCenter.shared
        return CardGroup.offered(BundledWidget.offered(samples.map(\.lastPathComponent), installed: center.widgets.map(\.id), catalog: bundled, covered: center.covered),
                                 installed: center.widgets.map(\.module))
    }

    /// The other mini apps of the card `name` is for, when the app draws it.
    static func also(_ name: String) -> [WidgetPackage] {
        guard let g = CardGroup.of(name), g.native.contains(name) else { return [] }
        return samples.filter { $0.lastPathComponent != name && g.native.contains($0.lastPathComponent) }.compactMap { try? WidgetPackage.read(folder: $0) }
    }

    /// Titles, first settings and hosts of the modules in `samples`.
    static var bundled: [String: BundledWidget] {
        let lang = Lang.current
        if let read, read.lang == lang { return read.all }
        let file = resources?.appendingPathComponent("runtime/words/\(lang).json")
        let words = file.flatMap { try? Data(contentsOf: $0) }.flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:]
        var out: [String: BundledWidget] = [:]
        for name in ["catalog.json", "own.json", "own-mac.json"] {
            let file = resources?.appendingPathComponent("modules/" + name)
            let data = file.flatMap { try? Data(contentsOf: $0) }
            out.merge(BundledWidget.read(catalog: data, language: lang, words: words)) { a, _ in a }
        }
        out.merge(BundledWidget.retired(language: lang, words: words)) { a, _ in a }      // the catalog's word first
        read = (lang, out)
        return out
    }
    /// The catalogs as read last, for one language: card titles ask at every redraw.
    private static var read: (lang: String, all: [String: BundledWidget])?

    static let notNeeded = bundled.mapValues(\.notNeeded)
    static let wifiModule = "MMM-FlingportWiFi"

    /// The same files with the same bytes (the installed copy of a bundled module, untouched).
    static func sameFiles(_ a: URL, _ b: URL) -> Bool {
        func list(_ root: URL) -> [String: URL] {
            var out: [String: URL] = [:]
            let base = root.standardizedFileURL.path
            let e = FileManager.default.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey])
            while let u = e?.nextObject() as? URL {
                guard (try? u.resourceValues(forKeys: [.isRegularFileKey]))?.isRegularFile == true else { continue }
                let rel = String(u.standardizedFileURL.path.dropFirst(base.count + 1))
                if !rel.split(separator: "/").contains(where: { $0.hasPrefix(".") }) { out[rel] = u }
            }
            return out
        }
        let x = list(a), y = list(b)
        guard !x.isEmpty, Set(x.keys) == Set(y.keys) else { return false }
        return x.allSatisfy { rel, u in
            guard let other = y[rel], let d1 = try? Data(contentsOf: u), let d2 = try? Data(contentsOf: other) else { return false }
            return d1 == d2
        }
    }

    /// The panel's own "Now on TV" card says when it is there: the mini app of that name isn't shown beside it.
    static var ownNow = false { didSet { if ownNow != oldValue { changed() } } }
    private static var refit: () -> Void = {}
    private static var gate = FitGate()
    /// Somebody can see the cards or what follows from them: the open panel, or a window of the app (the remote kept on
    /// the desktop, Settings → Mini apps).
    private static var cardsSeen: Bool {
        PortServices.shared.isPanelShown() || NSApp.windows.contains { $0.isVisible && $0.styleMask.contains(.titled) }
    }
    /// Something the fit depends on changed: worked out now only while the cards are seen (FitGate).
    private static func changed() { if gate.changed(seen: cardsSeen) { refit() } }
    /// The panel is about to open (FlingPanel.show), before it is on screen.
    static func beforeShow() { if gate.opening() { refit() } }
    private(set) static var extras: RemoteExtrasController?
    private(set) static weak var state: AppState?

    /// The cards drawn by the app, and every card's menu (also for the preview harness).
    static func ownCards(_ s: AppState) {
        state = s
        extras = RemoteExtrasController.of(s)
        let center = WidgetCenter.shared
        center.native = CardGroup.drawn
        center.cardMenu = { w in
            CardMenu.nsMenu(CardMenu.items(center.cards.first { center.members($0).contains { $0.id == w.id } } ?? w))
        }
    }

    static func install(state: AppState) {
        let center = WidgetCenter.shared
        ownCards(state)
        center.runtime = resources
        center.tv = AppStateWidgetTV(state: state, look: { look() },
                                     cast: { await PortServices.shared.castLink($0, start: MediaFiles.urlStart($0)) })
        center.register(climate, for: "climate")
        // port: Wi-Fi for guests, for FlingPort's own bundled module only (WiFiGuest.swift)
        let wifi = WiFiGuestProvider(keep: KeychainWiFiGuestKeep())      // read once, then kept in the Keychain
        // macOS's password window is another program's: the panel waits for the answer under it
        wifi.asking = { on in Task { @MainActor in PortServices.shared.holdPanel(on) } }
        center.register(wifi, for: "wifi")
        WidgetBridge.ownWiFiModule = { w in
            guard w.module == wifiModule, let mine = resources?.appendingPathComponent("modules/" + wifiModule) else { return false }
            return sameFiles(center.installedFiles(w.module), mine)
        }
        let extras = RemoteExtrasController.of(state), adb = ADBGlue.shared
        state.adbTo = { adb.connectedClient?.ip }
        center.register(SleepWidgetProvider(extras), for: "sleep")
        installTools(center, state)
        refreshOwnWiFi(center)
        upgradeOwn(center)
        // as on the PC (fling_widgets.START_SET), once: for somebody who has had no first set
        center.startSet { try firstSet() }
        center.$widgets.dropFirst().receive(on: RunLoop.main)        // dropFirst: only a change made while running
            .sink { ws in
                PanelWidgetStore.shared.keepOnly(Set(ws.map(\.id) + [BrowserCardID.id]))
                PanelWidgetStore.shared.lead(ws)
            }.store(in: &sinks)
        PanelWidgetStore.shared.lead(center.widgets)
        observe(NotificationCenter.default, Climate.didChange) { climate.changed() }
        // the panel opens and closes: pages start, pause and are freed
        for name in [NSPopover.didShowNotification, NSPopover.didCloseNotification] {
            observe(NotificationCenter.default, name) { updateVisible() }
        }
        PanelLayoutStore.shared.$layout.receive(on: RunLoop.main).sink { _ in updateVisible() }.store(in: &sinks)
        // the TV, the title, the volume
        state.objectWillChange.debounce(for: .milliseconds(200), scheduler: RunLoop.main)
            .sink { _ in WidgetCenter.shared.stateChanged() }.store(in: &sinks)
        // the cards with nothing to do on this TV, and those that repeat the panel: the TV, its links, ADB, the timer,
        // the panel's layout or the cards themselves changed
        func now() -> PanelNow { state.panelNow(layout: PanelLayoutStore.shared.layout, ownNow: ownNow, apps: Set(extras.favorites.map(\.package))) }
        WidgetBridge.panel = now
        func fit() {
            let panel = now()
            center.setCovered(PanelCards.covered(panel))
            for w in center.widgets where ![ToolsWidgetProvider.module, AgentWidgetProvider.module, AgentWidgetProvider.dimModule].contains(w.module) {
                center.setIdle(w.id, !state.fits(w, sleeping: extras.sleepDeadline != nil || extras.sleepFired) || PanelCards.repeats(w, panel, can: state.widgetCan))
            }
        }
        fit()                                                        // before the first page is made
        refit = fit
        // a window of the app comes forward with the panel closed (Settings, the remote on the desktop)
        observe(NotificationCenter.default, NSWindow.didBecomeKeyNotification) { beforeShow() }
        Publishers.MergeMany(state.objectWillChange.map { _ in }.eraseToAnyPublisher(), adb.objectWillChange.map { _ in }.eraseToAnyPublisher(),
                             extras.objectWillChange.map { _ in }.eraseToAnyPublisher(), center.$widgets.map { _ in }.eraseToAnyPublisher(),
                             PanelLayoutStore.shared.objectWillChange.map { _ in }.eraseToAnyPublisher())
            .debounce(for: .milliseconds(200), scheduler: RunLoop.main)
            .sink { _ in changed(); center.stateChanged() }.store(in: &sinks)
        // Settings → Animations and the system's Reduce motion (Motion watches both)
        Motion.shared.objectWillChange.receive(on: RunLoop.main)
            .sink { _ in WidgetCenter.shared.stateChanged() }.store(in: &sinks)
        // light / dark, the accent colour, Increase contrast
        NSApp.publisher(for: \.effectiveAppearance).receive(on: RunLoop.main)
            .sink { _ in WidgetCenter.shared.stateChanged() }.store(in: &sinks)
        observe(NotificationCenter.default, NSColor.systemColorsDidChangeNotification) { WidgetCenter.shared.stateChanged() }
        observe(NotificationCenter.default, Look.changed) { WidgetCenter.shared.stateChanged() }      // Settings → Appearance
        observe(NSWorkspace.shared.notificationCenter, NSWorkspace.accessibilityDisplayOptionsDidChangeNotification) {
            WidgetCenter.shared.stateChanged()
        }
    }

    /// The "TV tools" card: what the ADB block, "TV details…" and the remote already do.
    private static func installTools(_ center: WidgetCenter, _ state: AppState) {
        let adb = ADBGlue.shared
        func own(_ w: InstalledWidget, _ module: String) -> Bool {
            guard w.module == module, let mine = resources?.appendingPathComponent("modules/" + module) else { return false }
            return sameFiles(center.installedFiles(module), mine)
        }
        WidgetBridge.ownToolsModule = { own($0, ToolsWidgetProvider.module) }
        WidgetBridge.ownAgentModule = { own($0, AgentWidgetProvider.module) }
        WidgetBridge.ownDimModule = { own($0, AgentWidgetProvider.dimModule) }
        let changes = Publishers.Merge(state.objectWillChange.map { _ in }, adb.objectWillChange.map { _ in })
            .debounce(for: .milliseconds(200), scheduler: RunLoop.main).eraseToAnyPublisher()
        let tools = ToolsWidgetProvider(changes: changes, offer: { TVToolOffer(state: state, adb: adb.connectedClient?.ip) }) { tool in
            switch tool {
            case .screenshot:
                guard let url = await ADBGlue.takeScreenshot() else { return false }
                NSWorkspace.shared.open(url)
                return true
            case .input:
                return await state.pressTVKey(TVKey.input, confirmed: true)
            case .settings:
                guard let to = adb.connectedClient?.ip, to == state.selectedDevice?.ip else { return await state.pressTVKey(TVKey.settings, confirmed: true) }
                await adb.openTVSettings()
                return !adb.messageIsError
            case .optimize:
                TVTweaksWindow.show(state: state)           // asks there, before anything is changed
                return true
            case .reboot:                                   // the card has asked
                guard let ip = adb.connectedClient?.ip, ip == state.selectedDevice?.ip else { return false }
                await adb.reboot(tv: ip)
                return !adb.messageIsError
            case .connect:
                ConnectWindowController.shared.show(state: state)
                return true
            }
        }
        center.register(tools, for: "tools")
        tools.onEmpty = { center.setIdle(ToolsWidgetProvider.module, $0) }
        let helper = HelperGlue.shared
        helper.identity = { [weak state] in state?.knownIdentity(ip: $0) ?? TVIdentity() }
        let agent = AgentWidgetProvider(
            changes: changes, place: { .init(state: state, adb: adb.connectedClient?.ip, again: adb.mayLinkAgain, asking: adb.link == .waitingAllow) },
            read: { await helper.agentLook(fresh: $0) },
            connect: { ConnectWindowController.shared.show(state: state) },
            bring: { await helper.bringAgent(favorites: RemoteExtrasController.of(state).favorites.map(\.package)) },
            clean: { await helper.cleanTV() },
            dim: { await helper.putDim($0) })
        center.register(agent, for: "agent")
        // dimming shows once Fling Agent is there; the "TV" card offers to install it
        var noAgent = false
        func dimIdle() {
            guard let w = center.widgets.first(where: { $0.module == AgentWidgetProvider.dimModule }) else { return }
            center.setIdle(w.id, noAgent || !agent.isThere)
        }
        agent.waited = { center.widgets.contains { $0.module == AgentWidgetProvider.dimModule && $0.enabled } }
        agent.onEmpty = { noAgent = $0; center.setIdle(AgentWidgetProvider.module, $0); dimIdle() }
        agent.onThere = { _ in dimIdle() }
        center.$widgets.map { $0.map(\.id) }.removeDuplicates().receive(on: RunLoop.main)
            .sink { _ in dimIdle(); if agent.waited() { Task { await agent.refresh() } } }.store(in: &sinks)
    }

    /// A new Flingport brings new files of its Wi-Fi module, and the copy installed by the one
    /// before is then no longer "the bundled module, untouched": every wifi.* call was refused and
    /// the widget said the Mac has no saved networks. The installed copy is replaced by the
    /// bundled one; its place, config, height and store stay (WidgetLibrary.install).
    private static func refreshOwnWiFi(_ center: WidgetCenter) {
        guard let old = center.widgets.first(where: { $0.module == wifiModule }),
              let mine = resources?.appendingPathComponent("modules/" + wifiModule),
              FileManager.default.fileExists(atPath: mine.path),
              !sameFiles(center.installedFiles(wifiModule), mine),
              let p = try? WidgetPackage.read(folder: mine), p.module.name == wifiModule else { return }
        if center.install(p, hosts: old.hosts), !old.enabled { center.setEnabled(wifiModule, false) }
    }

    /// As on the PC: a mini app of FlingPort's own added before is brought to the version this FlingPort
    /// comes with, at start (WidgetCenter.upgrade). Never one the person changed the name of or took elsewhere.
    private static func upgradeOwn(_ center: WidgetCenter) {
        if let dim = resources?.appendingPathComponent("modules/" + AgentWidgetProvider.dimModule), let p = try? WidgetPackage.read(folder: dim) {
            center.splitDim(p)
        }
        for w in center.widgets where w.module != wifiModule {
            let name = BundledWidget.catalogName(w.module)       // a card from 0.13.4 keeps its name, its files are today's
            guard BundledWidget.isOwn(name), let mine = resources?.appendingPathComponent("modules/" + name),
                  FileManager.default.fileExists(atPath: mine.path),
                  let p = try? WidgetPackage.read(folder: mine), p.module.name == name,
                  let own = name == w.module ? p : try? p.named(w.module) else { continue }
            center.upgrade(own)
        }
    }

    private static func observe(_ center: NotificationCenter, _ name: Notification.Name, _ body: @escaping @MainActor () -> Void) {
        observers.append(center.addObserver(forName: name, object: nil, queue: .main) { _ in
            Task { @MainActor in body() }
        })
    }

    private static func updateVisible() {
        // widgets put into the panel show with its "Mini apps" block hidden too: their pages must run
        // then (a card with a page that never starts span forever)
        let inPanel = !PanelWidgetStore.shared.places.entries.isEmpty
        let shown = PortServices.shared.isPanelShown() && (PanelLayoutStore.shared.layout.shows("widgets") || inPanel)
        WidgetCenter.shared.setVisible(shown)
        if shown { WidgetCenter.shared.stateChanged() }
    }

    static func look() -> WidgetLook {
        var l = WidgetLook()
        l.lang = Lang.current
        l.dark = NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
        l.motion = Motion.shared.on
        if let c = Look.shared.nsAccent.usingColorSpace(.sRGB) {
            let parts = [c.redComponent, c.greenComponent, c.blueComponent].map { Int((min(1, max(0, $0)) * 255).rounded()) }
            l.accent = String(format: "#%02x%02x%02x", parts[0], parts[1], parts[2])
        }
        return l
    }

    static func text(_ e: WidgetError) -> String {
        e.detail.map { tr(e.message) + " " + $0 } ?? tr(e.message)
    }
}

// MARK: - the panel

/// Puts the runner's web view on the card; the view itself lives in the runner.
/// Port: the page keeps its own height (`height`) whatever the card's: folded, the card shows
/// none of it, but the page is never squeezed to nothing, so its lines and buttons don't wrap
/// and come back laid out anew when it unfolds.
private struct WidgetSurface: NSViewRepresentable {
    let web: WidgetWebView
    let height: CGFloat

    func makeNSView(context: Context) -> NSView {
        let box = Box()
        box.wantsLayer = true
        box.layer?.masksToBounds = true
        return box
    }

    func updateNSView(_ box: NSView, context: Context) { (box as? Box)?.show(web, height) }

    /// Top-down, so a card shorter than the page cuts it at the bottom, never the top.
    private final class Box: NSView {
        private weak var web: WidgetWebView?
        private var high: CGFloat = 0
        override var isFlipped: Bool { true }

        func show(_ web: WidgetWebView, _ height: CGFloat) {
            (self.web, high) = (web, height)
            take()
        }
        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            take()
        }

        /// There is one page and there may be two windows with its card (the panel, the second window): a closed one
        /// that is still updated must not take the page from the one on screen, which would stay empty.
        private func take() {
            guard let web, let window else { return }
            if web.superview !== self {
                if let other = web.window, other !== window, other.isVisible, !window.isVisible { return }
                subviews.forEach { $0.removeFromSuperview() }
                addSubview(web)
            }
            web.autoresizingMask = [.width]          // as wide as the card, as high as the page
            let frame = NSRect(x: 0, y: 0, width: bounds.width, height: high)
            if web.frame != frame { web.frame = frame }
        }
        override func layout() {
            super.layout()
            for v in subviews where v.frame.width != bounds.width { v.frame.size.width = bounds.width }
        }
    }
}

/// Port: the widget column's own state, kept between runs: hidden as a whole, cards folded.
@MainActor
final class WidgetColumn: ObservableObject {
    static let shared = WidgetColumn()
    private let d = UserDefaults.standard
    @Published var hidden: Bool { didSet { d.set(hidden, forKey: "widgets_column_hidden") } }
    /// The browser's card is put away.
    @Published var browserOff: Bool { didSet { d.set(browserOff, forKey: "browser_card_off") } }
    @Published private var collapsed: Set<String> { didSet { d.set(collapsed.sorted(), forKey: "widgets_collapsed") } }

    private init() {
        hidden = d.bool(forKey: "widgets_column_hidden")
        browserOff = d.bool(forKey: "browser_card_off")
        collapsed = Set(d.stringArray(forKey: "widgets_collapsed") ?? [])
    }

    func isCollapsed(_ id: String) -> Bool { collapsed.contains(id) }
    func toggle(_ id: String) { if !collapsed.insert(id).inserted { collapsed.remove(id) } }

    /// The name on a folded card: the catalog's, as in Settings → Mini apps; else made from the module's.
    static func title(_ module: String) -> String {
        let name = BundledWidget.catalogName(module)
        if CardGroup.allNative.contains(name) { return tr(CardGroup.of(name) == .night ? "Sleep and screen" : "TV") }
        return ownTitle(module)
    }
    /// The mini app's own name, inside a card too.
    static func ownTitle(_ module: String) -> String {
        BundledWidget.find(module, in: WidgetGlue.bundled)?.title ?? BundledWidget.plainTitle(module)
    }
}

/// One card of the panel: a mini app, or those that belong together (CardGroup).
struct WidgetCard: View {
    /// The mini app the card goes by (WidgetCenter.cards).
    let widget: InstalledWidget
    var collapsed = false
    @ObservedObject private var center = WidgetCenter.shared

    var body: some View {
        let members = center.members(widget), group = CardGroup.of(widget.module)
        let pages = members.filter { !center.native.contains(BundledWidget.catalogName($0.module)) }
        let drawn = members.count > pages.count
        // Climate's page has no first line of its own: its name stands on the card, as on the others (and as on the PC)
        let ownPage = !drawn && pages.count == 1 && BundledWidget.catalogName(widget.module) == "MMM-FlingPortClimate"
        CardFrame(id: widget.id, title: WidgetColumn.title(drawn ? group?.native.first ?? members.first?.module ?? widget.module : widget.module), collapsed: collapsed,
                  named: drawn || ownPage, alert: members.contains { !CardMenu.asks($0).isEmpty }, items: { CardMenu.items(widget) }) {
            VStack(alignment: .leading, spacing: 0) {
                if drawn {
                    if group == .night, let extras = WidgetGlue.extras { NightCard(extras: extras) } else if group == .tv { TVCard() }
                    else if group == .quick { QuickCardView(members: members.map(center.quick)) }
                }
                ForEach(Array(pages.enumerated()), id: \.element.id) { i, w in
                    if drawn || i > 0 { Divider().padding(.horizontal, 11) }
                    if drawn {
                        Text(WidgetColumn.title(w.module)).font(.system(size: 11)).foregroundStyle(.secondary).padding(.horizontal, 11).padding(.top, 8)
                    }
                    WidgetPage(widget: w, runner: center.runner(w))
                        .padding(.top, ownPage ? -CGFloat(WidgetRunner.controlsRoom) : 0)      // the room it keeps for the controls: they are in the title's line
                }
            }
        }
    }
}

/// A mini app's web page, or why there is none.
private struct WidgetPage: View {
    let widget: InstalledWidget
    @ObservedObject var runner: WidgetRunner

    var body: some View {
        if case .stopped(let why) = runner.phase {
            VStack(alignment: .leading, spacing: 6) {
                Text(WidgetColumn.title(widget.module)).font(.system(size: 11.5, weight: .semibold)).lineLimit(1)
                    .padding(.trailing, 60)                     // the card's controls
                Text(tr(why)).font(.system(size: 11)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    Button(tr("Reload")) { runner.reload() }
                    Button(tr("Turn off")) { WidgetCenter.shared.setEnabled(widget.id, false) }
                }
                .controlSize(.small)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
        } else if let web = runner.webView {
            WidgetSurface(web: web, height: CGFloat(runner.height)).frame(height: CGFloat(runner.height))
        } else {
            BusyMark()
                .frame(maxWidth: .infinity)
                .frame(height: CGFloat(runner.height))
        }
    }
}

// MARK: - Settings → Mini apps

/// A module read from its file, waiting for the person's yes.
private struct PendingWidget: Identifiable {
    let id = UUID()
    let package: WidgetPackage
    let start: BundledWidget?
    /// The others of its card, added with it.
    var also: [WidgetPackage] = []
}

struct WidgetSettings: View {
    @ObservedObject private var center = WidgetCenter.shared
    @ObservedObject private var column = WidgetColumn.shared
    @State private var pending: PendingWidget?
    @State private var editing: InstalledWidget?
    @State private var removing: InstalledWidget?
    @State private var readError: WidgetError?

    /// Port: the same page as the PC's Settings → Mini apps (fling_widgetui.WidgetsPage): what it is,
    /// the widgets on the panel, the ones included with FlingPort, and the ways to add another.
    var body: some View {
        Form {
            if DeskRemotes.shared.built {         // port: the Mac's own widgets (DesktopWidget)
                Section(tr("On the desktop")) { note(DeskWidgetOfferCard.how) }
            }
            Section(tr("On the panel")) {
                if listed.isEmpty {
                    Text(tr("No mini apps yet.")).foregroundStyle(.secondary)
                }
                ForEach(listed) { w in row(w) }
                Toggle(tr("Browser tab"), isOn: Binding(get: { !column.browserOff }, set: { column.browserOff = !$0 })).fontWeight(.medium).controlSize(.small)
                if let e = center.error { problem(e) }
            }
            let bundled = WidgetGlue.bundled
            // every bundled module not on the panel yet, the mini apps first (BundledWidget.offered)
            let samples = WidgetGlue.samples
            let offered = WidgetGlue.offered()
                .compactMap { name in samples.first { $0.lastPathComponent == name } }
            if !offered.isEmpty {
                Section(tr("Included with FlingPort")) {
                    ForEach(offered, id: \.self) { url in
                        HStack {
                            Text(verbatim: WidgetColumn.title(url.lastPathComponent))
                            Spacer()
                            Button(tr("Add")) { read(url, start: bundled[url.lastPathComponent]) }
                        }
                    }
                }
            }
            Section {                             // modules from elsewhere, for those who know them, last
                note("MagicMirror² modules (zip or folder) in the side window. Not affiliated with the project.")
                FlowRow {
                    Button(tr("Add a zip…")) { choose(folder: false) }
                    Button(tr("Add a folder…")) { choose(folder: true) }
                    Button(tr("Find modules…")) { NSWorkspace.shared.open(Self.modulesURL) }
                }
                if let e = readError { problem(e) }
                HStack(spacing: 4) {
                    Image(systemName: "book").foregroundStyle(Color.accentColor)
                    Button(tr("How to make your own mini app")) { NSWorkspace.shared.open(Self.guideURL) }
                        .buttonStyle(LookLinkStyle())
                    Spacer()
                }
                note("Mini apps can't see your files, your home network or your TVs' logins, and connect only to the addresses you allow.")
            }
        }
        .formStyle(.grouped)
        .sheet(item: $pending) { p in WidgetApproval(package: p.package, start: p.start, also: p.also) { pending = nil } }
        .sheet(item: $editing) { w in WidgetEditor(widget: w) { editing = nil } }
        .confirmationDialog(String(format: tr("Remove the mini app “%@” and its data?"), removing.map(title) ?? ""),
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } })) {
            Button(tr("Delete"), role: .destructive) {
                if let w = removing { together(w).forEach { center.remove($0.id) } }
                removing = nil
            }
            Button(tr("Cancel"), role: .cancel) { removing = nil }
        }
    }

    static let modulesURL = URL(string: "https://modules.magicmirror.builders/")!
    /// Port: the guide on GitHub, in the panel's language.
    static var guideURL: URL {
        URL(string: "https://github.com/orfixe/flingport/blob/main/docs/widgets-guide" + (Lang.isRussian ? ".ru" : "") + ".md")!
    }

    /// Without the one-key cards: they are gone from the Mac (PanelCards.oneKey).
    /// A card drawn by the app is one line, whichever of its mini apps are there.
    private var listed: [InstalledWidget] {
        center.widgets.filter { w in !PanelCards.isOneKey(w.module) && together(w).first?.id == w.id }
    }
    private func together(_ w: InstalledWidget) -> [InstalledWidget] {
        guard CardGroup.allNative.contains(BundledWidget.catalogName(w.module)), let g = CardGroup.of(w.module) else { return [w] }
        return center.widgets.filter { g.native.contains(BundledWidget.catalogName($0.module)) }
    }

    /// One place up or down in the list as it is seen here.
    private func move(_ w: InstalledWidget, by step: Int) {
        guard let i = listed.firstIndex(where: { $0.id == w.id }), listed.indices.contains(i + step), let from = center.widgets.firstIndex(where: { $0.id == w.id }),
              let to = center.widgets.firstIndex(where: { $0.id == listed[i + step].id }) else { return }
        if CardGroup.of(w.module) != nil, CardGroup.of(w.module) != CardGroup.of(listed[i + step].module) { center.swapCards(w.id, listed[i + step].id) } else { center.move(w.id, by: to - from) }
    }

    /// The name people know it by (the bundled ones have theirs), as on the PC (title_of).
    private func title(_ w: InstalledWidget) -> String {
        if CardGroup.allNative.contains(BundledWidget.catalogName(w.module)) { return WidgetColumn.title(w.module) }
        return BundledWidget.find(w.module, in: WidgetGlue.bundled)?.title ?? (w.version.isEmpty ? w.module : w.module + " " + w.version)
    }

    private func row(_ w: InstalledWidget) -> some View {
        let first = listed.first?.id == w.id, last = listed.last?.id == w.id
        return HStack(spacing: 6) {
            VStack(alignment: .leading, spacing: 1) {
                Text(verbatim: title(w)).fontWeight(.medium).fixedSize(horizontal: false, vertical: true)
                if w.needsServer { note("Needs a MagicMirror server part, may not work.") }
            }
            Spacer()
            // as the PC: the arrows only where they can move it, their place kept
            Button { move(w, by: -1) } label: { Image(systemName: "chevron.up") }
                .buttonStyle(.borderless).help(tr("Up")).accessibilityLabel(tr("Up") + ": " + title(w)).opacity(first ? 0 : 1).disabled(first)
            Button { move(w, by: 1) } label: { Image(systemName: "chevron.down") }
                .buttonStyle(.borderless).help(tr("Down")).accessibilityLabel(tr("Down") + ": " + title(w)).opacity(last ? 0 : 1).disabled(last)
            if !CardGroup.allNative.contains(BundledWidget.catalogName(w.module)) { Button(tr("Set up…")) { editing = w } }      // nothing to set
            Button(tr("Delete")) { removing = w }
            Toggle("", isOn: Binding(get: { together(w).contains(where: \.enabled) }, set: { on in together(w).forEach { center.setEnabled($0.id, on) } }))
                .toggleStyle(.switch).labelsHidden()
                .accessibilityLabel(title(w))
        }
        .controlSize(.small)
    }

    private func problem(_ e: WidgetError) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(WidgetGlue.text(e)).font(.system(size: 11)).foregroundStyle(.orange)
                .fixedSize(horizontal: false, vertical: true)
            Spacer()
            Button(tr("Choose another…")) { choose() }.controlSize(.small)
        }
    }

    private func note(_ s: String) -> some View {
        Text(tr(s)).font(.system(size: 11)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }

    private func choose(folder: Bool? = nil) {
        let p = NSOpenPanel()
        p.canChooseDirectories = folder != false
        p.canChooseFiles = folder != true
        p.allowsMultipleSelection = false
        p.allowedContentTypes = folder == true ? [.folder] : folder == false ? [.zip] : [.zip, .folder]
        p.message = tr(folder == true ? "The module's folder" : folder == false ? "Module in a zip" : "Choose a module's zip file or folder")
        NSApp.activate(ignoringOtherApps: true)
        guard p.runModal() == .OK, let url = p.url else { return }
        read(url)
    }

    private func read(_ url: URL, start: BundledWidget? = nil) {
        center.error = nil
        do {
            pending = PendingWidget(package: try WidgetPackage.read(url), start: start, also: start == nil ? [] : WidgetGlue.also(url.lastPathComponent))
            readError = nil
        } catch {
            readError = error as? WidgetError ?? WidgetError(WidgetText.badZip)
        }
    }
}

/// Hosts with a tick each.
private struct HostTicks: View {
    let hosts: [String]
    @Binding var allowed: Set<String>

    var body: some View {
        ForEach(hosts, id: \.self) { h in
            Toggle(h, isOn: Binding(get: { allowed.contains(h) },
                                    set: { if $0 { allowed.insert(h) } else { allowed.remove(h) } }))
                .toggleStyle(.checkbox)
        }
    }
}

/// What the module may do, before it is added.
struct WidgetApproval: View {
    let package: WidgetPackage
    let start: BundledWidget?
    let also: [WidgetPackage]
    let done: () -> Void
    @State private var allowed: Set<String>

    private var module: WidgetModule { package.module }
    private let old: InstalledWidget?
    private let hosts: [String]

    init(package: WidgetPackage, start: BundledWidget?, also: [WidgetPackage] = [], done: @escaping () -> Void) {
        self.also = also
        self.package = package
        self.start = start
        self.done = done
        let old = WidgetCenter.shared.widgets.first { $0.id == package.module.name }
        self.old = old
        let before = old?.hosts ?? start?.hosts ?? []
        let skip = start?.notNeeded ?? []
        hosts = before + package.module.suggestedHosts.filter { !before.contains($0) && !skip.contains($0) }
        _allowed = State(initialValue: Set(before))          // a new module starts with none, a bundled one with what it needs
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(String(format: tr(old == nil ? "Add %@?" : "Replace %@?"), start == nil ? module.name : WidgetColumn.title(module.name))).font(.headline)
            if module.needsServer {
                Text(tr("This module has a server part (node_helper.js) for a MagicMirror. FlingPort never runs it, so the module may not work."))
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            let may = WidgetPermission.allCases.filter { p in ([module] + also.map(\.module)).contains { $0.permissions.contains(p) } }
            if may.isEmpty {
                Text(tr("It can't control the TV or see what is playing."))
            } else {
                Text(tr("It will be able to:"))
                ForEach(may, id: \.self) { p in
                    Text("• " + tr(p.title)).fixedSize(horizontal: false, vertical: true)
                }
            }
            if !hosts.isEmpty {
                Text(tr("Addresses found in it. Tick the ones it may connect to; you can do it later too."))
                    .fixedSize(horizontal: false, vertical: true)
                ScrollView { VStack(alignment: .leading) { HostTicks(hosts: hosts, allowed: $allowed) }.frame(maxWidth: .infinity, alignment: .leading) }
                    .frame(height: min(160, CGFloat(hosts.count) * 24))
            }
            HStack {
                Spacer()
                Button(tr("Cancel"), role: .cancel, action: done).keyboardShortcut(.cancelAction)
                Button(tr(old == nil ? (module.needsServer ? "Add anyway" : "Add") : "Replace")) {
                    WidgetCenter.shared.install(package, hosts: hosts.filter(allowed.contains), start: start)
                    for p in also { WidgetCenter.shared.install(p, hosts: [], start: WidgetGlue.bundled[p.module.name]) }
                    done()
                }
                .keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 420)
    }
}

/// The module's config, height and hosts.
struct WidgetEditor: View {
    let widget: InstalledWidget
    let done: () -> Void
    @State private var text = ""
    @State private var loading = true
    @State private var open = false
    @State private var problem: WidgetError?
    @State private var fits: Bool
    @State private var height: Int
    @State private var allowed: Set<String>

    init(widget: InstalledWidget, done: @escaping () -> Void) {
        self.widget = widget
        self.done = done
        _fits = State(initialValue: widget.height == 0)
        _height = State(initialValue: widget.height == 0 ? 160 : widget.height)
        _allowed = State(initialValue: Set(widget.hosts))
    }

    /// The approved ones, the ones the running page asked for and the ones in the text.
    private var hosts: [String] {
        var out = widget.hosts
        let more = WidgetCenter.shared.blockedHosts(widget.id) + WidgetModule.hosts(in: text)
        for h in more where !out.contains(h) { out.append(h) }
        return out
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(WidgetColumn.title(widget.module)).font(.headline)
            if !WidgetUnits.choices(widget.module).isEmpty {
                Picker(tr("Degrees"), selection: Binding(get: { WidgetUnits.read(text, widget.module) ?? "" },
                                                         set: { text = WidgetUnits.write($0, text) })) {
                    ForEach(WidgetUnits.choices(widget.module), id: \.self) { u in
                        Text(u == "source" ? tr("As on the thermostat") : "\u{200E}°" + u).tag(u)
                    }
                }
                .pickerStyle(.segmented)
                .disabled(loading || WidgetUnits.read(text, widget.module) == nil)
            }
            // a card with a choice of its own keeps the JSON one press away, as on the PC
            if WidgetUnits.choices(widget.module).isEmpty {
                Text(tr("Settings of the module (its “config” in MagicMirror²), as JSON:"))
                json
            } else {
                DisclosureGroup(isExpanded: $open) { json } label: {
                    Text(tr("Settings of the module (its “config” in MagicMirror²), as JSON:")).foregroundStyle(.secondary)
                }
            }
            if let problem {
                HStack(alignment: .firstTextBaseline) {
                    Text(WidgetGlue.text(problem)).font(.system(size: 11)).foregroundStyle(.orange)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer()
                    Button(tr("Undo changes")) { load() }.controlSize(.small)
                }
            }
            Toggle(tr("Height fits the content"), isOn: $fits).toggleStyle(.checkbox)
            if !fits {
                Stepper(String(format: tr("Height: %d"), height), value: $height, in: InstalledWidget.heights, step: 10)
            }
            if !hosts.isEmpty {
                Text(tr("May connect to:"))
                ScrollView { VStack(alignment: .leading) { HostTicks(hosts: hosts, allowed: $allowed) }.frame(maxWidth: .infinity, alignment: .leading) }
                    .frame(height: min(120, CGFloat(hosts.count) * 24))
            }
            HStack {
                Spacer()
                Button(tr("Cancel"), role: .cancel, action: done).keyboardShortcut(.cancelAction)
                Button(tr("Save")) { save() }.disabled(loading)
            }
        }
        .padding(20)
        .frame(width: 460)
        .onAppear { load() }
    }

    @ViewBuilder private var json: some View {
        if loading {
            BusyMark().frame(maxWidth: .infinity).frame(height: 220)
        } else {
            TextEditor(text: $text)
                .font(.system(size: 12, design: .monospaced))
                .autocorrectionDisabled()
                .frame(height: 220)
                .border(Color.primary.opacity(0.15))
        }
    }

    private func load() {
        loading = true
        problem = nil
        Task {
            text = await WidgetCenter.shared.configText(widget)
            loading = false
        }
    }

    private func save() {
        let center = WidgetCenter.shared
        do {
            // quotes that macOS made curly are JSON quotes again
            let straight = text.replacingOccurrences(of: "“", with: "\"").replacingOccurrences(of: "”", with: "\"")
            let valid = WidgetLibrary.isConfig(text)
            try center.setConfig(widget.id, valid ? text : straight)
        } catch {
            problem = error as? WidgetError ?? WidgetError(WidgetText.badConfig)
            open = true
            return
        }
        let newHeight = fits ? 0 : height
        if newHeight != widget.height { center.setHeight(widget.id, newHeight) }
        let newHosts = hosts.filter(allowed.contains)
        if newHosts != widget.hosts { center.setHosts(widget.id, newHosts) }
        done()
    }
}

// MARK: - port: widgets dragged into the panel

/// Which widgets stand in the panel and where (PanelWidgetPlaces), and whether one is being
/// dragged right now: then the panel shows where it can go.
@MainActor
final class PanelWidgetStore: ObservableObject {
    static let shared = PanelWidgetStore()
    @Published private(set) var places = PanelWidgetPlaces.load()
    @Published private(set) var dragging = false
    private var watch: Timer?

    func place(_ id: String, in slot: String, before: String? = nil) {
        places.place(id, in: slot, before: before); places.save()
        dragging = false
    }

    func remove(_ id: String) { places.remove(id); places.save(); dragging = false }

    /// A widget that was removed leaves the panel: installed again, it starts in the second window.
    func keepOnly(_ ids: Set<String>) {
        let before = places
        places.keepOnly(ids)
        if places != before { places.save() }
    }

    /// A card's place is kept under the mini app it goes by; one kept under another of its mini apps (before 1.1.0 each had its own card) moves there.
    func lead(_ all: [InstalledWidget]) {
        let before = places
        places.lead(all)
        if places != before { places.save() }
    }

    /// A drag started: the slots open until the mouse button is let go (dropped anywhere).
    func began() {
        dragging = true
        watch?.invalidate()
        watch = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] t in
            MainActor.assumeIsolated {
                if NSEvent.pressedMouseButtons == 0 { self?.dragging = false; t.invalidate() }
            }
        }
    }

    /// The widgets shown in the second window: those not in the panel.
    func inColumn(_ shown: [InstalledWidget]) -> [InstalledWidget] { shown.filter { !places.contains($0.id) } }
}

/// One place between the panel's blocks: the widgets put there, and while a widget is dragged,
/// a target to drop it on.
struct PanelWidgetSlot: View {
    let slot: String
    /// Places not on screen now: their widgets show here too (their own place is kept).
    var also: [String] = []
    @ObservedObject private var store = PanelWidgetStore.shared
    @ObservedObject private var center = WidgetCenter.shared
    @ObservedObject private var column = WidgetColumn.shared
    @State private var targeted = false

    var body: some View {
        let ids = ([slot] + also).flatMap { store.places.ids(in: $0) }
        let cards = center.cards
        let here = ids.filter { id in id == BrowserCardID.id ? WidgetGlue.state.map(BrowserCard.shown) ?? false : cards.contains { $0.id == id } }
        if !here.isEmpty || store.dragging {
            VStack(spacing: 6) {
                ForEach(here, id: \.self) { id in
                    if let w = cards.first(where: { $0.id == id }) { WidgetCard(widget: w, collapsed: column.isCollapsed(id)) }
                    else if let state = WidgetGlue.state { BrowserCard(state: state) }
                }
                if store.dragging {
                    target
                }
            }
            .padding(.horizontal, 10).padding(.vertical, 5)
        }
    }

    private var target: some View {
        RoundedRectangle(cornerRadius: 8)
            .strokeBorder(Color.accentColor.opacity(targeted ? 0.9 : 0.45), style: StrokeStyle(lineWidth: 1.5, dash: [5, 4]))
            .background(RoundedRectangle(cornerRadius: 8).fill(Color.accentColor.opacity(targeted ? 0.16 : 0.05)))
            .frame(height: targeted ? 40 : 24)
            .overlay(Text(tr("Drop the mini app here")).font(.system(size: 10.5)).foregroundStyle(Color.accentColor))
            .dropDestination(for: String.self) { items, _ in
                guard let id = items.lazy.compactMap(PanelWidgetPlaces.dragged).first else { return false }
                store.place(id, in: slot)
                return true
            } isTargeted: { targeted = $0 }
            .moves(.easeOut(duration: 0.12), value: targeted)
    }
}

/// The grip a widget is dragged by (its page takes the mouse everywhere else).
struct WidgetGrip: View {
    let id: String
    var body: some View {
        Image(systemName: "line.3.horizontal")
            .font(.system(size: 10, weight: .semibold))
            .foregroundStyle(Color.secondary)
            .frame(width: 32, height: 24)          // no higher: the page is under it
            .contentShape(Rectangle())
            .onDrag {
                PanelWidgetStore.shared.began()
                return NSItemProvider(object: (PanelWidgetPlaces.dragPrefix + id) as NSString)
            }
            .help(tr("Drag to the panel or back to the side window"))
            .accessibilityLabel(tr("Drag to the panel or back to the side window"))
    }
}
