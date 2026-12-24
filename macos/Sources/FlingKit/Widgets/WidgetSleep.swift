// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Combine
import Foundation

/// Port: `flingport.sleep` for mini apps, as on the PC (fling_widgets.Api._sleep_get / _sleep_set). The timer
/// is FlingPort's one sleep timer (RemoteExtrasController), the one of the remote's "More" menu and of the
/// menu-bar icon's menu: set there, the card shows it, and the other way round. It runs in the app, so a
/// page unloaded with the panel closed doesn't stop it.
///   sleep.get {}              → {"until": ms since 1970 | null, "fired": Bool}
///   sleep.set {"minutes": N}  → the same, after the change; N whole, 1…600 sets, 0 cancels
/// Every change, whoever made it, goes to the cards with the "sleep" permission as the "sleep" event.
@MainActor
public final class SleepWidgetProvider: WidgetProvider {
    public static let minutes = 1...600
    static let noTV = "no TV is chosen"

    private let extras: RemoteExtrasController
    private var sink: AnyCancellable?
    public var widgetEvent: ((Any) -> Void)?

    public init(_ extras: RemoteExtrasController) {
        self.extras = extras
        // @Published tells before the change: the new values are the ones handed over
        sink = extras.$sleepDeadline.combineLatest(extras.$sleepFired)
            .map { Self.data(until: $0, fired: $1) }
            .removeDuplicates { ($0 as NSDictionary).isEqual(to: $1) }
            .dropFirst()
            .sink { [weak self] value in self?.widgetEvent?(value) }
    }

    /// `fired` only with no timer running.
    static func data(until: Date?, fired: Bool) -> [String: Any] {
        guard let until else { return ["until": NSNull(), "fired": fired] }
        return ["until": Int((until.timeIntervalSince1970 * 1000).rounded()), "fired": false]
    }

    public var data: [String: Any] { Self.data(until: extras.sleepDeadline, fired: extras.sleepFired) }

    /// A whole number, 0…600; not true / false, not 1.5, not "15".
    static func minutes(_ args: [String: Any]) -> Int? {
        guard let n = args["minutes"] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID() else { return nil }
        let d = n.doubleValue
        guard d.isFinite, d == d.rounded(), d == 0 || Double(minutes.lowerBound)...Double(minutes.upperBound) ~= d else { return nil }
        return Int(d)
    }

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        switch method {
        case "get":
            return data
        case "set":
            guard let m = Self.minutes(args) else { throw WidgetError(WidgetBridge.Refusal.args) }
            // the card says itself what happened: no line of FlingPort's own about it
            guard m == 0 || extras.state.selectedDevice == nil || !extras.neverTurnsOff else { throw WidgetError(ToolsWidgetProvider.notOffered) }
            guard extras.setSleep(minutes: m == 0 ? nil : m, quiet: true) else { throw WidgetError(Self.noTV) }
            return data
        default:
            throw WidgetError(WidgetBridge.Refusal.method)
        }
    }

    public func widgetsActive(_ active: Bool) {}
}
