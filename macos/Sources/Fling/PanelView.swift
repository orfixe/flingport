import SwiftUI
import AppKit
import FlingKit

struct PanelView: View {
    @ObservedObject var state: AppState
    /// Off in the preview harness: probing spawns osascript and triggers real
    /// consent dialogs.
    var probesPermissions = true
    @State private var missingGrants: [Browser] = []
    /// Port: Settings → General → "Casting browser tabs" hides the tab block.
    @ObservedObject private var portSettings = PortSettings.shared
    /// Port: Settings → Panel (block order, hidden blocks; PanelLayoutUI.swift).
    @ObservedObject private var layoutStore = PanelLayoutStore.shared
    /// Port: widgets, the browser tab and what plays go in a second window beside the panel
    /// (FlingPanel.swift); `side` is that window's content.
    var side = false
    @ObservedObject private var widgets = WidgetCenter.shared
    @ObservedObject private var column = WidgetColumn.shared
    @ObservedObject private var appsActions = AppsActionStore.shared
    @AppStorage(RemoteMode.defaultsKey) private var remotePage = ""
    @ObservedObject private var adb = ADBGlue.shared
    @ObservedObject private var firstRun = FirstRunCenter.shared
    /// Port: the mini view (MiniPanelView.swift), from the header's button and back from its foot.
    @AppStorage(MiniPanel.defaultsKey) private var miniWanted = false

    private var mini: Bool {
        MiniPanel.shown(wanted: miniWanted, setupNeeded: state.panel == .setupNeeded, firstRun: firstRun.step != nil,
                        grantsMissing: !missingGrants.isEmpty)
    }

    var body: some View {
        if side {
            // as high as the panel (FlingPanel sets the window's frame); more cards scroll
            GeometryReader { g in AppsColumn(state: state, height: g.size.height) }
                .frame(width: PanelGeometry.sideWidth(keys: layoutStore.layout.keys))   // as the remote
                .id(firstRun.language)   // the welcome changed the language in place: these words too
        } else {
            let apps = self.apps          // once a pass: it builds the TV's whole profile
            main(apps)
                // port: as wide as the keys (Settings → Panel layout → Key size), PanelGeometry
                .frame(width: mini ? MiniPanel.width : width)
                .onChange(of: widgetColumn, initial: true) { _, on in SideWindowWant.shared.wanted = on }
                // one thing playing is one card: the mini app steps aside for FlingPort's own
                .onChange(of: nowIsIdle(apps), initial: true) { _, on in WidgetGlue.ownNow = on }
                // Probing spawns osascript per browser — never on the main actor.
                .task { await recheckPermissions() }
        }
    }

    private var width: CGFloat { PanelGeometry.mainWidth(keys: layoutStore.layout.keys, side: widgetColumn) }

    /// The second window ("Apps") is on screen: always while it isn't hidden, as it also has "Add" and what to do
    /// when something is missing. Not during the welcome, which has the TV and the pairing as its own steps.
    private var widgetColumn: Bool { sideExists && !mini && !column.hidden && (firstRun.step?.isTour ?? true) }

    private var apps: AppsFacts { AppsColumn.facts(state, page: remotePage) }

    private func nowIsIdle(_ apps: AppsFacts) -> Bool {
        let now = AppsColumn.now(state, apps), casting = state.panel == .casting
        var away = state.selectedDevice == nil
        if case .away = AppsState.window(apps) { away = true }
        return AppsNow.cardIsIdle(playing: casting || adb.nowPlaying.isLive || state.netTVPlaying != nil, away: away,
                                  ownCardShown: now != .none && (widgetColumn || !sideExists))
    }

    /// The second window says that the TV doesn't answer, with the same buttons.
    private func offlineIsBeside(_ apps: AppsFacts) -> Bool {
        guard widgetColumn, state.lastError == nil, case .away = AppsState.window(apps) else { return false }
        return true
    }

    /// Port (as the PC's "closed" side window): there is a second window — set up and allowed.
    /// Then casting, browser tabs and what plays live only there, shown or hidden; the panel keeps
    /// the remote. Without it (first setup, grants missing) they are on the panel.
    private var sideExists: Bool {
        missingGrants.isEmpty && { if case .setupNeeded = state.panel { return false }; return true }()
    }

    /// Port: the panel's widget places not on screen now (their block hidden, not for this TV,
    /// the remote not paired, casting in the second window): their widgets show at the bottom.
    private func unseenSlots(parts: [String]) -> [String] {
        let lay = layoutStore.layout
        var out: [String] = parts.contains("cast") ? [] : ["after:cast"]
        for b in lay.remoteOrder where !(state.tvPaired && lay.shows(b) && state.remoteShows(b)) { out.append("after:" + b) }
        return out
    }

    /// Port: browser tabs and casting go beside the remote, so its page is the remote only.
    private var castInColumn: Bool {
        guard layoutStore.layout.shows("cast") else { return false }
        if case .casting = state.panel { return true }
        return portSettings.showTabs
    }

    private func main(_ apps: AppsFacts) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if missingGrants.isEmpty {
                if case .setupNeeded = state.panel {
                    setup
                } else if let step = firstRun.step, !step.isTour {
                    FirstRunView(state: state, step: step)   // port: welcome, the TV, pairing (FirstRunUI.swift)
                    // the step says "add it by IP at the panel's foot": the foot is there
                    if step == .chooseTV { Separator(); DeviceFooter(state: state, icons: false) }
                } else if mini {
                    MiniPanelView(state: state) { miniWanted = false }
                } else {
                    PanelHeader(state: state)     // port: LIVE, menu, Settings (PanelHeader.swift)
                    if firstRun.step == nil { DeskWidgetOfferCard() }   // port: once after an update
                    let lay = layoutStore.layout
                    // port: the parts this page shows; no line under the last (the footer has one)
                    let parts = lay.parts.filter { lay.shows($0) && $0 != "widgets" && !($0 == "cast" && sideExists && castInColumn) }
                    PanelWidgetSlot(slot: "top")  // port: widgets dragged into the panel (WidgetsUI.swift)
                    ForEach(parts, id: \.self) { part($0, last: $0 == parts.last) }
                    PanelWidgetSlot(slot: "bottom", also: unseenSlots(parts: parts))
                    // port: what ADB sees playing; connecting is in "Connection…" (PanelHeader.swift)
                    if !sideExists { ADBPlayingInPanel(adb: ADBGlue.shared, shown: state.panelIsOpen) }   // else in the second window, shown or not
                    if state.isSamsungSelected { SamsungRows(state: state) }   // port: Smart View
                    if state.isNetTVSelected { NetTVRows(state: state) }       // port: LG / Roku / Philips / Panasonic
                    if !offlineIsBeside(apps) { TVStatusLine(state: state) }    // port: the error with its fix in place (TVStatusUI.swift)
                    KeepAskLine(state: state, adb: ADBGlue.shared)             // port: asked once for each TV (TVKeepAsk)
                    Separator()
                    DeviceFooter(state: state, width: width)    // always the last row
                }
            } else {
                OnboardingView(missing: missingGrants) { await recheckPermissions() }
            }
        }
        .accessibilityHidden(firstRun.step?.isTour == true)      // under the tour, as for the mouse
        // port: the tour dims the panel and lights the part it talks about (FirstRunUI.swift)
        .overlayPreferenceValue(TourSpots.self) { spots in TourOverlay(state: state, spots: spots) }
    }

    /// Port: the parts of the panel that Settings → Panel layout orders.
    /// "widgets", and "cast" while the second window shows it, are not among them (body).
    @ViewBuilder private func part(_ id: String, last: Bool) -> some View {
        switch id {
        case "cast":
            castSection
            PanelWidgetSlot(slot: "after:cast")
            if !last { Separator() }
        default:
            RemoteView(state: state).tourSpot(.remote)    // port: the tour's first step (FirstRunUI.swift)
            if !last { Separator() }
        }
    }

    @ViewBuilder private var castSection: some View {
        switch state.panel {
        case .setupNeeded:                 EmptyView()   // peeled off in body
        case .casting:                     casting
        case .idleCastable:                idle(reason: nil)
        case .idleNotCastable(let reason): idle(reason: reason)
        }
    }

    private func recheckPermissions() async {
        guard probesPermissions else { return }
        missingGrants = await PermissionProbe().missingGrantsAsync()
        if missingGrants.isEmpty { await state.refresh() }
    }

    // MARK: - setup

    private var setup: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(tr("FlingPort needs catt")).font(.system(size: 13, weight: .semibold))
            Text(tr("The Cast engine isn't installed. Install it once and FlingPort will find it."))
                .font(.system(size: 11.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Button(tr("Copy install command")) {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString("uv tool install catt", forType: .string)
            }
            .font(.system(size: 11.5))
        }
        .padding(14)
    }

    // MARK: - idle

    private func idle(reason: String?) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            if portSettings.showTabs {     // port: Settings → Casting browser tabs
            if state.tab == nil {
                NoPageRow(state: state)    // port: one line, not a card with a disabled button
            } else {
            if state.installedBrowsers.count > 1 {
                SourcePicker(state: state, options: state.installedBrowsers)
            }

            if let thumb = state.tab?.thumbnailURL {
                Artwork(url: thumb, height: 108)
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                    .padding(.horizontal, 12).padding(.top, 10)
            }

            VStack(alignment: .leading, spacing: 3) {
                Text(state.tab?.title.nilIfEmpty ?? tr("No page open"))
                    .font(.system(size: 12.5, weight: .semibold))
                    .lineSpacing(1)
                    .lineLimit(2).help(state.tab?.title ?? "")
                HStack(spacing: 4) {
                    Text(host).foregroundStyle(.secondary)
                    Text(tr("·")).foregroundStyle(.secondary)
                    if let reason {
                        Text(tr(reason)).foregroundStyle(.orange)
                    } else {
                        Text(tr("castable")).foregroundStyle(.green)
                    }
                }
                .font(.system(size: 11))
            }
            .padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 6)

            Separator()

            // The only accented row, and it stays visible when disabled.
            MenuRow(title: state.castInFlight ? "Casting…"
                                              : (state.resumeLabel ?? "Cast this tab"),
                    icon: "play.rectangle.on.rectangle", shortcut: "⌘⇧C",
                    accented: reason == nil,
                    enabled: reason == nil && !state.castInFlight) {
                Task { await state.castCurrentTab() }
            }
            // One contextual line, not a stack: the failure explanation when
            // blocked, otherwise the resume-toggle hint when it matters.
            if let reason {
                inlineWhy(reason)
            } else if let browser = state.probeHint {
                Text(trf("Turn on {browser} ▸ Develop ▸ Allow JavaScript from Apple Events to resume videos where you left off.",
                         ["browser": browser.displayName]))
                    .font(.system(size: 10)).foregroundStyle(.tertiary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.horizontal, 14).padding(.bottom, 6)
            }
            }   // port: tab == nil
            }   // port: showTabs

            PortPanelRows(state: state)   // port: other browsers, files, slideshow, queue

            // Paired idle gets TV volume keys in the TV section instead; two
            // volume controls at once read as a mistake.
            // Port: not for a Samsung — its volume is the remote's keys, the slider would do nothing.
            if !state.tvPaired, !state.isSamsungSelected {
                Separator()
                VolumeRow(state: state)
            }
        }
    }

    // MARK: - casting

    private var casting: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Present here too, so "Cast this tab instead" can target either browser.
            if state.installedBrowsers.count > 1 {
                SourcePicker(state: state, options: state.installedBrowsers)
                    .padding(.bottom, 8)
            }
            artwork

            VStack(alignment: .leading, spacing: 3) {
                Text(state.status.title ?? tr("Playing"))
                    .font(.system(size: 12.5, weight: .semibold)).lineLimit(2)
                    .truncationMode(.tail).fixedSize(horizontal: false, vertical: true)   // port: 2 lines, "…"
                    .help(state.status.title ?? "")
                Text(host).font(.system(size: 11)).foregroundStyle(.secondary)
            }
            .padding(.horizontal, 14).padding(.top, 10)

            GlidingProgress(status: state.status, shown: state.panelIsOpen)   // port: glides between reports (PanelLookUI.swift)
                .padding(.horizontal, 14).padding(.top, 8).padding(.bottom, 5)

            CastTransport(state: state)      // port: −30 s, play / pause, +30 s as keys (PanelRows.swift)

            VolumeRow(state: state)          // same slot as idle
            PortPanelRows(state: state, casting: true)   // port: the queue strip

            Separator()
            MenuRow(title: "Cast this tab instead", shortcut: "⌘⇧C") {
                Task { await state.castCurrentTab() }
            }
            MenuRow(title: "Stop casting", shortcut: "⌘.") { Task { await state.stopCasting() } }
        }
    }

    private var artwork: some View {
        // port: the whole 16:9 cover, a new one fading in (PanelLookUI.swift)
        NowPlayingCover(url: state.tab?.thumbnailURL)
            .padding(.horizontal, 12).padding(.top, 4)
    }

    // The failure explains itself in place, next to the row that is disabled.
    private func inlineWhy(_ reason: String) -> some View {
        Text(tr(explanation(for: reason)))
            .font(.system(size: 11))
            .foregroundStyle(.orange)
            .fixedSize(horizontal: false, vertical: true)
            .padding(.horizontal, 14).padding(.bottom, 7)
    }

    private func explanation(for reason: String) -> String {
        switch reason {
        case "Not a video page":
            return "Chromecast plays media streams, not web pages. Try a video page."
        case "No page open":
            return "Open a tab in Chrome or Safari, then try again."
        default:
            return reason
        }
    }

    private var host: String {
        guard let raw = state.tab?.url, let h = URL(string: raw)?.host else { return "—" }
        return h.replacingOccurrences(of: "www.", with: "")
    }
}

/// Port: the "On the TV" card ADB reads, without the connection rows.
private struct ADBPlayingInPanel: View {
    @ObservedObject var adb: ADBController
    let shown: Bool
    var body: some View {
        if adb.nowPlaying.isLive { ADBNowPlayingCard(np: adb.nowPlaying, shown: shown) }
    }
}
