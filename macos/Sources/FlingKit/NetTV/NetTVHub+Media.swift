// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: NetTVHub's side of Kodi, DLNA renderers and Fire TV — connecting, the Kodi login,
/// what plays now, what the panel shows. The calls themselves are MediaTVDriver's.
public extension NetTVHub {

    /// What the selected TV can do (nil: no network TV selected).
    var capabilities: NetTVCapabilities? { selected.map { media.capabilities($0) } }

    /// Kodi or a DLNA renderer: what it plays now, as it said last.
    var mediaPlaying: MediaNowPlaying? { media.nowPlaying }

    /// The selected Kodi wants its web server login (`kodiLoginWrong`: the kept one was refused).
    var kodiLoginAsked: Bool { selected.map { $0.kind == .kodi && media.askingLogin == $0.ip } ?? false }
    var kodiLoginWrong: Bool { media.loginWasWrong }

    /// The login for the selected Kodi: kept in the Keychain, then FlingPort connects again.
    func kodiLogin(user: String, password: String) {
        guard let tv = selected, tv.kind == .kodi else { return }
        media.logins.save(user: user.trimmingCharacters(in: .whitespaces), password: password, for: tv.ip)
        state = .connecting
        connect()
    }
}

extension NetTVHub {

    func mediaSelected(_ ip: String?) {
        mediaPoll?.cancel()
        mediaPoll = nil
        media.selected(ip)
    }

    func connectMedia(_ tv: NetTV) {
        state = .connecting
        Task { [weak self] in
            guard let self else { return }
            let link = await self.media.connect(tv) { [weak self] in
                guard let self, self.selected?.ip == tv.ip else { return }
                self.state = .waiting
                self.onMessage?(MediaTVText.allowADB)
            }
            guard self.selected?.ip == tv.ip else { return }
            switch link {
            case .ready:
                self.state = .ready
                self.onMessage?(nil)
                await self.readVolume(tv)
                self.startMediaPoll(tv)
            case .login(let wrong):
                self.state = .denied
                self.onMessage?(wrong ? MediaTVText.kodiWrongLogin : MediaTVText.kodiLogin)
            case .allow:
                self.state = .waiting
                self.onMessage?(MediaTVText.allowADB)
            case .adbOff:
                self.state = .error
                self.onMessage?(MediaTVText.adbOff)
            case .noADB:
                self.state = .error
                self.onMessage?(MediaTVText.noADB)
            case .down:
                self.down(tv.ip)
            }
        }
    }

    /// A refused call of a Kodi that now wants its login: the panel asks for it. True when so.
    func mediaRefused(_ tv: NetTV) -> Bool {
        guard tv.kind == .kodi, media.askingLogin == tv.ip, selected?.ip == tv.ip else { return false }
        mediaPoll?.cancel()
        state = .denied
        onMessage?(media.loginWasWrong ? MediaTVText.kodiWrongLogin : MediaTVText.kodiLogin)
        return true
    }

    func mediaNowPlaying(_ tv: NetTV) async {
        guard tv.kind.capabilities.contains(.nowPlaying) else { return }
        if await media.refreshNowPlaying(tv), selected?.ip == tv.ip { onChange?() }
    }

    /// The panel opened: what was asked seldom while it was closed is asked now.
    func readMediaNow() {
        if mediaPoll != nil, let tv = selected { startMediaPoll(tv) }
    }

    /// While a Kodi or a renderer is chosen and answers: what plays and its volume every 4 s
    /// (changed with its own remote too), every 20 s while nobody sees it (the desktop widget's pace).
    private func startMediaPoll(_ tv: NetTV) {
        mediaPoll?.cancel()
        guard tv.kind.capabilities.contains(.nowPlaying) else { return }
        mediaPoll = Task { [weak self] in
            while !Task.isCancelled {
                guard let self, self.selected?.ip == tv.ip, self.state == .ready else { return }
                await self.mediaNowPlaying(tv)
                await self.readVolume(tv)
                for n in 0..<5 where !Task.isCancelled && (n == 0 || !self.isSeen()) { try? await Task.sleep(for: self.mediaEvery) }
            }
        }
    }
}
