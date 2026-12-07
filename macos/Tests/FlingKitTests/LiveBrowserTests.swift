import XCTest
@testable import FlingKit

/// Requires real browsers, and reads (and prints) their front tab, so it does
/// nothing unless FLING_LIVE_BROWSER=1 is set. Skips rather than fails when a
/// browser is not running.
final class LiveBrowserTests: XCTestCase {

    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLING_LIVE_BROWSER"] == "1",
                          "live browser tests disabled")
    }

    func test_live_chrome_tab_read() throws {
        try readAndReport(.chrome)
    }

    func test_live_safari_tab_read() throws {
        try readAndReport(.safari)
    }

    /// Running with no windows is a state the app handles, so skip it; any
    /// other error is let through so a real regression still fails.
    private func readAndReport(_ browser: Browser) throws {
        let reader = BrowserReader()
        try XCTSkipUnless(reader.isRunning(browser), "\(browser.displayName) not running")
        do {
            let tab = try reader.readTab(browser)
            XCTAssertFalse(tab.url.isEmpty)
            print("\(browser.displayName) → \(tab.url) | \(tab.title)")
        } catch BrowserError.noWindows {
            throw XCTSkip("\(browser.displayName) is running with no windows open")
        }
    }
}
