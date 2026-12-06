// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: one main volume control for the devices the sound goes through (`AudioChain`), from
/// what is known now: the TV's own level (the remote session), what the box's HDMI-CEC says over
/// ADB. Quick: nothing is asked here.
///
/// The Mac reaches every hop through the chosen device itself (its remote session; a box passes
/// the keys on over HDMI-CEC when it says it does). The TV's or receiver's own network remote
/// behind a box (`Via.network`) is not wired on the Mac, so such hops are never built here.
@MainActor
extension AppState {
    public var audioChain: AudioChain {
        guard let device = selectedDevice else { return AudioChain.decide(AudioChain.Facts()) }
        if isSamsungSelected || isNetTVSelected {         // a network TV on its own
            var f = AudioChain.Facts()
            f.direct = true
            f.selfName = device.name
            if let v = tvVolume { f.selfLevel = v.level; f.selfMax = v.max }
            return AudioChain.decide(f)
        }
        // the level the remote reported but the panel doesn't show: held at the top (FixedVolume)
        let held = reportedTVVolume != nil && tvVolume == nil
        return AudioChain.decide(AudioChain.facts(name: device.name, reported: reportedTVVolume,
                                                  cec: cecVolume, levelHeld: held))
    }

    /// A slider of the chain moved, on the hop's own scale.
    public func setVolume(of hop: AudioChain.Hop, to level: Int) {
        guard hop.via == .device else { return }
        setTVVolume(level)
    }

    /// − / 🔇 / + for a hop with no known level: the chosen device's keys (passed on over HDMI-CEC
    /// by a box that does so).
    public func volumeKey(of hop: AudioChain.Hop, _ code: Int32) async {
        guard hop.via == .device else { return }
        await pressTVKey(code)
    }
}
