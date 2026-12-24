// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: one main volume control for the devices the sound goes through (`AudioChain`), from
/// what is known now: the TV's own level (the remote session), what the box's HDMI-CEC and its
/// audio output say over ADB, the TV / receiver behind a box that the Mac knows on the network
/// (`BehindBox`). Quick: nothing is asked here.
///
/// A hop `.device` is reached through the chosen device itself (its remote session; a box
/// passes the keys on over HDMI-CEC when it says it does); a hop `.network` through that TV's
/// or receiver's own network remote (`BehindBoxVolume`), the chosen TV staying chosen.
@MainActor
extension AppState {
    public var audioChain: AudioChain {
        if let shotAudioChain { return shotAudioChain }
        guard let device = selectedDevice else { return AudioChain.decide(AudioChain.Facts()) }
        if isSamsungSelected || isNetTVSelected {         // a network TV on its own
            var f = AudioChain.Facts()
            f.direct = true
            f.selfName = device.name
            if let tv = chosenSamsung {                   // its remote says no level: UPnP does
                f.tvHost = tv.host
                if let v = behindBox.levels[tv.host] { f.selfLevel = v.level; f.selfMax = v.max }
                var chain = AudioChain.decide(f)
                chain.waiting = behindBox.unread(tv)
                return chain
            }
            if let v = tvVolume { f.selfLevel = v.level; f.selfMax = v.max }
            return AudioChain.decide(f)
        }
        if levelWaiting {                                 // the box's own level, or the TV's? not said yet
            return AudioChain(hops: [.init(kind: .itself, name: device.name, via: .device, level: -1, max: -1)], waiting: true)
        }
        // the level the remote reported but the panel doesn't show: held at the top (FixedVolume)
        let held = reportedTVVolume != nil && tvVolume == nil
        var f = AudioChain.facts(name: device.name, reported: reportedTVVolume, cec: cecVolume, levelHeld: held)
        // its level is set through the remote: read over ADB alone it is a slider that moves nothing
        if reportedTVVolume == nil { f.output?.level = -1 }
        let net = behindBoxFound
        if let tv = net.tv {
            f.tvHost = tv.host
            if f.tvName == nil, !AudioChain.plainName(tv.name) { f.tvName = tv.name }
            f.tvLevel = behindBox.levels[tv.host]?.level ?? -1
            f.tvReadOnly = !behindBox.canSet(tv)          // e.g. a Samsung refusing SetVolume, no token
        }
        if let r = net.receiver, behindBox.canSet(r) {
            f.receiverHost = r.host
            if f.receiverName == nil, !AudioChain.plainName(r.name) { f.receiverName = r.name }
            f.receiverLevel = behindBox.levels[r.host]?.level ?? -1
        }
        var chain = AudioChain.decide(f)
        // found on the network, its level never read yet: "…", neither keys nor the box's level
        if let m = chain.main, m.via == .network, !m.known,
           let c = [net.tv, net.receiver].compactMap({ $0 }).first(where: { $0.host == m.host }) {
            chain.waiting = behindBox.unread(c)
        }
        return chain
    }

    /// The chosen TV when it is a Samsung.
    var chosenSamsung: BehindBox.Candidate? {
        guard let tv = selectedSamsung else { return nil }
        return BehindBox.candidates(samsung: [tv], netTVs: [], renderer: { _ in nil }, webosKeys: [:]).first
    }

    /// Everything whose level is read over the network now.
    private var networkHops: [BehindBox.Candidate] {
        if let tv = chosenSamsung { return [tv] }
        let net = behindBoxFound
        return [net.tv, net.receiver].compactMap { $0 }
    }

    /// The TV and the receiver behind the chosen box that the Mac knows on the network.
    var behindBoxFound: (tv: BehindBox.Candidate?, receiver: BehindBox.Candidate?) {
        guard let box = selectedDevice?.ip, let cec = cecVolume, BehindBox.wanted(cec),
              !isSamsungSelected, !isNetTVSelected else { return (nil, nil) }
        let all = BehindBox.candidates(samsung: samsung?.known ?? [], netTVs: netTV?.known ?? [],
                                       renderer: { [weak self] ip in self?.netTV?.media.renderer(ip) },
                                       webosKeys: NetTVHub.savedWebOSKeys(netTV?.known))
        let tv = cec.tv ? BehindBox.tv(maker: AudioChain.tvMaker(vendor: cec.tvVendor), cecName: cec.tvName, box: box, in: all) : nil
        let receiver = cec.audioSystem == nil ? nil
            : BehindBox.receiver(maker: AudioChain.receiverMaker(vendor: cec.audioSystemVendor), cecName: cec.audioSystem,
                                 box: box, tv: tv?.host, in: all)
        return (tv, receiver)
    }

    func behindBox(_ hop: AudioChain.Hop) -> BehindBox.Candidate? {
        guard let host = hop.host else { return nil }
        return networkHops.first { $0.host == host }
    }

    /// Where a slider's level goes: the chosen TV, the way to it, the output and its scale. Another
    /// one meanwhile: what the hand asked was not about it.
    public struct VolumeRoute: Hashable, Sendable {
        let ip: String?, via: AudioChain.Via, host: String?, max: Int, output: String?
    }

    public func volumeRoute(_ hop: AudioChain.Hop) -> VolumeRoute {
        VolumeRoute(ip: selectedDevice?.ip, via: hop.via, host: hop.host, max: hop.max,
                    output: hop.via == .device ? cecVolume?.output?.device : nil)
    }

    /// The level a slider starts from, read again when it is older than `BehindBoxVolume.freshFor`, on the hop's own scale.
    /// Nil: the device didn't say, or another one was chosen meanwhile; then nothing may be sent.
    public func freshLevel(of hop: AudioChain.Hop) async -> Int? {
        let asked = volumeRoute(hop)
        switch hop.via {
        case .none: return nil
        case .device:
            // an Android TV tells its level itself while the remote is connected
            if isNetTVSelected { guard await netTV?.freshLevel(limit: volumeWait) == true else { return nil } }
            guard volumeRoute(hop) == asked, tvVolume?.max == hop.max else { return nil }
            return tvVolume?.level
        case .network:
            guard let c = behindBox(hop) else { return nil }
            if !behindBox.isFresh(c) { await behindBox.refresh(c, force: true) }
            let end = ContinuousClock.now + volumeWait
            while !behindBox.isFresh(c), c.way == .webos, volumeRoute(hop) == asked, ContinuousClock.now < end, !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(50))              // an LG says it when its socket is up
            }
            guard volumeRoute(hop) == asked, behindBox.isFresh(c) else { return nil }
            return behindBox.levels[c.host]?.level
        }
    }

    /// A slider of the chain moved, on the hop's own scale. `route`: where the hand took hold of it.
    public func setVolume(of hop: AudioChain.Hop, to level: Int, route: VolumeRoute? = nil) {
        if let route, route != volumeRoute(hop) { return }
        switch hop.via {
        case .device: if tvVolume?.max == hop.max { setTVVolume(level) }        // 60 of 100 isn't 60 of 15
        case .network: if let c = behindBox(hop) { behindBox.set(c, level) }
        case .none: break
        }
    }

    /// − / 🔇 / + for a hop: the chosen device's keys (passed on over HDMI-CEC by a box that
    /// does so), or the TV's / receiver's own network remote.
    public func volumeKey(of hop: AudioChain.Hop, _ code: Int32) async {
        switch hop.via {
        case .device: await pressTVKey(code, own: true)
        case .network:
            if isSamsungSelected { await pressTVKey(code, own: true) }      // its own remote is open
            else if let c = behindBox(hop) { await behindBox.key(c, code) }
        case .none: break
        }
    }

    /// A TV whose level is only shown can be allowed to take its keys (a Samsung: "Allow?").
    public func canAllowControl(_ hop: AudioChain.Hop) -> Bool {
        hop.readOnly && behindBox(hop).map(behindBox.canPair) == true
    }

    /// The TV shows "Allow?" for this Mac now.
    public func askingToAllow(_ hop: AudioChain.Hop) -> Bool {
        behindBox(hop).map(behindBox.asking) == true
    }

    /// Starts the TV's own pairing (the chosen TV stays chosen).
    public func allowControl(of hop: AudioChain.Hop) {
        if let c = behindBox(hop) { behindBox.pair(c) }
    }

    /// The hop's sound is off.
    public func isMuted(_ hop: AudioChain.Hop) -> Bool {
        switch hop.via {
        case .device: return tvVolume?.muted == true
        case .network: return hop.host.flatMap { behindBox.levels[$0]?.muted } == true
        case .none: return false
        }
    }

    /// Reads the network hops' levels (the panel asks while the volume block is shown).
    public func refreshNetworkHops() async {
        for c in networkHops { await behindBox.refresh(c) }
    }

    /// The volume block's own loop, while somebody sees it. The panel reads the levels as it opens (`panelIsOpen`).
    public func watchNetworkHops(every: Duration = .seconds(8)) async {
        while !Task.isCancelled {
            if remoteIsSeen { await refreshNetworkHops() }
            try? await Task.sleep(for: every)
        }
    }

    /// A volume key went to the chosen Samsung: its level is read once the keys have settled.
    func samsungVolumeKeySent() {
        guard let tv = chosenSamsung else { return }
        samsungLevelRead?.cancel()
        samsungLevelRead = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(400))
            guard !Task.isCancelled else { return }
            await self?.behindBox.refresh(tv, force: true)
        }
    }

    /// The volume block is gone: the LG socket of a TV behind the box closes.
    public func leaveNetworkHops() { behindBox.leave() }
}
