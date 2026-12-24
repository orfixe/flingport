import AppKit

/// Seam over NSWorkspace so tests can fake which apps are running and
/// frontmost without touching the real workspace.
public protocol RunningAppsReading: Sendable {
    func isRunning(bundleID: String) -> Bool
    func frontmostBundleID() -> String?
}

public struct WorkspaceAppsReader: RunningAppsReading {
    public init() {}

    public func isRunning(bundleID: String) -> Bool {
        // not the whole list read through each time: a third of what an open panel cost
        !NSRunningApplication.runningApplications(withBundleIdentifier: bundleID).isEmpty
    }

    public func frontmostBundleID() -> String? {
        FrontmostAppTracker.shared.frontmostBundleID()
    }
}

/// The app the user is in, looking through FlingPort itself (upstream PR #15). FlingPort
/// becomes the active app while its panel holds the keyboard; the browser resolver must
/// still see the browser the user came from.
public final class FrontmostAppTracker: @unchecked Sendable {
    public static let shared = FrontmostAppTracker()

    private let lock = NSLock()
    private let own = Bundle.main.bundleIdentifier
    private var lastOther: String?
    private var observer: NSObjectProtocol?

    private init() {
        lastOther = Self.pick(current: NSWorkspace.shared.frontmostApplication?.bundleIdentifier,
                              own: own, lastOther: nil)
        observer = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: nil
        ) { [weak self] note in
            let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            self?.activated(app?.bundleIdentifier)
        }
    }

    private func activated(_ bundleID: String?) {
        lock.withLock { lastOther = Self.pick(current: bundleID, own: own, lastOther: lastOther) }
    }

    public func frontmostBundleID() -> String? {
        let current = NSWorkspace.shared.frontmostApplication?.bundleIdentifier
        return lock.withLock { Self.pick(current: current, own: own, lastOther: lastOther) }
    }

    /// The current app, unless it is FlingPort: then the last other app.
    static func pick(current: String?, own: String?, lastOther: String?) -> String? {
        guard let current else { return lastOther }
        return current == own ? lastOther : current
    }
}

/// `@unchecked Sendable` for the same reason as `CattClient`: immutable, and
/// used from detached tasks so `osascript` never blocks the main actor.
public struct BrowserReader: @unchecked Sendable {
    private let jxa: JXARunner
    private let apps: RunningAppsReading

    public init(runner: ProcessRunning = SystemProcessRunner(),
                apps: RunningAppsReading = WorkspaceAppsReader()) {
        self.jxa = JXARunner(runner: runner)
        self.apps = apps
    }

    /// NSWorkspace, not System Events: zero subprocess spawns per refresh,
    /// and reading the running list can never launch the browser.
    public func isRunning(_ browser: Browser) -> Bool {
        apps.isRunning(bundleID: browser.bundleIdentifier)
    }

    /// Only a frontmost *browser* is meaningful to the resolver — a
    /// non-browser app in front never matches anything — so this maps the
    /// frontmost bundle id to the browser's process name or nil.
    public func frontmostApp() -> String? {
        guard let front = apps.frontmostBundleID() else { return nil }
        return Browser.allCases.first { $0.bundleIdentifier == front }?.processName
    }

    public func readTab(_ browser: Browser) throws -> TabRef {
        let result = try jxa.run(browser.tabSnippet)

        // Permission denial is classified only from stderr of a failed run:
        // stdout carries the page's own title/URL, which can legitimately
        // mention "-1743" or "not authorized".
        guard result.succeeded else {
            let err = result.stderr.lowercased()
            if err.contains("-1743") || err.contains("not authorized") {
                throw BrowserError.permissionDenied(browser)
            }
            throw BrowserError.unreadable(
                browser, result.stderr.trimmingCharacters(in: .whitespacesAndNewlines))
        }

        let output = result.stdout.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let data = output.data(using: .utf8),
              let json = try? SafeJSON.object(with: data) as? [String: String]
        else {
            throw BrowserError.unreadable(browser, output)
        }
        if json["error"] == "no-windows" { throw BrowserError.noWindows(browser) }
        guard let url = json["url"] else { throw BrowserError.unreadable(browser, output) }

        return TabRef(url: url, title: json["title"] ?? "", browser: browser)
    }
}
