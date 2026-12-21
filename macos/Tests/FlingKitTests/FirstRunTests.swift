import Foundation
import Testing
@testable import FlingKit

struct FirstRunTests {
    private func fresh() -> UserDefaults { UserDefaults(suiteName: "fr-\(UUID().uuidString)")! }

    @Test func onlyAFreshInstallSeesIt() {
        let d = fresh()
        #expect(FirstRun.needed(d))
        d.set(Data(), forKey: "port.knownDevices")          // a TV used before: an update
        #expect(!FirstRun.needed(d))
        let e = fresh()
        FirstRun.finish(e)                                   // done or skipped
        #expect(!FirstRun.needed(e))
    }

    @Test func stepsInOrderPairingOnlyWhenNeeded() {
        #expect(FirstRun.next(after: .welcome, chosen: false, needsPairing: false) == .chooseTV)
        #expect(FirstRun.next(after: .chooseTV, chosen: true, needsPairing: true) == .pair)
        #expect(FirstRun.next(after: .chooseTV, chosen: true, needsPairing: false) == .tour(0))
        #expect(FirstRun.next(after: .chooseTV, chosen: false, needsPairing: true) == .tour(0))
        #expect(FirstRun.next(after: .pair, chosen: true, needsPairing: true) == .tour(0))
        #expect(FirstRun.next(after: .tour(0), chosen: true, needsPairing: false) == .tour(1))
        #expect(FirstRun.next(after: .tour(2), chosen: true, needsPairing: false) == nil)
    }
}
