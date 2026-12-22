// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: "Check for updates" (Settings → About), as the PC's fling_update.py asks: the latest
/// release on GitHub, its version against this one. It only says what there is and where the
/// release page is: nothing is downloaded or started here (the installer does that, and checks
/// the release's signature).
public enum UpdateCheck {
    public static let repo = "orfixe/flingport"
    public static let web = "https://github.com/\(repo)"
    static let api = URL(string: "https://api.github.com/repos/\(repo)/releases/latest")!

    public enum Outcome: Equatable, Sendable {
        case latest                              // this version is the newest released
        case newer(version: String, page: URL)   // a newer release, and its page
        case offline                             // GitHub can't be reached from here now
        case failed                              // an answer that can't be read (a limit, a changed page)
    }

    /// "v0.13.6" → [0, 13, 6]: the first four numbers.
    public static func numbers(_ version: String) -> [Int] {
        let found = version.split(whereSeparator: { !$0.isNumber }).prefix(4).compactMap { Int($0) }
        return found.isEmpty ? [0] : Array(found)
    }

    /// 0.13.10 is newer than 0.13.9; 0.13 and 0.13.0 are the same.
    public static func isNewer(_ other: String, than mine: String) -> Bool {
        let a = numbers(other), b = numbers(mine)
        for i in 0..<max(a.count, b.count) {
            let x = i < a.count ? a[i] : 0, y = i < b.count ? b[i] : 0
            if x != y { return x > y }
        }
        return false
    }

    /// The release in GitHub's answer: its version and its page. The tag has to look like a
    /// version, and the page is always built here from it: an address from the answer is never opened.
    public static func release(in data: Data) -> (version: String, page: URL)? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tag = json["tag_name"] as? String,
              tag.range(of: #"^[vV]?\d+(\.\d+){0,3}$"#, options: .regularExpression) != nil,
              let page = URL(string: "\(web)/releases/tag/\(tag)") else { return nil }
        return (tag.trimmingCharacters(in: CharacterSet(charactersIn: "vV")), page)
    }

    /// What an answer means for this version.
    public static func outcome(status: Int, data: Data, mine: String) -> Outcome {
        guard status == 200, let found = release(in: data) else { return .failed }
        return isNewer(found.version, than: mine) ? .newer(version: found.version, page: found.page) : .latest
    }

    /// Asks GitHub once. Only the app's name, its version and the macOS version go out (FlingUserAgent: GitHub requires one).
    public static func check(mine: String, session: URLSession? = nil) async -> Outcome {
        var req = URLRequest(url: api, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15)
        req.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        req.setValue(FlingUserAgent.value, forHTTPHeaderField: "User-Agent")
        let session = session ?? URLSession(configuration: .ephemeral)
        do {
            let (data, response) = try await session.data(for: req)
            return outcome(status: (response as? HTTPURLResponse)?.statusCode ?? 0, data: data, mine: mine)
        } catch {
            return .offline
        }
    }
}
