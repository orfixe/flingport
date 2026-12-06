// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Kodi, DLNA renderers and Fire TV in the panel — which remote blocks the selected TV
/// can use, what it plays, the Kodi login.
public extension AppState {

    /// Does the remote show this block of Settings → Panel for the selected TV? Network TVs
    /// show only what they can do (a DLNA renderer: no arrows, apps or keyboard); every other
    /// TV shows all of them, as before.
    func remoteShows(_ block: String) -> Bool {
        guard isNetTVSelected, let caps = netTV?.capabilities else { return true }
        return caps.shows(block: block)
    }

    /// The selected network TV's capabilities, nil for other TVs.
    var netTVCapabilities: NetTVCapabilities? { isNetTVSelected ? netTV?.capabilities : nil }

    /// What a selected Kodi or DLNA renderer plays now.
    var netTVPlaying: MediaNowPlaying? { isNetTVSelected ? netTV?.mediaPlaying : nil }

    /// The selected Kodi asks for its web server login.
    var kodiLoginAsked: Bool { isNetTVSelected && (netTV?.kodiLoginAsked ?? false) }
    var kodiLoginWrong: Bool { netTV?.kodiLoginWrong ?? false }

    func kodiLogin(user: String, password: String) {
        lastError = nil
        netTV?.kodiLogin(user: user, password: password)
    }
}
