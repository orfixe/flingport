// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Darwin
import Network

/// Ports for the fake TVs, each given out once and below those the system gives by itself (49152 and up). One of the
/// system's may have been a client's of another fake TV a moment ago: Network.framework remembers that link's own end
/// and goes out from there, which fails with "Address already in use". And a port let go is soon another test's.
enum TestPort {
    private static let last = Locked(20_000 + Int(getpid()) % 250 * 100)

    static func next() -> NWEndpoint.Port {
        var port: UInt16 = 0
        last.mutate { n in
            repeat { n = n < 45_999 ? n + 1 : 20_000; port = UInt16(n) } while !isFree(port)
        }
        return NWEndpoint.Port(rawValue: port)!
    }

    /// Nobody on this Mac listens there: another run of the tests, a program. Asked by connecting: a socket put on the
    /// port to try it can still hold it when the listener comes a moment later.
    private static func isFree(_ port: UInt16) -> Bool {
        let s = socket(AF_INET, SOCK_STREAM, 0)
        defer { close(s) }
        var a = sockaddr_in()
        a.sin_family = sa_family_t(AF_INET)
        a.sin_port = port.bigEndian
        a.sin_addr.s_addr = inet_addr("127.0.0.1")
        return withUnsafePointer(to: &a) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(s, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) != 0 }
        }
    }
}
