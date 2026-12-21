// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Darwin
import Foundation
import Security

/// Port: is it FlingPort's own desktop widget that opened this connection? Without a shared App Group
/// (it needs a paid Apple team) the system can still be asked: which process holds the other end of the
/// socket, and is that running program, by its code signature, the widget inside this very app.
public struct WidgetCaller: Sendable {
    let executable: String
    let bundle: URL

    /// nil: this FlingPort was built without the widget.
    public init?(app: URL) {
        bundle = app.appendingPathComponent("Contents/PlugIns/FlingportWidget.appex")
        let exe = bundle.appendingPathComponent("Contents/MacOS/FlingportWidget")
        guard FileManager.default.isExecutableFile(atPath: exe.path) else { return nil }
        executable = exe.resolvingSymlinksInPath().path
    }

    /// `port`: the other end's. `mine`: the one connected to.
    public func isOurs(port: UInt16, mine: UInt16) -> Bool {
        Self.processes().contains { pid in
            Self.path(pid) == executable && Self.holds(pid, local: port, remote: mine) && sameCode(pid)
        }
    }

    static func processes() -> [pid_t] {
        var pids = [pid_t](repeating: 0, count: Int(max(0, proc_listallpids(nil, 0))) + 64)
        let n = proc_listallpids(&pids, Int32(pids.count * MemoryLayout<pid_t>.size))
        return Array(pids.prefix(Int(max(0, n))))
    }

    static func path(_ pid: pid_t) -> String? {
        var buf = [CChar](repeating: 0, count: 4096)
        guard proc_pidpath(pid, &buf, UInt32(buf.count)) > 0 else { return nil }
        return URL(fileURLWithPath: String(cString: buf)).resolvingSymlinksInPath().path
    }

    /// The process has a TCP socket on 127.0.0.1 from `local` to `remote`.
    static func holds(_ pid: pid_t, local: UInt16, remote: UInt16) -> Bool {
        let one = MemoryLayout<proc_fdinfo>.stride
        let size = proc_pidinfo(pid, PROC_PIDLISTFDS, 0, nil, 0)
        guard size > 0 else { return false }
        var fds = [proc_fdinfo](repeating: proc_fdinfo(), count: Int(size) / one + 16)
        let got = proc_pidinfo(pid, PROC_PIDLISTFDS, 0, &fds, Int32(fds.count * one))
        for f in fds.prefix(Int(max(0, got)) / one) where f.proc_fdtype == UInt32(PROX_FDTYPE_SOCKET) {
            var s = socket_fdinfo()
            let want = Int32(MemoryLayout<socket_fdinfo>.size)
            guard proc_pidfdinfo(pid, f.proc_fd, PROC_PIDFDSOCKETINFO, &s, want) == want,
                  s.psi.soi_kind == Int32(SOCKINFO_TCP) else { continue }
            let tcp = s.psi.soi_proto.pri_tcp.tcpsi_ini
            if UInt16(truncatingIfNeeded: tcp.insi_lport).byteSwapped == local,
               UInt16(truncatingIfNeeded: tcp.insi_fport).byteSwapped == remote { return true }
        }
        return false
    }

    /// The running code is the signed widget in this app: the system compares the process with that
    /// bundle's signature, for the processor it runs on, and a file changed since fails.
    func sameCode(_ pid: pid_t) -> Bool {
        var running: SecCode?, itsBundle: SecStaticCode?, at: CFURL?
        guard SecCodeCopyGuestWithAttributes(nil, [kSecGuestAttributePid: pid] as CFDictionary, [], &running) == errSecSuccess,
              let running, SecCodeCheckValidity(running, [], nil) == errSecSuccess,
              SecCodeCopyStaticCode(running, [], &itsBundle) == errSecSuccess, let itsBundle,
              SecStaticCodeCheckValidity(itsBundle, SecCSFlags(rawValue: kSecCSStrictValidate), nil) == errSecSuccess,
              SecCodeCopyPath(itsBundle, [], &at) == errSecSuccess, let at else { return false }
        return (at as URL).resolvingSymlinksInPath().path == bundle.resolvingSymlinksInPath().path
    }
}
