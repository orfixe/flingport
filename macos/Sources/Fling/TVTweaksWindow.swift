// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port (desktop `fling_tvtweaks.TvTweaksWindow`): "Optimise…" from the ADB block — check the
/// TV, tick what to switch off (nothing is ticked for you), "Disable selected", "Restore all".
@MainActor
enum TVTweaksWindow {
    private static var window: NSWindow?

    static func show(state: AppState) {
        if let w = window {
            NSApp.activate(ignoringOtherApps: true)
            w.makeKeyAndOrderFront(nil)
            return
        }
        let model = TVTweaksModel(state: state)
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 620, height: 720),
                         styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
        w.title = tr("FlingPort — optimise TV")
        w.isReleasedWhenClosed = false
        w.contentViewController = NSHostingController(rootView: TVTweaksView(model: model).look())
        w.setContentSize(NSSize(width: 620, height: 720))
        w.center()
        window = w
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
        model.check()
    }
}

@MainActor
final class TVTweaksModel: ObservableObject {
    let state: AppState
    @Published var det: TVTweaks.Detection?
    @Published var ticked = Set<String>()
    @Published var animTicked = false
    @Published var busy = false
    @Published var status = ""
    @Published var statusIsWarning = false
    @Published var result = ""
    @Published var resultIsError = false
    @Published var rowState: [String: (String, Bool)] = [:]      // package → (word, ok)
    @Published var showExpert = false
    let book = TVTweaksBook()
    let catalog: TVTweaks.Catalog?

    init(state: AppState) {
        self.state = state
        let url = Bundle.main.url(forResource: "tv-cleanup", withExtension: "json")
        catalog = url.flatMap { try? Data(contentsOf: $0) }.flatMap(TVTweaks.Catalog.load)
    }

    private func say(_ s: String, warning: Bool = false) { status = s; statusIsWarning = warning }

    private func runner() -> (TVTweaks.Run, String)? {
        guard state.selectedDevice != nil else { say("No TV chosen — choose one in FlingPort's panel.", warning: true); return nil }
        guard let cc = ADBGlue.shared.connectedClient else {
            say("ADB to this TV isn't connected. Connect it in the panel's ADB block, then press “Check”.", warning: true)
            return nil
        }
        let c = cc.client, serial = c.serial(cc.ip)
        let run: TVTweaks.Run = { args, timeout in
            (try? c.adb(["-s", serial] + args, timeout: timeout)) ?? ProcessResult(exitCode: -1, stdout: "", stderr: "adb didn't start")
        }
        return (run, cc.ip)
    }

    func mine() -> Set<String> { det.map { Set(book.packages($0.key)) } ?? [] }
    /// What the TV turned back on by itself.
    var back: [TVTweaks.Offer] { det.map { TVTweaks.cameBack($0, mine: mine()) } ?? [] }

    /// The whole safe group with one press, and off again with the next.
    func tickAll(_ offers: [TVTweaks.Offer]) {
        let all = Set(offers.filter { !$0.disabled }.map(\.pkg))
        if all.isSubset(of: ticked) { ticked.subtract(all) } else { ticked.formUnion(all) }
    }

    func check() {
        guard !busy, let catalog else {
            if self.catalog == nil { say("tv-cleanup.json is missing from this FlingPort", warning: true) }
            return
        }
        guard let rr = runner() else { return }
        let run = rr.0, ip = rr.1
        busy = true
        say("Looking at what's installed on the TV…")
        Task {
            let d = await offPool(.userInitiated) { TVTweaks.detect(run, ip: ip, catalog: catalog) }
            busy = false
            if !d.error.isEmpty { say(tr("The TV didn't answer: ") + d.error, warning: true); return }
            show(d)
        }
    }

    private func show(_ d: TVTweaks.Detection) {
        det = d
        ticked = ticked.filter { p in d.offer(p).map { !$0.disabled } ?? false }
        animTicked = false
        rowState = [:]
        let on = d.offers.filter { !$0.disabled }.count
        if d.offers.isEmpty {
            say("This TV has none of the apps on FlingPort's lists — nothing to clean up.")
        } else {
            say(trf("Found on the TV: {n}, still on: {on}. Nothing is ticked — choose what to disable.",
                    ["n": "\(d.offers.count)", "on": "\(on)"]))
        }
    }

    private func sameTV() -> Bool {
        guard let det, det.ip == state.selectedDevice?.ip else {
            say("Another TV is chosen — press “Check”.", warning: true)
            return false
        }
        return true
    }

    var selectedCount: Int { ticked.count + (animTicked ? 1 : 0) }
    var changedCount: Int {
        guard let det else { return 0 }
        return book.packages(det.key).count + (book.anim(det.key).isEmpty ? 0 : 1)
    }

    /// The confirmation's text: what goes off, at most 25 lines. `only`: just these, whatever is ticked.
    func confirmLines(only: [String]? = nil) -> String {
        guard let det else { return "" }
        var lines = (only ?? ticked.sorted()).map { "• " + (det.offer($0)?.tweak.name ?? $0) + " — " + $0 }
        if only == nil, animTicked { lines.append("• " + tr("Faster animations (×0.5)")) }
        var shown = Array(lines.prefix(25))
        if lines.count > 25 { shown.append(trf("…and {n} more", ["n": "\(lines.count - 25)"])) }
        return shown.joined(separator: "\n")
    }

    func disable(only: [String]? = nil) {
        guard !busy, sameTV(), let det, let catalog, let rr = runner() else { return }
        let run = rr.0, ip = rr.1
        let pkgs = only ?? ticked.sorted()
        let anim = only == nil && animTicked && !det.animFast
        guard !pkgs.isEmpty || anim else { say("Nothing selected."); return }
        let had = mine()
        book.add(det, pkgs)                        // noted first: a crash halfway is still undoable
        if anim { book.saveAnim(det) }
        for p in pkgs { rowState[p] = (tr("waiting…"), true) }
        busy = true
        result = ""
        Task {
            var said: [TVTweaks.Result] = []
            for (i, p) in pkgs.enumerated() {
                say(trf("Disabling {i} of {n}: {pkg}…", ["i": "\(i + 1)", "n": "\(pkgs.count)", "pkg": p]))
                let r = await offPool { TVTweaks.disable(run, det, p, catalog: catalog) }
                said.append(r)
                rowState[p] = (tr(r.ok ? "✓ disabled" : "✗ failed"), r.ok)
            }
            let (animRes, fresh) = await offPool { () -> ([TVTweaks.Result], TVTweaks.Detection) in
                (anim ? TVTweaks.animApply(run) : [], TVTweaks.detect(run, ip: ip, catalog: catalog))
            }
            busy = false
            let off = fresh.error.isEmpty ? fresh.disabled : []
            let res = book.settle(det.key, said, fresh, had: had)
            let failed = res.filter { !$0.ok && !off.contains($0.pkg) }
            if anim && TVTweaks.animUntouched(saved: book.anim(det.key), fresh) { book.clearAnim(det.key) }
            var text = trf("Disabled: {ok} of {n}.", ["ok": "\(res.count - failed.count)", "n": "\(res.count)"])
            if anim { text += " " + tr(animRes.allSatisfy(\.ok) ? "Animations: 0.5." : "Animations: failed.") }
            if !failed.isEmpty { text += "\n" + tr("Failed:") + "\n" + failed.map { "✗ \($0.pkg) — \($0.msg.isEmpty ? "?" : tr($0.msg))" }.joined(separator: "\n") }
            text += "\n" + tr("If something misbehaves, press “Restore all”.")
            result = text
            resultIsError = !failed.isEmpty
            ticked = []
            if fresh.error.isEmpty { show(fresh) }
            say(failed.isEmpty ? "Done." : "Not everything worked — see below.", warning: !failed.isEmpty)
        }
    }

    func restoreAll() {
        guard !busy, sameTV(), let det, let catalog, let rr = runner() else { return }
        let run = rr.0, ip = rr.1
        let pkgs = book.packages(det.key)
        let saved = book.anim(det.key)
        guard !pkgs.isEmpty || !saved.isEmpty else { say("FlingPort hasn't changed anything on this TV."); return }
        for p in pkgs { rowState[p] = (tr("waiting…"), true) }
        busy = true
        result = ""
        Task {
            var res: [TVTweaks.Result] = []
            for (i, p) in pkgs.enumerated() {
                say(trf("Enabling {i} of {n}: {pkg}…", ["i": "\(i + 1)", "n": "\(pkgs.count)", "pkg": p]))
                let r = await offPool { TVTweaks.enable(run, p) }
                res.append(r)
                rowState[p] = (tr(r.ok ? "✓ enabled" : "✗ failed"), r.ok)
            }
            let (animRes, fresh) = await offPool { () -> ([TVTweaks.Result], TVTweaks.Detection) in
                (saved.isEmpty ? [] : TVTweaks.animRestore(run, saved: saved), TVTweaks.detect(run, ip: ip, catalog: catalog))
            }
            busy = false
            let failed = res.filter { !$0.ok }
            book.drop(det.key, res.filter(\.ok).map(\.pkg))
            let animOK = !animRes.isEmpty && animRes.allSatisfy(\.ok)
            if animOK { book.clearAnim(det.key) }
            var text = trf("Turned back on: {ok} of {n}.", ["ok": "\(res.count - failed.count)", "n": "\(res.count)"])
            if !saved.isEmpty { text += " " + tr(animOK ? "Animations: as before." : "Animations: failed.") }
            if !failed.isEmpty { text += "\n" + tr("Failed:") + "\n" + failed.map { "✗ \($0.pkg) — \($0.msg.isEmpty ? "?" : $0.msg)" }.joined(separator: "\n") }
            result = text
            resultIsError = !failed.isEmpty || (!saved.isEmpty && !animOK)
            if fresh.error.isEmpty { show(fresh) }
            say("Done.")
        }
    }
}

struct TVTweaksView: View {
    @ObservedObject var model: TVTweaksModel
    @State private var confirmDisable = false
    /// The question is about just these ("Disable again"), not about what is ticked.
    @State private var only: [String]?
    @State private var confirmRestore = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(tr("Optimise TV")).font(.system(size: 18, weight: .bold))
                    warning
                    if let det = model.det { tvInfo(det) }
                    if !model.status.isEmpty {
                        Text(tr(model.status)).font(.system(size: 12))
                            .foregroundStyle(model.statusIsWarning ? Color.orange : Color.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if !model.result.isEmpty {
                        Text(model.result).font(.system(size: 12))
                            .foregroundStyle(model.resultIsError ? Color.red : Color.green)
                            .textSelection(.enabled)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let det = model.det {
                        if !model.back.isEmpty { backRow(model.back) }
                        ForEach(TVTweaks.Risk.allCases, id: \.self) { risk in
                            let offers = det.offers.filter { $0.tweak.risk == risk }
                            if !offers.isEmpty { group(risk, offers) }
                        }
                        Text(tr("Faster interface")).font(.system(size: 14, weight: .bold)).padding(.top, 4)
                        animRow(det)
                    }
                }
                .padding(18)
            }
            Divider()
            HStack(spacing: 8) {
                Button(tr("Check")) { model.check() }.disabled(model.busy)
                if model.busy { BusyMark() }
                Spacer()
                Button(tr("Restore all")) { confirmRestore = true }
                    .disabled(model.busy || model.changedCount == 0)
                Button(tr("Disable selected")) { only = nil; confirmDisable = true }
                    .disabled(model.busy || model.selectedCount == 0)
                    .keyboardShortcut(.defaultAction)
            }
            .padding(12)
        }
        .frame(minWidth: 520, minHeight: 480)
        .alert(trf("Disable on “{tv}”: {n}?", ["tv": model.det?.title ?? "", "n": "\(only?.count ?? model.selectedCount)"]),
               isPresented: $confirmDisable) {
            Button(tr("Yes, disable"), role: .destructive) { model.disable(only: only) }
            Button(tr("Cancel"), role: .cancel) {}
        } message: {
            Text(tr(TweakWords.warning) + "\n" + tr(TweakWords.disclaimer) + "\n\n" + model.confirmLines(only: only))
        }
        .alert(trf("Turn back on everything FlingPort changed on “{tv}” ({n})?",
                   ["tv": model.det?.title ?? "", "n": "\(model.changedCount)"]),
               isPresented: $confirmRestore) {
            Button(tr("Restore all")) { model.restoreAll() }
            Button(tr("Cancel"), role: .cancel) {}
        }
    }

    private var warning: some View {
        VStack(alignment: .leading, spacing: 4) {
            Label(tr("Warning"), systemImage: "exclamationmark.triangle.fill")
                .font(.system(size: 12.5, weight: .semibold)).foregroundStyle(.orange)
            Text(tr(TweakWords.warning))
            Text(tr(TweakWords.onlyDisables))
            Text(tr(TweakWords.disclaimer)).foregroundStyle(.secondary)
        }
        .font(.system(size: 11.5))
        .fixedSize(horizontal: false, vertical: true)
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.orange.opacity(0.1), in: RoundedRectangle(cornerRadius: 8))
    }

    private func tvInfo(_ det: TVTweaks.Detection) -> some View {
        let android = det.props["android"] ?? ""
        let parts = [det.title.isEmpty ? tr("Unknown TV") : det.title,
                     android.isEmpty ? "" : "Android " + android, det.props["device"] ?? ""]
        let profiles = det.vendors.map { tr(model.catalog?.vendorTitle($0) ?? $0) }.joined(separator: ", ")
        return VStack(alignment: .leading, spacing: 3) {
            Text(parts.filter { !$0.isEmpty }.joined(separator: " · ")).font(.system(size: 13, weight: .semibold))
            if !profiles.isEmpty { Text(tr("Profiles: ") + profiles).font(.system(size: 11.5)).foregroundStyle(.secondary) }
            if det.fireOS {
                Text(tr(TweakWords.fireOS)).font(.system(size: 11.5)).foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if model.back.isEmpty {
                Text(tr("After a firmware update the TV may turn apps back on — disable them again."))
                    .font(.system(size: 11.5)).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// After a firmware update: what is on again, and one button to switch it off again.
    private func backRow(_ back: [TVTweaks.Offer]) -> some View {
        HStack(spacing: 10) {
            Text(trf("The TV turned back on: {names}", ["names": back.map(\.tweak.name).joined(separator: ", ")]))
                .font(.system(size: 12, weight: .semibold))
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            Button(tr("Disable again")) { only = back.map(\.pkg); confirmDisable = true }
                .fixedSize().disabled(model.busy)
        }
        .padding(10)
        .background(Color.orange.opacity(0.12), in: RoundedRectangle(cornerRadius: 8))
    }

    private func riskColor(_ r: TVTweaks.Risk) -> Color {
        switch r {
        case .safe: return .green
        case .caution: return .orange
        case .expert: return .red
        }
    }

    private func group(_ risk: TVTweaks.Risk, _ offers: [TVTweaks.Offer]) -> some View {
        let mine = model.mine()
        let open = risk != .expert || model.showExpert
        return VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(tr(TweakWords.riskWord(risk)) + " · \(offers.count)")
                    .font(.system(size: 14, weight: .bold)).foregroundStyle(riskColor(risk))
                Spacer()
                if risk == .safe, offers.contains(where: { !$0.disabled }) {
                    Button(tr("Select all")) { model.tickAll(offers) }
                        .controlSize(.small).disabled(model.busy)
                        .accessibilityLabel(tr("Safe") + ": " + tr("Select all"))
                }
                if risk == .expert {
                    Button(tr(model.showExpert ? "Hide" : "Show")) { model.showExpert.toggle() }
                        .controlSize(.small)
                }
            }
            if open {
                Text(tr(TweakWords.riskHint(risk))).font(.system(size: 11))
                    .foregroundStyle(risk == .expert ? Color.red : Color.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                ForEach(offers, id: \.pkg) { o in row(o, mine: mine.contains(o.pkg)) }
            }
        }
        .padding(.top, 4)
    }

    private func row(_ o: TVTweaks.Offer, mine: Bool) -> some View {
        var tag: (String, Color)?
        if let st = model.rowState[o.pkg] {
            tag = (st.0, st.1 ? Color.green : Color.red)
        } else if o.disabled {
            tag = mine ? (tr("disabled by FlingPort"), Color.green) : (tr("already off"), Color.secondary)
        }
        return HStack(alignment: .top, spacing: 10) {
            Toggle(o.tweak.name, isOn: Binding(get: { model.ticked.contains(o.pkg) },
                                     set: { on in if on { model.ticked.insert(o.pkg) } else { model.ticked.remove(o.pkg) } }))
                .toggleStyle(.checkbox).labelsHidden()
                .disabled(o.disabled || model.busy)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 8) {
                    Text(o.tweak.name).font(.system(size: 12.5, weight: .semibold))
                    Spacer()
                    if let tag { Text(tag.0).font(.system(size: 11, weight: .semibold)).foregroundStyle(tag.1) }
                }
                Text(o.pkg + (o.tweak.tvs > 0 ? " · " + trf("disabled on {n} TVs", ["n": "\(o.tweak.tvs)"]) : ""))
                    .font(.system(size: 10.5, design: .monospaced)).foregroundStyle(.secondary).textSelection(.enabled)
                Text(Lang.isRussian ? o.tweak.ru : o.tweak.en).font(.system(size: 11.5))
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(10)
        .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 8))
    }

    private func animRow(_ det: TVTweaks.Detection) -> some View {
        let saved = !model.book.anim(det.key).isEmpty
        let now = TVTweaks.animKeys.map { k -> String in
            let v = det.anim[k] ?? "null"
            return tr(TweakWords.animWord(k)) + " " + (v == "null" ? "1" : v)
        }.joined(separator: ", ")
        return HStack(alignment: .top, spacing: 10) {
            Toggle(tr("Faster animations (×0.5)"), isOn: $model.animTicked).toggleStyle(.checkbox).labelsHidden()
                .disabled(det.animFast || model.busy)
            VStack(alignment: .leading, spacing: 2) {
                HStack {
                    Text(tr("Faster animations (×0.5)")).font(.system(size: 12.5, weight: .semibold))
                    Spacer()
                    if det.animFast {
                        Text(tr(saved ? "changed by FlingPort" : "already 0.5"))
                            .font(.system(size: 11, weight: .semibold)).foregroundStyle(saved ? Color.green : Color.secondary)
                    }
                }
                Text(tr("Window, transition and UI animations take half as long. Now: ") + now
                     + tr(". FlingPort keeps the old values and puts them back with “Restore all”."))
                    .font(.system(size: 11.5)).fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(10)
        .background(Color.primary.opacity(0.04), in: RoundedRectangle(cornerRadius: 8))
    }
}

/// The window's longer texts (English source; Russian in TVTweaksL10n.swift).
enum TweakWords {
    static let warning = "FlingPort hasn't been tested on this TV; things may break. “Restore all” undoes any change."
    static let disclaimer = "You make all changes at your own risk. FlingPort and its authors accept no liability for the consequences of anything you do to your TV, including malfunctions and lost features."
    static let onlyDisables = "FlingPort only disables apps (pm disable-user) — it uninstalls nothing and wipes no data. It changes nothing by itself: only what you choose."
    static let fireOS = "This is Fire OS (Amazon), not Google TV. Some Amazon services are protected and won't disable, and a Fire OS update may turn disabled apps back on."

    static func riskWord(_ r: TVTweaks.Risk) -> String {
        switch r {
        case .safe: return "Safe"
        case .caution: return "Caution"
        case .expert: return "Expert"
        }
    }

    static func riskHint(_ r: TVTweaks.Risk) -> String {
        switch r {
        case .safe: return "Ads, promos, telemetry and demo modes: what you use keeps working."
        case .caution: return "Some feature goes away — the description says which."
        case .expert: return "System parts some TVs rely on. Only if you know what you are doing."
        }
    }

    static func animWord(_ key: String) -> String {
        switch key {
        case "window_animation_scale": return "windows"
        case "transition_animation_scale": return "transitions"
        default: return "animator"
        }
    }
}
