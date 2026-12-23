// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as desktop/fling_browser.py): the address of its video as a web page tells it. A page of the internet can't
/// send the TV to an address in the home network that way (a router's, say): the TV would ask it without a word.
public enum HomeAddress {
    /// `src` if the TV may be sent there on the word of `page`; nil for anything else, a path or a number too.
    public static func stream(_ src: Any?, page: String) -> String? {
        guard let src = src as? String, src.utf8.count <= 4096, MediaFiles.isWeb(src) else { return nil }
        return isHome(src) && !isHome(page) ? nil : src
    }

    /// An address inside this Mac or the home network, however it is spelled. One that programs read differently
    /// counts as such too: what the TV makes of it is anybody's guess.
    public static func isHome(_ url: String) -> Bool {
        guard !url.contains("\\"), let host = URL(string: url)?.host else { return true }
        var name = host.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        while name.hasSuffix(".") { name.removeLast() }
        var v4 = in_addr()
        // 3232235777, 0xC0.0xA8.1.1, 127.1; and 010.0.0.1 is 8.0.0.1 to one program, 10.0.0.1 to another
        if inet_aton(name, &v4) == 1 {
            let b = withUnsafeBytes(of: v4) { Array($0) }
            return name != b.map(String.init).joined(separator: ".") || !isPublic(b)
        }
        if name.contains(":") { return ClimateProto.ipBytes(name).map { !isPublic($0) } ?? true }
        guard let last = name.split(separator: ".").last, name.contains("."), !name.contains("%") else { return true }
        if last.allSatisfy(\.isNumber) || last.hasPrefix("0x") { return true }        // a broken number, not a name
        return [".local", ".lan", ".home", ".internal", ".localhost", ".home.arpa"].contains { name.hasSuffix($0) }
    }

    /// Given out on the internet: not private, loopback, link-local, Tailscale's, for examples or for groups.
    private static func isPublic(_ b: [UInt8]) -> Bool {
        if b.count == 4 {
            switch (b[0], b[1], b[2]) {
            case (0, _, _), (10, _, _), (127, _, _), (169, 254, _), (192, 168, _), (172, 16...31, _), (100, 64...127, _): return false
            case (192, 0, 0), (192, 0, 2), (198, 18...19, _), (198, 51, 100), (203, 0, 113), (224..., _, _): return false
            default: return true
            }
        }
        // 2000::/3 without 2001::/23 (Teredo…), 2001:db8::/32 and 2002::/16, which wraps an IPv4 one
        guard b[0] & 0xe0 == 0x20 else { return false }
        if b[0] == 0x20, b[1] == 0x02 { return false }
        return !(b[0] == 0x20 && b[1] == 0x01 && (b[2] < 2 || (b[2] == 0x0d && b[3] == 0xb8)))
    }
}

extension TabMedia {
    /// Without a stream that this page may not send the TV to.
    func fit(for page: String) -> TabMedia {
        TabMedia(streamURL: HomeAddress.stream(streamURL, page: page), resumeAt: resumeAt, duration: duration, isPlaying: isPlaying)
    }
}
