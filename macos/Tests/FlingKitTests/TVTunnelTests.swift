// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// A VPN in TUN mode answers every connection itself: an off TV looked online (TVReachability).
// swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

@Suite struct TVTunnelTests {
    let mine = { ["198.18.0.1", "192.168.50.248", "172.20.0.1"] }

    @Test func test_the_home_network_through_a_tun_is_tunnelled() {
        #expect(TVReachability.tunnelled("192.168.50.121", route: { _ in "198.18.0.1" }, mine: mine))
    }

    @Test func test_the_card_route_is_not() {
        #expect(!TVReachability.tunnelled("192.168.50.121", route: { _ in "192.168.50.248" }, mine: mine))
    }

    @Test func test_a_tv_on_another_network_is_not() {
        // Tailscale, a gateway: no address of ours there, the route decides
        #expect(!TVReachability.tunnelled("100.101.5.7", route: { _ in "100.64.0.2" }, mine: mine))
        #expect(!TVReachability.tunnelled("192.168.50.121", route: { _ in "" }, mine: mine))
        #expect(!TVReachability.tunnelled("wfd:Room TV", route: { _ in "198.18.0.1" }, mine: mine))
        #expect(!TVReachability.tunnelled("192.168.50", route: { _ in "198.18.0.1" }, mine: mine))
    }

    @Test func test_this_macs_own_route_and_addresses_read() {
        #expect(TVReachability.routeSource("not an address") == "")
        #expect(TVReachability.localIPv4().contains("127.0.0.1"))
        #expect(TVReachability.routeSource("127.0.0.1") == "127.0.0.1")
    }
}
