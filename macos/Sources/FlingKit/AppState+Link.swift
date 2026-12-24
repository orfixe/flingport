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
            startFinding()
            await refresh()
        }
    }

    /// "Reconnect" / "Retry": the chosen TV's remote again from the start, checked at once.
    public func reconnectTV() async {
        lastError = nil
        if isSamsungSelected { samsung?.connect() }
        else if isNetTVSelected { netTV?.connect() }
        else if usesATVSession, let atv, let ip = selectedDevice?.ip {
            // an attempt that hangs is let go: the new one would only have joined it
            if atvLink.phase != .up { await atv.disconnect() }
            guard selectedDevice?.ip == ip else { return }
            atvLink.reconnectNow(host: ip, connect: atvConnect(atv, ip))
        }
        await checkOnline(force: true)
    }

    // MARK: - reconnecting by itself

    /// The chosen TV answers again after "not answering": its remote connects now, not after
    /// the reconnect waits (up to 30 s). A session that is up is left alone, but for one from before
    /// the Mac slept: it is dead, and keys would go nowhere until that is found out.
    func remoteBack() {
        let stale = staleLink
        staleLink = false
        // only a link that broke: never one waiting for "Allow" or refused (no new prompt on the TV)
        // Samsung: a session that dropped is .off; only a TV that accepted this Mac (its token is
        // kept) is connected again, so no "Allow?" appears on it. .error is an "Allow?" that timed out.
        if isSamsungSelected {
            if let s = samsung, s.remote.state == .off || (stale && s.ready), s.remote.hasToken { s.connectQuietly() }
            return
        }
        // An LG with its key kept, Roku, Philips, Panasonic, Kodi, DLNA (`NetTVHub.asksNothing`)
        if isNetTVSelected { netTV?.linkUpAgain(stale: stale); return }
        guard usesATVSession, atvLink.phase != .up || stale, let atv, let ip = selectedDevice?.ip else { return }
        if stale { tvIsOn = nil }                       // the TV says it anew: POWER toggles
        ATVLog.shared.log("app", "\(ip) answers again: connecting the remote")
        atvLink.reconnectNow(host: ip, connect: atvConnect(atv, ip))
    }

    /// For the desktop widget: the remote of a TV that answers is connected if nothing has tried yet.
    /// As `remoteBack`: nothing shows on the TV, and one that is down keeps its own waits.
    public func linkQuietly() {
        if isSamsungSelected || isNetTVSelected {
            guard let ip = selectedDevice?.ip, linkedQuietly != ip else { return }
            linkedQuietly = ip
            remoteBack()
        } else if usesATVSession, atvLink.phase == .idle { remoteBack() }
    }

    // MARK: - the Mac slept, or lost its network

    /// The Mac is going to sleep: a check that fails around it says nothing about the TV.
    public func macSleeps() { checkGate.sleeps() }

    /// The Mac is awake: its Wi-Fi takes a few seconds, then the TV is looked for and its remote
    /// connected again (a socket from before the sleep is dead, though nothing said so).
    public func macWakes() {
        checkGate.wakes()
        lookAgain()
    }

    /// The Mac's own network came or went (NWPathMonitor).
    public func macNetwork(up: Bool) {
        guard checkGate.network(up: up), up else { return }
        lookAgain()
    }

    /// For the sleep timer that ran out while the Mac slept: until the TV was looked for and its remote is back.
    func settledAfterWaking() async {
        try? await Task.sleep(for: .seconds(3))         // the news of the waking may come after the timer
        var seen: Task<Void, Never>?
        while let t = lookTask, t != seen { seen = t; await t.value }
    }

    private func lookAgain() {
        lookTask?.cancel()
        staleLink = true
        lookTask = Task { [weak self] in
            for wait in Self.lookAfter {
                try? await Task.sleep(for: wait)
                guard !Task.isCancelled, let self else { return }
                guard let ip = self.selectedDevice?.ip else { return }
                let wasAway = self.tvOnline[ip] == false        // then the check itself calls remoteBack
                await self.checkOnline(force: true)
                guard !Task.isCancelled, self.selectedDevice?.ip == ip, self.lastCheck[ip] == true else { continue }
                if !wasAway { self.remoteBack() }
                // the old socket of an LG or a Samsung may take a while to be found dead: looked at again
                if !self.isNetTVSelected, !self.isSamsungSelected { return }
            }
        }
    }

    // MARK: - a pairing mark dropped before

    /// The mark was dropped (the TV refused this Mac once), the certificate is still here: when the
    /// TV answers, one quiet attempt per run finds out whether it trusts this Mac after all.
    /// Nothing shows on the TV, and nothing on the panel when it still refuses.
    func tryDroppedPairing(_ host: String) {
        guard let atv, !tvPaired, tvPairing == .idle, !isSamsungSelected, !isNetTVSelected,
              quietTries[host, default: 0] < Self.maxQuietTries, !quietTrying.contains(host),
              atv.store.hasDroppedMark(host) else { return }
        quietTrying.insert(host)
        Task { [weak self] in
            defer { self?.quietTrying.remove(host) }
            guard await atv.mayTry(host: host), let self, self.selectedDevice?.ip == host,
                  self.tvPairing == .idle, self.quietTries[host, default: 0] < Self.maxQuietTries else { return }
            self.quietTries[host, default: 0] += 1
            ATVLog.shared.log("app", "\(host) isn't marked paired; one quiet attempt")
            self.watchATVEvents()
            do {
                try await atv.connect(host: host)
                if self.selectedDevice?.ip == host { self.refreshTVPairedState() }
            } catch ATVError.tlsHandshakeFailed, ATVError.notPaired {
                self.quietTries[host] = Self.maxQuietTries      // the TV's own "no"
            } catch {}                                          // no answer: once more later, not for ever
        }
    }

    /// The remote session is up (AppState's event watcher).
    func atvLinkUp() {
        if let ip = selectedDevice?.ip { atvLink.connected(host: ip) }
        staleLink = false
        if TVConnectionText.isLinkError(lastError) || errorFix == .pairAgain { lastError = nil }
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
            // dropped at once: that was heard already, and "up" now would stand for good
            guard await atv.isUp(ip) else { throw ATVError.connectionClosed }
            // another TV was chosen as this one came up: it isn't that one's link
            guard !Task.isCancelled, self?.selectedDevice?.ip == ip else { throw ATVError.superseded }
            self?.atvLinkUp()
        }
    }

    // MARK: - live typing

    /// Live typing sets the TV's whole field: Kodi, whose text sets it. Everywhere else
    /// (the remote, ADB `input text`, a Fire TV) text is added and Del removes.
    public var liveTypingSetsWholeField: Bool { netTVTypingSetsWholeField }

    public var isFireTVSelected: Bool { selectedNetTV?.kind == .firetv }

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
        let ip = selectedDevice?.ip
        if usesATVSession {
            _ = await ownKeyboardSettled()
            guard selectedDevice?.ip == ip else { return false }          // another TV was chosen meanwhile: not a letter for it
            if tvHasOwnKeyboard {
                // the first character that wouldn't arrive holds the line; it stays in FlingPort's field
                guard OwnKeyboard.types(field) else {
                    if ownKeyboardHint == nil { lastError = OwnKeyboard.noLetters }
                    return false
                }
                // letters from before the focus moved aren't ours to delete any more
                if case .delete(let n) = step {
                    for _ in 0..<n where ownKeyboard.count > 0 { guard selectedDevice?.ip == ip, await liveKey(LiveTyping.delKey) else { return false } }
                    return true
                }
            }
        }
        switch step {
        case .delete(let n):
            for _ in 0..<n { guard selectedDevice?.ip == ip, await liveKey(LiveTyping.delKey) else { return false } }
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
    /// KEYCODE_DEL (Android key codes, as the remote sends them).
    public static let delKey: Int32 = 67
}
