// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: the quick commands of the second window ("Actions"). None of them has a key on the remote's first page.
public enum AppsAction: String, CaseIterable, Identifiable, Sendable {
    case sleep, files, screenshot, input, settings, clipboard, slideshow, apk, optimize

    public var id: String { rawValue }

    /// What the TV has to be able to do for it.
    public var operation: TVOperation {
        switch self {
        case .sleep: return .sleep
        case .files, .clipboard, .slideshow: return .cast
        case .screenshot, .apk, .optimize: return .adb
        case .input: return .inputs
        case .settings: return .settings
        }
    }

    /// English; the panel translates.
    public var title: String {
        switch self {
        case .sleep: return "Sleep timer"
        case .files: return "Send files…"
        case .screenshot: return "Screenshot"
        case .input: return "Input"
        case .settings: return "TV settings"
        case .clipboard: return "Cast clipboard URL"
        case .slideshow: return "Photo slideshow…"
        case .apk: return "Install an APK…"
        case .optimize: return "Optimise…"
        }
    }

    public var symbol: String {
        switch self {
        case .sleep: return "moon"
        case .files: return "doc"
        case .screenshot: return "camera"
        case .input: return "rectangle.connected.to.line.below"
        case .settings: return "gearshape.2"
        case .clipboard: return "link"
        case .slideshow: return "photo.on.rectangle"
        case .apk: return "shippingbox"
        case .optimize: return "bolt"
        }
    }
}

/// Port: which of them show. `chosen` nil: the person has changed nothing; an empty list is theirs and stays empty.
public struct AppsActions: Equatable, Sendable {
    public static let most = 4
    /// The order the usual set is taken from: the first `most` that this TV can do.
    public static let usual: [AppsAction] = [.sleep, .files, .screenshot, .input, .settings, .clipboard]

    public var chosen: [AppsAction]?
    public init(chosen: [AppsAction]? = nil) { self.chosen = chosen }

    public struct Item: Equatable, Identifiable, Sendable {
        public let action: AppsAction
        /// False: the TV can do it, but doesn't answer now.
        public let ready: Bool
        public var id: String { action.rawValue }
    }

    /// `lacks`: what the profile can't tell apart (files go only through the Cast engine).
    /// `remote`: what has a key on the remote's page beside. `cards`: what a mini app in the window does already;
    /// it leaves out of the usual set only: what the person put here stays.
    public func shown(_ profile: TVProfile, lacks: Set<AppsAction> = [], remote: Set<AppsAction> = [],
                      cards: Set<AppsAction> = []) -> [Item] {
        let from = chosen ?? Self.usual.filter { !cards.contains($0) }
        return from.filter { !lacks.contains($0) && !remote.contains($0) }.compactMap { a in
            switch profile[a.operation] {
            case .yes: return Item(action: a, ready: true)
            case .down: return Item(action: a, ready: false)
            case .unknown, .ask, .no: return nil
            }
        }.prefix(Self.most).map { $0 }
    }

    /// What "Add" offers: everything the TV hasn't said no to and that isn't shown.
    public func offered(_ profile: TVProfile, lacks: Set<AppsAction> = [], shown: [Item]) -> [AppsAction] {
        AppsAction.allCases.filter { a in
            !lacks.contains(a) && [.yes, .down].contains(profile[a.operation]) && !shown.contains { $0.action == a }
        }
    }

    // What is seen is what is changed: the usual set becomes the person's own with the first change. What this TV
    // can't do stays in it for the others.

    private func base(_ shown: [Item]) -> [AppsAction] { chosen ?? shown.map(\.action) }

    public func adding(_ a: AppsAction, shown: [Item]) -> AppsActions {
        var next = base(shown).filter { $0 != a }
        // after the last one seen: behind one this TV hasn't it would be the fifth
        let at = shown.last.flatMap { l in next.firstIndex(of: l.action) }.map { $0 + 1 } ?? 0
        next.insert(a, at: at)
        return AppsActions(chosen: next)
    }

    public func removing(_ a: AppsAction, shown: [Item]) -> AppsActions {
        AppsActions(chosen: base(shown).filter { $0 != a })
    }

    /// Past the neighbour that is seen.
    public func moving(_ a: AppsAction, by step: Int, shown: [Item]) -> AppsActions {
        var next = base(shown)
        guard let i = shown.firstIndex(where: { $0.action == a }), shown.indices.contains(i + step),
              let from = next.firstIndex(of: a), let to = next.firstIndex(of: shown[i + step].action) else { return self }
        next.swapAt(from, to)
        return AppsActions(chosen: next)
    }

    static let storeKey = "appsActions"

    /// A stored list with nothing known in it (damaged, or of a newer FlingPort) isn't an emptied one: the usual set.
    public static func load(_ d: UserDefaults = .standard) -> AppsActions {
        guard let raw = d.array(forKey: storeKey) else { return AppsActions() }
        var known: [AppsAction] = []
        for a in raw.compactMap({ ($0 as? String).flatMap(AppsAction.init) }) where !known.contains(a) { known.append(a) }
        return AppsActions(chosen: known.isEmpty && !raw.isEmpty ? nil : known)
    }

    public func save(_ d: UserDefaults = .standard) {
        if let chosen { d.set(chosen.map(\.rawValue), forKey: Self.storeKey) } else { d.removeObject(forKey: Self.storeKey) }
    }
}
