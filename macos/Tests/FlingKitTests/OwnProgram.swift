// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// A small program of the tests' own, built where it is needed. Copies of the system's (sleep, nc)
/// signed anew stood here before: on GitHub's macOS 15 such a copy ended by itself with signal 11.
/// `<seconds>`: sleeps. `<address> <port>`: says "connected" on stderr, then its input goes to the
/// port and what comes back to its output, as nc does. Nothing: ends at once.
enum OwnProgram {
    private static let code = """
    #include <arpa/inet.h>
    #include <poll.h>
    #include <stdlib.h>
    #include <string.h>
    #include <unistd.h>
    int main(int n, char **a) {
        volatile int kind = KIND; (void)kind;
        if (n == 2) { sleep(atoi(a[1])); return 0; }
        if (n < 3) return 0;
        struct sockaddr_in to; memset(&to, 0, sizeof to);
        to.sin_family = AF_INET; to.sin_port = htons(atoi(a[n - 1])); inet_pton(AF_INET, a[n - 2], &to.sin_addr);
        int s = socket(AF_INET, SOCK_STREAM, 0);
        if (connect(s, (struct sockaddr *)&to, sizeof to)) return 1;
        write(2, "connected\\n", 10);
        struct pollfd p[2] = {{0, POLLIN, 0}, {s, POLLIN, 0}};
        char b[4096]; ssize_t k;
        while (poll(p, 2, -1) > 0) {
            if (p[0].revents) { if ((k = read(0, b, sizeof b)) > 0) write(s, b, k); else p[0].fd = -1; }
            if (p[1].revents) { if ((k = read(s, b, sizeof b)) > 0) write(1, b, k); else return 0; }
        }
        return 0;
    }
    """

    private static let lock = NSLock()
    nonisolated(unsafe) private static var made: [Int: Task<Data, Error>] = [:]

    /// The linker signs it ad-hoc: "unsigned" for the guard's rules. Another `kind`: another program.
    /// Each kind is compiled once, and nobody waits for the compiler on a thread of the shared pool:
    /// GitHub's runner has three of them, and tests with a time of their own stood still behind it.
    static func build(at path: String, kind: Int = 1) async throws {
        let making = lock.withLock {
            if let t = made[kind] { return t }
            let t = Task { try await compile(kind) }
            made[kind] = t
            return t
        }
        try await making.value.write(to: URL(fileURLWithPath: path))
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: path)
    }

    private static func compile(_ kind: Int) async throws -> Data {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("own-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let source = dir.appendingPathComponent("own.c"), out = dir.appendingPathComponent("own")
        try code.write(to: source, atomically: true, encoding: .utf8)
        try #require(try await run("/usr/bin/clang", ["-O1", "-w", "-DKIND=\(kind)", "-o", out.path, source.path]) == 0)
        return try Data(contentsOf: out)
    }

    /// Runs a program to its end, off the shared pool; its exit code.
    static func run(_ program: String, _ args: [String]) async throws -> Int32 {
        try await offPool {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: program)
            p.arguments = args
            p.standardError = FileHandle.nullDevice
            try p.run(); p.waitUntilExit()
            return p.terminationStatus
        }
    }

    /// Waits for the end of a program already started, off the shared pool.
    static func end(of p: Process) async {
        nonisolated(unsafe) let p = p
        await offPool { p.waitUntilExit() }
    }
}
