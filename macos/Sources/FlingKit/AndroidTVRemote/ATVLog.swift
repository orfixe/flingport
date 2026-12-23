import Foundation

/// Append-only diagnostic log at ~/Library/Logs/Fling.log for the Android TV
/// protocol, whose live failures are otherwise invisible: the TV closes
/// without explanation and the interesting part is which handshake step it
/// closed after. Synchronous by design — lines are rare (lifecycle +
/// handshake) and must land before the failure that follows them.
public final class ATVLog: @unchecked Sendable {

    public static let shared = ATVLog(fileURL: defaultURL)

    /// Port: the user's ~/Library/Logs/Fling.log — except under the test runner, whose fake
    /// TVs ("tv", 192.0.2.x) would otherwise fill the user's real log with refusals and
    /// errors that never happened. Tests log to a temporary file instead.
    static var defaultURL: URL {
        if underTests {
            return FileManager.default.temporaryDirectory.appendingPathComponent("Fling-tests.log")
        }
        return FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Logs", isDirectory: true)
            .appendingPathComponent("Fling.log")
    }

    static var underTests: Bool {
        let p = ProcessInfo.processInfo
        return p.environment["XCTestConfigurationFilePath"] != nil
            || p.environment["XCTestBundlePath"] != nil
            || p.processName == "xctest"
            || p.processName.hasPrefix("swiftpm-testing-helper")
            || p.arguments.contains { $0.hasSuffix(".xctest") }
    }

    private let fileURL: URL
    private let lock = NSLock()
    private var handle: FileHandle?
    private var openFailed = false

    private let timestamp: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()

    /// Port: never over 1 MB; the one before it is kept as Fling.log.1 (as guard.log).
    private let maxBytes: UInt64

    public init(fileURL: URL, maxBytes: UInt64 = 1 << 20) {
        self.fileURL = fileURL
        self.maxBytes = maxBytes
    }

    /// `2026-08-29T12:34:56.789Z [tag] message` — one line per call. Logging
    /// must never break the feature it observes, so every failure here is
    /// swallowed and turns the logger into a no-op.
    public func log(_ tag: String, _ message: String) {
        lock.lock()
        defer { lock.unlock() }
        if handle == nil {
            guard !openFailed else { return }
            handle = openHandle()
            if handle == nil { openFailed = true; return }
        }
        let line = "\(timestamp.string(from: Date())) [\(tag)] \(message)\n"
        // Seek every line: other processes (or a second client) may have
        // appended since ours.
        let size = (try? handle?.seekToEnd()) ?? 0
        if size > maxBytes {
            let old = fileURL.appendingPathExtension("1"), fm = FileManager.default
            try? handle?.close()
            try? fm.removeItem(at: old)
            try? fm.moveItem(at: fileURL, to: old)
            handle = openHandle()
            if handle == nil { openFailed = true; return }
        }
        try? handle?.write(contentsOf: Data(line.utf8))
    }

    private func openHandle() -> FileHandle? {
        let fm = FileManager.default
        try? fm.createDirectory(at: fileURL.deletingLastPathComponent(),
                                withIntermediateDirectories: true)
        if !fm.fileExists(atPath: fileURL.path) {
            fm.createFile(atPath: fileURL.path, contents: nil)
        }
        return try? FileHandle(forWritingTo: fileURL)
    }
}
