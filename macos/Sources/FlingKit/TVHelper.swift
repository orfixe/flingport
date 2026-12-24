// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (desktop "Помощник на ТВ" / conf `tv_helper`): what FlingPort puts on the TV over ADB, and
/// only after the person said yes — Fling Agent (TVAgent) and the one-off icon reader (TVIcons).
/// With it the app tiles show the TV's own names and icons, "Add an app" lists every
/// app on the TV, tiles open apps by their launcher entry, and the "⋯" menu can dim the picture.
@MainActor
public final class TVHelper: ObservableObject {
    public enum Consent: String, Sendable { case yes, no }
    static let consentKey = "tvHelper", answersKey = "tvHelperTVs", whoKey = "tvHelperWho", hadKey = "tvHelperHad", oneAnswerKey = "tvHelperWasOneAnswer"

    @Published public private(set) var consent: Consent?
    /// Up to 1.0.0 one yes was for the names and for Fling Agent on every TV: where it is, it goes on being used and updated.
    private let wasOneYes: Bool
    /// `consent` is about reading the TV's apps, their names and icons, over ADB; this, about Fling Agent on each TV (by address): asked once, and only where it isn't yet.
    @Published private(set) var answers: [String: Bool] = [:]
    /// Which TV answered at that address: a router gives an address to another TV, and a TV another address.
    private var who: [String: TVIdentity] = [:]
    /// Fling Agent was seen there (by the same key as the answer). Gone since: somebody removed it, and it isn't put there unasked.
    private var had: Set<String> = []
    /// What is known of the TV at an address (AppState.knownIdentity).
    public var identity: ((String) -> TVIdentity)?
    @Published private var absent: Set<String> = []
    /// Bumped when names or icons arrive, so the tiles redraw.
    @Published public private(set) var revision = 0
    /// The apps the TV's launcher lists (packages, in its order), read once per TV per run.
    @Published public private(set) var tvApps: [String] = []
    /// The dimming level the agent reported last.
    @Published public private(set) var dimLevel = 0
    @Published public private(set) var working = false

    public let icons: TVIconStore
    /// A line for the panel (English; the panel translates).
    public var onMessage: ((String) -> Void)?

    /// The TV is being watched from here (LIVE, a cast): no install now.
    public var watching: (() -> Bool)?
    var now: () -> Date = Date.init
    var agentPause: Duration = .seconds(600)
    private var agentLater: Task<Void, Never>?

    private let adb: ADBController
    private let defaults: UserDefaults
    private let resource: (String, String) -> String?
    private var links: [String: TVAgentLink] = [:]
    private var ensured: Set<String> = []
    /// The TVs being set up right now.
    private var settingUp: Set<String> = []
    /// Of these, the ones the person asked for meanwhile.
    private var askedMeanwhile: Set<String> = []
    private var listed: [String: [String]] = [:]
    /// When a TV's agent last gave no answer; its link is tried again a minute later.
    private var silentAt: [String: Date] = [:]
    static let silentRetry: TimeInterval = 60
    /// The tiles' apps as told last.
    private var wanted: [String] = []
    private var again = false
    /// Apps a TV was asked for and has no icon of.
    private var noIcon: [String: Set<String>] = [:]
    private var retry: Task<Void, Never>?
    private var tries = 0
    private let pauses: [Duration]
    static let standardPauses: [Duration] = [.seconds(15), .seconds(60), .seconds(300), .seconds(900)]

    public convenience init(adb: ADBController, defaults: UserDefaults = .standard, icons: TVIconStore = .standard,
                            resource: @escaping (String, String) -> String? = { Bundle.main.path(forResource: $0, ofType: $1) }) {
        self.init(adb: adb, defaults: defaults, icons: icons, resource: resource, pauses: Self.standardPauses)
    }

    init(adb: ADBController, defaults: UserDefaults, icons: TVIconStore, resource: @escaping (String, String) -> String?,
         pauses: [Duration]) {
        self.pauses = pauses
        self.adb = adb
        self.defaults = defaults
        self.icons = icons
        self.resource = resource
        self.consent = defaults.string(forKey: Self.consentKey).flatMap(Consent.init(rawValue:))
        answers = defaults.dictionary(forKey: Self.answersKey) as? [String: Bool] ?? [:]
        who = (defaults.dictionary(forKey: Self.whoKey) as? [String: [String: [String]]] ?? [:])
            .mapValues { TVIdentity(macs: $0["macs"] ?? [], cast: $0["cast"]?.first, serial: $0["serial"]?.first) }
        had = Set(defaults.stringArray(forKey: Self.hadKey) ?? [])
        // looked at once: a yes to the names given later isn't one to Fling Agent
        if defaults.object(forKey: Self.oneAnswerKey) == nil {
            defaults.set(defaults.string(forKey: Self.consentKey) == Consent.yes.rawValue, forKey: Self.oneAnswerKey)
        }
        wasOneYes = defaults.bool(forKey: Self.oneAnswerKey)
    }

    /// The names and icons; Fling Agent is another answer.
    public func setConsent(_ yes: Bool, favorites: [String] = []) {
        consent = yes ? .yes : .no
        defaults.set(consent?.rawValue, forKey: Self.consentKey)
        if yes { Task { await connected(favorites: favorites) } }
    }

    private func answer(_ ip: String, _ yes: Bool) {
        if yes, absent.remove(ip) != nil { ensured.remove(ip) }
        if let old = key(ip), old != ip { forget(old) } else if key(ip) == nil { forget(ip) }
        noteWho(ip)
        guard answers[ip] != yes else { return }
        answers[ip] = yes
        defaults.set(answers, forKey: Self.answersKey)
    }

    /// The address this TV's answer is kept under: its own, unless another TV has it now, else the one it had before.
    private func key(_ ip: String) -> String? {
        let now = identity?(ip) ?? TVIdentity()
        if answers[ip] != nil, who[ip]?.same(now) != false { return ip }
        return answers.keys.first { $0 != ip && who[$0]?.same(now) == true }
    }
    private func said(_ ip: String) -> Bool? { key(ip).flatMap { answers[$0] } }

    private func forget(_ key: String) {
        answers[key] = nil; who[key] = nil
        if had.remove(key) != nil { defaults.set(had.sorted(), forKey: Self.hadKey) }
    }
    private func noteWho(_ ip: String) {
        guard let now = identity?(ip), now.isKnown, who[ip] != now else { return }
        who[ip] = now
        defaults.set(who.mapValues { w -> [String: [String]] in
            ["macs": w.macs.sorted(), "cast": [w.cast].compactMap { $0 }, "serial": [w.serial].compactMap { $0 }]
        }, forKey: Self.whoKey)
    }
    private func noteHad(_ ip: String) {
        let k = key(ip) ?? ip
        if k == ip { noteWho(ip) }
        if had.insert(k).inserted { defaults.set(had.sorted(), forKey: Self.hadKey) }
    }

    /// Fling Agent may be used and updated on this TV.
    private func usesAgent(_ ip: String) -> Bool { said(ip) ?? wasOneYes }

    /// The panel may offer Fling Agent for this TV: never answered, and it isn't there.
    public func offers(_ ip: String?) -> Bool {
        guard let ip else { return false }
        return said(ip) == nil && absent.contains(ip)
    }
    /// "Not needed": for this TV, for good. Its settings still have "Install".
    public func decline(_ ip: String) { answer(ip, false) }

    /// Takes Fling Agent off the TV, the dimming first (its layer would stay until the program ends). nil: gone; else why not.
    public func removeAgent() async -> String? {
        guard let cc = adb.connectedClient else { return TVHelperText.noADB }
        let c = cc.client, ip = cc.ip, link = linkFor(ip, c)
        answer(ip, false)            // at once: should the TV refuse, and the person remove it there, it doesn't come back
        let why = await offPool(.userInitiated) { () -> String? in
            if link.alive || link.open(), link.answering() { _ = try? link.dim(0) }
            link.close()
            guard let r = try? c.shell(ip, "pm uninstall \(TVAgent.package)", timeout: 40), !r.timedOut else { return TVHelperText.noRemoval }
            if r.stdout.contains("Success") { return nil }
            // gone already, or the TV said no: what counts is whether it is there
            guard let look = try? c.shell(ip, "dumpsys package \(TVAgent.package) | grep -m1 versionCode=", timeout: 12), !look.timedOut,
                  look.exitCode == 0 || (look.exitCode == 1 && look.stderr.isEmpty) else { return TVHelperText.noRemoval }
            return TVAgent.installedCode(look.stdout) == 0 ? nil : TVHelperText.noRemoval
        }
        if why == nil {
            absent.insert(ip)
            silentAt[ip] = nil
            if adb.ip == ip { dimLevel = 0 }
            revision += 1
        }
        return why
    }

    /// The TV's own name for this app, read before; nil if not known.
    public func label(_ package: String) -> String? { package.isEmpty ? nil : icons.label(package) }
    public func iconURL(_ package: String) -> URL? { package.isEmpty ? nil : icons.iconURL(package) }

    /// ADB is connected, the tiles changed or the person just said yes: names and icons of the tiles, the TV's app
    /// list, then the agent. The icons don't need the agent, so they don't wait for it. What is still missing is asked
    /// for again, with growing pauses, while the TV stays connected.
    /// `asked`: the person wants the agent now.
    public func connected(favorites: [String], asked: Bool = false) async {
        wanted = favorites
        guard let cc = adb.connectedClient else { return }
        retry?.cancel()
        retry = nil
        tries = 0
        if let list = listed[cc.ip] { tvApps = list }
        await readIcons()
        await setUpAgent(asked: asked)
    }

    private func readIcons() async {
        // the TV being read may be the one before, or the tiles have changed since: once more at its end
        if working { again = true; return }
        working = true
        defer { working = false }
        repeat {
            again = false
            guard consent == .yes, let cc = adb.connectedClient else { return }
            let c = cc.client, ip = cc.ip, needList = listed[ip] == nil
            let missing = icons.missing(wanted).filter { !(noIcon[ip]?.contains($0) ?? false) }
            guard needList || !missing.isEmpty else { continue }
            guard let dex = resource(TVIcons.dexName, "dex") else {
                ATVLog.shared.log("icons", "tv-icons.dex is missing from this FlingPort")
                return
            }
            let store = icons
            let (apps, unknown, problems) = await offPool(.utility) { () -> ([String]?, [String], [String]) in
                var apps: [String]?, unknown: [String] = [], problems: [String] = []
                func read(_ what: String, _ body: () throws -> TVIcons.Reading) -> TVIcons.Reading? {
                    do {
                        let r = try body()
                        if store.save(r.entries).count < r.entries.count { problems.append("\(what): the icons can't be saved on this Mac") }
                        if let p = r.problem { problems.append("\(what): \(p)") }
                        return r
                    } catch {
                        problems.append("\(what): \(error)")
                        return nil
                    }
                }
                if needList, let r = read("the app list", { try TVIcons.allApps(ip: ip, adb: c, dex: dex) }) {
                    if r.problem == nil, !r.entries.isEmpty { apps = r.entries.map(\.package) }
                    else if r.problem == nil { problems.append("the app list: empty") }
                }
                let still = store.missing(missing)
                if !still.isEmpty, let r = read("the tiles", { try TVIcons.fetch(still, ip: ip, adb: c, dex: dex) }), r.problem == nil {
                    unknown = still.filter { p in !r.entries.contains { $0.package == p } }
                }
                return (apps, unknown, problems)
            }
            if let apps {
                listed[ip] = apps
                if adb.ip == ip { tvApps = apps }
            }
            // it was asked and has none for them (not installed): not asked again in this run
            if !unknown.isEmpty { noIcon[ip, default: []].formUnion(unknown) }
            revision += 1
            for p in problems { ATVLog.shared.log("icons", "\(ip): \(p)") }
            if !problems.isEmpty, adb.ip == ip, !again { later(ip) }
        } while again
    }

    private func later(_ ip: String) {
        let pause = pauses[min(tries, pauses.count - 1)]
        tries += 1
        retry?.cancel()
        retry = Task { [weak self] in
            try? await Task.sleep(for: pause)
            // the link dropped, or another TV: `connected` starts over when it is up
            guard !Task.isCancelled, let self, self.adb.connectedClient?.ip == ip else { return }
            await self.readIcons()
        }
    }

    /// Each TV is set up once per run: a refused install never loops. One that was refused, or whose question on the TV
    /// nobody answered, isn't asked again for a day, also after a restart and by a FlingPort with the same agent.
    /// Nothing is installed while somebody watches: tried again later.
    private func setUpAgent(asked: Bool = false) async {
        guard let cc = adb.connectedClient else { return }
        if asked, settingUp.contains(cc.ip) { askedMeanwhile.insert(cc.ip) }
        guard ensured.insert(cc.ip).inserted else { return }
        let c = cc.client, ip = cc.ip
        let apk = resource(TVAgent.apkName, "apk")
        let link = linkFor(ip, c)
        let refused = !asked && refusedLately(ip), free = asked || !(refused || watching?() == true)
        let mayAdd = asked || (said(ip) == true && !(key(ip).map(had.contains) ?? false)), uses = asked || usesAgent(ip)
        settingUp.insert(ip)
        let (outcome, dim) = await offPool(.utility) { () -> (TVAgent.Outcome, Int?) in
            let r = TVAgent.ensure(ip: ip, adb: c, apk: apk, mayAdd: mayAdd, mayUse: uses) {
                guard free, !asked else { return free }
                let state = c.nowPlaying(ip: ip)?.state
                return state != .playing && state != .buffering
            }
            guard uses else { return (r, nil) }
            link.close()                           // a new agent: open the link afresh
            var dim: Int?
            if (link.alive || link.open()), link.hello?.has("dim") == true { dim = try? link.dim() }
            return (r, dim)
        }
        settingUp.remove(ip)
        let pressed = askedMeanwhile.remove(ip) != nil
        if let dim, adb.ip == ip { dimLevel = dim }
        silentAt[ip] = nil                         // a fresh agent: try its link at once
        revision += 1
        switch outcome {
        case .ok: noteRefusal(ip, false); absent.remove(ip); noteHad(ip)
        case .absent where pressed && adb.connectedClient?.ip == ip, .present where pressed && adb.connectedClient?.ip == ip:
            ensured.remove(ip)
            await setUpAgent(asked: true)
        case .absent:
            absent.insert(ip)
            if said(ip) == true { answer(ip, false) }          // removed on the TV itself: that is an answer too; Settings has "Install"
        case .present: break
        case .later where pressed && adb.connectedClient?.ip == ip:
            ensured.remove(ip)
            await setUpAgent(asked: true)
        case .later where refused: ensured.remove(ip)          // the next connection looks at the day's pause again
        case .later, .unknown:
            ATVLog.shared.log("agent", "\(ip): \(outcome == .later ? "not now" : "the TV didn't say which agent it has")")
            ensured.remove(ip)
            guard adb.ip == ip else { return }                 // the chosen TV's own next try stays
            agentLater?.cancel()
            agentLater = Task { [weak self, agentPause] in
                try? await Task.sleep(for: agentPause)
                guard !Task.isCancelled, let self, self.adb.connectedClient?.ip == ip else { return }
                await self.setUpAgent()
            }
        case .failed(let why, let decided):
            ATVLog.shared.log("agent", "\(ip): \(why)")
            if decided { noteRefusal(ip, true); ensured.remove(ip) }
            onMessage?(TVHelperText.agentFailed(why))
        }
    }

    static let refusedKey = "tvHelperRefused"
    static let refusedPause: TimeInterval = 24 * 3600

    /// "ip agent-code" → when. Another agent version is asked about afresh.
    private func refusedLately(_ ip: String) -> Bool {
        guard let at = (defaults.dictionary(forKey: Self.refusedKey) as? [String: Double])?["\(ip) \(TVAgent.versionCode)"] else { return false }
        return (0..<Self.refusedPause).contains(now().timeIntervalSince1970 - at)
    }

    private func noteRefusal(_ ip: String, _ yes: Bool) {
        let all = (defaults.dictionary(forKey: Self.refusedKey) as? [String: Double]) ?? [:]
        var kept = all.filter { (0..<Self.refusedPause).contains(now().timeIntervalSince1970 - $0.value) }
        kept["\(ip) \(TVAgent.versionCode)"] = yes ? now().timeIntervalSince1970 : nil
        if kept != all { defaults.set(kept, forKey: Self.refusedKey) }
    }

    /// "TV details": asked each time. Throws the TV's own words; nil without ADB. Without the person's yes to the helper
    /// nothing is put on the TV, and only what ADB itself says is there.
    public func report() async throws -> TVReport? {
        guard let cc = adb.connectedClient else { return nil }
        let c = cc.client, ip = cc.ip
        let dex = consent == .yes ? resource(TVIcons.dexName, "dex") : nil
        let link = linkFor(ip, c)
        return try await offPool(.userInitiated) { () throws -> TVReport in
            let details = try TVDetails.read(ip: ip, adb: c, dex: dex)
            let front = c.frontApp(ip: ip) != nil
            guard let r = try? c.shell(ip, "dumpsys package \(TVAgent.package) | grep -m1 versionCode=", timeout: 8), !r.timedOut,
                  r.exitCode <= 1, r.exitCode >= 0, r.stderr.isEmpty else {        // grep's 1: not there
                return TVReport(details: details, agent: nil, agentIsOld: false, appInFront: front)
            }
            let code = TVAgent.installedCode(r.stdout)
            guard code > 0 else { return TVReport(details: details, agent: .missing, agentIsOld: false, appInFront: front) }
            var agent = TVReport.Agent.silent
            if link.alive || link.open(), let h = try? link.health() { agent = TVReport.agent(h) }
            return TVReport(details: details, agent: agent, agentIsOld: code < TVAgent.versionCode, appInFront: front)
        }
    }

    /// How the agent is, for its card (WidgetAgent.swift); nil: no ADB, or the TV didn't say. Installs nothing.
    public func agentLook(fresh: Bool = false) async -> AgentLook? {
        guard let cc = adb.connectedClient else { return nil }
        let c = cc.client, ip = cc.ip
        let link = linkFor(ip, c)
        let look = await offPool(.userInitiated) { () -> AgentLook? in
            guard let r = try? c.shell(ip, "dumpsys package \(TVAgent.package) | grep -m1 versionCode=", timeout: 8), !r.timedOut,
                  r.exitCode <= 1, r.exitCode >= 0, r.stderr.isEmpty else { return nil }        // grep's 1: not there
            let code = TVAgent.installedCode(r.stdout)
            guard code > 0 else { return AgentLook(.missing) }
            var out = AgentLook(code < TVAgent.versionCode ? .old : .silent, code: code)
            guard link.alive || link.open(), link.answering() else { return out }
            if out.state == .silent { out.state = .ok }
            if let h = try? link.health(fresh: fresh) {
                if case .problems(let p) = TVReport.agent(h) { out.problems = p }
                out.facts = AgentLook.facts(h.values)
            }
            if link.hello?.has("dim") == true { out.dims = true; out.dim = try? link.dim() }
            return out
        }
        if let d = look?.dim, adb.ip == ip { dimLevel = d }
        return look
    }

    /// The card's "Free up memory": what it freed; nil: no ADB, or the TV didn't get to the end.
    public func cleanTV() async -> AgentClean? {
        guard let cc = adb.connectedClient else { return nil }
        let c = cc.client, ip = cc.ip
        return await offPool(.userInitiated) {
            guard let r = try? c.shell(ip, AgentClean.command, timeout: 90), !r.timedOut else { return nil }
            return AgentClean(r.stdout)
        }
    }

    /// The card's "Install", "Update" and "Start": pressing it is the person's yes to Fling Agent on this TV, and to nothing else.
    public func bringAgent(favorites: [String]) async {
        if let ip = adb.connectedClient?.ip, !settingUp.contains(ip) { ensured.remove(ip) }    // not two installs at once
        if let ip = adb.connectedClient?.ip { answer(ip, true) }
        await setUpAgent(asked: true)
        Task { await connected(favorites: favorites) }        // the names and icons, which don't keep the card waiting
    }

    /// "Install / Update Fling Agent": the person asks, so a TV already set up in this run is set up again.
    public func installAgent(favorites: [String]) {
        Task { await bringAgent(favorites: favorites) }
    }

    /// The panel's TV changed.
    public func tvChanged(ip: String?) {
        tvApps = ip.flatMap { listed[$0] } ?? []
        dimLevel = 0
        agentLater?.cancel()
        retry?.cancel()
        retry = nil
    }

    public enum Launch: Equatable, Sendable {
        /// Opened, or the agent said why not (shown).
        case done
        /// The agent found no such app: the caller asks the TV exactly (`pm path`) and says it.
        case missing
        /// No agent link: the caller uses the remote instead.
        case noAgent
    }

    /// Opens an app through the agent.
    public func launch(_ package: String, name: String) async -> Launch {
        guard TVIcons.isPackage(package), let cc = adb.connectedClient, usesAgent(cc.ip) else { return .noAgent }
        let c = cc.client, ip = cc.ip
        if let at = silentAt[ip], Date().timeIntervalSince(at) < Self.silentRetry, adb.upSince[ip].map({ $0 < at }) ?? true { return .noAgent }
        let link = linkFor(ip, c)
        let why = await offPool(.userInitiated) { () -> String? in
            if !link.alive && !link.open() { return "silent" }
            guard link.hello?.has("launch") == true else { return "closed" }
            guard link.answering() else { return "silent" }      // frozen by the TV: the remote opens it now
            return link.launch(package: package)
        }
        switch why {
        case nil: silentAt[ip] = nil; return .done
        case "missing"?: return .missing
        case "silent"?: silentAt[ip] = Date(); return .noAgent
        default: return .noAgent
        }
    }

    /// Dims the picture: 0 = off, up to 80 %. The level now in force, nil when it didn't work (said in the panel).
    @discardableResult
    public func setDim(_ level: Int) async -> Int? {
        let ip = adb.ip
        switch await putDim(level) {
        case .success(let now): return now
        case .failure(let why):
            if adb.ip == ip { onMessage?(why == .overlay ? TVHelperText.noOverlay : why == .noway ? TVHelperText.noADB : TVHelperText.dimNeedsAgent) }
            return nil
        }
    }

    /// The same without a word, for the cards. ADB that went is connected again once, by the same press; a right to
    /// draw that the TV took back is given again once. The level is asked again after the layer had time to appear.
    public func putDim(_ level: Int) async -> Result<Int, AgentWidgetProvider.DimFailure> {
        guard let ip = adb.ip else { return .failure(.noway) }
        var again = false, granted = false
        if adb.connectedClient == nil {
            again = true
            guard await adb.linkAgain() else { return .failure(.noway) }
        }
        while true {
            guard let cc = adb.connectedClient, cc.ip == ip else { return .failure(.noway) }
            let c = cc.client, link = linkFor(ip, c), pause = Self.dimSettles
            let r = await offPool(.userInitiated) { () -> Result<Int, TVAgentLink.Failure> in
                if !link.alive && !link.open() { return .failure(.closed) }
                guard link.hello?.has("dim") == true else { return .failure(.agent("old")) }
                do {
                    let said = try link.dim(level)
                    guard level > 0, said == level else { return .success(said) }
                    Thread.sleep(forTimeInterval: pause)
                    return .success((try? link.dim()) ?? said)
                } catch let f as TVAgentLink.Failure { return .failure(f) } catch { return .failure(.closed) }
            }
            switch r {
            case .success(let now):
                if adb.ip == ip { dimLevel = now }                 // another TV is chosen by now: not its level
                return .success(now)
            case .failure(.closed) where !again:                   // a level sent twice is the same level
                again = true
                guard adb.ip == ip, await adb.linkAgain() else { return .failure(.noway) }
            case .failure(.agent("overlay")):
                guard !granted, adb.ip == ip else { return .failure(.overlay) }
                granted = true
                _ = await offPool(.userInitiated) { try? c.shell(ip, "appops set \(TVAgent.package) SYSTEM_ALERT_WINDOW allow", timeout: 12) }
            case .failure: return .failure(.failed)
            }
        }
    }
    static let dimSettles: TimeInterval = 0.4

    private func linkFor(_ ip: String, _ c: ADBClient) -> TVAgentLink {
        if let l = links[ip] { return l }
        let l = TVAgentLink(ip: ip, adb: c)
        links[ip] = l
        return l
    }
}

/// The helper's lines, in one place for L10n (wording of desktop fling_remote.py / fling_tvagent.py).
public enum TVHelperText {
    public static let dimNeedsAgent = "Dimming works through Fling Agent on the TV — ADB is needed."
    public static let noADB = "ADB isn't connected. Turn on network debugging on the TV and connect ADB first."
    public static let noOverlay = "The TV didn't let Fling Agent draw over other apps."
    public static let noRemoval = "The TV didn't remove Fling Agent. Remove it in the TV's settings, under Apps."
    public static func notInstalled(_ name: String) -> String { name + " isn't installed on the TV." }
    public static func agentFailed(_ why: String) -> String { "Fling Agent didn't install: " + why }
}
