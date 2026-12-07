// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: flingport.climate for the widgets, answered by ClimateHub. It always says what the thermostat
/// itself allows: WidgetBridge has checked the permission of every call, and turns `canSet` off for a
/// widget without climate.set (`WidgetBridge.allowed`).
@MainActor
public final class ClimateWidgetProvider: WidgetProvider {
    public var widgetEvent: ((Any) -> Void)?
    private let hub: ClimateHub
    private let openSetup: @MainActor () -> Void
    private var switching: Task<Void, Never>?        // opened() and closed() reach the hub in their order
    private var telling: Task<Void, Never>?          // and so do the readings the widgets

    public init(hub: ClimateHub, openSetup: @escaping @MainActor () -> Void) {
        self.hub = hub
        self.openSetup = openSetup
    }

    /// The error of a rejected call is the bare code ("refused"): the widget has its own words for it.
    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        switch method {
        case "get":
            await switching?.value                   // the first get comes right after widgetsActive(true)
            return await hub.get(allowSet: true).json
        case "set":
            var what = args
            guard let id = what.removeValue(forKey: "id") as? String else { throw WidgetError(ClimateError.Code.invalid.rawValue) }
            do {
                let change = try ClimateChange(json: what)
                return try await hub.set(id, change).json
            } catch let e as ClimateError {
                throw WidgetError(e.code.rawValue)
            }
        case "setup":
            openSetup()
            return true
        default:
            throw WidgetError(WidgetBridge.Refusal.method)
        }
    }

    public func widgetsActive(_ active: Bool) {
        let before = switching
        let hub = self.hub
        switching = Task {
            await before?.value
            if active { await hub.opened() } else { await hub.closed() }
        }
    }

    /// The hub has a new reading (its `changed`, brought to the main thread).
    public func changed() {
        let before = telling
        telling = Task { [weak self] in
            await before?.value
            guard let self else { return }
            let now = await self.hub.snapshot(allowSet: true)
            self.widgetEvent?(now.json)
        }
    }
}
