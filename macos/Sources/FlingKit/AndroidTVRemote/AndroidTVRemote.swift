import Foundation
import Security

/// Errors surfaced by the Android TV remote subsystem. String payloads keep the
/// enum Equatable so UI code can match on cases.
public enum ATVError: Error, Equatable {
    case connectionFailed(String)
    /// The server aborted the TLS handshake itself (alert, or reset right
    /// after TCP came up). On port 6466 this is the signature of the TV no
    /// longer trusting the client certificate — the fix is re-pairing, not
    /// retrying. Payload is the verbatim NWError text.
    case tlsHandshakeFailed(String)
    case connectionClosed
    case connectionTimeout
    case notConnected
    case pairingNotStarted
    /// Pairing status other than STATUS_OK — 402 is a rejected secret.
    case serverStatus(UInt64)
    case unexpectedMessage
    case invalidPIN(String)
    case certificateFailure(String)
    case noHostConfigured
    case notPaired
    case invalidText
    /// Voice was not negotiated — construct the facade with `enableVoice: true`.
    case voiceNotEnabled
    case voiceSessionActive
    case voiceSessionInactive
    /// The TV never answered KEYCODE_SEARCH with RemoteVoiceBegin.
    case voiceTimeout
    /// Port: the remote is waiting to retry a refused handshake with this TV;
    /// the command was dropped instead of running seconds late.
    case reconnecting
    /// Port: the command waited for a connect that needed a retry wait, so it
    /// was dropped rather than delivered late. Nothing to tell the user.
    case commandDropped
    /// Port: the connect was stopped on purpose (another TV chosen, pairing
    /// started, the app closing). Nothing to tell the user.
    case superseded
}

/// App-facing facade over the Android TV Remote protocol v2 client: one-time
/// pairing on port 6467, then the power/key session on port 6466. Call order
/// is `hasPairing`, `startPairing`, `finishPairing`, then any session method.
public actor AndroidTVRemote {

    public let store: ATVCertificateStore
    private let clientName: String
    private let remote: ATVRemoteClient
    private var pairing: ATVPairingClient?
    private var pairingHost: String?
    private var lastHost: String?
    /// Single in-flight connect, joined by overlapping callers so a second
    /// connect can't tear down the first one's fresh session.
    /// The task's result is true when the connect had to wait for a retry.
    private var inflightConnect: (id: UUID, host: String, task: Task<Bool, Error>)?

    // Port (as on Windows / Linux / Android): a TV that has just woken up or
    // restarted can drop the first TLS handshakes, which looks exactly like
    // "the TV forgot this Mac". For a paired TV, try again after these waits
    // before believing it and dropping the pairing mark.
    static let defaultRetryWaits: [TimeInterval] = [2, 4, 6]
    /// After the TV refused this Mac, no retries / extra attempts for this long.
    static let defaultRefusalMemory: TimeInterval = 60
    /// Port (as on Android `Atv.rejectedLong`): the pairing mark is dropped only when the TV
    /// has refused this Mac's certificate for longer than this, at least `distrustCount` times.
    /// A TV waking up or restarting refuses for a few seconds; that isn't "forgotten".
    static let defaultDistrustAfter: TimeInterval = 60
    static let distrustCount = 3
    /// A refusal streak older than this starts over.
    static let streakReset: TimeInterval = 5 * 60
    private let distrustAfter: TimeInterval
    /// The clock refusals are timed by (tests move it by hand).
    private let now: @Sendable () -> Date
    /// Host -> the current refusal streak (first, count, last).
    private var refusals: [String: (first: Date, count: Int, last: Date)] = [:]
    private let retryWaits: [TimeInterval]
    private let refusalMemory: TimeInterval
    /// Port (as on Android): a key pressed while the remote reconnects waits for it this
    /// long; a key older than this is not sent late (it would land on whatever is on screen by then).
    static let defaultKeyWait: TimeInterval = 2
    private let keyWait: TimeInterval
    /// Port (as on Android `Atv.MAX_PENDING`): at most this many keys wait for a reconnect;
    /// one more is dropped (`commandDropped`, nothing red) instead of piling up.
    static let maxWaitingKeys = 3
    /// Keys waiting for a reconnect right now.
    public private(set) var waitingKeys = 0
    /// The keys on their way, in the order they were pressed (`inTurn`).
    private var keyLine: [UUID] = []
    /// Host -> when the TV last refused this Mac (after the retries).
    private var refusedAt: [String: Date] = [:]
    /// Hosts whose pairing mark FlingPort dropped in this run: one later attempt
    /// may still find the TV trusts the certificate, which restores the mark. The vault
    /// remembers them across restarts (`hasDroppedMark`).
    private var droppedMarks: Set<String> = []
    /// The host a connect is waiting to retry, nil otherwise.
    public private(set) var waitingHost: String?

    /// `enableVoice` negotiates the VOICE feature so `beginVoice`/`sendVoice`
    /// work. Off by default: once negotiated, KEYCODE_SEARCH puts the TV into
    /// mic-listening mode instead of opening typed search.
    public init(clientName: String = "Fling",
                store: ATVCertificateStore = .shared,
                enableVoice: Bool = false) {
        self.init(clientName: clientName, store: store,
                  remote: ATVRemoteClient(store: store, enableVoice: enableVoice),
                  retryWaits: Self.defaultRetryWaits)
    }

    /// Test seam: a remote with an injected transport.
    init(clientName: String = "Fling",
         store: ATVCertificateStore = .shared,
         remote: ATVRemoteClient,
         retryWaits: [TimeInterval] = AndroidTVRemote.defaultRetryWaits,
         refusalMemory: TimeInterval = AndroidTVRemote.defaultRefusalMemory,
         keyWait: TimeInterval = AndroidTVRemote.defaultKeyWait,
         distrustAfter: TimeInterval = AndroidTVRemote.defaultDistrustAfter,
         now: @escaping @Sendable () -> Date = { Date() }) {
        self.distrustAfter = distrustAfter
        self.now = now
        self.clientName = clientName
        self.store = store
        self.remote = remote
        self.retryWaits = retryWaits
        self.refusalMemory = refusalMemory
        self.keyWait = keyWait
    }

    // MARK: - pairing

    /// Client-side record only: the identity exists and this host acked the
    /// secret once. The TV clearing its side surfaces as a TLS failure on
    /// `connect`, which is the signal to re-pair.
    public nonisolated func hasPairing(host: String) -> Bool {
        store.hasIdentity(for: host) && store.pairedHosts().contains(host)
    }

    /// When this returns, the TV is displaying a 6-hex-character PIN.
    public func startPairing(host: String) async throws {
        // A connect still running for the old pairing could otherwise fail after this
        // pairing succeeds and drop the fresh mark (upstream PR #16).
        inflightConnect?.task.cancel()
        await pairing?.cancel()
        let client = ATVPairingClient(clientName: clientName, store: store)
        pairing = client
        pairingHost = host
        try await client.start(host: host)
    }

    public func finishPairing(pin: String) async throws {
        guard let pairing, let pairingHost else { throw ATVError.pairingNotStarted }
        try await pairing.finish(pin: pin)
        store.recordPairing(pairingHost)
        refusedAt[pairingHost] = nil
        refusals[pairingHost] = nil         // the old pairing's refusals say nothing about this one
        droppedMarks.remove(pairingHost)
        self.pairing = nil
        self.pairingHost = nil
    }

    public func cancelPairing() async {
        await pairing?.cancel()
        pairing = nil
        pairingHost = nil
    }

    // MARK: - remote session

    public func connect(host: String) async throws {
        _ = try await connectTracked(host: host)
    }

    /// Port: `connect`, returning true when it had to wait for a retry — a
    /// command that waited for it is stale by now.
    func connectTracked(host: String) async throws -> Bool {
        guard hasPairing(host: host) || mayTry(host: host) else { throw ATVError.notPaired }
        // Port: a press while the connect waits to retry would land 2-12 s late.
        if waitingHost == host { throw ATVError.reconnecting }
        lastHost = host
        // A connect to a different host (or one already stopped) is settling;
        // let it finish so two teardowns can't interleave. Its outcome is that
        // caller's to handle, not ours. Loop: while this call waited, another
        // caller may have registered its own attempt.
        while let inflight = inflightConnect {
            if inflight.host == host, !inflight.task.isCancelled { return try await inflight.task.value }
            inflight.task.cancel()
            _ = try? await inflight.task.value
            if inflightConnect?.id == inflight.id { inflightConnect = nil }
            // Port: yet another TV was asked for meanwhile: that one wins.
            guard lastHost == host else { throw ATVError.superseded }
        }
        let id = UUID()
        let task = Task { try await self.connectWithRetries(host: host) }
        inflightConnect = (id, host, task)
        // Identity-checked: while this call awaited, a joiner may have
        // resumed first and a later call registered its own attempt.
        defer { if inflightConnect?.id == id { inflightConnect = nil } }
        return try await task.value
    }

    /// Port: not marked paired, but worth one attempt — FlingPort dropped the mark
    /// itself earlier, and the TV may trust this Mac all the same.
    public func mayTry(host: String) -> Bool {
        store.hasIdentity(for: host) && (droppedMarks.contains(host) || store.hasDroppedMark(host))
            && !recentlyRefused(host)
    }

    public func recentlyRefused(_ host: String) -> Bool {
        guard let at = refusedAt[host] else { return false }
        return now().timeIntervalSince(at) < refusalMemory
    }

    /// Ends the session and any connect still in progress, so nothing from the
    /// previous TV reaches the app once another TV is chosen (upstream PR #16).
    /// Port: what already goes to `host`, the new TV, is kept.
    public func disconnect(keeping host: String? = nil) async {
        if lastHost != host { lastHost = nil }       // a key still waiting for the old TV is dropped
        if let inflight = inflightConnect, inflight.host != host { inflight.task.cancel() }
        await remote.disconnect(keeping: host)
    }

    /// The router gave a paired TV a new address: the pairing follows it, and
    /// whatever device later gets the old address isn't treated as paired.
    public func movePairing(from old: String, to new: String) {
        guard old != new else { return }
        if droppedMarks.remove(old) != nil { droppedMarks.insert(new) }
        store.movePairing(from: old, to: new)
        refusals[old] = nil
    }

    /// Port: another TV (or the same one, renamed) answers on a paired address. It isn't taken
    /// for paired; one key press may still find out that it trusts this Mac (`mayTry`).
    func doubtPairing(host: String) {
        guard store.pairedHosts().contains(host) else { return }
        store.doubtPairing(host)
        droppedMarks.insert(host)
        refusals[host] = nil
    }

    /// Port: ends a retry wait at once (another TV chosen, the app closing).
    public func stopReconnecting() {
        guard waitingHost != nil else { return }
        inflightConnect?.task.cancel()
    }

    /// Port: the TLS refusal policy around `ATVRemoteClient.connect`.
    private func connectWithRetries(host: String) async throws -> Bool {
        let wasPaired = hasPairing(host: host)
        let waits = wasPaired && !recentlyRefused(host) ? retryWaits : []
        var waited = false
        var attempt = 0
        while true {
            do {
                try await remote.connect(host: host)
                break
            } catch ATVError.tlsHandshakeFailed(let detail) {
                if Task.isCancelled { throw ATVError.superseded }
                // Port: the certificate it showed is another TV's (key vault): this address isn't
                // the paired TV any more, and its pairing is kept for where it went.
                if wasPaired, !hasPairing(host: host) { throw ATVError.notPaired }
                // Port (as on Android and the PC): only an alert about the certificate counts as "no".
                // A reset or a handshake cut short is retried, and the pairing stays.
                let distrusted = Self.namesCertificate(detail) && countRefusal(host)
                guard attempt < waits.count else {
                    guard distrusted || !store.pairedHosts().contains(host) else {
                        // Refused, but not for long enough to believe it: keep the pairing and
                        // let the caller try again later (the reconnect waits 1, 2, 4 … 30 s).
                        ATVLog.shared.log("remote", "\(host) refused this Mac (\(detail)); not for a minute yet, pairing kept")
                        throw ATVError.reconnecting
                    }
                    refusedAt[host] = now()
                    if store.pairedHosts().contains(host) {
                        // The TV really has forgotten this Mac: the panel offers "Pair with TV".
                        store.removePairedHost(host)
                        droppedMarks.insert(host)
                        ATVLog.shared.log("remote", "\(host) refused this Mac after \(attempt + 1) attempts (\(detail)); pairing mark dropped")
                    }
                    throw ATVError.tlsHandshakeFailed(detail)
                }
                let wait = waits[attempt]
                attempt += 1
                ATVLog.shared.log("remote", "\(host) TLS refused (\(detail)); retry \(attempt)/\(waits.count) in \(wait) s")
                waitingHost = host
                do {
                    try await Task.sleep(nanoseconds: UInt64(wait * 1_000_000_000))
                } catch {
                    waitingHost = nil
                    ATVLog.shared.log("remote", "\(host) retry wait stopped")
                    throw ATVError.superseded
                }
                waitingHost = nil
                waited = true
                // Paired again or forgotten meanwhile: this attempt is no longer wanted.
                guard hasPairing(host: host) else { throw ATVError.superseded }
            } catch {
                if Task.isCancelled { throw ATVError.superseded }
                throw error
            }
        }
        if !store.pairedHosts().contains(host) {
            // The TV accepted the certificate, so it does trust this Mac: the
            // mark was lost, not the pairing.
            store.recordPairedHost(host)
            ATVLog.shared.log("remote", "\(host) still trusts this Mac; pairing mark restored")
        }
        droppedMarks.remove(host)
        refusedAt[host] = nil
        refusals[host] = nil
        return waited
    }

    /// Does the TLS failure (NWError's text, "-9825: …") name this Mac's certificate? Not a reset,
    /// a broken pipe or -9806 (closed without a word): a TV starting up or short of memory does
    /// those too, and a pairing lost to one is the person's to redo.
    static func namesCertificate(_ detail: String) -> Bool {
        guard let code = Int32(detail.prefix { $0 == "-" || ($0.isASCII && $0.isNumber) }) else { return false }
        return [errSSLPeerBadCert, errSSLPeerUnsupportedCert, errSSLPeerCertRevoked, errSSLPeerCertExpired,
                errSSLPeerCertUnknown, errSSLPeerUnknownCA].contains(code)
    }

    /// Counts one refusal by `host`; true when they have gone on for over `distrustAfter`
    /// (at least `distrustCount` of them).
    private func countRefusal(_ host: String) -> Bool {
        let now = self.now()
        var r = refusals[host] ?? (now, 0, now)
        if now.timeIntervalSince(r.last) > Self.streakReset { r = (now, 0, now) }
        r.count += 1
        r.last = now
        refusals[host] = r
        return r.count >= Self.distrustCount && now.timeIntervalSince(r.first) >= distrustAfter
    }

    /// Power state from the TV's last RemoteStart; meaningful once connected.
    public var isOn: Bool {
        get async { await remote.isOn }
    }

    /// Port: is the session to `host` there now?
    func isUp(_ host: String) async -> Bool {
        let up = await remote.isConnected, at = await remote.connectedHost
        return up && at == host
    }

    /// Toggles power, connecting first if needed. Pass `host` on the first call;
    /// later calls fall back to the last host used.
    public func togglePower(host: String? = nil) async throws {
        try await inTurn(host: host) { try await self.remote.powerToggle() }
    }

    /// Sends any keycode (see `ATVKeyCode`), connecting on demand.
    public func pressKey(_ code: Int32, host: String? = nil) async throws {
        try await inTurn(host: host) { try await self.remote.sendKey(code) }
    }

    /// Port: keys go out in the order they were pressed. Those that waited for the same connect
    /// all woke up at once, and "1 2 3" arrived as "3 1 2".
    private func inTurn(host: String?, _ send: () async throws -> Void) async throws {
        let pressed = Date(), me = UUID()
        keyLine.append(me)
        defer { keyLine.removeAll { $0 == me } }
        try await ensureConnected(host: host, keyPressedAt: pressed)
        while keyLine.first != me {
            try? await Task.sleep(nanoseconds: 2_000_000)
            // late, or another TV was chosen meanwhile
            guard Date().timeIntervalSince(pressed) <= keyWait, host == nil || lastHost == host else { throw ATVError.commandDropped }
        }
        try await send()
    }

    /// Port: key down / key up for a held key, connecting on demand.
    func holdKey(_ code: Int32, down: Bool, host: String? = nil) async throws {
        try await inTurn(host: host) { try await self.remote.sendKey(code, down: down) }
    }

    /// Launches an app, connecting on demand. A bare app id (no URL scheme)
    /// becomes a `market://launch?id=…` link.
    public func launchApp(link: String, host: String? = nil) async throws {
        try await ensureConnected(host: host)
        try await remote.launchApp(link: Self.normalizeAppLink(link))
    }

    /// Commits text via the IME, connecting on demand. Only lands when a text
    /// field is focused on the TV.
    public func sendText(_ text: String, host: String? = nil) async throws {
        try await ensureConnected(host: host)
        try await remote.sendText(text)
    }

    // MARK: - voice

    /// Opens a voice session (KEYCODE_SEARCH → RemoteVoiceBegin handshake).
    /// Requires the facade to have been constructed with `enableVoice: true`.
    public func beginVoice(host: String? = nil) async throws {
        try await ensureConnected(host: host)
        try await remote.beginVoice()
    }

    /// Streams one PCM chunk: 16-bit little-endian, mono, 8000 Hz. Chunks under
    /// 8 KB are zero-padded; over 20 KB are split.
    public func sendVoice(pcm: Data) async throws {
        try await remote.sendVoice(pcm: pcm)
    }

    public func endVoice() async throws {
        try await remote.endVoice()
    }

    /// The app `host` named last in this session.
    func appOnScreen(_ host: String) async -> String? { await remote.appOnScreen(host) }

    /// Connection, power, and foreground-app events from the remote session.
    public nonisolated func events() -> AsyncStream<ATVRemoteClient.Event> {
        remote.events()
    }

    // MARK: - plumbing

    /// Connects when disconnected — and also when connected to a *different*
    /// TV than requested, since sending there would steer the wrong device.
    /// Port: throws `commandDropped` when the connect had to wait for a retry —
    /// the command would arrive seconds after the press.
    /// Port: a key (`keyPressedAt` set) waits up to `keyWait` for a reconnect under way instead
    /// of failing at once, and is dropped (`commandDropped`) when it would go out later than that.
    private func ensureConnected(host: String?, keyPressedAt: Date? = nil) async throws {
        if let host { lastHost = host }
        guard let target = lastHost else { throw ATVError.noHostConfigured }
        if await remote.isConnected, await remote.connectedHost == target { return }
        guard let pressed = keyPressedAt else {
            if try await connectTracked(host: target) { throw ATVError.commandDropped }
            return
        }
        // Port (as on Android): "key dropped: 3 keys wait already".
        guard waitingKeys < Self.maxWaitingKeys else { throw ATVError.commandDropped }
        waitingKeys += 1
        defer { waitingKeys -= 1 }
        while waitingHost == target, Date().timeIntervalSince(pressed) < keyWait {
            try? await Task.sleep(nanoseconds: 20_000_000)
        }
        // Port: another TV was chosen during the wait: this key must not steer the old one again.
        guard lastHost == target else { throw ATVError.commandDropped }
        let up = await remote.isConnected, at = await remote.connectedHost
        if !up || at != target {
            guard hasPairing(host: target) || mayTry(host: target) else { throw ATVError.notPaired }
            if waitingHost == target { throw ATVError.reconnecting }   // still waiting to retry
            // Port: the key waits for the connect only as long as it may still go; the
            // connect itself carries on for the keys after it.
            let join = Task { try await self.connectTracked(host: target) }
            let left = keyWait - Date().timeIntervalSince(pressed)
            guard try await Self.value(of: join, within: left) != nil else { throw ATVError.commandDropped }
        }
        if Date().timeIntervalSince(pressed) > keyWait { throw ATVError.commandDropped }
    }

    /// Port: `task`'s value, or nil once `seconds` have gone by; the task itself is left running.
    static func value<T: Sendable>(of task: Task<T, Error>, within seconds: TimeInterval) async throws -> T? {
        let once = ATVFirstResult<T?>()
        return try await withCheckedThrowingContinuation { cont in
            once.set(cont)
            Task {
                do { once.resume(.success(try await task.value)) } catch { once.resume(.failure(error)) }
            }
            Task {
                try? await Task.sleep(nanoseconds: UInt64(max(seconds, 0) * 1_000_000_000))
                once.resume(.success(nil))
            }
        }
    }

    /// androidtv_remote.py send_launch_app_command: a value without a URL scheme
    /// is a Play Store package id.
    static func normalizeAppLink(_ link: String) -> String {
        hasURLScheme(link) ? link : "market://launch?id=\(link)"
    }

    private static func hasURLScheme(_ link: String) -> Bool {
        guard let range = link.range(of: "://") else { return false }
        let scheme = link[link.startIndex ..< range.lowerBound]
        return !scheme.isEmpty && scheme.allSatisfy { $0.isLetter || $0.isNumber || $0 == "+" || $0 == "-" || $0 == "." }
    }
}

/// Port: resumes a continuation with whichever result comes first.
private final class ATVFirstResult<T: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var cont: CheckedContinuation<T, Error>?
    private var early: Result<T, Error>?

    func set(_ c: CheckedContinuation<T, Error>) {
        lock.lock()
        if let early { lock.unlock(); c.resume(with: early); return }
        cont = c
        lock.unlock()
    }

    func resume(_ r: Result<T, Error>) {
        lock.lock()
        if let c = cont { cont = nil; early = r; lock.unlock(); c.resume(with: r); return }
        if early == nil { early = r }
        lock.unlock()
    }
}
