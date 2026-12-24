// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import SwiftUI
import FlingKit

/// The set of quick actions, kept between runs.
@MainActor
final class AppsActionStore: ObservableObject {
    static let shared = AppsActionStore()
    @Published var set = AppsActions.load() { didSet { set.save() } }
}

private struct ColumnHeight: PreferenceKey {
    static let defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) { value = max(value, nextValue()) }
}

/// Port: the second window ("Apps"), top to bottom: the TV and its connection; what plays, only while something does;
/// up to four actions; the mini apps in the person's order; "More" when it holds something; "Add" and "Set up".
/// What is wrong with the TV is said once, by one card (AppsState), with what to do about it.
struct AppsColumn: View {
    @ObservedObject var state: AppState
    /// As high as the remote's window: what doesn't fit scrolls, in this one place.
    let height: CGFloat
    @ObservedObject private var center = WidgetCenter.shared
    @ObservedObject private var column = WidgetColumn.shared
    @ObservedObject private var places = PanelWidgetStore.shared
    @ObservedObject private var adb = ADBGlue.shared
    @ObservedObject private var pairOffers = PairOfferStore.shared
    @ObservedObject private var layoutStore = PanelLayoutStore.shared
    @ObservedObject private var portSettings = PortSettings.shared
    @ObservedObject private var actions = AppsActionStore.shared
    @AppStorage(RemoteMode.defaultsKey) private var remotePage = ""
    @State private var total: CGFloat = 100
    @State private var backTargeted = false
    static let footHeight: CGFloat = 45

    private var facts: AppsFacts { Self.facts(state, page: remotePage) }

    /// Also for the panel, which doesn't repeat what this window says (PanelView).
    static func facts(_ state: AppState, page: String) -> AppsFacts {
        let center = WidgetCenter.shared, shows = PanelLayoutStore.shared.layout.shows("widgets")
        var f = state.appsFacts(adb: ADBGlue.shared.connectedClient?.ip, declined: PairOfferStore.shared.hidden(for: state))
        #if DEBUG
        if let p = ShotApps.profile { f.profile = p }
        #endif
        f.actions = AppsActionStore.shared.set
        // the remote's page of numbers has keys for them
        if state.tvPaired, page == RemoteMode.num.rawValue { f.onRemote = [.input, .settings] }
        let on = Set(center.shown.map(\.module))
        if on.contains("MMM-FlingPortSleep") { f.onCards.insert(.sleep) }
        if on.contains(ToolsWidgetProvider.module) { f.onCards.formUnion([.screenshot, .settings, .optimize]) }
        let cards = center.widgets.filter { !PanelCards.isOneKey($0.module) }      // those are gone
        let browser = BrowserCard.shown(state) ? 1 : 0        // a mini app too: with it here, "no mini apps" would be untrue
        f.cards = cards.count + browser
        f.cardsOn = cards.filter(\.enabled).count + browser
        f.showsCards = shows
        return f
    }

    static func now(_ state: AppState, _ f: AppsFacts) -> AppsNow {
        var casting = false
        if case .casting = state.panel { casting = PanelLayoutStore.shared.layout.shows("cast") }
        var away = !f.hasTV
        if case .away = AppsState.window(f) { away = true }
        return .decide(casting: casting, tvPlays: ADBGlue.shared.nowPlaying.isLive, away: away, onRemote: state.netTVPlaying != nil)
    }

    var body: some View {
        let f = facts, problem = AppsState.window(f), now = Self.now(state, f)
        VStack(spacing: 0) {
            ScrollViewReader { scroll in
                ScrollView(.vertical, showsIndicators: total > height - Self.footHeight) {
                    VStack(alignment: .leading, spacing: 8) {
                        if let problem { AppsStateCard(state: state, what: problem) } else { tvLine }
                        if now != .none { AppsNowCard(state: state, now: now) }
                        AppsActionGrid(state: state, facts: f)
                        if f.hasTV, !isAway(problem) {
                            cast(now)
                            if BrowserCard.shown(state), !places.places.contains(BrowserCardID.id) { BrowserCard(state: state) }
                        }
                        if layoutStore.layout.shows("widgets") {
                            if let empty = AppsState.cards(f) { AppsStateCard(state: state, what: empty) }
                            ForEach(places.inColumn(center.cards).filter { !AppsState.waits($0.permissions, problem) }) { w in
                                WidgetCard(widget: w, collapsed: column.isCollapsed(w.id)).id(w.id)
                            }
                            if places.dragging { backTarget }
                        }
                    }
                    .padding(10)
                    .background(GeometryReader { g in Color.clear.preference(key: ColumnHeight.self, value: g.size.height) })
                }
                .onChange(of: center.widgets.map(\.id)) { was, ids in
                    guard let new = ids.last(where: { !was.contains($0) }) else { return }
                    DispatchQueue.main.async { animate(.easeOut(duration: 0.25)) { scroll.scrollTo(new, anchor: .bottom) } }
                }
            }
            Separator()
            foot(f)
        }
        .frame(height: height)
        .onPreferenceChange(ColumnHeight.self) { h in
            DispatchQueue.main.async {
                total = max(40, h)
                SideWindowWant.shared.contentHeight = total + Self.footHeight      // the window fits it
                WidgetWebView.listScrolls = h > height - Self.footHeight
            }
        }
    }

    private func isAway(_ s: AppsState?) -> Bool { if case .away = s { return true } else { return false } }

    // MARK: - the TV

    /// Its name is at the panel's foot: here what it is and whether it answers.
    private var tvLine: some View {
        HStack(spacing: 7) {
            Circle().fill(state.tvLink == .up ? Color.green : Color.secondary).frame(width: 7, height: 7)
            Text(line).font(.system(size: 11.5)).foregroundStyle(.secondary).lineLimit(1)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 4).frame(minHeight: 18)
        .accessibilityElement(children: .combine)
    }

    private var line: String {
        let kind = state.selectedDevice.map { tr(state.kind(of: $0).label) }
        let link = tr(state.tvLink == .up ? "Online" : state.tvLink == .connecting ? TVLinkState.connectingText : "Checking…")
        return [kind, link].compactMap { $0 }.joined(separator: " · ")
    }

    // MARK: - casting

    /// Another browser's tab; the queue; the volume, where the remote has none. The tabs have a card of their own (BrowserCard).
    @ViewBuilder private func cast(_ now: AppsNow) -> some View {
        if layoutStore.layout.shows("cast") {
            PortPanelRows(state: state, casting: now == .cast)
            // the remote has the volume once the TV is paired
            if !(state.tvPaired && layoutStore.layout.shows("volume") && state.remoteShows("volume")),
               now == .cast || !state.tvPaired && !state.isSamsungSelected {
                VolumeRow(state: state)
            }
        }
    }

    // MARK: - the foot

    private func foot(_ f: AppsFacts) -> some View {
        HStack(spacing: 8) {
            Menu { AppsAddMenu(facts: f) } label: { footLabel("Add", "plus") }
                .menuStyle(.button).buttonStyle(KeyPressStyle()).menuIndicator(.hidden)
                .accessibilityLabel(tr("Add"))
            Button { PortServices.shared.openSettings(page: .widgets) } label: { footLabel("Set up", "slider.horizontal.3") }
                .buttonStyle(KeyPressStyle())
        }
        .padding(.horizontal, 10).padding(.vertical, 6)
        .frame(height: Self.footHeight - 1)
    }

    private func footLabel(_ title: String, _ symbol: String) -> some View {
        Label(tr(title), systemImage: symbol).font(.system(size: 11.5, weight: .medium)).lineLimit(1)
            .frame(maxWidth: .infinity, minHeight: 32).modifier(PillFace(radius: 9))
    }

    /// Port: a widget dragged from the panel comes back here.
    private var backTarget: some View {
        RoundedRectangle(cornerRadius: 10)
            .strokeBorder(Color.accentColor.opacity(backTargeted ? 0.9 : 0.45), style: StrokeStyle(lineWidth: 1.5, dash: [5, 4]))
            .frame(height: 44)
            .overlay(Text(tr("Back to the side window")).font(.system(size: 10.5)).foregroundStyle(Color.accentColor))
            .dropDestination(for: String.self) { items, _ in
                guard let id = items.lazy.compactMap(PanelWidgetPlaces.dragged).first else { return false }
                places.remove(id)
                return true
            } isTargeted: { on in animate(.easeOut(duration: 0.12)) { backTargeted = on } }
    }
}

// MARK: - one reason, one way on

/// What is wrong or missing, and the buttons for it.
struct AppsStateCard: View {
    @ObservedObject var state: AppState
    let what: AppsState
    /// The buttons of the tiles' chooser (AppsChooser).
    var other: (AppsFix) -> Void = { _ in }
    @State private var busy = false
    @State private var anchor = AnchorView.Box()

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                if what.isProgress { BusyMark().scaleEffect(0.8).frame(width: 14, height: 12) }
                VStack(alignment: .leading, spacing: 3) {
                    Text(trf(what.title, [:])).font(.system(size: 12, weight: .semibold))
                    if let text { Text(text).font(.system(size: 11)).foregroundStyle(.secondary) }
                }
                .fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
            if !what.fixes.isEmpty {
                FlowRow(spacing: 6) {
                    ForEach(what.fixes.filter(isPossible), id: \.self) { fix in button(fix, main: fix == what.fixes.first) }
                }
                .disabled(busy)
            }
        }
        .padding(11)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .contain)
    }

    private var text: String? {
        // what "Restore the set" brings back
        if what == .actionsEmptied { return tr("Usual set:") + " " + AppsActions.usual.prefix(AppsActions.most).map { tr($0.title) }.joined(separator: ", ") }
        return what.text.map { tr($0) }
    }

    private func isPossible(_ fix: AppsFix) -> Bool { fix != .otherTV || state.devices.count > 1 }

    @ViewBuilder private func button(_ fix: AppsFix, main: Bool) -> some View {
        switch fix {
        case .chooseTV, .otherTV:
            Menu {
                ForEach(state.devicesByKind.filter { $0.ip != state.selectedDevice?.ip }) { d in
                    Button(state.chooserLabel(d, translate: { tr($0) })) { Task { await state.select(device: d) } }
                }
            } label: { face(fix, main) }
                .menuStyle(.button).buttonStyle(KeyPressStyle()).menuIndicator(.hidden).fixedSize()
        case .addAction, .addCard:
            Menu { AppsAddMenu(facts: AppsColumn.facts(state, page: ""), only: fix) } label: { face(fix, main) }
                .menuStyle(.button).buttonStyle(KeyPressStyle()).menuIndicator(.hidden).fixedSize()
        case .address:
            Button { TVPickerWindow.toggle(state: state, from: anchor.view, adding: true) } label: { face(fix, main) }
                .buttonStyle(KeyPressStyle()).background(AnchorView(box: anchor))
        default:
            Button { run(fix) } label: { face(fix, main) }.buttonStyle(KeyPressStyle())
        }
    }

    private func face(_ fix: AppsFix, _ main: Bool) -> some View {
        Text(tr(fix.title)).font(.system(size: 11.5, weight: main ? .semibold : .medium)).multilineTextAlignment(.center)
            .padding(.horizontal, 12).padding(.vertical, 5).frame(minHeight: 32)
            .modifier(PillFace(active: main, radius: 9))
    }

    private func run(_ fix: AppsFix) {
        switch fix {
        case .find: state.startFinding()
        case .cancelFind: state.cancelFinding()
        case .network: TVPicker.openLocalNetwork()
        case .checkAgain: wait {}
        case .wake: wait { await state.wakeTV() }
        case .allowAgain: wait { await state.reconnectTV() }
        case .connect: ConnectWindowController.shared.show(state: state)
        case .usualActions: AppsActionStore.shared.set = AppsActions()
        case .usualCards: WidgetGlue.restoreSet()
        case .settings: PortServices.shared.openSettings(page: .widgets)
        default: other(fix)
        }
    }

    /// As the panel's own line (OfflineLine): the TV gets two seconds, then it is asked.
    private func wait(_ action: @escaping () async -> Void) {
        busy = true
        Task {
            await action()
            try? await Task.sleep(for: .seconds(2))
            await state.checkOnline(force: true)
            busy = false
        }
    }
}

/// "Add": the mini apps that come with FlingPort, then the actions this TV can do.
struct AppsAddMenu: View {
    let facts: AppsFacts
    var only: AppsFix?
    /// What the remote beside and the card of what plays do already: these are added in Settings only.
    private static let beside: Set<String> = ["MMM-FlingPortNow", "MMM-FlingPortVolume"]

    var body: some View {
        if only != .addAction {
            let offered = WidgetGlue.offered().filter { !Self.beside.contains($0) }, back = CardMenu.hidden()
            if !offered.isEmpty || !back.isEmpty {
                Section(tr("Mini apps")) {
                    CardItems(items: back)
                    ForEach(offered, id: \.self) { name in Button(WidgetColumn.title(name)) { add(name) } }
                }
            }
            Button(tr("More mini apps…")) { PortServices.shared.openSettings(page: .widgets) }
        }
        if only != .addCard {
            let shown = facts.shownActions, rest = facts.actions.offered(facts.profile, lacks: facts.lacks, shown: shown)
            if !rest.isEmpty {
                Section(tr("Actions")) {
                    ForEach(rest) { a in
                        Button(tr(a.title)) { AppsActionStore.shared.set = facts.actions.adding(a, shown: shown) }
                            .disabled(shown.count >= AppsActions.most)
                    }
                    if shown.count >= AppsActions.most { Text(tr("No more room — remove an action first.")) }
                }
            } else if only == .addAction {
                Text(tr("No quick actions for this TV"))
            }
        }
    }

    /// Asked first what it may do (WidgetApproval), over the panel, which stays.
    private func add(_ name: String) {
        guard let dir = WidgetGlue.samples.first(where: { $0.lastPathComponent == name }) else { return }
        do {
            let p = try WidgetPackage.read(dir)
            FlingPanel.current?.ask { close in WidgetApproval(package: p, start: WidgetGlue.bundled[name], also: WidgetGlue.also(name), done: close) }
        } catch {
            ATVLog.shared.log("widgets", "\(name): \(error)")
            PortServices.shared.openSettings(page: .widgets)
        }
    }
}

// MARK: - now

/// Fetched first, then shown: no empty frame while there is no picture.
private struct AppsCover: View {
    let url: URL?
    @State private var image: NSImage?

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).aspectRatio(contentMode: .fill)
                    .frame(width: 84, height: 48).clipShape(RoundedRectangle(cornerRadius: 6)).accessibilityHidden(true)
            }
        }
        .task(id: url) {
            let next: NSImage? = if let url { await CoverCache.shared.load(url) } else { nil }
            if !Task.isCancelled { animate(.easeOut(duration: 0.2)) { image = next } }
        }
    }
}

/// One card for the one thing that plays: what this Mac casts (with its keys), else what the TV plays by itself.
struct AppsNowCard: View {
    @ObservedObject var state: AppState
    let now: AppsNow
    @ObservedObject private var adb = ADBGlue.shared

    var body: some View {
        let np = adb.nowPlaying, cast = now == .cast
        // the page is taken for its picture only when it is what the TV plays
        let page = cast && AppsNow.isPage(state.tab?.title, of: state.status.title) ? state.tab : nil
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .top, spacing: 10) {
                AppsCover(url: cast ? page?.thumbnailURL : np.artwork)
                VStack(alignment: .leading, spacing: 2) {
                    Text((cast ? state.status.title : np.title) ?? tr("Playing")).font(.system(size: 12, weight: .semibold)).lineLimit(2)
                        .help((cast ? state.status.title : np.title) ?? "")
                    if let second = cast ? host(page) : np.artist {
                        Text(second).font(.system(size: 11)).foregroundStyle(.secondary).lineLimit(1)
                    }
                    if !cast { time(np) }
                }
                Spacer(minLength: 0)
            }
            .frame(minHeight: cast ? 48 : 32, alignment: .topLeading)      // the keys below stay put when the picture comes
            if cast {
                GlidingProgress(status: state.status, shown: state.panelIsOpen).padding(.top, 8)
                CastTransport(state: state)
                Button { Task { await state.stopCasting() } } label: {
                    Text(tr("Stop casting")).font(.system(size: 11.5, weight: .medium))
                        .frame(maxWidth: .infinity, minHeight: 32).modifier(PillFace(radius: 9))
                }
                .buttonStyle(KeyPressStyle()).help(tr("Stop casting") + "  " + RightToLeft.kept("⌘."))
            }
        }
        .padding(11)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .contain).accessibilityLabel(tr("Now on TV"))
    }

    private func host(_ page: TabRef?) -> String? {
        page.flatMap { URL(string: $0.url)?.host }?.replacingOccurrences(of: "www.", with: "")
    }

    private func time(_ np: ADBNowPlaying) -> some View {
        TimelineView(.animation(minimumInterval: 1, paused: !state.panelIsOpen || np.state != .playing)) { ctx in
            let state = tr(np.state == .paused ? "Paused on the TV" : np.state == .buffering ? "Loading on the TV…" : "Playing on the TV")
            Text([state, np.position(now: ctx.date).map { p in clock(p) + (np.duration.map { " / " + clock($0) } ?? "") }]
                .compactMap { $0 }.joined(separator: " · "))
                .monospacedDigit().font(.system(size: 10.5)).foregroundStyle(.secondary)
        }
    }

    private func clock(_ t: TimeInterval) -> String {
        let s = Int(t.rounded())
        return s >= 3600 ? String(format: "%d:%02d:%02d", s / 3600, s % 3600 / 60, s % 60) : String(format: "%d:%02d", s / 60, s % 60)
    }
}

// MARK: - actions

struct AppsActionGrid: View {
    @ObservedObject var state: AppState
    let facts: AppsFacts
    @ObservedObject private var store = AppsActionStore.shared
    @ObservedObject private var extras: RemoteExtrasController

    init(state: AppState, facts: AppsFacts) {
        self.state = state; self.facts = facts
        extras = RemoteExtrasController.of(state)
    }

    var body: some View {
        let items = facts.shownActions
        if !items.isEmpty {
            VStack(alignment: .leading, spacing: 5) {
                Text(tr("Actions")).font(.system(size: 11, weight: .medium)).foregroundStyle(.secondary)
                    .padding(.horizontal, 4).accessibilityAddTraits(.isHeader)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 2), spacing: 6) {
                    ForEach(items) { item in
                        cell(item).disabled(!item.ready)
                            .help(tr(item.ready ? item.action.title : TVLinkState.offlineText))
                            .accessibilityHint(item.ready ? "" : tr(TVLinkState.offlineText))
                            .contextMenu { edit(item, items) }
                    }
                }
            }
        } else if let empty = AppsState.actions(facts) {
            AppsStateCard(state: state, what: empty)
        }
    }

    @ViewBuilder private func cell(_ item: AppsActions.Item) -> some View {
        if item.action == .sleep {
            // the running timer has its row, with "Cancel", in the panel
            Menu {
                ForEach(SleepTimerMath.choices, id: \.self) { m in
                    Button(trf("{n} min", ["n": "\(m)"])) { extras.setSleep(minutes: m) }
                }
            } label: { face(item) }
                .menuStyle(.button).buttonStyle(KeyPressStyle()).menuIndicator(.hidden)
        } else {
            Button { run(item.action) } label: { face(item) }.buttonStyle(KeyPressStyle())
        }
    }

    private func face(_ item: AppsActions.Item) -> some View {
        HStack(spacing: 7) {
            Image(systemName: item.action.symbol).font(.system(size: 12)).frame(width: 16)
            Text(tr(item.action.title)).font(.system(size: 11.5, weight: .medium)).lineLimit(2).multilineTextAlignment(.leading)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 10).padding(.vertical, 5)
        .frame(maxWidth: .infinity, minHeight: 38, alignment: .leading)
        .modifier(PillFace(radius: 10))
        .opacity(item.ready ? 1 : 0.4)
    }

    @ViewBuilder private func edit(_ item: AppsActions.Item, _ items: [AppsActions.Item]) -> some View {
        Button(tr("Move left")) { store.set = facts.actions.moving(item.action, by: -1, shown: items) }.disabled(items.first == item)
        Button(tr("Move right")) { store.set = facts.actions.moving(item.action, by: 1, shown: items) }.disabled(items.last == item)
        Button(tr("Remove")) { store.set = facts.actions.removing(item.action, shown: items) }
        if facts.actions.chosen != nil {
            Divider()
            Button(tr("Restore the set")) { store.set = AppsActions() }
        }
    }

    private func run(_ a: AppsAction) {
        let port = PortServices.shared, adb = ADBGlue.shared
        switch a {
        case .sleep: break
        case .files: port.pickFiles()
        case .slideshow: port.pickFiles(slideshow: true)
        case .clipboard: Task { await port.castClipboard() }
        case .screenshot: ADBGlue.screenshot()
        case .apk: ADBGlue.chooseAPK()
        case .optimize: TVTweaksWindow.show(state: state)
        case .input: Task { _ = await state.pressTVKey(TVKey.input, confirmed: true) }
        case .settings:
            Task { if adb.isConnected, adb.connectedClient?.ip == state.selectedDevice?.ip { await adb.openTVSettings() } else { _ = await state.pressTVKey(TVKey.settings, confirmed: true) } }
        }
    }
}
