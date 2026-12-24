// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import FlingKit
import Foundation
import WidgetKit

/// Port: the app's side of the desktop remotes (macos/DesktopWidget). A widget has no keys and no
/// link to the TV: it asks here, and its keys go out as the panel's own do. The port is open only
/// while a widget is placed, on 127.0.0.1, and only to that widget (WidgetCaller).
@MainActor
final class DeskRemotes: ObservableObject {
    static let shared = DeskRemotes()
    private var sinks = Set<AnyCancellable>()
    private var power: (tv: String?, on: Bool?) = (nil, nil)
    private var powerSaid: Date?
    private var told: (DeskRemote, at: Date)?
    /// When the Cast status was last read: its position is from then.
    private var statusAt = Date.distantPast
    private var feeding: Task<Void, Never>?
    private var fedAt = Date.distantPast
    /// A play key that has just gone, until the TV says itself what it does.
    private var turn: (DeskRemote.Turn, tv: String)?
    private var turning: Task<Void, Never>?
    /// This FlingPort has the widgets inside.
    let built = WidgetCaller(app: Bundle.main.bundleURL) != nil
    /// The card about them shows (DeskWidgetOffer). Not before it is known whether one is placed.
    @Published private(set) var offers = false

    func dismissOffer() { DeskWidgetOffer.finish(); offers = false }

    func start(_ state: AppState) {
        if FirstRun.needed() { DeskWidgetOffer.finish() }       // a fresh install isn't an update
        guard sinks.isEmpty, let caller = WidgetCaller(app: Bundle.main.bundleURL) else { return }
        self.caller = caller
        self.state = state
        power = (state.selectedDevice?.ip, state.tvIsOn)
        state.$tvIsOn.combineLatest(state.$selectedDevice.map { $0?.ip })
            .receive(on: RunLoop.main)
            .sink { [weak self] on, tv in self?.powerIs(on, tv) }
            .store(in: &sinks)
        state.$status.sink { [weak self] _ in self?.statusAt = Date() }.store(in: &sinks)
        // another app on the TV: what it plays is asked soon, not at the next turn
        state.$tvCurrentApp.removeDuplicates().dropFirst().sink { [weak self] _ in self?.fedAt = .distantPast }.store(in: &sinks)
        // what changed is told once it has settled; the same again isn't
        state.objectWillChange.merge(with: ADBGlue.shared.$nowPlaying.map { _ in () })
            .debounce(for: .milliseconds(300), scheduler: RunLoop.main)
            .sink { [weak self, weak state] _ in if let self, let state { self.tell(state) } }
            .store(in: &sinks)
        // a widget just placed finds nobody and says so
        CFNotificationCenterAddObserver(CFNotificationCenterGetDarwinNotifyCenter(), nil, { _, _, _, _, _ in
            Task { @MainActor in DeskRemotes.shared.look() }
        }, DeskRemote.knock as CFString, nil, .deliverImmediately)
        look()
    }

    private var caller: WidgetCaller?
    private weak var state: AppState?
    private var door: BrowserBridge?
    private var opening = false
    private var lastLook: Task<Void, Never>?

    /// Is a widget placed? Listens while one is; looked at again now and then only while listening.
    private func look() {
        WidgetKit.WidgetCenter.shared.getCurrentConfigurations { r in
            let placed = ((try? r.get()) ?? []).isEmpty == false
            Task { @MainActor in self.widgets(placed: placed) }
        }
    }

    private func widgets(placed: Bool) {
        lastLook?.cancel()
        if placed { DeskWidgetOffer.finish() }
        let offer = DeskWidgetOffer.shows(built: built, placed: placed)
        if offer != offers { offers = offer }
        guard placed else { door?.stop(); door = nil; feeding?.cancel(); feeding = nil; return }
        lastLook = Task { [weak self] in
            try? await Task.sleep(for: .seconds(DeskRemote.lookAgain))
            if !Task.isCancelled { self?.look() }
        }
        guard door == nil, !opening, let caller else { return }
        opening = true
        let b = BrowserBridge(port: UInt16(DeskRemote.ports[0]), widget: { caller.isOurs(port: $0, mine: $1) }) { _, body in
            guard let state = DeskRemotes.shared.state else { throw BridgeError("starting") }
            guard let action = body["action"] as? String else { return DeskRemotes.shared.now(state).json }
            return try await DeskRemotes.shared.press(action, level: body["level"] as? Int, state, takesKeys: PortServices.shared.remoteTakesKeys)
        }
        b.onLost = { [weak self] _ in self?.door = nil }
        Task {
            let why = await b.start()
            opening = false
            guard why == nil else { return }
            door = b
            told = nil
            feed()
            if let state { tell(state) }
        }
    }

    /// "On" / "Off" is said only when this same TV went from one to the other.
    private func powerIs(_ on: Bool?, _ tv: String?) {
        if tv != power.tv { power = (tv, on); powerSaid = nil; return }
        guard let on else { return }
        if let was = power.on, was != on { powerSaid = Date() }
        power.on = on
    }

    private func tell(_ state: AppState) {
        let s = now(state)
        guard door != nil, told.map({ s.differs(from: $0.0, ago: -$0.at.timeIntervalSinceNow) }) ?? true else { return }
        told = (s, Date())
        WidgetKit.WidgetCenter.shared.reloadAllTimelines()
    }

    /// The panel connects the TV's remote and reads what plays only while it is open. While a widget is
    /// placed the same is done for it, seldom: not with the panel open, the Mac's screen off or the TV off.
    private func feed() {
        feeding?.cancel()
        feeding = Task { [weak self] in
            while !Task.isCancelled {
                if let self, let state = self.state { await self.feedOnce(state) }
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }
    static let feedEvery: TimeInterval = 20

    private func feedOnce(_ state: AppState) async {
        guard door != nil, !PortServices.shared.isPanelShown(), CGDisplayIsAsleep(CGMainDisplayID()) == 0,
              let tv = state.selectedDevice else { return }
        if state.onlineLook(tv.ip) == nil { await state.checkOnline() }
        guard state.onlineLook(tv.ip)?.online == true, state.selectedDevice?.ip == tv.ip else { return }
        state.linkQuietly()
        guard state.tvIsOn != false, state.panel != .casting,          // casting: StatusItemController reads it
              -fedAt.timeIntervalSinceNow >= Self.feedEvery else { return }
        fedAt = Date()
        await state.refreshStatus()
        state.readMainVolume()
    }

    func now(_ state: AppState) -> DeskRemote {
        let tv = state.selectedDevice
        var s = DeskRemote(tv: tv?.name, on: state.tvIsOn, volume: state.mainVolume.percent,
                           muted: state.mainMuted == true, russian: Lang.isRussian)
        if let tv, let seen = state.onlineLook(tv.ip) { s.online = seen.online; s.seenAgo = -seen.at.timeIntervalSinceNow }
        if let powerSaid { s.powerAgo = -powerSaid.timeIntervalSinceNow }
        let np = ADBGlue.shared.nowPlaying
        let title = state.status.hasMedia ? state.status.title : np.isLive ? np.title : nil
        let app = state.tvCurrentApp.map(TVApp.displayName(forPackage:))
        let both = [app, title].compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
        s.showing = both.isEmpty ? nil : String(both.joined(separator: " · ").prefix(160))
        s.playing = state.status.hasMedia ? state.status.isPlaying : np.state == .playing
        s.paused = state.status.hasMedia ? !state.status.isPlaying : np.isLive && np.state != .playing
        if state.status.hasMedia {
            s.position = state.status.elapsed.map { $0 + (s.playing ? max(0, -statusAt.timeIntervalSinceNow) : 0) }
            s.length = state.status.duration
        } else if np.isLive {
            s.position = np.position(); s.length = np.duration
        }
        if let l = s.length, l <= 0 || !l.isFinite { s.length = nil }
        if let turn, turn.tv == tv?.ip { s.apply(turn.0, now: Date()) }
        s.setsLevel = state.takesVolumeLevel && !state.audioChain.waiting
        // a widget that is looked at now and then: one knock, not a poll
        if tv != nil, (s.seenAgo ?? .infinity) >= DeskRemote.lookAgain { Task { await state.checkOnline() } }
        return s
    }

    /// The widget turns with the key; what the TV says a little later is what stays.
    private func turned(_ t: DeskRemote.Turn, _ tv: String, _ state: AppState) {
        turn = (t, tv)
        turning?.cancel()
        turning = Task { [weak self, weak state] in
            try? await Task.sleep(for: .seconds(2))
            guard !Task.isCancelled, let state else { return }
            await state.refreshStatus()
            if !state.status.hasMedia { try? await Task.sleep(for: .seconds(6)) }       // known over ADB: read more seldom
            guard !Task.isCancelled, let self else { return }
            self.turn = nil
            self.tell(state)
        }
    }

    /// Only the keys the widgets have. The answer comes when the key has gone, or says why it hasn't.
    func press(_ action: String, level: Int?, _ state: AppState, takesKeys: Bool) async throws -> [String: Any] {
        guard DeskRemote.actions.contains(action) else { throw BridgeActions.Failure("unknown_action", "unknown action \(action)") }
        guard let tv = state.selectedDevice else { throw BridgeActions.Failure("no_device", "no TV is chosen") }
        if action == "look" {
            await state.checkOnline(force: true)
            state.readMainVolume()
            fedAt = .distantPast
            return now(state).json
        }
        if action == "volume" {
            guard let level, (0...100).contains(level) else { throw BridgeActions.Failure("bad_param", "level must be 0…100") }
            guard await state.setMainVolume(level) else {
                throw BridgeActions.Failure(DeskRemote.Failure.notSent.rawValue, "the TV takes only the volume keys")
            }
            try? await Task.sleep(for: .milliseconds(120))
            return now(state).json
        }
        let volume = action == "vol_up" || action == "vol_down"
        let casts = action == "play_pause" && state.panel == .casting
        guard takesKeys || casts || (volume && (state.mainIsBehindBox || state.mainIsCast)) else {
            throw BridgeActions.Failure(DeskRemote.Failure.notPaired.rawValue, "the TV isn't paired")
        }
        if action == "play_pause", turn != nil {                    // pressed again: from what is so now
            await state.refreshStatus()
            turn = nil
        }
        guard state.selectedDevice?.ip == tv.ip else { throw BridgeActions.Failure(DeskRemote.Failure.notSent.rawValue, "another TV was chosen") }
        let before = now(state)
        var went = true
        if volume { went = await state.stepMainVolume(action == "vol_up" ? 1 : -1) }
        else if casts {
            state.lastError = nil
            await state.togglePlayPause()
            went = state.lastError == nil
        }
        else if let code = PortServices.keys[action] { went = await state.pressTVKey(code, confirmed: true) }
        guard went else {
            let why: DeskRemote.Failure = !state.hasNetwork ? .noNetwork
                : state.onlineLook(tv.ip)?.online == false ? .away : .notSent
            throw BridgeActions.Failure(why.rawValue, "the key wasn't sent")
        }
        if action == "play_pause", let t = DeskRemote.Turn(before, at: Date()) { turned(t, tv.ip, state) }
        // the TV's answer to the key is usually here by now; a later one renews the widget (tell)
        if volume { try? await Task.sleep(for: .milliseconds(120)) }
        return now(state).json
    }
}
