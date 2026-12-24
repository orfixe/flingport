// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Combine

/// The scene steps whose code lives in the app (PortServices, ADB, LIVE), set by it at start:
/// the functions the panel calls by hand.
public struct SceneActions {
    public var castTab: (@MainActor () async -> Void)?
    public var castClipboard: (@MainActor () async -> Void)?
    public var castLink: (@MainActor (String) async -> Void)?
    public var screenshot: (@MainActor () async -> Void)?
    public var openLive: (@MainActor () -> Void)?
    public init() {}
}

/// Port (Windows `fling_remote.Remote`): explicit Turn on / Turn off, the per-TV favourite
/// apps, scenes and the sleep timer — on top of AppState, over the Android TV Remote
/// session. One per AppState (`RemoteExtrasController.of(state)`); it outlives the panel,
/// so the sleep timer runs with the panel closed. No polling unless a timer or a scene runs.
@MainActor
public final class RemoteExtrasController: ObservableObject {
    public let state: AppState
    private let store: UserDefaults
    public var sceneActions = SceneActions()

    @Published public private(set) var scenes: [TVScene]
    /// Bumped when a favourites list is saved, so the grid redraws.
    @Published public private(set) var favoritesRevision = 0
    @Published public private(set) var sleepDeadline: Date?
    /// The last sleep timer ran out and turned off the TV that is still the chosen one. False again with
    /// a new timer, a cancelled one, "Turn on" from FlingPort and another TV.
    @Published public private(set) var sleepFired = false
    @Published public private(set) var runningScene: String?

    /// The TV the sleep timer is for. Followed when the router gives it a new
    /// address; choosing another TV cancels the timer.
    private var sleepTV: DeviceInfo?
    /// What that TV says it is: at a new address it is followed only by this.
    private var sleepID = TVIdentity()
    private var firedTV: DeviceInfo?
    private var sleepTask: Task<Void, Never>?
    /// The timer's clock: it runs on while the Mac sleeps and isn't moved by setting the time (the tests' to change).
    var uptime: () -> TimeInterval = { TimeInterval(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)) / 1e9 }
    var sleepCheck: TimeInterval = 30
    private var sceneTask: Task<Void, Never>?
    private var deviceSink: AnyCancellable?

    private static var instances: [ObjectIdentifier: RemoteExtrasController] = [:]

    public static func of(_ state: AppState) -> RemoteExtrasController {
        if let c = instances[ObjectIdentifier(state)] { return c }
        let c = RemoteExtrasController(state: state)
        instances[ObjectIdentifier(state)] = c
        return c
    }

    public init(state: AppState, store: UserDefaults = .standard) {
        self.state = state
        self.store = store
        self.scenes = SceneStore.load(from: store)
        FavoriteApps.migrate(store)
        // a timer set for one TV must not turn off another one
        deviceSink = state.$selectedDevice.removeDuplicates().sink { [weak self] device in
            guard let self else { return }
            if let off = self.firedTV {
                if self.state.isSameTV(device, as: off) { self.firedTV = device ?? off } else { self.clearFired() }
            }
            guard self.sleepDeadline != nil, let timerTV = self.sleepTV else { return }
            if self.follows(device, timerTV) {
                self.sleepTV = device
                return
            }
            self.setSleep(minutes: nil)
            self.state.lastError = "Sleep timer cancelled: another TV was selected."
        }
    }

    /// The timer's TV, wherever the router put it: by its own ids when it has any, never on a guess; without them as `isSameTV`.
    private func follows(_ device: DeviceInfo?, _ tv: DeviceInfo) -> Bool {
        guard let device, sleepID.isKnown else { return state.isSameTV(device, as: tv) }
        let same = sleepID.same(state.identity(ip: device.ip))
        return device.ip == tv.ip ? same != false : same == true
    }

    /// There is no "off" for the chosen TV (Kodi, a DLNA player, a Chromecast): no timer either.
    public var neverTurnsOff: Bool { state.selectedDevice != nil && state.tvProfile(adb: state.adbTo())[.off] == .no }

    // MARK: - TV identity

    /// Per-TV settings are kept under the TV's name: it survives a new IP from the router.
    public var tvID: String { state.selectedDevice?.name ?? state.selectedDevice?.ip ?? "" }

    // MARK: - power

    /// POWER toggles, so it is sent only when the TV itself has reported the opposite state
    /// (asked first when unknown: `knownTVPower`); otherwise the one-way WAKEUP / SLEEP keys,
    /// over ADB when it is connected (Google TV ignores them over the remote protocol, ADB not).
    /// Unpaired: Cast wakes the TV.
    @discardableResult
    public func turnOn() async -> Bool {
        clearFired()
        // A Roku's "ready" only says the last request was answered — it may be off since; its
        // "on" is a one-way key, safe to send to a TV that is on.
        if state.isNetTVSelected, let hub = state.netTV, hub.selected?.kind == .roku { hub.powerOn(); return true }
        let tv = state.selectedDevice
        if state.tvPaired {
            let isOn = await state.knownTVPower()
            guard state.isSameTV(state.selectedDevice, as: tv) else { return false }     // another TV was chosen while it was asked
            switch isOn {
            case true?: break
            case false?: await state.pressPowerKey()
            case nil: await oneWay(TVKey.wakeUp)
            }
            return true
        }
        if await state.adbKey?(TVKey.wakeUp) == true { return true }
        guard state.isSameTV(state.selectedDevice, as: tv) else { return false }
        await state.wakeTV()
        return state.selectedDevice != nil
    }

    /// SLEEP / WAKEUP: over ADB when it is connected, else over the remote.
    @discardableResult
    private func oneWay(_ code: Int32) async -> Bool {
        let tv = state.selectedDevice
        if await state.adbKey?(code) == true { return true }
        guard state.isSameTV(state.selectedDevice, as: tv) else { return false }
        return await state.pressTVKey(code)
    }

    @discardableResult
    public func turnOff() async -> Bool { await sendOff() != .failed }

    /// What became of an "off": `sent` also where the TV's kind gives no answer to wait for; `notSent`:
    /// nothing went and nothing is to be said (a Samsung that is off already, or that FlingPort isn't linked with).
    private enum Off { case sent, notSent, failed }

    private func sendOff() async -> Off {
        // LG / Roku / Philips / Panasonic: an "off" that never turns the TV back on
        if state.isNetTVSelected, let hub = state.netTV { return await hub.turnOff() ? .sent : .failed }
        // Samsung: its power key toggles — never turn on one that already sleeps
        if state.isSamsungSelected, let hub = state.samsung { return await hub.powerOff() ? .sent : .notSent }
        let tv = state.selectedDevice
        guard state.tvPaired else {
            if await state.adbKey?(TVKey.sleep) == true { return .sent }     // port: ADB obeys SLEEP
            guard state.isSameTV(state.selectedDevice, as: tv) else { return .notSent }
            state.lastError = "Can't turn the TV off: the remote isn't paired with it."
            return .failed
        }
        let isOn = await state.knownTVPower()
        guard state.isSameTV(state.selectedDevice, as: tv) else { return .notSent }     // never the TV chosen meanwhile
        switch isOn {
        case false?: break
        case true?: return await state.pressPowerKey() ? .sent : .failed
        case nil: return await oneWay(TVKey.sleep) ? .sent : .failed
        }
        return .sent
    }

    // MARK: - favourite apps

    /// Port: the apps the TV itself listed (ADB / Fling Agent), nil while unknown (FavoriteApps.shown).
    public var installedApps: Set<String>? {
        didSet {
            guard installedApps != oldValue else { return }
            // the TV lists an app it once said it hadn't: its tile is back for good
            for pkg in FavoriteApps.missing(tv: tvID, from: store).intersection(installedApps ?? []) {
                FavoriteApps.setMissing(pkg, false, tv: tvID, in: store)
            }
            favoritesRevision += 1
        }
    }

    /// The tiles shown: the person's set or the defaults, without apps the TV says it hasn't.
    /// Samsung, LG, Roku: the known apps of the TV's own list; nothing until it sent it.
    public var favorites: [FavoriteApp] {
        let own = state.tvOwnApps
        return FavoriteApps.shown(saved: FavoriteApps.saved(tv: tvID, from: store), installed: installedApps,
                                  seen: own == nil ? FavoriteApps.seen(tv: tvID, from: store) : [],
                                  fromTV: own.map { FavoriteApps.catalogTiles(fromTV: $0, knownIDs: state.tvOwnKnownIDs) },
                                  missing: FavoriteApps.missing(tv: tvID, from: store))
    }

    /// The TV said this app is open (remote only): a tile may follow (FavoriteApps.shown).
    public func sawOpen(_ package: String?) {
        guard let package, !tvID.isEmpty, FavoriteApps.sawOpen(package, tv: tvID, in: store) else { return }
        favoritesRevision += 1
    }

    /// nil restores the default set. Tiles hidden because the TV hasn't the app are kept.
    public func setFavorites(_ apps: [FavoriteApp]?) {
        var next = apps
        already = nil
        if let apps, let saved = FavoriteApps.saved(tv: tvID, from: store) {
            let apps = FavoriteApps.unique(apps)
            let shownIDs = Set(favorites.map(\.id)), nextIDs = Set(apps.map(\.id))
            let hidden = saved.filter { !shownIDs.contains($0.id) && !nextIDs.contains($0.id) }
            // the hidden ones are kept whole: what doesn't fit beside them is what was just added
            next = Array(apps.prefix(max(0, FavoriteApps.maxCount - hidden.count))) + hidden
        }
        FavoriteApps.save(next, tv: tvID, to: store)
        favoritesRevision += 1
    }

    /// The tiles anew from the TV's own apps (FavoriteApps.filled); tiles of apps it hasn't go for good.
    public func fillFavorites(listed: [String], label: (String) -> String?) {
        guard !listed.isEmpty, !tvID.isEmpty else { return }
        FavoriteApps.save(FavoriteApps.filled(favorites, listed: listed, label: label), tv: tvID, to: store)
        fillAnswered()
    }

    private var fillKey: String { "tilesFillAsked." + tvID }
    /// Offered once per TV, until answered; in "+" always.
    public func offersFill(listed: [String]) -> Bool {
        !tvID.isEmpty && !store.bool(forKey: fillKey) && FavoriteApps.offersFill(favorites, listed: listed)
    }
    public func fillAnswered() {
        store.set(true, forKey: fillKey)
        favoritesRevision += 1
    }

    /// The tile that was there when the same app was added again: the grid shows which.
    @Published public var already: FavoriteApp?

    @discardableResult
    public func addFavorite(_ app: FavoriteApp) -> Bool {
        already = nil
        if let had = FavoriteApps.same(app, in: favorites) { already = had; return false }
        // its tile is only hidden (the TV hadn't the app): it comes back with its name and place
        if let had = FavoriteApps.same(app, in: FavoriteApps.saved(tv: tvID, from: store) ?? []) {
            if !had.package.isEmpty { FavoriteApps.setMissing(had.package, false, tv: tvID, in: store) }
            favoritesRevision += 1
            if favorites.contains(where: { $0.id == had.id }) { return true }
            state.lastError = TVHelperText.notInstalled(had.name)
            return false
        }
        let apps = favorites
        // hidden tiles (the TV hasn't the app now) count too: they are kept
        if max(apps.count, FavoriteApps.saved(tv: tvID, from: store)?.count ?? 0) >= FavoriteApps.maxCount {
            state.lastError = "No more room — remove an app first."
            return false
        }
        // added by hand: the person says it is there now
        if !app.package.isEmpty { FavoriteApps.setMissing(app.package, false, tv: tvID, in: store) }
        guard let next = FavoriteApps.adding(app, to: apps) else { return false }
        setFavorites(next)
        return true
    }

    /// Port: `pm path` over ADB while it is connected to the selected Android TV (set by the app),
    /// nil without ADB.
    public var packagePresence: (@MainActor (String) async -> FavoriteApps.Presence)?

    /// `name`: the tile's label (the TV's own name for it, when known).
    public func launch(_ app: FavoriteApp, name: String? = nil) async {
        guard state.tvPaired else {
            state.lastError = "Apps open once the remote is paired with the TV."
            return
        }
        let tv = tvID
        if await state.openTVApp(app.tvApp) { return }
        guard tvID == tv else { return }
        await notOpened(app, name: name ?? app.name)
    }

    /// The app didn't open (or Fling Agent says the TV hasn't it). Only the TV's exact "no"
    /// (`FavoriteApps.presence(pmPath:)`) hides the tile; anything else keeps it.
    public func notOpened(_ app: FavoriteApp, name: String) async {
        let tv = tvID
        if !app.package.isEmpty, let check = packagePresence, await check(app.package) == .missing, tvID == tv {
            FavoriteApps.setMissing(app.package, true, tv: tv, in: store)
            favoritesRevision += 1
            state.lastError = TVHelperText.notInstalled(name)
            return
        }
        guard tvID == tv else { return }
        state.lastError = FavoriteApps.didntOpen(name)
    }

    // MARK: - sleep timer

    public var sleepMinutesLeft: Int? { sleepDeadline.map { SleepTimerMath.minutesLeft(until: $0) } }

    /// How late (the Mac slept) the timer still turns the TV off (PC GRACE_S): nobody wants last night's
    /// timer to do it in the morning.
    static let sleepGrace: TimeInterval = 300

    /// nil cancels. Checked every ≤30 s, so a Mac that slept through the end still turns the TV off
    /// when it wakes, up to `sleepGrace` late.
    /// `quiet`: asked by a mini app, which says itself what went wrong. False: no timer was set.
    @discardableResult
    public func setSleep(minutes: Int?, quiet: Bool = false) -> Bool {
        sleepTask?.cancel()
        sleepTask = nil
        clearFired()
        guard let minutes, minutes > 0 else {
            sleepDeadline = nil
            sleepTV = nil
            return true
        }
        // A timer needs its TV now, or it would fire on whichever is chosen later.
        guard let tv = state.selectedDevice else {
            sleepDeadline = nil
            sleepTV = nil
            if !quiet { state.lastError = TVConnectionText.noDevice }
            return false
        }
        if neverTurnsOff {
            sleepDeadline = nil
            sleepTV = nil
            if !quiet { state.lastError = MediaTVText.noPower }
            return false
        }
        run(for: TimeInterval(minutes) * 60, tv: tv)
        return true
    }

    /// The timer itself; the tests give it a second.
    func run(for seconds: TimeInterval, tv: DeviceInfo) {
        sleepTask?.cancel()
        let end = uptime() + seconds
        sleepDeadline = Date().addingTimeInterval(seconds)
        sleepTV = tv
        sleepID = state.identity(ip: tv.ip)
        sleepTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let left = self.map({ end - $0.uptime() }), let check = self?.sleepCheck else { return }
                if left <= 0 { break }
                try? await Task.sleep(nanoseconds: UInt64(min(left, check) * 1_000_000_000) + 50_000_000)
                guard !Task.isCancelled, let self else { return }
                // the "turns off in N min" line; the time shown follows a clock that was set
                let due = Date().addingTimeInterval(end - self.uptime())
                if let shown = self.sleepDeadline, abs(due.timeIntervalSince(shown)) > 2, due > Date() { self.sleepDeadline = due }
                else { self.objectWillChange.send() }
            }
            guard !Task.isCancelled, let self else { return }
            let late = self.uptime() - end
            if late > Self.sleepGrace {
                self.setSleep(minutes: nil)
                self.state.lastError = "Sleep timer cancelled: the computer was asleep."
                return
            }
            if late > 2 {                              // just awake: no network yet, and the old link is dead
                await self.state.settledAfterWaking()
                guard !Task.isCancelled else { return }
            }
            guard self.follows(self.state.selectedDevice, self.sleepTV ?? tv) else {       // another TV has its address now
                self.setSleep(minutes: nil)
                self.state.lastError = "Sleep timer cancelled: another TV was selected."
                return
            }
            self.sleepDeadline = nil
            self.sleepTV = nil
            self.sleepTask = nil
            // "the timer turned the TV off" only when the command went and no other TV or timer came meanwhile
            guard await self.sendOff() == .sent, self.sleepDeadline == nil, self.state.isSameTV(self.state.selectedDevice, as: tv) else { return }
            self.firedTV = self.state.selectedDevice ?? tv
            self.sleepFired = true
        }
    }

    private func clearFired() {
        firedTV = nil
        if sleepFired { sleepFired = false }
    }

    // MARK: - scenes

    /// The app a ready-made scene opens: the one on the TV now if it is a favourite, else the first.
    public var readyMadeScenes: [TVScene] {
        let apps = favorites
        return TVScene.readyMade(app: apps.first { $0.package == state.tvCurrentApp } ?? apps.first)
    }

    public func saveScenes(_ scenes: [TVScene]) {
        self.scenes = scenes
        SceneStore.save(scenes, to: store)
    }

    /// Saves `scene` (new when its id isn't there yet) with a name no other scene has.
    public func save(scene: TVScene) {
        var sc = scene
        var all = scenes
        sc.name = SceneStore.uniqueName(sc.name, among: all.filter { $0.id != sc.id })
        if let i = all.firstIndex(where: { $0.id == sc.id }) { all[i] = sc } else { all.append(sc) }
        saveScenes(all)
    }

    public func delete(scene id: UUID) {
        saveScenes(scenes.filter { $0.id != id })
    }

    public func stopScene() {
        sceneTask?.cancel()
        sceneTask = nil
        runningScene = nil
        state.cancelTVVolumeWalk()                    // a volume step in progress stops too
    }

    /// Runs the steps in order; a new scene replaces a running one.
    public func run(_ scene: TVScene) {
        if sceneTask != nil { state.cancelTVVolumeWalk() }
        sceneTask?.cancel()
        runningScene = scene.name
        sceneTask = Task { [weak self] in
            await self?.perform(scene)
            guard !Task.isCancelled else { return }
            self?.runningScene = nil
            self?.sceneTask = nil
        }
    }

    private func pause(_ seconds: Double) async {
        try? await Task.sleep(nanoseconds: UInt64(max(0, seconds) * 1_000_000_000))
    }

    /// Polls `cond` every 250 ms until it holds or `timeout` passes.
    private func wait(_ timeout: Double, until cond: () -> Bool) async {
        let end = Date().addingTimeInterval(timeout)
        while !Task.isCancelled, !cond(), Date() < end { await pause(0.25) }
    }

    private func castSettled() async {
        await wait(30) { !state.castInFlight }
        await pause(1)
    }

    private func note(_ scene: TVScene, _ msg: String) {
        state.lastError = "Scene “\(scene.name)”: \(msg)"
    }

    /// False when the scene must end: stopped, or another TV was chosen (said in the error line).
    private func stays(on tv: inout DeviceInfo?, _ scene: TVScene) -> Bool {
        if Task.isCancelled { return false }
        guard state.isSameTV(state.selectedDevice, as: tv) else {
            state.lastError = "Scene “\(scene.name)” stopped: another TV was selected."
            return false
        }
        tv = state.selectedDevice            // its new address, when the router moved it
        return true
    }

    private func perform(_ scene: TVScene) async {
        // Every step goes to the TV the scene started on, never to one chosen meanwhile
        // (upstream PR #16). Without any TV the steps that need none still run.
        var tv = state.selectedDevice
        if let want = scene.tv, tv?.name != want {
            let named = state.devices.filter { $0.name == want }
            guard named.count < 2 else {                            // which of the two nobody can say
                state.lastError = "Scene “\(scene.name)” didn't run: there are several TVs named “\(want)”."
                return
            }
            guard let d = named.first else {
                // Running it on another TV could turn off the wrong one.
                state.lastError = "Scene “\(scene.name)” didn't run: TV “\(want)” wasn't found."
                return
            }
            tv = d
            await state.select(device: d)
            await pause(1)
        }
        for step in scene.steps {
            guard stays(on: &tv, scene) else { return }
            switch step {
            case .wake:
                let paired = state.tvPaired
                if await turnOn() {
                    // a paired TV pushes is_on once it is up; one woken over Cast gets a few seconds
                    await wait(paired ? 12 : 4) { paired && state.tvIsOn == true }
                    await pause(1.5)
                } else {
                    await pause(0.4)
                }
            case .off:
                await turnOff()
                await pause(1)
            case .app(let app):
                await launch(app)
                await pause(2.5)
            case .key(let id, let times):
                if let k = TVKey.sceneKeys.first(where: { $0.id == id }) {
                    for i in 0..<SceneStep.presses(times) {
                        if i > 0 { await pause(0.3) }      // the TV drops keys sent faster
                        guard stays(on: &tv, scene) else { return }
                        await state.pressTVKey(k.code)
                    }
                }
                await pause(0.5)
            case .castTab:
                if let cast = sceneActions.castTab { await cast() } else { await state.castFrontmostTab() }
                await castSettled()
            case .castClipboard:
                if let cast = sceneActions.castClipboard { await cast() } else { await state.castClipboard() }
                await castSettled()
            case .cast(let raw):
                guard let url = SceneStep.link(raw) else {
                    note(scene, SceneStep.linkTooLong(raw) ? "the link is too long — step skipped."
                                : "the link must start with http:// or https:// — step skipped.")
                    continue
                }
                if let cast = sceneActions.castLink { await cast(url) } else { await state.castLink(url) }
                await castSettled()
            case .text(let t):
                await state.sendTVText(SceneStep.typed(t))
                await pause(1)
            case .screenshot:
                await sceneActions.screenshot?()
                await pause(1)
            case .live:
                sceneActions.openLive?()
                await pause(1)
            case .wait(let s):
                await pause(Double(min(600, max(0, s))))
            case .sleepTimer(let m):
                setSleep(minutes: m)
                await pause(0.4)
            case .volume(let pct):
                // the main volume, as the panel's slider: the TV behind a box, not the box
                state.readMainVolume()
                if state.tvPaired, state.tvVolume == nil, !state.mainIsBehindBox { await state.connectTV() }   // it reports it on connect
                await wait(6) {
                    if state.mainIsCast { return !state.tvPaired }
                    return state.mainVolume.percent != nil
                }
                guard stays(on: &tv, scene) else { return }
                guard state.takesVolumeLevel, await state.setMainVolume(pct) else {
                    guard stays(on: &tv, scene) else { return }
                    note(scene, "the TV doesn't report its volume — step skipped.")
                    continue
                }
                await pause(0.3)
                await wait(15) { state.tvVolumeTarget == nil && !state.behindBox.isSending }
                await pause(0.5)
            }
        }
    }
}
