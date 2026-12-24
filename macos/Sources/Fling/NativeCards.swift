// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Combine
import SwiftUI
import FlingKit

/// The words of FlingPort's own mini apps, for the cards the app draws in their place: the same phrases, all languages.
@MainActor
enum CardWords {
    private static var read: (lang: String, words: [String: [String: String]]) = ("", [:])

    static func text(_ module: String, _ key: String, _ values: [String: String] = [:]) -> String {
        if read.lang != Lang.current { read = (Lang.current, [:]) }
        if read.words[module] == nil { read.words[module] = load(module, read.lang) }
        var s = read.words[module]?[key] ?? key
        for (k, v) in values { s = s.replacingOccurrences(of: "{\(k)}", with: v) }
        return s
    }

    /// The module has this line (a key added by a later version of the module isn't in an older copy).
    static func has(_ module: String, _ key: String) -> Bool {
        _ = text(module, key)
        return read.words[module]?[key] != nil
    }

    private static func load(_ module: String, _ lang: String) -> [String: String] {
        func file(_ path: String) -> [String: String]? {
            (WidgetGlue.resources?.appendingPathComponent(path)).flatMap { try? Data(contentsOf: $0) }
                .flatMap { try? JSONDecoder().decode([String: String].self, from: $0) }
        }
        let folder = "modules/MMM-FlingPort\(module)/translations/", en = file(folder + "en.json") ?? [:]
        if lang == "en" { return en }
        if let own = file(folder + lang + ".json") { return en.merging(own) { _, b in b } }
        let words = file("runtime/words/\(lang).json") ?? [:]      // English line → translation
        return en.mapValues { words[$0] ?? $0 }
    }
}

/// What the cards drawn by the app show, and their presses: over the providers the mini apps' pages use.
@MainActor
final class CardHub: ObservableObject {
    static let shared = CardHub()
    @Published var helper = HelperNow()
    @Published var tools: Set<String> = []
    @Published var toolsOnline = false
    /// Why the last press didn't work, or what it did, by the section it belongs to.
    @Published var notes: [String: String] = [:]
    @Published var pressed: Set<String> = []
    private var sink: AnyCancellable?
    /// The TV these numbers are of: a press is for that one.
    private var tv: String?

    private init() {
        sink = WidgetCenter.shared.news.sink { [weak self] n in self?.take(n.namespace, n.value) }
    }

    private var chosen: String? { WidgetCenter.shared.tv?.widgetState().tvID }

    func take(_ namespace: String, _ value: Any) {
        guard namespace == "agent" || namespace == "tools" else { return }
        let now = chosen
        if now != tv { tv = now; notes = [:] }
        if namespace == "agent" {
            let h = HelperNow(value)
            if h != helper { helper = h }
        } else if let d = value as? [String: Any] {
            tools = Set(d["actions"] as? [String] ?? [])
            toolsOnline = d["online"] as? Bool ?? false
        }
    }

    func load() async {
        for n in ["agent", "tools"] { if let v = try? await WidgetCenter.shared.ask(n, "get") { take(n, v) } }
    }

    /// `words`: the mini app whose phrases say what went wrong.
    @discardableResult
    func press(_ name: String, _ namespace: String, _ method: String, _ args: [String: Any], in section: String, words: String, failed: String = "FAILED") async -> Any? {
        guard !pressed.contains(name) else { return nil }
        notes[section] = nil
        guard namespace == "sleep" || chosen == tv else {
            notes[section] = CardWords.text(words, "SWITCHED")
            await load()
            return nil
        }
        pressed.insert(name)
        defer { pressed.remove(name) }
        do { return try await WidgetCenter.shared.ask(namespace, method, args) } catch {
            let why = (error as? WidgetError)?.message ?? ""
            let key = why == WidgetBridge.Refusal.switched ? "SWITCHED" : ["overlay": "OVERLAY", "noway": "NO_WAY"][why] ?? failed
            notes[section] = CardWords.text(words, key)
            return nil
        }
    }
}

// MARK: - parts

/// One of a row of equal choices.
private struct Choice: View {
    let title: String
    var unit: String?
    var on = false
    let run: () -> Void
    @State private var hovering = false

    var body: some View {
        Button(action: run) {
            VStack(spacing: 0) {
                Text(title).font(.system(size: 12.5, weight: .semibold)).monospacedDigit()
                if let unit { Text(unit).font(.system(size: 9.5)).opacity(0.7) }
            }
            .lineLimit(1).minimumScaleFactor(0.7)
            .padding(.horizontal, 6)
            .frame(maxWidth: .infinity, minHeight: 34)
            .modifier(PillFace(hovering: hovering, active: on, radius: 8))
        }
        .buttonStyle(KeyPressStyle())
        .onHover { hovering = $0 }
        .accessibilityLabel(unit.map { title + " " + $0 } ?? title)
        .accessibilityAddTraits(on ? .isSelected : [])
    }
}

private struct SectionName: View {
    let symbol: String, text: String
    var body: some View {
        Label { Text(text).lineLimit(2).fixedSize(horizontal: false, vertical: true) } icon: { Image(systemName: symbol).frame(width: 14) }
            .font(.system(size: 11)).foregroundStyle(.secondary)
            .accessibilityAddTraits(.isHeader)
    }
}

private struct Note: View {
    let text: String?
    var body: some View {
        if let text { Text(text).font(.system(size: 10.5)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
    }
}

private struct WideButton: View {
    let title: String
    var main = false
    let run: () -> Void
    @State private var hovering = false
    var body: some View {
        Button(action: run) {
            Text(title).font(.system(size: 11.5, weight: main ? .semibold : .medium)).multilineTextAlignment(.center)
                .padding(.horizontal, 10).padding(.vertical, 5).frame(maxWidth: .infinity, minHeight: 32)
                .modifier(PillFace(hovering: hovering, active: main, radius: 8))
        }
        .buttonStyle(KeyPressStyle()).onHover { hovering = $0 }
    }
}

/// A picture over a name.
private struct ToolKey: View {
    let symbol: String, title: String, busy: Bool
    var on = false
    /// Set apart in red, as on the PC: "Restart".
    var danger = false
    let run: () -> Void
    @State private var hovering = false
    @Environment(\.isEnabled) private var enabled
    var body: some View {
        Button(action: run) {
            VStack(spacing: 4) {
                ZStack {
                    Image(systemName: symbol).font(.system(size: 15)).opacity(busy ? 0 : 1)
                    if busy { ProgressView().controlSize(.small) }
                }
                .frame(height: 18)
                Text(title).font(.system(size: 10, weight: .medium)).lineLimit(2).multilineTextAlignment(.center).minimumScaleFactor(0.8)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, 4).padding(.vertical, 8)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)      // as high as its row, the pictures on one line
            .foregroundStyle(danger ? AnyShapeStyle(KeyFace.red) : AnyShapeStyle(.foreground))
            .modifier(PillFace(hovering: hovering, active: on, radius: 9))
            .overlay { if danger { RoundedRectangle(cornerRadius: 9, style: .continuous).strokeBorder(KeyFace.red.opacity(0.55), lineWidth: 1) } }
            .opacity(enabled || busy ? 1 : 0.5)
        }
        .buttonStyle(KeyPressStyle()).onHover { hovering = $0 }.help(title).accessibilityLabel(title)
    }
}

// MARK: - "Sleep and screen"

/// The sleep timer, the dimming and the break, on one grid of five.
struct NightCard: View {
    @ObservedObject var extras: RemoteExtrasController
    @ObservedObject private var hub = CardHub.shared
    @AppStorage("cardSleepMinutes") private var own = 45
    @State private var picking = false
    static let choices = [15, 30, 60, 90]

    private func word(_ k: String, _ v: [String: String] = [:]) -> String { CardWords.text("Sleep", k, v) }
    private var unit: String { word("SHORT", ["value": ""]).trimmingCharacters(in: .whitespaces) }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if extras.sleepDeadline != nil || !extras.neverTurnsOff { sleep }
            if hub.helper.dims { dimming } else if extras.neverTurnsOff, extras.sleepDeadline == nil { Note(text: CardWords.text("Dim", "NEEDS")) }
            BreakPart()
        }
        .padding(.horizontal, 11).padding(.bottom, 11)
        .frame(maxWidth: .infinity, alignment: .leading)
        .task { await hub.load() }
    }

    private func set(_ minutes: Int) {
        picking = false
        Task { await hub.press("sleep", "sleep", "set", ["minutes": minutes], in: "sleep", words: "Sleep", failed: minutes == 0 ? "FAILED_CANCEL" : "FAILED_SET") }
    }

    @ViewBuilder private var sleep: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let end = extras.sleepDeadline {
                SectionName(symbol: "moon.fill", text: word("RUNNING"))
                HStack {
                    Text(timerInterval: Date.now...max(Date.now, end), countsDown: true)
                        .font(.system(size: 24, weight: .semibold, design: .rounded)).monospacedDigit().foregroundStyle(Color.accentColor)
                    Spacer(minLength: 8)
                    WideButton(title: word("CANCEL")) { set(0) }.frame(maxWidth: 110)
                }
            } else {
                SectionName(symbol: "moon", text: word("LABEL"))
                HStack(spacing: 5) {
                    ForEach(Self.choices, id: \.self) { m in Choice(title: "\(m)", unit: unit) { set(m) } }
                    Choice(title: word("CUSTOM"), on: picking) { animate(.easeOut(duration: 0.15)) { picking.toggle() } }
                }
                if picking {
                    HStack(spacing: 6) {
                        TextField("", value: $own, format: .number).textFieldStyle(.roundedBorder).multilineTextAlignment(.center).frame(width: 52)
                            .accessibilityLabel(word("LABEL")).onSubmit { set(minutes) }
                        Text(unit).font(.system(size: 11)).foregroundStyle(.secondary)
                        Stepper("", value: $own, in: SleepWidgetProvider.minutes, step: 5).labelsHidden()
                        WideButton(title: word("GO"), main: true) { set(minutes) }
                    }
                }
                if extras.sleepFired { Note(text: word("SENT")) }
            }
            Note(text: hub.notes["sleep"])
        }
    }
    private var minutes: Int { min(SleepWidgetProvider.minutes.upperBound, max(SleepWidgetProvider.minutes.lowerBound, own)) }

    private var dimming: some View {
        VStack(alignment: .leading, spacing: 6) {
            SectionName(symbol: "sun.min", text: CardWords.text("Dim", "DIM"))
            HStack(spacing: 5) {
                ForEach(TVAgent.dimChoices, id: \.self) { n in
                    Choice(title: n == 0 ? CardWords.text("Dim", "OFF") : "\(n)%", on: hub.helper.dim == n) {
                        Task { await hub.press("dim", "agent", "dim", ["level": n], in: "dim", words: "Dim") }
                    }
                }
            }
            .disabled(hub.pressed.contains("dim") || !hub.helper.busy.isEmpty)
            Note(text: hub.notes["dim"] ?? hub.helper.dim.map { $0 == 0 ? CardWords.text("Dim", "OFF_NOW") : CardWords.text("Dim", "ON_NOW", ["value": "\($0)"]) } ?? CardWords.text("Dim", "NO_LEVEL"))
        }
        .help(CardWords.text("Dim", "WHAT"))
    }
}

/// "Break": one press starts it, like the sleep timer above it. Nothing goes to the TV.
private struct BreakPart: View {
    @AppStorage("cardBreak") private var saved = Data()
    @AppStorage("cardBreakMinutes") private var own = 30
    @State private var picking = false

    private func word(_ k: String) -> String { CardWords.text("Break", k) }
    private var unit: String { CardWords.text("Break", "SHORT", ["value": ""]).trimmingCharacters(in: .whitespaces) }
    private func timer(_ now: Date) -> BreakTimer {
        var t = (try? JSONDecoder().decode(BreakTimer.self, from: saved)) ?? BreakTimer()
        t.tick(now: now)
        return t
    }
    private func change(_ how: (inout BreakTimer) -> Void) {
        var t = timer(Date())
        how(&t)
        saved = (try? JSONEncoder().encode(t)) ?? Data()
        picking = false
    }

    var body: some View {
        if timer(Date()).phase == .running {
            TimelineView(.periodic(from: .now, by: 1)) { c in part(timer(c.date), c.date) }
        } else { part(timer(Date()), Date()) }
    }

    private func part(_ t: BreakTimer, _ now: Date) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            SectionName(symbol: t.phase == .running ? "cup.and.saucer.fill" : "cup.and.saucer", text: WidgetColumn.ownTitle("MMM-FlingPortBreak"))
            if t.phase == .running || t.phase == .paused {
                HStack(spacing: 6) {
                    Text(verbatim: BreakTimer.face(t.left(now: now)))
                        .font(.system(size: 24, weight: .semibold, design: .rounded)).monospacedDigit()
                        .foregroundStyle(t.phase == .running ? Color.accentColor : Color.secondary)
                        .fixedSize()
                    Spacer(minLength: 4)
                    WideButton(title: word(t.phase == .running ? "PAUSE" : "CONTINUE")) { change { $0.phase == .running ? $0.pause() : $0.resume() } }.frame(maxWidth: 96)
                    WideButton(title: word("FINISH")) { change { $0.stop() } }.frame(maxWidth: 96)
                }
            } else {
                HStack(spacing: 5) {
                    ForEach(BreakTimer.choices, id: \.self) { m in Choice(title: "\(m)", unit: unit) { change { $0.start(minutes: m) } } }
                    Choice(title: word("CUSTOM"), on: picking) { animate(.easeOut(duration: 0.15)) { picking.toggle() } }
                }
                if picking {
                    HStack(spacing: 6) {
                        TextField("", value: $own, format: .number).textFieldStyle(.roundedBorder).multilineTextAlignment(.center).frame(width: 52)
                            .accessibilityLabel(word("DURATION")).onSubmit { change { $0.start(minutes: own) } }
                        Text(unit).font(.system(size: 11)).foregroundStyle(.secondary)
                        Stepper("", value: $own, in: BreakTimer.minutes, step: 5).labelsHidden()
                        WideButton(title: word("START"), main: true) { change { $0.start(minutes: own) } }
                    }
                }
                if t.phase == .done { Note(text: word("DONE")) }
            }
        }
    }
}

// MARK: - "TV"

/// How the TV is (Fling Agent) and what can be done with it (the TV tools).
struct TVCard: View {
    @ObservedObject private var hub = CardHub.shared
    @State private var sure = false

    private func word(_ k: String, _ v: [String: String] = [:]) -> String { CardWords.text("Agent", k, v) }

    private struct Tool: Identifiable { let id: String, symbol: String, title: String }
    /// "Input" is on the remote's page of numbers.
    private var tools: [Tool] {
        var out: [Tool] = []
        func add(_ id: String, _ symbol: String, _ key: String) { if hub.tools.contains(id) { out.append(Tool(id: id, symbol: symbol, title: CardWords.text("Tools", key))) } }
        add("screenshot", "camera.viewfinder", "SCREENSHOT")
        add("settings", "gearshape", "SETTINGS")
        if ["ok", "old", "silent"].contains(hub.helper.state), hub.helper.online { out.append(Tool(id: "clean", symbol: "sparkles", title: word("CLEAN"))) }
        add("optimize", "speedometer", "OPTIMIZE")
        add("reboot", "arrow.clockwise.circle", "REBOOT")
        return out
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            status
            if !facts.isEmpty {
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 2), spacing: 6) { ForEach(facts) { fact($0) } }
            }
            if sure { rebooting } else { toolRows }
            Note(text: hub.notes["tv"])
        }
        .padding(.horizontal, 11).padding(.bottom, 11)
        .frame(maxWidth: .infinity, alignment: .leading)
        .task { await hub.load() }
    }

    // MARK: Fling Agent

    private var line: (color: Color, text: String) {
        let h = hub.helper
        if h.busy == "install" { return (.orange, word("INSTALLING")) }
        if h.busy == "clean" { return (.orange, word("CLEANING")) }
        func helper(_ k: String) -> String { "Fling Agent: " + word(k) }
        switch h.state {
        case "ok": return (h.online ? .green : .secondary, helper("OK"))
        case "old": return (.orange, helper("OK"))
        case "silent": return (.orange, helper("SILENT"))
        case "missing": return (.secondary, helper("MISSING"))
        case "asking": return (.orange, word("ASKING"))
        // ADB was set up for this TV and is only down now: not "connect first", which reads as "never set up"
        case "noadb": return (.secondary, word(HelperNow.whyADB(again: ADBGlue.shared.mayLinkAgain, hasWords: CardWords.has("Agent", HelperNow.whyADBAgain))))
        default: return (.secondary, word("CHECKING"))
        }
    }

    private var fix: (action: String, title: String)? {
        guard hub.helper.busy.isEmpty else { return nil }
        switch hub.helper.state {
        case "noadb": return ("connect", word("CONNECT"))
        case "missing": return ("install", word("INSTALL"))
        case "old": return ("install", word("UPDATE"))
        case "silent": return ("start", word("START"))
        default: return nil
        }
    }

    @ViewBuilder private var status: some View {
        HStack(alignment: .firstTextBaseline, spacing: 7) {
            Circle().fill(line.color).frame(width: 7, height: 7).accessibilityHidden(true)
            Text(line.text).font(.system(size: 11.5)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if hub.helper.state == "ok", hub.helper.online, hub.helper.busy.isEmpty {
                Button { run("refresh") } label: { Image(systemName: "arrow.clockwise").font(.system(size: 11)).frame(width: 24, height: 18).contentShape(Rectangle()) }
                    .buttonStyle(.borderless).help(word("CHECK")).accessibilityLabel(word("CHECK"))
            }
        }
        if hub.helper.state == "missing" { AgentAbout() }
        if let fix { WideButton(title: fix.title, main: true) { run(fix.action) }.disabled(!hub.pressed.isEmpty) }
    }

    private func run(_ action: String) {
        Task {
            guard let r = await hub.press(action, "agent", "run", ["action": action], in: "tv", words: "Agent") as? [String: Any], action == "clean" else { return }
            let freed = ["ram", "disk"].compactMap { r[$0] as? Int }.reduce(0, +)
            hub.notes["tv"] = freed < 1 << 20 ? word("NOTHING") : word("FREED", ["n": size(freed)])
        }
    }

    // MARK: numbers

    private struct Fact: Identifiable { let id: String, symbol: String, name: String, value: String; var used: Double?; var bad = false; var more: String? }
    private func size(_ n: Int) -> String { Int64(n).formatted(.byteCount(style: .memory).locale(Locale(identifier: Lang.current))) }

    private var facts: [Fact] {
        let h = hub.helper, n = h.numbers
        var out: [Fact] = []
        if let v = n["ramFree"] {
            out.append(Fact(id: "ram", symbol: "memorychip", name: word("MEMORY"), value: size(v), used: h.used("ramFree", of: "ramTotal"), bad: h.problems.contains("ram_low")))
        }
        if let v = n["diskFree"] {
            out.append(Fact(id: "disk", symbol: "internaldrive", name: word("STORAGE"), value: size(v), used: h.used("diskFree", of: "diskTotal"), bad: h.problems.contains("disk_low")))
        }
        if let v = n["temp"] { out.append(Fact(id: "temp", symbol: "thermometer.medium", name: word("TEMP"), value: "\(v) °C", bad: h.problems.contains("hot"))) }
        if h.wired { out.append(Fact(id: "net", symbol: "cable.connector", name: word("CABLE"), value: "Ethernet")) }
        else if let v = n["rssi"] { out.append(Fact(id: "net", symbol: "wifi", name: word("WIFI"), value: "\u{200E}\(HelperNow.bars(v)) / 4", bad: h.problems.contains("wifi_weak"), more: "\u{200E}\(v) dBm")) }
        return out
    }

    private func fact(_ f: Fact) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 4) {
                Image(systemName: f.symbol).font(.system(size: 9.5))
                Text(f.name).font(.system(size: 10)).lineLimit(1).minimumScaleFactor(0.75)
            }
            .foregroundStyle(.secondary)
            Text(f.value).font(.system(size: 13.5, weight: .semibold, design: .rounded)).monospacedDigit().lineLimit(1).minimumScaleFactor(0.75)
                .foregroundStyle(f.bad ? Color.orange : Color.primary)
            if let used = f.used {
                GeometryReader { g in
                    Capsule().fill(Color.primary.opacity(0.1))
                        .overlay(alignment: .leading) { Capsule().fill(f.bad ? Color.orange : Color.accentColor).frame(width: max(3, g.size.width * used)) }
                }
                .frame(height: 3).accessibilityHidden(true)
            }
        }
        .padding(8)
        .frame(maxWidth: .infinity, minHeight: 44, alignment: .topLeading)
        .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 8, style: .continuous))
        .accessibilityElement(children: .combine)
        .help(f.more ?? "")
    }

    // MARK: tools

    /// Rows of three; the last one as wide as the others, but a key alone in it isn't a card wide.
    private var toolRows: some View {
        let all = tools, per = all.count == 4 ? 2 : 3
        return VStack(spacing: 6) {
            ForEach(Array(stride(from: 0, to: all.count, by: per)), id: \.self) { i in
                HStack(spacing: 6) { ForEach(all[i..<min(i + per, all.count)]) { ToolKey(symbol: $0.symbol, title: $0.title, busy: hub.pressed.contains($0.id), danger: $0.id == "reboot", run: press($0.id)) }
                    if i == all.count - 1 { ForEach(0..<per - 1, id: \.self) { _ in Color.clear.frame(maxWidth: .infinity, maxHeight: 1) } }
                }
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .disabled(!hub.toolsOnline || !hub.pressed.isEmpty || !hub.helper.busy.isEmpty)
    }

    private func press(_ id: String) -> () -> Void {
        {
            switch id {
            case "clean": run("clean")
            case "reboot": animate(.easeOut(duration: 0.15)) { sure = true }
            default: Task { await hub.press(id, "tools", "run", ["action": id], in: "tv", words: "Tools") }
            }
        }
    }

    private var rebooting: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(CardWords.text("Tools", "SURE")).font(.system(size: 12, weight: .semibold))
            if let name = WidgetGlue.state?.selectedDevice?.name { Text(name).font(.system(size: 11.5, weight: .medium)).lineLimit(2) }
            Note(text: CardWords.text("Tools", "SURE_MORE"))
            HStack(spacing: 6) {
                WideButton(title: CardWords.text("Tools", "CANCEL")) { sure = false }
                WideButton(title: CardWords.text("Tools", "REBOOT"), main: true) {
                    sure = false
                    Task {
                        if await hub.press("reboot", "tools", "run", ["action": "reboot"], in: "tv", words: "Tools") != nil { hub.notes["tv"] = CardWords.text("Tools", "REBOOTING") }
                    }
                }
            }
        }
    }
}

// MARK: - the browser

/// The browsers whose tab can go to the TV and the link on the clipboard, then the open page. Dragged and put away like a mini app.
struct BrowserCard: View {
    @ObservedObject var state: AppState
    @ObservedObject private var column = WidgetColumn.shared

    /// There is such a card now: not put away, not turned off in Settings, and a TV to send to.
    static func shown(_ state: AppState) -> Bool {
        !WidgetColumn.shared.browserOff && PortSettings.shared.showTabs && PanelLayoutStore.shared.layout.shows("cast") && state.selectedDevice != nil
    }

    private var casting: Bool { state.panel == .casting }

    var body: some View {
        CardFrame(id: BrowserCardID.id, title: tr("Browser tab"), collapsed: column.isCollapsed(BrowserCardID.id), named: true, items: { CardMenu.items(nil) }) {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 5) {
                    ForEach(state.installedBrowsers) { b in
                        key(b.displayName, "globe", on: state.activeBrowser == b) { Task { await state.select(browser: b) } }
                    }
                    key(tr("Clipboard"), "doc.on.clipboard", on: false) { Task { await PortServices.shared.castClipboard() } }
                        .help(tr("Cast clipboard URL")).accessibilityLabel(tr("Cast clipboard URL"))
                }
                page
            }
            .padding(.horizontal, 11).padding(.bottom, 11)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func key(_ title: String, _ symbol: String, on: Bool, _ run: @escaping () -> Void) -> some View {
        Button(action: run) {
            // a long word (German): smaller, then without the picture, then the picture alone; never cut off
            ViewThatFits(in: .horizontal) {
                Label(title, systemImage: symbol).font(.system(size: 11.5, weight: .medium))
                Label(title, systemImage: symbol).font(.system(size: 10, weight: .medium))
                Text(title).font(.system(size: 10.5, weight: .medium))
                Image(systemName: symbol).font(.system(size: 13)).accessibilityLabel(title)
            }
                .lineLimit(1).padding(.horizontal, 6).frame(maxWidth: .infinity, minHeight: 32)
                .modifier(PillFace(active: on, radius: 8))
        }
        .buttonStyle(KeyPressStyle()).accessibilityAddTraits(on ? .isSelected : [])
    }

    @ViewBuilder private var page: some View {
        if let tab = state.tab {
            let reason: String? = { if case .idleNotCastable(let r) = state.panel { return r } else { return nil } }()
            VStack(alignment: .leading, spacing: 2) {
                Text(tab.title.isEmpty ? tab.url : tab.title).font(.system(size: 11.5)).lineLimit(1).help(tab.title)
                if let reason {
                    Text(tr(reason == "Not a video page" ? "Chromecast plays media streams, not web pages. Try a video page." : reason))
                        .font(.system(size: 10.5)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                } else if let browser = state.probeHint {
                    Text(trf("Turn on {browser} ▸ Develop ▸ Allow JavaScript from Apple Events to resume videos where you left off.", ["browser": browser.displayName]))
                        .font(.system(size: 10.5)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
            }
            if reason == nil, !(casting && AppsNow.isPage(tab.title, of: state.status.title)) {
                WideButton(title: tr(state.castInFlight ? "Casting…" : casting ? "Cast this tab instead" : state.resumeLabel ?? "Cast this tab"), main: true) {
                    Task { await state.castCurrentTab() }
                }
                .disabled(state.castInFlight)
            }
        } else {
            Text(tr("No page open")).font(.system(size: 11)).foregroundStyle(.secondary)
        }
    }
}

// MARK: - "Quick keys" and "Favourites"

/// The person's own keys, and links under them.
struct QuickCardView: View {
    let members: [QuickCard]

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(Array(members.enumerated()), id: \.element.widget.id) { i, q in
                if BundledWidget.catalogName(q.widget.module) == CardGroup.quick.modules[0] {
                    // the tiles of "Favourites" in this card: a key that only repeats one of them isn't drawn
                    QuickKeys(card: q, tiles: members.filter { $0 !== q }.flatMap(\.links))
                }
                else { QuickLinks(card: q, title: i > 0 ? WidgetColumn.ownTitle(q.widget.module) : nil) }
            }
        }
        .padding(.horizontal, 11).padding(.bottom, 11)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

private struct QuickKeys: View {
    @ObservedObject var card: QuickCard
    var tiles: [QuickCard.Link] = []

    private static let symbols = ["film": "film", "moon": "moon", "play": "playpause", "home": "house"]
    /// A name in capitals is a word of the mini app's, any other is the person's.
    private func name(_ k: QuickCard.Key) -> String {
        var n = k.name
        if n == "QUIET", card.before != nil, k.quiet { n = "LOUD" }
        if n == "PAUSE", !card.playing { n = "PLAY" }
        return n.range(of: "^[A-Z]+$", options: .regularExpression) == nil ? n : CardWords.text("Keys", n)
    }

    var body: some View {
        let all = card.shown(beside: tiles), per = 3               // always a third of the card: one key is no bigger than one of eight
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(stride(from: 0, to: all.count, by: per)), id: \.self) { i in
                HStack(spacing: 6) {
                    ForEach(all[i..<min(i + per, all.count)]) { k in
                        ToolKey(symbol: Self.symbols[k.icon] ?? "circle", title: name(k), busy: false, on: k.quiet && card.before != nil) { Task { await card.press(k) } }
                    }
                    ForEach(0..<max(0, i + per - all.count), id: \.self) { _ in Color.clear.frame(maxWidth: .infinity, maxHeight: 1) }
                }
                .fixedSize(horizontal: false, vertical: true)
            }
            .disabled(card.busy || card.away)
            if let said = card.line {
                if card.canRepeat { WideButton(title: CardWords.text("Keys", said.key)) { Task { await card.repeatLast() } } }
                else { Note(text: CardWords.text("Keys", said.key)) }
            }
        }
    }
}

private struct QuickLinks: View {
    @ObservedObject var card: QuickCard
    let title: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let title { SectionName(symbol: "star", text: title) }
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 6), count: 3), spacing: 6) {
                ForEach(card.links) { l in LinkTile(link: l, picture: card.showsPictures) { Task { await card.open(l) } } }
            }
            .disabled(card.busy || card.away)
            Note(text: card.line.map { CardWords.text("Favorites", $0.key) + ($0.name.isEmpty ? "" : " " + $0.name) })
        }
    }
}

private struct LinkTile: View {
    let link: QuickCard.Link, picture: Bool, run: () -> Void
    @State private var hovering = false
    @Environment(\.isEnabled) private var enabled

    private var rgb: (r: Double, g: Double, b: Double)? {
        link.color.flatMap { Int($0.dropFirst(), radix: 16) }.map { (Double($0 >> 16) / 255, Double($0 >> 8 & 255) / 255, Double($0 & 255) / 255) }
    }
    private var ink: Color {
        guard let c = rgb else { return .primary }
        return c.r * 0.299 + c.g * 0.587 + c.b * 0.114 > 0.667 ? Color(red: 0.11, green: 0.106, blue: 0.122) : .white
    }

    var body: some View {
        Button(action: run) {
            ZStack(alignment: .bottomLeading) {
                if let c = rgb { Color(red: c.r, green: c.g, blue: c.b) } else { Color.accentColor.opacity(0.2) }
                if picture, let v = link.video, let u = URL(string: "https://\(QuickCard.pictures)/vi/\(v)/mqdefault.jpg") {
                    AsyncImage(url: u) { i in
                        i.resizable().scaledToFill()
                        LinearGradient(colors: [.clear, .black.opacity(0.75)], startPoint: .center, endPoint: .bottom)
                        name(.white)
                    } placeholder: { name(ink) }
                } else { name(ink) }
            }
            .frame(maxWidth: .infinity).frame(height: 54)
            .overlay(Color.white.opacity(hovering && enabled ? 0.12 : 0))
            .clipShape(RoundedRectangle(cornerRadius: 9, style: .continuous))
            .contentShape(Rectangle())
            .opacity(enabled ? 1 : 0.5)
        }
        .buttonStyle(KeyPressStyle()).onHover { hovering = $0 }.help(link.name).accessibilityLabel(link.name)
    }
    private func name(_ c: Color) -> some View {
        Text(link.name).font(.system(size: 10.5, weight: .semibold)).lineLimit(2).minimumScaleFactor(0.8).multilineTextAlignment(.leading)
            .foregroundStyle(c).padding(6).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
    }
}
