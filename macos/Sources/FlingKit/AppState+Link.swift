// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on Android / PC 0.10.8): the link to the chosen TV in one state, the fixes the
/// error line offers, the remote reconnecting by itself, and live typing.
extension AppState {

    // MARK: - one link state

    /// The chosen TV is a paired Android TV: its remote session is the link.
    var usesATVSession: Bool { atv != nil && tvPaired && !isSamsungSelected && !isNetTVSelected }

    /// What the footer dot, the remote's title and the error line show.
    public var tvLink: TVLinkState {
        TVLinkState.resolve(hasTV: selectedDevice != nil, remoteSession: usesATVSession,
                            phase: usesATVSession ? tvLinkPhase : .idle,
                            online: selectedDevice.flatMap { tvOnline[$0.ip] })
    }

    /// "Reconnect" beside "Connecting…" after 5 s of it.
    public func offersReconnect(now: Date = Date()) -> Bool {
        usesATVSession && TVLinkState.offersReconnect(phase: tvLinkPhase, now: now)
    }

    // MARK: - fixes

    /// The fix offered beside the current error, nil when there is none.
    public var errorFix: TVFix? {
        TVConnectionText.fix(for: lastError, hasDevice: selectedDevice != nil)
    }

    /// A press on a fix button. "Choose TV" with TVs known is a menu in the panel; this one
    /// searches again.
    public func perform(_ fix: TVFix) async {
        switch fix {
        case .retry, .reconnect: await reconnectTV()
        case .pairAgain:
            lastError = nil
            await startTVPairing()
        case .chooseTV:
            lastError = nil
            await refresh()
        }
    }

    /// "Reconnect" / "Retry": the chosen TV's remote again from the start, checked at once.
    public func reconnectTV() async {
        lastError = nil
        if isSamsungSelected { samsung?.connect() }
        else if isNetTVSelected { netTV?.connect() }
        else if usesATVSession, let atv, let ip = selectedDevice?.ip {
            atvLink.reconnectNow(host: ip, connect: atvConnect(atv, ip))
        }
        await checkOnline(force: true)
    }

    // MARK: - reconnecting by itself

    /// The chosen TV answers again after "not answering": its remote connects now, not after
    /// the reconnect waits (up to 30 s). A session that is up is left alone.
    func remoteBack() {
        // only a link that broke: never one waiting for "Allow" or refused (no new prompt on the TV)
        // Samsung: a session that dropped is .off; only a TV that accepted this Mac (its token is
        // kept) is connected again, so no "Allow?" appears on it. .error is an "Allow?" that timed out.
        if isSamsungSelected {
            if let s = samsung, s.remote.state == .off, let tv = s.remote.tv,
               SamsungTokens.standard.token(for: tv) != nil { s.connect() }
            return
        }
        // Kodi / DLNA ask nothing; LG (webOS) and Fire TV may: left to the person
        if isNetTVSelected {
            if let hub = netTV, hub.state == .off || hub.state == .error,
               let kind = selectedNetTV?.kind, kind == .kodi || kind == .dlna { hub.connect() }
            return
        }
        guard usesATVSession, atvLink.phase != .up, let atv, let ip = selectedDevice?.ip else { return }
        ATVLog.shared.log("app", "\(selectedDevice?.name ?? ip) answers again: connecting the remote")
        atvLink.reconnectNow(host: ip, connect: atvConnect(atv, ip))
    }

    /// The remote session is up (AppState's event watcher).
    func atvLinkUp() {
        if let ip = selectedDevice?.ip { atvLink.connected(host: ip) }
        if TVConnectionText.isLinkError(lastError) { lastError = nil }
    }

    /// The TV dropped the session, or a command found it down (`after` the error): connect
    /// again by itself, 1, 2, 4 … 30 s apart.
    func atvLinkDropped(after error: Error? = nil) {
        if let error, ATVReconnector.givesUp(after: error)
            || (!TVConnectionText.remoteIsDown(error) && !Self.isTimeout(error)) { return }
        guard usesATVSession, let atv, let ip = selectedDevice?.ip else { return }
        atvLink.dropped(host: ip, connect: atvConnect(atv, ip))
    }

    private static func isTimeout(_ error: Error) -> Bool {
        if case ATVError.connectionTimeout = error { return true }
        return false
    }

    private func atvConnect(_ atv: AndroidTVRemote, _ ip: String) -> ATVReconnector.Connect {
        { [weak self] in
            self?.watchATVEvents()
            try await atv.connect(host: ip)
            self?.atvLinkUp()
        }
    }

    // MARK: - live typing

    /// Live typing sets the TV's whole field: Kodi, whose text sets it. Everywhere else
    /// (the remote, ADB `input text`, a Fire TV) text is added and Del removes.
    public var liveTypingSetsWholeField: Bool { netTVTypingSetsWholeField }

    var isFireTVSelected: Bool { selectedNetTV?.kind == .firetv }

    /// Port: a live-typing link bound to the TV chosen now: what was typed for it is never
    /// deleted from, or entered on, another one (upstream PR #16).
    public func makeLiveTypist() -> LiveTypist {
        let ip = selectedDevice?.ip
        return LiveTypist(setsWholeField: { [weak self] in self?.liveTypingSetsWholeField ?? false },
                          perform: { [weak self] step, field in
            guard let self, self.selectedDevice?.ip == ip else { return false }
            return await self.liveType(step, field: field)
        })
    }

    /// One step of live typing (see `LiveTyping`); `field` is the whole text typed so far.
    /// False when the step certainly didn't reach the TV.
    @discardableResult
    public func liveType(_ step: LiveTyping.Step, field: String) async -> Bool {
        switch step {
        case .delete(let n):
            for _ in 0..<n { guard await liveKey(LiveTyping.delKey) else { return false } }
            return true
        case .insert(let text):
            // Port: a Fire TV over its own ADB link, awaited so Dels and letters go in order
            if isFireTVSelected, let hub = netTV, let tv = selectedNetTV {
                let line: String?
                do { line = try await hub.media.text(tv, text) } catch { line = NetTVText.noAnswer }
                if let line { lastError = line }
                return line == nil
            }
            return await sendTVText(text)
        case .setField(let text):
            // Kodi: Input.SendText sets the whole field; the hub keeps each TV's sends in order.
            if netTVTypingSetsWholeField { netTV?.setField(text); return true }
            return text.isEmpty ? false : await sendTVText(text)
        }
    }

    /// Del while typing: a Fire TV's own ADB link (awaited), ADB while the remote isn't paired,
    /// else the remote.
    private func liveKey(_ code: Int32) async -> Bool {
        if isFireTVSelected, let hub = netTV, let tv = selectedNetTV {
            // nil: the key went; a message or a throw: it didn't (`?? noAnswer` made it never nil)
            do { return try await hub.media.key(tv, code) == nil } catch { return false }
        }
        if !tvPaired, !isSamsungSelected, !isNetTVSelected, let adbEditKey, await adbEditKey(code) { return true }
        return await pressTVKey(code)
    }
}

extension LiveTyping {
    /// KEYCODE_DEL / KEYCODE_ENTER (Android key codes, as the remote sends them).
    public static let delKey: Int32 = 67
    public static let enterKey: Int32 = 66
}
