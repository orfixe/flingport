import Foundation
import Testing
@testable import FlingKit

/// The gateway's ticks follow their TVs to new addresses (GatewayChoice.follow).
struct GatewayChoiceTests {
    private func follow(_ ticked: [String], _ known: [String: GatewayChoice], present: [String],
                        mac: [String: String] = [:], cast: [String: String] = [:])
        -> (ticked: [String], known: [String: GatewayChoice]) {
        GatewayChoice.follow(ticked: ticked, known: known, present: present, mac: { mac[$0] }, castID: { cast[$0] })
    }

    @Test func aTickedTVIsLearntWhileItIsThere() {
        let r = follow(["192.0.2.20"], [:], present: ["192.0.2.20", "192.0.2.21"],
                       mac: ["192.0.2.20": "aa:bb:cc:00:00:01"], cast: ["192.0.2.20": "id1"])
        #expect(r.ticked == ["192.0.2.20"])
        #expect(r.known == ["192.0.2.20": GatewayChoice(mac: "aa:bb:cc:00:00:01", castID: "id1")])
    }

    @Test func theTickGoesWithTheTVToItsNewAddress() {
        let known = ["192.0.2.20": GatewayChoice(mac: "aa:bb:cc:00:00:01", castID: "id1")]
        // by the network card
        var r = follow(["192.0.2.20"], known, present: ["192.0.2.35", "192.0.2.21"],
                       mac: ["192.0.2.35": "AA:BB:CC:00:00:01", "192.0.2.21": "aa:bb:cc:00:00:02"])
        #expect(r.ticked == ["192.0.2.35"])
        #expect(r.known["192.0.2.35"]?.castID == "id1")
        #expect(r.known["192.0.2.20"] == nil)
        // by the Cast id, the card at the new address not known yet
        r = follow(["192.0.2.20"], known, present: ["192.0.2.35"], cast: ["192.0.2.35": "id1"])
        #expect(r.ticked == ["192.0.2.35"])
        // the card says no: the Cast id is not asked
        r = follow(["192.0.2.20"], known, present: ["192.0.2.35"],
                   mac: ["192.0.2.35": "aa:bb:cc:00:00:09"], cast: ["192.0.2.35": "id1"])
        #expect(r.ticked == ["192.0.2.20"])
    }

    @Test func aTVThatIsOnlyOffKeepsItsTick() {
        let known = ["192.0.2.20": GatewayChoice(mac: "aa:bb:cc:00:00:01")]
        let r = follow(["192.0.2.20"], known, present: ["192.0.2.21"], mac: ["192.0.2.21": "aa:bb:cc:00:00:02"])
        #expect(r.ticked == ["192.0.2.20"])
        #expect(r.known == known)
        // nothing known of it (ticked by a version before): it can't be followed, and stays
        #expect(follow(["192.0.2.20"], [:], present: ["192.0.2.21"]).ticked == ["192.0.2.20"])
    }

    @Test func anotherTVOnTheOldAddressDoesNotInheritTheTick() {
        let known = ["192.0.2.20": GatewayChoice(mac: "aa:bb:cc:00:00:01")]
        // the two swapped addresses
        let r = follow(["192.0.2.20"], known, present: ["192.0.2.20", "192.0.2.21"],
                       mac: ["192.0.2.20": "aa:bb:cc:00:00:02", "192.0.2.21": "aa:bb:cc:00:00:01"])
        #expect(r.ticked == ["192.0.2.21"])
    }

    @Test func twoTicksNeverLandOnOneTV() {
        let known = ["192.0.2.20": GatewayChoice(castID: "id1"), "192.0.2.21": GatewayChoice(castID: "id1")]
        let r = follow(["192.0.2.20", "192.0.2.21"], known, present: ["192.0.2.35"], cast: ["192.0.2.35": "id1"])
        #expect(r.ticked == ["192.0.2.35", "192.0.2.21"])
        // one already ticked is not a place to move to
        let k2 = ["192.0.2.20": GatewayChoice(mac: "aa:bb:cc:00:00:01"), "192.0.2.35": GatewayChoice(mac: "aa:bb:cc:00:00:01")]
        let r2 = follow(["192.0.2.20", "192.0.2.35"], k2, present: ["192.0.2.35"], mac: ["192.0.2.35": "aa:bb:cc:00:00:01"])
        #expect(r2.ticked == ["192.0.2.20", "192.0.2.35"])
    }
}
