// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: a page of the internet can't name an address in the home network as its video.
import Foundation
import Testing
@testable import FlingKit

@Suite struct HomeAddressTests {
    private let page = "https://example.com/page"

    @Test func aPageCanNotSendTheTVIntoTheHomeNetwork() {
        for host in ["192.168.1.1", "10.0.0.1", "172.16.0.1", "172.31.255.255", "127.0.0.1", "127.1", "169.254.1.1", "100.64.0.1", "100.127.1.1",
                     "0.0.0.0", "224.0.0.1", "239.255.255.250", "255.255.255.255", "192.168.1.1.", "3232235777", "2130706433", "0xC0.0xA8.1.1",
                     "0x7f.1", "0300.0250.1.1", "0177.1", "0xc0a80101", "08.0.0.1", "010.0.0.1", "134744072", "1.2.3.4.5", "999.1.1.1", "192.168.1%2E1", "１９２.168.1.1", "192。168。1。1",
                     "[::1]", "[::]", "[fe80::1]", "[fe80::1%25en0]", "[fd00::1]", "[fec0::1]", "[ff02::1]", "[::ffff:192.168.1.1]", "[::192.168.1.1]",
                     "[64:ff9b::c0a8:101]", "[2002:c0a8:101::1]", "[2001::1]", "router", "localhost", "LOCALHOST", "ⓛocalhost", "nas.local", "nas.LOCAL.",
                     "nas.lan", "tv.home", "x.internal", "a.localhost", "tv.home.arpa"] {
            for src in ["http://\(host)/a.mp4", "https://\(host):8443/a.m3u8", "http://user:p@\(host)/a.mp4"] {
                #expect(HomeAddress.stream(src, page: page) == nil, "\(src)")
            }
        }
        // two programs, two hosts
        for src in [#"http://192.168.1.1\@example.com/a.mp4"#, #"http://example.com\@192.168.1.1/a.mp4"#, #"http://192.168.1.1\.example.com/a.mp4"#] {
            #expect(HomeAddress.stream(src, page: page) == nil, "\(src)")
        }
    }

    @Test func theRestGoesOn() {
        for host in ["cdn.example.net", "cdn.example.net.", "8.8.8.8", "172.32.0.1", "100.128.0.1", "192.169.1.1", "[2606:4700::1111]", "例え.jp",
                     "local.example.com", "home.example.com", "a1.b2", "123.example.com", "0x7f.example.com"] {
            let src = "https://\(host)/a.mp4"
            #expect(HomeAddress.stream(src, page: page) == src)
        }
        // a page of the home network itself: a NAS
        for own in ["http://nas.local/film", "http://192.168.1.5:32400/web", "http://nas/film", "http://[fd00::5]/film"] {
            #expect(HomeAddress.stream("http://192.168.1.5/a.mp4", page: own) != nil, "\(own)")
        }
        #expect(HomeAddress.stream("http://192.168.1.5/a.mp4", page: "https://192.168.1.5.example.com/") == nil)
    }

    @Test func onlyWebAddresses() {
        let junk: [Any?] = [nil, 7, ["http://a.example/a.mp4"], NSNull(), "", "/etc/passwd", "file:///a.mp4", "javascript:1", "http://", "http:///a.mp4",
                            "https://a.example/" + String(repeating: "a", count: 5000)]
        for j in junk { #expect(HomeAddress.stream(j, page: "http://nas.local/") == nil) }
    }

    /// Chrome and Safari without the extension: their page names its video too.
    @Test func whatIsReadFromTheTabIsCheckedToo() {
        func fit(_ src: String, _ page: String) -> TabMedia {
            TabMedia(streamURL: src, resumeAt: 40, duration: 90, isPlaying: true).fit(for: page)
        }
        let no = fit("http://192.168.1.1/a.mp4", page)
        #expect(no.streamURL == nil && no.resumeAt == 40 && no.duration == 90 && no.isPlaying)
        #expect(fit("https://cdn.example.net/a.mp4", page).streamURL == "https://cdn.example.net/a.mp4")
        #expect(fit("http://192.168.1.5/a.mp4", "http://nas.local/film").streamURL != nil)
    }
}
