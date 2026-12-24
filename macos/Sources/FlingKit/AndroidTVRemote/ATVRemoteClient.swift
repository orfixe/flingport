import Foundation

/// The remote-control session on port 6466 (remotemessage.proto), ported from
/// androidtvremote2 remote.py: configure/set-active handshake, ping keepalive,
/// key injection, power state, app reporting, IME text, and voice streaming.
public actor ATVRemoteClient {

    public enum Event: Sendable, Equatable {
        case connected
        case powerChanged(Bool)
        /// Foreground app package, or nil when it goes away. Requires the IME
        /// feature (negotiated by default).
        case appChanged(String?)
        /// The TV's own volume on its own scale (port: RemoteSetVolumeLevel).
        case volumeChanged(level: Int, max: Int, muted: Bool)
        /// Port: the TV's text field opened, changed or closed.
        case textField(ATVTextField)
        case disconnected
    }

    /// From the latest RemoteStart — the TV pushes one on connect and again
    /// whenever power flips.
    public private(set) var isOn = false
    public private(set) var isConnected = false
    /// Foreground app package (e.g. "com.google.android.youtube.tv"), nil if
    /// unknown or the launcher is showing.
    public private(set) var currentApp: String?

    typealias TransportFactory = @Sendable (_ host: String, _ port: UInt16) throws -> ATVTransporting

    private let store: ATVCertificateStore
    private let enableVoice: Bool
    /// Test seam; nil means the production TLS transport with the stored
    /// identity.
    private let transportFactory: TransportFactory?
    /// Latched when a TV closed the configure exchange with VOICE requested;
    /// later connects mirror the reference's voice-off negotiation.
    private var voiceRejectedByTV = false
    /// True once `start()` returned during the current/last connect attempt —
    /// the boundary between "couldn't reach or complete TLS" and "the TV
    /// dropped the negotiated session".
    private var tlsEstablishedInLastConnect = false
    /// The host of the live session; nil while disconnected. Lets the facade
    /// notice a host switch instead of steering the wrong TV.
    public private(set) var connectedHost: String?
    private var connection: ATVTransporting?
    /// Port: the host `connection` goes to, from the start of its connect.
    private var connectionHost: String?
    private var readTask: Task<Void, Never>?
    private let listeners = Listeners()
    private var activeFeatures: ATVRemoteMessage.Features

    // IME counters the TV pushes when a text field is focused; text entry is a
    // no-op on the TV until these are non-zero.
    private var imeCounter: UInt64 = 0
    private(set) var imeFieldCounter: UInt64 = 0

    // Voice session state.
    private var voiceSession: UInt64?
    private var voiceBeginContinuation: CheckedContinuation<UInt64, Error>?
    private var voiceTimeoutTask: Task<Void, Never>?

    /// The server pings every 5s when idle and drops clients after 3 unanswered
    /// pings; mirroring remote.py, a 16s silence means the link is dead.
    private static let idleTimeout: TimeInterval = 16
    /// Matches remote.py VOICE_SESSION_TIMEOUT.
    private static let voiceBeginTimeout: TimeInterval = 2

    public init(store: ATVCertificateStore = .shared, enableVoice: Bool = false) {
        self.init(store: store, enableVoice: enableVoice, transportFactory: nil)
    }

    init(store: ATVCertificateStore = .shared,
         enableVoice: Bool = false,
         imeAnswerWait: TimeInterval = 0.3,
         transportFactory: TransportFactory?) {
        self.imeAnswerWait = imeAnswerWait
        self.store = store
        self.enableVoice = enableVoice
        self.transportFactory = transportFactory
        self.activeFeatures = ATVRemoteMessage.Features.requested(voice: enableVoice)
    }

    /// Connects and completes the handshake, returning once RemoteStart makes
    /// `isOn` valid. A `tlsHandshakeFailed` here usually means the TV no
    /// longer holds the client certificate and pairing is needed.
    ///
    /// When VOICE was requested and the TV closes during the configure
    /// exchange (after TLS succeeded), the connect is retried once without
    /// VOICE and voice stays off for this client. The field-tested reference
    /// never sends the VOICE bit — androidtv_remote.py defaults
    /// `enable_voice=False` — so firmware that objects to it gets exactly the
    /// reference's bytes on the retry.
    public func connect(host: String, port: UInt16 = 6466) async throws {
        let voiceRequested = enableVoice && !voiceRejectedByTV
        do {
            try await connectOnce(host: host, port: port, voice: voiceRequested)
        } catch let error where !Task.isCancelled && Self.shouldRetryWithoutVoice(
            after: error, voiceRequested: voiceRequested, tlsEstablished: tlsEstablishedInLastConnect) {
            ATVLog.shared.log("remote", "handshake failed with VOICE requested (\(error)); retrying without voice")
            voiceRejectedByTV = true
            try await connectOnce(host: host, port: port, voice: false)
        }
    }

    /// A close after TLS came up but before RemoteStart is the only failure
    /// shape a rejected feature bit can produce. Pre-TLS failures (host down,
    /// refused, unreachable), TLS-stage failures (`tlsHandshakeFailed`), and
    /// silence (`connectionTimeout`) cannot be the voice bit's doing, so they
    /// neither retry nor latch voice off.
    static func shouldRetryWithoutVoice(after error: Error, voiceRequested: Bool, tlsEstablished: Bool) -> Bool {
        guard voiceRequested, tlsEstablished else { return false }
        switch error {
        case ATVError.connectionClosed, ATVError.connectionFailed:
            return true
        default:
            return false
        }
    }

    private func connectOnce(host: String, port: UInt16, voice: Bool) async throws {
        // If this connect replaces a live session, subscribers must hear
        // exactly one .disconnected unless a new session takes its place.
        let replacedLiveSession = isConnected
        teardown(emitDisconnected: false)
        tlsEstablishedInLastConnect = false
        activeFeatures = ATVRemoteMessage.Features.requested(voice: voice)
        ATVLog.shared.log("remote", "connect \(host):\(port) requesting features=0x\(String(activeFeatures.rawValue, radix: 16))")

        let connection: ATVTransporting
        do {
            if let transportFactory {
                connection = try transportFactory(host, port)
            } else {
                connection = ATVFramedConnection(host: host, port: port,
                                                 identity: try store.loadIdentity(for: host))
            }
        } catch {
            if replacedLiveSession { emit(.disconnected) }
            throw error
        }
        self.connection = connection
        connectionHost = host
        do {
            // Port: a connect cancelled during TCP / TLS ends now, not after start()'s own 15 s.
            try await withTaskCancellationHandler {
                try await connection.start()
            } onCancel: {
                connection.cancel()
            }
            tlsEstablishedInLastConnect = true
            // The TV opens with RemoteConfigure → RemoteSetActive → RemoteStart;
            // handle() answers the first two and returns power state on the third.
            var started: Bool?
            while started == nil {
                let message = try await withATVDeadline(seconds: Self.idleTimeout,
                                                        onDeadline: { connection.cancel() }) {
                    try await connection.receiveMessage()
                }
                started = try await handle(message, on: connection)
            }
            // Port: torn down while the last message was on its way here.
            guard self.connection === connection else { throw ATVError.superseded }
            store.sawTV(host, certificate: connection.serverCertificateDER, accepted: true)   // port: key vault
            isConnected = true
            connectedHost = host
            isOn = started ?? false
            ATVLog.shared.log("remote", "handshake complete active=0x\(String(activeFeatures.rawValue, radix: 16)) isOn=\(isOn)")
            emit(.connected)
            emit(.powerChanged(isOn))
        } catch {
            ATVLog.shared.log("remote", "connect failed: \(error)")
            if case ATVError.tlsHandshakeFailed = error {    // port: is another TV at this address now?
                store.sawTV(host, certificate: connection.serverCertificateDER, accepted: false)
            }
            if self.connection === connection {
                teardown(emitDisconnected: replacedLiveSession)
            } else {
                // Superseded by a newer connect: clean up only this attempt's
                // transport; the newer connect owns the shared state now.
                connection.cancel()
            }
            throw error
        }
        readTask = Task { [weak self] in
            await self?.runReadLoop(on: connection)
        }
    }

    /// Injects a SHORT key press (remote.py send_key_command).
    public func sendKey(_ keyCode: Int32) async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        // Port: Dels go one after another without waiting (they carry no field number, the TV
        // takes them in order); the next text waits for the TV to answer them all
        let editsField = keyCode == Self.delKeyCode
        try await connection.send(ATVRemoteMessage.keyInject(keyCode: keyCode))
        if editsField { noteImeEditSent() }
    }

    /// KEYCODE_DEL: deletes in the TV's text field, which then gets a new number.
    static let delKeyCode: Int32 = 67
    /// Port: our edits and Dels the TV hasn't answered yet (each answer brings the field's new
    /// number). The next text edit waits for all of them (at most `imeAnswerWait` after the last
    /// sign of life): sent sooner, it would carry an old number and the TV would drop it (fast
    /// typing lost letters).
    private var imeUnanswered = 0
    private var imeLastSign = Date.distantPast
    private let imeAnswerWait: TimeInterval

    private func waitForImeAnswer() async {
        while imeUnanswered > 0, isConnected, Date().timeIntervalSince(imeLastSign) < imeAnswerWait {
            try? await Task.sleep(nanoseconds: 5_000_000)
        }
        imeUnanswered = 0
    }

    private func noteImeEditSent() {
        // a field the TV hasn't numbered isn't answered either
        guard imeFieldCounter != 0 else { return }
        imeUnanswered += 1
        imeLastSign = Date()
    }

    private func noteImeAnswer() {
        if imeUnanswered > 0 { imeUnanswered -= 1 }
        imeLastSign = Date()
    }

    /// Port: key down / key up, for a held key.
    func sendKey(_ keyCode: Int32, down: Bool) async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        try await connection.send(ATVRemoteMessage.keyInject(keyCode: keyCode,
                                                             direction: down ? .startLong : .endLong))
    }

    /// KEYCODE_POWER toggles: the same key wakes a sleeping TV and sleeps an
    /// awake one. `isOn` follows via the RemoteStart the TV pushes after.
    public func powerToggle() async throws {
        try await sendKey(ATVKeyCode.power)
    }

    /// Launches an app by deep link (remote.py send_launch_app_command).
    public func launchApp(link: String) async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        try await connection.send(ATVRemoteMessage.appLinkLaunch(link: link))
    }

    /// Commits text through the IME (remote.py send_text). Only takes effect
    /// when a text field is focused on the TV: otherwise the counters this
    /// echoes were never sent and the TV drops the edit.
    public func sendText(_ text: String) async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        guard !text.isEmpty else { throw ATVError.invalidText }
        await waitForImeAnswer()
        try await connection.send(ATVRemoteMessage.imeBatchEdit(text: text,
                                                                imeCounter: imeCounter,
                                                                fieldCounter: imeFieldCounter))
        noteImeEditSent()
    }

    // MARK: - voice

    /// Opens a voice session: sends KEYCODE_SEARCH, waits for the TV's
    /// RemoteVoiceBegin, then echoes it back (remote.py start_voice). Requires
    /// the VOICE feature to have been negotiated.
    public func beginVoice() async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        guard activeFeatures.contains(.voice) else { throw ATVError.voiceNotEnabled }
        // A pending continuation means another beginVoice is mid-flight;
        // overwriting it would leak the first caller forever.
        guard voiceSession == nil, voiceBeginContinuation == nil else { throw ATVError.voiceSessionActive }

        let sessionId = try await withCheckedThrowingContinuation { (cont: CheckedContinuation<UInt64, Error>) in
            // Register before sending, like the reference (start_voice creates
            // the future, then sends KEYCODE_SEARCH): a fast TV answer must
            // find the continuation, not a nil slot.
            voiceBeginContinuation = cont
            // The TV may never answer (older devices, no mic); don't hang.
            voiceTimeoutTask = Task { [weak self] in
                try? await Task.sleep(nanoseconds: UInt64(Self.voiceBeginTimeout * 1_000_000_000))
                // A cancelled timer must not fire into a later session's wait.
                guard !Task.isCancelled else { return }
                await self?.timeOutVoiceBegin()
            }
            Task { [weak self] in
                do { try await connection.send(ATVRemoteMessage.keyInject(keyCode: ATVKeyCode.search)) }
                catch { await self?.failVoiceBegin(error) }
            }
        }
        voiceSession = sessionId
        try await connection.send(ATVRemoteMessage.voiceBegin(sessionId: sessionId))
    }

    /// Streams one PCM chunk (16-bit, mono, 8000 Hz). Under-sized chunks are
    /// zero-padded and over-sized ones split, matching send_voice_chunk — the
    /// TV drops the connection on a chunk larger than 20 KB.
    public func sendVoice(pcm: Data) async throws {
        guard isConnected, let connection else { throw ATVError.notConnected }
        guard let session = voiceSession else { throw ATVError.voiceSessionInactive }

        var chunk = pcm
        if chunk.count < ATVRemoteMessage.voiceChunkMinSize {
            chunk.append(Data(count: ATVRemoteMessage.voiceChunkMinSize - chunk.count))
        }
        var offset = 0
        while offset < chunk.count {
            let end = min(offset + ATVRemoteMessage.voiceChunkSize, chunk.count)
            let slice = chunk.subdata(in: offset ..< end)
            try await connection.send(ATVRemoteMessage.voicePayload(sessionId: session, samples: slice))
            offset = end
        }
    }

    /// Ends the voice session (remote.py end_voice). Idempotent.
    public func endVoice() async throws {
        guard let session = voiceSession else { return }
        voiceSession = nil
        guard isConnected, let connection else { return }
        try await connection.send(ATVRemoteMessage.voiceEnd(sessionId: session))
    }

    /// The app `host` named last in this session.
    func appOnScreen(_ host: String) -> String? { connectedHost == host ? currentApp : nil }

    /// Connection, power, and foreground-app changes. Each call returns an
    /// independent stream, and events are not replayed, so read `isOn` /
    /// `currentApp` for the current state.
    ///
    /// Listened to from the moment this returns: nothing waits its turn, so a connect right after it can't be faster.
    public nonisolated func events() -> AsyncStream<Event> { listeners.add() }

    // MARK: - internals

    /// Who hears the events; behind a lock of its own, not the actor's queue.
    private final class Listeners: @unchecked Sendable {
        private let lock = NSLock()
        private var all: [UUID: AsyncStream<Event>.Continuation] = [:]

        func add() -> AsyncStream<Event> {
            let (stream, continuation) = AsyncStream.makeStream(of: Event.self)
            let id = UUID()
            continuation.onTermination = { [weak self] _ in self?.remove(id) }
            lock.lock(); all[id] = continuation; lock.unlock()
            return stream
        }
        private func remove(_ id: UUID) { lock.lock(); all[id] = nil; lock.unlock() }
        func tell(_ event: Event) {
            lock.lock(); let now = Array(all.values); lock.unlock()
            for c in now { c.yield(event) }
        }
    }

    private func emit(_ event: Event) {
        listeners.tell(event)
    }

    private func timeOutVoiceBegin() {
        guard let cont = voiceBeginContinuation else { return }
        voiceBeginContinuation = nil
        voiceTimeoutTask = nil
        cont.resume(throwing: ATVError.voiceTimeout)
    }

    /// The KEYCODE_SEARCH send failed, so no RemoteVoiceBegin is coming.
    private func failVoiceBegin(_ error: Error) {
        guard let cont = voiceBeginContinuation else { return }
        voiceBeginContinuation = nil
        voiceTimeoutTask?.cancel()
        voiceTimeoutTask = nil
        cont.resume(throwing: error)
    }

    /// Answers whatever the server sent (remote.py `_handle_message`); returns
    /// RemoteStart.started when present so connect() can detect readiness.
    private func handle(_ data: Data, on connection: ATVTransporting) async throws -> Bool? {
        let message = try ATVRemoteMessage.parse(data)
        if let supported = message.configureFeatures {
            // Only advertise features both sides support (remote.py
            // `_active_features &= supported_features`). `activeFeatures`
            // starts as this connect's request, so a voice-less retry stays
            // voice-less here.
            activeFeatures = activeFeatures.intersection(supported)
            ATVLog.shared.log("remote", "recv RemoteConfigure code1=0x\(String(supported.rawValue, radix: 16)); send reply active=0x\(String(activeFeatures.rawValue, radix: 16))")
            try await connection.send(ATVRemoteMessage.configureReply(features: activeFeatures))
        }
        if message.hasSetActive {
            ATVLog.shared.log("remote", "recv RemoteSetActive; send active=0x\(String(activeFeatures.rawValue, radix: 16))")
            try await connection.send(ATVRemoteMessage.setActive(features: activeFeatures))
        }
        if let val1 = message.pingVal1 {
            try await connection.send(ATVRemoteMessage.pingResponse(val1: val1))
        }
        if let reported = message.currentApp {
            // "" means the foreground app went away.
            let app = reported.isEmpty ? nil : reported
            if app != currentApp {
                currentApp = app
                emit(.appChanged(app))
            }
        }
        // the TV's current counters replace ours; a batch-edit echo (1/1 on Google TV) only raises them
        if let counter = message.imeCounter, message.imeFromKeyInject || counter > imeCounter { imeCounter = counter }
        if let v = message.volume { emit(.volumeChanged(level: v.level, max: v.max, muted: v.muted)) }
        if let field = message.textField { emit(.textField(field)) }
        if let fieldCounter = message.imeFieldCounter, message.imeFromKeyInject || message.imeFieldFromShow || fieldCounter > imeFieldCounter { imeFieldCounter = fieldCounter }
        if message.imeFieldFromShow || message.imeFromKeyInject { noteImeAnswer() }
        // port: neither these nor sendText are logged: a line for every letter typed
        if let sessionId = message.voiceBeginSessionId, let cont = voiceBeginContinuation {
            voiceBeginContinuation = nil
            voiceTimeoutTask?.cancel()
            voiceTimeoutTask = nil
            cont.resume(returning: sessionId)
        }
        if let started = message.started {
            ATVLog.shared.log("remote", "recv RemoteStart started=\(started)")
        }
        return message.started
    }

    private func runReadLoop(on connection: ATVTransporting) async {
        while self.connection === connection {
            do {
                let message = try await withATVDeadline(seconds: Self.idleTimeout,
                                                        onDeadline: { connection.cancel() }) {
                    try await connection.receiveMessage()
                }
                if let started = try await handle(message, on: connection), started != isOn {
                    isOn = started
                    emit(.powerChanged(started))
                }
            } catch {
                // Stale loop from a superseded connection: someone already
                // reconnected or tore down; nothing to report.
                if self.connection === connection {
                    ATVLog.shared.log("remote", "session ended: \(error)")
                    teardown(emitDisconnected: true)
                }
                return
            }
        }
    }

    /// Ends the session, or the connect in progress, on purpose (another TV was chosen).
    /// Port: one to `host` is kept.
    public func disconnect(keeping host: String? = nil) {
        if let host, connectionHost == host { return }
        teardown(emitDisconnected: isConnected)
    }

    private func teardown(emitDisconnected: Bool) {
        readTask?.cancel()
        readTask = nil
        connection?.cancel()
        connection = nil
        connectionHost = nil
        isConnected = false
        connectedHost = nil
        currentApp = nil
        imeCounter = 0
        imeFieldCounter = 0
        imeUnanswered = 0
        voiceSession = nil
        voiceTimeoutTask?.cancel()
        voiceTimeoutTask = nil
        if let cont = voiceBeginContinuation {
            voiceBeginContinuation = nil
            cont.resume(throwing: ATVError.connectionClosed)
        }
        if emitDisconnected { emit(.disconnected) }
    }
}
