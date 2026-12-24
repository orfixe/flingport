// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// 1.1.1: a card hidden with its menu's "Hide this card" and brought back with "Add" stands where it stood, in the
/// second window and among the panel's keys. (On the PC it came back last.)
@MainActor @Suite struct HiddenCardPlaceTests {
    private func folder(_ names: [String]) throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("fling-hidden-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let records = names.map { #"{"v":1,"module":"\#($0)","version":"1","permissions":[],"enabled":true}"# }
        try Data("[\(records.joined(separator: ","))]".utf8).write(to: root.appendingPathComponent("index.json"))
        return root
    }

    @Test func inTheSecondWindowItComesBackWhereItStood() throws {
        let root = try folder(["MMM-A", "MMM-B", "MMM-C"]), center = WidgetCenter(library: WidgetLibrary(root: root))
        center.setEnabled("MMM-B", false)            // "Hide this card"
        #expect(center.widgets.filter(\.enabled).map(\.id) == ["MMM-A", "MMM-C"])
        center.setEnabled("MMM-B", true)             // "Add"
        #expect(center.widgets.filter(\.enabled).map(\.id) == ["MMM-A", "MMM-B", "MMM-C"], "in the middle again, not last")
        let read = WidgetCenter(library: WidgetLibrary(root: root))
        #expect(read.widgets.map(\.id) == ["MMM-A", "MMM-B", "MMM-C"], "and after a restart")
    }

    @Test func amongThePanelsKeysItComesBackWhereItStood() {
        var p = PanelWidgetPlaces()
        p.place("MMM-A", in: "after:tv"); p.place("MMM-B", in: "after:tv"); p.place("MMM-C", in: "after:tv")
        let before = p.entries
        // hidden: the mini app is off but still installed, which is all the panel is told (WidgetGlue: keepOnly of every id)
        p.keepOnly(["MMM-A", "MMM-B", "MMM-C"])
        #expect(p.entries == before, "its place waits for it")
    }
}
