// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// The volume FlingPort shows, always in percent.
public enum MainVolume: Equatable, Sendable {
    case level(Int)
    /// The TV was found, its level wasn't read yet: "…", nothing to drag.
    case waiting
    /// It didn't answer or never says a level: − 🔇 +.
    case keys

    public var percent: Int? { if case .level(let p) = self { return p }; return nil }
}

/// Port: one rule for every place that shows or sets the volume (the panel, widgets, scenes, the
/// bridge, Shortcuts, the Touch Bar, the menu), the same as on the PC and Android: a TV or
/// receiver behind the box that FlingPort reaches over the network is the one shown and changed,
/// never the box. What that is, `audioChain` decides; the Cast volume stands in without a remote.
@MainActor
extension AppState {
    /// The main volume is a TV / receiver behind the box, over its own network remote.
    public var mainIsBehindBox: Bool { !isSamsungSelected && audioChain.main?.via == .network }

    /// Nothing better than the Cast volume of the chosen device: no level from a remote, nothing behind it.
    public var mainIsCast: Bool {
        guard !isSamsungSelected, !isNetTVSelected, reportedTVVolume == nil else { return false }
        guard let m = audioChain.main else { return true }
        if m.via == .network { return false }
        return !tvPaired || (!m.known && !m.fixed && (m.kind == .itself || m.kind == .box))
    }

    public var mainVolume: MainVolume {
        let chain = audioChain
        if chain.waiting { return .waiting }
        if mainIsCast { return castVolumeWaiting ? .waiting : castVolumeKnown ? .level(volume) : .keys }
        guard let m = chain.main, m.known, !m.fixed, m.via != .none else { return .keys }
        if m.via == .device, let target = tvVolumeTarget {          // on its way there
            return .level(Int((Double(target) * 100 / Double(max(m.max, 1))).rounded()))
        }
        return .level(m.percent)
    }

    /// The main volume's sound is off; nil: not said.
    public var mainMuted: Bool? {
        guard let m = audioChain.main else { return nil }
        if m.via == .network { return m.host.flatMap { behindBox.levels[$0]?.muted } }
        return tvVolume?.muted ?? (status.hasMedia ? status.muted : nil)
    }

    /// A level can be set at all (a Roku, a box that passes its keys on: only keys).
    public var takesVolumeLevel: Bool {
        if isNetTVSelected || mainIsCast { return true }
        if audioChain.waiting { return true }                       // `setMainVolume` waits for the answer
        guard let m = audioChain.main, !m.fixed else { return false }
        if m.via == .network { return behindBox(m).map { $0.way != .roku && (!isSamsungSelected || behindBox.canSet($0)) } ?? false }
        return m.via == .device && m.known
    }

    /// 0–100 for the main volume. Until it is known whose it is nothing is sent; the newest wins.
    /// False: not set (another TV or a newer level meanwhile, or it takes only keys).
    @discardableResult
    public func setMainVolume(_ percent: Int) async -> Bool {
        let p = min(100, max(0, percent))
        mainVolumeAsk += 1
        let ask = mainVolumeAsk, chosen = selectedDevice?.ip
        guard chosen != nil else { return false }
        await mainVolumeSettled()
        guard ask == mainVolumeAsk, selectedDevice?.ip == chosen else { return false }
        if isNetTVSelected || mainIsCast { setVolume(p); return true }
        guard takesVolumeLevel, let m = audioChain.main else { return false }
        if m.known { setVolume(of: m, to: Int((Double(m.max) * Double(p) / 100).rounded())) }
        else if let c = behindBox(m) { behindBox.set(c, p) }
        return true
    }

    /// Waits while the main volume is "…" (the waits themselves are limited).
    func mainVolumeSettled() async {
        readMainVolume()
        let end = ContinuousClock.now + volumeWait * 2
        while audioChain.waiting, ContinuousClock.now < end, !Task.isCancelled {
            try? await Task.sleep(for: .milliseconds(50))
        }
    }

    /// One click up or down: 2 points of a TV behind the box, like the Cast volume's; the key
    /// itself when its level isn't known.
    func stepBehindBox(_ code: Int32) async {
        guard let m = audioChain.main, let c = behindBox(m) else { return }
        let one = behindBox.step(c)                      // 2, or one step of a TV with a short scale
        let step = code == ATVKeyCode.volumeUp ? one : code == ATVKeyCode.volumeDown ? -one : 0
        if step != 0, let now = behindBox.levels[c.host]?.level, behindBox.canSet(c) { behindBox.set(c, now + step) }
        else { await behindBox.key(c, code) }
    }

    /// − / + of a shortcut, the bridge, the extension: `one` is +1 or −1.
    /// False: it certainly didn't reach the TV, or another one was chosen meanwhile.
    @discardableResult
    public func stepMainVolume(_ one: Int) async -> Bool {
        let chosen = selectedDevice?.ip
        if !isSamsungSelected { await mainVolumeSettled() }         // a Samsung's keys need no level
        guard selectedDevice?.ip == chosen else { return false }
        guard mainIsCast else { return await pressTVKey(one > 0 ? ATVKeyCode.volumeUp : ATVKeyCode.volumeDown) }
        // from the level the TV has, never from the 50 this starts with
        if !castVolumeKnown { await refreshStatus() }
        guard castVolumeKnown, selectedDevice?.ip == chosen else { return false }
        setVolume(volume + 2 * one)
        return true
    }

    /// Reads the level of what is behind the box (not more often than `BehindBoxVolume` allows).
    public func readMainVolume() {
        guard shotAudioChain == nil, audioChain.hops.contains(where: { $0.host != nil }) else { return }
        Task { await refreshNetworkHops() }
    }
}
