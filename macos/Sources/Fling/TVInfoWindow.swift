// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import Combine
import FlingKit

/// Port (as on Android): "TV details…" from the ADB block — the TV's name and model, what it has as cards, memory and
/// storage with a bar, and what can be done with it as tiles. A tile closes the window and does its thing.
@MainActor
enum TVInfoWindow {
    private static var window: NSWindow?
    private static var watch: Any?

    static func show(state: AppState) {
        let model = TVInfoModel(state: state)
        open(model)
        // another TV chosen, or ADB gone: these are not its details any more
        let ip = ADBGlue.shared.connectedClient?.ip
        watch = ADBGlue.shared.objectWillChange.receive(on: RunLoop.main).sink { _ in
            MainActor.assumeIsolated { if ADBGlue.shared.connectedClient?.ip != ip { close() } }
        }
        model.ask()
    }

    @discardableResult static func open(_ model: TVInfoModel) -> NSWindow {
        close()
        let host = NSHostingController(rootView: TVInfoView(model: model, close: close).look())
        host.sizingOptions = [.preferredContentSize]
        host.safeAreaRegions = []                               // the title bar is there but shows nothing
        let w = NSWindow(contentViewController: host)
        w.title = model.tv                                      // VoiceOver's name of the window
        w.styleMask = [.titled, .closable, .fullSizeContentView]
        w.titleVisibility = .hidden
        w.titlebarAppearsTransparent = true
        for b in [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton] { w.standardWindowButton(b)?.isHidden = true }
        w.isMovableByWindowBackground = true
        w.isReleasedWhenClosed = false
        w.center()
        window = w
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
        return w
    }

    static func close() {
        watch = nil
        window?.close()
        window = nil
    }
}

@MainActor
final class TVInfoModel: ObservableObject {
    enum Phase { case asking, failed(String), ready(TVReport) }
    struct Action: Identifiable {
        let title, symbol: String
        let run: () -> Void
        var id: String { title }
    }

    let tv: String
    @Published var phase = Phase.asking
    private let state: AppState?

    init(state: AppState) {
        self.state = state
        tv = state.selectedDevice?.name ?? tr("TV")
    }

    func ask() {
        phase = .asking
        Task {
            do {
                guard let r = try await HelperGlue.shared.report() else { TVInfoWindow.close(); return }
                phase = .ready(r)
            } catch {
                phase = .failed("\(error)")
            }
        }
    }

    /// Only what this app can already do.
    func actions(_ r: TVReport) -> [Action] {
        var out: [Action] = []
        if r.agent == .missing || r.agentIsOld {
            out.append(Action(title: r.agentIsOld ? "Update Fling Agent" : "Install Fling Agent", symbol: "arrow.down.app") { [state] in
                guard let state else { return }
                HelperGlue.shared.installAgent(favorites: RemoteExtrasController.of(state).favorites.map(\.package))
            })
        }
        out.append(Action(title: "Screenshot", symbol: "camera") { ADBGlue.screenshot() })
        out.append(Action(title: "Install an APK…", symbol: "shippingbox") { ADBGlue.chooseAPK() })
        out.append(Action(title: "TV apps", symbol: "square.grid.2x2") { [state] in
            if let state { ToolsWindowController.shared.show(state: state, tab: .catalog) }
        })
        if r.appInFront { out.append(Action(title: "Close app", symbol: "xmark.app") { Task { await ADBGlue.shared.closeFrontApp() } }) }
        out.append(Action(title: "Settings", symbol: "gearshape") { Task { await ADBGlue.shared.openTVSettings() } })
        out.append(Action(title: "Optimise…", symbol: "bolt") { [state] in if let state { TVTweaksWindow.show(state: state) } })
        return out
    }

    /// Apart from the rest, in red, and only after a yes.
    static let reboot = Action(title: "Reboot…", symbol: "power") {
        guard let ip = ADBGlue.shared.connectedClient?.ip else { return }
        let a = NSAlert()
        a.alertStyle = .warning
        a.messageText = tr("Reboot the TV?")
        a.informativeText = tr("It goes dark for about a minute, and whatever is playing stops.")
        a.addButton(withTitle: tr("Reboot")).hasDestructiveAction = true
        a.addButton(withTitle: tr("Cancel"))
        guard a.runModal() == .alertFirstButtonReturn else { return }
        Task { await ADBGlue.shared.reboot(tv: ip) }
    }

    #if DEBUG
    private init(tv: String, _ phase: Phase) { self.tv = tv; self.phase = phase; state = nil }

    /// Made-up TVs for the pictures.
    static func demos(tv: String) -> [(String, TVInfoModel)] {
        let whole = TVDetails.parse("manufacturer\tDemo\nmodel\tTV Stick 4K\nandroid\t14\nsecurity\t2026-10-01\nscreen\t3840x2160\nrefresh\t60\nram_total\t2040109465\n"
            + "ram_free\t912680550\ndisk_total\t5798205849\ndisk_free\t365072220\nuptime\t1033200\napps\t142")
        let little = TVDetails.parse("manufacturer\tDemo\nmodel\tTV Stick 4K\nandroid\t14")
        let bad = ["disk_low", "ram_low", "hot", "wifi_weak"].map { TVReport.Problem(code: $0, detail: $0 == "hot" ? "91 °C" : "348 MB") }
        return [("asking", TVInfoModel(tv: tv, .asking)),
                ("failed", TVInfoModel(tv: tv, .failed("error: device offline"))),
                ("whole", TVInfoModel(tv: tv, .ready(TVReport(details: whole, agent: .fine, agentIsOld: false, appInFront: true)))),
                ("bad", TVInfoModel(tv: tv, .ready(TVReport(details: whole, agent: .problems(bad), agentIsOld: true)))),
                ("little", TVInfoModel(tv: tv, .ready(TVReport(details: little, agent: .missing, agentIsOld: false))))]
    }
    #endif
}

struct TVInfoView: View {
    @ObservedObject var model: TVInfoModel
    let close: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            header
            switch model.phase {
            case .asking:
                HStack(spacing: 8) { BusyMark(); Text(tr("Asking the TV…")).foregroundStyle(.secondary) }
                    .font(.system(size: 13)).frame(maxWidth: .infinity, minHeight: 90)
            case .failed(let why):
                VStack(alignment: .leading, spacing: 10) {
                    Text(tr("The TV didn't answer: ") + why).font(.system(size: 13)).textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                    Button(tr("Try again")) { model.ask() }
                }
            case .ready(let r):
                TwoColumns(cards: facts(r))
                TwoColumns(cards: model.actions(r).map { a in AnyView(ActionTile(title: tr(a.title), symbol: a.symbol) { close(); a.run() }) })
                ActionTile(title: tr(TVInfoModel.reboot.title), symbol: TVInfoModel.reboot.symbol, danger: true) { close(); TVInfoModel.reboot.run() }
            }
        }
        .padding(18)
        .frame(width: 420, alignment: .leading)
        .fixedSize(horizontal: false, vertical: true)
    }

    private var header: some View {
        HStack(alignment: .top, spacing: 10) {
            VStack(alignment: .leading, spacing: 3) {
                Text(model.tv).font(.system(size: 20, weight: .bold)).accessibilityAddTraits(.isHeader)
                if case .ready(let r) = model.phase {
                    let d = r.details
                    let parts = [d.name, d.android.isEmpty ? "" : "Android " + d.android, d.patch.isEmpty ? "" : trf("patch {date}", ["date": d.patch])]
                    Text(parts.filter { !$0.isEmpty }.joined(separator: " · ")).font(.system(size: 12)).foregroundStyle(.secondary)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            Button(action: close) {
                Image(systemName: "xmark").font(.system(size: 11, weight: .bold)).foregroundStyle(.secondary)
                    .frame(width: 26, height: 26).background(Circle().fill(Color.primary.opacity(0.08)))
            }
            .roomy(HitTarget.room(26), HitTarget.room(26)).keyboardShortcut(.cancelAction)
            .help(tr("Close")).accessibilityLabel(tr("Close"))
        }
    }

    /// A card for what the TV said, none for the rest.
    private func facts(_ r: TVReport) -> [AnyView] {
        let d = r.details
        var out: [AnyView] = []
        func room(_ title: String, _ room: TVDetails.Room?) {
            guard let room else { return }
            out.append(AnyView(FactCard(title: tr(title), value: trf("{free} free of {total}", ["free": Self.size(room.free), "total": Self.size(room.total)]), room: room)))
        }
        func fact(_ title: String, _ value: String?) {
            if let value { out.append(AnyView(FactCard(title: tr(title), value: value))) }
        }
        room("Memory", d.memory)
        room("Storage", d.storage)
        let screen = [d.width.flatMap { w in d.height.map { "\(w) × \($0)" } }, d.refresh.map { trf("{n} Hz", ["n": "\($0)"]) }].compactMap { $0 }
        fact("Screen", screen.isEmpty ? nil : screen.joined(separator: " · "))
        fact("Up for", d.uptime.map(Self.time))
        fact("Apps", d.apps.map { "\($0)" })
        fact("Fling Agent", r.agent.map(Self.agent))
        return out
    }

    static func size(_ bytes: Int64) -> String {
        guard bytes >= 1 << 30 else { return "\(bytes >> 20)\u{A0}" + tr("MB") }
        return (Double(bytes) / Double(1 << 30)).formatted(.number.precision(.fractionLength(1)).locale(Locale(identifier: Lang.current))) + "\u{A0}" + tr("GB")
    }

    static func time(_ seconds: Int) -> String {
        let d = seconds / 86400, h = seconds % 86400 / 3600, m = seconds % 3600 / 60
        if d > 0 { return trf("{d} d {h} h", ["d": "\(d)", "h": "\(h)"]) }
        return h > 0 ? trf("{h} h {m} min", ["h": "\(h)", "m": "\(m)"]) : trf("{n} min", ["n": "\(m)"])
    }

    static func agent(_ a: TVReport.Agent) -> String {
        switch a {
        case .missing: return tr("not installed")
        case .silent: return tr("no answer")
        case .fine: return tr("running ✓")
        case .problems(let list):
            let words = ["disk_low": "low storage", "ram_low": "low memory", "hot": "overheating", "wifi_weak": "weak Wi‑Fi"]
            return list.map { p in (words[p.code].map { tr($0) } ?? p.code) + (p.detail.isEmpty ? "" : " (\(p.detail.replacingOccurrences(of: " MB", with: " " + tr("MB")).replacingOccurrences(of: " ", with: "\u{A0}")))") }.joined(separator: ", ")
        }
    }
}

/// Cards two in a row, as high as the higher one; an odd last one takes the whole row.
private struct TwoColumns: View {
    let cards: [AnyView]

    var body: some View {
        VStack(spacing: 8) {
            ForEach(Array(stride(from: 0, to: cards.count, by: 2)), id: \.self) { i in
                HStack(spacing: 8) {
                    cards[i].frame(maxWidth: .infinity, maxHeight: .infinity)
                    if i + 1 < cards.count { cards[i + 1].frame(maxWidth: .infinity, maxHeight: .infinity) }
                }
                .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

private struct FactCard: View {
    let title, value: String
    var room: TVDetails.Room?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.system(size: 12)).foregroundStyle(.secondary)
            if let room { RoomBar(room: room) }
            Text(value).font(.system(size: 14))
        }
        .fixedSize(horizontal: false, vertical: true)
        .padding(EdgeInsets(top: 9, leading: 12, bottom: 10, trailing: 12))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(Color.primary.opacity(0.05)))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(title + ": " + value)
    }
}

/// How much is taken; red with less than a tenth free.
private struct RoomBar: View {
    let room: TVDetails.Room

    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(Color.primary.opacity(0.16))
                if room.used > 0 {
                    Capsule().fill(room.low ? Color.red : Color.accentColor).frame(width: max(g.size.height, g.size.width * room.used))
                }
            }
        }
        .frame(height: 6).padding(.vertical, 2)
    }
}

private struct ActionTile: View {
    let title, symbol: String
    var danger = false
    let run: () -> Void
    @State private var hovered = false
    private var color: Color { danger ? .red : .accentColor }

    var body: some View {
        Button(action: run) {
            VStack(spacing: 7) {
                Image(systemName: symbol).font(.system(size: 20)).frame(height: 22).foregroundStyle(color)
                Text(title).font(.system(size: 13)).multilineTextAlignment(.center).lineLimit(3).fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 10).padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: 72, maxHeight: .infinity)
            .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(color.opacity(hovered ? 0.2 : 0.12)))
            .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(.plain)
        .onHover { hovered = $0 }
        .accessibilityLabel(title)
    }
}
