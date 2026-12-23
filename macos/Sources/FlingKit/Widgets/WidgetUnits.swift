// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// °C or °F on FlingPort's own cards that show a temperature: `units` in the module's config, as on the PC.
public enum WidgetUnits {
    /// What the card can be set to, its default first; empty: it shows no temperature.
    public static func choices(_ module: String) -> [String] {
        switch module {
        case "MMM-FlingPortClimate": return ["source", "C", "F"]
        case AgentWidgetProvider.module: return ["C", "F"]
        default: return []
        }
    }

    /// The one in force in a config's text; nil: the text isn't whole JSON now.
    public static func read(_ text: String, _ module: String) -> String? {
        guard let o = WidgetJSON.object(text) else { return nil }
        let all = choices(module)
        return (o["units"] as? String).flatMap { all.contains($0) ? $0 : nil } ?? all.first
    }

    /// The same config with these units; the rest of it stays.
    public static func write(_ units: String, _ text: String) -> String {
        guard var o = WidgetJSON.object(text) else { return text }
        o["units"] = units
        return WidgetJSON.pretty(o)
    }
}
