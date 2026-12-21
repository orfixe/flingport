// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: which TV a ticked address of the gateway is — its network card and its Cast id, learnt
/// while it was there. A router hands a TV another address now and then: the tick goes along to
/// the same TV (the same rule as the chosen TV, DeviceMemory.merge) instead of staying with an
/// address nobody has, which left the gateway leading nowhere until the TV was ticked again.
public struct GatewayChoice: Codable, Equatable, Sendable {
    public var mac: String?
    public var castID: String?

    public init(mac: String? = nil, castID: String? = nil) { self.mac = mac; self.castID = castID }

    var isKnown: Bool { mac != nil || castID != nil }

    /// Is the TV with these two the one remembered? The first of the two that both sides have
    /// decides (the card, then the Cast id); nil: nothing to compare.
    func same(mac other: String?, castID otherID: String?) -> Bool? {
        if let mac, let other { return mac.caseInsensitiveCompare(other) == .orderedSame }
        if let castID, let otherID { return castID == otherID }
        return nil
    }

    /// The ticked addresses and what is known of each, after looking at the TVs there are now.
    /// - A ticked address that is on the list and is still the same TV (or can't be compared):
    ///   stays, and what is known of it is filled in.
    /// - A ticked address that is gone from the list, or where another TV answers now: the tick
    ///   moves to the one TV on the list that is the remembered one, when there is exactly one
    ///   and it isn't ticked itself. Otherwise it stays as it is (the TV may only be off).
    /// - `present`: the addresses of the TVs at home, `mac` / `castID`: what is known at an address now.
    public static func follow(ticked: [String], known: [String: GatewayChoice], present: [String],
                              mac: (String) -> String?, castID: (String) -> String?)
        -> (ticked: [String], known: [String: GatewayChoice]) {
        var out: [String] = []
        var book: [String: GatewayChoice] = [:]
        var taken = Set(ticked.filter { ip in
            present.contains(ip) && known[ip]?.same(mac: mac(ip), castID: castID(ip)) != false
        })
        for ip in ticked {
            let was = known[ip] ?? GatewayChoice()
            let here = present.contains(ip) ? was.same(mac: mac(ip), castID: castID(ip)) : false
            if here != false {                                   // the same TV, or nothing says otherwise
                if !out.contains(ip) {
                    out.append(ip)
                    book[ip] = GatewayChoice(mac: mac(ip) ?? was.mac, castID: castID(ip) ?? was.castID)
                }
                continue
            }
            let moved = was.isKnown ? present.filter { $0 != ip && !taken.contains($0)
                && was.same(mac: mac($0), castID: castID($0)) == true } : []
            if moved.count == 1, let to = moved.first {
                taken.insert(to)
                out.append(to)
                book[to] = GatewayChoice(mac: mac(to) ?? was.mac, castID: castID(to) ?? was.castID)
            } else if !out.contains(ip) {
                out.append(ip)
                book[ip] = was
            }
        }
        return (out, book.filter { $0.value.isKnown })
    }
}
